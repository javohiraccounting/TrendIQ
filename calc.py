"""Sof hisob-kitob: darslardagi formulalar. Tarmoqqa chiqmaydi."""
from __future__ import annotations

import math
from statistics import mean, median, pstdev

from .model import Company, Num

TERMINAL_G = 0.025      # 6-dars: 2-3%, YaIM o'sishidan yuqori emas


def div(a: Num, b: Num) -> Num:
    return a / b if a is not None and b not in (None, 0) else None


def clip(x: float, lo: float, hi: float) -> float:
    return max(lo, min(hi, x))


def clean(xs: list[Num]) -> list[float]:
    return [x for x in xs if x is not None]


def cagr(xs: list[Num]) -> Num:
    """O'rtacha yillik o'sish. Boshlang'ich yoki oxirgi qiymat musbat bo'lmasa, ma'nosiz."""
    idx = [(i, x) for i, x in enumerate(xs) if x is not None]
    if len(idx) < 2:
        return None
    (i0, a), (i1, b) = idx[0], idx[-1]
    if a <= 0 or b <= 0:
        return None
    return (b / a) ** (1 / (i1 - i0)) - 1


def ratio_series(a: list[Num], b: list[Num]) -> list[Num]:
    return [div(x, y) for x, y in zip(a, b)]


def slope(xs: list[Num]) -> Num:
    """Yiliga o'rtacha o'zgarish (chiziqli trend)."""
    pts = [(i, x) for i, x in enumerate(xs) if x is not None]
    if len(pts) < 3:
        return None
    mx, my = mean(p[0] for p in pts), mean(p[1] for p in pts)
    return sum((x - mx) * (y - my) for x, y in pts) / sum((x - mx) ** 2 for x, _ in pts)


# ---------- 3-dars: sog'lik ----------
def altman_z(c: Company) -> Num:
    a = c.last("assets")
    need = [c.last(k) for k in ("cur_assets", "cur_liab", "retained", "ebit", "liab", "revenue")]
    if not a or any(v is None for v in need) or not c.market_cap:
        return None
    ca, cl, re, ebit, liab, rev = need
    return 1.2 * (ca - cl) / a + 1.4 * re / a + 3.3 * ebit / a + 0.6 * c.market_cap / liab + rev / a


# ---------- 4-dars: rentabellik ----------
def tax_rate(c: Company) -> float:
    pre, tax = c.last("pretax"), c.last("tax")
    if pre and pre > 0 and tax is not None and tax >= 0:
        return clip(tax / pre, 0.0, 0.35)
    return 0.21


def roic(c: Company) -> Num:
    ebit, debt, eq, cash = (c.last(k) for k in ("ebit", "debt", "equity", "cash"))
    if None in (ebit, debt, eq, cash):
        return None
    cap = debt + eq - cash
    return ebit * (1 - tax_rate(c)) / cap if cap > 0 else None


def cost_of_equity(c: Company) -> float:
    beta = clip(c.beta if c.beta is not None else 1.0, 0.6, 2.0)
    return clip(c.risk_free + beta * 0.05, 0.08, 0.13)      # 6-dars: Ke odatda 8-12%


def wacc(c: Company) -> float:
    ke, e, d = cost_of_equity(c), c.market_cap or 0, c.last("debt") or 0
    if e + d <= 0:
        return ke
    kd = clip(div(c.last("interest"), d) or 0.055, 0.03, 0.12) * (1 - tax_rate(c))
    return clip((e * ke + d * kd) / (e + d), 0.07, 0.13)


# ---------- 6-dars: qiymat modellari ----------
def analyst_growth(c: Company) -> Num:
    """Foyda bir martalik xarajatdan tiklanayotgan bo'lsa, EPS sakrashi haqiqiy o'sish emas."""
    return None if distorted(c) else c.growth_est


def base_growth(c: Company) -> tuple[float, str]:
    """DCF uchun ehtiyotkor o'sish: tarixiy tushum CAGR va analitik prognozining o'rtachasi."""
    hist = cagr(c.series("revenue"))
    est = analyst_growth(c)
    parts = [clip(x, -0.05, 0.20) for x in (hist, est) if x is not None]
    if not parts:
        return 0.03, "ma'lumot yo'q, 3% olindi"
    names = []
    if hist is not None:
        names.append(f"tarixiy tushum {hist:.1%}")
    if est is not None:
        names.append(f"analitik EPS prognozi {est:.1%}")
    return mean(parts), " va ".join(names)


def base_fcf(c: Company) -> Num:
    """Bitta yil tasodifiy bo'lishi mumkin: TTM va oxirgi 2 yil o'rtachasi."""
    xs = clean(c.series("fcf"))[-2:]
    if c.ttm.get("fcf") is not None:
        xs.append(c.ttm["fcf"])
    return mean(xs) if xs else None


def dcf_value(fcf0: float, g: float, r: float, net_debt: float, shares: float,
              tg: float = TERMINAL_G, years: int = 5) -> float:
    pv, f = 0.0, fcf0
    for n in range(1, years + 1):
        f *= 1 + g
        pv += f / (1 + r) ** n
    tv = f * (1 + tg) / (r - tg)
    return (pv + tv / (1 + r) ** years - net_debt) / shares


def dcf(c: Company, g: Num = None, r: Num = None, fcf: Num = None) -> dict | None:
    fcf0, n = fcf if fcf is not None else base_fcf(c), c.shares
    if c.is_financial or not fcf0 or fcf0 <= 0 or not n:
        return None
    note = "siz bergan o'sish"
    if g is None:
        g, note = base_growth(c)
    r = r if r is not None else wacc(c)
    nd = (c.last("debt") or 0) - (c.last("cash") or 0)
    out = {k: dcf_value(fcf0, g + d, r, nd, n) for k, d in
           (("bear", -0.05), ("base", 0.0), ("bull", 0.05))}
    # Teskari DCF: bozor narxi qanday o'sishni talab qilyapti?
    implied = None
    if c.price:
        lo, hi = -0.30, 0.60
        if dcf_value(fcf0, lo, r, nd, n) < c.price < dcf_value(fcf0, hi, r, nd, n):
            for _ in range(60):
                m = (lo + hi) / 2
                lo, hi = (m, hi) if dcf_value(fcf0, m, r, nd, n) < c.price else (lo, m)
            implied = (lo + hi) / 2
    return out | {"g": g, "wacc": r, "fcf0": fcf0, "note": note, "implied_g": implied}


def eps_growth(c: Company) -> Num:
    """Graham va Lynch uchun: analitik prognozi, bo'lmasa tarixiy EPS CAGR."""
    if (g := analyst_growth(c)) is not None:
        return g
    return cagr(ratio_series(c.series("net_income"), c.series("shares")))


def graham_number(eps: Num, bvps: Num) -> Num:
    return math.sqrt(22.5 * eps * bvps) if eps and bvps and eps > 0 and bvps > 0 else None


def graham_iv(eps: Num, g: Num, aaa: float) -> Num:
    """EPS x (8.5 + 2g) x 4.4 / Y. g foizda va 15% bilan cheklangan."""
    if not eps or eps <= 0 or g is None:
        return None
    return eps * (8.5 + 2 * clip(g * 100, 0, 15)) * 4.4 / (aaa * 100)


def lynch_value(eps: Num, g: Num) -> Num:
    """EPS x o'sish. Faqat o'suvchi kompaniyaga (kamida 8%), 25% bilan cheklangan."""
    if not eps or eps <= 0 or g is None or g < 0.08:
        return None
    return eps * min(g * 100, 25)


def rim_value(eps: Num, bvps: Num, ke: float, years: int = 5) -> Num:
    if eps is None or not bvps or bvps <= 0:
        return None
    ri = eps - ke * bvps
    return bvps + sum(ri / (1 + ke) ** n for n in range(1, years + 1))


def distorted(c: Company) -> bool:
    """GAAP foyda bir martalik xarajatlar tufayli kutilgan foydadan ancha pastmi?"""
    eps = c.per_share("net_income")
    return bool(c.forward_eps and c.forward_eps > 0 and eps is not None and c.forward_eps > 2 * eps)


def valuation(c: Company, g: Num = None, r: Num = None, fcf: Num = None) -> dict:
    eps, bvps, eg = c.per_share("net_income"), c.per_share("equity"), g if g is not None else eps_growth(c)
    d = dcf(c, g, r, fcf)
    models = {
        "DCF": d["base"] if d else None,
        "Graham Number": graham_number(eps, bvps),
        "Lynch": lynch_value(eps, eg),
        "RIM": rim_value(eps, bvps, cost_of_equity(c)),
    }
    if models["DCF"] is not None and models["DCF"] <= 0:
        models["DCF"] = 0.0                     # qarz butun qiymatdan katta
    have = {k: v for k, v in models.items() if v is not None}
    others = [v for k, v in have.items() if k != "DCF"]
    if not have:
        fair = None
    elif "DCF" in have and others:
        fair = (have["DCF"] + median(others)) / 2       # DCF asosiy model: og'irligi yarmi
    else:
        fair = have.get("DCF", median(others) if others else None)
    mos = (fair - c.price) / fair if fair and fair > 0 and c.price else None
    if fair is not None and fair <= 0:
        mos = -9.99
    return {
        "models": models, "dcf": d, "fair": fair, "mos": mos,
        "graham_iv": graham_iv(eps, eg, max(c.risk_free + 0.01, 0.044)),
        "cheap": sum(1 for v in have.values() if c.price and v > c.price), "count": len(have),
        "eps": eps, "bvps": bvps, "eps_g": eg, "ke": cost_of_equity(c),
    }


# ---------- 7-dars: nisbiy baholash ----------
LOWER_BETTER = {"pe": "P/E", "peg": "PEG", "ev_ebitda": "EV/EBITDA", "pfcf": "P/FCF", "pb": "P/B", "ps": "P/S"}
HIGHER_BETTER = {"roe": "ROE", "rev_g": "Tushum o'sishi", "op_m": "Op. marja"}


def multiples(c: Company) -> dict[str, Num]:
    def pos(x: Num) -> Num:
        return x if x is not None and x > 0 else None

    cap = c.market_cap
    pe = pos(div(cap, c.last("net_income")))
    eg = eps_growth(c)
    ev = cap + (c.last("debt") or 0) - (c.last("cash") or 0) if cap else None
    rev = clean(c.series("revenue"))
    ttm_rev = c.last("revenue")
    return {
        "pe": pe,
        "fpe": pos(div(c.price, c.forward_eps)),
        "peg": pe / (eg * 100) if pe and eg and eg > 0 else None,
        "ev_ebitda": pos(div(ev, c.last("ebitda"))),
        "pfcf": pos(div(cap, c.last("fcf"))),
        "pb": pos(div(cap, c.last("equity"))),
        "ps": pos(div(cap, ttm_rev)),
        "fcf_yield": div(c.last("fcf"), cap),
        "roe": div(c.last("net_income"), c.last("equity")) if (c.last("equity") or 0) > 0 else None,
        "rev_g": rev[-1] / rev[-2] - 1 if len(rev) > 1 and rev[-2] > 0 else None,
        "op_m": div(c.last("op_income"), ttm_rev),
    }


def percentile_ball(p: float) -> int:
    return 5 if p >= 90 else 4 if p >= 75 else 3 if p >= 50 else 2 if p >= 25 else 1


def peer_ranking(c: Company, m: dict[str, Num]) -> dict:
    rows, total = [], 0
    for key, label in (LOWER_BETTER | HIGHER_BETTER).items():
        vals = [p[key] for p in c.peers if p.get(key) is not None and (key in HIGHER_BETTER or p[key] > 0)]
        v = (c.peer_self or m).get(key)
        if v is None or (key in LOWER_BETTER and v <= 0) or len(vals) < 5:
            continue
        better = sum(1 for x in vals if (x > v if key in LOWER_BETTER else x < v))
        pct = 100 * better / len(vals)
        rows.append({"key": key, "label": label, "value": v, "median": median(vals),
                     "pct": pct, "ball": percentile_ball(pct)})
        total += rows[-1]["ball"]
    return {"rows": rows, "ball": total, "max": 5 * len(rows),
            "score": 100 * total / (5 * len(rows)) if rows else None}


# ---------- 8-dars: xavf ----------
def eps_volatility(c: Company) -> Num:
    eps = clean(ratio_series(c.series("net_income"), c.series("shares")))[-5:]
    if len(eps) < 3 or mean(eps) <= 0:
        return None
    return pstdev(eps) / mean(eps)


def red_flags(c: Company) -> list[str]:
    out = []

    def g(key: str) -> Num:
        s = clean(c.series(key))
        return s[-1] / s[-2] - 1 if len(s) > 1 and s[-2] > 0 else None

    rev, rec, inv, cogs = g("revenue"), g("receivables"), g("inventory"), g("cogs")
    if rev is not None and rec is not None and rec > max(rev, 0) + 0.10:
        out.append(f"Debitorlik qarzi ({rec:+.0%}) tushumdan ({rev:+.0%}) tez o'sgan")
    if cogs is not None and inv is not None and inv > max(cogs, 0) + 0.10:
        out.append(f"Inventar ({inv:+.0%}) tannarxdan ({cogs:+.0%}) tez o'sgan")
    ni, ocf = c.last("net_income"), c.last("ocf")
    if ni and ocf is not None and ni > 0 and ocf < 0.8 * ni:
        out.append("Operatsion pul oqimi sof foydadan sezilarli past")
    big = [1 for u, r in zip(c.series("unusual"), c.series("revenue"))
           if u is not None and r and u < -0.02 * r]
    if len(big) >= 3:
        out.append(f"\"Bir martalik\" xarajatlar {len(big)} yil takrorlangan")
    return out
