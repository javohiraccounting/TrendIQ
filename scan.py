"""Kunlik skaner: kuzatuv ro'yxatlaridagi har bir aksiyaning holati va kirish rejasi."""
from __future__ import annotations

import datetime as dt
from dataclasses import replace
from html import escape as esc

from pandas.tseries.holiday import (AbstractHolidayCalendar, GoodFriday, Holiday, USLaborDay, USMartinLutherKingJr,
                                    USMemorialDay, USPresidentsDay, USThanksgivingDay, USFederalHolidayCalendar, nearest_workday, sunday_to_monday)

from . import data, gates, halal, taymfreym, technical
from .model import Company
from .report import usd

LISTS = (1, 2)
NEAR, MIN_RR = 1.03, technical.MIN_RR
MAX_AGE, DAILY_REFRESH, TOP, LEAST = 7, 330, 10, 4
FUND = "fond"
HALAL = {halal.OK: "☪️ AAOIFI: dastlab mos", halal.CHECK: "☪️ AAOIFI: tekshirish kerak", halal.NO: "☪️ AAOIFI: mos emas"}


class NYSE(AbstractHolidayCalendar):
    rules = [Holiday("NewYear", month=1, day=1, observance=sunday_to_monday), USMartinLutherKingJr, USPresidentsDay,
             GoodFriday, USMemorialDay, Holiday("Juneteenth", month=6, day=19, observance=nearest_workday),
             Holiday("July4", month=7, day=4, observance=nearest_workday), USLaborDay, USThanksgivingDay,
             Holiday("Christmas", month=12, day=25, observance=nearest_workday)]


def trading_day(d: dt.date) -> bool:
    return d.weekday() < 5 and len(NYSE().holidays(d, d)) == 0


def green(a: gates.Analysis) -> int:
    """Yashil darvozalar soni. Fondda hisobot yo'q: texnik vaqti yashil bo'lsa, eng past chegaraga teng deb olinadi."""
    if a.company.source == FUND:
        return LEAST if a.gate("tech").status == gates.OK else 0
    return sum(g.status == gates.OK for g in a.gates)


def complete(c: Company) -> bool:
    """Saqlashga yaroqlimi: Yahoo cheklab, qisman javob bergan bo'lsa, yo'q."""
    return c.source == FUND or bool(c.years and c.ttm and c.sector)


def rejected(a: gates.Analysis) -> bool:
    """Sifat filtridan o'tmagan. Fondda hisobot bo'lmagani uchun bu filtr qo'llanmaydi."""
    return a.verdict == "CHETLANG" and a.company.source != FUND


def pinned(c: Company) -> bool:
    """Narxi qotib qolgan aksiya: odatda kompaniya kelishilgan narxda sotib olinayotgan bo'ladi (LNTH, PEN). Texnik reja bunda ma'nosiz.
    Chegaralar bizning tanlov: kunlik tebranish 0.75% dan kam yoki 20 kunlik yopilishlar 1% ichida. Fondga qo'llanmaydi."""
    h = c.history
    if c.source == FUND or h is None or len(h) < 40:
        return False
    x = h["Close"].tail(20)
    return bool(technical.atr(h).iloc[-1] < 0.0075 * x.iloc[-1] or x.max() < 1.01 * x.min())


def armed(a: gates.Analysis) -> bool:
    """Kirish xabari beriladigan reja: sifati tekshirilgan va o'tgan, trend pastga emas, foyda/risk yetarli."""
    p, c = a.tech and a.tech["plan"], a.company
    known = a.gate("health").status != gates.NA or c.is_financial or c.source == FUND
    return bool(p and known and not rejected(a) and a.gate("tech").status != gates.BAD and p["rr"] >= MIN_RR and not taymfreym.falling(c.history) and not pinned(c))


def entry_state(a: gates.Analysis) -> str:
    """buy: 7 darvoza yashil; near: narx kirishga 3% yaqin va reja yaroqli; aks holda wait yoki avoid."""
    if rejected(a):
        return "avoid"
    if a.verdict == "SOTIB OLSA BO'LADI":
        return "buy"
    return "near" if armed(a) and a.company.price <= a.tech["plan"]["entry"] * NEAR else "wait"


def note(a: gates.Analysis, today: dt.date) -> str:
    c = a.company
    if c.source == FUND:
        return "fond yoki boshqa qog'oz: faqat texnik signal"
    out = [f"{green(a)}/7 darvoza yashil", HALAL[halal.screen(c)["status"]]]
    if a.gate("price").status == gates.BAD:
        out.insert(1, "modellar bo'yicha qimmat")
    days = (dt.date.fromisoformat(c.earnings_date) - today).days if c.earnings_date else -1
    if 0 <= days <= 7:
        out.append(f"⚠️ hisobot {days} kundan keyin")
    return ", ".join(out)


def close_time(d: dt.date) -> dt.time:
    """Bayram oldidan birja 13:00 da yopiladi: Shukronalikdan keyingi juma, 24-dekabr, 3-iyul."""
    early = (d.month, d.day) == (12, 24) or (d.month, d.day) == (7, 3) or d.month == 11 and d.weekday() == 4 and 23 <= d.day <= 29
    return dt.time(13) if early else dt.time(16)


def settle(d: dt.date) -> dt.date:
    """T+1: bitim kunidan keyingi hisob-kitob kuni. Banklar yopiq Kolumb va Veteranlar kunida birja ishlaydi, hisob-kitob esa yo'q."""
    banks = USFederalHolidayCalendar()
    while True:
        d += dt.timedelta(days=1)
        if trading_day(d) and len(banks.holidays(d, d)) == 0:
            return d


def mood(vix: float | None) -> str:
    """VIX bo'yicha bozor kayfiyati. Chegaralar umumiy qabul qilingan taxminiy darajalar."""
    if vix is None:
        return ""
    if vix < 15:
        return f"🌤 Bozor xotirjam (VIX {vix:.1f}): odatdagi hajmda ishlash mumkin."
    if vix < 20:
        return f"⛅️ Bozor odatiy holatda (VIX {vix:.1f})."
    if vix < 30:
        return f"🌧 Bozor xavotirda (VIX {vix:.1f}): yangi pozitsiyani kichikroq oling."
    return f"⛈ Bozorda vahima (VIX {vix:.1f}): stoplar tez ishlaydi, shoshilmang."


def in_zone(price: float, entry: float, stop: float) -> bool:
    """Qat'iy: kirish narxidan yuqorida har doim kutiladi."""
    return stop < price <= entry


def reward(p: dict, price: float) -> float:
    """Foyda/risk: narx zonada bo'lsa hozirgi narxdan, aks holda kirish narxidan."""
    return technical.ratio(price if in_zone(price, p["entry"], p["stop"]) else p["entry"], p)


def short_day(day: str) -> bool:
    return close_time(dt.date.fromisoformat(day)) < dt.time(16)


def levels(p: dict, price: float | None = None) -> str:
    return f"Kirish {usd(p['entry'])} · Stop {usd(p['stop'])} · TP1 {usd(p['tp1'])} · TP2 {usd(p['tp2'])} · f/r {p['rr'] if price is None else reward(p, price):.1f}" + (" (hozirgi narxdan)" if price is not None and in_zone(price, p["entry"], p["stop"]) else "")


def stale(saved: dict[str, tuple[str, Company]], tickers: list[str], today: dt.date) -> list[str]:
    """Moliyaviy ma'lumotini yangilash kerak bo'lganlar: 7 kundan eski yoki shundan beri hisobot chiqqan."""
    out = []
    for t in tickers:
        if t in saved:
            day, c = saved[t]
            if (today - dt.date.fromisoformat(day)).days >= MAX_AGE or day <= c.earnings_date < today.isoformat():
                out.append((day, t))
    return [t for _, t in sorted(out)][:DAILY_REFRESH]


def examine(saved: dict[str, tuple[str, Company]], hist: dict, tickers: list[str], today: dt.date) -> tuple[list, list[str]]:
    """Bugungi narx bilan hammasini tahlil qiladi: (tahlillar, ma'lumoti yo'qlari)."""
    done, failed = [], []
    for t in tickers:
        h = hist.get(t)
        if h is None or t not in saved or (today - h.index[-1].date()).days > 7:
            failed.append(t)
            continue
        c = saved[t][1]
        c = replace(c, price=float(h["Close"].iloc[-1]), history=h) if c.source == FUND else data.reprice(c, h)
        done.append(gates.analyse(c))
    return done, failed


def rank(a: gates.Analysis) -> tuple:
    """Kuchlisi oldinda: yashil darvozalar, keyin umumiy ball."""
    return (-green(a), -(a.composite or 0))


def state_line(x: dict) -> str:
    """Kartaning bir qatorlik holati: zona, tasdiq, strategiya."""
    where = {"zona": "zonada, tasdiq bor", "tasdiq": "zonada, tasdiq kutilmoqda", "yaqin": "kirishga yaqin"}.get(x["st"], "kutish")
    y = x.get("strat")
    return f"Holat: {where}" + (f" · {y['name']} {y['met']}/{y['of']}" if y and y["clear"] else "") + (f" · {esc(x['s'])}" if x.get("s") else "")


def digest(found: list[tuple[gates.Analysis, str | None]], failed: list[str], day: dt.date, least: int, vix: float | None = None,
           cards: dict[str, dict] | None = None) -> str:
    """Kunlik xabar: eng kuchli yaqin kirishlar, qolgani tickerlar bilan. found: (tahlil, avvalgi holat), cards: signal kartalari."""
    hot = sorted((x for x in found if entry_state(x[0]) in ("buy", "near")), key=lambda x: rank(x[0]))
    strong = [x for x in hot if green(x[0]) >= least]
    weak = [x[0].company.ticker for x in hot if green(x[0]) < least]
    count = lambda st: sum(entry_state(a) == st for a, _ in found)  # noqa: E731
    L = [f"<b>Kunlik skaner, {day:%d.%m.%Y}</b>",
         f"{len(found)} ta tekshirildi: kirishga yaqin va kuchli {len(strong)}, yaqin lekin kuchsiz {len(weak)}, "
         f"kuting {count('wait')}, chetlang {count('avoid')}."]
    if vix is not None:
        L.insert(1, mood(vix))
    for i, (a, old) in enumerate(strong[:TOP]):
        c, p = a.company, a.tech and a.tech["plan"]
        new = " 🆕" if old in ("wait", "avoid") else ""
        medal = ("🥇", "🥈", "🥉")[i] if i < 3 else "🟢" if entry_state(a) == "buy" else "🟡"
        L += ["", f"{medal} <b>{c.ticker}</b> {usd(c.price)}{new}"]
        if p:
            L.append(levels(p, c.price))
        x = (cards or {}).get(c.ticker)
        if x:
            L.append(state_line(x))
        L.append(esc(note(a, day)))
    if strong[TOP:]:
        L += ["", "<b>Yana kuchli va yaqin:</b> " + ", ".join(a.company.ticker for a, _ in strong[TOP:])]
    if weak:
        L += ["", f"<b>Yaqin, lekin {least} tadan kam yashil:</b> " + ", ".join(weak)]
    L += tail(found, failed)
    L += ["", "Narx kirish darajasiga tushsa, birja vaqtida alohida xabar beraman. Hamma kompaniya bo'yicha kirish, TP1 va sababi: /signal"]
    return "\n".join(L)


def tail(found: list[tuple[gates.Analysis, str | None]], failed: list[str]) -> list[str]:
    """Kunlik xabar oxiri: chetlanganlar va ma'lumoti kelmaganlar."""
    worse = [a.company.ticker for a, old in found if entry_state(a) == "avoid" and old not in (None, "avoid")]
    return (["", "⚠️ Bugun chetlanganlarga o'tdi: " + ", ".join(worse)] if worse else []) + (["", "Ma'lumot yo'q yoki savdosi to'xtagan: " + ", ".join(failed)] if failed else [])


def due(rows: list, seen: dict[str, tuple[float, float]], now: float) -> list[str]:
    """Kirishga 3% dan yaqinlari har safar, uzoqdagilari 15 daqiqada bir so'raladi. seen: ticker -> (vaqt, narx)."""
    return [r["ticker"] for r in rows if r["ticker"] not in seen or now - seen[r["ticker"]][0] >= 870
            or seen[r["ticker"]][1] <= r["entry"] * NEAR]


def sign(conf: dict) -> str:
    """Tasdiq holati bir qatorda."""
    seen = [n for n, ok in conf["items"] if ok]
    if conf["ok"]:
        return "✅ Tasdiq bor: " + ", ".join(seen)
    return f"⏳ Hozircha KUTING, tasdiq yo'q ({len(seen)}/3). Kelsa, alohida xabar beraman"


def alert(hits: list[tuple[dict, float]], why: dict[str, list[str]] | None = None, conf: dict[str, dict] | None = None, against: dict[str, list[str]] | None = None) -> str:
    """Bir vaqtda tushgan signallar bitta xabarda, kuchlisi oldinda. conf: taymfreym.confirm natijalari, why va against: kartadagi plyus va minuslar.
    Qimmatligi izohda (note) bor, shuning uchun minuslarda takrorlanmaydi."""
    hits.sort(key=lambda x: (-x[0]["green"], -reward(*x)))
    yes = any((conf or {}).get(r["ticker"], {}).get("ok") for r, _ in hits)
    L = [("🟢 <b>KIRISH</b>" if yes else "🟡 <b>KUTISH</b>") + " · <b>Narx kirish zonasiga tushdi</b>"]
    for r, p in hits[:TOP]:
        L += ["", f"<b>{r['ticker']}</b> hozir {usd(p)}" + ("" if not conf or r["ticker"] not in conf or len(hits) < 2 else " · KIRISH" if conf[r["ticker"]]["ok"] else " · KUTISH"), levels(r, p), *([sign(conf[r["ticker"]])] if conf and r["ticker"] in conf else []), esc(r["note"])] + [f"✅ {esc(x)}" for x in (why or {}).get(r["ticker"], [])[:3]] + [f"⚠️ {esc(x)}" for x in [y for y in (against or {}).get(r["ticker"], []) if not y.startswith("Modellar bo'yicha qimmat")][:3]]
    if hits[TOP:]:
        L += ["", "<b>Yana:</b>"] + [f"{r['ticker']} kirish {usd(r['entry'])}, stop {usd(r['stop'])}, TP1 {usd(r['tp1'])}" for r, _ in hits[TOP:]]
    r = hits[0][0]
    L += ["", f"Batafsil sababi: /signal {r['ticker']}", f"Nechta olish: <code>/hajm {r['ticker']} {r['entry']:.2f} {r['stop']:.2f}</code>"]
    return "\n".join(L)
