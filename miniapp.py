"""Telegram ichidagi ilova: bitta sahifa (web.html) va unga ma'lumot beradigan kichik server.

Har so'rovda Telegram imzosi tekshiriladi, mehmon faqat o'z ma'lumotini ko'radi (A.view).
"""
from __future__ import annotations

import asyncio
import datetime as dt
import gzip
import hashlib
import hmac
import json
import logging
import os
import re
import secrets
import sqlite3
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qsl
from zoneinfo import ZoneInfo

from telegram import Bot

from . import ai, app as A, birja, bolim, data, grafik, news, report, scan, sevimli, webdata, xarita
from .lessons import LESSONS
from .storage import Store, position_size
from .til import LANG, LANGS, tr

log = logging.getLogger(__name__)
PAGE = Path(__file__).resolve().parent / "web.html"
FONT = PAGE.with_name("manrope.ttf")                   # Google Fonts o'rniga o'zimizdan beriladi, tashrifchining IP manzili Google'ga ketmasin (OFL 1.1)
CHARTS = PAGE.with_name("lightweight-charts.js")       # TradingView Lightweight Charts 5.4.0, o'zgartirilmagan
NEW_YORK = ZoneInfo("America/New_York")
MAX_AGE, MAX_BODY = 86400, 20_000
HOST = re.compile(r"(?:[a-z0-9-]+\.)+[a-z]{2,}")
_jobs: set[asyncio.Task] = set()


class ApiError(Exception):
    def __init__(self, status: int, text: str) -> None:
        super().__init__(text)
        self.status = status


def on_server() -> bool:
    return bool(os.getenv("PORT")) or any(k.startswith("RAILWAY_") for k in os.environ)


def url(s: Store) -> str:
    host = s.get("app_host") or os.getenv("RAILWAY_PUBLIC_DOMAIN", "")
    return f"https://{host}/" if host else ""


def user_of(init: str, token: str, now: float) -> str | None:
    """Telegram imzolagan ma'lumotdan foydalanuvchi ID si. Imzo xato yoki 24 soatdan eski bo'lsa None."""
    d = dict(parse_qsl(init, keep_blank_values=True))
    given = d.pop("hash", "")
    key = hmac.new(b"WebAppData", token.encode(), hashlib.sha256).digest()
    want = hmac.new(key, "\n".join(f"{k}={v}" for k, v in sorted(d.items())).encode(), hashlib.sha256).hexdigest()
    if not hmac.compare_digest(given.encode(), want.encode()):
        return None
    try:
        return str(json.loads(d["user"])["id"]) if -300 < now - int(d["auth_date"]) < MAX_AGE else None
    except (KeyError, ValueError, TypeError):
        return None


# ---------- birja vaqti ----------
def close_time(d: dt.date) -> dt.time:
    """Bayram oldidan birja 13:00 da yopiladi."""
    thanksgiving = dt.date(d.year, 11, 1) + dt.timedelta(days=(3 - dt.date(d.year, 11, 1).weekday()) % 7 + 21)
    early = (d.month, d.day) in ((12, 24), (7, 3)) or d == thanksgiving + dt.timedelta(days=1)
    return dt.time(13) if early else dt.time(16)


def session(now: dt.datetime) -> dict:
    """Birja ochiqmi va holat qachon o'zgaradi (unix vaqti)."""
    n = now.astimezone(NEW_YORK)
    for i in range(10):
        d = n.date() + dt.timedelta(days=i)
        if not scan.trading_day(d):
            continue
        a, b = (dt.datetime.combine(d, t, NEW_YORK) for t in (dt.time(9, 30), close_time(d)))
        if n < a:
            return {"open": False, "until": a.timestamp()}
        if n < b:
            return {"open": True, "until": b.timestamp()}
    return {"open": False, "until": None}


# ---------- portfel ----------
async def prices(bd: dict, tickers: list[str]) -> dict:
    """1 yillik kunlik narx. Har aksiya 3 daqiqa saqlanadi, shuning uchun bir nechta odam birga ochsa ham Yahoo'ga ortiqcha so'rov ketmaydi."""
    kept, now = bd.setdefault("px", {}), time.monotonic()
    for t in [t for t, (till, _) in kept.items() if till < now]:
        del kept[t]
    need = [t for t in tickers if t not in kept]
    if need:
        try:
            got = await asyncio.to_thread(data.histories, need, "1y")
        except Exception as e:      # Yahoo cheklasa ham ilova ochilsin
            log.warning("ilova narxlari olinmadi: %s", e)
            got = {}
        now = time.monotonic()
        kept.update({t: (now + (180 if t in got else 30), got.get(t)) for t in need})      # kelmagani yarim daqiqadan keyin qayta so'raladi
    return {t: kept[t][1] for t in tickers if t in kept and kept[t][1] is not None}


def portfolio(rows: list, hist: dict, names: dict[str, str]) -> dict:
    """Ochiq pozitsiyalar ticker bo'yicha, jami natija va kunlik qator (har pozitsiya ochilgan kunidan boshlab)."""
    out, value, cost, today, series = {}, 0.0, 0.0, 0.0, {}
    for r in rows:
        t, q, e = r["ticker"], r["qty"], r["entry"]
        x = out.setdefault(t, {"t": t, "n": names.get(t, t), "q": 0.0, "cost": 0.0, "stop": None, "tp": None, "p": None, "opened": r["opened"]})
        x["q"] += q
        x["cost"] += q * e
        x["stop"], x["tp"] = r["stop"] or x["stop"], r["tp"] or x["tp"]
        if t not in hist:
            continue
        c = hist[t]["Close"]
        p, new = float(c.iloc[-1]), r["opened"] >= str(c.index[-1].date())
        x["p"] = p
        value += q * p
        cost += q * e
        today += q * (p - (e if new or len(c) < 2 else float(c.iloc[-2])))
        for d, v in c.items():
            if str(d.date()) >= r["opened"]:
                s = series.setdefault(str(d.date()), [0.0, 0.0])
                s[0] += q * float(v)
                s[1] += q * e
    items = [x | {"e": x["cost"] / x["q"]} for x in out.values()]
    return {"items": sorted(items, key=lambda x: -(x["p"] or 0) * x["q"]), "value": value, "cost": cost, "today": today,
            "missing": [x["t"] for x in items if x["p"] is None], "series": [[d, round(v, 2), round(v / c - 1, 5)] for d, (v, c) in sorted(series.items())]}


# ---------- ilova so'rovlari ----------
async def state(bot: Bot, bd: dict, uid: str, q: dict) -> dict:
    s: Store = A.view(bd)
    i = dt.date.today().toordinal() % len(LESSONS)
    rows, favs, own = s.positions(), sevimli.favs(s), sevimli.own(s)
    hist = await prices(bd, own)
    names = {r["ticker"]: r["name"] for r in s.run(f"SELECT ticker, json_extract(body,'$.name') AS name FROM companies WHERE ticker IN ({','.join('?' * len(own))})", *own)}
    j, day = s.stats(), dt.datetime.now(NEW_YORK).date()
    held = {r["ticker"] for r in rows}
    spread = A.qulaylik.spread(s, bd, {t: float(h["Close"].iloc[-1]) for t, h in hist.items()}) if held else {}
    return {"lang": A.lang_of(s, uid), "market": session(dt.datetime.now(dt.timezone.utc)), "port": portfolio(rows, hist, names),
            "journal": j and {**{k: v for k, v in j.items() if k != "last"},
                              "last": [{"t": r["ticker"], "q": r["qty"], "d": r["closed"], "pnl": r["qty"] * (r["exit"] - r["entry"])} for r in j["last"]]},
            "capital": float(s.get("capital", "0")), "risk": float(s.get("risk", "1")), "lesson": [tr(x) for x in LESSONS[i]],
            "lessons": [[tr(x) for x in l] for l in LESSONS], "favs": [quote_row(t, names.get(t, ""), hist.get(t)) for t in favs], "alerts": sevimli.alerts(s), "remind": sevimli.reminded(s),
            "reports": [r | {"held": r["t"] in held} for r in sevimli.reports(s, own, day, day + dt.timedelta(days=sevimli.AHEAD))],
            "spread": [[tr(k), sum(v.values()), list(v)] for k, v in spread.items()], "results": bool(A.xizmat.results(bd["store"])), "guest": bool(A.guest()), "crypto": bool(A.crypto_signal) and not A.guest()}


def quote_row(t: str, name: str, h: object) -> dict:
    """Sevimlilar qatori: narx, kunlik o'zgarish va kichik grafik."""
    c = [] if h is None else [round(float(x), 2) for x in h["Close"].tail(30)]
    return {"t": t, "n": name, "p": c[-1] if c else None, "chg": round(c[-1] / c[-2] - 1, 4) if len(c) > 1 else None, "hist": c}


async def rows(bot: Bot, bd: dict, uid: str, q: dict) -> dict:
    """Ikkala ro'yxat va oxirgi skaner natijasi."""
    s: Store = A.view(bd)
    done = json.loads(s.get("web_rows", "{}"))
    if A.guest():
        seen = {r["ticker"] for r in s.run(s.scope)}
        done["rows"] = [r for r in done.get("rows", []) if r["t"] in seen]
    more = {r["ticker"]: r for r in s.run("SELECT ticker, json_extract(body,'$.sector') AS s, json_extract(body,'$.market_cap') AS cap, json_extract(body,'$.div_yield') AS div FROM companies")}
    for r in done.get("rows", []):
        if x := more.get(r["t"]):
            r.update(s=x["s"], cap=x["cap"] and round(x["cap"]), div=x["div"] and round(x["div"], 4))
    return {"lists": {n: s.watchlist(n) for n in scan.LISTS}, "busy": bd["scan_lock"].locked(), "at": done.get("at"), "rows": done.get("rows", []),
            "least": int(s.get("least", str(scan.LEAST)))}


async def stock(bot: Bot, bd: dict, uid: str, q: dict) -> dict:
    s: Store = A.view(bd)
    a = await A.analyse(str(q["t"]))
    x = webdata.row(a)
    t, p, cap, size = x["t"], x["plan"], float(s.get("capital", "0")), None
    if cap and p and p["stop"] < p["entry"]:
        size = position_size(cap, float(s.get("risk", "1")), p["entry"], p["stop"], a.max_position)
    h = a.company.history
    days = [] if h is None else [[str(d.date()), round(float(v), 2)] for d, v in h["Close"].tail(504).items()]
    return x | {"days": days, "sector": tr(A.qulaylik.SECTORS.get(x["s"], x["s"])), "div": a.company.div_yield, "why": tr(x["why"]), "halal": x["halal"] | {"why": tr(x["halal"]["why"]), "checks": [[st, tr(w)] for st, w in x["halal"]["checks"]]}, "pro": [tr(w) for w in x["pro"]], "con": [tr(w) for w in x["con"]], "size": size, "cap": tr(report.big(a.company.market_cap)),
                "verdict": a.verdict, "gate_text": [tr(report.gate_text(a, g)) for g in a.gates], "notes": [tr(w) for w in report.warnings(a)],
                "lists": [n for n in scan.LISTS if t in s.watchlist(n)]}


async def watch(bot: Bot, bd: dict, uid: str, q: dict) -> dict:
    s, n, t = A.view(bd), int(q["list"]), data.norm(str(q["t"]))
    if n not in scan.LISTS:
        raise ValueError(n)
    if q["on"]:
        s.watch(n, t)
    else:
        s.run("DELETE FROM lists WHERE list=? AND ticker=?", n, t)
    return {}


async def pos_add(bot: Bot, bd: dict, uid: str, q: dict) -> dict:
    t, n, e = data.norm(str(q["t"])), A.number(str(q["q"])), A.number(str(q["e"]))
    stop, tp = (A.number(str(q[k])) if str(q.get(k) or "").strip() else None for k in ("stop", "tp"))
    if (stop and stop >= e) or (tp and tp <= e):
        raise ApiError(422, "Stop kirishdan past, TP esa yuqori bo'lishi kerak.")
    if A.view(bd).from_ibkr(t):
        raise ApiError(422, A.OWNED.format(t))
    A.view(bd).run("INSERT INTO positions(ticker,qty,entry,stop,tp) VALUES(?,?,?,?,?)", t, n, e, stop, tp)
    return {}


async def pos_close(bot: Bot, bd: dict, uid: str, q: dict) -> dict:
    t, n = data.norm(str(q["t"])), A.number(str(q["q"]))
    if A.view(bd).from_ibkr(t):
        raise ApiError(422, A.OWNED.format(t))
    try:
        done, pnl = A.view(bd).close(t, A.number(str(q["p"])), n)
    except ValueError as e:
        if e.args and isinstance(e.args[0], float | int):
            raise ApiError(422, f"{t}: ochiq {e.args[0]:g} ta bor, shundan ko'pini yopib bo'lmaydi.") from None
        raise
    return {"q": done, "pnl": pnl}


async def pos_del(bot: Bot, bd: dict, uid: str, q: dict) -> dict:
    t = data.norm(str(q["t"]))
    if A.view(bd).from_ibkr(t):
        raise ApiError(422, A.OWNED.format(t))
    A.view(bd).run("DELETE FROM positions WHERE ticker=?", t)
    return {}


async def capital(bot: Bot, bd: dict, uid: str, q: dict) -> dict:
    cap, risk = A.number(str(q["capital"])), A.number(str(q["risk"]))
    if risk > 5:
        raise ApiError(422, "Bitta bitimda 5% dan ortiq risk juda xavfli. 0.5 dan 2 gacha yozing.")
    A.view(bd).set("capital", cap)
    A.view(bd).set("risk", risk)
    return {}


async def ask(bot: Bot, bd: dict, uid: str, q: dict) -> dict:
    text = str(q["q"]).strip()[:2000]
    if not text:
        raise ValueError
    return {"a": await ai.ask(text + A.qoshimcha.context(A.view(bd), text))}


SYMBOL = {n: t for t, n in news.MARKET.items()}
TOPIC = re.compile(r"\bfed\b|federal reserve|powell|interest rate|rate (?:cut|hike)|inflation|\bcpi\b|\bpce\b|jobs report|payroll|unemployment|\bgdp\b|tariff|treasury|recession|econom", re.I)


def headline(i: news.Item, title: str) -> dict:
    """Bitta xabar. kind: firm - yirik kompaniya haqida, econ - iqtisodiyot va Fed, bozor - qolgani."""
    return {"t": title, "who": i.who, "url": i.url, "at": i.at.timestamp(), "firm": i.firm,
            "kind": "firm" if i.firm else "econ" if i.who == "Federal Reserve" or TOPIC.search(i.title) else "bozor"}


async def feed(bot: Bot, bd: dict, uid: str, q: dict) -> dict:
    s = A.view(bd)
    p, lang, end = A.open_pack(await A.get_pack(bd), s), LANG.get(), dt.datetime.now(dt.timezone.utc) + dt.timedelta(days=8)
    return {"market": [[tr(n), v, c, SYMBOL.get(n)] for n, v, c in p.market],
            "items": [headline(i, t) for i, t in news.headlines(p, lang)], "all": [headline(i, i.title) for i in p.items],
            "events": [{"at": e.at.timestamp(), "n": tr(e.name), "last": e.show(e.last)} for e in p.events if e.at < end][:10],
            "earnings": [{"at": at.timestamp(), "t": t, "n": n} for at, t, n in sorted(p.earnings)[:15]],
            "calendar_ok": p.calendar_ok, "error": tr(p.error)}


async def rescan(bot: Bot, bd: dict, uid: str, q: dict) -> dict:
    """Skanerni boshlaydi. Natija ilovaga ham, chatga ham keladi."""
    if A.guest():
        raise ApiError(403, "Skaner birja kunlari 18:00 da o'zi ishlaydi, natijasi shu yerda chiqadi.")
    if not bd["scan_lock"].locked() and A.view(bd).watchlist():
        job = asyncio.create_task(A.run_scan(bot, bd))
        _jobs.add(job)
        job.add_done_callback(lambda j: (_jobs.discard(j), j.cancelled() or not j.exception() or log.error("skaner", exc_info=j.exception())))
    return {}


async def lang(bot: Bot, bd: dict, uid: str, q: dict) -> dict:
    if q["lang"] not in LANGS:
        raise ValueError
    A.view(bd).set(f"lang:{uid}", q["lang"])
    return {}


API = {f.__name__: f for f in (state, rows, stock, watch, pos_add, pos_close, pos_del, capital, ask, feed, rescan, lang)} | sevimli.API | bolim.API | birja.API | grafik.API | xarita.API


async def handle(bot: Bot, bd: dict, name: str, init: str, body: bytes) -> tuple[int, dict]:
    s: Store = bd["store"]
    uid = user_of(init, bot.token, time.time())
    if uid is None:
        return 401, {"error": "Ilovani yopib, botdan qayta oching."}
    refused = A.admit(bd, uid, app="tick" if name == "tick" else True)
    LANG.set(A.lang_of(A.view(bd), uid))
    if refused:
        return (429 if refused == A.SLOW else 403), {"error": tr(refused)}
    bolim.ME.set(json.loads(dict(parse_qsl(init))["user"]))
    if A.guest():
        A.qulaylik.visit(s, uid, "ilova", once=True)
        if name not in ("state", "rows", "feed", "signals", "events", "uz", "tick", "xarita"):       # ilovani ochishning o'zi emas, biror ish qilgani hisoblanadi
            await A.imkon.alive(bot, bd, uid)
    if name not in API:
        return 404, {"error": "404"}
    try:
        q = json.loads(body or b"{}")
        if not isinstance(q, dict):
            raise ValueError
        return 200, await API[name](bot, bd, uid, q)
    except ApiError as e:
        return e.status, {"error": tr(str(e))}
    except (data.DataError, ai.AIError) as e:
        return 422, {"error": tr(str(e))}
    except sqlite3.IntegrityError:
        return 422, {"error": tr(A.FULL)}
    except (KeyError, ValueError, TypeError):
        return 422, {"error": tr("Kiritilgan qiymat noto'g'ri, tekshirib qayta yozing.")}
    except Exception:
        log.exception("ilova: %s", name)
        return 500, {"error": tr("Kutilmagan xato, tafsiloti jurnalda (bot.log yoki Deploy Logs).")}


# ---------- server ----------
def results(bd: dict, loop: asyncio.AbstractEventLoop) -> bytes:
    """Hamma uchun ochiq natijalar sahifasi, 1 daqiqa saqlanadi: ko'p ochilsa ham bazaga yuk tushmaydi."""
    at, body = bd.get("results") or (0.0, b"")
    if not body or time.monotonic() - at > 60:
        async def work() -> bytes:
            return A.xizmat.page(bd["store"]).encode()
        body = asyncio.run_coroutine_threadsafe(work(), loop).result(20)
        bd["results"] = (time.monotonic(), body)
    return body


def handler(bot: Bot, bd: dict, loop: asyncio.AbstractEventLoop) -> type[BaseHTTPRequestHandler]:
    class Handler(BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.1"
        timeout = 60

        def send(self, status: int, kind: str, body: bytes, **headers: str) -> None:
            if len(body) > 1000 and "gzip" in self.headers.get("Accept-Encoding", ""):
                body, headers = gzip.compress(body, 5), headers | {"Content-Encoding": "gzip"}
            self.send_response(status)
            for k, v in ({"Content-Type": kind, "Content-Length": str(len(body)), "Cache-Control": "no-store", "X-Content-Type-Options": "nosniff",
                          "Referrer-Policy": "no-referrer"} | {k.replace("_", "-"): v for k, v in headers.items()}).items():
                self.send_header(k, v)
            self.end_headers()
            if self.command != "HEAD":
                self.wfile.write(body)

        def do_GET(self) -> None:
            path = self.path.split("?")[0]
            if path == "/health":
                self.send(200, "application/json", json.dumps({"bot": bot.id}).encode())
            elif path.rstrip("/") == "/natija":
                self.send(200, "text/html; charset=utf-8", results(bd, loop), Content_Security_Policy="default-src 'none'; style-src 'unsafe-inline'; base-uri 'none'; form-action 'none'; frame-ancestors 'none'")
            elif path == "/lightweight-charts.js" and CHARTS.exists():
                self.send(200, "text/javascript; charset=utf-8", CHARTS.read_bytes(), Cache_Control="public, max-age=604800")
            elif path == "/manrope.ttf" and FONT.exists():
                self.send(200, "font/ttf", FONT.read_bytes(), Cache_Control="public, max-age=604800")
            elif path == "/":
                nonce = secrets.token_urlsafe(16)
                self.send(200, "text/html; charset=utf-8", PAGE.read_bytes().replace(b"<script>", f'<script nonce="{nonce}">'.encode()),
                          Content_Security_Policy=f"default-src 'none'; script-src 'nonce-{nonce}' https://telegram.org; connect-src 'self'; img-src data:; "
                                                  "style-src 'unsafe-inline'; font-src 'self'; "
                                                  "base-uri 'none'; form-action 'none'; frame-ancestors https://web.telegram.org https://*.telegram.org")
            else:
                self.send(404, "text/plain", b"404")

        do_HEAD = do_GET

        def do_POST(self) -> None:
            n = self.headers.get("Content-Length", "")
            if not n.isdigit() or int(n) > MAX_BODY or not self.path.startswith("/api/"):
                self.close_connection = True
                self.send(400, "application/json", b'{"error":"400"}', Connection="close")
                return
            body = self.rfile.read(int(n))
            job = asyncio.run_coroutine_threadsafe(handle(bot, bd, self.path[5:], self.headers.get("X-Init", ""), body), loop)
            try:
                status, out = job.result(280)
            except TimeoutError:
                job.cancel()
                status, out = 504, {"error": "504"}
            self.send(status, "application/json", json.dumps(out, ensure_ascii=False, allow_nan=False).encode())

        def log_message(self, *a: object) -> None: ...

    return Handler


def serve(bot: Bot, bd: dict, port: int) -> ThreadingHTTPServer | None:
    """Botning o'z jarayonida, alohida ipda ishlaydi. Port band bo'lsa, bot ilovasiz davom etadi."""
    try:
        srv = ThreadingHTTPServer(("0.0.0.0", port), handler(bot, bd, asyncio.get_running_loop()))
    except OSError as e:
        log.error("ilova serveri ishga tushmadi: %s", e)
        return None
    srv.daemon_threads = True
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv
