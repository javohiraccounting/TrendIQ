"""24-versiya mantig'i: taklif havolasi, 7 kunlik reja, savdo xatolari va dividendlar.

Bu yerda Telegram yo'q: funksiyalar bazani yoki tayyor qatorlarni oladi va oddiy lug'at, ro'yxat qaytaradi.
Sayt yoki mobil ilova shularni to'g'ridan-to'g'ri chaqirishi mumkin. Telegramdagi ko'rinishi: imkon.py.
"""
from __future__ import annotations

import datetime as dt
import hashlib
import json
import secrets
import statistics
from collections import defaultdict, deque

from .storage import Store

# ---------- taklif havolasi ----------
REF = "do_"             # havoladagi belgi: ?start=do_KOD


def ref_code(s: Store, uid: str, name: str) -> str:
    """Foydalanuvchining doimiy kodi. Akkaunt raqami havolada ko'rinmaydi."""
    s.run("INSERT OR IGNORE INTO takliflar VALUES(?,?,?)", uid, secrets.token_hex(5), name[:40])
    s.run("UPDATE takliflar SET name=? WHERE uid=?", name[:40], uid)
    return s.run("SELECT code FROM takliflar WHERE uid=?", uid)[0]["code"]


def ref_who(s: Store, uid: str) -> str:
    """Kelgan odam faqat xesh bo'lib yoziladi: ma'lumotini o'chirgan odam qayta kirib, ikki marta sanalmasin."""
    if not s.get("ref_salt"):
        s.set("ref_salt", secrets.token_hex(16))
    return hashlib.sha256(f"{s.get('ref_salt')}:{uid}".encode()).hexdigest()[:32]


def ref_arrive(s: Store, uid: str, code: str, day: dt.date) -> bool:
    """Botga birinchi marta shu havola bilan kirdi. O'z havolasi va mavjud bo'lmagan kod sanalmaydi."""
    owner = s.run("SELECT uid FROM takliflar WHERE code=?", code)
    if not owner or owner[0]["uid"] == uid:
        return False
    return bool(s.run("INSERT OR IGNORE INTO kelganlar(who,code,at) VALUES(?,?,?) RETURNING who", ref_who(s, uid), code, day.isoformat()))


def ref_live(s: Store, uid: str) -> str:
    """Taklif bilan kelgan odam botdan foydalana boshladi: bir marta taklif qilganning akkaunti qaytadi."""
    if not s.run("SELECT 1 FROM kelganlar WHERE live=0 LIMIT 1"):
        return ""
    r = s.run("UPDATE kelganlar SET live=1 WHERE who=? AND live=0 RETURNING code", ref_who(s, uid))
    by = s.run("SELECT uid FROM takliflar WHERE code=?", r[0]["code"]) if r else []
    return by[0]["uid"] if by else ""


def ref_count(s: Store, uid: str) -> tuple[int, int]:
    """(havola bilan kirganlar, ulardan botdan foydalana boshlaganlar)."""
    r = s.run("SELECT count(*) AS n, coalesce(sum(live),0) AS live FROM kelganlar JOIN takliflar USING(code) WHERE uid=?", uid)[0]
    return r["n"], r["live"]


def ref_top(s: Store, n: int = 10) -> list[dict]:
    return [dict(r) for r in s.run("SELECT name, count(*) AS n, sum(live) AS live FROM kelganlar JOIN takliflar USING(code) GROUP BY uid ORDER BY live DESC, n DESC, name LIMIT ?", n)]


def ref_forget(s: Store, uid: str) -> None:
    s.run("DELETE FROM takliflar WHERE uid=?", uid)


# Sovg'a darslar: har faol do'st uchun bittadan ochiladi. Matnlar bot uchun yozilgan, kurs slaydlaridan olinmagan
SOVGA: list[tuple[str, str]] = [
("Birinchi dollardan oldin: uchta tayyorgarlik", """Aksiya olishdan oldin uch narsa joyida bo'lsin. Aks holda eng yomon paytda sotishga majbur bo'lasiz.

<b>1. Favqulodda jamg'arma</b>
Kamida 3 oylik zarur xarajat, istalgan kuni olsa bo'ladigan joyda. Oylik xarajat 5 mln so'm bo'lsa, bu 15 mln so'm.

<b>2. Qimmat qarz yo'q</b>
Yiliga 30% foizli qarz turganda, aksiyadan 10% kutish mantiqsiz: qarzni yopish kafolatlangan 30% tejaydi.

<b>3. Muddat</b>
Yaqin 3 yilda kerak bo'ladigan pul (to'y, uy, o'qish) aksiyaga qo'yilmaydi. Bozor bir necha yil pastda turishi mumkin.

<b>Vazifa</b>
Uchta raqamni yozing: oylik zarur xarajat, hozirgi jamg'arma, eng qimmat qarzning foizi. Shunda qayerdan boshlashingiz ko'rinadi."""),
("Bo'lib-bo'lib olish: vaqtni topishga urinmaslik", """Ko'pchilik "eng past narxni" kutadi va yillab kutib qoladi. Bo'lib-bo'lib olishda har oy bir xil summa qo'yiladi, narxga qaralmaydi.

<b>Misol (shartli)</b>
Har oy $100. Narxlar: $50, $40, $25, $40.
Olinadi: 2 + 2,5 + 4 + 2,5 = 11 ta. Sarf $400, o'rtacha narx $36,36.
To'rt oyning oddiy o'rtacha narxi esa $38,75: arzon oyda ko'proq olganingiz uchun sizniki pastroq.

<b>Qachon ishlamaydi</b>
Kompaniyaning o'zi buzilayotgan bo'lsa, tushgan sari olish zararni kattalashtiradi. Bu usul bitta zaif aksiya uchun emas, keng tarqatilgan portfel uchun.

<b>Vazifa</b>
Har oy qaysi kuni, qancha qo'yishingizni oldindan yozing. Kun oylik tushgan kunning ertasi bo'lsa, unutilmaydi."""),
("Savdo jurnali: o'z xatosini ko'radigan investor", """Xotira yaxshi savdolarni eslab, yomonlarini unutadi. Jurnal esa ikkalasini ham saqlaydi.

<b>Har savdoga besh qator</b>
1. Nega oldim: bitta gap.
2. Kirish narxi va soni.
3. Stop: qayerda xato qilganimni tan olaman.
4. Maqsad: qayerda foydani olaman.
5. Yopilgandan keyin: rejaga amal qildimmi, ha yoki yo'q.

<b>Nimaga qaraladi</b>
Foyda summasiga emas, beshinchi qatorga. Rejaga amal qilib ko'rilgan zarar yaxshi savdo. Rejasiz kelgan foyda esa yomon odatni mustahkamlaydi.

<b>Vazifa</b>
Botda /pozitsiya bilan stop va TP yozib boring. 5 ta savdo yopilgach, /xatolarim takrorlanayotgan xatoni ko'rsatadi."""),
("Foiz va risk: nechta aksiya olish kerak", """Savol "qancha topaman?" emas, "xato qilsam, qancha yo'qotaman?" dan boshlanadi.

<b>Hisob</b>
Kapital $2 000, bitta savdodagi risk 1%, ya'ni $20.
Kirish $40, stop $38: bitta aksiyada risk $2.
$20 / $2 = 10 ta aksiya, $400.

Lekin $400 kapitalning 20% i. Bitta aksiya 10% dan oshmasin desangiz, 5 ta olinadi. Ikki chegaraning kichigi tanlanadi.

<b>Nega 1%</b>
Ketma-ket 10 ta zarar 1% riskda hisobni taxminan 10% ga kamaytiradi. 10% riskda esa 65% ga. Birinchisidan qaytish oson, ikkinchisidan deyarli imkonsiz.

<b>Vazifa</b>
/portfel bilan kapital va riskni kiriting, keyin /hajm bilan bitta savdoni hisoblang."""),
("Dividend: pul kelyapti, lekin nimaning hisobidan", """Dividend kompaniya foydasining egalariga beriladigan qismi. Lekin yuqori dividend har doim yaxshi belgi emas.

<b>Uchta tekshiruv</b>
1. <b>Foydaning qancha qismi ketyapti?</b> 60% gacha odatda xotirjam. 100% dan oshsa, kompaniya topganidan ko'p to'layapti.
2. <b>Naqd pul yetadimi?</b> Dividend erkin pul oqimidan to'lanishi kerak, qarzdan emas.
3. <b>Foiz nega baland?</b> 10% dividend ko'pincha narx qattiq tushganini bildiradi. Bozor uning qisqarishini kutayotgan bo'lishi mumkin.

<b>Ex-dividend kuni</b>
Shu kundan oldin egasi bo'lganlar dividend oladi. O'sha kuni narx odatda dividend miqdoricha pastroq ochiladi, shuning uchun faqat dividend uchun bir kun oldin olish foyda bermaydi.

<b>Vazifa</b>
/dividend ni oching va aksiyalaringizdan biriga shu uch savolni bering."""),
]


# ---------- 7 kunlik reja ----------
# (dars raqami, mavzu, demo savdodagi mashq, tekshiruv turi: "" bo'lsa, odam o'zi belgilaydi)
REJA: list[tuple[int, str, str, str]] = [
    (1, "Investor kabi o'ylash", "Demo savdoda bitta aksiyani 3% ga oling. Avval nega aynan shu kompaniya ekanini bir gapda yozib qo'ying.", "buy1"),
    (2, "Hisobotni o'qish", "Demo hisobga boshqa kompaniyani qo'shing. Tanlashdan oldin /tahlil bilan hisobotidagi raqamlarni ko'ring.", "two"),
    (3, "Kompaniya sog'ligi", "Demo hisobdagi har bir aksiyani /tahlil bilan tekshiring. Sog'lik qizil bo'lsa, uni demo hisobda soting.", ""),
    (4, "Foydasi haqiqiymi", "Demo hisobda bitta aksiyani soting va natijasini ko'ring. Foyda ham, zarar ham shu mashqda bepul.", "sold"),
    (5, "O'sish sifati", "/solishtir bilan ikki kompaniyani solishtiring va yaxshirog'ini demo hisobda 3% ga oling.", "buy3"),
    (6, "Qiymat va narx", "Demo hisobdagi bitta aksiyaning narxini /tahlil dagi model qiymati bilan solishtiring. Qimmat chiqsa, nega ushlab turganingizni yozing.", ""),
    (8, "Xavf va ulushlar", "Demo portfelni tartibga keltiring: kamida 2 ta aksiya bo'lsin, birortasi 10% dan oshmasin.", "share"),
]
NEED = {"buy1": "Demo hisobda hali xarid yo'q.", "two": "Demo hisobda ikki xil aksiya olingan bo'lishi kerak.", "sold": "Demo hisobda hali sotilgan aksiya yo'q.",
        "buy3": "Demo hisobda jami uchta xarid bo'lishi kerak.", "share": "Demo hisobda kamida 2 ta aksiya bo'lsin va birortasi 10% dan oshmasin."}
IDLE = 2                # ketma-ket shuncha kun hech narsa qilinmasa, reja to'xtab turadi


def plan(s: Store, uid: str) -> dict:
    """{} bo'lsa, boshlanmagan. n: oxirgi yuborilgan kun, sent: sanasi, ex: bajarilgan mashqlar, state: on, pause, done, off."""
    return json.loads(s.get(f"reja:{uid}", "{}"))


def plan_save(s: Store, uid: str, p: dict) -> dict:
    s.set(f"reja:{uid}", json.dumps(p))
    return p


def plan_start(s: Store, uid: str, day: dt.date) -> dict:
    return plan_save(s, uid, {"n": 1, "sent": day.isoformat(), "ex": [], "idle": 0, "state": "on"})


def plan_done(p: dict, best: dict[int, int], n: int) -> tuple[bool, bool]:
    """n-kun: (testi topshirilganmi, mashqi bajarilganmi)."""
    return REJA[n - 1][0] in best, n in p["ex"]


def plan_step(p: dict, best: dict[int, int], day: dt.date) -> str:
    """Yangi kunda keyingi qadam: "" hali vaqti emas, "next" keyingi kun, "pause" ikki kun qaralmagan, "done" reja tugadi. p o'zgaradi, saqlash chaqirganga qoladi."""
    if p.get("state") != "on" or p["sent"] >= day.isoformat():
        return ""
    p["idle"] = 0 if any(plan_done(p, best, p["n"])) else p["idle"] + 1
    p["sent"] = day.isoformat()
    if p["n"] >= len(REJA):
        p["state"] = "done"
        return "done"
    if p["idle"] >= IDLE:
        p["state"] = "pause"
        return "pause"
    p["n"] += 1
    return "next"


def exercise_ok(kind: str, live: list, done: list, cash: float) -> bool:
    """Mashq demo hisobdan tekshiriladi. live, done: ochiq va yopilgan bitimlar."""
    total = cash + sum(r["qty"] * r["entry"] for r in live)
    share: dict[str, float] = defaultdict(float)
    for r in live:
        share[r["ticker"]] += r["qty"] * r["entry"] / total if total > 0 else 1
    return {"buy1": len(live) + len(done) >= 1, "two": len({r["ticker"] for r in (*live, *done)}) >= 2, "sold": bool(done), "buy3": len(live) + len(done) >= 3,
            "share": len(share) >= 2 and max(share.values()) <= 0.1005}.get(kind, True)


# ---------- savdo xatolari ----------
SPAN, ENOUGH = 180, 5               # oxirgi shuncha kun; kamida shuncha yopilgan savdo. Quyidagi chegaralar ham bizning tanlov
AGAIN, OFTEN = 3, 0.3               # xato takrorlangan deyish uchun: kamida 3 marta va tegishli savdolarning 30% i


def walk(trades: list) -> tuple[dict[str, list[dict]], list[tuple[str, str]], list[dict]]:
    """IBKR savdolari bo'yicha FIFO: (tushayotganda qo'shib olishlar aksiya bo'yicha, zarardan keyin qayta kirishlar, yopilishlar: necha kun ushlangan)."""
    lots: dict[tuple, deque] = defaultdict(deque)
    down, back, closed, lost = defaultdict(list), [], [], {}
    for r in sorted(trades, key=lambda r: r["day"]):
        key, q = (r["acct"], r["ticker"]), r["qty"]
        have = lots[key]
        if q > 0 and not r["pnl"]:
            n = sum(x[0] for x in have)
            avg = sum(x[0] * x[1] for x in have) / n if n else 0
            if n and r["day"] > have[-1][2] and 0.5 < r["price"] / avg < 0.97:       # yarmidan ham past narx split bo'lishi mumkin
                down[r["ticker"]].append({"day": r["day"], "q": q, "p": r["price"]})
            if not n and key in lost and 0 <= (dt.date.fromisoformat(r["day"]) - dt.date.fromisoformat(lost[key])).days <= 3:
                back.append((r["ticker"], r["day"]))
            if not n:
                lost.pop(key, None)
            have.append([q, r["price"], r["day"]])
        elif q < 0 and r["pnl"]:
            if have:
                closed.append({"t": r["ticker"], "day": r["day"], "held": (dt.date.fromisoformat(r["day"]) - dt.date.fromisoformat(have[0][2])).days, "pnl": r["pnl"]})
            left = -q
            while have and left > 1e-9:
                n = min(left, have[0][0])
                have[0][0] -= n
                left -= n
                if have[0][0] <= 1e-9:
                    have.popleft()
            if not have and r["pnl"] < 0:
                lost[key] = r["day"]
    return down, back, closed


def mistakes(s: Store, today: dt.date) -> dict:
    """{"n": savdolar, "total": natija, "unknown": rejasi yozilmagan savdolar, "found": [{"key", "n", "of", "loss", "tickers", ...}]}, eng qimmatga tushgani oldin."""
    since = (today - dt.timedelta(days=SPAN)).isoformat()
    rows = [dict(r) | {"pnl": r["qty"] * (r["exit"] - r["entry"])} for r in s.run("SELECT * FROM journal WHERE closed>=? ORDER BY closed, id", since)]
    out = {"n": len(rows), "total": sum(r["pnl"] for r in rows), "unknown": sum(not r["plan"] for r in rows), "found": []}
    if len(rows) < ENOUGH:
        return out

    def add(key: str, bad: list[dict], of: int, always: bool = False, **more) -> None:
        if len(bad) >= AGAIN and (always or len(bad) >= OFTEN * of):
            out["found"].append({"key": key, "n": len(bad), "of": of, "loss": -sum(min(r["pnl"], 0) for r in bad), "tickers": list(dict.fromkeys(r["ticker"] for r in reversed(bad)))[:5]} | more)
    long = [r for r in rows if r["qty"] > 0]
    known = [r for r in long if r["plan"]]
    add("nostop", [r for r in known if not r["stop"]], len(known))
    held = [r for r in known if r["stop"] and r["stop"] < r["entry"]]
    add("late", [r for r in held if r["exit"] < r["stop"] * 0.99], len(held))
    aimed = [r for r in known if r["tp"] and r["tp"] > r["entry"] and r["pnl"] > 0]
    add("early", [r for r in aimed if (r["exit"] - r["entry"]) / (r["tp"] - r["entry"]) < 0.5], len(aimed))
    win, lose = [r["pnl"] for r in rows if r["pnl"] > 0], [r for r in rows if r["pnl"] < 0]
    if len(win) >= AGAIN and len(lose) >= AGAIN:
        w, l = statistics.mean(win), -statistics.mean(r["pnl"] for r in lose)
        if l >= 1.3 * w:
            add("payoff", lose, len(rows), always=True, win=w, lose=l)
    cap = float(s.get("capital") or 0)
    if cap:
        add("big", [r for r in long if r["qty"] * r["entry"] > 0.105 * cap], len(long))
    down, back, closed = walk(s.run("SELECT * FROM trades ORDER BY day, rowid"))
    down = {t: x for t, xs in down.items() if (x := [y for y in xs if y["day"] >= since])}
    if sum(map(len, down.values())) >= AGAIN:
        ts = sorted(down, key=lambda t: -len(down[t]))
        out["found"].append({"key": "down", "n": sum(map(len, down.values())), "of": 0, "loss": -sum(min(r["pnl"], 0) for r in rows if r["ticker"] in down), "tickers": ts[:5]})
    back = [x for x in back if x[1] >= since]
    if len(back) >= AGAIN:
        out["found"].append({"key": "back", "n": len(back), "of": 0, "loss": 0.0, "tickers": list(dict.fromkeys(t for t, _ in reversed(back)))[:5]})
    days = [(x["held"], x["pnl"], x["t"]) for x in closed if x["day"] >= since]
    days += [((dt.date.fromisoformat(r["closed"][:10]) - dt.date.fromisoformat(r["opened"][:10])).days, r["pnl"], r["ticker"]) for r in long if not r["ibkr"] and r["opened"]]
    up, dn = [d for d, p, _ in days if p > 0], [d for d, p, _ in days if p < 0]
    if len(up) >= AGAIN and len(dn) >= AGAIN and statistics.mean(dn) >= max(1.5 * statistics.mean(up), statistics.mean(up) + 2):
        out["found"].append({"key": "slow", "n": len(dn), "of": len(days), "loss": -sum(p for _, p, _ in days if p < 0), "tickers": list(dict.fromkeys(t for d, p, t in sorted(days, reverse=True) if p < 0))[:5],
                             "win": statistics.mean(up), "lose": statistics.mean(dn)})
    month = [r for r in rows if r["closed"] >= (today - dt.timedelta(days=30)).isoformat()]
    if len(month) >= 15:
        out["found"].append({"key": "many", "n": len(month), "of": 0, "loss": -sum(min(r["pnl"], 0) for r in month), "tickers": []})
    out["found"].sort(key=lambda x: -x["loss"])
    return out


# ---------- dividend ----------
def dividend(d: dict, today: dt.date) -> dict | None:
    """Yahoo ma'lumotidan keyingi dividend. sure: kuni e'lon qilingan, aks holda oldingi oraliqlardan taxmin.
    amount: bitta aksiyaga oxirgi to'langan summa, year: yillik taxmin. soon: ex-kuni o'tgan, lekin puli hali tushmagani."""
    day = dt.date.fromisoformat
    paid = [(day(a), v) for a, v in d["paid"]]
    ex, pay = (day(d[k]) if d.get(k) else None for k in ("ex", "pay"))
    if not paid or (today - paid[-1][0]).days > 400 and not (ex and ex >= today):        # to'lashni to'xtatgan
        return None
    gaps = [(b[0] - a[0]).days for a, b in zip(paid, paid[1:])][-4:]
    gap = max(statistics.median(gaps), 25) if gaps else 0
    amount = paid[-1][1]
    out = {"ex": None, "pay": None, "sure": False, "amount": amount, "year": amount * max(round(365 / gap), 1) if gap else amount, "soon": None}
    if ex and ex >= today:
        out.update(ex=ex, pay=pay if pay and pay >= ex else None, sure=True)
    elif gap and (today - paid[-1][0]).days <= 1.6 * gap:
        guess = paid[-1][0] + dt.timedelta(days=round(gap))
        near = [x for x in (d + dt.timedelta(days=364) for d, _ in paid) if abs((x - guess).days) <= 30]        # odatda har yili bir paytda
        guess = min(near, key=lambda x: abs((x - guess).days), default=guess)
        out["ex"] = max(guess, today + dt.timedelta(days=1))
    if pay and pay >= today and ex and ex < today:
        out["soon"] = {"ex": ex, "pay": pay}
    return out


def dividends(s: Store, names: list[str], today: dt.date) -> tuple[list[dict], list[str], list[str]]:
    """(dividendli aksiyalar yaqini oldin, to'lamaydiganlar, ma'lumoti hali olinmaganlar). qty: ochiq pozitsiyadagi soni."""
    have = {r["ticker"]: json.loads(r["body"]) for r in s.run(f"SELECT * FROM dividends WHERE ticker IN ({','.join('?' * len(names))})", *names)}
    qty: dict[str, float] = defaultdict(float)
    first: dict[str, str] = {}
    for p in s.positions():
        qty[p["ticker"]] += p["qty"]
        first[p["ticker"]] = min(first.get(p["ticker"], "9"), p["opened"] or "9")
    rows, none = [], []
    for t in names:
        if t not in have:
            continue
        x = dividend(have[t], today)
        if not x:
            none.append(t)
            continue
        if x["soon"] and not (qty[t] > 0 and first[t] < x["soon"]["ex"].isoformat()):       # ex-kunidan keyin olingan
            x["soon"] = None
        rows.append(x | {"t": t, "qty": max(qty[t], 0)})
    return sorted(rows, key=lambda x: (x["ex"] or dt.date.max, x["t"])), none, [t for t in names if t not in have]


def dividend_stale(s: Store, names: list[str], today: dt.date) -> list[str]:
    """Yangilash kerak bo'lganlari: 3 kundan eski yoki yo'q."""
    fresh = {r["ticker"] for r in s.run("SELECT ticker FROM dividends WHERE day>?", (today - dt.timedelta(days=3)).isoformat())}
    return [t for t in names if t not in fresh]


def dividend_save(s: Store, t: str, d: dict, today: dt.date) -> None:
    s.run("INSERT OR REPLACE INTO dividends VALUES(?,?,?)", t, today.isoformat(), json.dumps(d))
