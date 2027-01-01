"""31-versiya: ilovadagi jonli shamli grafik va bot shu grafikda nimani ko'rayotgani.

Chizadigan kutubxona TradingView Lightweight Charts (lightweight-charts.js, Apache 2.0). Narx TradingView'dan emas, Yahoo'dan:
TradingView vidjeti raqamlarini kodga bermaydi, bot esa ko'rgan shamini o'zi hisoblashi kerak. Ekrandagi chiziqlar ham,
botning xulosasi ham shu yerdagi bitta jadvaldan chiqadi.
"""
from __future__ import annotations

import asyncio
import datetime as dt
import json
import logging
import time
from zoneinfo import ZoneInfo

import pandas as pd

from . import ai, data, news, taymfreym, technical
from .til import tr

log = logging.getLogger(__name__)
NEW_YORK, SHIFT = ZoneInfo("America/New_York"), 5 * 3600       # kutubxona vaqtni UTC deb chizadi, Toshkent vaqti uchun 5 soat qo'shiladi
# oyna: (to'liq tarix, yangilashda so'raladigan bo'lagi, sham uzunligi soniyada)
FRAMES = {"15m": ("60d", "1d", 900), "1h": ("6mo", "5d", 3600), "4h": ("1y", "5d", 14400), "1d": ("3y", "5d", 86400), "1wk": ("10y", "1mo", 7 * 86400)}
SMAS, BARS, TAIL = (20, 50, 200), 500, 3
FULL_TTL, TICK_TTL, REST, KEPT = 3600, 12, 60, 60      # soniya: tarix, jonli sham, Yahoo cheklaganda kutish; xotiradagi grafiklar soni
COLS = ["Open", "High", "Low", "Close", "Volume"]


def symbol(t: str) -> str:
    """Aksiya yoki bosh sahifadagi bozor ko'rsatkichi (^GSPC va boshqalar)."""
    return t if t in news.MARKET else data.norm(t)


def ask_yahoo(t: str, period: str, frame: str) -> tuple[pd.DataFrame, float | None]:
    """(shamlar, birjadagi oxirgi savdo vaqti)."""
    import yfinance as yf
    y = yf.Ticker(t)
    h = y.history(period=period, interval=frame, auto_adjust=False)
    if h is None or h.empty:
        return pd.DataFrame(columns=COLS), None
    at = (y.history_metadata or {}).get("regularMarketTime")
    try:
        at = float(at.timestamp() if hasattr(at, "timestamp") else at)
    except (TypeError, ValueError):
        at = None
    return h[COLS].dropna(subset=COLS[:4]).fillna({"Volume": 0}), at


async def bars(bd: dict, t: str, frame: str) -> dict:
    """{"h": shamlar, "at": oxirgi savdo vaqti, "late": yangilanmay qoldimi}. Bir grafikni ko'p odam ochsa ham so'rov bitta."""
    kept = bd.setdefault("grafik", {})
    x = kept.setdefault((t, frame), {"lock": asyncio.Lock(), "h": None, "at": None, "full": 0.0, "next": 0.0, "late": False})
    async with x["lock"]:
        now = time.monotonic()
        if now >= x["next"]:
            whole = x["h"] is None or now - x["full"] > FULL_TTL
            long, short, _ = FRAMES[frame]
            try:
                h, at = await asyncio.to_thread(ask_yahoo, t, long if whole else short, frame)
                if h.empty:
                    raise ValueError("bo'sh javob")
                if whole:
                    x["full"] = now
                else:       # so'ralgan bo'lakning birinchi shami chala bo'lishi mumkin, u eskisidan qoladi
                    new = h.iloc[1:] if len(h) > 1 else h
                    h = pd.concat([x["h"][x["h"].index < new.index[0]], new])
                x.update(h=h, at=at or x["at"], late=False, next=now + TICK_TTL)
            except Exception as e:      # yfinance har xil xato chiqaradi; grafik oxirgi holatida qoladi
                log.warning("grafik %s %s: %s", t, frame, e)
                x.update(late=True, next=now + REST)
    if x["h"] is None:
        x["next"] = min(x["next"], time.monotonic() + 10)       # hali hech narsa yo'q: qayta urinish uzoq kutmasin
        raise data.DataError(f"{t}: narx tarixi olinmadi, birozdan keyin urinib ko'ring")
    kept[t, frame] = kept.pop((t, frame), x)
    for k in [k for k in kept if not kept[k]["lock"].locked()][:max(0, len(kept) - KEPT)]:
        del kept[k]
    return x


# ---------- ko'rsatkichlar ----------
def lines(h: pd.DataFrame) -> dict[str, pd.Series]:
    """Ekranda chiziladigan hamma chiziq. Formulalar botning signallaridagi bilan bir xil (technical.py)."""
    c = h["Close"]
    mid, dev, (line, sig) = c.rolling(20).mean(), c.rolling(20).std(ddof=0), technical.macd(c)
    return {f"s{n}": c.rolling(n).mean() for n in SMAS} | {"bu": mid + 2 * dev, "bl": mid - 2 * dev, "rsi": technical.rsi(c), "macd": line, "sig": sig}


def ends(at: pd.Timestamp, frame: str, stock: bool) -> float:
    """Sham qachon yopiladi (unix)."""
    from .miniapp import close_time
    if not stock:
        return at.timestamp() + FRAMES[frame][2]
    day = at.date() + dt.timedelta(days=4 if frame == "1wk" else 0)
    shut = dt.datetime.combine(day, close_time(day), NEW_YORK).timestamp()
    return shut if frame in ("1d", "1wk") else min(at.timestamp() + FRAMES[frame][2], shut)


def is_stock(t: str) -> bool:
    return not t.endswith(("-USD", "=F"))


def pack_time(i: pd.Timestamp, frame: str) -> str | int:
    return str(i.date()) if frame in ("1d", "1wk") else int(i.timestamp()) + SHIFT


def pack(h: pd.DataFrame, ind: dict[str, pd.Series], frame: str, n: int) -> dict:
    """Oxirgi n ta sham va chiziqlar, ilova chizadigan ko'rinishda."""
    digits = 2 if float(h["Close"].iloc[-1]) >= 5 else 4
    num = lambda s, d: [None if pd.isna(v) else round(float(v), d) for v in s.tail(n)]  # noqa: E731
    when = [pack_time(i, frame) for i in h.index[-n:]]
    return {"d": digits, "time": when, **{k: num(h[c], digits) for k, c in zip("ohlc", COLS)}, "v": [int(v) for v in h["Volume"].tail(n)],
            **{k: num(s, 1 if k == "rsi" else digits + (k in ("macd", "sig")) * 2) for k, s in ind.items()}}


# ---------- botning o'qigani ----------
def crossed(a: pd.Series, b: pd.Series, ago: int) -> int:
    """Oxirgi ago ta shamda a chizig'i b ni kesib o'tganmi: +1 yuqoriga, -1 pastga, 0 yo'q."""
    up = (a > b)[a.notna() & b.notna()].tail(ago + 1)
    if len(up) < 2 or up.iloc[0] == up.iloc[-1]:
        return 0
    return 1 if up.iloc[-1] else -1


def read(h: pd.DataFrame, ind: dict[str, pd.Series], open_bar: bool) -> dict:
    """Bot grafikda nimani ko'ryapti: [kalit, rang, qiymatlar]. Gaplari web.html dagi TX da."""
    s, out = taymfreym.study(h), []
    p, a = s["price"], s["atr"]
    add = lambda k, tone, *v: out.append([k, tone, [str(x) for x in v]])  # noqa: E731
    money = lambda x: f"{x:,.2f}" if x >= 5 else f"{x:.4f}"  # noqa: E731
    add({taymfreym.UP: "v_up", taymfreym.DOWN: "v_dn", taymfreym.SIDE: "v_sd"}[s["trend"]], {taymfreym.UP: "up", taymfreym.DOWN: "down", taymfreym.SIDE: "mid"}[s["trend"]])
    known = [n for n in SMAS if not pd.isna(ind[f"s{n}"].iloc[-1])]
    above = [n for n in known if p > ind[f"s{n}"].iloc[-1]]
    below = [n for n in known if n not in above]
    if above:
        add("v_ab", "up", ", ".join(map(str, above)))
    if below:
        add("v_bl", "down", ", ".join(map(str, below)))
    if x := crossed(ind["s50"], ind["s200"], 10):
        add("v_gold" if x > 0 else "v_dead", "up" if x > 0 else "down")
    r = s["rsi"]
    add("v_rh" if r > 70 else "v_rl" if r < 30 else "v_rm", "mid" if r > 70 or r < 30 else "dim", f"{r:.0f}")
    x = crossed(ind["macd"], ind["sig"], 3)
    add(("v_mxu" if x > 0 else "v_mxd") if x else "v_mu" if s["macd"] else "v_md", "up" if s["macd"] else "down")
    if s["vol"]:
        add("v_vh" if s["vol"] >= 1.2 else "v_vl" if s["vol"] < 0.8 else "v_vm", "dim", f"{s['vol']:.0%}")
    if s["squeeze"]:
        add("v_sq", "mid")
    if s["sup"]:
        add("v_sn" if p - s["sup"][0][0] <= a else "v_s", "up" if p - s["sup"][0][0] <= a else "dim", money(s["sup"][0][0]), f"{1 - s['sup'][0][0] / p:.1%}")
    if s["res"]:
        add("v_rn" if s["res"][0][0] - p <= a else "v_r", "mid" if s["res"][0][0] - p <= a else "dim", money(s["res"][0][0]), f"{s['res'][0][0] / p - 1:.1%}")
    if s["shape"]:
        add("v_sh", {1: "up", -1: "down"}[s["shape"][1]], tr(s["shape"][0]))
    done = h.iloc[:-1] if open_bar else h       # sham shakli faqat yopilgan shamdan: ochig'i hali o'zgaradi
    if c := taymfreym.candle(done, float(technical.atr(done).iloc[-1])):
        add("v_cn", {1: "up", 0: "dim", -1: "down"}[c[1]], tr(c[0]))
    return {"score": s["score"], "see": out, "sup": [round(x, 4) for x, _ in s["sup"]], "res": [round(x, 4) for x, _ in s["res"]]}


# ---------- g'oyalar: bot o'zi chizgan chiziqlar ----------
WINDOW, NEAR = 180, 0.5         # chiziqlar izlanadigan oxirgi shamlar; chiziqqa "tekkan" deb olinadigan masofa, ATR


def beside(x: pd.DataFrame, points: list, line: dict, a: float, up: bool) -> dict | None:
    """Kanalning ikkinchi cheti: line ga parallel, qarama-qarshi tomondagi burilishlardan o'tadi. Kamida ikki nuqta tekkan, ko'pi bilan bittasi chiqib ketgan bo'lsin,
    yopilish narxi ham uni buzmagan bo'lsin (ko'pi bilan 3 sham, oxirgi 20 shamda umuman)."""
    k, side, best, c = line["k"], 1 if up else -1, None, x["Close"].to_numpy()
    off = [(i, y - k * i) for i, y in points if i >= line["x"] - 15]
    for _, b in off:
        hits = [i for i, v in off if abs(v - b) <= NEAR * a]
        out = sum(side * (v - b) < -NEAR * a for _, v in off)
        rank = (len(hits), -side * b)
        bad = [i for i in range(hits[0], len(c)) if side * (c[i] - k * i - b) < -NEAR * a]
        if out <= 1 and len(bad) <= 3 and (not bad or bad[-1] < len(c) - 20) and len(hits) >= 2 and hits[-1] - hits[0] >= 10 and (best is None or rank > best[0]):
            best = rank, {"k": k, "x": hits[0], "y": b + k * hits[0], "hits": hits}
    return best and best[1]


def broken(x: pd.DataFrame, points: list, a: float, up: bool, ago: int = 10) -> dict | None:
    """Oxirgi 10 shamda yopilish bilan yorib o'tilgan chiziq. up: cho'qqilar chizig'i yuqoriga, aks holda tublar chizig'i pastga."""
    old = taymfreym.trendline(x.iloc[:-ago], [q for q in points if q[0] < len(x) - ago - 4], a, not up)
    if not old or len(old["hits"]) < 3 or (old["k"] >= 0 if up else old["k"] <= 0):        # faqat trendga qarshi yorilish: tushuvchi chiziq yuqoriga, ko'tariluvchi chiziq pastga
        return None
    side, c, now = 1 if up else -1, x["Close"], old["now"] + old["k"] * ago
    return old if side * (c.iloc[-ago - 1] - old["now"]) < 0 and side * (c.iloc[-1] - now) > 0.25 * a else None


def figure(low: dict | None, high: dict | None, a: float, last: int) -> str:
    """Ikki chiziqdan shakl nomi."""
    tilt = lambda ln: 0 if abs(ln["k"] * 40 / a) < 1 else 1 if ln["k"] > 0 else -1  # noqa: E731
    at = lambda ln, x: ln["y"] + ln["k"] * (x - ln["x"])  # noqa: E731
    if not (low and high):
        return "none" if not (low or high) else ("lup" if tilt(low) > 0 else "lsup") if low else ("hdn" if tilt(high) < 0 else "hres")
    x0, t, b = max(low["x"], high["x"]), tilt(high), tilt(low)
    r = (at(high, last) - at(low, last)) / max(at(high, x0) - at(low, x0), 1e-9)
    if 0.75 <= r <= 1.33:
        return {1: "cup", -1: "cdn", 0: "box"}[t if t == b else 0 if t + b == 0 else t + b]
    if r > 1.33:
        return "wide"
    return {(0, 1): "tup", (-1, 0): "tdn", (-1, -1): "wdn", (1, 1): "wup"}.get((t, b), "tsym")


TONE = {"cup": "up", "lup": "up", "tup": "up", "wdn": "up", "bup": "up", "cdn": "down", "hdn": "down", "tdn": "down", "wup": "down", "bdn": "down"}


def ideas(h: pd.DataFrame, frame: str, moving: bool) -> dict:
    """{k: shakl, lines: [{s: sup/res, pts: [[vaqt, narx]]}], say: [kalit, rang, qiymatlar]}. Faqat yopilgan shamlardan: ochig'i chiziqni sakratmasin."""
    done = h.iloc[:-1] if moving else h
    x, a, p = done.tail(WINDOW), float(technical.atr(done).iloc[-1]), float(h["Close"].iloc[-1])
    lows, highs = taymfreym.swings(x)
    last = len(x) - 1 + moving          # oxirgi (ochiq bo'lsa ham) shamning x dagi o'rni
    at = lambda ln: ln["y"] + ln["k"] * (last - ln["x"])  # noqa: E731
    fits = lambda lo, hi: bool(lo and hi and 0 < at(lo) <= p + NEAR * a and at(hi) >= p - NEAR * a)  # noqa: E731
    touch = lambda q: len(q[0]["hits"]) + len(q[1]["hits"])  # noqa: E731
    low, high = taymfreym.trendline(x, lows, a, True), taymfreym.trendline(x, highs, a, False)
    # alohida topilgan ikki chiziq yoki bittasi va unga parallel cheti: ko'proq nuqta tekkani. Bir-biridan uzoqlashayotgan juftlik shakl emas
    pairs = [q for q in ((low, high), (low, low and beside(x, highs, low, a, False)), (high and beside(x, lows, high, a, True), high)) if fits(*q) and figure(*q, a, last) != "wide"]
    pair = max(pairs, key=touch, default=None)
    up, dn = broken(x, highs, a, True), broken(x, lows, a, False)
    if pair and (min(len(ln["hits"]) for ln in pair) >= 3 or not (up or dn)):
        (low, high), kind = pair, figure(*pair, a, last)
    elif up or dn:
        kind, low, high = ("bup", None, up) if up else ("bdn", dn, None)
    else:
        # yolg'iz chiziq narxdan 6 ATR dan uzoq bo'lsa, hozir ahamiyati yo'q
        one = max([ln for ln, ok in ((low, low and max(0, p - 6 * a) < at(low) <= p + NEAR * a), (high, high and p - NEAR * a <= at(high) <= p + 6 * a)) if ok], key=lambda ln: (len(ln["hits"]), -abs(at(ln) - p)), default=None)
        low, high = low if one is low else None, high if one is high else None
        kind = figure(low, high, a, last)
    digits = 2 if p >= 5 else 4
    money = lambda v: f"{v:,.{digits}f}"  # noqa: E731
    when = lambda i: pack_time(h.index[len(done) - len(x) + i], frame)  # noqa: E731
    lines = [{"s": s, "pts": [[when(i), round(ln["y"] + ln["k"] * (i - ln["x"]), digits)] for i in dict.fromkeys([*ln["hits"], last])]}
             for s, ln in (("sup", low), ("res", high)) if ln]
    say = [["i_" + kind, TONE.get(kind, "mid"), []]]
    if n := [str(len(ln["hits"])) for ln in (high, low) if ln]:
        say.append(["i_hit2" if len(n) == 2 else "i_hit1", "dim", n])
    if any(len(ln["hits"]) < 3 for ln in (low, high) if ln):
        say.append(["i_weak", "dim", []])
    down, above = taymfreym.zones(lows + highs, p, a)
    hi = None if kind == "bup" else at(high) if high else above[0][0] if above else None
    lo = None if kind == "bdn" else at(low) if low else down[0][0] if down else None
    if kind == "bup":
        say.append(["i_bupx", "mid", [money(at(high))]])
    if kind == "bdn":
        say.append(["i_bdnx", "mid", [money(at(low))]])
    if hi:
        goal = taymfreym.zones(lows + highs, max(hi, p) + a / 2, a)[1]
        say.append(["i_up", "up", [money(hi), money(goal[0][0])]] if goal else ["i_up0", "up", [money(hi)]])
    if lo:
        goal = taymfreym.zones(lows + highs, min(lo, p) - a / 2, a)[0]
        say.append(["i_dn", "down", [money(lo), money(goal[0][0])]] if goal else ["i_dn0", "down", [money(lo)]])
    return {"k": kind, "lines": lines, "say": say}


KINDS = {"cup": "ko'tariluvchi kanal", "cdn": "tushuvchi kanal", "box": "yon kanal", "tup": "ko'tariluvchi uchburchak", "tdn": "tushuvchi uchburchak", "tsym": "simmetrik uchburchak",
         "wdn": "tushuvchi pona", "wup": "ko'tariluvchi pona", "lup": "ko'tariluvchi tayanch chizig'i", "lsup": "tayanch chizig'i", "hdn": "tushuvchi qarshilik chizig'i",
         "hres": "qarshilik chizig'i", "bup": "tushuvchi chiziq yuqoriga yorib o'tilgan", "bdn": "ko'tariluvchi chiziq pastga yorib o'tilgan", "none": "aniq shakl yo'q"}


def idea_facts(d: dict) -> list[str]:
    """AI uchun: bot chizgan shakl va chiziqlarning oxirgi shamdagi qiymati."""
    return [f"Bot chizgan shakl: {KINDS[d['k']]}"] + [f"{'Pastki' if ln['s'] == 'sup' else 'Yuqori'} chiziq hozir: {ln['pts'][-1][1]}" for ln in d["lines"]]


async def view(bd: dict, q: dict) -> tuple[str, str, dict, dict, bool]:
    t, frame = symbol(str(q["t"])), str(q.get("f") or "1d")
    if frame not in FRAMES:
        raise ValueError(frame)
    x = await bars(bd, t, frame)
    if len(x["h"]) < 40:
        raise data.DataError(f"{t}: grafik uchun narx tarixi yetarli emas")
    return t, frame, x, lines(x["h"]), time.time() < ends(x["h"].index[-1], frame, is_stock(t))


def answer(t: str, frame: str, x: dict, ind: dict, moving: bool, n: int) -> dict:
    from .miniapp import session
    live = session(dt.datetime.now(dt.timezone.utc))["open"] if is_stock(t) else bool(x["at"] and time.time() - x["at"] < 1800)
    c = x["h"]["Close"]
    return {"t": t, "f": frame, "bars": pack(x["h"], ind, frame, n), "bot": read(x["h"], ind, moving), "ideas": ideas(x["h"], frame, moving), "p": round(float(c.iloc[-1]), 4),
            "at": x["at"], "live": live, "late": x["late"], "moving": moving}


# ---------- ilova so'rovlari ----------
async def chart(bot: object, bd: dict, uid: str, q: dict) -> dict:
    return answer(*await view(bd, q), BARS) | {"name": tr(news.MARKET.get(symbol(str(q["t"])), ""))}


async def tick(bot: object, bd: dict, uid: str, q: dict) -> dict:
    """Faqat oxirgi shamlar: ilova grafikni qayta chizmasdan shamni qimirlatadi."""
    return answer(*await view(bd, q), TAIL)


ASK = """{t} grafigini ({frame} shamlar) boshlovchi investorga {til} tushuntir: narx hozir qayerda, indikatorlar bir-birini tasdiqlayaptimi yoki yo'qmi,
keyingi shamlarda qaysi narx darajasini kuzatish kerak. 6-8 gap. Faqat quyidagi raqamlarga tayan. Kafolat berma, "sotib ol" yoki "sot" dema.
{state}
<grafik>
{facts}
</grafik>"""
NAMES = {"15m": "15 daqiqalik", "1h": "soatlik", "4h": "4 soatlik", "1d": "kunlik", "1wk": "haftalik"}


async def chart_ai(bot: object, bd: dict, uid: str, q: dict) -> dict:
    """AI rasmga emas, shamlarning o'ziga qaraydi: oxirgi 40 sham va hamma ko'rsatkich raqam bilan beriladi."""
    t, frame, x, ind, moving = await view(bd, q)
    s, last = taymfreym.study(x["h"]), pack(x["h"], ind, frame, 40)
    if frame not in ("1d", "1wk"):
        last["time"] = [dt.datetime.fromtimestamp(v, dt.timezone.utc).strftime("%d.%m %H:%M") for v in last["time"]]
    rows = ["vaqt ochilish yuqori past yopilish hajm"] + [" ".join(map(str, r)) for r in zip(*(last[k] for k in ("time", "o", "h", "l", "c", "v")))]
    now = {k: last[k][-1] for k in ind}
    facts = "\n".join([*rows, f"Oxirgi shamdagi ko'rsatkichlar (s: SMA, bu va bl: Bollinger, sig: MACD signali): {json.dumps(now)}",
                       f"Trend: {s['trend']}. Texnik ball: {s['score']}/100. ATR: {s['atr']:.4g}",
                       "Tayanch: " + (", ".join(f"{v:.4g}" for v, _ in s["sup"]) or "yo'q") + ". Qarshilik: " + (", ".join(f"{v:.4g}" for v, _ in s["res"]) or "yo'q"), *idea_facts(ideas(x["h"], frame, moving))])
    state = "Oxirgi sham hali yopilmagan, u o'zgarishi mumkin." if moving else "Hamma sham yopilgan."
    return {"a": await ai.ask(ASK.format(t=t, frame=NAMES[frame], til=ai.YOZUV[ai.LANG.get()].lower(), state=state, facts=facts))}


API = {f.__name__: f for f in (chart, tick, chart_ai)}
