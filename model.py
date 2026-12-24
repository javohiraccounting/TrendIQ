"""Bitta kompaniya haqidagi barcha ma'lumot: manbadan qat'i nazar bir xil shakl."""
from __future__ import annotations

from dataclasses import dataclass, field

import pandas as pd

Num = float | None


@dataclass
class Company:
    ticker: str
    name: str = ""
    sector: str = ""
    industry: str = ""
    currency: str = "USD"
    price: Num = None
    market_cap: Num = None
    beta: Num = None
    avg_volume: Num = None
    risk_free: float = 0.043

    # Yillik qatorlar, eskidan yangiga. Kalitlar: revenue, cogs, gross, op_income, ebit,
    # interest, pretax, tax, net_income, shares, ebitda, unusual, ocf, capex, fcf,
    # cash, receivables, inventory, cur_assets, assets, cur_liab, liab, debt, equity, retained
    years: list[str] = field(default_factory=list)
    annual: dict[str, list[Num]] = field(default_factory=dict)
    # Oxirgi 12 oy (oqimlar) va oxirgi chorak (balans)
    ttm: dict[str, Num] = field(default_factory=dict)
    ttm_label: str = ""

    forward_eps: Num = None
    growth_est: Num = None          # analitiklar kutgan EPS o'sishi, ulush (0.12 = 12%)
    payout: Num = None
    div_yield: Num = None

    target_mean: Num = None
    target_low: Num = None
    target_high: Num = None
    rec_mean: Num = None            # 1 = Strong Buy ... 5 = Sell
    n_analysts: Num = None

    inst_pct: Num = None
    inst_change: Num = None         # yirik fondlar ulushining o'rtacha o'zgarishi
    insider_net: Num = None         # insayderlar 6 oylik sof xaridi, ulush
    short_float: Num = None
    earnings_date: str = ""

    history: pd.DataFrame | None = None   # Open High Low Close Volume
    peers: list[dict] = field(default_factory=list)
    peer_self: dict | None = None         # tengdoshlar bilan bir xil usulda olingan ko'rsatkichlar
    source: str = ""
    warnings: list[str] = field(default_factory=list)

    def series(self, key: str) -> list[Num]:
        return self.annual.get(key, [])

    def last(self, key: str) -> Num:
        """Eng yangi qiymat: avval TTM / oxirgi chorak, bo'lmasa oxirgi yil."""
        v = self.ttm.get(key)
        if v is not None:
            return v
        vals = [x for x in self.series(key) if x is not None]
        return vals[-1] if vals else None

    @property
    def shares(self) -> Num:
        """ADR nisbatini ham to'g'ri hisobga oladi: kapitalizatsiya / narx."""
        if self.market_cap and self.price:
            return self.market_cap / self.price
        return self.last("shares")

    def per_share(self, key: str) -> Num:
        v, n = self.last(key), self.shares
        return v / n if v is not None and n else None

    @property
    def is_financial(self) -> bool:
        return self.sector.lower().startswith("financial")

    @property
    def is_reit(self) -> bool:
        return self.sector.lower().startswith("real estate")

    @property
    def is_utility(self) -> bool:
        return self.sector.lower().startswith("utilit")
