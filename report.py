"""Telegram uchun o'zbekcha matn (HTML)."""
from __future__ import annotations

from html import escape as esc

from . import halal
from .calc import distorted
from .gates import ICON, WEIGHTS, Analysis, Gate, num, pct
from .model import Company, Num

DISCLAIMER = "<i>Bu dars qoidalari bo'yicha avtomatik hisob, moliyaviy maslahat emas.</i>"
VICON = {"SOTIB OLSA BO'LADI": "🟢", "KUTING": "🟡", "CHETLANG": "🔴"}
GATE_BTN = {"health": "🩺 Sog'lik", "profit": "💰 Rentabellik", "growth": "📈 O'sish", "price": "💎 Narx",
            "risk": "🛡 Xavf", "smart": "🐋 Aqlli pul", "tech": "⏱ Texnik"}


def usd(x: Num) -> str:
    return "yo'q" if x is None else f"${x:,.2f}"


def big(x: Num) -> str:
    if x is None:
        return "yo'q"
    s = "-" if x < 0 else ""
    x = abs(x)
    for d, n in ((1e12, "trln"), (1e9, "mlrd"), (1e6, "mln")):
        if x >= d:
            return f"{s}${x / d:.1f} {n}"
    return f"{s}${x:,.0f}"


def warnings(a: Analysis) -> list[str]:
    c, out = a.company, list(a.company.warnings)
    if distorted(c):
        out.append(f"GAAP foyda ({usd(c.per_share('net_income'))}) kutilgan foydadan ({usd(c.forward_eps)}) ancha past: "
                   f"bir martalik xarajatlar bo'lishi mumkin. Forward P/E {num(a.mult['fpe'], 1)}. "
                   "Modellar GAAP bo'yicha, ya'ni juda ehtiyotkor chiqadi")
    if a.coverage < 0.99:
        out.append(f"Ball {a.coverage:.0%} ma'lumot asosida hisoblandi")
    if c.earnings_date:
        out.append(f"Keyingi hisobot: {c.earnings_date}")
    return out


def plan_text(a: Analysis) -> str:
    p = a.tech and a.tech["plan"]
    if not p:
        return "Texnik reja: yaqin qo'llab-quvvatlash darajasi topilmadi"
    rr = f"foyda/risk {p['rr']:.1f}"
    t = f"Kirish {usd(p['entry'])} · Stop {usd(p['stop'])}\nTP1 {usd(p['tp1'])} · TP2 {usd(p['tp2'])} · {rr}"
    if p["rr"] < 1.5:
        t += "\nFoyda/risk 1.5 dan past: kirish qulay emas"
    elif p["wait"]:
        t += "\nNarx kirishdan yuqorida: qaytishini kuting"
    if a.verdict == "CHETLANG":
        t += "\nAksiya sifat darvozasidan o'tmagan, reja faqat ma'lumot uchun"
    return t


HALAL = {halal.OK: "✅ <b>dastlab mos</b>", halal.CHECK: "⚠️ <b>tekshirish kerak</b>", halal.NO: "❌ <b>mos emas</b>"}
HICON = {halal.OK: "✅", halal.CHECK: "⚠️", halal.NO: "❌"}


def halal_text(c: Company) -> list[str]:
    """AAOIFI 21-standarti bo'yicha xulosa va har mezon."""
    h = halal.screen(c)
    L = [f"☪️ Halollik (AAOIFI): {HALAL[h['status']]}"] + [f"{HICON[s]} {esc(t)}" for s, t in h["checks"]]
    if h["purify"] and h["purify"] >= 0.0001:
        L.append(f"Poklash: 1 aksiyaga yiliga ${h['purify']:.4f} (faqat foiz daromadi bo'yicha)")
    if h["status"] != halal.NO:
        L.append("Foizdan boshqa harom daromad ulushi ochiq ma'lumotda yo'q, Musaffa yoki ulamo orqali tasdiqlang.")
    return L


def summary(a: Analysis) -> str:
    c, v = a.company, a.val
    L = [f"<b>{esc(c.name)} ({c.ticker})</b>", f"{esc(c.sector or '')}{' · ' + esc(c.industry) if c.industry else ''}",
         f"Narx <b>{usd(c.price)}</b> · Kapitalizatsiya {big(c.market_cap)}", "",
         f"{VICON[a.verdict]} <b>{a.verdict}</b>", esc(a.verdict_why[0].upper() + a.verdict_why[1:]), "",
         *halal_text(c), "",
         "<b>7 darvoza</b>"]
    L += [f"{ICON[g.status]} {i}. {g.title}: {esc(g.summary)}" for i, g in enumerate(a.gates, 1)]
    L += ["", f"<b>Umumiy ball: {a.composite:.0f}/100</b>" if a.composite is not None else "<b>Umumiy ball: hisoblanmadi</b>",
          " · ".join(f"{k} {x:.0f}" if x is not None else f"{k} -" for k, x in a.scores.items())]
    L += ["", f"<b>Adolatli qiymat:</b> {usd(v['fair'])}"]
    if v["dcf"]:
        d = v["dcf"]
        L.append(f"DCF: yomon {usd(d['bear'])} / o'rta {usd(d['base'])} / yaxshi {usd(d['bull'])}")
        if d["implied_g"] is not None:
            L.append(f"Bozor narxi FCF yiliga {d['implied_g']:.0%} o'sishini kutyapti (5 yil)")
    if c.target_mean:
        n = f", {c.n_analysts:.0f} ta analitik" if c.n_analysts else ""
        L.append(f"Analitiklar maqsadi: {usd(c.target_mean)} ({c.target_mean / c.price - 1:+.0%}{n})")
    L += ["", "<b>Texnik reja</b>", plan_text(a), f"Portfeldagi eng katta ulush: {a.max_position:.0%}"]
    w = warnings(a)
    if w:
        L += ["", "<b>E'tibor bering</b>"] + [f"• {esc(x)}" for x in w]
    L += ["", f"Manba: {esc(c.source)}" + (f", TTM {c.ttm_label}" if c.ttm_label else ""), DISCLAIMER]
    return "\n".join(L)


def gate_text(a: Analysis, g: Gate) -> str:
    L = [f"<b>{a.company.ticker} · {g.title}</b> {ICON[g.status]}", esc(g.summary), ""]
    for c in g.checks:
        L.append(f"{ICON[c.status]} {esc(c.name)}: <b>{esc(c.value)}</b>" + (f" ({esc(c.note)})" if c.note else ""))
    if g.key == "price":
        m = a.mult
        L += ["", f"P/E {num(m['pe'], 1)} · Forward P/E {num(m['fpe'], 1)} · PEG {num(m['peg'])}",
              f"EV/EBITDA {num(m['ev_ebitda'], 1)} · P/FCF {num(m['pfcf'], 1)} · P/B {num(m['pb'], 1)} · P/S {num(m['ps'], 1)}"]
        if a.peers["rows"]:
            L += ["", "<b>Tengdoshlar bilan</b> (mediana, o'rin, ball)"]
            for r in a.peers["rows"]:
                f = pct if r["key"] in ("roe", "rev_g", "op_m") else lambda x: num(x, 1)
                L.append(f"{r['label']}: {f(r['value'])} / {f(r['median'])}, {r['pct']:.0f}%, {r['ball']}/5")
            L.append("Tengdoshlar: " + ", ".join(p["ticker"] for p in a.company.peers))
        d = a.val["dcf"]
        if d:
            L += ["", f"DCF farazlari: FCF {big(d['fcf0'])}, o'sish {d['g']:.1%} ({esc(d['note'])}), WACC {d['wacc']:.1%}, "
                  "abadiy o'sish 2.5%", f"O'z farazingiz bilan: <code>/qiymat {a.company.ticker} 8 9</code>"]
        if a.val["graham_iv"]:
            L.append(f"Graham IV (o'sish bilan): {usd(a.val['graham_iv'])}, qiymatga qo'shilmagan")
    if g.key == "tech" and a.tech:
        t = a.tech
        L += ["", "Qo'llab-quvvatlash: " + (", ".join(usd(x) for x in t["support"]) or "yo'q"),
              "Qarshilik: " + (", ".join(usd(x) for x in t["resistance"]) or "yo'q"), "", plan_text(a)]
    if g.key == "risk":
        L += ["", f"Tavsiya etilgan eng katta ulush: <b>{a.max_position:.0%}</b> (dars qoidasi: 10% dan oshmasin)"]
    return "\n".join(L)


def facts(a: Analysis) -> str:
    """AI hisobot uchun: bot hisoblagan raqamlar."""
    c = a.company
    L = [f"{c.name} ({c.ticker}), {c.sector} / {c.industry}", f"Narx {usd(c.price)}, kapitalizatsiya {big(c.market_cap)}",
         f"Manba: {c.source}; TTM/balans sanasi {c.ttm_label}", f"Bot xulosasi: {a.verdict} ({a.verdict_why})",
         "Yillar: " + ", ".join(c.years)]
    for k in ("revenue", "gross", "op_income", "net_income", "fcf", "debt", "cash", "equity"):
        L.append(f"{k}: " + ", ".join(big(x) for x in c.series(k)) + f"; oxirgi {big(c.last(k))}")
    for g in a.gates:
        L.append(f"[{g.title}] {g.status}: {g.summary}")
        L += [f"  {x.name}: {x.value} ({x.status}) {x.note}" for x in g.checks]
    L.append("Koeffitsientlar: " + ", ".join(f"{k}={num(x)}" for k, x in a.mult.items()))
    L.append(f"Adolatli qiymat {usd(a.val['fair'])}; ball {num(a.composite, 0)}; og'irliklar {WEIGHTS}")
    L.append(plan_text(a))
    L += warnings(a)
    return "\n".join(L)
