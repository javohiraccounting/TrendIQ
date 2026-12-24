"""Dastlabki halol saralash: soha va AAOIFI moliyaviy chegaralari. Fatvo emas.

Qarz va naqd pul joriy kapitalizatsiyaga bo'linadi (Musaffa 36 oylik o'rtachani oladi).
Harom daromad ulushi (5% chegarasi) ochiq ma'lumotda yo'q, shuning uchun "mos" ham yakuniy emas.
"""
from __future__ import annotations

from .model import Company, Num

OK, CHECK, NO = "mos", "tekshir", "nomos"
LIMIT = 0.30
FORBIDDEN = ("bank", "insurance", "capital markets", "mortgage", "asset management", "brewers",
             "wineries", "tobacco", "gambling", "casino", "financial conglomerates")
UNCLEAR = ("entertainment", "restaurants", "lodging", "defense", "discount stores", "grocery", "packaged foods",
           "food distribution", "farm products", "broadcasting", "internet content", "electronic gaming", "travel",
           "financial data", "credit services", "reit")


def screen(c: Company) -> dict:
    """Natija: holat, sabab va ikki nisbat (qarz va naqd pulning kapitalizatsiyaga nisbati)."""
    cap = c.market_cap
    ratio = lambda k: c.last(k) / cap if cap and c.last(k) is not None else None  # noqa: E731
    debt: Num = ratio("debt")
    cash: Num = ratio("cash")
    ind = c.industry.lower()
    out = {"debt": debt, "cash": cash}
    if any(w in ind for w in FORBIDDEN):
        return out | {"status": NO, "why": "asosiy faoliyati foiz, sug'urta, alkogol, tamaki yoki qimor bilan bog'liq"}
    if debt is not None and debt > LIMIT:
        return out | {"status": NO, "why": f"foizli qarz kapitalizatsiyaning {debt:.0%} qismi, chegara 30%"}
    if cash is not None and cash > LIMIT:
        return out | {"status": NO, "why": f"naqd pul va omonatlar kapitalizatsiyaning {cash:.0%} qismi, chegara 30%"}
    if not ind or debt is None or cash is None:
        return out | {"status": CHECK, "why": "ma'lumot to'liq emas"}
    if any(w in ind for w in UNCLEAR):
        return out | {"status": CHECK, "why": "daromadida shubhali qism bo'lishi mumkin, hisobotini tekshiring"}
    return out | {"status": OK, "why": "soha va moliyaviy nisbatlar chegarada, daromad tarkibi tekshirilmagan"}
