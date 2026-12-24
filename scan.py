"""Kunlik skaner: kuzatuv ro'yxatlaridagi har bir aksiyaning holati va kirish rejasi."""
from __future__ import annotations

import datetime as dt
from html import escape as esc

from pandas.tseries.holiday import (AbstractHolidayCalendar, GoodFriday, Holiday, USLaborDay, USMartinLutherKingJr,
                                    USMemorialDay, USPresidentsDay, USThanksgivingDay, nearest_workday, sunday_to_monday)

from . import gates, halal
from .report import usd

LISTS = (1, 2)
NEAR, ZONE, MIN_RR = 1.03, 1.005, 1.5
HALAL = {halal.OK: "halol: dastlab mos", halal.CHECK: "halol: tekshirish kerak", halal.NO: "halol: mos emas"}


class NYSE(AbstractHolidayCalendar):
    rules = [Holiday("NewYear", month=1, day=1, observance=sunday_to_monday), USMartinLutherKingJr, USPresidentsDay,
             GoodFriday, USMemorialDay, Holiday("Juneteenth", month=6, day=19, observance=nearest_workday),
             Holiday("July4", month=7, day=4, observance=nearest_workday), USLaborDay, USThanksgivingDay,
             Holiday("Christmas", month=12, day=25, observance=nearest_workday)]


def trading_day(d: dt.date) -> bool:
    return d.weekday() < 5 and len(NYSE().holidays(d, d)) == 0


def armed(a: gates.Analysis) -> bool:
    """Kirish xabari beriladigan reja: sifatdan o'tgan, trend qizil emas, foyda/risk yetarli."""
    p = a.tech and a.tech["plan"]
    return bool(p and a.verdict != "CHETLANG" and a.gate("tech").status != gates.BAD and p["rr"] >= MIN_RR)


def entry_state(a: gates.Analysis) -> str:
    """buy: 7 darvoza yashil; near: narx kirishga 3% yaqin va reja yaroqli; aks holda wait yoki avoid."""
    if a.verdict == "CHETLANG":
        return "avoid"
    if a.verdict == "SOTIB OLSA BO'LADI":
        return "buy"
    return "near" if armed(a) and a.company.price <= a.tech["plan"]["entry"] * NEAR else "wait"


def note(a: gates.Analysis) -> str:
    n = sum(g.status == gates.OK for g in a.gates)
    dear = ", narxi modellar bo'yicha qimmat" if a.gate("price").status == gates.BAD else ""
    return f"{n}/7 darvoza yashil{dear}; {HALAL[halal.screen(a.company)['status']]}"


def in_zone(price: float, entry: float, stop: float) -> bool:
    return stop < price <= entry * ZONE


def levels(p: dict) -> str:
    return f"Kirish {usd(p['entry'])} · Stop {usd(p['stop'])} · TP1 {usd(p['tp1'])} · TP2 {usd(p['tp2'])} · f/r {p['rr']:.1f}"


def digest(found: list[tuple[gates.Analysis, str | None]], failed: list[str], day: str) -> str:
    """Kunlik xabar: avval harakat talab qiladiganlar, qolgani bir qatorda. found: (tahlil, avvalgi holat)."""
    hot = [(a, old) for a, old in found if entry_state(a) in ("buy", "near")]
    hot.sort(key=lambda x: (entry_state(x[0]) != "buy", x[0].company.price / x[0].tech["plan"]["entry"] if x[0].tech and x[0].tech["plan"] else 9))
    L = [f"<b>Kunlik skaner, {day}</b>", f"{len(found)} ta aksiya tekshirildi, kirishga yaqini {len(hot)} ta."]
    for a, old in hot:
        c, p = a.company, a.tech and a.tech["plan"]
        new = " 🆕" if old not in ("buy", "near") else ""
        L += ["", f"{'🟢' if entry_state(a) == 'buy' else '🟡'} <b>{c.ticker}</b> {usd(c.price)}{new}"]
        if p:
            L.append(levels(p))
        L.append(esc(note(a)))
    for st, name in (("wait", "Kuting"), ("avoid", "Chetlang")):
        ts = [a.company.ticker for a, _ in found if entry_state(a) == st]
        if ts:
            L += ["", f"<b>{name}:</b> " + ", ".join(ts)]
    worse = [a.company.ticker for a, old in found if entry_state(a) == "avoid" and old not in (None, "avoid")]
    if worse:
        L.append("⚠️ Yangi yomonlashgan: " + ", ".join(worse))
    if failed:
        L += ["", "Ma'lumot kelmadi: " + ", ".join(failed)]
    L += ["", "Narx kirish darajasiga tushsa, birja vaqtida alohida xabar beraman. Batafsil: ticker yozing."]
    return "\n".join(L)
