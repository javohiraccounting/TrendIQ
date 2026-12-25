"""Kunlik skaner: kuzatuv ro'yxatlaridagi har bir aksiyaning holati va kirish rejasi."""
from __future__ import annotations

import datetime as dt
from dataclasses import replace
from html import escape as esc

from pandas.tseries.holiday import (AbstractHolidayCalendar, GoodFriday, Holiday, USLaborDay, USMartinLutherKingJr,
                                    USMemorialDay, USPresidentsDay, USThanksgivingDay, nearest_workday, sunday_to_monday)

from . import data, gates, halal
from .model import Company
from .report import usd

LISTS = (1, 2)
NEAR, ZONE, MIN_RR = 1.03, 1.005, 1.5
MAX_AGE, DAILY_REFRESH, TOP, LEAST = 7, 120, 10, 4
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


def armed(a: gates.Analysis) -> bool:
    """Kirish xabari beriladigan reja: sifati tekshirilgan va o'tgan, trend qizil emas, foyda/risk yetarli."""
    p, c = a.tech and a.tech["plan"], a.company
    known = a.gate("health").status != gates.NA or c.is_financial or c.source == FUND
    return bool(p and known and a.verdict != "CHETLANG" and a.gate("tech").status != gates.BAD and p["rr"] >= MIN_RR)


def entry_state(a: gates.Analysis) -> str:
    """buy: 7 darvoza yashil; near: narx kirishga 3% yaqin va reja yaroqli; aks holda wait yoki avoid."""
    if a.verdict == "CHETLANG":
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


def in_zone(price: float, entry: float, stop: float) -> bool:
    return stop < price <= entry * ZONE


def levels(p: dict) -> str:
    return f"Kirish {usd(p['entry'])} · Stop {usd(p['stop'])} · TP1 {usd(p['tp1'])} · TP2 {usd(p['tp2'])} · f/r {p['rr']:.1f}"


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


def digest(found: list[tuple[gates.Analysis, str | None]], failed: list[str], day: dt.date, least: int) -> str:
    """Kunlik xabar: eng kuchli yaqin kirishlar, qolgani tickerlar bilan. found: (tahlil, avvalgi holat)."""
    hot = sorted((x for x in found if entry_state(x[0]) in ("buy", "near")), key=lambda x: rank(x[0]))
    strong = [x for x in hot if green(x[0]) >= least]
    weak = [x[0].company.ticker for x in hot if green(x[0]) < least]
    count = lambda st: sum(entry_state(a) == st for a, _ in found)  # noqa: E731
    L = [f"<b>Kunlik skaner, {day:%d.%m.%Y}</b>",
         f"{len(found)} ta tekshirildi: kirishga yaqin va kuchli {len(strong)}, yaqin lekin kuchsiz {len(weak)}, "
         f"kuting {count('wait')}, chetlang {count('avoid')}."]
    for a, old in strong[:TOP]:
        c, p = a.company, a.tech and a.tech["plan"]
        new = " 🆕" if old in ("wait", "avoid") else ""
        L += ["", f"{'🟢' if entry_state(a) == 'buy' else '🟡'} <b>{c.ticker}</b> {usd(c.price)}{new}"]
        if p:
            L.append(levels(p))
        L.append(esc(note(a, day)))
    if strong[TOP:]:
        L += ["", "<b>Yana kuchli va yaqin:</b> " + ", ".join(a.company.ticker for a, _ in strong[TOP:])]
    if weak:
        L += ["", f"<b>Yaqin, lekin {least} tadan kam yashil:</b> " + ", ".join(weak)]
    worse = [a.company.ticker for a, old in found if entry_state(a) == "avoid" and old not in (None, "avoid")]
    if worse:
        L += ["", "⚠️ Bugun chetlanganlarga o'tdi: " + ", ".join(worse)]
    if failed:
        L += ["", "Ma'lumot yo'q yoki savdosi to'xtagan: " + ", ".join(failed)]
    L += ["", "Narx kirish darajasiga tushsa, birja vaqtida alohida xabar beraman. Batafsil: ticker yozing."]
    return "\n".join(L)


def due(rows: list, seen: dict[str, tuple[float, float]], now: float) -> list[str]:
    """Kirishga 3% dan yaqinlari har safar, uzoqdagilari 15 daqiqada bir so'raladi. seen: ticker -> (vaqt, narx)."""
    return [r["ticker"] for r in rows if r["ticker"] not in seen or now - seen[r["ticker"]][0] >= 870
            or seen[r["ticker"]][1] <= r["entry"] * NEAR]


def alert(hits: list[tuple[dict, float]]) -> str:
    """Bir vaqtda tushgan signallar bitta xabarda, kuchlisi oldinda."""
    hits.sort(key=lambda x: (-x[0]["green"], -x[0]["rr"]))
    L = ["🟢 <b>Kirish vaqti keldi</b>"]
    for r, p in hits[:TOP]:
        L += ["", f"<b>{r['ticker']}</b> hozir {usd(p)}", levels(r), esc(r["note"])]
    if hits[TOP:]:
        L += ["", "<b>Yana:</b>"] + [f"{r['ticker']} kirish {usd(r['entry'])}, stop {usd(r['stop'])}, TP1 {usd(r['tp1'])}" for r, _ in hits[TOP:]]
    r = hits[0][0]
    L += ["", f"Nechta olish: <code>/hajm {r['ticker']} {r['entry']:.2f} {r['stop']:.2f}</code>"]
    return "\n".join(L)
