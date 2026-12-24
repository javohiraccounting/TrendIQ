"""To'liq hisobot: bitta HTML fayl, ichida jadvallar, grafiklar va raqamlangan manbalar.

Hisob-kitob qismi AI'siz ham to'liq chiqadi. AI matni berilsa, u boshiga qo'shiladi.
"""
from __future__ import annotations

import base64
import datetime as dt
import re
from html import escape as esc

import markdown

from . import buffett, calc, charts, halal
from .calc import div, ratio_series
from .gates import BAD, ICON, NA, OK, WARN, Analysis, Check, num, pct
from .report import VICON, big, plan_text, usd, warnings

CSS = """body{font:16px/1.6 system-ui,sans-serif;color:#191919;background:#fff;max-width:860px;margin:0 auto;padding:20px 16px 60px}
h1{font-size:28px;line-height:1.25;margin:0 0 4px}h2{font-size:22px;margin:40px 0 8px}h3{font-size:17px;margin:24px 0 6px}
.t{overflow-x:auto;margin:12px 0}table{border-collapse:collapse;width:100%;font-size:14.5px}
th,td{padding:7px 10px;border-bottom:1px solid #e4e4e4;text-align:left;vertical-align:top}th{color:#555;font-weight:600}
td:not(:first-child){font-variant-numeric:tabular-nums}img{width:100%;height:auto;margin:12px 0}
.m{color:#666;font-size:14px}.v{font-size:19px;font-weight:600;margin:14px 0 2px}a{color:#1d63b0;overflow-wrap:anywhere}"""
RULE = {OK: "✅ qoidalarga mos", WARN: "⚠️ shartli, kuting", BAD: "❌ mos emas", NA: "▫️ ma'lumot yetarli emas"}
GOV = {"auditRisk": "Audit", "boardRisk": "Direktorlar kengashi", "compensationRisk": "Rahbarlar maoshi",
       "shareHolderRightsRisk": "Aksiyadorlar huquqi", "overallRisk": "Umumiy"}
RECS = {"strongBuy": "Kuchli sotib olish", "buy": "Sotib olish", "hold": "Ushlab turish", "sell": "Sotish", "strongSell": "Kuchli sotish"}


def table(head: list[str], rows: list[list[str]]) -> str:
    """Katakchalar oddiy matn: HTML belgilar shu yerda zararsizlantiriladi."""
    tr = lambda tag, xs: "<tr>" + "".join(f"<{tag}>{esc(str(x))}</{tag}>" for x in xs) + "</tr>"  # noqa: E731
    return f"<div class=t><table><thead>{tr('th', head)}</thead><tbody>{''.join(tr('td', r) for r in rows)}</tbody></table></div>"


def p(text: str, cls: str = "") -> str:
    return f"<p{f' class={cls}' if cls else ''}>{esc(text)}</p>"


def bullets(xs: list[str]) -> str:
    return "<ul>" + "".join(f"<li>{esc(x)}</li>" for x in xs) + "</ul>"


def img(png: bytes, alt: str) -> str:
    return f'<img alt="{esc(alt)}" src="data:image/png;base64,{base64.b64encode(png).decode()}">'


def checks(xs: list[Check]) -> str:
    return table(["", "Mezon", "Qiymat", "Izoh"], [[ICON[x.status], x.name, x.value, x.note] for x in xs])


class Sources:
    """Manbalar ishlatilgan tartibda raqamlanadi. AI matni o'z raqamlariga ega, shuning uchun prefiks."""
    def __init__(self, prefix: str = ""):
        self.prefix, self.items = prefix, []

    def __call__(self, name: str, url: str) -> str:
        if (name, url) not in self.items:
            self.items.append((name, url))
        n = f"{self.prefix}{self.items.index((name, url)) + 1}"
        return f' <a href="#{n}">[{n}]</a>'

    def html(self) -> str:
        return "".join(f'<p id="{self.prefix}{i}" class=m>[{self.prefix}{i}] {esc(n)}: <a href="{esc(u)}">{esc(u)}</a></p>'
                       for i, (n, u) in enumerate(self.items, 1))


# ---------- qoidaga asoslangan xulosalar ----------
def burning(a: Analysis) -> bool:
    x = a.company.last("fcf")
    return x is not None and x < 0 and not a.company.is_financial


def usable_dcf(a: Analysis) -> dict | None:
    """FCF vaqtincha nolga yaqin yoki manfiy bo'lsa (masalan katta CapEx), DCF $0 beradi: bu ssenariy emas."""
    d = a.val["dcf"]
    return d if d and d["base"] > 0 and not burning(a) else None


def swot(a: Analysis, b: dict | None) -> dict[str, list[str]]:
    c = a.company
    show = lambda x: f"{x.name}: {x.value}" + (f" ({x.note})" if x.note else "")  # noqa: E731
    inner = [x for k in ("health", "profit", "growth") for x in a.gate(k).checks]
    out = {"Kuchli tomonlar": [show(x) for x in inner if x.status == OK and not (burning(a) and x.name.startswith("Erkin pul"))][:7],
           "Zaif tomonlar": [show(x) for x in inner if x.status == BAD][:7], "Imkoniyatlar": [], "Tahdidlar": []}
    o, t = out["Imkoniyatlar"], out["Tahdidlar"]
    mos = a.val["mos"]
    if mos is not None and mos >= 0.10:
        o.append(f"Narx hisoblangan qiymatdan past, xavfsizlik chegarasi {mos:.0%}")
    if c.target_mean and c.target_mean > c.price:
        o.append(f"Analitiklar o'rtacha maqsadi narxdan {c.target_mean / c.price - 1:.0%} yuqori")
    if (g := calc.analyst_growth(c)) and g > 0.05:
        o.append(f"Analitiklar EPS {g:.0%} o'sishini kutyapti")
    if (s := calc.slope(ratio_series(c.series("op_income"), c.series("revenue")))) and s >= 0.005:
        o.append(f"Operatsion marja yiliga {s * 100:.1f} p.p. kengaymoqda")
    if burning(a):
        out["Zaif tomonlar"].insert(0, f"Oxirgi 12 oyda erkin pul oqimi manfiy: {big(c.last('fcf'))}")
    if mos is not None and mos < 0:
        t.append("Narx modellar qiymatidan yuqori: natija yomonlashsa, pasayish kuchliroq bo'ladi")
    t += [show(x) for x in a.gate("risk").checks if x.status == BAD]
    if c.short_float and c.short_float > 0.05:
        t.append(f"Erkin aksiyalarning {c.short_float:.1%} qismi short qilingan")
    if b and b["z"] >= 1:
        t.append(f"Bozor umuman {b['status']}: Baffet indikatori {b['now']:.0%}")
    return out


def investor_types(a: Analysis) -> list[tuple[str, str, str]]:
    """(investor turi, holat, sabab). Sifat darvozasidan o'tmagan aksiya uzoq muddatli hech kimga mos emas."""
    c, mos = a.company, a.val["mos"]
    weak = a.verdict == "CHETLANG"
    rg, peg = calc.cagr(c.series("revenue")), a.mult["peg"]
    value = NA if mos is None else OK if mos >= 0.25 else WARN if mos >= 0.10 else BAD
    grow = NA if rg is None or a.gate("growth").status == NA else OK if rg >= 0.10 and a.gate("growth").status == OK and peg and peg <= 2 else \
        WARN if rg >= 0.04 and a.gate("growth").status in (OK, WARN) else BAD
    y, po = c.div_yield or 0, c.payout
    div_ = BAD if y < 0.015 else OK if y >= 0.025 and po is not None and 0 < po <= 0.70 else WARN
    if weak:
        value, grow, div_ = (NA if s == NA else BAD for s in (value, grow, div_))
    plan, tg = a.tech and a.tech["plan"], a.gate("tech").status
    trade = NA if not plan else OK if tg == OK and plan["rr"] >= 1.5 and not plan["wait"] else BAD if tg == BAD else WARN
    q = " (sifat darvozasidan o'tmagan)" if weak else ""
    return [
        ("Qiymat investori", value, f"xavfsizlik chegarasi {'hisoblanmadi' if mos is None else 'yo‘q' if mos < 0 else f'{mos:.0%}'}, kerak 25%+{q}"),
        ("O'sish investori", grow, f"tushum CAGR {pct(rg)}, kerak 10%+; PEG {num(peg)}, kerak 2 gacha{q}"),
        ("Dividend investori", div_, f"dividend {pct(c.div_yield)}, foydadan to'lov ulushi {pct(po, 0)}{q}"),
        ("Qisqa muddatli treyder", trade, f"trend: {a.gate('tech').summary}" + (f", foyda/risk {plan['rr']:.1f}" + (f", narx kirish darajasidan ({usd(plan['entry'])}) yuqorida" if plan["wait"] else "") if plan else "")),
    ]


def scenarios(a: Analysis) -> list[list[str]]:
    d, c = usable_dcf(a), a.company
    rows = []
    if d:
        for name, k, dg in (("Yomon", "bear", -0.05), ("O'rta", "base", 0), ("Yaxshi", "bull", 0.05)):
            v = max(d[k], 0)
            rows.append([name, f"FCF yiliga {d['g'] + dg:.1%} o'sadi", usd(v), f"{v / c.price - 1:+.0%}"])
    pe = next((r["median"] for r in a.peers["rows"] if r["key"] == "pe"), None)
    if not d and pe and c.forward_eps and c.forward_eps > 0:
        for name, k in (("Yomon", 0.8), ("O'rta", 1.0), ("Yaxshi", 1.2)):
            v = c.forward_eps * pe * k
            rows.append([name, f"kutilgan EPS {usd(c.forward_eps)} x P/E {pe * k:.1f} (tengdoshlar medianasi{'' if k == 1 else f' {k - 1:+.0%}'})", usd(v), f"{v / c.price - 1:+.0%}"])
    for name, v in (("Analitiklar: eng past", c.target_low), ("Analitiklar: o'rtacha", c.target_mean), ("Analitiklar: eng yuqori", c.target_high)):
        if v:
            rows.append([name, "12 oylik maqsad", usd(v), f"{v / c.price - 1:+.0%}"])
    return rows


def sensitivity(a: Analysis) -> str:
    d, c = usable_dcf(a), a.company
    if not d:
        return "" if c.is_financial else p("DCF bu yerda ishonchli emas: erkin pul oqimi manfiy yoki qarzga nisbatan juda kichik, shuning uchun model $0 ga yaqin qiymat beradi va "
                                           f"umumiy adolatli qiymatni ham pastga tortadi. O'z FCF farazingiz bilan hisoblang: /qiymat {c.ticker} 10 9 50000 (oxirgi raqam FCF, mln $).")
    nd = (c.last("debt") or 0) - (c.last("cash") or 0)
    ws = [max(d["wacc"] + x, 0.06) for x in (-0.01, 0, 0.01)]
    rows = [[f"{d['g'] + g:.1%}"] + [usd(max(calc.dcf_value(d["fcf0"], d["g"] + g, w, nd, c.shares), 0)) for w in ws] for g in (-0.04, -0.02, 0, 0.02, 0.04)]
    return "<h3>DCF sezgirligi</h3>" + p("Qatorlarda FCF o'sishi, ustunlarda diskont stavkasi (WACC). Kichik farq qiymatni qancha o'zgartirishini ko'rsatadi.") + \
        table(["O'sish"] + [f"WACC {w:.1%}" for w in ws], rows)


# ---------- bo'limlar ----------
def body(a: Analysis, b: dict | None, src: Sources, ai: bool) -> str:
    c, m, v = a.company, a.mult, a.val
    yh = f"https://finance.yahoo.com/quote/{c.ticker}/"
    s_q, s_f, s_a, s_h = (lambda: src(f"{c.source}, narx va ko'rsatkichlar", yh)), (lambda: src(f"{c.source}, moliyaviy hisobotlar", yh + "financials/")), \
        (lambda: src(f"{c.source}, analitiklar", yh + "analysis/")), (lambda: src(f"{c.source}, egalar va insayderlar", yh + "holders/"))
    todo = "" if ai else " Bu qism AI hisobotda yoziladi (kalit kerak) yoki 10-K dan qo'lda tekshiriladi."
    H: list[str] = []
    h2 = lambda t, s="": H.append(f"<h2>{esc(t)}{s}</h2>")  # noqa: E731
    h3 = lambda t, s="": H.append(f"<h3>{esc(t)}{s}</h3>")  # noqa: E731

    # 1
    h2("1. Xulosa", s_q())
    H.append(f"<p class=v>{VICON[a.verdict]} {esc(a.verdict)}</p>" + p(a.verdict_why[0].upper() + a.verdict_why[1:] + "."))
    hl = halal.screen(c)
    up = f" ({c.target_mean / c.price - 1:+.0%})" if c.target_mean else ""
    H.append(table(["Ko'rsatkich", "Qiymat"], [
        ["Narx", usd(c.price)], ["Kapitalizatsiya", big(c.market_cap)], ["Umumiy ball", f"{num(a.composite, 0)} / 100"],
        ["Hisoblangan adolatli qiymat", usd(v["fair"])], ["Analitiklar o'rtacha maqsadi", usd(c.target_mean) + up],
        ["Tushum (12 oy)", big(c.last("revenue"))], ["Sof foyda (12 oy)", big(c.last("net_income"))], ["Erkin pul oqimi (12 oy)", big(c.last("fcf"))],
        ["P/E va Forward P/E", f"{num(m['pe'], 1)} / {num(m['fpe'], 1)}"], ["ROIC", pct(calc.roic(c))],
        ["Portfeldagi eng katta ulush", f"{a.max_position:.0%}"], ["Halol dastlabki saralash", f"{hl['status']}: {hl['why']}"],
        ["Keyingi hisobot", c.earnings_date or "yo'q"]]))
    H.append(table(["", "Darvoza", "Natija"], [[ICON[g.status], g.title, g.summary] for g in a.gates]))
    w = warnings(a)
    if burning(a):
        w.insert(0, f"Oxirgi 12 oyda erkin pul oqimi manfiy ({big(c.last('fcf'))}). DCF bunga mos emas va adolatli qiymatni pasaytirib ko'rsatadi, sababini (CapEx yoki zarar) tekshiring")
    if w:
        h3("E'tibor bering")
        H.append(bullets(w))

    # 2
    h2("2. Kompaniya", s_q())
    H.append(p(f"Soha: {c.sector or 'yo‘q'}{', ' + c.industry if c.industry else ''}." + (f" Xodimlar: {c.employees:,.0f}." if c.employees else "")))
    if c.about:
        H.append(p("Kompaniya tavsifi (Yahoo, inglizcha):", "m") + p(c.about))
    h3("Raqobat ustunligi (moat)")
    moat = next(x for x in a.gate("smart").checks if x.name.startswith("Moat"))
    H.append(p(f"Raqamlardagi izlari: {moat.value} ({moat.note}). ROIC {pct(calc.roic(c))}, kapital narxi (WACC) {pct(calc.wacc(c))}. "
               "Raqam moat borligiga ishora qiladi, sababini (brend, tarmoq ta'siri, almashish xarajati, tannarx, miqyos) biznesning o'zidan topish kerak." + todo))
    h3("Boshqaruv va ESG")
    if c.officers:
        H.append(bullets(c.officers))
    if c.governance:
        H.append(p("ISS boshqaruv xavfi, 1 past, 10 yuqori:") + table(["Yo'nalish", "Xavf"], [[GOV[k], f"{x:.0f}"] for k, x in c.governance.items()]))
    sh = calc.cagr(c.series("shares"))
    H.append(p(f"Insayderlar ulushi {pct(c.insider_held)}. Aksiya soni yiliga {pct(sh)} o'zgargan"
               + (": kompaniya o'z aksiyasini qaytarib olmoqda." if sh is not None and sh < -0.002 else ": ulushingiz suyulmoqda." if sh is not None and sh > 0.002 else ".")
               + " Atrof-muhit va ijtimoiy omillar uchun ochiq bepul baho yo'q." + todo))

    # 3
    h2("3. Moliyaviy ko'rsatkichlar", s_f())
    if c.years:
        rev = c.series("revenue")
        yo = ["-"] + [pct(rev[i] / rev[i - 1] - 1) if rev[i] is not None and rev[i - 1] else "yo'q" for i in range(1, len(rev))]
        cell_ = lambda xs, f: [f(x) for x in xs]  # noqa: E731
        mar = lambda k: cell_(ratio_series(c.series(k), rev), pct)  # noqa: E731
        H.append(table(["Yil"] + c.years, [["Tushum"] + cell_(rev, big), ["Tushum o'sishi"] + yo, ["Operatsion foyda"] + cell_(c.series("op_income"), big),
                                           ["Sof foyda"] + cell_(c.series("net_income"), big), ["Erkin pul oqimi"] + cell_(c.series("fcf"), big),
                                           ["Yalpi marja"] + mar("gross"), ["Operatsion marja"] + mar("op_income"), ["Sof marja"] + mar("net_income"), ["FCF marja"] + mar("fcf")]))
        H.append(img(charts.png(charts.results_panel, a), "Yillik tushum, sof foyda va FCF") + img(charts.png(charts.margins_panel, a), "Marjalar trendi"))
    if len(c.quarters) >= 3:
        H.append(img(charts.png(charts.bars, c.quarters, [("Tushum", c.quarterly["revenue"])], "Choraklik tushum"), "Choraklik tushum"))
        if calc.clean(c.quarterly.get("eps", [])):
            H.append(img(charts.png(lambda ax: charts.bars(ax, c.quarters, [("EPS", c.quarterly["eps"])], "Choraklik EPS", money=False)), "Choraklik EPS"))
    H.append(p("Daromadning segmentlar va mamlakatlar bo'yicha taqsimoti Yahoo ma'lumotida yo'q." + todo))
    h3("Balans, qarz va likvidlik", s_f())
    cash, debt, cl = c.last("cash"), c.last("debt"), c.last("cur_liab")
    nd = debt - cash if None not in (debt, cash) else None
    quick = div(c.last("cur_assets") - (c.last("inventory") or 0), cl) if c.last("cur_assets") is not None else None
    H.append(table(["Ko'rsatkich", "Qiymat", "Ma'nosi"], [
        ["Naqd pul", big(cash), "qisqa muddatli qo'yilmalar bilan"], ["Jami qarz", big(debt), ""], ["Sof qarz", big(nd), "manfiy bo'lsa, naqd puli qarzidan ko'p"],
        ["Sof qarz / EBITDA", num(div(nd, c.last("ebitda"))), "3 dan yuqori bo'lsa, qarz og'ir"],
        ["Current Ratio", num(div(c.last("cur_assets"), cl)), "joriy aktivlar / joriy majburiyatlar"], ["Quick Ratio", num(quick), "zaxiralarsiz"],
        ["Cash Ratio", num(div(cash, cl)), "faqat naqd pul bilan"], ["Operatsion pul oqimi / tushum", pct(div(c.last("ocf"), c.last("revenue"))), "har $1 tushumdan keladigan naqd pul"]]))
    if c.years:
        H.append(img(charts.png(charts.bars, c.years, [("Naqd pul", c.series("cash")), ("Qarz", c.series("debt")), ("Kapital", c.series("equity"))], "Balans"), "Naqd pul, qarz va kapital"))
    for k in ("health", "profit", "growth"):
        g = a.gate(k)
        h3(f"{g.title}: {ICON[g.status]} {g.summary}")
        H.append(checks(g.checks))

    # 4
    h2("4. Bozor kayfiyati", s_a() + s_h())
    if c.target_mean:
        rng = f", oraliq {usd(c.target_low)} dan {usd(c.target_high)} gacha" if c.target_low and c.target_high else ""
        H.append(p(f"Analitiklar o'rtacha maqsadi {usd(c.target_mean)}{up}{rng}." + (f" O'rtacha baho {c.rec_mean:.1f} (1 kuchli sotib olish, 5 sotish)." if c.rec_mean else "")))
    if c.recs:
        H.append(table(["Tavsiya", "Analitiklar"], [[RECS[k], n] for k, n in c.recs.items()]))
    H.append(checks([x for x in a.gate("smart").checks if x is not moat]))
    if c.days_to_cover:
        H.append(p(f"Short pozitsiyalarni yopish uchun o'rtacha hajmda {c.days_to_cover:.1f} kun kerak."))
    if c.news:
        h3("So'nggi yangiliklar")
        H.append("<ul>" + "".join(f"<li>{esc(n['date'])} {esc(n['title'])}{src(n['by'] or 'Yangilik', n['url'])}</li>" for n in c.news) + "</ul>")

    # 5
    h2("5. Texnik tahlil", s_q())
    if a.tech:
        t = a.tech
        H.append(img(charts.png(charts.price_panel, a), "Narx va harakatlanuvchi o'rtachalar") + checks(a.gate("tech").checks))
        H.append(table(["Daraja", "Narx"], [["52 haftalik eng yuqori" if t["bars"] >= 250 else "Tarixdagi eng yuqori", usd(t["high52"])]]
                       + [["Qarshilik", usd(x)] for x in reversed(t["resistance"])] + [["Hozirgi narx", usd(t["price"])]]
                       + [["Qo'llab-quvvatlash", usd(x)] for x in t["support"]]
                       + [["52 haftalik eng past" if t["bars"] >= 250 else "Tarixdagi eng past", usd(t["low52"])]]))
        H += [p(x) for x in plan_text(a).split("\n")]
    else:
        H.append(p("Narx tarixi yetarli emas."))

    # 6
    h2("6. Raqobatchilar bilan taqqoslash", s_q())
    if c.peers:
        me = c.peer_self or {}
        cols = [("pe", "P/E", 1), ("ev_ebitda", "EV/EBITDA", 1), ("ps", "P/S", 1), ("rev_g", "O'sish", None), ("op_m", "Op. marja", None), ("roe", "ROE", None)]
        line = lambda x: [x.get("ticker") or c.ticker, big(x.get("rev"))] + [pct(x.get(k)) if d is None else num(x.get(k), d) for k, _, d in cols]  # noqa: E731
        H.append(table(["Kompaniya", "Tushum"] + [n for _, n, _ in cols], [line(x) for x in ([me] if me else []) + c.peers]))
        total = sum(x["rev"] for x in [me] + c.peers if x.get("rev"))
        if me.get("rev") and total:
            H.append(p(f"Shu {len(c.peers) + 1} ta kompaniya jami tushumida {c.ticker} ulushi {me['rev'] / total:.0%}. Bu butun bozor ulushi emas." + todo))
        if a.peers["rows"]:
            f = lambda r, x: pct(x) if r["key"] in calc.HIGHER_BETTER else num(x, 1)  # noqa: E731
            H.append(p(f"Tengdoshlar reytingi: {a.peers['ball']}/{a.peers['max']} ball.")
                     + table(["Ko'rsatkich", c.ticker, "Mediana", "Necha % dan yaxshi", "Ball"],
                             [[r["label"], f(r, r["value"]), f(r, r["median"]), f"{r['pct']:.0f}%", f"{r['ball']}/5"] for r in a.peers["rows"]]))
    else:
        H.append(p("Tengdoshlar ma'lumoti kelmadi." + todo))

    # 7
    h2("7. Qiymat investori uchun", s_f() + s_q())
    if v["count"]:
        H.append(img(charts.png(charts.value_panel, a), "Qiymat modellari"))
    H.append(checks(a.gate("price").checks))
    mos = v["mos"]
    nav = v["bvps"]
    H.append(table(["Ko'rsatkich", "Qiymat"], [
        ["Ichki qiymat (modellar o'rtachasi)", usd(v["fair"])],
        ["Ichki qiymatga nisbatan chegirma", "yo'q, narx qiymatdan yuqori" if mos is not None and mos < 0 else pct(mos)],
        ["Sof aktivlar (NAV)", big(c.last("equity"))], ["Sof aktivlar, bir aksiyaga", usd(nav)], ["P/B", num(m["pb"])],
        ["FCF daromadliligi", pct(m["fcf_yield"])], ["Dividend daromadliligi", pct(c.div_yield)]]))
    H.append(sensitivity(a))
    g = a.gate("risk")
    h3(f"Xavf omillari: {ICON[g.status]} {g.summary}")
    H.append(checks(g.checks))

    # 8
    h2("8. O'sish investori uchun", s_f() + s_a())
    d = v["dcf"]
    H.append(table(["Ko'rsatkich", "Qiymat"], [
        ["Forward P/E", num(m["fpe"], 1)], ["PEG", num(m["peg"])], ["Yalpi marja", pct(div(c.last("gross"), c.last("revenue")))],
        ["Operatsion marja", pct(m["op_m"])], ["Erkin pul oqimi", big(c.last("fcf"))], ["FCF marja", pct(div(c.last("fcf"), c.last("revenue")))],
        [f"Tushum CAGR ({max(len(c.years) - 1, 0)} yil)", pct(calc.cagr(c.series("revenue")))], ["Analitiklar kutgan EPS o'sishi", pct(c.growth_est)],
        ["Bozor narxi talab qilayotgan FCF o'sishi", pct(d["implied_g"]) if d else "yo'q"]]))
    if d and d["implied_g"] is not None:
        H.append(p(f"Hozirgi narx FCF 5 yil davomida yiliga {d['implied_g']:.0%} o'sishini talab qiladi, ehtiyotkor farazimiz esa {d['g']:.0%}. "
                   + ("Kutilma farazdan yuqori: umidsizlik xavfi bor." if d["implied_g"] > d["g"] else "Kutilma farazdan past: ijobiy syurpriz uchun joy bor.")))
    H.append(p("Umumiy bozor hajmi (TAM) uchun ochiq strukturali ma'lumot yo'q." + todo))

    # 9
    h2("9. Investitsiya strategiyasi")
    for k, xs in swot(a, b).items():
        h3(k)
        H.append(bullets(xs or ["Raqamlarda aniq belgi topilmadi"]))
    if sc := scenarios(a):
        h3("Ssenariylar")
        H.append(table(["Ssenariy", "Faraz", "Narx", "Hozirgiga nisbatan"], sc))
    h3("Investor turi bo'yicha")
    H.append(table(["Investor", "Natija", "Sabab"], [[n, RULE[s], w] for n, s, w in investor_types(a)]))

    # 10
    h2("10. Bozor foni: Baffet indikatori", (src("FRED, Federal Reserve Z.1, kompaniyalar kapitalizatsiyasi", "https://fred.stlouisfed.org/series/" + buffett.EQUITY)
                                             + src("FRED, BEA, nominal YaIM", "https://fred.stlouisfed.org/series/" + buffett.GDP)) if b else "")
    if b:
        H.append(img(charts.png(charts.buffett_panel, b), "Baffet indikatori tarixi"))
        H += [f"<p>{x}</p>" for x in buffett.text(b).split("\n") if x and not x.startswith("Manba")]
    else:
        H.append(p("Ma'lumot kelmadi, keyinroq /baffet bilan tekshiring."))
    return "".join(H)


def md(text: str) -> str:
    """AI matni internetdan olingan bo'laklarni ham saqlaydi: avval HTML zararsizlantiriladi, keyin markdown."""
    safe = text.replace("&", "&amp;").replace("<", "&lt;")
    out = markdown.markdown(safe, extensions=["tables", "sane_lists"])
    out = re.sub(r'(href|src)="(?!https?://|#)[^"]*"', r'\1="#"', out)
    return out.replace("<table>", "<div class=t><table>").replace("</table>", "</table></div>")


def words(html: str) -> int:
    return len(re.sub(r"<[^>]+>", " ", html).split())


def build(a: Analysis, b: dict | None = None, ai_text: str | None = None) -> str:
    c, src = a.company, Sources("B" if ai_text else "")
    core = body(a, b, src, bool(ai_text))
    head = f"<h1>{esc(c.name)} ({c.ticker})</h1><p class=m>To'liq tahlil, {dt.date.today():%d.%m.%Y}. Moliyaviy maslahat emas.</p>"
    if ai_text:
        head += md(re.sub(r"^# .*\n", "", ai_text, count=1)) + "<h1>Hisob-kitob va grafiklar</h1>" \
            + p("Quyidagilar AI yozmagan: bot ochiq ma'lumotdan formulalar bilan hisoblagan.", "m")
    return ("<!DOCTYPE html><html lang=uz><head><meta charset=utf-8><meta name=viewport content='width=device-width,initial-scale=1'>"
            "<meta http-equiv=Content-Security-Policy content=\"default-src 'none'; img-src data:; style-src 'unsafe-inline'\">"
            f"<title>{esc(c.ticker)} tahlili</title><style>{CSS}</style></head><body>{head}{core}<h2>Manbalar</h2>{src.html()}</body></html>")
