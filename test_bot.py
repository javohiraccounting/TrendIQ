"""Haqiqiy Telegram o'rniga soxta server: buyruqlar boshidan oxirigacha o'tadi."""
import asyncio
import json
import time

import pandas as pd
import pytest
from telegram import Update
from telegram.request import BaseRequest

from bot import ai, app as A, data
from tests.teva import teva


def today_history():
    """TEVA narxlari, sanasi bugunga surilgan: skaner eski narxni qabul qilmaydi."""
    h = teva().history.copy()
    h.index = pd.bdate_range(end=pd.Timestamp.today().normalize(), periods=len(h))
    return h


class Fake(BaseRequest):
    def __init__(self):
        self.sent = []

    read_timeout = 5

    async def initialize(self): ...
    async def shutdown(self): ...

    async def do_request(self, url, method, request_data=None, **kw):
        name = url.rsplit("/", 1)[1]
        p = request_data.parameters if request_data else {}
        chat = {"id": 1, "type": "private"}
        if name == "getMe":
            r = {"id": 9, "is_bot": True, "first_name": "b", "username": "b_bot"}
        elif name.startswith("send") and name != "sendChatAction":
            self.sent.append((name, p.get("text") or p.get("caption") or "", str(p.get("chat_id"))))
            r = {"message_id": 5, "date": 1, "chat": chat}
        else:
            r = True
        return 200, json.dumps({"ok": True, "result": r}).encode()


@pytest.fixture
def play(monkeypatch, tmp_path):
    monkeypatch.setattr(data, "fetch", lambda t, **kw: teva() if data.norm(t) == "TEVA" else (_ for _ in ()).throw(data.DataError(f"{t}: topilmadi")))
    monkeypatch.setattr(data, "quote", lambda t: 40.55)
    monkeypatch.setattr(data, "quotes", lambda ts: {t: data.quote(t) for t in ts})
    monkeypatch.setattr(data, "histories", lambda ts: {"TEVA": today_history()} if "TEVA" in ts else {})

    async def ask(prompt, **kw):
        assert "39" in prompt or "savol" in prompt
        return "# TEVA\njavob <b"
    monkeypatch.setattr(ai, "ask", ask)

    def run(steps, uid=1, owner=True):
        """steps: matn, ("tugma", data) yoki app bilan chaqiriladigan funksiya."""
        async def go():
            f = Fake()
            app = A.build("1:x", tmp_path / "b.db", f)
            if owner:
                app.bot_data["store"].set("owner", 1)
            app.bot_data["pause"] = 0
            await app.initialize()
            user, chat = {"id": uid, "is_bot": False, "first_name": "u"}, {"id": uid, "type": "private"}
            for i, s in enumerate(steps):
                if callable(s):
                    await s(app)
                    continue
                m = {"message_id": i + 1, "date": int(time.time()), "chat": chat, "from": user}
                if isinstance(s, tuple):
                    u = {"callback_query": {"id": "1", "from": user, "chat_instance": "1", "data": s[1], "message": m}}
                else:
                    s = s.replace("KOD", app.bot_data["code"])
                    m["text"] = s
                    if s.startswith("/"):
                        m["entities"] = [{"type": "bot_command", "offset": 0, "length": len(s.split()[0])}]
                    u = {"message": m}
                await app.process_update(Update.de_json({"update_id": i, **u}, app.bot))
            await app.shutdown()
            return f.sent, app
        return asyncio.run(go())
    return run


def texts(sent):
    return "\n".join(t for _, t, _ in sent)


def test_analysis_and_buttons(play):
    sent, _ = play(["/tahlil teva"] + [("b", f"g:{k}:TEVA") for k in A.report.GATE_BTN] + ["TEVA", "/tahlil", "/tahlil XXX"])
    t = texts(sent)
    assert "CHETLANG" in t and "sendPhoto" in [n for n, _, _ in sent]
    assert "Bunday yozing" in t and "XXX: topilmadi" in t and "Kutilmagan" not in t


def test_every_command(play):
    sent, _ = play(["/start", "/yordam", "/qosh teva, amzn", "/qosh 2 teva nvda 12$", "/ochir amzn", "/ochir 2 nvda", "/skaner", "/qiymat TEVA 8 9 2200", "/qiymat TEVA -3",
                    "/portfel 5000 1", "/hajm TEVA 39.4 37.8", "/pozitsiya TEVA 20 39.4 37.8 41.1", "/pozitsiyalar", "/yop TEVA 41 5",
                    "/jurnal", "/kuch 5", "/zakot 5000", "/dars", "/eslatma", "/sozlama", "/ogoh TEVA 39.4", "/ogoh", "/ogoh ochir 1",
                    "/hisobot TEVA", "/ai savol", ("b", "w:TEVA"), "/royxat", "qanday ahvol bugun"])
    t = texts(sent)
    assert "Kutilmagan" not in t and "Bunday yozing" not in t
    for x in ("$125.00", "+8.00 $", "kapitalning 16%", "Qo'yildi: TEVA $39.40 ga tushsa", "to'liq tahlil", "javob &lt;b"):
        assert x in t, x


def test_all_commands_registered(play):
    _, app = play([])
    assert {c for c, _ in A.COMMANDS} <= {c for h in app.handlers[0] if hasattr(h, "commands") for c in h.commands}


def test_stranger_is_blocked(play):
    sent, app = play(["/tahlil TEVA", "/pozitsiyalar", ("b", "w:TEVA")], uid=2)
    assert sent == [] and app.bot_data["store"].watchlist() == []


def test_pairing(play):
    sent, app = play(["/tahlil TEVA", "/start 1", "/start KOD", "/royxat"], owner=False)
    assert app.bot_data["store"].get("owner") == "1"
    assert sent[0][1].startswith("Bu shaxsiy bot") and "1-ro'yxat (0)" in sent[-1][1]


def test_price_watch(play, monkeypatch):
    monkeypatch.setattr(A, "market_open", lambda n: True)
    price = {"v": 40.55}
    monkeypatch.setattr(data, "quote", lambda t: price["v"])

    async def tick(app):
        from types import SimpleNamespace as NS
        await A.watch_prices(NS(bot_data=app.bot_data, bot=app.bot))

    async def drop(app):
        price["v"] = 37.5
    sent, app = play(["/ogoh TEVA 39.4", "/pozitsiya TEVA 5 40 37.8 45", tick, drop, tick, tick])
    fired = [t for _, t, _ in sent if t[0] in "🔔🛑"]
    assert len(fired) == 2 and not app.bot_data["store"].run("SELECT * FROM alerts")


def test_market_hours():
    import datetime as dt
    u = dt.timezone.utc
    assert A.market_open(dt.datetime(2026, 12, 23, 15, 0, tzinfo=u))
    assert not A.market_open(dt.datetime(2026, 12, 23, 13, 0, tzinfo=u))
    assert not A.market_open(dt.datetime(2026, 12, 26, 15, 0, tzinfo=u))


def ready():
    """Sifatdan o'tgan, kirishga yaqin kompaniya."""
    c = teva()
    c.sector = "Healthcare"
    c.ttm.update(debt=0.2 * c.last("equity"), cur_assets=2 * c.last("cur_liab"), interest=1e6, retained=5e10)
    return c


def test_daily_scan_then_entry_alert(play, monkeypatch):
    from types import SimpleNamespace as NS
    monkeypatch.setattr(A, "market_open", lambda n: True)
    monkeypatch.setattr(A.scan, "trading_day", lambda d: True)
    monkeypatch.setattr(A.scan, "armed", lambda a: a.verdict != "CHETLANG")

    import datetime as real
    monkeypatch.setattr(A, "dt", NS(datetime=type("N", (real.datetime,), {"now": classmethod(
        lambda cls, tz=None: real.datetime(2026, 12, 23, 19, tzinfo=tz))}), time=real.time, timezone=real.timezone, date=real.date))
    price = {"v": 40.55}
    monkeypatch.setattr(data, "quote", lambda t: price["v"])
    monkeypatch.setattr(data, "fetch", lambda t, **kw: ready() if t == "TEVA" else (_ for _ in ()).throw(data.DataError("yo'q")))
    ctx = lambda app: NS(bot_data=app.bot_data, bot=app.bot)

    async def scan_job(app):
        await A.daily(ctx(app))

    async def tick(app):
        await A.watch_prices(ctx(app))

    async def drop(app):
        price["v"] = 39.3
    sent, app = play(["/kuch 1", "/qosh 2 TEVA XXX", scan_job, scan_job, tick, drop, tick, tick])
    got = [t for _, t, _ in sent[2:]]
    assert len(got) == 2, got
    assert "Kunlik skaner, 23.12.2026" in got[0] and "TEVA" in got[0] and "to'xtagan: XXX" in got[0]
    assert "Kirish vaqti keldi" in got[1] and "<b>TEVA</b> hozir $39.30" in got[1] and "/hajm TEVA" in got[1]


def test_told_signal_repeats_only_when_plan_moves(play):
    _, app = play([])
    s, p = app.bot_data["store"], {"entry": 100, "stop": 95, "tp1": 110, "tp2": 120, "rr": 2}
    told = lambda: s.run("SELECT told FROM signals")[0]["told"]
    s.save_signal("T", "near", p, 5, True, "")
    s.run("UPDATE signals SET told=1")
    assert s.save_signal("T", "near", p | {"entry": 101}, 5, True, "") == "near" and told() == 1
    s.save_signal("T", "near", p | {"entry": 110}, 5, True, "")
    assert told() == 0


def test_old_list_is_migrated(tmp_path):
    import sqlite3
    from bot.storage import Store
    db = sqlite3.connect(tmp_path / "o.db")
    db.executescript("CREATE TABLE watch(ticker TEXT PRIMARY KEY); INSERT INTO watch VALUES('KO');")
    db.close()
    assert Store(tmp_path / "o.db").watchlist(1) == ["KO"] and Store(tmp_path / "o.db").watchlist() == ["KO"]


def test_holidays():
    import datetime as dt
    assert not A.scan.trading_day(dt.date(2026, 12, 25)) and A.scan.trading_day(dt.date(2026, 12, 24))
    assert not A.scan.trading_day(dt.date(2027, 3, 26)) and A.scan.trading_day(dt.date(2026, 10, 12))


def test_seed_loads_once(tmp_path):
    import gzip
    from dataclasses import asdict, replace
    from bot.storage import Store
    (tmp_path / "watchlist.txt").write_text("TEVA\nKO\n")
    c = replace(teva(), history=None)
    (tmp_path / "companies.json.gz").write_bytes(gzip.compress(json.dumps([["TEVA", "2026-12-24", json.dumps(asdict(c))]]).encode()))
    s = Store(":memory:")
    s.seed(tmp_path)
    assert s.watchlist(1) == ["KO", "TEVA"] and s.companies()["TEVA"][1] == c
    s.run("DELETE FROM lists")
    s.seed(tmp_path)
    assert s.watchlist() == []


def test_fund_and_unknown_company_signals():
    from bot import gates
    from bot.model import Company
    h = today_history()
    fund = gates.analyse(Company(ticker="QQQ", source=A.scan.FUND, price=float(h["Close"].iloc[-1]), history=h))
    blank = gates.analyse(Company(ticker="X", price=float(h["Close"].iloc[-1]), history=h))
    assert fund.tech["plan"] and not A.scan.armed(blank)
    assert "faqat texnik" in A.scan.note(fund, pd.Timestamp.today().date())


def test_polling_is_sparse_for_far_plans():
    rows = [{"ticker": "NEAR", "entry": 100}, {"ticker": "FAR", "entry": 100}, {"ticker": "NEW", "entry": 100}]
    seen = {"NEAR": (1000, 101), "FAR": (1000, 110)}
    assert A.scan.due(rows, seen, 1180) == ["NEAR", "NEW"] and "FAR" in A.scan.due(rows, seen, 1900)


def test_many_hits_make_one_message():
    r = {"ticker": "T", "entry": 10, "stop": 9, "tp1": 12, "tp2": 13, "rr": 2, "green": 4, "note": ""}
    t = A.scan.alert([(r | {"ticker": f"T{i}", "green": i % 7}, 10.0) for i in range(40)])
    assert t.count("Kirish $") == A.scan.TOP and "T39" in t
