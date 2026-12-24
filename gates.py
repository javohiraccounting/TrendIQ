"""Darslardagi chegaralar va 7 darvozali qaror daraxti (Yakuniy Workflow)."""
from __future__ import annotations

from dataclasses import dataclass, field

from . import calc, technical
from .calc import cagr, clean, div, ratio_series, slope
from .model import Company, Num

OK, WARN, BAD, NA = "ok", "warn", "bad", "na"
ICON = {OK: "✅", WARN: "⚠️", BAD: "❌", NA: "▫️"}
POINT = {OK: 1.0, WARN: 0.5, BAD: 0.0}


@dataclass
class Check:
    name: str
    value: str
    status: str
    note: str = ""


@dataclass
class Gate:
    key: str
    title: str
    status: str
    checks: list[Check] = field(default_factory=list)
    summary: str = ""


@dataclass
class Analysis:
    company: Company
    gates: list[Gate]
    val: dict
    mult: dict
    peers: dict
    tech: dict | None
    scores: dict[str, Num]
    composite: Num
    coverage: float
    risk_score: Num
    max_position: float
    verdict: str
    verdict_why: str
    screen_fail: list[str]

    def gate(self, key: str) -> Gate:
        return next(g for g in self.gates if g.key == key)


def pct(x: Num, d: int = 1) -> str:
    return "yo'q" if x is None else f"{x * 100:.{d}f}%"


def num(x: Num, d: int = 2, suf: str = "") -> str:
    return "yo'q" if x is None else f"{x:.{d}f}{suf}"


def high(name: str, x: Num, ok: float, warn: float, fmt=pct, note: str = "") -> Check:
    """Yuqoriroq = yaxshi."""
    st = NA if x is None else OK if x >= ok else WARN if x >= warn else BAD
    return Check(name, fmt(x), st, note)


def low(name: str, x: Num, ok: float, warn: float, fmt=num, note: str = "") -> Check:
    """Pastroq = yaxshi."""
    st = NA if x is None else OK if x <= ok else WARN if x <= warn else BAD
    return Check(name, fmt(x), st, note)


def ratio(checks: list[Check]) -> Num:
    xs = [POINT[c.status] for c in checks if c.status != NA]
    return sum(xs) / len(xs) if xs else None


# ---------- 1. Sog'lik (3-dars) ----------
def health(c: Company) -> Gate:
    ch: list[Check] = []
    fin = c.is_financial
    skip = "moliya kompaniyasiga bu mezon mos emas"
    debt, eq = c.last("debt"), c.last("equity")
    ok, bad = (3.0, 4.0) if c.is_reit else (2.0, 3.0) if c.is_utility else (1.0, 2.0)
    if fin:
        ch.append(Check("D/E (qarz/kapital)", num(div(debt, eq)), NA, skip))
    elif eq is not None and eq <= 0:
        ch.append(Check("D/E (qarz/kapital)", "kapital manfiy", BAD))
    else:
        dg = cagr(c.series("debt"))
        ch.append(low("D/E (qarz/kapital)", div(debt, eq), ok, bad,
                      note=f"qarz yiliga {dg:+.0%}" if dg is not None else ""))
    cr = div(c.last("cur_assets"), c.last("cur_liab"))
    ch.append(Check("Current Ratio", num(cr), NA, skip if fin else "REIT uchun mos emas") if fin or c.is_reit else high("Current Ratio", cr, 1.5, 1.0, num))
    icr = div(c.last("ebit"), c.last("interest"))
    if fin:
        ch.append(Check("Foiz qoplash (ICR)", "-", NA, skip))
    elif icr is None and not debt:
        ch.append(Check("Foiz qoplash (ICR)", "qarz yo'q", OK))
    else:
        ch.append(high("Foiz qoplash (ICR)", icr, 5, 3, lambda x: num(x, 1, "x")))
    fcf = clean(c.series("fcf"))
    run = 0
    for x in reversed(fcf):
        if x <= 0:
            break
        run += 1
    if fin or not fcf:
        ch.append(Check("Erkin pul oqimi (FCF)", "yo'q", NA, skip if fin else ""))
    else:
        ch.append(Check("Erkin pul oqimi (FCF)", f"{run} yil ketma-ket ijobiy",
                        OK if run >= 3 else WARN if run else BAD))
    cash = clean(c.series("cash"))
    if len(cash) >= 2:
        r = cash[-1] / cash[0] if cash[0] else 1
        ch.append(Check("Naqd pul trendi", f"{r - 1:+.0%} ({len(cash)} yil)", OK if r >= 0.9 else WARN if r >= 0.6 else BAD))
    z = calc.altman_z(c)
    if fin or c.is_reit:
        ch.append(Check("Altman Z-Score", "-", NA, "bu soha uchun yaratilmagan"))
    else:
        ch.append(high("Altman Z-Score", z, 2.99, 1.81, num))
    bads = sum(x.status == BAD for x in ch)
    known = sum(x.status != NA for x in ch)
    st = BAD if bads >= 2 else NA if known < 3 else WARN if bads == 1 else OK
    why = {BAD: f"{bads} ta mezon qizil. Dars qoidasi: bir nechtasidan o'tmasa, chetlab o'ting",
           WARN: "1 ta mezon qizil", OK: "qizil mezon yo'q",
           NA: "ma'lumot yetarli emas, hisobotni qo'lda tekshiring"}[st]
    return Gate("health", "Sog'lik", st, ch, why)


# ---------- 2. Rentabellik (4-dars) ----------
def profit(c: Company) -> Gate:
    rev, ni, eq = c.last("revenue"), c.last("net_income"), c.last("equity")
    ro, wc = calc.roic(c), calc.wacc(c)
    ccr = div(c.last("fcf"), ni) if ni and ni > 0 else None
    roe = div(ni, eq) if eq and eq > 0 else None
    de = div(c.last("debt"), eq)
    ch = [
        high("Yalpi marja", div(c.last("gross"), rev), 0.40, 0.20),
        high("Operatsion marja", div(c.last("op_income"), rev), 0.20, 0.10),
        high("Sof marja", div(ni, rev), 0.15, 0.05),
        Check("ROIC", "-", NA, "moliya kompaniyasiga mos emas") if c.is_financial else
        high("ROIC", ro, 0.15, 0.10, note=f"WACC {wc:.1%}" + (", qiymat yaratmoqda" if ro and ro > wc else "")),
    ]
    x = high("ROE", roe, 0.15, 0.10)
    if x.status == OK and de and de > 2 and not c.is_financial:
        x.status, x.note = WARN, "qarz orqali shishirilgan bo'lishi mumkin (DuPont)"
    ch.append(x)
    ch.append(high("ROA", div(ni, c.last("assets")), 0.01 if c.is_financial else 0.05, 0.005 if c.is_financial else 0.02))
    if c.is_financial:
        ch.append(Check("FCF / Sof foyda", "-", NA))
    elif ni is not None and ni <= 0:
        ch.append(Check("FCF / Sof foyda", "zarar", BAD, "sof foyda manfiy"))
    else:
        ch.append(high("FCF / Sof foyda", ccr, 0.8, 0.5, num))
    if c.is_financial:
        st = NA if roe is None else OK if roe >= 0.12 else WARN if roe >= 0.08 else BAD
        return Gate("profit", "Rentabellik", st, ch, "moliya kompaniyasi: ROE bo'yicha baholandi")
    if ni is not None and ni <= 0:
        return Gate("profit", "Rentabellik", BAD, ch, "oxirgi 12 oy zarar bilan yopilgan")
    if ro is None or ccr is None:
        return Gate("profit", "Rentabellik", NA, ch, "ROIC yoki FCF ma'lumoti yo'q")
    good = (ro >= 0.10) + (ccr >= 0.8)
    st = (BAD, WARN, OK)[good]
    return Gate("profit", "Rentabellik", st, ch, "shart: ROIC > 10% va FCF/foyda > 0.8")


# ---------- 3. O'sish (5-dars) ----------
def growth(c: Company) -> Gate:
    n = max(len(clean(c.series("revenue"))) - 1, 0)
    rg = cagr(c.series("revenue"))
    eps = ratio_series(c.series("net_income"), c.series("shares"))
    eg, e = cagr(eps), clean(eps)
    fg = cagr(c.series("fcf"))
    om = slope(ratio_series(c.series("op_income"), c.series("revenue")))
    ch = [high(f"Tushum o'sishi (CAGR, {n} yil)", rg, 0.10, 0.04)]
    if eg is not None:
        up = high("EPS o'sishi (CAGR)", eg, 0.10, 0.05)
        eps_up: bool | None = eg > 0
    elif len(e) >= 2:
        eps_up = e[-1] > e[0]
        up = Check("EPS o'sishi", f"{e[0]:.2f} → {e[-1]:.2f}", WARN if eps_up else BAD,
                   "zarar yillari bor, CAGR hisoblanmaydi")
    else:
        up, eps_up = Check("EPS o'sishi", "yo'q", NA), None
    ch.append(up)
    if fg is None:
        ch.append(Check("FCF o'sishi", "hisoblanmadi", NA))
    else:
        ch.append(Check("FCF o'sishi (CAGR)", pct(fg), OK if fg >= (rg or 0) and fg > 0 else WARN if fg > 0 else BAD,
                        "" if fg >= (rg or 0) else "tushumdan sekinroq"))
    if om is None:
        ch.append(Check("Op. marja trendi", "yo'q", NA))
    else:
        ch.append(Check("Op. marja trendi", f"yiliga {om * 100:+.1f} p.p.", OK if om >= 0.005 else WARN if om >= -0.01 else BAD))
    ni, eq = c.last("net_income"), c.last("equity")
    if ni is not None and eq and eq > 0:
        ch.append(high("SGR (o'z kuchi bilan o'sish)", ni / eq * (1 - calc.clip(c.payout or 0, 0, 1)), 0.15, 0.03))
    ch.append(high("Kitob qiymati/aksiya o'sishi", cagr(ratio_series(c.series("equity"), c.series("shares"))), 0.03, 0.0))
    if len(e) >= 4 and min(e[-4:]) > 0:
        g = [e[i] / e[i - 1] - 1 for i in range(len(e) - 3, len(e))]
        ch.append(Check("EPS sur'ati", " → ".join(f"{x:.0%}" for x in g),
                        OK if g[-1] >= g[0] else WARN, "tezlashmoqda" if g[-1] >= g[0] else "sekinlashmoqda"))
    if rg is None or eps_up is None or om is None:
        return Gate("growth", "O'sish", NA, ch, "kamida 3 yillik tarix kerak")
    good = (rg >= 0.04) + eps_up + (om >= -0.005)
    return Gate("growth", "O'sish", (BAD, BAD, WARN, OK)[good], ch,
                "shart: tushum va EPS o'sib, marja qisqarmasin")


# ---------- 4. Narx (6 va 7-darslar) ----------
def price(c: Company, v: dict, m: dict, pr: dict) -> Gate:
    ch = []
    for k, x in v["models"].items():
        if x is None:
            ch.append(Check(k, "qo'llab bo'lmaydi", NA))
        else:
            ch.append(Check(k, f"${x:,.2f}", OK if c.price and x > c.price * 1.0 else BAD,
                            "narxdan yuqori" if c.price and x > c.price else "narxdan past"))
    ch.append(high("FCF daromadliligi", m["fcf_yield"], 0.05, 0.02))
    if pr["score"] is not None:
        ch.append(Check("Tengdoshlar reytingi", f"{pr['ball']}/{pr['max']} ball",
                        OK if pr["score"] >= 70 else WARN if pr["score"] >= 50 else BAD))
    else:
        ch.append(Check("Tengdoshlar reytingi", "ma'lumot yo'q", NA))
    mos = v["mos"]
    if mos is None:
        return Gate("price", "Narx", NA, ch, "modellarni hisoblab bo'lmadi")
    st = OK if mos >= 0.25 else WARN if mos >= 0.10 else BAD
    if st == OK and (v["count"] < 2 or v["cheap"] * 2 < v["count"]):
        st = WARN
    txt = "modellar qiymatni nol deb chiqardi (qarz katta)" if v["fair"] < 0.02 * c.price else \
        f"xavfsizlik chegarasi {mos:.0%}, kerak: 25%+" if mos >= 0 else f"narx qiymatdan {c.price / v['fair'] - 1:.0%} yuqori"
    return Gate("price", "Narx", st, ch, f"{txt}; {v['cheap']}/{v['count']} model arzon deydi")


# ---------- 5. Xavf (8-dars) ----------
def risk(c: Company) -> tuple[Gate, Num, float]:
    ch: list[Check] = []
    pts: list[float] = []

    def add(name: str, value: str, p: Num, note: str = "") -> None:
        if p is None:
            ch.append(Check(name, value, NA, note))
        else:
            pts.append(p)
            ch.append(Check(name, value, OK if p >= 7 else WARN if p >= 4 else BAD, note))

    b = c.beta
    add("Beta", num(b), None if b is None else 10 if 0.5 <= b <= 1.0 else 7 if b <= 1.3 else 4 if b <= 1.8 else 1)
    vol = calc.eps_volatility(c)
    eps = clean(c.series("net_income"))
    if vol is None and len(eps) >= 3:
        add("Foyda o'zgaruvchanligi", "o'rtacha foyda manfiy", 1, "bashorat qilib bo'lmaydi")
    else:
        add("Foyda o'zgaruvchanligi", num(vol), None if vol is None else 10 if vol < 0.3 else 5 if vol <= 0.5 else 1)
    sh = cagr(c.series("shares"))
    add("Aksiya soni (yiliga)", pct(sh), None if sh is None else 10 if sh < -0.002 else 7 if sh <= 0.002 else 4 if sh <= 0.02 else 1,
        "" if sh is None else "buyback" if sh < -0.002 else "suyultirish" if sh > 0.002 else "barqaror")
    ni, eq = c.last("net_income"), c.last("equity")
    if vol and ni is not None and eq and eq > 0:
        q = (ni / eq - 0.04) / max(vol, 0.05)
        add("Sharpe-simon sifat", num(q), 10 if q >= 1 else 7 if q >= 0.5 else 4 if q >= 0.2 else 1)
    fl = calc.red_flags(c)
    add("Buxgalteriya bayroqlari", f"{len(fl)} ta", (10, 6, 3, 1)[min(len(fl), 3)], "; ".join(fl))
    ch.append(Check("Yirik mijoz ulushi", "10-K dan qo'lda", NA, "bitta mijoz 40% dan oshsa, juda xavfli"))
    score = 10 * sum(pts) / len(pts) if len(pts) >= 3 else None
    st = NA if score is None else OK if score >= 65 else WARN if score >= 45 else BAD
    mx = 0.02 if score is None or score < 45 else 0.04 if score < 65 else 0.07 if score < 80 else 0.10
    return Gate("risk", "Xavf", st, ch, "ma'lumot yetarli emas" if score is None else f"xavf bali {score:.0f}/100 (yuqori = xavfsizroq)"), score, mx


# ---------- 6. Aqlli pul va moat ----------
def smart(c: Company) -> tuple[Gate, Num]:
    ch = [
        high("Institutsional ulush", c.inst_pct, 0.60, 0.30, lambda x: pct(x, 0)),
        high("Yirik fondlar o'zgarishi", c.inst_change, 0.0, -0.03, note="top fondlar, 13F: 45 kungacha kechikadi"),
        high("Insayderlar sof xaridi (6 oy)", c.insider_net, 0.0, -0.05, lambda x: pct(x, 2)),
        low("Short ulushi", c.short_float, 0.05, 0.10, pct),
    ]
    sc = ratio(ch)
    ro, gm = calc.roic(c), div(c.last("gross"), c.last("revenue"))
    om = clean(ratio_series(c.series("op_income"), c.series("revenue")))
    signs = [ro is not None and ro >= 0.15, gm is not None and gm >= 0.40, len(om) >= 3 and min(om) >= 0.15]
    moat = sum(signs)
    ch.append(Check("Moat izlari (raqamlarda)", f"{moat}/3", OK if moat >= 2 else WARN if moat else BAD,
                    "ROIC 15%+, yalpi marja 40%+, barqaror op. marja 15%+"))
    flow = [x for x in (c.inst_change, c.insider_net) if x is not None]
    if not flow:
        st = NA
    else:
        buying = any(x > 0 for x in flow)
        st = OK if buying and moat >= 2 else BAD if not buying and moat == 0 else WARN
    return Gate("smart", "Aqlli pul va moat", st, ch, "moat raqamlardan taxmin qilingan, sababini o'zingiz tekshiring"), sc


# ---------- 7. Texnik vaqt ----------
def timing(t: dict | None) -> Gate:
    if not t:
        return Gate("tech", "Texnik vaqt", NA, [], "narx tarixi yetarli emas")
    p, s = t["price"], t["sma"]
    ch = [Check(f"SMA {n}", f"${s[n]:,.2f}" if s[n] else "tarix qisqa",
                NA if s[n] is None else OK if p > s[n] else BAD,
                "" if s[n] is None else "narx yuqorida" if p > s[n] else "narx pastda") for n in (50, 100, 200)]
    r = t["rsi"]
    ch.append(Check("RSI 14", f"{r:.0f}", WARN if r > 70 or r < 30 else OK,
                    "haddan ortiq sotib olingan" if r > 70 else "haddan ortiq sotilgan" if r < 30 else ""))
    ch.append(Check("MACD", "signaldan yuqori" if t["macd_up"] else "signaldan past", OK if t["macd_up"] else WARN))
    if t["cloud"]:
        ch.append(Check("Ichimoku buluti", t["cloud"], {"yuqorida": OK, "ichida": WARN, "pastda": BAD}[t["cloud"]]))
    ch.append(Check("Hajm (5 kun / 50 kun)", f"{t['vol_ratio']:.1f}x", NA))
    if s[200] is None:
        st, why = WARN, "200 kunlik trend uchun tarix qisqa"
    elif p < s[200] and s[50] and p < s[50]:
        st, why = BAD, "tushuvchi trend"
    elif p > s[200] and r <= 70 and (t["macd_up"] or p > s[50]):
        st, why = OK, "ko'tariluvchi trend"
    else:
        st, why = WARN, "signal aralash"
    return Gate("tech", "Texnik vaqt", st, ch, why)


def interp(x: float, pts: list[tuple[float, float]]) -> float:
    if x <= pts[0][0]:
        return pts[0][1]
    for (a, ya), (b, yb) in zip(pts, pts[1:]):
        if x <= b:
            return ya + (yb - ya) * (x - a) / (b - a)
    return pts[-1][1]


def screen(c: Company) -> list[str]:
    """2-dars: chuqur tahlildan oldingi filtr."""
    out = []
    if c.market_cap is not None and c.market_cap < 500e6:
        out.append("kapitalizatsiya $500 mln dan kichik")
    if (c.last("revenue") or 0) <= 0:
        out.append("tushum yo'q")
    if c.avg_volume is not None and c.avg_volume < 100_000:
        out.append("kunlik hajm 100 ming aksiyadan kam")
    if len(clean(c.series("revenue"))) < 3:
        out.append("3 yillik moliyaviy tarix yo'q")
    return out


WEIGHTS = {"Qiymat": 0.35, "Fundamental": 0.30, "Aqlli pul": 0.20, "Analitiklar": 0.15}


def analyse(c: Company) -> Analysis:
    v, m = calc.valuation(c), calc.multiples(c)
    pr, t = calc.peer_ranking(c, m), technical.analyse(c.history)
    rg, rscore, mx = risk(c)
    sg, sscore = smart(c)
    gates = [health(c), profit(c), growth(c), price(c, v, m, pr), rg, sg, timing(t)]

    val = None
    if v["mos"] is not None:
        val = interp(v["mos"], [(-0.5, 0), (0, 40), (0.25, 75), (0.5, 100)])
    if pr["score"] is not None:
        val = pr["score"] if val is None else 0.6 * val + 0.4 * pr["score"]
    fund = [x for x in (ratio(gates[i].checks) for i in range(3)) if x is not None]
    ana = []
    if c.rec_mean:
        ana.append(interp(c.rec_mean, [(1, 100), (3, 40), (5, 0)]))
    if c.target_mean and c.price:
        ana.append(interp(c.target_mean / c.price - 1, [(-0.1, 0), (0.0, 30), (0.3, 100)]))
    scores = {"Qiymat": val, "Fundamental": 100 * sum(fund) / len(fund) if fund else None,
              "Aqlli pul": None if sscore is None else 100 * sscore,
              "Analitiklar": sum(ana) / len(ana) if ana else None}
    have = {k: x for k, x in scores.items() if x is not None}
    cover = sum(WEIGHTS[k] for k in have)
    comp = sum(WEIGHTS[k] * x for k, x in have.items()) / cover if have else None

    fail = screen(c)
    st = {x.key: x.status for x in gates}
    if fail:
        verdict, why = "CHETLANG", "dastlabki filtrdan o'tmadi: " + ", ".join(fail)
    elif BAD in (st["health"], st["profit"]):
        verdict = "CHETLANG"
        why = " va ".join(x.title.lower() for x in gates[:2] if x.status == BAD) + " darvozasidan o'tmadi"
    elif all(s == OK for s in st.values()):
        verdict, why = "SOTIB OLSA BO'LADI", "7 ta darvozaning hammasi yashil"
    else:
        verdict = "KUTING"
        why = "hali yashil emas: " + ", ".join(x.title.lower() for x in gates if x.status != OK)
    return Analysis(c, gates, v, m, pr, t, scores, comp, cover, rscore, mx, verdict, why, fail)
