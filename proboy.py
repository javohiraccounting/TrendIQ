"""Proboy: narx 20 kunlik eng yuqoridan oshib yopilgan va hajmi odatdagidan kamida 1.5 barobar ko'p aksiyalar.

Bu KIRISH signali emas: KIRISH narx tushganda, proboy esa narx yuqoriga yorib o'tganda ishlaydi. Shuning uchun alohida ko'rsatiladi.
"""
from __future__ import annotations

import asyncio
import datetime as dt
import json
import logging
import time
from typing import TYPE_CHECKING

import pandas as pd

from . import app as A, data, scan
from .storage import Guest, Store

if TYPE_CHECKING:
    from telegram.ext import ContextTypes

log = logging.getLogger(__name__)
KEY = "proboy"
LOOK, VOL, CLOSE_BY = 20, 1.5, 0.98         # necha kunlik cho'qqi, hajm necha barobar, "yaqin" chegarasi
MIN_PRICE, MIN_TURNOVER = 5, 5_000_000      # arzon va savdosi kam aksiyalar chiqmaydi
MAX_DAYS = 7                                # oxirgi narxi bundan eski aksiya o'tkazib yuboriladi
NEAR_SHOWN = 15
# Kuzatuv ro'yxatida bo'lmasa ham tekshiriladiganlar
EXTRA = {"HBM": "Hudbay Minerals", "TGB": "Trekor Metals", "RBRK": "Rubrik", "CVLT": "Commvault Systems"}


def closed(h: pd.DataFrame, now: dt.datetime) -> pd.DataFrame:
    """Birja hali yopilmagan bo'lsa, bugungi chala kunni olib tashlaydi: uning hajmi to'liq emas."""
    n = now.astimezone(A.NEW_YORK)
    return h.iloc[:-1] if len(h) and h.index[-1].date() == n.date() and n.time() < scan.close_time(n.date()) else h


def check(t: str, h: pd.DataFrame, now: dt.datetime) -> dict | None:
    """Bitta aksiya: proboy, unga yaqin yoki None."""
    h = closed(h, now)
    if len(h) < LOOK + 2 or (now.astimezone(A.NEW_YORK).date() - h.index[-1].date()).days > MAX_DAYS:
        return None
    last, prev = h.iloc[-1], h.iloc[-LOOK - 1:-1]
    p, top, usual = float(last["Close"]), float(prev["High"].max()), float(prev["Volume"].mean())
    if not usual > 0 or p < MIN_PRICE or usual * p < MIN_TURNOVER or p < top * CLOSE_BY:
        return None
    vol, stop = float(last["Volume"]) / usual, float(h["Low"].tail(5).min())
    return {"t": t, "p": round(p, 2), "chg": round(p / float(h["Close"].iloc[-2]) - 1, 4), "top": round(top, 2), "stop": round(stop, 2),
            "vol": round(vol, 1), "over": round(p / top - 1, 4), "risk": round(1 - stop / p, 4), "turn": round(usual * p),
            "ok": p > top and vol >= VOL, "day": h.index[-1].date().isoformat()}


def find(hist: dict[str, pd.DataFrame], now: dt.datetime) -> list[dict]:
    """Proboylar oldinda, har guruhda savdosi kattasi birinchi."""
    rows = [x for t, h in hist.items() if (x := check(t, h, now))]
    return sorted(rows, key=lambda x: (not x["ok"], -x["turn"]))


async def update(s: Store, hist: dict[str, pd.DataFrame]) -> None:
    """Skaner olgan narxlardan hisoblaydi. Xatosi asosiy skanerni to'xtatmaydi."""
    try:
        more = [t for t in EXTRA if t not in hist]
        if more:
            hist = hist | await asyncio.wait_for(asyncio.to_thread(data.histories, more), 60)
        if not hist:
            return
        rows = await asyncio.to_thread(find, hist, dt.datetime.now(dt.timezone.utc))
        s.set(KEY, json.dumps({"at": time.time(), "rows": rows}))
    except Exception:
        log.exception("proboy hisoblanmadi")


async def first(ctx: ContextTypes.DEFAULT_TYPE) -> None:
    """Yangilanishdan keyin bir marta, 18:00 ni kutmasdan. Yahoo javob bermasa, 10 daqiqadan keyin qayta urinadi."""
    bd = ctx.bot_data
    s = bd["store"]
    if s.get(KEY) or not s.get("owner") or bd["scan_lock"].locked() or bd.get("filling"):
        return
    await update(s, await A.prices(bd, s.watchlist()))


def view(s: Store) -> dict:
    """Ilova uchun. Mehmonga egasining shaxsiy ro'yxatidagi aksiyalar ko'rinmaydi."""
    rows = json.loads(s.get(KEY) or "{}").get("rows", [])
    if isinstance(s, Guest):
        seen = {r["ticker"] for r in s.run(s.scope)} | set(EXTRA)
        rows = [x for x in rows if x["t"] in seen]
    names = {r["ticker"]: r["name"] for r in s.run("SELECT ticker, json_extract(body,'$.name') AS name FROM companies")} if rows else {}
    rows = [x | {"n": names.get(x["t"]) or EXTRA.get(x["t"], "")} for x in rows]
    return {"on": [x for x in rows if x["ok"]], "near": [x for x in rows if not x["ok"]][:NEAR_SHOWN], "day": max((x["day"] for x in rows), default="")}
