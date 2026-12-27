"""22-versiya: ilovaning "Sevimlilar" bo'limi (yulduzcha, narx ogohlantirishi, hisobot eslatmasi), demo portfel va kompaniya yangiliklari.

Sevimlilar har bazaning "fav" sozlamasida turadi: egasi va ruxsatli akkauntlarda umumiy, mehmonda o'ziniki.
"""
from __future__ import annotations

import asyncio
import datetime as dt
import json
import re
import time

from telegram import Bot
from telegram.constants import ParseMode
from telegram.error import TelegramError

from . import app as A, data, miniapp as M, news
from .storage import Store
from .til import tr

FAVS = 50               # nechta sevimli aksiya
AHEAD = 14              # hisoboti shuncha kun ichida chiqadiganlar ko'rsatiladi
NEWS_TTL, NEWS_KEPT = 1800, 200
COMMON = {"american", "general", "united", "first", "national", "bank", "advanced", "international", "applied", "global", "super", "royal", "west", "western", "southern", "north", "northern",
          "digital", "energy", "financial", "health", "home", "public", "texas", "banco", "constellation", "marathon", "target", "block", "unity", "life", "best", "dollar"}     # yolg'iz kelsa, kompaniya nomi ekani noaniq
REMIND = (17, 22)       # hisobot eslatmasi yuboriladigan soatlar, Toshkent
FULL = f"Sevimlilarda {FAVS} tagacha aksiya turadi. Keraksizini olib tashlang."


# ---------- sevimlilar ----------
def favs(s: Store) -> list[str]:
    return json.loads(s.get("fav", "[]"))


def reminded(s: Store) -> bool:
    return s.get("fav_note", "1") == "1"


async def fav(bot: Bot, bd: dict, uid: str, q: dict) -> dict:
    s, t = A.view(bd), data.norm(str(q["t"]))
    have = favs(s)
    if q["on"] and t not in have:
        if len(have) >= FAVS:
            raise M.ApiError(422, FULL)
        have.append(t)
    elif not q["on"]:
        have = [x for x in have if x != t]
    s.set("fav", json.dumps(have))
    return {"favs": have}


async def fav_note(bot: Bot, bd: dict, uid: str, q: dict) -> dict:
    A.view(bd).set("fav_note", int(bool(q["on"])))
    return {}


# ---------- narx ogohlantirishi: jadvali /ogoh bilan bitta, narxni watch_prices kuzatadi ----------
def alerts(s: Store) -> list[dict]:
    return [{"id": r["id"], "t": r["ticker"], "level": r["level"], "up": bool(r["up"])} for r in s.run("SELECT * FROM alerts ORDER BY ticker, level")]


async def alert_add(bot: Bot, bd: dict, uid: str, q: dict) -> dict:
    t, level = data.norm(str(q["t"])), A.number(str(q["level"]))
    now = await asyncio.to_thread(data.quote, t)
    s = A.view(bd)
    if not s.run("SELECT 1 FROM alerts WHERE ticker=? AND level=?", t, level):
        s.run("INSERT INTO alerts(ticker,level,up) VALUES(?,?,?)", t, level, int(level > now))
    return {"alerts": alerts(s), "up": level > now, "now": now}


async def alert_del(bot: Bot, bd: dict, uid: str, q: dict) -> dict:
    s = A.view(bd)
    s.run("DELETE FROM alerts WHERE id=?", int(q["id"]))
    return {"alerts": alerts(s)}


# ---------- hisobotlar ----------
def reports(s: Store, tickers: list[str], first: dt.date, last: dt.date) -> list[dict]:
    """Shu aksiyalarning saqlangan hisobot sanalari, yaqini oldin."""
    marks = ",".join("?" * len(tickers))
    return [{"t": r["ticker"], "n": r["name"], "d": r["d"]} for r in s.run(
        "SELECT ticker, json_extract(body,'$.name') AS name, json_extract(body,'$.earnings_date') AS d FROM companies "
        f"WHERE ticker IN ({marks}) AND d BETWEEN ? AND ? ORDER BY d, ticker", *tickers, first.isoformat(), last.isoformat())]


def own(s: Store) -> list[str]:
    """Sevimlilar va ochiq pozitsiyalar."""
    return sorted({*favs(s), *(r["ticker"] for r in s.positions())})


async def remind_job(ctx: A.Ctx) -> None:
    """Kuniga bir marta: ertaga hisobot chiqaradigan sevimli va portfeldagi aksiyalar. Egasiga ham, mehmonlarga ham."""
    s, now = ctx.bot_data["store"], dt.datetime.now(A.TASHKENT)
    if not s.get("owner") or not REMIND[0] <= now.hour < REMIND[1] or s.get("fav_day") == str(now.date()):
        return
    s.set("fav_day", now.date())
    day = now.date() + dt.timedelta(days=1)

    def text(b: Store) -> str:
        rows = reports(b, own(b), day, day) if reminded(b) else []
        return ("📅 <b>Ertaga hisobot chiqaradi</b>\n\n" + "\n".join(f"<b>{r['t']}</b> {A.esc(r['n'])}" for r in rows)
                + "\n\nHisobot kuni narx keskin o'zgarishi mumkin. Sana Yahoo taqvimidan, o'zgarishi mumkin.") if rows else ""
    x = text(s)
    more = "\n".join(A.kunlik.tomorrow_lines(s, ctx.bot_data, own(s), now)).strip() if reminded(s) else ""
    if x or more:
        await A.tell(ctx.bot, s, "\n\n".join(p for p in (x, more if x else more and "📅 <b>Ertaga</b>\n\n" + more) if p))
    if s.get("open", "1") != "1":
        return
    for uid, g in A.xizmat.visitors(ctx.bot_data):
        if x := text(g):
            try:
                await ctx.bot.send_message(uid, tr(x, A.lang_of(g, uid)), parse_mode=ParseMode.HTML)
            except TelegramError as e:          # botni bloklagan mehmon boshqalarga xalaqit bermasin
                A.log.warning("mehmonga eslatma bormadi: %s", e)


# ---------- demo portfel: hisobi chatdagi "Demo savdo" bilan bitta ----------
async def demo(bot: Bot, bd: dict, uid: str, q: dict) -> dict:
    s = A.view(bd)
    A.tugma.demo_open(s, uid)
    start, cash, live, done = A.tugma.demo_state(s, uid)
    hist = await M.prices(bd, sorted({r["ticker"] for r in live}))
    p = {t: float(h["Close"].iloc[-1]) for t, h in hist.items()}
    pnl = [r["qty"] * (r["exit"] - r["entry"]) for r in done]
    return {"start": start, "cash": cash, "total": cash + sum(r["qty"] * p.get(r["ticker"], r["entry"]) for r in live), "shares": A.tugma.SHARES,
            "items": [{"id": r["id"], "t": r["ticker"], "q": r["qty"], "e": r["entry"], "p": p.get(r["ticker"])} for r in live],
            "done": len(done), "win": sum(x > 0 for x in pnl) / len(pnl) if pnl else None, "pnl": sum(pnl)}


async def demo_buy(bot: Bot, bd: dict, uid: str, q: dict) -> dict:
    s, t, share = A.view(bd), data.norm(str(q["t"])), int(q["share"])
    if share not in A.tugma.SHARES:
        raise ValueError(share)
    p = await A.tugma.last_price(t)
    A.tugma.demo_open(s, uid)
    _, cash, live, _ = A.tugma.demo_state(s, uid)
    spend = (cash + sum(r["qty"] * r["entry"] for r in live)) * share / 100
    if not 0 < spend <= cash:
        raise M.ApiError(422, "Demo hisobda bo'sh pul yetmaydi. Avval biror aksiyani soting.")
    n = round(spend / p, 4)
    s.run("INSERT INTO demo(uid,ticker,qty,entry) VALUES(?,?,?,?)", uid, t, n, p)
    return {"q": n, "p": p}


async def demo_sell(bot: Bot, bd: dict, uid: str, q: dict) -> dict:
    s = A.view(bd)
    A.tugma.demo_open(s, uid)
    r = next(iter(s.run("SELECT * FROM demo WHERE id=? AND uid=? AND exit IS NULL", int(q["id"]), uid)), None)
    if not r:
        return {"pnl": 0}
    p = await A.tugma.last_price(r["ticker"])
    s.run("UPDATE demo SET exit=? WHERE id=? AND exit IS NULL", p, r["id"])
    return {"pnl": r["qty"] * (p - r["entry"])}


# ---------- bitta kompaniya yangiliklari ----------
async def firm_news(bot: Bot, bd: dict, uid: str, q: dict) -> dict:
    """Aksiya oynasi uchun, asl tilida. Yarim soat xotirada turadi: Yahoo ko'p so'rovni cheklaydi."""
    t, kept = data.norm(str(q["t"])), bd.setdefault("firm_news", {})
    at, items = kept.get(t) or (0.0, None)
    if items is None or time.monotonic() - at > NEWS_TTL:
        found = await asyncio.to_thread(news.yahoo, t)
        r = A.view(bd).run("SELECT json_extract(body,'$.name') AS name FROM companies WHERE ticker=?", t)
        full = A.qoshimcha.brand(r[0]["name"] or "") if r else ""
        first = full.split(" ")[0]          # sarlavhada odatda "Teva", "Teva Pharmaceutical Industries" emas
        names = {full: (full, False), first: (first if len(first) > 3 and first.lower() not in COMMON else "", False)}
        items = [i for i in found if (news.named(i.title, names) or re.search(rf"\b{re.escape(t)}\b", i.title)) and not news.NOISE.search(i.title)
                 and not any(o in i.who.lower() for o in news.OPINION)][:5]
        if found:
            kept.pop(t, None)
            kept[t] = (time.monotonic(), items)
            while len(kept) > NEWS_KEPT:
                kept.pop(next(iter(kept)))
    return {"items": [M.headline(i, i.title) for i in items]}


API = {f.__name__: f for f in (fav, fav_note, alert_add, alert_del, demo, demo_buy, demo_sell, firm_news)}
