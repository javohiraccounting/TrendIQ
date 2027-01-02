"""Shaxsiy ma'lumotlar: kuzatuv ro'yxati, pozitsiyalar, jurnal, ogohlantirishlar (SQLite)."""
from __future__ import annotations

import gzip
import json
import re
import sqlite3
from dataclasses import asdict, replace
from pathlib import Path

from .model import Company

# Yahoo hisobotini dollarda berib, valyutasini BRL yoki ARS deb yozgan: 18-versiyagacha qarzi kam hisoblangan
WRONG = ("PBR", "PBR-A", "VALE", "YPF", "EMBJ")
SCHEMA = """
CREATE TABLE IF NOT EXISTS settings(key TEXT PRIMARY KEY, value TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS lists(list INTEGER NOT NULL, ticker TEXT NOT NULL, PRIMARY KEY(list, ticker));
CREATE TABLE IF NOT EXISTS signals(ticker TEXT PRIMARY KEY, state TEXT NOT NULL, entry REAL, stop REAL, tp1 REAL, tp2 REAL,
  rr REAL, green INTEGER NOT NULL, armed INTEGER NOT NULL, told INTEGER NOT NULL DEFAULT 0, note TEXT DEFAULT '');
CREATE TABLE IF NOT EXISTS companies(ticker TEXT PRIMARY KEY, day TEXT NOT NULL, body TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS positions(id INTEGER PRIMARY KEY AUTOINCREMENT, ticker TEXT NOT NULL, qty REAL NOT NULL,
  entry REAL NOT NULL, stop REAL, tp REAL, opened TEXT DEFAULT (date('now')), hit TEXT DEFAULT '');
CREATE TABLE IF NOT EXISTS journal(id INTEGER PRIMARY KEY AUTOINCREMENT, ticker TEXT, qty REAL, entry REAL, exit REAL,
  opened TEXT, closed TEXT DEFAULT (date('now')));
CREATE TABLE IF NOT EXISTS alerts(id INTEGER PRIMARY KEY AUTOINCREMENT, ticker TEXT NOT NULL, level REAL NOT NULL,
  up INTEGER NOT NULL, note TEXT DEFAULT '');
CREATE TABLE IF NOT EXISTS trades(id TEXT PRIMARY KEY, acct INTEGER NOT NULL, ticker TEXT NOT NULL, day TEXT NOT NULL, qty REAL NOT NULL,
  price REAL NOT NULL, fee REAL NOT NULL, pnl REAL NOT NULL);
CREATE TABLE IF NOT EXISTS cards(ticker TEXT PRIMARY KEY, st TEXT NOT NULL, rank REAL NOT NULL, body TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS posted(id INTEGER PRIMARY KEY AUTOINCREMENT, chan TEXT NOT NULL, ticker TEXT NOT NULL, at TEXT NOT NULL, price REAL NOT NULL,
  stop REAL NOT NULL, tp1 REAL NOT NULL, msg INTEGER NOT NULL, seen TEXT NOT NULL, state TEXT NOT NULL DEFAULT '', closed TEXT, exit REAL, r REAL,
  told INTEGER NOT NULL DEFAULT 0, week TEXT NOT NULL DEFAULT '');
CREATE TABLE IF NOT EXISTS dividends(ticker TEXT PRIMARY KEY, day TEXT NOT NULL, body TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS takliflar(uid TEXT PRIMARY KEY, code TEXT NOT NULL UNIQUE, name TEXT NOT NULL DEFAULT '');
CREATE TABLE IF NOT EXISTS kelganlar(who TEXT PRIMARY KEY, code TEXT NOT NULL, at TEXT NOT NULL, live INTEGER NOT NULL DEFAULT 0);
CREATE TABLE IF NOT EXISTS voqea(id INTEGER PRIMARY KEY AUTOINCREMENT, key TEXT NOT NULL UNIQUE, at TEXT NOT NULL, kind TEXT NOT NULL, ticker TEXT NOT NULL DEFAULT '',
  uz TEXT NOT NULL, ru TEXT NOT NULL, en TEXT NOT NULL, url TEXT NOT NULL DEFAULT '');
CREATE TABLE IF NOT EXISTS aytilgan(key TEXT PRIMARY KEY, day TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS halal(ticker TEXT PRIMARY KEY, status TEXT NOT NULL, day TEXT NOT NULL);
"""
# voqea: muhim yangilik, hisobot va qarorlar, ilovadagi qo'ng'iroqchada ko'rinadi; aytilgan: qaysi xabar yuborilgani, takrorlanmasin
# halal: egasiga oxirgi aytilgan holat va kuni
# posted: kanalga chiqqan signallar. at va seen: UTC vaqt, narx shu paytgacha tekshirilgan; state: '' ochiq, tp, stop, vaqt; week: hisobotga kirgan kuni
# takliflar: kimning havolasi; kelganlar: shu havoladan birinchi marta kelganlar, who akkaunt raqamining xeshi, live: botdan foydalana boshlagan
# journal.plan: 1 bo'lsa, stop va tp savdo yopilgan paytda yozib olingan (24-versiyadan), 0 bo'lsa, noma'lum
# acct: 0 qo'lda kiritilgan, 1 va 2 IBKR hisoblari; ibkr=1: jurnalga IBKR'dan tushgan
FLAG = "INTEGER NOT NULL DEFAULT 0"
ADDED = (("positions", "acct", FLAG), ("journal", "ibkr", FLAG), ("journal", "plan", FLAG), ("journal", "stop", "REAL"), ("journal", "tp", "REAL"))


class Store:
    scope = "SELECT ticker FROM lists"      # signallar shu aksiyalar bo'yicha ko'rsatiladi

    def __init__(self, path: str | Path) -> None:
        self.db = sqlite3.connect(path, check_same_thread=False)
        self.db.row_factory = sqlite3.Row
        cols = [r["name"] for r in self.run("PRAGMA table_info(signals)")]
        if cols and "green" not in cols:        # rejalar har kuni qayta hisoblanadi, eski jadvalni saqlash shart emas
            self.run("DROP TABLE signals")
        self.db.executescript(SCHEMA)
        for table, col, kind in ADDED:
            if col not in [r["name"] for r in self.run(f"PRAGMA table_info({table})")]:
                self.run(f"ALTER TABLE {table} ADD COLUMN {col} {kind}")
        if self.run("SELECT 1 FROM sqlite_master WHERE name='watch'"):      # 1-versiyadagi bitta ro'yxat
            self.run("INSERT OR IGNORE INTO lists SELECT 1, ticker FROM watch")
            self.run("DROP TABLE watch")

    def run(self, sql: str, *args: object) -> list[sqlite3.Row]:
        with self.db:
            return self.db.execute(sql, args).fetchall()

    def get(self, key: str, default: str = "") -> str:
        r = self.run("SELECT value FROM settings WHERE key=?", key)
        return r[0]["value"] if r else default

    def set(self, key: str, value: object) -> None:
        self.run("INSERT INTO settings VALUES(?,?) ON CONFLICT(key) DO UPDATE SET value=excluded.value", key, str(value))

    def watchlist(self, n: int | None = None) -> list[str]:
        """n-ro'yxat; n berilmasa, ikkalasi birga."""
        rows = self.run("SELECT DISTINCT ticker FROM lists WHERE list=? OR ? IS NULL ORDER BY ticker", n, n)
        return [r["ticker"] for r in rows]

    def watch(self, n: int, ticker: str) -> None:
        self.run("INSERT OR IGNORE INTO lists VALUES(?,?)", n, ticker)

    def save_signal(self, t: str, state: str, plan: dict | None, green: int, armed: bool, note: str) -> str | None:
        """Yangi rejani yozadi, avvalgi holatni qaytaradi. Reja deyarli o'zgarmasa, xabar takrorlanmaydi."""
        old = self.run("SELECT * FROM signals WHERE ticker=?", t)
        p = plan or {}
        # told: 0 aytilmagan, 1 aytilgan, 2 aytilgan, lekin tasdig'i hali kelmagan
        same = bool(old and old[0]["told"] and p and old[0]["entry"] and abs(p["entry"] / old[0]["entry"] - 1) < 0.02)
        self.run("INSERT OR REPLACE INTO signals VALUES(?,?,?,?,?,?,?,?,?,?,?)", t, state, p.get("entry"), p.get("stop"),
                 p.get("tp1"), p.get("tp2"), p.get("rr"), green, int(armed), old[0]["told"] if same else 0, note)
        return old[0]["state"] if old else None

    def save_company(self, c: Company, day: str) -> None:
        """Moliyaviy ma'lumot chorakda bir yangilanadi: har kuni qayta yuklamaslik uchun saqlanadi (narx tarixisiz)."""
        self.run("INSERT OR REPLACE INTO companies VALUES(?,?,?)", c.ticker, day, json.dumps(asdict(replace(c, history=None))))

    def seed(self, folder: Path) -> None:
        """Bot bilan birga kelgan ro'yxat bir marta, moliyaviy ma'lumot esa bazada yetishmasa har safar yuklanadi."""
        names, bodies = folder / "watchlist.txt", folder / "companies.json.gz"
        if names.exists() and not self.get("seeded"):
            with self.db:
                self.db.executemany("INSERT OR IGNORE INTO lists VALUES(1,?)", [(t,) for t in names.read_text().split()])
            self.set("seeded", 1)
        if bodies.exists() and self.missing():
            with self.db:
                self.db.executemany("INSERT OR IGNORE INTO companies VALUES(?,?,?)", [r for r in json.loads(gzip.decompress(bodies.read_bytes())) if r[0] not in WRONG])

    def recheck(self, key: str) -> None:
        """19-versiyada bir marta: valyutasi chalkash hisobotlar qayta yuklanadi. Halollik qoidasi ham o'zgargani uchun
        holatlar xabarsiz qayta yoziladi, aks holda qoida o'zgarishi kompaniyaning o'zgarishidek ko'rinardi."""
        if not self.get(key):
            for t in WRONG:
                for table in ("companies", "cards", "signals"):
                    self.run(f"DELETE FROM {table} WHERE ticker=?", t)
            self.run("DELETE FROM halal")
            self.set(key, 1)

    def add_once(self, key: str, tickers: list[str]) -> None:
        """Tayyor ro'yxatni 1-ro'yxatga bir marta qo'shadi: keyin o'chirilganlari qaytib kelmaydi."""
        if not self.get(key):
            with self.db:
                self.db.executemany("INSERT OR IGNORE INTO lists VALUES(1,?)", [(t,) for t in tickers])
            self.set(key, 1)

    def missing(self) -> list[str]:
        """Kuzatuvda bor, moliyaviy ma'lumoti hali yuklanmagan aksiyalar."""
        return [r["ticker"] for r in self.run("SELECT DISTINCT ticker FROM lists WHERE ticker NOT IN (SELECT ticker FROM companies) ORDER BY ticker")]

    def companies(self) -> dict[str, tuple[str, Company]]:
        return {r["ticker"]: (r["day"], Company(**json.loads(r["body"]))) for r in self.run("SELECT * FROM companies")}

    def company(self, ticker: str) -> Company | None:
        r = self.run("SELECT body FROM companies WHERE ticker=?", ticker)
        return Company(**json.loads(r[0]["body"])) if r else None

    def positions(self) -> list[sqlite3.Row]:
        return self.run("SELECT * FROM positions ORDER BY ticker, id")

    def from_ibkr(self, ticker: str) -> bool:
        return bool(self.run("SELECT 1 FROM positions WHERE ticker=? AND acct>0", ticker))

    def levels(self, ticker: str, stop: float | None, tp: float | None) -> None:
        """Ochiq pozitsiyaning stop va TP darajasi."""
        self.run("UPDATE positions SET stop=?, tp=?, hit='' WHERE ticker=?", stop, tp, ticker)

    def close(self, ticker: str, price: float, qty: float | None = None) -> tuple[float, float]:
        """FIFO bo'yicha yopadi. Qaytaradi: (yopilgan soni, foyda $)."""
        rows = self.run("SELECT * FROM positions WHERE ticker=? ORDER BY id", ticker)
        have = sum(r["qty"] for r in rows)
        left = have if qty is None else qty
        if not rows or left <= 0 or left > have + 1e-9:
            raise ValueError(have)
        done, pnl = left, 0.0
        with self.db:
            for r in rows:
                q = min(left, r["qty"])
                if q <= 1e-9:
                    break
                pnl += q * (price - r["entry"])
                self.db.execute("INSERT INTO journal(ticker,qty,entry,exit,opened,stop,tp,plan) VALUES(?,?,?,?,?,?,?,1)",
                                (ticker, q, r["entry"], price, r["opened"], r["stop"], r["tp"]))
                if r["qty"] - q <= 1e-9:
                    self.db.execute("DELETE FROM positions WHERE id=?", (r["id"],))
                else:
                    self.db.execute("UPDATE positions SET qty=qty-? WHERE id=?", (q, r["id"]))
                left -= q
        return done, pnl

    def stats(self) -> dict | None:
        rows = self.run("SELECT * FROM journal ORDER BY closed, id")
        if not rows:
            return None
        p = [r["qty"] * (r["exit"] - r["entry"]) for r in rows]
        w, l = [x for x in p if x > 0], [x for x in p if x <= 0]
        aw, al = sum(w) / len(w) if w else 0.0, -sum(l) / len(l) if l else 0.0
        return {"n": len(p), "total": sum(p), "win": len(w) / len(p), "avg_win": aw, "avg_loss": al,
                "payoff": aw / al if al else None, "expect": sum(p) / len(p), "last": rows[-5:]}


class Guest(Store):
    """Mehmonning o'z bazasi, alohida faylda. Umumiy bazadan faqat ommaviy qismi (kartalar, hisobotlar, 1-ro'yxat) o'qiladi, unga yozib bo'lmaydi.
    Egasining pozitsiya, jurnal, savdo va sozlamalariga so'rov SQLite darajasida rad etiladi."""
    scope = "SELECT ticker FROM shared.lists WHERE list=1"
    PUBLIC = ("cards", "companies", "lists", "dividends", "voqea")
    KEYS = ("web_rows", "app_host", "proboy")          # umumiy sozlamalardan ko'rinadiganlari
    LIMITS = {"alerts": 10, "positions": 30, "lists": 60}

    def __init__(self, path: Path, main: Path) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        self.path, self.main = path, main
        self.db = sqlite3.connect(path, check_same_thread=False, uri=True)
        self.db.row_factory = sqlite3.Row
        own = [x for x in SCHEMA.split(";") if x.strip() and not re.search(r"EXISTS (cards|companies|dividends|voqea|aytilgan|takliflar|kelganlar)\(", x)]
        self.db.executescript(";".join(own))
        for table, col, kind in ADDED:
            if col not in [r["name"] for r in self.run(f"PRAGMA table_info({table})")]:
                self.run(f"ALTER TABLE {table} ADD COLUMN {col} {kind}")
        for t, n in self.LIMITS.items():
            self.run(f"CREATE TRIGGER IF NOT EXISTS cap_{t} BEFORE INSERT ON {t} WHEN (SELECT count(*) FROM {t}) >= {n} BEGIN SELECT RAISE(ABORT, 'chegara'); END")
        self.run("ATTACH ? AS shared", main.resolve().as_uri() + "?mode=ro")
        self.db.set_authorizer(self.permit)

    def permit(self, act: int, a: str | None, b: str | None, base: str | None, inner: str | None) -> int:
        closed = act in (sqlite3.SQLITE_ATTACH, sqlite3.SQLITE_DETACH) or base == "shared" and not (act == sqlite3.SQLITE_READ and a in self.PUBLIC)
        return sqlite3.SQLITE_DENY if closed else sqlite3.SQLITE_OK

    def shared(self, key: str) -> str:
        db = sqlite3.connect(self.main.resolve().as_uri() + "?mode=ro", uri=True)
        try:
            r = db.execute("SELECT value FROM settings WHERE key=?", (key,)).fetchone()
        finally:
            db.close()
        return r[0] if r else ""

    def get(self, key: str, default: str = "") -> str:
        return super().get(key) or (self.shared(key) if key in self.KEYS else "") or default


def position_size(capital: float, risk_pct: float, entry: float, stop: float, max_share: float) -> dict:
    """Ikki chegaraning kichigi: bitta bitimdagi risk va portfeldagi eng katta ulush."""
    by_risk = capital * risk_pct / 100 / (entry - stop)
    by_share = capital * max_share / entry
    q = int(min(by_risk, by_share))
    return {"qty": q, "cost": q * entry, "loss": q * (entry - stop), "limit": "risk" if by_risk <= by_share else "ulush"}
