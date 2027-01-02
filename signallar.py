"""Signal kartasi: har aksiya uchun hozir nima qilish, kirish, stop, TP1 va sababi. Skanerda hisoblanadi, bazada saqlanadi."""
from __future__ import annotations

import datetime as dt
import json
from html import escape as esc

import pandas as pd

from . import calc, gates, halal, scan, taymfreym
from .calc import cagr, div
from .gates import BAD, OK, WARN, pct
from .report import HALAL, HICON, usd
from .storage import Store

ZONE, CONF, NEAR, FAR, NONE, AVOID = "zona", "tasdiq", "yaqin", "kut", "yoq", "chet"
NAMES = {ZONE: "🟢 Kirish zonasida, tasdiq bor", CONF: "🔵 Zonada, tasdiq kutilmoqda", NEAR: "🟡 Kirishga yaqin", FAR: "⏳ Narx tushishini kutish", NONE: "⚪️ Hozir signal yo'q", AVOID: "🔴 Chetlang"}
PAGE = 12
RISK = {OK: "past", WARN: "o'rta", BAD: "yuqori"}


def place(price: float, plan: dict | None, armed: bool, avoid: bool, conf: dict | None = None) -> str:
    """Narxning rejaga nisbatan joyi. Jonli narx bilan qayta chaqiriladi. conf: taymfreym.confirm natijasi."""
    if avoid:
        return AVOID
    if not armed or not plan or price <= plan["stop"]:
        return NONE
    if scan.in_zone(price, plan["entry"], plan["stop"]):
        return ZONE if conf and conf["ok"] else CONF
    return NEAR if price <= plan["entry"] * scan.NEAR else FAR


def falling_line(h: pd.DataFrame, a: float) -> float | None:
    """Cho'qqilardan o'tgan tushuvchi chiziqning bugungi qiymati, grafikdagi g'oyalar bilan bir xil oynadan."""
    x = h.tail(taymfreym.LINE_DAYS)
    ln = taymfreym.trendline(x, taymfreym.swings(x)[1], a, False)
    return ln["now"] if ln and ln["k"] < 0 else None


def reasons(a: gates.Analysis, today: dt.date) -> tuple[list[str], list[str]]:
    """(nima uchun kirish mumkin, nima qarshi). Faqat bot hisoblagan raqamlar."""
    c, t, st = a.company, a.tech, {g.key: g for g in a.gates}
    p, pro, con = t and t["plan"], [], []
    fair = a.val["fair"]
    if c.source != scan.FUND:
        if st["health"].status == OK:
            pro.append("Moliyaviy sog'lom: qarz, likvidlik va pul oqimida qizil mezon yo'q")
        elif st["health"].status in (BAD, WARN):
            con.append("Moliyaviy sog'liqda qizil mezon bor: " + ", ".join(x.name for x in st["health"].checks if x.status == BAD))
        else:
            con.append("Moliyaviy sog'liqni baholashga ma'lumot yetarli emas")
        eq, ni = c.last("equity"), c.last("net_income")
        roe = div(ni, eq) if eq and eq > 0 else None
        if st["profit"].status == OK:
            pro.append("Rentabelligi yaxshi" + (f": ROE {pct(roe)}" if roe is not None else ""))
        elif st["profit"].status == BAD:
            con.append("Rentabelligi past" + (f": ROE {pct(roe)}" if roe is not None else ""))
        g = cagr(c.series("revenue"))
        if st["growth"].status == OK:
            pro.append("Kompaniya o'syapti" + (f" (tushum yiliga {g:+.0%})" if g is not None else ""))
        elif st["growth"].status == BAD:
            con.append(f"Tushum o'syapti (yiliga {g:+.0%}), lekin foyda va marja pasaygan" if g is not None and g >= 0.04 else "O'sishi sust" + (f" (tushum yiliga {g:+.0%})" if g is not None else ""))
        if fair and st["price"].status == OK:
            pro.append(f"Modellar bo'yicha arzon: adolatli qiymat {usd(fair)}")
        elif st["price"].status == BAD:
            con.append("Modellar bo'yicha qimmat" + (f": adolatli qiymat {usd(fair)}" if fair else "")
                       + (". GAAP foyda bir martalik xarajat tufayli past bo'lishi mumkin" if calc.distorted(c) else ". Farq juda katta: modellar bu kompaniyaga mos kelmasligi mumkin" if fair and c.price and fair < c.price / 2 else ""))
        if c.target_mean and c.price:
            up = c.target_mean / c.price - 1
            if up >= 0.10:
                pro.append(f"Analitiklar o'rtacha maqsadi {usd(c.target_mean)} ({up:+.0%})")
            elif up < 0:
                con.append(f"Narx analitiklar maqsadidan yuqori ({usd(c.target_mean)})")
    if st["tech"].status == OK:
        pro.append("Trend ko'tariluvchi: narx 200 kunlik o'rtachadan yuqori")
    elif st["tech"].status == BAD:
        con.append("Trend tushuvchi: narx 50 va 200 kunlik o'rtachadan past")
    if t and t["rsi"] < 30:
        pro.append(f"Haddan ortiq sotilgan (RSI {t['rsi']:.0f}): qaytish ehtimoli bor")
    elif t and t["rsi"] > 70:
        con.append(f"Haddan ortiq sotib olingan (RSI {t['rsi']:.0f})")
    if not p:
        con.append("Yaqin qo'llab-quvvatlash darajasi yo'q, stop qo'yish qiyin")
    elif p["rr"] >= scan.MIN_RR:
        pro.append(f"Kirish qo'llab-quvvatlash darajasi {usd(t['support'][0])} yonida: foyda/risk {p['rr']:.1f}")
    else:
        con.append(f"Foyda/risk {p['rr']:.1f}: 1.5 dan past, TP1 juda yaqin")
    if t and st["tech"].status != BAD and taymfreym.falling(c.history):
        con.append("Kunlik cho'qqi va tublar pasayyapti: trend pastga")
    if c.history is not None and scan.pinned(c):
        con.append("Narx deyarli qimirlamayapti: kompaniya sotib olinayotgan bo'lishi mumkin, signal berilmaydi")
    if p and (top := falling_line(c.history, t["atr"])) and p["entry"] <= top < p["tp1"]:
        con.append(f"Kirish va TP1 orasida tushuvchi trend chizig'i bor: {usd(top)}")
    if st["risk"].status == BAD:
        con.append(f"Xavfi yuqori: xavf bali {a.risk_score:.0f}/100, yuqorisi xavfsizroq")
    days = (dt.date.fromisoformat(c.earnings_date) - today).days if c.earnings_date else -1
    if 0 <= days <= 7:
        con.append(f"Hisobot {days} kundan keyin: narx keskin o'zgarishi mumkin")
    return pro, con


def build(a: gates.Analysis, today: dt.date) -> dict:
    c, p = a.company, (a.tech and a.tech["plan"]) or None
    pro, con = reasons(a, today)
    armed, avoid, h = scan.armed(a), scan.rejected(a), c.history
    conf, plan = (taymfreym.confirm(h), taymfreym.strategy(h, a.tech)) if a.tech else (None, None)
    return {"t": c.ticker, "n": c.name, "s": "" if c.source == scan.FUND else c.sector, "p": c.price, "day": (c.history.index[-1].date() if c.history is not None else today).isoformat(),
            "plan": p and {k: p[k] for k in ("low", "entry", "stop", "tp1", "tp2", "rr")}, "armed": armed, "avoid": avoid, "green": scan.green(a),
            "score": a.composite or 0, "fund": c.source == scan.FUND, "why": a.verdict_why, "pro": pro, "con": con,
            "halal": None if c.source == scan.FUND else halal.screen(c)["status"], "st": place(c.price, p, armed, avoid, conf),
            "conf": conf, "strat": plan, "tscore": taymfreym.study(h)["score"] if a.tech else None,
            "fscore": a.scores.get("Fundamental"), "risk": a.gate("risk").status}


def action(x: dict, st: str, price: float) -> list[str]:
    """Birinchi qatorlar: hozir nima qilish."""
    p = x["plan"]
    if st == AVOID:
        return ["🔴 <b>KIRMANG</b>", esc(x["why"][:1].upper() + x["why"][1:])]
    if st == ZONE:
        return ["🟢 <b>KIRISH MUMKIN</b>", f"Narx kirish zonasida: {usd(p['stop'])} dan yuqori, {usd(p['entry'])} gacha. Undan yuqoriga chiqsa, kutish kerak."]
    if st == CONF:
        return ["🔵 <b>TASDIQ KUTING</b>", "Narx kirish zonasida, lekin qaytish hali tasdiqlanmagan. Kerak: hajm belgisi va yana kamida bittasi."]
    if st in (NEAR, FAR):
        return ["🟡 <b>YAQIN, KUTING</b>" if st == NEAR else "⏳ <b>KUTING</b>",
                f"Narx {usd(p['entry'])} gacha tushsa kiring. Hozir undan {price / p['entry'] - 1:.1%} yuqori."]
    if p and price <= p["stop"]:
        return ["⚪️ <b>REJA BEKOR</b>", "Narx stop darajasidan pastga tushgan, keyingi skanerni kuting."]
    return ["⚪️ <b>HOZIR SIGNAL YO'Q</b>", "Kirish shartlari to'liq bajarilmagan, sababi pastda."]


def card(x: dict, live: float | None = None) -> str:
    price, conf = live or x["p"], x.get("conf")
    st, p = place(price, x["plan"], x["armed"], x["avoid"], conf), x["plan"]
    L = [f"📡 <b>{x['t']}</b> · {esc(x['n'])}", f"Narx <b>{usd(price)}</b>" + ("" if live else f" ({x['day'][8:]}.{x['day'][5:7]} yopilishi)"), "", *action(x, st, price)]
    if st in (ZONE, CONF) and conf:
        L += [f"{'✅' if ok else '▫️'} {name}" for name, ok in conf["items"]]
        if scan.short_day(x["day"]):
            L.append("⚠️ Qisqa savdo kuni edi: hajm odatdagidan past, belgilar to'liq kunda aniqroq bo'ladi.")
    if p:
        real = st in (ZONE, CONF, NEAR, FAR)
        L += ["", "<b>Reja</b>" if real else "<b>Texnik darajalar (signal emas)</b>",
              f"Kirish: <b>{usd(p['entry'])}</b>" + (f" (zona {usd(p['low'])} - {usd(p['entry'])})" if p.get("low") else ""), f"Stop: <b>{usd(p['stop'])}</b> ({p['stop'] / p['entry'] - 1:+.1%})",
              f"TP1: <b>{usd(p['tp1'])}</b> ({p['tp1'] / p['entry'] - 1:+.1%})", f"TP2: {usd(p['tp2'])} ({p['tp2'] / p['entry'] - 1:+.1%})",
              f"Foyda/risk: <b>{scan.reward(p, price):.1f}</b> " + ("(hozirgi narxdan)" if scan.in_zone(price, p["entry"], p["stop"]) else "(kirish narxidan)")]
    if x.get("strat"):
        y = x["strat"]
        L += ["", f"🎯 Strategiya: <b>{y['name']}</b>, shartlar {y['met']}/{y['of']}" if y["clear"] else f"🎯 Strategiya aniq emas ({y['name']} shartlari {y['met']}/{y['of']})"]
    if x["pro"]:
        L += ["", "<b>Nima uchun kirish mumkin</b>" if not x["avoid"] else "<b>Yaxshi tomoni</b>"] + [f"✅ {esc(r)}" for r in x["pro"]]
    if x["con"]:
        L += ["", "<b>Nima qarshi</b>"] + [f"⚠️ {esc(r)}" for r in x["con"]]
    L.append("")
    if x["fund"]:
        L.append("Fond yoki obligatsiya: hisoboti yo'q, signal faqat narx bo'yicha.")
    else:
        L.append(f"{x['green']}/7 darvoza yashil" + (f", ball {x['score']:.0f}/100" if x["score"] else ""))
        if x.get("fscore") is not None and x.get("tscore") is not None:
            L.append(f"Fundamental {x['fscore']:.0f}/100 · Texnik {x['tscore']}/100 · Xavf: {RISK.get(x['risk'], "noma'lum")}")
        L.append(f"☪️ Halollik (AAOIFI): {HALAL[x['halal']]}")
    L.append("<i>Avtomatik hisob, moliyaviy maslahat emas.</i>")
    return "\n".join(L)


# ---------- saqlash va ro'yxat ----------
def order(x: dict) -> float:
    """Bo'limdagi o'rni. Signal bo'lsa foyda/risk, qolganida yashil darvozalar bo'yicha."""
    return scan.reward(x["plan"], x["p"]) if x["st"] in (ZONE, CONF, NEAR, FAR) else x["green"] + x["score"] / 1000


def save(s: Store, cards: list[dict]) -> None:
    with s.db:
        s.db.executemany("INSERT OR REPLACE INTO cards VALUES(?,?,?,?)", [
            (x["t"], x["st"], order(x), json.dumps(x, ensure_ascii=False)) for x in cards])


def expire(s: Store) -> None:
    """Qoidalar o'zgarganda: eski kartalar signal sifatida ko'rinmaydi, eski rejalar bo'yicha xabar ketmaydi. Yangi hisob ularni almashtiradi.
    Nomi va halolligi qoladi: kanal posti tekshiruvi shulardan foydalanadi."""
    s.run("UPDATE cards SET st=''")
    s.run("UPDATE signals SET armed=0")


def load(s: Store, ticker: str) -> dict | None:
    r = s.run("SELECT body FROM cards WHERE ticker=? AND st<>''", ticker)
    return json.loads(r[0]["body"]) if r else None


def counts(s: Store) -> dict[str, int]:
    return {r["st"]: r["n"] for r in s.run(f"SELECT st, count(*) AS n FROM cards WHERE st<>'' AND ticker IN ({s.scope}) GROUP BY st")}


def page(s: Store, st: str, n: int) -> tuple[list[dict], int]:
    """Bo'limning n-sahifasi (0 dan), kuchlisi oldin; ikkinchisi: sahifalar soni."""
    total = counts(s).get(st, 0)
    rows = s.run(f"SELECT body FROM cards WHERE st=? AND ticker IN ({s.scope}) ORDER BY rank DESC, ticker LIMIT ? OFFSET ?", st, PAGE, n * PAGE)
    return [json.loads(r["body"]) for r in rows], max(1, -(-total // PAGE))


def line(x: dict) -> str:
    p, h = x["plan"], HICON.get(x["halal"], "")
    head = f"<b>{x['t']}</b> {usd(x['p'])}"
    if p and not x["avoid"]:
        head += f" · kirish {usd(p['entry'])} · stop {usd(p['stop'])} · TP1 {usd(p['tp1'])} · f/r {scan.reward(p, x['p']):.1f}"
    return head + (f" · ☪️{h}" if h else "")
