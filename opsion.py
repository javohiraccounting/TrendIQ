"""35-versiya: opsion bo'limi. /opsion AAPL: zanjir, kutilgan tebranish va botning o'z rejasiga (kirish, stop, TP1) bog'langan g'oyalar.

Faqat egasi va u ruxsat bergan akkauntlarga ochiq, kanalga hech qachon chiqmaydi: AAOIFI 21-standarti aksiyaga opsion tuzishni taqiqlaydi.
Narxlar Yahoo'dan (kechikishi mumkin), IV va greklar shu narxdan Blek-Shoulz formulasi bilan hisoblanadi. Hisob qismi Telegramga bog'liq emas.
Sotib olish ask, sotish bid narxida hisoblanadi: bu ehtiyotkor tomoni. Komissiya va dividend hisobga olinmagan.
"""
from __future__ import annotations

import asyncio
import datetime as dt
import io
import logging
import math
import time
from statistics import NormalDist
from zoneinfo import ZoneInfo

from telegram import InlineKeyboardButton as Btn, InlineKeyboardMarkup as Kb, Update
from telegram.constants import ChatAction, ParseMode

from . import app as A, charts, data, scan, signallar as S, taymfreym, technical
from .report import usd
from .til import tr

log = logging.getLogger(__name__)
URL = "https://query1.finance.yahoo.com/v7/finance/options/"
NY = ZoneInfo("America/New_York")
N = NormalDist().cdf
LOT, TTL = 100, 60                  # bitta shartnomadagi aksiya; zanjir shuncha soniya saqlanadi
DAYS, AIM = (25, 75), 45            # muddat oralig'i va maqsad, kun. Bu va pastdagi chegaralar bizning tanlov
MIN_OI, MAX_GAP = 100, 0.15         # ochiq pozitsiya va ask-bid farqi (o'rta narxdan ulush). $0.10 gacha farq har doim mumkin
ATM = 0.10                          # IV faqat narxdan shuncha (ulush) uzoqlikdagi straykdan olinadi: chuqur straykniki ma'nosiz
GOOD = 1.5                          # "bot tanlovi" uchun foyda/zarar
LIQUID = ("SPY", "QQQ", "AAPL", "NVDA", "AMZN", "MSFT", "TSLA", "AMD")
CALL, SPREAD, CSP, COVER, GUARD = "call", "spred", "put", "qoplama", "himoya"
NAMES = {CALL: "Call sotib olish", SPREAD: "Call spred", CSP: "Pul bilan ta'minlangan put sotish", COVER: "Qoplangan call sotish", GUARD: "Himoya puti"}
LEVEL = {CALL: 2, SPREAD: 2, CSP: 3, COVER: 1, GUARD: 2}        # IBKR opsion ruxsati darajasi
HALOL = "☪️ AAOIFI 21-standarti (3/13) bo'yicha aksiyaga opsion tuzish mumkin emas. Shuning uchun bu bo'lim kanalga chiqmaydi va mehmonlarga yopiq."
NO_MOVE = "Opsion narxlari hozir olinmadi, birozdan keyin urinib ko'ring"


# ---------- formula ----------
def d12(s: float, k: float, t: float, v: float, r: float) -> tuple[float, float]:
    d1 = (math.log(s / k) + (r + v * v / 2) * t) / (v * math.sqrt(t))
    return d1, d1 - v * math.sqrt(t)


def price(kind: str, s: float, k: float, t: float, v: float, r: float) -> float:
    """Blek-Shoulz narxi, bir aksiyaga. kind: C yoki P."""
    if t <= 0 or v <= 0:
        return max(s - k, 0.0) if kind == "C" else max(k - s, 0.0)
    a, b = d12(s, k, t, v, r)
    call = s * N(a) - k * math.exp(-r * t) * N(b)
    return call if kind == "C" else call - s + k * math.exp(-r * t)


def delta(kind: str, s: float, k: float, t: float, v: float, r: float) -> float:
    x = N(d12(s, k, t, v, r)[0])
    return x if kind == "C" else x - 1


def theta(kind: str, s: float, k: float, t: float, v: float, r: float) -> float:
    """Bir kunda yo'qoladigan qiymat, bir aksiyaga."""
    return price(kind, s, k, max(t - 1 / 365, 0), v, r) - price(kind, s, k, t, v, r)


def implied(kind: str, p: float, s: float, k: float, t: float, r: float) -> float | None:
    """Narxdan kelib chiqadigan yillik tebranish (IV)."""
    lo, hi = 0.01, 5.0
    if not price(kind, s, k, t, lo, r) < p < price(kind, s, k, t, hi, r):
        return None
    for _ in range(60):
        m = (lo + hi) / 2
        lo, hi = (m, hi) if price(kind, s, k, t, m, r) < p else (lo, m)
    return (lo + hi) / 2


def above(x: float, s: float, t: float, v: float, r: float) -> float:
    """Muddat oxirida narx x dan yuqori bo'lish ehtimoli, bozor kutayotgan tebranish bo'yicha."""
    return N(d12(s, x, t, v, r)[1]) if x > 0 else 1.0


def realized(h: object, days: int = 30) -> float | None:
    """Aksiyaning haqiqiy yillik tebranishi (HV), oxirgi 30 savdo kuni."""
    c = [] if h is None else [float(x) for x in h["Close"].tail(days + 1)]
    if len(c) < days + 1:
        return None
    x = [math.log(b / a) for a, b in zip(c, c[1:])]
    m = sum(x) / len(x)
    return math.sqrt(sum((y - m) ** 2 for y in x) / (len(x) - 1) * 252)


# ---------- Yahoo zanjiri ----------
def ask_yahoo(t: str, exp: int | None = None) -> dict:
    """Bitta muddatning zanjiri va hamma muddatlar ro'yxati."""
    from yfinance.data import YfData
    r = YfData().get_raw_json(URL + t, params={"date": exp} if exp else {})
    got = (r.get("optionChain") or {}).get("result") or []
    if not got or not got[0].get("expirationDates"):
        raise data.DataError(f"{t}: opsioni topilmadi")
    x, q = got[0], got[0].get("quote") or {}
    return {"exps": x["expirationDates"], "spot": data.f(q.get("regularMarketPrice")), "earn": q.get("earningsTimestampStart") or q.get("earningsTimestamp"),
            "at": q.get("regularMarketTime") or 0, "sets": x.get("options") or []}


def closes(exp: int) -> float:
    """Muddat tugaydigan payt: o'sha kuni Nyu-York vaqti bilan 16:00. Yahoo sanani UTC yarim tunda beradi."""
    return dt.datetime.combine(dt.datetime.fromtimestamp(exp, dt.timezone.utc).date(), dt.time(16), NY).timestamp()


def day(exp: float) -> dt.date:
    return dt.datetime.fromtimestamp(exp, dt.timezone.utc).date()


def monthly(d: dt.date) -> bool:
    """Oyning uchinchi jumasi (bayram bo'lsa payshanba): odatda eng ko'p savdo shu muddatda."""
    return d.weekday() == 4 and 15 <= d.day <= 21 or d.weekday() == 3 and 14 <= d.day <= 20 and not scan.trading_day(d + dt.timedelta(days=1))


def choose(exps: list[int], now: float) -> int:
    """45 kunga eng yaqin oylik muddat. Bo'lmasa haftalik, u ham bo'lmasa oraliqqa eng yaqini."""
    left = lambda e: (closes(e) - now) / 86400  # noqa: E731
    live = [e for e in exps if left(e) > 0]
    if not live:
        raise data.DataError(NO_MOVE)
    fit = [e for e in live if DAYS[0] <= left(e) <= DAYS[1]]
    return min([e for e in fit if monthly(day(e))] or fit or live, key=lambda e: abs(left(e) - AIM))


def rows(raw: list[dict], kind: str, spot: float, t: float, r: float, now: float) -> list[dict]:
    """Strayklar: bid, ask, o'rta narx, IV, delta va likvidligi. Narxi yo'q strayk tushib qoladi."""
    out, known = [], any((x.get("openInterest") or 0) > 0 for x in raw)
    for x in raw:
        k, bid, ask, last = (data.f(x.get(n)) or 0.0 for n in ("strike", "bid", "ask", "lastPrice"))
        if x.get("contractSize", "REGULAR") != "REGULAR" or not k:       # bo'linish yoki qo'shilishdan keyingi nostandart shartnoma
            continue
        live = 0 < bid < ask
        if not live:
            if bid or ask or last <= 0 or now - (x.get("lastTradeDate") or 0) > 4 * 86400:      # bid 0: uni sotib bo'lmaydi
                continue
            bid = ask = last            # birja yopiq paytda Yahoo bid/ask ni bermasligi mumkin: oxirgi savdo narxi
        mid, oi = (bid + ask) / 2, int(x.get("openInterest") or 0)
        v = implied(kind, mid, spot, k, t, r)
        if not v:
            continue
        out.append({"kind": kind, "k": k, "bid": bid, "ask": ask, "mid": mid, "iv": v, "d": delta(kind, spot, k, t, v, r), "oi": oi, "live": live,
                    "ok": ask - bid <= max(0.10, MAX_GAP * mid) and (oi >= MIN_OI or not known)})
    return sorted(out, key=lambda x: x["k"])


def chain(raw: dict, exp: int, r: float, now: float) -> dict:
    """Hisoblangan zanjir. iv: joriy narxga eng yaqin straykdagi IV, move: shu muddatgacha kutilgan tebranish, dollarda."""
    spot, left = raw["spot"], closes(exp) - now
    part = next((x for x in raw["sets"] if x.get("expirationDate") == exp), None)
    if not spot or not part or left <= 0:
        raise data.DataError(NO_MOVE)
    t = max(left, 3600) / 86400 / 365
    c, p = rows(part.get("calls") or [], "C", spot, t, r, now), rows(part.get("puts") or [], "P", spot, t, r, now)
    if not c and not p:
        raise data.DataError(NO_MOVE)
    close = [[o for o in x if abs(o["k"] / spot - 1) <= ATM] for x in (c, p)]
    firm = [[o for o in x if o["ok"]] for x in close]
    pick = [min(x, key=lambda o: (abs(o["k"] - spot), o["k"])) for x in (firm if any(firm) else close) if x]       # savdosi kam straykning narxi IV ni buzadi
    iv = sum(o["iv"] for o in pick) / len(pick) if pick else None
    span = None                         # savdosi yetarli strayk yo'q: IV faqat taxmin, bid va ask bergan oralig'i bilan
    if pick and not any(firm):
        ends = [[implied(o["kind"], o[x], spot, o["k"], t, r) for o in pick] for x in ("bid", "ask")]
        span = (min((v for v in ends[0] if v), default=0.0) if all(ends[0]) else 0.0, max((v for v in ends[1] if v), default=iv))
    today = dt.datetime.fromtimestamp(now, NY).date()
    return {"spot": spot, "exp": exp, "exps": raw["exps"], "t": t, "days": max((day(exp) - today).days, 1), "r": r, "calls": c, "puts": p, "iv": iv, "span": span, "move": spot * iv * math.sqrt(t) if iv else None,
            "earn": raw["earn"], "at": raw["at"], "old": not any(o["live"] for o in c + p)}


# ---------- g'oyalar ----------
def worth(legs: list[tuple], shares: int, spot: float, x: float, ch: dict, left: float) -> float:
    """Narx x bo'lganda natija, dollarda. left: muddatgacha qolgan qism, 1 - bugun, 0 - oxirgi kun. IV o'zgarmaydi deb olinadi."""
    return sum(side * (price(o["kind"], x, o["k"], ch["t"] * left, o["iv"], ch["r"]) - p) * LOT for side, o, p in legs) + shares * (x - spot)


def near(xs: list[dict], k: float) -> dict | None:
    return min(xs, key=lambda o: abs(o["k"] - k), default=None)


def idea(kind: str, legs: list[tuple], ch: dict, loss: float | None, gain: float | None, even: float, chance: float, goal: float, stop: float | None, shares: int = 0) -> dict:
    half = lambda x: worth(legs, shares, ch["spot"], x, ch, 0.5)  # noqa: E731
    up, down = half(goal), half(stop) if stop else None
    return {"kind": kind, "legs": legs, "shares": shares, "loss": loss, "gain": gain, "even": even, "chance": chance, "goal": goal, "stop": stop, "up": up, "down": down,
            "cash": sum(side * p for side, _, p in legs) * LOT, "rr": gain / loss if gain and loss else up / -down if down and down < 0 < up else None}


def ideas(ch: dict, plan: dict | None, avoid: bool, hold: float = 0) -> list[dict]:
    """Likvid strayklardan tuzilgan g'oyalar. hold: qo'ldagi aksiya soni. Maqsad: rejadagi TP1, reja bo'lmasa kutilgan tebranish chegarasi."""
    s, out = ch["spot"], []
    if not ch["iv"]:
        return out
    calls, puts = [o for o in ch["calls"] if o["ok"]], [o for o in ch["puts"] if o["ok"]]
    goal = plan["tp1"] if plan and plan["tp1"] > s else s + ch["move"]
    stop = plan["stop"] if plan and plan["stop"] < s else None
    low = stop or s - ch["move"]
    odds = lambda x: above(x, s, ch["t"], ch["iv"], ch["r"])  # noqa: E731
    if not avoid:
        a = near([o for o in calls if o["k"] <= s * 1.02], s)
        b = near([o for o in calls if a and o["k"] > a["k"]], goal)
        if a and b and abs(a["k"] / s - 1) <= 0.06:
            debit, wide = a["ask"] - b["bid"], b["k"] - a["k"]
            if 0 < debit < wide:
                out.append(idea(SPREAD, [(1, a, a["ask"]), (-1, b, b["bid"])], ch, debit * LOT, (wide - debit) * LOT, a["k"] + debit, odds(a["k"] + debit), goal, low))
        c = min((o for o in calls if 0.45 <= o["d"] <= 0.80), key=lambda o: abs(o["d"] - 0.60), default=None)
        if c:
            out.append(idea(CALL, [(1, c, c["ask"])], ch, c["ask"] * LOT, None, c["k"] + c["ask"], odds(c["k"] + c["ask"]), goal, low))
        top = min(plan["entry"], s) if plan else s - ch["move"] / 2
        q = max((o for o in puts if o["k"] <= top and -0.45 <= o["d"] <= -0.10), key=lambda o: o["k"], default=None)
        if q:
            net = q["k"] - q["bid"]
            out.append(idea(CSP, [(-1, q, q["bid"])], ch, net * LOT, q["bid"] * LOT, net, odds(net), goal, low))
    if hold >= LOT:
        c = near([o for o in calls if o["k"] >= goal * 0.995 and o["d"] >= 0.08], goal)
        if c:
            out.append(idea(COVER, [(-1, c, c["bid"])], ch, (s - c["bid"]) * LOT, (c["k"] - s + c["bid"]) * LOT, s - c["bid"], odds(s - c["bid"]), goal, low, LOT))
        q = near([o for o in puts if o["k"] < s and o["d"] <= -0.08], low)
        if q:
            out.append(idea(GUARD, [(1, q, q["ask"])], ch, (s - q["k"] + q["ask"]) * LOT, None, s + q["ask"], odds(s + q["ask"]), goal, low, LOT))
    return out


def best(xs: list[dict], st: str, limit: float | None) -> str:
    """Bot tanlovi: aksiyaning o'zida tasdiqlangan signal bo'lsa, foyda/zarari yetarli va xavf chegarasiga sig'adigan birinchi g'oya."""
    return next((x["kind"] for x in xs if st == S.ZONE and x["kind"] in (SPREAD, CALL) and (x["rr"] or 0) >= GOOD and (not limit or x["loss"] <= limit)), "")


# ---------- matn ----------
def k_(x: float) -> str:
    return f"{x:g}"


def money(x: float) -> str:
    return f"{'+' if x > 0 else '-' if x < 0 else ''}${abs(x):,.0f}"


def d_(x: dt.date) -> str:
    return f"{x:%d.%m.%Y}"


def leg(side: int, o: dict, p: float) -> str:
    return f"{'Sotib olish' if side > 0 else 'Sotish'}: <b>{k_(o['k'])} {'call' if o['kind'] == 'C' else 'put'}</b>, narxi {usd(p)}"


def block(x: dict, ch: dict, cap: float, limit: float | None, lots: int, star: bool, cost: float | None) -> list[str]:
    """Bitta g'oya, bitta shartnoma uchun."""
    kind, s, o = x["kind"], ch["spot"], x["legs"][0][1]
    L = ["", f"{'⭐ ' if star else '▫️ '}<b>{NAMES[kind]}</b>" + (" · bot tanlovi" if star else ""), *(leg(*v) for v in x["legs"])]
    if kind in (SPREAD, CALL):
        L.append(f"To'lov va eng katta zarar: <b>${x['loss']:,.0f}</b>")
        L.append(f"Eng katta foyda: <b>${x['gain']:,.0f}</b>, foyda/zarar {x['rr']:.1f}" + (", ya'ni foydasi zararidan kichik" if x["rr"] < 1 else "") if x["gain"] else "Eng katta foyda: cheklanmagan")
        L.append(f"Zararsizlik narxi: {usd(x['even'])} ({x['even'] / s - 1:+.1%}), ehtimoli taxminan {x['chance']:.0%}")
        L.append(f"Muddat yarmida: {usd(x['goal'])} da {money(x['up'])}, {usd(x['stop'])} da {money(x['down'])}")
        if kind == CALL:
            L.append(f"Vaqt yeyishi: kuniga ${-theta('C', s, o['k'], ch['t'], o['iv'], ch['r']) * LOT:,.0f} atrofida")
        if limit:
            n = int(limit // x["loss"])
            L.append(f"Risk chegarangiz ${limit:,.0f}: {n} ta shartnoma" if n else f"⚠️ Risk chegarangiz ${limit:,.0f}: bitta shartnoma ham undan qimmat")
    elif kind == CSP:
        need = o["k"] * LOT
        L += [f"Olasiz: <b>${x['gain']:,.0f}</b>, {ch['days']} kunda {x['gain'] / need:.1%}", f"Majburiyat: narx {k_(o['k'])} dan past bo'lsa, 100 ta aksiyani {k_(o['k'])} dan olasiz. Sof narxi {usd(x['even'])} ({x['even'] / s - 1:+.1%})",
              f"Kerakli naqd pul: <b>${need:,.0f}</b>" + (", kapitalingizdan ko'p" if cap and need > cap else ""), f"Foyda bilan tugash ehtimoli taxminan {x['chance']:.0%}. Zarar katta bo'lishi mumkin: aksiya tushsa, siz ham tushasiz"]
    elif kind == COVER:
        L += [f"Olasiz: <b>${x['legs'][0][2] * LOT:,.0f}</b> har 100 ta aksiyaga, sizda {lots} ta shartnomaga yetadi", f"Majburiyat: narx {k_(o['k'])} dan oshsa, aksiyani {k_(o['k'])} dan sotasiz ({o['k'] / s - 1:+.1%}), undan yuqori foyda sizniki emas",
              "Aksiya tushsa, olingan pul zararning faqat bir qismini qoplaydi"]
        if cost and o["k"] < cost:
            L.append(f"⚠️ Strayk sotib olgan narxingizdan past: {usd(cost)}")
    else:
        L += [f"To'lov: <b>${x['legs'][0][2] * LOT:,.0f}</b> har 100 ta aksiyaga, sizda {lots} ta shartnomaga kerak", f"Hozirgi narxdan eng katta zarar: ${x['loss']:,.0f}, aksiya qancha tushmasin"]
    return L + [f"IBKR opsion ruxsati: {LEVEL[kind]}-daraja"]


STATE = {S.ZONE: "🟢 Aksiyada signal tasdiqlangan, kirish zonasida", S.CONF: "🔵 Aksiya zonada, tasdiq hali yo'q: kuting", S.NONE: "⚪️ Aksiyada hozir signal yo'q: pastdagilar faqat hisob, tavsiya emas",
         S.AVOID: "🔴 Bot bu aksiyani CHETLANG deydi, shuning uchun o'sishga g'oya berilmaydi"}


def text(t: str, ch: dict, xs: list[dict], view: dict, now: float) -> str:
    """view: {st, plan, hv, cap, limit, lots, cost}."""
    s, st, p, hv, e = ch["spot"], view["st"], view["plan"], view["hv"], day(ch["exp"])
    L = [f"🎛 <b>{t}: opsionlar</b>", f"Narx <b>{usd(s)}</b>, muddat <b>{d_(e)}</b> ({ch['days']} kun)", "",
         f"Bozor kutayotgan tebranish: ±{usd(ch['move'])} ({ch['move'] / s:.1%}), ya'ni {usd(s - ch['move'])} - {usd(s + ch['move'])}" if ch["iv"] else "IV hisoblanmadi: narxga yaqin straykda ishonchli bid va ask yo'q."]
    if not ch["iv"]:
        pass
    elif ch["span"]:
        L.append(f"⚠️ Bu taxmin: IV {ch['iv']:.0%}, lekin ask-bid farqi katta, aslida {ch['span'][0]:.0%} dan {ch['span'][1]:.0%} gacha bo'lishi mumkin" + (f". Haqiqiy tebranish {hv:.0%}" if hv else ""))
    elif hv:
        k = ch["iv"] / hv
        L.append(f"IV {ch['iv']:.0%}, haqiqiy tebranish {hv:.0%}: " + ("opsionlar qimmat" if k > 1.3 else "opsionlar arzon" if k < 0.9 else "opsionlar narxi odatdagidek"))
    else:
        L.append(f"IV {ch['iv']:.0%}")
    if ch["earn"] and now < ch["earn"] <= closes(ch["exp"]):
        L.append(f"⚠️ Hisobot {d_(day(ch['earn']))} da, muddat ichida: undan keyin IV keskin tushadi va sotib olingan opsion arzonlashadi")
    if ch["old"]:
        L.append("⚠️ Birja yopiq: bid va ask kelmadi, oxirgi savdo narxlari olindi")
    L += ["", STATE.get(st) or f"🟡 Kuting: aksiya {usd(p['entry'])} gacha tushsa, qayta hisoblang"]
    if p:
        L.append(f"Reja: kirish {usd(p['entry'])}, stop {usd(p['stop'])}, TP1 {usd(p['tp1'])}")
    star = best(xs, st, view["limit"])
    for x in xs:
        L += block(x, ch, view["cap"], view["limit"], view["lots"], x["kind"] == star, view["cost"])
    if not xs:
        L += ["", "Mos g'oya yo'q: " + (("bu muddatda savdosi yetarli strayk topilmadi. Boshqa muddatni bosing." if any(o["ok"] for o in ch["calls"] + ch["puts"]) else "bu muddatda birorta straykning savdosi yetarli emas, kirish va chiqish qimmatga tushadi. Hamma muddatda shunday bo'lsa, bu aksiyada opsion qilmagan ma'qul.") if st != S.AVOID or view["lots"] else "sizda 100 ta aksiya yo'q, himoya qiladigan narsa ham yo'q.")]
    elif st == S.ZONE and not star:
        L += ["", "Bot tanlovi yo'q: foyda/zarari 1.5 dan past yoki risk chegarangizdan qimmat."]
    L += ["", "Hammasi bitta shartnoma (100 ta aksiya) uchun. Limit buyurtma qo'ying. Muddat tugashidan oldin yoping: oxirgi kun pulli opsion o'zi aksiyaga aylanadi, sotilgan opsion esa undan oldin ham bajarilishi mumkin.",
          HALOL, "<i>Narxlar Yahoo'dan, kechikishi mumkin. Komissiya va dividend hisobga olinmagan. Avtomatik hisob, moliyaviy maslahat emas.</i>"]
    return "\n".join(L)


def table(t: str, ch: dict, n: int = 6) -> str:
    """Narx atrofidagi strayklar."""
    c, p = {o["k"]: o for o in ch["calls"]}, {o["k"]: o for o in ch["puts"]}
    ks = sorted({*c, *p})
    i = sum(k <= ch["spot"] for k in ks)
    cell = lambda o: f"{o['bid']:.2f}/{o['ask']:.2f}{' ' if o['ok'] else '!'}" if o else "-  "  # noqa: E731
    body = [f"{k_(k):>6} {cell(c.get(k)):>13} {cell(p.get(k)):>13}" for k in ks[max(i - n, 0):i + n]]
    more = [f"{k_(k):>6} {c[k]['d']:>6.2f} {c[k]['iv']:>5.0%} {c[k]['oi']:>8,}" if k in c else "" for k in ks[max(i - n, 0):i + n]]
    return "\n".join([f"🎛 <b>{t}: zanjir</b>, {d_(day(ch['exp']))}", f"Narx {usd(ch['spot'])}", "", "<b>Bid/ask</b>", "<pre>" + "\n".join([f"{tr('Strayk'):>6} {'Call':>12}  {'Put':>12} ", *body]) + "</pre>",
                      "<b>Call: delta, IV, ochiq pozitsiya</b>", "<pre>" + "\n".join(x for x in more if x) + "</pre>", "! belgisi: savdosi kam yoki ask-bid farqi katta, bunday straykdan chiqish qiyin.", HALOL])


TERMS = f"""🎛 <b>Opsion nima?</b>

<b>Call</b>: aksiyani kelishilgan narxda (strayk) sotib olish huquqi. Narx o'sishiga.
<b>Put</b>: aksiyani kelishilgan narxda sotish huquqi. Narx tushishiga yoki himoyaga.
<b>Shartnoma</b>: 100 ta aksiya. $2.50 turgan opsion $250 turadi.
<b>Muddat</b>: shu kundan keyin opsion yo'q bo'ladi. Aksiyani kutib o'tirsa bo'ladi, opsionni yo'q.
<b>IV</b>: bozor kutayotgan yillik tebranish. Baland bo'lsa opsion qimmat, hisobotdan keyin odatda keskin tushadi.
<b>Delta</b>: aksiya $1 o'zgarsa, opsion taxminan qancha o'zgarishi.
<b>Vaqt yeyishi</b>: narx joyida tursa ham opsion har kuni arzonlashadi, oxirgi oyda tezroq.

<b>Nimadan boshlash</b>
Sotib olingan call, put va call spredda eng katta zarar to'langan pul. Lekin uni to'liq yo'qotish oddiy hol.
Put sotishda zarar juda katta bo'lishi mumkin. Qoplanmagan call sotishda zarar cheksiz, bot uni hech qachon taklif qilmaydi.
IBKR'da opsion uchun alohida ruxsat kerak: Settings > Trading Permissions.

{HALOL}"""


# ---------- rasm ----------
def picture(t: str, x: dict, ch: dict) -> bytes:
    """Natija grafigi: muddat oxirida va muddat yarmida."""
    import matplotlib.pyplot as plt
    s, ks = ch["spot"], [o["k"] for _, o, _ in x["legs"]]
    lo, hi = min(s - 1.6 * ch["move"], x["stop"], *ks), max(s + 1.6 * ch["move"], x["goal"], *ks)
    lo, hi = max(lo - 0.04 * (hi - lo), 0.01), hi + 0.04 * (hi - lo)
    xs = sorted({lo + (hi - lo) * i / 200 for i in range(201)} | {k for k in ks if lo < k < hi})
    end, half = ([worth(x["legs"], x["shares"], s, v, ch, f) for v in xs] for f in (0.0, 0.5))
    fig, ax = plt.subplots(figsize=(9, 5.4), dpi=130, facecolor=charts.BG)
    ax.fill_between(xs, end, 0, where=[v >= 0 for v in end], interpolate=True, color="#00906f", alpha=0.14, lw=0)
    ax.fill_between(xs, end, 0, where=[v <= 0 for v in end], interpolate=True, color="#d6453d", alpha=0.14, lw=0)
    ax.plot(xs, end, color=charts.INK, lw=2.2, label=tr("Muddat oxirida"))
    ax.plot(xs, half, color=charts.S1, lw=1.8, ls=(0, (5, 3)), label=tr("Muddat yarmida"))
    ax.axhline(0, color=charts.MUTED, lw=1)
    charts.style(ax, f"{t}, {tr(NAMES[x['kind']])}, {d_(day(ch['exp']))}, $")
    marks = [(s, tr("Narx")), (x["goal"], "TP1" if x.get("tp") else tr("Yuqori chegara")), (x["stop"], "Stop" if x.get("tp") else tr("Pastki chegara")), (x["even"], tr("Zararsizlik"))]
    y0, y1 = min(*end, *half), max(*end, *half)
    ax.set_ylim(y0 - 0.08 * (y1 - y0), y1 + 0.34 * (y1 - y0))
    for i, (v, name) in enumerate(sorted(marks)):
        if lo <= v <= hi:
            ax.axvline(v, color=charts.MUTED, lw=1, ls=(0, (2, 3)), zorder=0.5)
            ax.annotate(f"{name} {v:,.2f}", (v, 0.97 - 0.06 * i), xycoords=("data", "axes fraction"), xytext=(4 if v < (lo + hi) / 2 else -4, 0), textcoords="offset points",
                        ha="left" if v < (lo + hi) / 2 else "right", va="center", fontsize=9.5, bbox={"fc": charts.BG, "ec": "none", "pad": 1})
    ax.set_xlim(lo, hi)
    ax.legend(loc="lower left", bbox_to_anchor=(0, 1.0), ncol=2, frameon=False, fontsize=10, borderaxespad=0.1)
    fig.tight_layout()
    buf = io.BytesIO()
    fig.savefig(buf, format="png")
    plt.close(fig)
    return buf.getvalue()


# ---------- bot ----------
async def raw_chain(bd: dict, t: str, exp: int | None) -> dict:
    """Yahoo javobi, 1 daqiqa saqlanadi."""
    kept, now = bd.setdefault("opsion", {}), time.monotonic()
    for k in [k for k, (at, _) in kept.items() if now - at > TTL]:
        del kept[k]
    if (t, exp) not in kept:
        try:
            kept[t, exp] = (now, await asyncio.to_thread(ask_yahoo, t, exp))
        except data.DataError:
            raise
        except Exception as e:          # yfinance har xil xato chiqaradi
            log.warning("opsion %s: %s", t, e)
            raise data.DataError(NO_MOVE) from None
    return kept[t, exp][1]


async def load(bd: dict, t: str, exp: int | None = None) -> dict:
    now, raw = time.time(), await raw_chain(bd, t, None)
    if exp not in raw["exps"]:          # eski xabardagi tugma: muddati o'tib ketgan
        exp = None
    exp = exp or choose(raw["exps"], now)
    if not any(x.get("expirationDate") == exp for x in raw["sets"]):
        raw = await raw_chain(bd, t, exp)
    return chain(raw, exp, await asyncio.to_thread(data.risk_free) or 0.04, now)


async def view_of(bd: dict, t: str, spot: float) -> dict:
    """Botning shu aksiya haqidagi fikri, qo'ldagi soni va risk chegarasi."""
    s = A.view(bd)
    x = S.load(s, t)
    try:
        h = (await asyncio.to_thread(data.histories, [t])).get(t)
    except Exception as e:
        log.warning("opsion tarixi %s: %s", t, e)
        h = None
    if not x:
        try:
            a = await A.analyse(t)
            x = S.build(a, dt.datetime.now(A.TASHKENT).date())
            h = a.company.history if h is None else h
        except data.NotStock:           # fond: hisoboti yo'q, faqat grafik
            tech = await asyncio.to_thread(technical.analyse, h)
            x = {"plan": tech and tech["plan"], "armed": False, "avoid": False}
        except data.DataError as e:
            log.warning("opsion tahlili %s: %s", t, e)
            x = {"plan": None, "armed": False, "avoid": False}
    conf = taymfreym.confirm(h) if h is not None and len(h) >= 40 else x.get("conf")
    own = [r for r in s.positions() if r["ticker"] == t and r["qty"] > 0]
    hold, cap = sum(r["qty"] for r in own), float(s.get("capital", "0"))
    return {"st": S.place(spot, x["plan"], x["armed"], x["avoid"], conf), "plan": x["plan"], "hv": realized(h), "hold": hold, "lots": int(hold // LOT), "cap": cap,
            "limit": cap * float(s.get("risk", "1")) / 100 or None, "cost": sum(r["qty"] * r["entry"] for r in own) / hold if hold else None}


async def full(bd: dict, t: str, exp: int | None) -> tuple[dict, dict, list[dict]]:
    ch = await load(bd, t, exp)
    v = await view_of(bd, t, ch["spot"])
    xs = ideas(ch, v["plan"], v["st"] == S.AVOID, v["hold"])
    for x in xs:
        x["tp"] = bool(v["plan"] and x["goal"] == v["plan"]["tp1"] and x["stop"] == v["plan"]["stop"])
    return ch, v, xs


def keys(t: str, ch: dict, xs: list[dict]) -> Kb:
    now, e = time.time(), ch["exp"]
    far = [x for x in ch["exps"] if 7 <= (closes(x) - now) / 86400 <= 400]
    months = [x for x in far if monthly(day(x))]
    show = sorted({*(months or far)[:6], e})
    chips = [Btn(("• " if x == e else "") + f"{day(x):%d.%m.%y}", callback_data=f"o:t:{t}:{x}") for x in show]
    pics = [Btn("📈 " + tr(NAMES[x["kind"]]), callback_data=f"o:g:{t}:{e}:{x['kind']}") for x in xs]
    return Kb([*([b] for b in pics), *(chips[i:i + 3] for i in range(0, len(chips), 3)), [Btn(tr("📋 Zanjir"), callback_data=f"o:z:{t}:{e}"), Btn(tr("📖 Opsion nima?"), callback_data="o:d")]])


async def home(update: Update, ctx: A.Ctx) -> None:
    """Tickersiz /opsion: qo'ldagi 100+ aksiyalar, tasdiqlangan signallar va eng likvidlari."""
    s, have = A.store(ctx), {}
    for r in s.positions():
        have[r["ticker"]] = have.get(r["ticker"], 0) + r["qty"]
    mine, go = sorted(t for t, q in have.items() if q >= LOT)[:8], [x["t"] for x in S.page(s, S.ZONE, 0)[0]][:8]
    L = ["🎛 <b>Opsionlar</b>", "Ticker yozing: <code>/opsion AAPL</code> yoki pastdagini bosing.", "",
         "Bot aksiyaning kirish, stop va TP1 rejasini oladi va shunga mos opsion g'oyalarini zarar, foyda va ehtimoli bilan hisoblaydi. Buyurtma bermaydi."]
    L += ["", f"Sizda 100 tadan ko'p: {', '.join(mine)}"] if mine else []
    L += ["", f"Hozir signali tasdiqlangan: {', '.join(go)}"] if go else []
    L += ["", HALOL]
    b = [Btn(t, callback_data=f"o:t:{t}:0") for t in dict.fromkeys([*mine, *go, *LIQUID])]
    await A.say(update, "\n".join(L), reply_markup=Kb([*(b[i:i + 4] for i in range(0, len(b), 4)), [Btn(tr("📖 Opsion nima?"), callback_data="o:d")]]))


async def show(update: Update, ctx: A.Ctx, t: str, exp: int | None = None) -> None:
    await ctx.bot.send_chat_action(update.effective_chat.id, ChatAction.TYPING)
    try:
        ch, v, xs = await full(ctx.bot_data, t, exp)
    except data.DataError as e:
        await A.say(update, f"❌ {e}")
        return
    await A.say(update, text(t, ch, xs, v, time.time()), reply_markup=keys(t, ch, xs))


async def opsion(update: Update, ctx: A.Ctx) -> None:
    """/opsion, /opsion AAPL."""
    if A.guest():
        return
    if not ctx.args:
        await home(update, ctx)
        return
    try:
        t = data.norm(ctx.args[0])
    except data.DataError as e:
        await A.say(update, f"❌ {e}")
        return
    await show(update, ctx, t)


async def press(update: Update, ctx: A.Ctx, rest: str) -> None:
    """o:t:AAPL:muddat, o:z: zanjir, o:g:...:tur natija grafigi, o:d: tushuntirish."""
    if A.guest():
        return
    act, *x = rest.split(":")
    if act == "d":
        await A.say(update, TERMS)
        return
    t, exp = data.norm(x[0]), int(x[1]) if len(x) > 1 else 0
    if act == "t":
        await show(update, ctx, t, exp or None)
        return
    await ctx.bot.send_chat_action(update.effective_chat.id, ChatAction.TYPING)
    try:
        if act == "z":
            await A.say(update, table(t, await load(ctx.bot_data, t, exp)))
            return
        ch, v, xs = await full(ctx.bot_data, t, exp)
    except data.DataError as e:
        await A.say(update, f"❌ {e}")
        return
    one = next((i for i in xs if i["kind"] == x[2]), None)
    if not one:
        await A.say(update, "Narx o'zgardi, bu g'oya endi mos emas. Qaytadan: /opsion")
        return
    png = await asyncio.to_thread(picture, t, one, ch)
    cap = tr("\n".join(block(one, ch, v["cap"], v["limit"], v["lots"], False, v["cost"])[1:]))
    await update.effective_message.reply_photo(png, caption=cap, parse_mode=ParseMode.HTML)
