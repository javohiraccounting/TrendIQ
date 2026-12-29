"""29 va 30-versiya: "Toshkent" respublika fond birjasi bo'limi. Ilovadagi "UZ birja" tugmasi shu yerdan ma'lumot oladi.

AQSH aksiyalaridan butunlay alohida: o'z bazasi (birja.db), o'z signali, o'z ish vaqti. Kunlik skanerga, portfelga va
Telegram kanalga hech narsa bermaydi. Manba: uzse.uz (saytning sharti: manbasi ko'rsatilsin) va u orqali ochiladigan openinfo.uz hisobotlari.
Sayt tez-tez so'ralsa 429 qaytaradi, shuning uchun har safar bitta so'rov yuboriladi (tick) va hammasi bazada saqlanadi.
"""
from __future__ import annotations

import asyncio
import datetime as dt
import html
import json
import logging
import re
import sqlite3
import statistics
import threading
import time
from pathlib import Path
from zoneinfo import ZoneInfo

import httpx

log = logging.getLogger(__name__)
SITE, REPORTS = "https://uzse.uz", "/openinfo-b/api/v2"
TASHKENT = ZoneInfo("Asia/Tashkent")
OPEN, CLOSE, SETTLED = dt.time(10), dt.time(16), dt.time(16, 20)        # G1 Main; shundan keyin kunlik yakun o'qiladi
STEP = 8                    # ikki so'rov orasi, soniya
KEEP = 420                  # narx tarixi, kun
WEEK, DAY = 7 * 86400, 86400
SCHEMA = """
CREATE TABLE IF NOT EXISTS papers(t TEXT PRIMARY KEY, isin TEXT NOT NULL, name TEXT NOT NULL, price REAL, prev REAL, last TEXT, qty REAL, nominal REAL, org INTEGER);
CREATE TABLE IF NOT EXISTS days(t TEXT NOT NULL, d TEXT NOT NULL, close REAL NOT NULL, qty REAL NOT NULL, vol REAL NOT NULL, PRIMARY KEY(t, d));
CREATE TABLE IF NOT EXISTS reports(t TEXT PRIMARY KEY, body TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS dividends(t TEXT PRIMARY KEY, body TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS facts(id INTEGER PRIMARY KEY, org INTEGER NOT NULL, name TEXT NOT NULL, at TEXT NOT NULL, no INTEGER NOT NULL, title TEXT NOT NULL, url TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS news(url TEXT PRIMARY KEY, title TEXT NOT NULL, d TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS jobs(key TEXT PRIMARY KEY, at REAL NOT NULL);
"""
# papers.price: oxirgi bitim narxi, prev: undan oldingi yopilish; reports.body: figures() natijasi, summalar so'mda

# Dividend sahifasida boshqacha yozilgan nomlar
DIV_NAMES = {"ozsanoatqurilishbank": "SQBN", "ozmetkombinat": "UZMK", "olmaliqkmk": "AGMK", "uzqishloqelektrqurilish": "UQEQ", "toshgiprogor": "TGPG", "janubsanoatmontaj": "JASM",
             "ozbekistonrespublikatovarxomashyobirjasi": "URTS", "xalqbanki": "XKBK", "ozbekinvest": "UZIN", "aloqabank": "ALKB", "quvasoycement": "KSCM", "ozbekistonipotekaniqaytamoliyalashtirishkompaniyasi": "IQMK"}

# ---------- halollik ----------
# Faoliyat turini birja sayti bermaydi, shuning uchun qo'lda yozilgan. Ro'yxatda yo'q yangi kompaniya "tekshirish kerak" bo'lib chiqadi
BANK = "AGBA ALKB BRBN DRBK GRBK HMKB INFB IPKY IPTB KPBA MCBA OALB ORFI SQBN TGBK TNBN TRSB UNVB XKBK"
KIND = {**dict.fromkeys(BANK.split(), "bank"), **dict.fromkeys("CRMTN IMKF3 IQMK".split(), "credit"), **dict.fromkeys("ALSM ARST INSN KASU KFSK TMYS UZIN".split(), "insurance"),
        "BIOK": "alcohol", **dict.fromkeys("UZAL UZML".split(), "leasing"), "UZNF": "fund", "UPOS": "post", "CBSK": "rent", "RLSG": "hotel", "URTS": "exchange", **dict.fromkeys("CLIK PLTG".split(), "pay"),
        **dict.fromkeys("AGMK BECM BNGP BTRL DORI EQQU FRAZ JASM KSCM KVTS METQ MXUS NGQS OHDN ORGS PLST QATT QZSM TGMQ TGPG UPAT UQEQ URGK USMK UTGA UTGR UTHK UTYK UVGT UZGF UZIR UZMK UZMT UZNG UZPN UZTL YRFS".split(), "work")}
FORBIDDEN = ("bank", "credit", "insurance", "alcohol")
DEBT, INCOME = 0.30, 0.05       # AAOIFI 21, 3/4: bot/halal.py dagi chegaralar bilan bir xil


class Busy(Exception):
    """Sayt vaqtincha rad etdi yoki ochilmadi."""


# ---------- sahifalarni o'qish ----------
def plain(s: str) -> str:
    return " ".join(html.unescape(re.sub(r"<[^>]+>", " ", s)).split())


def num(s: str) -> float | None:
    m = re.search(r"-?\d+(?:\.\d+)?", re.sub(r"[\s\u00a0\u202f]", "", s).replace(",", "."))
    return float(m[0]) if m else None


def iso(s: str) -> str | None:
    m = re.search(r"(\d\d)\.(\d\d)\.(\d{4})", s)
    return f"{m[3]}-{m[2]}-{m[1]}" if m else None


def clean(name: str) -> str:
    """Rasmiy nomdan qisqa nom: qo'shtirnoq ichidagisi, bo'lmasa huquqiy shaklsiz hammasi."""
    s = html.unescape(name).strip()
    s = re.sub(r"^(?:<\s*)+", "<", s)
    m = re.search(r"[<«“\"]\s*([^<>«»“”\"]{3,})\s*[>»”\"]", s)
    s = m[1] if m else re.sub(r"(?i)\b(aksiyadorlik|aksiyadorligi|jamiyati|tijorat|xususiy|aksiyador)\b|\bAJ\b|\bATB\b|[<>«»\"]", " ", s)
    s = " ".join(s.split())
    return s.capitalize() if s.isupper() and len(s) > 12 else s


def same(name: str) -> str:
    """Ikki ro'yxatdagi nomlarni solishtirish uchun kalit."""
    return re.sub(r"[^a-z0-9]", "", clean(name).lower())


def quotes(page: str) -> dict[str, dict]:
    """Har sahifaning tepasidagi yugurib turuvchi qator: hamma aksiyaning oxirgi narxi."""
    out = {}
    for x in re.split(r'<div class="ticker-item">', page)[1:]:
        t, isin = re.search(r'class="ticker-short">\s*([A-Z0-9]+)', x), re.search(r"isu_cd=([A-Z0-9]+)", x)
        vals = re.findall(r'class="price-value">\s*([^<]+)', x)
        day = re.search(r'class="datetime-value">\s*([^<]+)', x)
        if t and isin and vals:
            prev, last = num(vals[0]), num(vals[1]) if len(vals) > 1 else None
            out[t[1]] = {"isin": isin[1], "prev": prev, "price": last or prev, "last": iso(day[1]) if day else None}
    return out


def rows_of(page: str, key: str) -> list[list[str]]:
    """Ustunlaridan biri data-k=key bo'lgan jadval qatorlari."""
    for tb in re.findall(r"<table[^>]*>.*?</table>", page, re.S):
        if f'data-k="{key}"' in tb:
            return [[plain(c) for c in re.findall(r"<td[^>]*>(.*?)</td>", r, re.S)] for r in re.findall(r"<tr[^>]*>(.*?)</tr>", tb.split("<tbody>", 1)[-1], re.S)]
    return []


def history(page: str, price: float | None) -> list[tuple[str, float, float, float]]:
    """Kunlik yopilish, dona va summa. Bugungi kun jadvalda bo'lmaydi, u tepadagi ko'rsatkichlardan qo'shiladi."""
    out = [(iso(r[0]), num(r[1]), num(r[3]) or 0.0, num(r[4]) or 0.0) for r in rows_of(page, "close") if len(r) >= 5]
    out = sorted(x for x in out if x[0] and x[1])
    st = [plain(x) for x in re.findall(r'<div class="st"><span>.*?</span><b>(.*?)</b></div>', page, re.S)]     # nominal, dona, summa, chiqarish, ochilish, eng yuqori, eng past, oxirgi bitim sanasi
    day, qty, vol = (iso(st[7]), num(st[1]), num(st[2])) if len(st) >= 8 else (None, None, None)
    if day and qty and vol and price and (not out or day > out[-1][0]):
        out.append((day, price, qty, vol))
    return out


def shares(page: str) -> dict[str, tuple[float, float]]:
    """Kompaniyaning hamma qog'ozlari: ISIN -> (soni, nominali)."""
    out = {}
    for r in rows_of(page, "isin"):
        m = re.match(r"[A-Z0-9]{12}", r[0]) if len(r) >= 4 else None
        if m and num(r[2]):
            out[m[0]] = (num(r[2]), num(r[3]) or 0.0)
    return out


def dividends(page: str) -> list[dict]:
    """Emitentlar dividendlari sahifasidagi tayyor jadval."""
    i = page.find("window.DIVIDENDS_DATA")
    if i < 0:
        raise ValueError("dividend jadvali topilmadi")
    return json.JSONDecoder().raw_decode(page[page.index("[", i):])[0]


def board(page: str) -> list[tuple[str, str, str]]:
    """Birjaning o'z yangiliklari: (havola, sarlavha, sana)."""
    found = re.findall(r'<a href="(/boards/\d+)"[^>]*>\s*<span class="board-title-text">(.*?)</span>\s*<span class="board-date">(.*?)</span>', page, re.S)
    return [(SITE + u, plain(t), iso(d) or "") for u, t, d in found]


# ---------- hisobotlar ----------
def figures(r: dict, kind: str, quarter: bool) -> dict:
    """Hisobotdan kerakli raqamlar. Formalar milliy standartda (BHMS), ustunlari: o'tgan davr va shu davr."""
    pre = "quarter_" if quarter else ""
    bal, fin = r.get(pre + "balance_sheet_report") or [], r.get(pre + "financial_results_report") or []
    f = lambda x: float(x or 0)  # noqa: E731
    by, end = {x.get("tnum"): x for x in bal}, {}
    line = lambda no: f(by[no]["value2"]) if no in by else None  # noqa: E731

    def titled(rows: list, text: str) -> float | None:
        """Bank shaklida qator raqami yo'q, nomidan topiladi. Choraklikda ikki ustun (yil boshi, hozir), yillikda bitta.
        Ayrim banklar (SQBN) choraklikda faqat birinchi ustunni to'ldiradi, unda hozirgi raqam turadi."""
        return next((f(x.get("value2")) or f(x.get("value")) or f(x.get("value1")) for x in rows if text in x["title"].lower()), None) or None
    out = {"kind": kind, "q": r.get("quarter_no") if quarter else None, "pub": (r.get("pub_date") or "")[:10], "year": int((r.get("reporting_year") or "0")[:4])}
    if kind == "bank":
        out |= {k: titled(rows, text) for k, rows, text in (("charter", bal, "уставный капитал"), ("equity", bal, "итого собственного капитала"), ("assets", bal, "итого активов"),
                                                             ("revenue", fin, "итого процентных доходов"), ("profit", fin, "чистая прибыль (убытки)"))}
        return out
    row = {x["tnum"]: x for x in fin}

    def pair(no: str) -> tuple[float | None, float | None]:
        """(shu davr, o'tgan yilning shu davri): daromad ustunidan xarajat ustuni ayiriladi."""
        x = row.get(no)
        return (f(x["value3"]) - f(x["value4"]), f(x["value1"]) - f(x["value2"])) if x else (None, None)
    rev, net, interest = ("060", "320", "180") if kind == "insurance" else ("010", "270", "130")
    (end["revenue"], end["revenue0"]), (end["profit"], end["profit0"]), (end["interest"], _) = pair(rev), pair(net), pair(interest)
    if kind == "insurance":
        return out | end | {"charter": line("500"), "equity": line("570"), "assets": line("490")}
    loans = [line(n) for n in ("570", "580", "730", "740")]     # uzoq va qisqa muddatli bank krediti va qarzlar. 750 (uzoq qarzning joriy qismi) alohida qo'shiladi
    return out | end | {"charter": line("410"), "equity": line("480"), "assets": line("400"),
                        "debt": None if None in loans else sum(loans) + (line("750") or 0), "cash": None if line("320") is None else line("320") + (line("370") or 0)}


def unit(charter: float | None, paid: float) -> float | None:
    """Hisobot ming so'mda topshiriladi, ayrimlari so'mda. Ustav kapitali nominal x soniga yaqin bo'ladi, birligi shundan aniqlanadi.
    Yangi aksiya chiqarilganda ikkalasi bir necha baravar farq qilishi mumkin, birliklar orasi esa ming baravar."""
    if not charter or not paid:
        return None
    return next((k for k in (1000.0, 1.0, 1e6) if 0.1 < paid / (charter * k) < 10), None)


def yearly(q: dict | None, a: dict | None) -> float | None:
    """Oxirgi 12 oylik sof foyda: yillik + shu yilgi chorak - o'tgan yilgi shu chorak."""
    if not a or a.get("profit") is None:
        return None
    if not q or q["pub"] <= a["pub"]:
        return a["profit"]
    if q["pub"][:4] == a["pub"][:4]:            # yillik hisobot shu yili, ya'ni o'tgan yil uchun topshirilgan
        return a["profit"] + q["profit"] - q["profit0"] if q.get("profit") is not None and q.get("profit0") is not None else a["profit"]
    return a["profit"] if (dt.date.fromisoformat(q["pub"]) - dt.date.fromisoformat(a["pub"])).days < 400 else None


# ---------- signal ----------
MIN_DAYS, MIN_VOL = 18, 10e6        # oxirgi 20 kunning nechtasida savdo bo'lgan va odatdagi kunlik summa, so'm
FRESH = 3                           # KIRISH shuncha savdo kuni turadi
# Qoida sinovi (uzse.uz, 2022-2026, savdosi yetarli 26 ta aksiya, keyingi kun yopilishida olingan, komissiyasiz). d20, d60: signaldan keyingi
# o'rtacha natija. any20, any60: xuddi shu yillarda shu aksiyalar istalgan kuni olinsa (yil bo'yicha signallar soniga tortilgan). 60 kunda signal
# undan yomon chiqqan: foyda bozorning o'zi o'sganidan, qoidaning ustunligi isbotlanmagan.
TEST = {"n": 75, "d20": 0.139, "any20": 0.097, "d60": 0.252, "any60": 0.314}


def risen(c: list[float]) -> bool:
    """Trend yuqoriga: 20 kunlik o'rtacha 50 kunlikdan, u esa 10 kun oldingi o'zidan yuqori, narx ikkalasidan past emas."""
    s20, s50, was = statistics.fmean(c[-20:]), statistics.fmean(c[-50:]), statistics.fmean(c[-60:-10])
    return s20 > s50 > was and c[-1] > s50


def entry(c: list[float]) -> bool:
    """Trend yuqoriga va narx oxirgi 20 kunning eng yuqori yopilishiga chiqdi."""
    return len(c) >= 61 and risen(c) and c[-1] >= max(c[-21:-1])


def unsplit(days: list) -> list:
    """Bir kunda 35% dan katta sakrash odatda aksiya bo'linishi yoki yagona g'alati bitim: undan oldingisi hisobga olinmaydi."""
    cut = max((i for i in range(1, len(days)) if abs(days[i][1] / days[i - 1][1] - 1) > 0.35), default=0)
    return days[cut:]


def signal(days: list[tuple[str, float, float, float]]) -> dict:
    """go: kirish, wait: trend bor, lekin yangi cho'qqi yo'q, no: trend yo'q, thin: savdosi kam, new: tarixi qisqa, load: hali yig'ilmagan."""
    last = days[-20:]
    traded, usual = sum(x[3] > 0 for x in last), statistics.median(x[3] for x in last) if last else 0.0
    out = {"traded": traded, "usual": usual}
    if not days:
        return out | {"st": "load"}
    if len(last) < 20 or traded < MIN_DAYS or usual < MIN_VOL:
        return out | {"st": "thin"}
    days = unsplit(days)
    c = [x[1] for x in days]
    if len(c) < 61:
        return out | {"st": "new"}
    out |= {"s20": statistics.fmean(c[-20:]), "s50": statistics.fmean(c[-50:]), "top": max(c[-21:-1])}
    if not risen(c):
        return out | {"st": "no"}
    at = next((i for i in range(FRESH) if entry(c[:len(c) - i])), None)
    if at is None:
        return out | {"st": "wait"}
    return out | {"st": "go", "since": days[-1 - at][0], "from": c[-1 - at], "exit": min(out["s50"], min(c[-20:]))}


# ---------- baza ----------
class Base:
    """birja.db: hammasi saytdan qayta yig'iladi, shuning uchun zaxira nusxaga kirmaydi."""

    def __init__(self, path: str | Path) -> None:
        self.db = sqlite3.connect(path, check_same_thread=False)
        self.db.row_factory = sqlite3.Row
        self.lock = threading.RLock()
        self.db.executescript(SCHEMA)

    def run(self, sql: str, *args: object) -> list[sqlite3.Row]:
        with self.lock, self.db:
            return self.db.execute(sql, args).fetchall()

    def many(self, sql: str, rows: list) -> None:
        with self.lock, self.db:
            self.db.executemany(sql, rows)

    def at(self, key: str) -> float:
        r = self.run("SELECT at FROM jobs WHERE key=?", key)
        return r[0]["at"] if r else 0.0

    def mark(self, key: str, at: float) -> None:
        self.run("INSERT OR REPLACE INTO jobs VALUES(?,?)", key, at)

    def days(self, t: str) -> list[tuple[str, float, float, float]]:
        return [tuple(r) for r in self.run("SELECT d, close, qty, vol FROM days WHERE t=? ORDER BY d", t)]

    def body(self, table: str, t: str) -> object:
        r = self.run(f"SELECT body FROM {table} WHERE t=?", t)
        return json.loads(r[0]["body"]) if r else None


def firm_of(t: str) -> str:
    """Hisobot va faoliyat turi uchun kompaniya belgisi. AGMKP kabi oddiysi savdoda yo'qlari ham shunday topiladi."""
    return t[:-1] if len(t) > 4 and t.endswith("P") else t


# ---------- saytdan yig'ish: har chaqiruvda bitta ish ----------
def fetch(path: str, **params: str) -> httpx.Response:
    """Bitta so'rov. Sayt shoshirmaslikni so'rasa yoki ochilmasa, Busy."""
    try:
        r = httpx.get(SITE + path, params=params or None, timeout=60, follow_redirects=True, headers={"User-Agent": "Mozilla/5.0 (compatible; stock-info-bot/1.0)"})
    except httpx.HTTPError as e:
        raise Busy(f"{type(e).__name__}") from e
    if r.status_code != 200:
        raise Busy(f"HTTP {r.status_code}")
    return r


def session(now: dt.datetime) -> dict:
    """Birja ochiqmi va qachon o'zgaradi. O'zbekiston bayramlari hisobga olinmagan."""
    n = now.astimezone(TASHKENT)
    for i in range(5):
        d = n.date() + dt.timedelta(days=i)
        if d.weekday() > 4:
            continue
        a, b = (dt.datetime.combine(d, t, TASHKENT) for t in (OPEN, CLOSE))
        if n < a:
            return {"open": False, "until": a.timestamp()}
        if n < b:
            return {"open": True, "until": b.timestamp()}
    return {"open": False, "until": None}


def settled(now: dt.datetime) -> float:
    """Oxirgi tugagan savdo kunining yakuni (unix): kunlik jadval shundan keyin bir marta o'qiladi."""
    n = now.astimezone(TASHKENT)
    d = n.date() if n.time() >= SETTLED else n.date() - dt.timedelta(days=1)
    while d.weekday() > 4:
        d -= dt.timedelta(days=1)
    return dt.datetime.combine(d, SETTLED, TASHKENT).timestamp()


def due(b: Base, now: dt.datetime, skip: dict[str, float] | None = None) -> tuple[str, str] | None:
    """Navbatdagi eng kerakli ish: (turi, ticker). skip: o'qilmagan sahifa va u qachon qayta so'ralishi."""
    t0, skip = now.timestamp(), skip or {}
    old = lambda key, age: t0 - b.at(key) > age and skip.get(key, 0) < t0  # noqa: E731
    if old("names", DAY):
        return "names", ""
    if old("quotes", 600 if session(now)["open"] else 3 * 3600):
        return "quotes", ""
    if old("facts", 1800):
        return "facts", ""
    if old("news", 3 * 3600):
        return "news", ""
    if old("divs", DAY):
        return "divs", ""
    end = settled(now)
    papers = b.run("SELECT t, price FROM papers ORDER BY price IS NULL, last DESC, t")
    done = {r["key"]: r["at"] for r in b.run("SELECT * FROM jobs")}
    for r in papers:            # savdosi borlari oldin; savdosi yo'qlari haftada bir
        if done.get("days:" + r["t"], 0) < (end if r["price"] else t0 - WEEK) and skip.get("days:" + r["t"], 0) < t0:
            return "days", r["t"]
    for r in papers:
        t = r["t"]
        for kind in ("paper", "report"):
            key = f"{kind}:{t if kind == 'paper' else firm_of(t)}"
            if t0 - done.get(key, 0) > WEEK and skip.get(key, 0) < t0:
                return kind, key.split(":")[1]
    return None


def load(b: Base, kind: str, t: str, now: dt.datetime) -> None:
    today = now.astimezone(TASHKENT).date()
    if kind == "names":
        rows = fetch("/isu_infos/names_json.json", mkt_id="STK").json()["data"]
        b.many("INSERT INTO papers(t,isin,name) VALUES(?,?,?) ON CONFLICT(t) DO UPDATE SET isin=excluded.isin, name=excluded.name", [(x["isu_srt_cd"], x["isu_cd"], clean(x["isu_nm"])) for x in rows])
    elif kind == "quotes":
        save_quotes(b, fetch("/trade_results", mkt_id="STK", locale="uz").text)
    elif kind == "facts":
        rows = fetch(REPORTS + "/disclosure/facts/", page_size="100").json()["results"]
        b.many("INSERT OR REPLACE INTO facts VALUES(?,?,?,?,?,?,?)", [(x["id"], x["organization"], clean(x["organization_name"]), x["pub_date"][:16], x["fact_number"] or 0,
                x["fact_short_title"] or x["fact_title"] or "", f"{SITE}/reports/material_fact3/{x['fact_number']}/{x['object_id']}") for x in rows if x["status"] == "approved"])
        b.run("DELETE FROM facts WHERE at < ?", str(today - dt.timedelta(days=400)))
    elif kind == "news":
        b.many("INSERT OR REPLACE INTO news VALUES(?,?,?)", board(fetch("/boards/news/list", locale="uz").text))
    elif kind == "divs":
        names = {same(r["name"]): firm_of(r["t"]) for r in b.run("SELECT t, name FROM papers ORDER BY t DESC")}
        found = [(DIV_NAMES.get(same(x["name"])) or names.get(same(x["name"])), x) for x in dividends(fetch("/dividends", locale="uz").text)]
        b.many("INSERT OR REPLACE INTO dividends VALUES(?,?)", [(k, json.dumps(x["years"])) for k, x in found if k])
    elif kind == "days":
        r = b.run("SELECT * FROM papers WHERE t=?", t)[0]
        page = fetch("/isu_infos/STK", isu_cd=r["isin"], locale="uz", begin_date=f"{today - dt.timedelta(days=KEEP):%d.%m.%Y}", end_date=f"{today:%d.%m.%Y}").text
        save_quotes(b, page)
        price = b.run("SELECT price FROM papers WHERE t=?", t)[0]["price"]
        b.many("INSERT OR REPLACE INTO days VALUES(?,?,?,?,?)", [(t, *x) for x in history(page, price)])
        b.run("DELETE FROM days WHERE t=? AND d < ?", t, str(today - dt.timedelta(days=KEEP + 30)))
    elif kind == "paper":
        r = b.run("SELECT isin FROM papers WHERE t=?", t)[0]
        found = shares(fetch(f"/isu_infos/{r['isin']}/detail", locale="uz").text)
        b.many("UPDATE papers SET qty=?, nominal=? WHERE isin=?", [(q, n, i) for i, (q, n) in found.items()])
        for x in b.run("SELECT t FROM papers WHERE isin IN (%s)" % ",".join("?" * len(found)), *found):      # bir sahifada kompaniyaning hamma qog'ozi bor
            b.mark("paper:" + x["t"], now.timestamp())
    elif kind == "report":
        load_report(b, t)
    b.mark(f"{kind}:{t}" if t else kind, now.timestamp())


def save_quotes(b: Base, page: str) -> None:
    found = quotes(page)
    if not found:
        raise ValueError("narxlar qatori topilmadi: sahifa ko'rinishi o'zgargan")
    b.many("INSERT INTO papers(t,isin,name,price,prev,last) VALUES(?,?,?,?,?,?) ON CONFLICT(t) DO UPDATE SET price=excluded.price, prev=excluded.prev, last=excluded.last",
           [(t, x["isin"], t, x["price"], x["prev"], x["last"]) for t, x in found.items()])


def load_report(b: Base, t: str) -> None:
    """Oxirgi choraklik va yillik hisobot. Bank shaklida o'tgan yil yo'q, shuning uchun o'sha chorak alohida olinadi."""
    look = lambda text: fetch(REPORTS + "/reports/main/", search=text).json()["results"]  # noqa: E731
    found = look(t)
    if not found:               # ayrim kompaniyada birja belgisi yozilmagan, u nomining eng uzun bo'lagi bilan topiladi
        name = next((r["name"] for r in b.run("SELECT name FROM papers WHERE t IN (?,?) ORDER BY t", t, t + "P")), "")
        time.sleep(STEP / 2)
        found = [x for x in look(max(re.split(r"[^\w-]+", name), key=len)) if same(x.get("organization_name") or "") == same(name)] if name else []
    if not found:
        return
    org = found[0]["organization"]
    found = [x for x in found if x["organization"] == org and x["status"] == "approved"]
    b.run("UPDATE papers SET org=? WHERE t IN (?,?)", org, t, t + "P")

    def get(x: dict) -> dict:
        time.sleep(STEP / 2)
        kind, quarter = x["properties"]["org_type"], x["properties"]["report_type"] == "quarter"
        r = fetch(f"{REPORTS}/reports/{kind}/{x['properties']['report_type']}/{x['object_id']}/").json()
        return figures(r, kind, quarter) | {"ticker": (r.get("organization") or {}).get("exchange_ticket_name")}
    qs, ys = ([x for x in found if x["properties"]["report_type"] == k and x["properties"]["org_type"] in ("jsc", "bank", "insurance")] for k in ("quarter", "annual"))
    q, a = get(qs[0]) if qs else None, get(ys[0]) if ys else None
    if q and q["kind"] == "bank":
        for x in qs[1:]:
            gap = (dt.date.fromisoformat(q["pub"]) - dt.date.fromisoformat(x["pub_date"][:10])).days
            if 300 < gap < 430 and (p := get(x))["q"] == q["q"]:
                q |= {"profit0": p["profit"], "revenue0": p["revenue"]}
                break
    b.run("INSERT OR REPLACE INTO reports VALUES(?,?)", t, json.dumps({"q": q, "a": a}))


async def job(ctx: object) -> None:
    """Har STEP soniyada bitta ish. Sayt rad etsa, tanaffus ikki baravardan uzayadi (1 daqiqadan 1 soatgacha)."""
    bd = ctx.bot_data
    b, now = base(bd), dt.datetime.now(dt.timezone.utc)
    st = bd.setdefault("birja_st", {"wait": 0.0, "fails": 0, "error": "", "skip": {}})
    if st.get("busy") or now.timestamp() < st["wait"]:
        return
    what = await asyncio.to_thread(due, b, now, st["skip"])
    if not what:
        return
    st["busy"] = True
    try:
        await asyncio.to_thread(load, b, *what, now)
        st.update(fails=0, error="")
    except Busy as e:
        st["fails"] += 1
        st["skip"][":".join(x for x in what if x)] = now.timestamp() + 900      # bitta sahifa doim 502 bersa, navbatni to'sib qo'ymasin
        st.update(wait=now.timestamp() + min(3600, 60 * 2 ** (st["fails"] - 1)), error=str(e))
        log.warning("birja %s: %s, tanaffus", " ".join(what), e)
    except (KeyError, ValueError, IndexError, TypeError, AttributeError) as e:      # bitta sahifa boshqacha bo'lsa, qolganlari davom etsin
        log.warning("birja %s o'qilmadi: %r", " ".join(what), e)
        st["skip"][":".join(x for x in what if x)] = now.timestamp() + 3600
    finally:
        st["busy"] = False


def base(bd: dict) -> Base:
    if "birja" not in bd:
        bd["birja"] = Base(Path(bd["db"]).parent / "birja.db")
    return bd["birja"]


# ---------- tahlil ----------
def cap_of(rows: list) -> float | None:
    """Bozor qiymati: oddiy va imtiyozli aksiyalar birga. Imtiyozlisining narxi yo'q bo'lsa, oddiysiniki olinadi. Oddiysi savdoda bo'lmasa
    qiymat noma'lum: AGMKP narxi butun Olmaliq KMK bahosi emas."""
    rows = [r | {"price": r["price"] if r["fresh"] else None} for r in rows]        # eski narx bozor bahosi emas
    main = next((r for r in rows if firm_of(r["t"]) == r["t"]), None)
    if not main or not main["price"] or not main["qty"]:
        return None
    return sum(r["qty"] * (r["price"] or main["price"]) for r in rows if r["qty"])


def money(rep: dict | None, paid: float, cap: float | None) -> dict:
    """Hisobotdan nisbatlar. Birligi aniqlanmasa, bozor narxiga bog'liq nisbatlar bo'sh qoladi."""
    q, a = (rep or {}).get("q"), (rep or {}).get("a")
    top = q if q and (not a or q["pub"] >= a["pub"]) else a
    if not top or not any(top.get(x) for x in ("assets", "revenue", "profit")):      # UZNG formani nol bilan topshirgan
        return {}
    charter = top.get("charter") or (a or {}).get("charter")
    k, year = unit(charter, paid), yearly(q, a)
    fits = bool(k) and 0.8 < paid / (charter * k) < 1.25        # birjadagi aksiya soni hisobotdagiga mos: bozor qiymatini shundagina hisobotga solishtiramiz
    out = {"months": {"2": 3, "5": 6, "7": 9}.get(str(top.get("q"))) if top is q else 12, "year": int(top["pub"][:4]) - (top is a), "pub": top["pub"], "kind": top["kind"], "unit": bool(k), "fits": fits or not k}
    for x in ("revenue", "profit"):
        v, was = top.get(x), top.get(x + "0")
        out[x], out[x + "_was"] = v and k and v * k, was and k and was * k
        out[x + "_up"] = v / was - 1 if v is not None and was and was > 0 else None
    out["profit_year"] = year and k and year * k
    e = top.get("equity")
    out |= {"equity": e and k and e * k, "roe": year / e if year is not None and e and e > 0 else None, "solid": e / top["assets"] if e and top.get("assets") else None,
            "leverage": top["debt"] / e if top.get("debt") is not None and e and e > 0 else None}
    if fits and cap:
        out |= {"pe": cap / (year * k) if year and year > 0 else None, "loss": year is not None and year <= 0, "pb": cap / (e * k) if e and e > 0 else None,
                "debt_cap": top["debt"] * k / cap if top.get("debt") is not None else None, "cash_cap": top["cash"] * k / cap if top.get("cash") is not None else None}
    if top.get("interest") is not None and top.get("revenue"):
        out["interest"] = max(0.0, top["interest"]) / top["revenue"]
    return out


def halal(firm: str, m: dict, ready: bool = True, cap: float | None = None) -> dict:
    """AAOIFI 21-standarti bo'yicha avtomatik saralash: mos = "Halol", tekshir = "Mavhum", nomos = "Halol emas" (ilovadagi so'zlar).
    why: natijaning sabablari. Ma'lumot yetmasa hech qachon "mos" emas. load: hisobot hali yig'ilmagan."""
    kind = KIND.get(firm)
    if kind in FORBIDDEN:
        return {"st": "nomos", "kind": kind, "checks": [], "why": ["kind"]}
    if not ready:
        return {"st": "load", "kind": kind or "", "checks": [], "why": []}
    checks = [(k, None if v is None else round(v, 4), lim) for k, v, lim in (("debt", m.get("debt_cap"), DEBT), ("cash", m.get("cash_cap"), DEBT), ("interest", m.get("interest"), INCOME))]
    if why := [k for k, v, lim in checks if k != "cash" and v is not None and v > lim]:
        return {"st": "nomos", "kind": kind or "", "checks": checks, "why": why}
    gaps = {"norep": not m, "old": m.get("old"), "noprice": m and not cap and m.get("fits", True), "nofit": m and not m.get("fits", True), "cash": (m.get("cash_cap") or 0) > DEBT,
            "nokind": not kind, "ask": kind and kind != "work", "nodata": m and cap and any(v is None for _, v, _ in checks)}
    why = [k for k, v in gaps.items() if v]
    return {"st": "tekshir" if why else "mos", "kind": kind or "", "checks": checks, "why": why}


def paid_years(rows: list[dict], pref: bool) -> list[dict]:
    """Yillar bo'yicha 1 aksiyaga dividend, yangisi oldin."""
    v, s = ("dp", "dps") if pref else ("dc", "dcs")
    return [{"y": x["y"], "v": x.get(v) if x.get(s) == "paid" else None, "from": x.get("ps"), "to": x.get("pe")} for x in sorted(rows or [], key=lambda x: -x["y"])]


def grade(value: float | None, good: float, fair: float) -> str:
    """Katta bo'lsa yaxshi. good < fair bo'lsa, aksincha kichigi yaxshi."""
    if value is None:
        return "na"
    if good < fair:
        value, good, fair = -value, -good, -fair
    return "ok" if value >= good else "warn" if value >= fair else "bad"


def checks(sig: dict, m: dict, divs: list[dict]) -> list[list]:
    """7 mezon: [nomi, holati, qiymati]. Chegaralarni o'zimiz tanlaganmiz, birja qoidasi emas."""
    recent = [x for x in divs[:5] if x["v"]]
    up, year, now = m.get("revenue_up"), m.get("profit_year"), m.get("profit")
    lend = m.get("kind") in ("bank", "insurance")
    return [["liq", "na" if sig["st"] == "load" else "bad" if sig["st"] == "thin" else "ok" if sig["usual"] >= 100e6 else "warn", sig["usual"]],
            ["profit", "na" if now is None else "ok" if now > 0 and (year is None or year > 0) else "bad" if now <= 0 and (year is None or year <= 0) else "warn", now],
            ["growth", grade(up, 0.10, 0.0), up],
            ["solid", grade(m.get("solid"), 0.12, 0.08), m.get("solid")] if lend else ["debt", grade(m.get("leverage"), 0.5, 1.0), m.get("leverage")],
            ["value", "bad" if m.get("loss") else grade(m.get("pe"), 7, 14), m.get("pe")],
            ["div", "na" if not divs else "ok" if divs[0]["v"] and len(recent) >= 3 else "warn" if recent else "bad", len(recent)],
            ["trend", {"go": "ok", "wait": "ok", "no": "bad"}.get(sig["st"], "na"), None]]


def market(b: Base) -> dict[str, dict]:
    """Birjadagi hamma qog'oz. Tepadagi qatorda yo'g'iga tarixdagi oxirgi bitim narxi qo'yiladi. Umuman savdo bo'lmaganining narxi bo'sh:
    sayt unga nominalni ko'rsatadi, u bozor narxi emas. fresh: oxirgi bitim 90 kundan eski emas."""
    out = {r["t"]: dict(r) for r in b.run("SELECT * FROM papers")}
    old = {r["t"]: r for r in b.run("SELECT t, close, max(d) AS d FROM days WHERE vol > 0 GROUP BY t")}
    for t, r in out.items():
        if not r["price"] or not r["last"]:
            x = old.get(t)
            r |= {"price": x and x["close"], "prev": None, "last": x and x["d"]}
    today = max((r["last"] or "" for r in out.values()), default="")
    since = str(dt.date.fromisoformat(today) - dt.timedelta(days=90)) if today else ""
    for r in out.values():
        r["fresh"] = bool(r["last"] and r["last"] >= since)
    return out


def card(b: Base, t: str, papers: dict[str, dict], full: bool = False) -> dict:
    r, firm = papers[t], firm_of(t)
    both = [papers[x] for x in (firm, firm + "P") if x in papers]
    days, cap = b.days(t), cap_of(both)
    sig = signal(days)
    if sig["st"] == "load" and b.at("days:" + t):       # tarixi yig'ilgan, lekin saytda bo'sh
        sig["st"] = "thin"
    m = money(b.body("reports", firm), sum((x["qty"] or 0) * (x["nominal"] or 0) for x in both), cap)
    if not m.get("fits", True):
        cap = None
    today = max((x["last"] or "" for x in papers.values()), default="")
    if m and today:                             # 10 oydan eski hisobot bo'yicha "mos" deyilmaydi
        m["old"] = (dt.date.fromisoformat(today) - dt.date.fromisoformat(m["pub"])).days > 300
    hal = halal(firm, m, b.at("report:" + firm) > 0 and b.at("paper:" + t) > 0, cap)
    divs = paid_years(b.body("dividends", firm), t != firm)
    g = checks(sig, m, divs)
    c = [x[1] for x in days]
    live = r["price"]
    out = {"t": t, "n": r["name"] if r["name"] != t else papers[firm]["name"] if firm in papers else t, "pref": t != firm, "p": live, "chg": round(live / r["prev"] - 1, 4) if live and r["prev"] else None, "last": r["last"],
           "hist": c[-30:], "vol": days[-1][3] if days else 0, "usual": sig["usual"], "cap": cap, "st": sig["st"], "g": [x[1] for x in g], "green": sum(x[1] == "ok" for x in g), "halal": hal["st"], "div": divs[0]["v"] if divs else None}
    if not full:
        return out
    year = c[-250:]
    return out | {"isin": r["isin"], "sig": sig, "checks": g, "m": m, "hal": hal, "divs": divs[:7], "days": [[d, p] for d, p, _, _ in days], "low": min(year, default=None), "high": max(year, default=None),
                  "facts": [dict(x) for x in b.run("SELECT at, no, title, url FROM facts WHERE org=? ORDER BY at DESC LIMIT 6", r["org"] or (papers[firm]["org"] if firm in papers else None) or 0)], "link": f"{SITE}/isu_infos/STK?isu_cd={r['isin']}"}


# ---------- ilova so'rovlari ----------
def overview(b: Base, st: dict, now: dt.datetime) -> dict:
    papers = market(b)
    rows = [card(b, t, papers) for t in papers]
    at = {r["key"]: r["at"] for r in b.run("SELECT * FROM jobs")}
    org = {r["org"]: t for t, r in sorted(papers.items(), reverse=True) if r["org"]}
    named = {same(r["name"]): t for t, r in sorted(papers.items(), reverse=True)}      # hisobotlar yig'ilguncha kompaniya nomidan topiladi
    who = lambda r: org.get(r["org"]) or named.get(same(r["name"]))  # noqa: E731
    facts = [{"t": who(r), "n": r["name"], "at": r["at"], "no": r["no"], "title": r["title"], "url": r["url"]} for r in b.run("SELECT * FROM facts ORDER BY at DESC LIMIT 400") if who(r)]
    return {"market": session(now), "at": at.get("quotes"), "rows": sorted(rows, key=lambda x: (x["p"] is None, -x["usual"], x["t"])), "facts": facts[:60], "news": [dict(r) for r in b.run("SELECT * FROM news ORDER BY d DESC, url DESC LIMIT 12")],
            "ready": sum("days:" + t in at and "report:" + firm_of(t) in at for t in papers), "all": len(papers), "error": st.get("error", ""), "test": TEST}


async def uz(bot: object, bd: dict, uid: str, q: dict) -> dict:
    """Butun bo'lim. Hisob 1 daqiqa saqlanadi: ko'p odam birga ochsa ham bir marta hisoblanadi."""
    at, body = bd.get("birja_view") or (0.0, None)
    if body is None or time.monotonic() - at > 60:
        body = await asyncio.to_thread(overview, base(bd), bd.get("birja_st", {}), dt.datetime.now(dt.timezone.utc))
        bd["birja_view"] = (time.monotonic(), body)
    return body


async def uz_stock(bot: object, bd: dict, uid: str, q: dict) -> dict:
    b, t = base(bd), str(q["t"]).upper()

    def work() -> dict:
        papers = market(b)
        if t not in papers:
            raise ValueError(t)
        return card(b, t, papers, full=True)
    return await asyncio.to_thread(work)


API = {"uz": uz, "uz_stock": uz_stock}
