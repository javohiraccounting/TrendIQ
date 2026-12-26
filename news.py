"""Bozor yangiliklari: sarlavhalar, Fed qarorlari, iqtisodiy va kompaniya hisobotlari, kanal uchun post.

Maqola matni ko'chirilmaydi: faqat sarlavha, qisqa tavsif va havola olinadi, postni AI o'z so'zi bilan yozadi.
"""
from __future__ import annotations

import asyncio
import datetime as dt
import html
import logging
import re
import time
import xml.etree.ElementTree as ET
from dataclasses import dataclass, field, replace
from email.utils import parsedate_to_datetime
from html import escape as esc
from zoneinfo import ZoneInfo

import httpx

from . import ai, data, scan
from .til import tr

log = logging.getLogger(__name__)
TASHKENT, UTC = ZoneInfo("Asia/Tashkent"), dt.timezone.utc
FED = "https://www.federalreserve.gov/feeds/press_monetary.xml"
FEEDS = {"CNBC": ("https://www.cnbc.com/id/100003114/device/rss/rss.html", "https://www.cnbc.com/id/20910258/device/rss/rss.html"),
         "Federal Reserve": (FED,)}
QUERIES = ("stock market today", "S&P 500", "Federal Reserve", "inflation", "earnings", "oil price")
OPINION = ("motley fool", "zacks", "simply wall st", "24/7 wall st", "insider monkey", "moneywise", "stocktwits", "gurufocus", "tikr", "trefis", "benzinga")
MARKET = {"^GSPC": "S&P 500", "^IXIC": "Nasdaq", "^DJI": "Dow Jones", "GC=F": "Oltin", "CL=F": "Neft (WTI)", "BTC-USD": "Bitcoin"}
BIG = 5e10          # shu kapitaldan katta kompaniyalar hisoboti hammaga ko'rsatiladi
LARGE = 1e11        # yangiliklar uchun "yirik kompaniya": kapitali 100 mlrd dollardan katta (bizning tanlov)
LAWFUL_N, OTHER_N = 25, 6       # Yahoo'dan yangiligi so'raladigan yirik kompaniyalar: kanalga mumkin bo'lganlari va qolganlari
NOISE = re.compile(r"market (?:size|forecast|report|to (?:reach|grow|hit))|\bCAGR\b|class action|shareholder alert|law (?:firm|offices)|better (?:buy|value)|stocks? to (?:buy|own|hold|watch)", re.I)
# Fed e'lon qilgan jadval, har bir sana oldingi yig'ilishda tasdiqlanadi. Qaror ikkinchi kuni chiqadi
FOMC = [dt.date(2027, 1, 27), dt.date(2027, 3, 17), dt.date(2027, 4, 28), dt.date(2027, 6, 9), dt.date(2027, 7, 28),
        dt.date(2027, 9, 15), dt.date(2027, 10, 27), dt.date(2027, 11, 17)]
EVENTS = [(re.compile(p, re.I), name, unit) for p, name, unit in (
    (r"FOMC Decision", "Fed foiz stavkasi qarori", ""), (r"FOMC Minutes", "Fed yig'ilishi bayonnomasi", ""),
    (r"CPI YY", "Inflyatsiya (CPI), yillik", "%"), (r"CPI MM", "Inflyatsiya (CPI), oylik", "%"),
    (r"Core CPI YY", "Asosiy inflyatsiya (Core CPI), yillik", "%"), (r"Core CPI MM", "Asosiy inflyatsiya (Core CPI), oylik", "%"),
    (r"PCE Price Index YY", "PCE narx indeksi, yillik", "%"), (r"Core PCE Price Index YY", "Asosiy PCE, yillik", "%"),
    (r"PPI Final Demand YY", "Ishlab chiqaruvchi narxlari (PPI), yillik", "%"),
    (r"Non-Farm Payrolls", "Yangi ish o'rinlari (NFP)", " ming"), (r"Unemployment Rate", "Ishsizlik darajasi", "%"),
    (r"Initial Jobless", "Ishsizlik nafaqasiga yangi arizalar", " ming"),
    (r"GDP (Advance|2nd Estimate|Final)", "YaIM o'sishi (yillik sur'at)", "%"), (r"Retail Sales MM", "Chakana savdo, oylik", "%"),
    (r"ISM Manufacturing PMI", "ISM sanoat indeksi", ""), (r"ISM N-Mfg PMI", "ISM xizmatlar indeksi", ""),
    (r"JOLTS Job Openings", "Bo'sh ish o'rinlari (JOLTS)", " mln"), (r"U Mich Sentiment", "Iste'molchi kayfiyati (Michigan)", ""))]


@dataclass(frozen=True)
class Item:
    title: str
    who: str
    url: str
    at: dt.datetime
    text: str = ""
    firm: str = ""      # yirik kompaniya haqida bo'lsa, tickeri


@dataclass(frozen=True)
class Event:
    name: str
    at: dt.datetime
    unit: str = ""
    actual: float | None = None
    expected: float | None = None
    last: float | None = None

    @property
    def key(self) -> str:
        return f"{self.at:%Y-%m-%d} {self.name}"

    def show(self, v: float | None) -> str:
        return "" if v is None else f"{v:g}{self.unit}"


@dataclass
class Pack:
    """Bitta kunlik to'plam: xom ma'lumot va AI yozgan matn."""
    items: list[Item]
    events: list[Event]
    earnings: list[tuple[dt.datetime, str, str]]
    market: list[tuple[str, float, float]]
    text: dict | None = None
    error: str = ""
    calendar_ok: bool = True
    earnings_ok: bool = True
    firms: dict[str, tuple[str, bool]] = field(default_factory=dict)      # ticker -> (qisqa nomi, AAOIFI bo'yicha dastlab mosmi)
    caps: dict[str, float] = field(default_factory=dict)        # ticker -> bozor qiymati, $
    stray: list[str] = field(default_factory=list)      # postda qolgan, kanalga mumkin bo'lmagan kompaniyalar


# ---------- manbalar ----------
def parse_feed(body: str, who: str) -> list[Item]:
    out = []
    for x in ET.fromstring(body.strip().encode()).iter("item"):
        get = lambda k: html.unescape(re.sub(r"<[^>]+>", " ", x.findtext(k) or "")).strip()  # noqa: B023, E731
        try:
            at = parsedate_to_datetime(get("pubDate"))
        except (ValueError, TypeError):
            continue
        at = at if at.tzinfo else at.replace(tzinfo=UTC)
        url = get("link")
        if get("title") and url.startswith("https://"):
            text = get("description")
            out.append(Item(get("title"), who, url, at.astimezone(UTC), "" if text == get("title") else text[:400]))
    return out


async def page(url: str) -> str:
    async with httpx.AsyncClient(timeout=25, follow_redirects=True, headers={"User-Agent": "Mozilla/5.0 (RSS reader)"}) as http:
        r = await http.get(url)
        r.raise_for_status()
        return r.text


async def feed(url: str, who: str) -> list[Item]:
    try:
        return parse_feed(await page(url), who)
    except (httpx.HTTPError, ET.ParseError) as e:       # bitta manba ishlamasa, qolganlari yetadi
        log.warning("%s olinmadi: %s", url, e)
        return []


def yahoo(query: str) -> list[Item]:
    import yfinance as yf
    try:
        return [Item(n["title"], n.get("publisher") or "Yahoo Finance", n["link"], dt.datetime.fromtimestamp(n["providerPublishTime"], UTC))
                for n in yf.Search(query, max_results=1, news_count=10).news if n.get("link", "").startswith("https://")]
    except Exception as e:  # yfinance har xil xato chiqaradi
        log.warning("yahoo '%s' olinmadi: %s", query, e)
        return []


def large(caps: dict[str, float], firms: dict[str, tuple[str, bool]]) -> list[str]:
    """Yangiligi so'raladigan yirik kompaniyalar, kattasi oldin. Kanalga mumkin bo'lganlariga ko'proq o'rin."""
    big = sorted((t for t, v in caps.items() if v >= LARGE and t in firms and t not in ("GOOG", "BRK-A")), key=lambda t: -caps[t])
    return [t for t in big if firms[t][1]][:LAWFUL_N] + [t for t in big if not firms[t][1]][:OTHER_N]


def about(ticker: str, firms: dict[str, tuple[str, bool]]) -> list[Item]:
    """Bitta yirik kompaniya haqidagi xabarlar: sarlavhada nomi yoki tickeri bor, fikr va reklama emas."""
    return [replace(i, firm=ticker) for i in yahoo(ticker) if (named(i.title, {ticker: firms[ticker]}) or f"({ticker})" in i.title)
            and not NOISE.search(i.title) and not any(o in i.who.lower() for o in (*OPINION, "globenewswire", "tipranks"))]


def small(i: Item, caps: dict[str, float], firms: dict[str, tuple[str, bool]]) -> bool:
    """Sarlavha faqat kapitali kichik kompaniya haqida."""
    who = named(i.title, firms)
    return bool(who) and all(0 < caps.get(t, 0) < LARGE for t in who)


def choose(items: list[Item], now: dt.datetime, hours: int = 24, n: int = 25) -> list[Item]:
    """Yangi, takrorlanmagan; fikr va reklama maqolalari faqat joy qolsa."""
    seen, out = set(), []
    for i in sorted(items, key=lambda i: (any(o in i.who.lower() for o in OPINION), -i.at.timestamp())):
        k = re.sub(r"\W+", "", i.title.lower())[:60]
        if k not in seen and i.url not in seen and dt.timedelta(0) <= now - i.at + dt.timedelta(minutes=5) <= dt.timedelta(hours=hours):
            seen |= {k, i.url}
            out.append(i)
    return out[:n]


def economic(a: dt.date, b: dt.date):
    from yfinance.calendars import CalendarQuery as Q, Calendars
    q = Q("and", [Q("gte", ["startdatetime", str(a)]), Q("lte", ["startdatetime", str(b)]), Q("eq", ["country_code", "US"])])
    for left in (2, 1, 0):      # Yahoo ba'zan birinchi so'rovni rad etadi
        try:
            return Calendars()._get_data("economic_event", q, limit=100)
        except Exception:
            if not left:
                raise
            time.sleep(5)


def calendar(a: dt.date, b: dt.date) -> list[Event] | None:
    """AQShning muhim iqtisodiy ma'lumotlari, a dan b gacha (b kirmaydi), UTC. Yahoo javob bermasa None."""
    out: dict[str, Event] = {}
    try:
        for name, r in economic(a, b).iterrows():
            for pat, uz, unit in EVENTS:
                if pat.match(str(name).strip()) and r["Event Time"] == r["Event Time"]:
                    fed = unit == "" and uz.startswith("Fed")      # Yahoo'da stavka oralig'i noto'g'ri chiqadi: qaror Fed saytidan
                    v = [None] * 3 if fed else [data.f(r[k]) for k in ("Actual", "Expected", "Last")]
                    e = Event(uz, r["Event Time"].to_pydatetime(), unit, *v)
                    out.setdefault(e.key, e)
                    break
    except Exception as e:
        log.warning("iqtisodiy taqvim olinmadi: %s", e)
        return None
    for d in FOMC:
        if a <= d < b:
            e = Event("Fed foiz stavkasi qarori", dt.datetime.combine(d, dt.time(14), ZoneInfo("America/New_York")).astimezone(UTC))
            out.setdefault(e.key, e)
    return sorted(out.values(), key=lambda e: e.at)


def earnings(a: dt.date, b: dt.date, mine: set[str]) -> list[tuple[dt.datetime, str, str]] | None:
    """(vaqt, ticker, nomi): yirik kompaniyalar va kuzatuvdagilar."""
    from yfinance.calendars import Calendars
    try:
        d = Calendars().get_earnings_calendar(market_cap=2e9, filter_most_active=False, start=str(a), end=str(b), limit=100)
        return [(r["Event Start Date"].to_pydatetime(), str(t), str(r["Company"])) for t, r in d.iterrows()
                if t in mine or (data.f(r["Marketcap"]) or 0) >= BIG]
    except Exception as e:
        log.warning("hisobotlar taqvimi olinmadi: %s", e)
        return None


def market() -> list[tuple[str, float, float]]:
    """(nomi, oxirgi narx, kunlik o'zgarish)."""
    try:
        h = data.histories(list(MARKET))
    except Exception as e:
        log.warning("bozor narxlari olinmadi: %s", e)
        return []
    out = []
    for t, name in MARKET.items():
        c = h[t]["Close"].dropna() if t in h else []
        if len(c) > 1:
            out.append((name, float(c.iloc[-1]), float(c.iloc[-1] / c.iloc[-2] - 1)))
    return out


# ---------- AI matni ----------
TICKERS = {"type": "ARRAY", "items": {"type": "STRING"}}
SCHEMA = {"type": "OBJECT", "required": ["sarlavha", "bandlar", "ahamiyati", "saboq", "tickerlar", "tarjima"], "properties": {
    "tickerlar": TICKERS,
    "sarlavha": {"type": "STRING"}, "ahamiyati": {"type": "STRING"}, "saboq": {"type": "STRING"},
    "bandlar": {"type": "ARRAY", "items": {"type": "OBJECT", "required": ["matn", "manba", "tickerlar"],
                                           "properties": {"matn": {"type": "STRING"}, "manba": {"type": "INTEGER"}, "tickerlar": TICKERS}}},
    "tarjima": {"type": "ARRAY", "items": {"type": "OBJECT", "required": ["matn", "rus", "manba"],
                                           "properties": {"matn": {"type": "STRING"}, "rus": {"type": "STRING"}, "manba": {"type": "INTEGER"}}}}}}
PROMPT = """Bugun {day}. "Aqlli Investor UZ" Telegram kanali uchun kunlik bozor posti tayyorla.
Kanal o'quvchisi: investitsiyani endi o'rganayotgan odam. Ohang: sokin, sodda, intizomli va uzoq muddatli investitsiya tarafdori.

Qoidalar:
- Faqat quyidagi sarlavha, tavsif va raqamlarda bor narsani yoz. Sarlavhadan ortiq tafsilot, sabab yoki raqam qo'shma.
- Sarlavhani ko'chirma, o'z so'zing bilan ayt. Aniq bo'lmagan xabarni aniqdek yozma ("xabarlarga ko'ra").
- "Sotib oling", "soting" dema, narx bashorat qilma, foyda va'da qilma.
- sarlavha, bandlar, ahamiyati va saboqda kompaniya nomini yozma: umumiy bozor, iqtisodiyot, Fed, neft, oltin haqida yoz.
  Faqat shu kompaniyalar mustasno: {firms}. Boshqa kompaniya haqidagi xabarni band qilma.
- Emoji, hashtag va havola qo'yma: ularni dastur qo'shadi.

Maydonlar:
- sarlavha: 8 so'zgacha, kunning asosiy voqeasi.
- bandlar: 5 ta eng muhim, bir-birini takrorlamaydigan xabar. Ruxsat berilgan yirik kompaniyalar haqida jiddiy xabar (hisobot, bitim, mahsulot,
  sud, rahbariyat) bo'lsa, dastlabki 3 bandning 2 tasi shular haqida bo'lsin, qolgani umumiy bozor. Jiddiy xabar bo'lmasa, umumiy bozor yoz. matn: 1-2 qisqa gap, 140 belgigacha. manba: xabar raqami.
  tickerlar: shu bandda yoki uning manbasida tilga olingan har bir kompaniyaning AQSH tickeri (bilmasang, nomi), bo'lmasa bo'sh.
- ahamiyati: oddiy investor uchun bu nimani anglatishi, 1-2 gap, 150 belgigacha.
- saboq: shu yangiliklarga bog'liq bitta moliyaviy tushunchani 1-2 gapda tushuntir, 150 belgigacha.
- tickerlar: sarlavha, ahamiyati va saboqda tilga olingan kompaniyalar tickeri, bo'lmasa bo'sh.
- tarjima (bu qismga kompaniya cheklovi tegishli emas): eng muhim 8 ta xabar sarlavhasining mazmuni, muhimidan boshlab. Yirik kompaniya belgisi borlariga ustunlik ber, kichik kompaniyalarni tashlab ket. matn: o'zbekcha, rus: ruscha.

<xabarlar>
{items}
</xabarlar>
<bozor>
{market}
</bozor>
<taqvim>
{events}
</taqvim>"""
FED_SCHEMA = {"type": "OBJECT", "required": ["sarlavha", "bandlar", "ahamiyati"], "properties": {
    "sarlavha": {"type": "STRING"}, "ahamiyati": {"type": "STRING"}, "bandlar": {"type": "ARRAY", "items": {"type": "STRING"}}}}
FED_PROMPT = """Fed (AQSH Markaziy banki) hujjatini investitsiyani endi o'rganayotgan o'quvchiga tushuntir. Faqat matnda borini yoz.
sarlavha: qaror yoki hujjat mazmuni, 10 so'zgacha. bandlar: 3-4 ta qisqa band (stavka va o'zgarishi, sababi, ovozlar, keyingi yo'l;
matnda yo'q bo'lsa, tashlab ket). ahamiyati: 1-2 gap, bashorat va maslahatsiz.

<hujjat sarlavhasi="{title}">
{text}
</hujjat>"""
NUM = re.compile(r"\d+(?:[.,]\d+)*")


def numbers(text: str) -> set[str]:
    text = re.sub(r"(\d+)[-‑ ](\d)/(\d)", lambda m: f"{int(m[1]) + int(m[2]) / int(m[3]):g}", text)     # Fed: 3-3/4
    out = set()
    for n in NUM.findall(text):
        out |= {n.replace(",", "."), n.replace(",", "")}
    return out


def unknown(written: str, source: str) -> list[str]:
    """AI yozgan, lekin manbada yo'q raqamlar."""
    known = numbers(source)
    return sorted({n for n in NUM.findall(written) if not {n.replace(",", "."), n.replace(",", "")} & known})


def raw(p: Pack) -> tuple[str, str, str]:
    size = lambda x: f"[yirik kompaniya {x.firm}, {p.caps[x.firm] / 1e9:,.0f} mlrd dollar] " if x.firm in p.caps else ""  # noqa: E731
    items = "\n".join(f"[{i}] {size(x)}{x.title} ({x.who}, {x.at.astimezone(TASHKENT):%d.%m %H:%M}). {x.text}" for i, x in enumerate(p.items, 1))
    return (items, "\n".join(f"{n}: {v:,.2f} ({c:+.2%})" for n, v, c in p.market) or "yo'q",
            "\n".join(event_line(e, day=True) for e in p.events) or "yo'q")


SUFFIX = r"(?:'s|s|(?:lar)?(?:i|si)?(?:ning|ni|ga|da|dan)?)(?!\w)"
ALIAS = {"Google": "GOOGL", "YouTube": "GOOGL", "Meta": "META", "Facebook": "META", "Instagram": "META", "JPMorgan": "JPM", "Exxon": "XOM", "Amazon": "AMZN"}


def named(text: str, firms: dict[str, tuple[str, bool]]) -> set[str]:
    """Matnda nomi katta harf bilan yozilgan kompaniyalar tickeri. Shubhali moslik ham olinadi: ortiqcha tashlagan yaxshi."""
    names = [(n, t) for t, (n, _) in firms.items() if len(n) > 1] + [(n, t) for n, t in ALIAS.items() if t in firms]
    return {t for n, t in names if n.lower() in text.lower()
            and any(m[0][0].isupper() or m[0][0].isdigit() for m in re.finditer(r"(?<!\w)" + re.escape(n) + SUFFIX, text, re.I))}


def purge(p: Pack) -> None:
    """Kanal qoidasi: postda faqat AAOIFI bo'yicha dastlab mos kompaniyalar bo'ladi. Ro'yxatda yo'q kompaniya mos deb olinmaydi."""
    t, ok = p.text, {x for x, (_, fine) in p.firms.items() if fine}

    def bad(text: str, tickers: list[str]) -> set[str]:
        return ({str(x).strip().upper().replace(".", "-") for x in tickers if str(x).strip()} | named(text, p.firms)) - ok
    t["bandlar"] = [b for b in t["bandlar"] if not bad(f"{b['matn']} {p.items[b['manba'] - 1].title}", b.get("tickerlar") or [])]
    p.stray = sorted(bad(" ".join([t["sarlavha"], t["ahamiyati"], t["saboq"]]), t.get("tickerlar") or []))


async def write(p: Pack, day: dt.date) -> None:
    if not p.items:
        p.error = "Yangilik manbalari javob bermadi, birozdan keyin urinib ko'ring"
        return
    items, prices, events = raw(p)
    try:
        t = await ai.write(PROMPT.format(day=f"{day:%d.%m.%Y}", items=items, market=prices, events=events,
                                       firms=", ".join(sorted(p.firms[x][0] for x in named(items, p.firms) if p.firms[x][1])) or "yo'q"), SCHEMA)
    except ai.AIError as e:
        p.error = str(e)
        return
    for k in ("bandlar", "tarjima"):
        t[k] = [b for b in t[k] if b["matn"].strip() and 1 <= b["manba"] <= len(p.items)]
    if not t["bandlar"]:
        p.error = "AI manbali post yoza olmadi, /post bilan qayta urinib ko'ring"
        return
    p.text = t
    purge(p)


async def gather(mine: set[str], now: dt.datetime, firms: dict[str, tuple[str, bool]] | None = None, caps: dict[str, float] | None = None) -> Pack:
    firms, caps = firms or {}, caps or {}
    day = now.astimezone(TASHKENT).date()

    def from_yahoo() -> tuple:      # ketma-ket: bir vaqtda ko'p so'rovni Yahoo cheklaydi
        return ([i for q in QUERIES for i in yahoo(q)], [i for t in large(caps, firms) for i in about(t, firms)[:3]], calendar(day, day + dt.timedelta(days=8)),
                earnings(day, day + dt.timedelta(days=2), mine), market())
    (flat, big, events, reports, prices), *feeds = await asyncio.gather(
        asyncio.to_thread(from_yahoo), *(feed(u, w) for w, us in FEEDS.items() for u in us))
    flat += [i for part in feeds for i in part]
    flat = [i for i in flat if not small(i, caps, firms)]
    big = choose(big, now, n=12) if len(choose(big, now)) >= 3 else choose(big, now, hours=72, n=12)      # dam olish kunlari xabar kam
    seen = {i.url for i in big}
    rest = [i for i in choose(flat, now) or choose(flat, now, hours=72) if i.url not in seen][:18 if big else 25]
    solid = [i for i in rest if not any(o in i.who.lower() for o in OPINION)]
    p = Pack(big + (solid if len(big) + len(solid) >= 8 else rest), [e for e in events or [] if e.at > now],
             [r for r in reports or [] if r[0] > now], prices, calendar_ok=events is not None, earnings_ok=reports is not None, firms=firms, caps=caps)
    await write(p, day)
    return p


# ---------- ko'rinish ----------
def event_line(e: Event, day: bool = False) -> str:
    at = e.at.astimezone(TASHKENT)
    return f"{at:%d.%m %H:%M}" * day + f"{at:%H:%M}" * (not day) + f" {e.name}" + (f" (oldingi {e.show(e.last)})" if e.last is not None else "")


def split_day(p: Pack, day: dt.date) -> tuple[list[Event], list[Event]]:
    """Bugungi kun ertasi 06:00 gacha: AQSH kechki e'lonlari Toshkentda tunga to'g'ri keladi."""
    end = dt.datetime.combine(day + dt.timedelta(days=1), dt.time(6), TASHKENT)
    return [e for e in p.events if e.at < end], [e for e in p.events if e.at >= end]


def headlines(p: Pack, lang: str) -> list[tuple[Item, str]]:
    """8 ta asosiy yangilik o'quvchi tilida; AI matni bo'lmasa, asl sarlavha."""
    if p.text and lang != "en":
        return [(p.items[b["manba"] - 1], b["rus" if lang == "ru" else "matn"]) for b in p.text["tarjima"][:8]]
    return [(i, i.title) for i in p.items[:8]]


def brief(p: Pack, day: dt.date, lang: str = "uz") -> str:
    """Egasi uchun kunlik xabarnoma."""
    today, later = split_day(p, day)
    L = [f"<b>Kun xabarnomasi, {day:%d.%m.%Y}</b>", ""]
    if p.market:
        L += [" · ".join(f"{n} {c:+.1%}" for n, _, c in p.market), ""]
    L += ["<b>Bugun chiqadi (Toshkent vaqti)</b>"] + ([event_line(e) for e in today] or ["Muhim iqtisodiy ma'lumot yo'q." if p.calendar_ok else "Taqvim hozir olinmadi, /yangiliklar bilan qayta so'rang."])
    if not scan.trading_day(day):
        L.append("AQSH birjasi bugun yopiq.")
    if later:
        L += ["", "<b>Yaqin kunlarda</b>"] + [event_line(e, day=True) for e in later[:8]]
    fomc = next((d for d in FOMC if d >= day), None)
    if fomc and not any(e.name.startswith("Fed foiz") for e in p.events):
        L.append(f"Keyingi Fed qarori: {fomc:%d.%m.%Y}, kechasi")
    if p.earnings:
        L += ["", "<b>Kompaniya hisobotlari (bugun va ertaga)</b>"]
        L += [f"{a.astimezone(TASHKENT):%d.%m %H:%M} <b>{esc(t)}</b> {esc(n)}" for a, t, n in sorted(p.earnings)[:15]]
        if len(p.earnings) > 15:
            L.append(f"va yana {len(p.earnings) - 15} ta")
    elif not p.earnings_ok:
        L += ["", "Kompaniya hisobotlari taqvimi hozir olinmadi."]
    top = headlines(p, lang)
    if top:
        L += ["", "<b>Asosiy yangiliklar</b>"] + [f'• {esc(t)} (<a href="{esc(i.url)}">{esc(i.who)}</a>)' for i, t in top]
    if p.error:
        L += ["", f"⚠️ {esc(p.error)}"]
    return tr("\n".join(L), lang)


CAPTION = 1024      # Telegram: rasm ostidagi matn chegarasi
FOOT = "<i>Bu ma'lumot, moliyaviy maslahat emas.</i>"


def post(p: Pack, day: dt.date) -> tuple[str, list[str]]:
    """Kanal posti va tekshirish kerak bo'lgan raqamlar. Shaxsiy ro'yxat va pozitsiyalar bu yerga kirmaydi."""
    t = p.text
    L = [f"<b>📊 {esc(t['sarlavha'])}</b>", ""]
    for b in t["bandlar"][:3]:
        i = p.items[b["manba"] - 1]
        L += [f'🔹 {esc(b["matn"])} (<a href="{esc(i.url)}">{esc(i.who)}</a>)', ""]
    L += [f"<b>Nega muhim:</b> {esc(t['ahamiyati'])}", ""] if t["ahamiyati"] else []
    today, _ = split_day(p, day)
    end = ([f"💡 <b>Kun saboqi:</b> {esc(t['saboq'])}", ""] if t["saboq"] else []) + [FOOT]
    due = ["<b>Bugun kutiladi (Toshkent vaqti):</b>"] + [event_line(e) for e in today[:3]] + [""] if today else []
    full = "\n".join(L + due + end)
    text = full if plain_len(full) <= CAPTION else "\n".join(L + end)
    written = " ".join([t["sarlavha"], t["ahamiyati"], t["saboq"], *(b["matn"] for b in t["bandlar"][:3])])
    return text, unknown(written, " ".join(raw(p)) + f" {day.year}")


def trim(p: Pack, day: dt.date) -> Pack:
    """Avtomatik post uchun: manbada yo'q raqamli gaplarni tashlab yuboradi. Kamida 2 ta xabar qolmasa, post o'zgarmaydi."""
    source, t = " ".join(raw(p)) + f" {day.year}", p.text
    rows = [b for b in t["bandlar"] if not unknown(b["matn"], source)]
    if len(rows) < 2 or unknown(t["sarlavha"], source):
        return p
    return replace(p, text=t | {"bandlar": rows} | {k: "" if unknown(t[k], source) else t[k] for k in ("ahamiyati", "saboq")})


def plain_len(text: str) -> int:
    return len(html.unescape(re.sub(r"<[^>]+>", "", text)).encode("utf-16-le")) // 2


# ---------- darhol xabarlar ----------
def fed_text(body: str) -> str:
    m = re.search(r'id="article".*', body, re.S)
    t = re.sub(r"(?is)<(script|style|nav|footer).*?</\1>", " ", m[0][m[0].index(">") + 1:] if m and ">" in m[0] else body)
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", t))).strip()[:15000]


async def fed_post(i: Item, lang: str = "uz") -> tuple[str, bool]:
    """(xabar, kanalga tayyormi)."""
    link = f'<a href="{esc(i.url)}">Fed sayti</a>'
    try:
        src = fed_text(await page(i.url))
        t = await ai.write(FED_PROMPT.format(title=i.title, text=src), FED_SCHEMA, lang)
        bad = unknown(" ".join([t["sarlavha"], t["ahamiyati"], *t["bandlar"]]), f"{i.title} {src}")
        if bad:
            raise ai.AIError("hujjatda yo'q raqam: " + ", ".join(bad))
    except (httpx.HTTPError, ai.AIError) as e:
        log.warning("Fed xabari qisqacha yuborildi: %s", e)
        return tr(f"🏛 <b>Fed yangi hujjat e'lon qildi</b>\n\n{esc(i.title)}\n\n{link}", lang), False
    return tr(f"🏛 <b>{esc(t['sarlavha'])}</b>\n\n" + "\n".join(f"🔹 {esc(b)}" for b in t["bandlar"][:4])
            + f"\n\n<b>Nega muhim:</b> {esc(t['ahamiyati'])}\n\nManba: {link}\n\n{FOOT}", lang), True


def results(events: list[Event]) -> str:
    L = ["📈 <b>Yangi iqtisodiy ma'lumot chiqdi (AQSH)</b>", ""]
    for e in events:
        extra = [f"{k} {e.show(v)}" for k, v in (("kutilgan", e.expected), ("oldingi", e.last)) if v is not None]
        L.append(f"{e.name}: <b>{e.show(e.actual)}</b>" + (f" ({', '.join(extra)})" if extra else ""))
    return "\n".join(L + ["", "Manba: Yahoo Finance taqvimi"])
