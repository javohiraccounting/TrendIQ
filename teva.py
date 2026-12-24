"""TEVA: haqiqiy raqamlar (mln $), qo'lda yig'ilgan. Yahoo'siz sinash uchun.

Yillik: stockanalysis.com (2022-2025). Oxirgi chorak: 10-Q, 2026-09-30. TTM = 2025 + 9 oy 2026 - 9 oy 2025.
Narxlar: IBKR, 2026-09-14 dan 2026-12-23 gacha (72 kun). Tengdoshlar va 13F oqimi kiritilmagan.
"""
import json
from pathlib import Path

import pandas as pd

from bot.model import Company


def teva() -> Company:
    m = 1e6
    a = {
        "revenue": [14925, 15846, 16544, 17258], "cogs": [7952, 8200, 8481, 8320], "gross": [6973, 7646, 8063, 8938],
        "op_income": [2662, 3185, 3373, 3952], "ebit": [2662, 3185, 3373, 3952], "interest": [930, 1029, 1002, 916],
        "pretax": [-3142, -622, -1283, 1237], "tax": [-643, -7, 676, -180], "net_income": [-2446, -559, -1639, 1410],
        "shares": [1110, 1119, 1131, 1163], "ebitda": [3970, 4338, 4432, 4954], "unusual": [-4114, -1743, -2041, -467],
        "fcf": [1042, 842, 749, 1148], "cash": [2801, 3226, 3300, 3556], "receivables": [3696, 3408, 3059, 3709],
        "inventory": [3833, 4021, 3007, 3179], "cur_assets": [12051, 12485, 12552, 13946],
        "assets": [44011, 43479, 39326, 40748], "cur_liab": [11469, 12247, 12796, 13456],
        "liab": [35413, 35353, 33606, 32834], "debt": [21676, 20273, 18184, 17230], "equity": [7804, 7506, 5373, 7910],
        "retained": [-12975, -13534, -15173, -13762],
    }
    ttm = {"revenue": 17230, "net_income": 506, "fcf": 1235, "gross": 9083, "op_income": 3280, "ebit": 3280,
           "ebitda": 4268, "interest": 861, "cash": 4085, "receivables": 3837, "inventory": 3173, "cur_assets": 14602,
           "assets": 40042, "cur_liab": 15425, "liab": 32057, "debt": 16718, "equity": 7979, "retained": -13736}
    h = pd.DataFrame(json.loads((Path(__file__).parent / "teva_prices.json").read_text()))
    h.index = pd.to_datetime(h.pop("Date"))
    return Company(
        ticker="TEVA", name="Teva Pharmaceutical Industries", sector="Healthcare", price=40.55, market_cap=40.55 * 1165e6,
        beta=0.82, avg_volume=4.9e6, years=["2022", "2023", "2024", "2025"],
        annual={k: [x * m for x in v] for k, v in a.items()}, ttm={k: v * m for k, v in ttm.items()}, ttm_label="2026-09-30",
        target_mean=48.5, target_low=40, target_high=57, rec_mean=1.4, inst_pct=0.7479, forward_eps=2.83, short_float=0.0274,
        history=h, source="stockanalysis.com, Teva 10-Q, IBKR, finranks.com",
    )
