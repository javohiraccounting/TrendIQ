"""25-versiyaning Telegramdagi ko'rinishi: kunlik KIRISH va KUTISH signallari, muhim yangilik, hisobot, SEC va boshqa qarorlar haqida o'zi keladigan xabarlar.

Tanlash va hisob-kitob darak.py da. Bu yerda faqat xabarlar, tugmalar va vaqtli ishlar.
"""
from __future__ import annotations

import asyncio
import datetime as dt
import time
from collections.abc import Callable
from html import escape as esc
from urllib.parse import urlencode

import httpx
from telegram import Bot, InlineKeyboardButton as Btn, InlineKeyboardMarkup as Kb, InputMediaPhoto, ReplyKeyboardRemove, WebAppInfo
from telegram.constants import ParseMode
from telegram.error import TelegramError

from . import app as A, darak, data, miniapp, news, qoshimcha as Q, scan, sevimli, signallar, xizmat
from .report import usd
from .storage import Store
from .til import LANG, tr

SHOWN, CHARTS = 5, 3            # har bo'limda nechta aksiya yoziladi; nechta grafik rasm bo'lib keladi
QUIET = (7, 23)                 # yangiliklar shu soatlarda yuboriladi (Toshkent). Fed qarori va narx signallari istalgan paytda


def on(s: Store, key: str) -> bool:
    return s.get(key, "1") == "1"


# ---------- ilovaga havola ----------
def app_btn(s: Store, text: str, **q: str) -> Btn | None:
    """Ilovani kerakli joyida ochadigan tugma. Ilova manzili yo'q bo'lsa None."""
    link = miniapp.url(s)
    return Btn(tr(text), web_app=WebAppInfo(link + ("?" + urlencode(q) if q else ""))) if link else None


def chart_btn(s: Store, t: str) -> Btn:
    """Aksiyaning grafigi: ilovada, ilova bo'lmasa chatdagi signal kartasi."""
    return app_btn(s, f"📈 {t}: grafikni ko'rish", t=t) or Btn(tr(f"📈 {t}: grafikni ko'rish"), callback_data=f"s:t:{t}")


def signal_kb(s: Store, ts: list[str]) -> Kb:
    more = app_btn(s, "📡 Hamma signallar", go="home:h_sig") or Btn(tr("📡 Hamma signallar"), callback_data="m:sig:")
    return Kb([*[[chart_btn(s, t)] for t in ts], [more]])


# ---------- pastki panel ----------
def panel_off(s: Store) -> bool:
    """Ilova manzili bor va egasi panelni qaytarmagan bo'lsa, chat ostidagi tugmalar ko'rsatilmaydi."""
    return bool(miniapp.url(s)) and s.get("panel") != "1"


async def unpanel(bot: Bot, s: Store, uid: str) -> None:
    """Eski panel telefonda bot uni olib tashlaguncha turadi: har akkauntga bir marta."""
    if not panel_off(s) or s.get(f"menuoff:{uid}"):
        return
    lang = A.lang_of(s, uid)
    try:
        await bot.send_message(uid, tr("Pastki tugmalar olib tashlandi: hamma bo'lim endi ilovada. Yozish joyi yonidagi \"Ilova\" tugmasini bosing. Ilova ochilmasa, /panel tugmalarni qaytaradi.", lang), reply_markup=ReplyKeyboardRemove())
        s.set(f"menuoff:{uid}", 1)
        await A.menu(bot, s, uid)
    except TelegramError as e:
        A.log.warning("panel olib tashlanmadi: %s", e)


# ---------- yuborish ----------
async def to_guests(bot: Bot, bd: dict, key: str, make: Callable[[Store], str], kb: Callable[[Store], Kb | None] | None = None) -> None:
    """Mehmonlarga, har biriga o'z tilida. make bo'sh qaytarsa yoki mehmon o'chirgan bo'lsa, yuborilmaydi."""
    s = bd["store"]
    if s.get("open", "1") != "1" or not on(s, "guest_push"):
        return
    for uid, g in xizmat.visitors(bd):
        try:
            text = make(g) if on(g, key) else ""
            if text:
                await unpanel(bot, g, uid)
                await A.imkon.send(bot, g, uid, text, (lambda g=g: kb(g)) if kb else None)
                await asyncio.sleep(0.05 * bd["pause"])
        except Exception:           # bitta mehmondagi xato qolganlarni to'xtatmasin
            A.log.exception("mehmonga xabar")


def in_lang(lang: str, work: Callable) -> object:
    was = LANG.get()
    LANG.set(lang)
    try:
        return work()
    finally:
        LANG.set(was)


async def tell(bot: Bot, s: Store, text: object, kb: Callable[[], Kb | None] | None = None) -> None:
    await A.tell(bot, s, text, kb=(lambda lang: in_lang(lang, kb)) if kb else None)


async def send_charts(bot: Bot, s: Store, rows: list[tuple[str, dict | None, str]], hist: dict) -> None:
    """Grafiklar egasi va ruxsatli akkauntlarga. rows: (ticker, reja, izoh). Rasm chizilmasa ham matnli xabar yetib borgan bo'ladi."""
    rows = [r for r in rows if hist.get(r[0]) is not None and len(hist[r[0]]) >= 40][:CHARTS]
    if not rows:
        return
    people: dict[str, list[str]] = {}
    for uid in (s.get("owner"), *A.members(s)):
        people.setdefault(A.lang_of(s, uid), []).append(uid)
    for lang, uids in people.items():
        def draw(lang: str = lang) -> list[bytes]:
            LANG.set(lang)          # shu ipning o'z nusxasi
            return [Q.stock_chart(t, hist[t], plan, Q.trend_of(hist[t])) for t, plan, _ in rows]
        try:
            pics = await asyncio.to_thread(draw)
        except Exception:
            A.log.exception("signal grafigi")
            return
        for uid in uids:
            try:
                if len(pics) == 1:
                    await bot.send_photo(uid, pics[0], caption=tr(rows[0][2], lang), parse_mode=ParseMode.HTML)
                else:
                    await bot.send_media_group(uid, [InputMediaPhoto(p, caption=tr(r[2], lang), parse_mode=ParseMode.HTML) for p, r in zip(pics, rows)])
            except TelegramError as e:
                A.log.warning("grafik bormadi: %s", e)


# ---------- kunlik signallar ----------
def wait_line(x: dict) -> str:
    p = x["plan"]
    if x["st"] == signallar.CONF:
        return "⏳ Narx zonada, tasdiq kutilmoqda"
    return f"⏳ Narx {usd(p['entry'])} gacha tushishini kutamiz, hozir undan {x['p'] / p['entry'] - 1:.1%} yuqori"


def signal_lines(x: dict) -> list[str]:
    p = x["plan"]
    word = "🟢 <b>KIRISH</b>" if darak.side(x["st"]) == darak.GO else "🟡 <b>KUTISH</b>"
    return ["", f"{word} · <b>{x['t']}</b> {usd(x['p'])} · {esc(x['n'])}", *([] if darak.side(x["st"]) == darak.GO else [wait_line(x)]),
            f"Kirish: {usd(p.get('low') or p['entry'])} - {usd(p['entry'])} · Stop: {usd(p['stop'])}", f"TP1: {usd(p['tp1'])} · Foyda/risk: {scan.reward(p, x['p']):.1f} · {x['green']}/7 yashil"]


def daily_text(cards: list[dict], day: dt.date, least: int, vix: float | None = None, extra: list[str] = ()) -> tuple[str, list[dict]]:
    """(xabar, undagi kartalar). Kuchlilari bo'lmasa, shu ham ochiq aytiladi."""
    go, wait = darak.split(cards, least)
    L = [f"📡 <b>Kunlik signallar, {day:%d.%m.%Y}</b>"] + ([scan.mood(vix)] if vix is not None else []) + [Q.market_line(dt.datetime.now(A.NEW_YORK)), "", f"🟢 KIRISH: <b>{len(go)}</b> ta · 🟡 KUTISH: <b>{len(wait)}</b> ta"]
    if go:
        L.append("KIRISH: narx kirish zonasida va qaytish tasdiqlangan. Birja ochilganda narx hali zonada bo'lsagina kiring.")
    else:
        L.append("Hozir KIRISH signali yo'q. Shart to'lsa, birja vaqtida darhol xabar beraman.")
    shown = go[:SHOWN] + wait[:SHOWN]
    for x in shown:
        L += signal_lines(x)
    more = [x["t"] for x in go[SHOWN:] + wait[SHOWN:]]
    if more:
        L += ["", "<b>Yana:</b> " + ", ".join(more[:20]) + (f" va yana {len(more) - 20} ta" if len(more) > 20 else "")]
    if not shown:
        L += ["", f"Bugun kamida {least}/7 yashil va rejasi tayyor aksiya topilmadi. Kutish ham qaror."]
    return "\n".join([*L, *extra, "", "<i>Avtomatik hisob, moliyaviy maslahat emas.</i>"]), shown


async def daily_signals(bot: Bot, bd: dict, cards: dict[str, dict], hist: dict, day: dt.date, vix: float | None, extra: list[str]) -> None:
    """18:00 skaneridan keyin kuniga bir marta: egasi, ruxsatli akkauntlar va mehmonlarga."""
    s = bd["store"]
    s.set("sig_day", day)
    least = int(s.get("least", str(scan.LEAST)))
    text, shown = daily_text(list(cards.values()), day, least, vix, extra)
    if on(s, "al_sig"):
        await tell(bot, s, text, lambda: signal_kb(s, [x["t"] for x in shown]))
        await send_charts(bot, s, [(x["t"], x["plan"], chart_note(x)) for x in shown], hist)

    def theirs(g: Store) -> tuple[str, list[dict]]:
        seen = {r["ticker"] for r in g.run(g.scope)}
        return daily_text([x for x in cards.values() if x["t"] in seen], day, least, vix)
    await to_guests(bot, bd, "al_sig", lambda g: theirs(g)[0], lambda g: signal_kb(g, [x["t"] for x in theirs(g)[1]]))


def chart_note(x: dict) -> str:
    return f"<b>{x['t']}</b>: " + ("🟢 KIRISH" if darak.side(x["st"]) == darak.GO else "🟡 KUTISH")


async def entry_note(bot: Bot, bd: dict, text: str, hits: list[tuple[dict, float]], conf: dict[str, dict]) -> None:
    """Narx zonaga tushdi yoki tasdiq keldi: matn, tugmalar va grafiklar. Tasdiqlangani mehmonlarga ham boradi."""
    s = bd["store"]
    ts = [r["ticker"] for r, _ in hits][:SHOWN]
    if not on(s, "al_sig"):
        return
    await tell(bot, s, text, lambda: signal_kb(s, ts))
    try:
        hist = await asyncio.to_thread(data.histories, ts[:CHARTS])
    except Exception as e:
        A.log.warning("signal grafigi uchun narx kelmadi: %s", e)
        hist = {}
    ok = lambda t: bool((conf.get(t) or {}).get("ok"))  # noqa: E731
    await send_charts(bot, s, [(r["ticker"], r, f"<b>{r['ticker']}</b>: " + ("🟢 KIRISH" if ok(r["ticker"]) else "🟡 KUTISH")) for r, _ in hits], hist)
    sure = [(r, p) for r, p in hits if ok(r["ticker"])]
    if not sure:
        return

    def theirs(g: Store) -> list[tuple[dict, float]]:
        seen = {r["ticker"] for r in g.run(g.scope)}
        return [(r, p) for r, p in sure if r["ticker"] in seen]
    await to_guests(bot, bd, "al_sig", lambda g: scan.alert(x, None, conf) if (x := theirs(g)) else "", lambda g: signal_kb(g, [r["ticker"] for r, _ in theirs(g)][:SHOWN]))


# ---------- hisobot natijasi ----------
def every(bd: dict, key: str, seconds: float) -> bool:
    """Shu ishning vaqti keldimi."""
    if time.monotonic() - bd.get(key, -1e9) < seconds:
        return False
    bd[key] = time.monotonic()
    return True


def reports_text(rows: list[dict], own: set[str]) -> str:
    if not rows:
        return ""
    L = ["📊 <b>Hisobot chiqdi</b>"]
    for r in rows[:10]:
        L += ["", f"<b>{r['t']}</b> {esc(r['n'])}" + (" · ⭐ sizniki" if r["t"] in own else ""), darak.report_line(r)]
    if len(rows) > 10:
        L += ["", "Yana: " + ", ".join(r["t"] for r in rows[10:40])]
    return "\n".join([*L, "", "Narx hisobotdan keyin keskin o'zgarishi mumkin: foydadan tashqari prognozga ham qarang. Manba: Yahoo Finance."])


def firm_kb(s: Store, ts: list[str]) -> Kb:
    return Kb([[chart_btn(s, t)] for t in dict.fromkeys(ts)][:SHOWN])


async def reports_job(ctx: A.Ctx) -> None:
    """20 daqiqada bir Yahoo taqvimidan yangi natijalar."""
    bd = ctx.bot_data
    s, now = bd["store"], dt.datetime.now(dt.timezone.utc)
    if not every(bd, "earn_at", 1200):
        return
    day = now.astimezone(A.NEW_YORK).date()
    rows = await asyncio.to_thread(darak.reported, day - dt.timedelta(days=2), day + dt.timedelta(days=1))
    if not rows:
        return
    own = set(sevimli.own(s))
    guests = {t for _, g in xizmat.visitors(bd) for t in sevimli.own(g)} if s.get("open", "1") == "1" else set()
    new = darak.new_reports(s, rows, now, set(s.watchlist()), own | guests)
    if not new:
        return
    darak.tell_once(s, [darak.earn_key(r) for r in new], now.date())
    for r in new:
        line = f"{r['t']}: {darak.report_line(r)}"
        darak.record(s, darak.earn_key(r), r["at"], "earn", line, tr(line, "ru"), tr(line, "en"), r["t"])
    mine = [r for r in new if r["t"] in own or r["cap"] >= news.BIG]
    if mine and on(s, "al_earn"):
        await tell(ctx.bot, s, reports_text(mine, own), lambda: firm_kb(s, [r["t"] for r in mine]))
    pick = lambda g: [r for r in new if r["t"] in sevimli.own(g)]  # noqa: E731
    await to_guests(ctx.bot, bd, "al_earn", lambda g: reports_text(pick(g), set(sevimli.own(g))), lambda g: firm_kb(g, [r["t"] for r in pick(g)]))


def tomorrow_lines(s: Store, bd: dict, own: list[str], now: dt.datetime) -> list[str]:
    """Ertangi muhim kun: kuzatuvdagi yirik kompaniyalar hisoboti va iqtisodiy ma'lumotlar. now: Toshkent vaqti."""
    day, L = now.date() + dt.timedelta(days=1), []
    marks = s.run("SELECT ticker, json_extract(body,'$.name') AS name, json_extract(body,'$.market_cap') AS cap FROM companies WHERE json_extract(body,'$.earnings_date')=? AND cap>=? "
                  "AND ticker IN (SELECT ticker FROM lists) ORDER BY cap DESC", day.isoformat(), news.BIG)
    big = [r for r in marks if r["ticker"] not in own]
    if big:
        L += ["", "<b>Kuzatuvdagi yirik kompaniyalar hisoboti</b>", *(f"<b>{r['ticker']}</b> {esc(r['name'] or '')}" for r in big[:10])]
        L += [f"va yana {len(big) - 10} ta"] if len(big) > 10 else []
    a = dt.datetime.combine(day, dt.time(0), A.TASHKENT)
    ev = [e for e in (bd.get("calendar") or (0, None))[1] or [] if a <= e.at < a + dt.timedelta(hours=30)]       # AQSH kechki e'loni Toshkentda tungi soatga tushadi
    if ev:
        L += ["", "<b>Qaror va iqtisodiy ma'lumotlar (Toshkent vaqti)</b>", *(news.event_line(e, day=True) for e in ev[:8])]
    return L


# ---------- kompaniyaning SEC hujjatlari ----------
STEP, AGAIN = 8, 7200           # bir yurishda nechta aksiya, bitta aksiya necha soniyada bir


def doc_text(rows: list[dict]) -> str:
    L = ["🏛 <b>SEC'ga yangi hujjat topshirildi</b>"] if rows else []
    for x in rows[:8]:
        L += ["", f"<b>{x['t']}</b> · {x['form']}: {darak.FORMS[x['form']]}", *(f"▫️ {i}" for i in x.get("items", [])[:5]), f"{x['day']:%d.%m.%Y} · <a href=\"{esc(x['url'])}\">Hujjatni o'qish</a>"]
    return "\n".join(L)


async def filings_job(ctx: A.Ctx) -> None:
    """Portfel va sevimlilardagi aksiyalarning yangi SEC hujjatlari, oz-ozdan navbat bilan."""
    bd = ctx.bot_data
    s, day = bd["store"], dt.datetime.now(A.NEW_YORK).date()
    own = set(sevimli.own(s))
    people = [(u, g, set(sevimli.own(g))) for u, g in xizmat.visitors(bd)] if s.get("open", "1") == "1" else []
    seen = bd.setdefault("doc_at", {})
    due = [t for t in sorted(own) + sorted({t for _, _, o in people for t in o} - own) if time.monotonic() - seen.get(t, -1e9) >= AGAIN][:STEP]
    new = []
    for t in due:
        seen[t] = time.monotonic()
        try:
            rows = await asyncio.to_thread(darak.filings, t)
        except Exception as e:
            A.log.warning("SEC hujjatlari %s: %s", t, e)
            continue
        for x in darak.new_filings(s, t, rows, day):
            if x["form"] == "8-K" and x["doc"].startswith("https://"):
                try:
                    x["items"] = darak.items_of(await news.page(x["doc"]))
                except httpx.HTTPError as e:        # bandlari o'qilmasa ham xabar boradi
                    A.log.warning("8-K matni olinmadi: %s", e)
            new.append(x)
        await asyncio.sleep(bd["pause"] / 2)
    if not new:
        return
    darak.tell_once(s, [f"doc:{x['url']}" for x in new], day)
    for x in new:
        line = f"{x['t']} · {x['form']}: {darak.FORMS[x['form']]}" + (f" ({', '.join(x['items'][:3])})" if x.get("items") else "")
        darak.record(s, f"doc:{x['url']}", dt.datetime.combine(x["day"], dt.time(12), dt.timezone.utc), "sec", line, tr(line, "ru"), tr(line, "en"), x["t"], x["url"])
    mine = [x for x in new if x["t"] in own]
    if mine and on(s, "al_sec"):
        await tell(ctx.bot, s, doc_text(mine), lambda: firm_kb(s, [x["t"] for x in mine]))
    pick = lambda g: [x for x in new if x["t"] in sevimli.own(g)]  # noqa: E731
    await to_guests(ctx.bot, bd, "al_sec", lambda g: doc_text(pick(g)), lambda g: firm_kb(g, [x["t"] for x in pick(g)]))


# ---------- muhim yangiliklar va qarorlar ----------
def alert_text(rows: list[dict], lang: str) -> str:
    """rows: darak.important natijasi. Matni ruscha va o'zbekcha tayyor, inglizchasi asl sarlavha."""
    L = []
    for x in rows:
        i, body, why = x["i"], x["i"].title if lang == "en" else x["ru" if lang == "ru" else "uz"], "" if lang == "en" else x["why_ru" if lang == "ru" else "why_uz"]
        head = "🏛 <b>Rasmiy qaror</b>" if darak.official(i) else "🚨 <b>Muhim yangilik</b>"
        L += ["", tr(head, lang), esc(body, quote=False)] + ([f"💡 {esc(why, quote=False)}"] if why else []) + [f"<a href=\"{esc(i.url)}\">{esc(tr(i.who, lang))}</a> · {i.at.astimezone(A.TASHKENT):%d.%m %H:%M}"]
    return "\n".join(L[1:])


async def sources() -> list[news.Item]:
    feeds = [(u, w) for w, us in news.FEEDS.items() if w != "Federal Reserve" for u in us] + [(u, w) for w, u in darak.OFFICIAL.items()]        # Fed qarorlarini fed_watch o'zi yuboradi
    parts = await asyncio.gather(asyncio.to_thread(lambda: [i for q in news.QUERIES for i in news.yahoo(q)]), *(news.feed(u, w) for u, w in feeds))
    return [i for p in parts for i in p]


async def alerts_job(ctx: A.Ctx) -> None:
    """20 daqiqada bir: yangi sarlavhalardan muhimlari. Ko'rilgani qayta tekshirilmaydi, tungi xabarlar ertalab ko'riladi."""
    bd, now = ctx.bot_data, dt.datetime.now(dt.timezone.utc)
    s, day, hour = bd["store"], now.astimezone(A.TASHKENT).date(), now.astimezone(A.TASHKENT).hour
    if not QUIET[0] <= hour < QUIET[1] or not every(bd, "news_at", 1200):
        return
    darak.clean(s, day)
    items = darak.pick(s, await sources(), now)
    if not items:
        return
    good = await darak.important(items)
    darak.tell_once(s, [darak.head_key(i) for i in items], day)
    left = max(darak.left_today(s, day), 0)
    good = [x for n, x in enumerate(good) if n < min(left, 4) or x["level"] >= 5]
    if not good:
        return
    darak.count_today(s, day, len(good))
    for x in good:
        i = x["i"]
        darak.record(s, darak.head_key(i), i.at, "qaror" if darak.official(i) else "news", x["uz"], x["ru"], i.title, "", i.url)
    for key, rows in (("al_sec", [x for x in good if darak.official(x["i"])]), ("al_news", [x for x in good if not darak.official(x["i"])])):
        if not rows:
            continue
        feed = lambda b: Kb([[x]]) if (x := app_btn(b, "📱 Ilovada ko'rish", go="home:h_al")) else None  # noqa: E731
        if on(s, key):
            await tell(ctx.bot, s, lambda lang, rows=rows: alert_text(rows, lang), lambda: feed(s))
        for uid, g in xizmat.visitors(bd) if s.get("open", "1") == "1" and on(s, "guest_push") else []:
            if on(g, key):
                await unpanel(ctx.bot, g, uid)
                lang = A.lang_of(g, uid)
                try:
                    await ctx.bot.send_message(uid, alert_text(rows, lang), parse_mode=ParseMode.HTML, disable_web_page_preview=True, reply_markup=in_lang(lang, lambda g=g: feed(g)))
                except TelegramError as e:
                    A.log.warning("mehmonga yangilik bormadi: %s", e)


async def public_note(bot: Bot, bd: dict, key: str, at: dt.datetime, texts: dict[str, str], url: str = "") -> None:
    """Fed qarori yoki iqtisodiy ma'lumot: egasiga boshqa joyda yuborilgan, bu yerda ilovaga yoziladi va mehmonlarga boradi."""
    s = bd["store"]
    short = {k: " ".join(Q.plain(v).split("\n\n")[0:2]).replace("\n", " ")[:300] for k, v in texts.items()}
    darak.record(s, key, at, "qaror", short["uz"], short.get("ru", ""), short.get("en", ""), "", url)
    if s.get("open", "1") != "1" or not on(s, "guest_push"):
        return
    for uid, g in xizmat.visitors(bd):
        if on(g, "al_sec"):
            await unpanel(bot, g, uid)
            try:
                await bot.send_message(uid, texts.get(A.lang_of(g, uid), texts["uz"]), parse_mode=ParseMode.HTML, disable_web_page_preview=True)
            except TelegramError as e:
                A.log.warning("mehmonga qaror bormadi: %s", e)


# ---------- yangilanish ----------
def once(s: Store) -> bool:
    """25-versiyada bir marta: egasi hammasi o'zi ishlashini so'radi, shuning uchun kunlik skaner va kanalning avtomatik rejimi yoqiladi.
    Kanal tasdiqli rejimdan o'tkazilgan bo'lsa True."""
    if s.get("avto25"):
        return False
    s.set("avto25", 1)
    s.set("daily", 1)
    was = bool(s.get("channel")) and s.get("auto", "1") != "1"
    if was:
        s.set("auto", 1)
    return was


WHATS_NEW = f"""✅ <b>Bot yangilandi ({A.VERSION}-versiya)</b>

• Grafikda g'oyalar: bot trend chiziqlari va kanallarni o'zi chizadi, yuqoriga va pastga qaysi narx muhimligini yozadi
• Bozor xaritasi: S&amp;P 500 dagi 500 kompaniya Finviz'dagidek bitta rasmda. Maydon kapital, rang kunlik o'zgarish
• Soha nomini bossangiz kattalashadi, aksiyani bossangiz tahlili ochiladi, faqat dastlab moslarini ham ajratish mumkin
• /xarita: xaritani chatga rasm qilib yuboradi

Xarita ilovada: Xarita tugmasi. Ilova ochilmasa, /panel tugmalarni qaytaradi."""
CHANNEL_AUTO = "\n\n📢 Kanal avtomatik rejimga o'tkazildi: post va signallar tasdiqsiz chiqadi, faqat dastlab mos aksiyalar. Tasdiqli rejimga qaytish: /kanal tasdiq"


async def welcome(bot: Bot, s: Store, uid: str, moved: bool) -> None:
    """Yangilanishdan keyingi xabar: bitta xabarda bitta tugma turi bo'ladi, shuning uchun panel alohida xabar bilan olinadi."""
    lang = A.lang_of(s, uid)
    await bot.send_message(uid, tr(WHATS_NEW + (CHANNEL_AUTO if moved else ""), lang), parse_mode=ParseMode.HTML, reply_markup=ReplyKeyboardRemove())
    s.set(f"menuoff:{uid}", 1)
    await bot.send_message(uid, tr("Boshlash uchun ilovani oching:", lang), reply_markup=in_lang(lang, lambda: Kb([[app_btn(s, "📱 Ilovani ochish")]])))


JOBS = (reports_job, filings_job, alerts_job)
