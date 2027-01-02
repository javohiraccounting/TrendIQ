"""40-versiya: har birja kuni ko'pi bilan ikkita SINOVDAGI kirish signali. Natijasi sinov.py dagi kabi yozib boriladi.

Qoida (2018-2024 narxlarida tanlangan, 2025-2026 da tekshirilgan, ustunligi isbotlanmagan): uzoq trendi yuqoriga aksiya keskin tuzatish qilgan.
Kirish keyingi ochilishda, stop 3 ATR pastda, TP1 6 ATR yuqorida, muddat 60 savdo kuni. Asosiy KIRISH qoidasiga aloqasi yo'q, kanal va mehmonlarga chiqmaydi.
"""
from __future__ import annotations

import asyncio
import datetime as dt
import json
import time
from html import escape as esc

import pandas as pd
from telegram import Bot
from telegram.error import TelegramError

from . import app as A, data, gates, kunlik, proboy, scan, technical
from .report import usd
from .storage import Store

CHAN, KEY, SWITCH = "kunda", "kunda", "al_day"
TOP, STOP_ATR, TP_ATR, REST = 2, 3, 6, 14           # kuniga nechta; stop va TP masofasi; shu aksiyaga necha kalendar kuni qaytilmaydi
MIN_PRICE, MIN_TURNOVER = 5, 5_000_000
OPEN_FROM, OPEN_TO = dt.time(9, 33), dt.time(10, 30)        # ochilish narxi Yahoo'da bir necha daqiqada paydo bo'ladi; kechiksa, kirilmaydi
PAST = {"n": 846, "win": 44, "stop": 48, "avg": 2.73, "spy": 1.05}         # 2025-2026, tanlashda ishlatilmagan yillar


def check(t: str, h: pd.DataFrame, now: dt.datetime) -> dict | None:
    """Oxirgi yopilgan kun qoidaga to'g'ri kelsa, signal. mom: tuzatishdan oldingi 6 oylik o'sish, saralash shu bo'yicha."""
    h = proboy.closed(h, now)
    if len(h) < 201 or (now.astimezone(A.NEW_YORK).date() - h.index[-1].date()).days > proboy.MAX_DAYS:
        return None
    c, p = h["Close"], float(h["Close"].iloc[-1])
    usual, atr = float(h["Volume"].iloc[-21:-1].mean()), float(technical.atr(h).iloc[-1])
    long, mid = float(c.tail(200).mean()), float(c.tail(50).mean())
    if not (p > MIN_PRICE and usual * p > MIN_TURNOVER and 0.008 < atr / p < 0.12 and p > long and mid > long):
        return None
    u = c.diff()
    up, down = (float(x.ewm(alpha=0.5, adjust=False).mean().iloc[-1]) for x in (u.clip(lower=0), -u.clip(upper=0)))
    rsi2, mom, week = 100 * up / (up + down) if up + down else 50.0, float(c.iloc[-22] / c.iloc[-148] - 1), p / float(c.iloc[-6]) - 1
    if not (week < -0.10 or mom > 0.30 and rsi2 < 10):
        return None
    return {"t": t, "p": round(p, 4), "atr": atr, "mom": round(mom, 4), "week": round(week, 4), "day": h.index[-1].date().isoformat()}


def busy(s: Store, now: dt.datetime) -> set[str]:
    """Signali hali ochiq yoki yaqinda chiqqan aksiyalar."""
    since = (now - dt.timedelta(days=REST)).isoformat()
    return {r["ticker"] for r in s.run("SELECT ticker FROM posted WHERE chan=? AND (state='' OR at>=?)", CHAN, since)}


def find(hist: dict[str, pd.DataFrame], skip: set[str], now: dt.datetime) -> list[dict]:
    rows = [x for t, h in hist.items() if t not in skip and (x := check(t, h, now))]
    return sorted(rows, key=lambda x: -x["mom"])[:TOP]


def evening(rows: list[dict], names: dict[str, str]) -> str:
    L = [f"🧪 <b>Bugungi sinov signallari: {len(rows)} ta</b>", "Qoida: trendi yuqoriga aksiya keskin tushgan. Birja ochilgach aniq narxi bilan alohida xabar beraman."]
    for x in rows:
        L += ["", f"<b>{x['t']}</b> {usd(x['p'])} · {esc(names.get(x['t'], ''))}", f"5 kunda {x['week']:+.1%} · undan oldingi 6 oyda {x['mom']:+.0%}",
              f"Taxminan: stop {usd(x['p'] - STOP_ATR * x['atr'])}, TP1 {usd(x['p'] + TP_ATR * x['atr'])}"]
    return "\n".join([*L, "", "<i>Qoida sinovda, ustunligi isbotlanmagan. Natijalari: /sinov</i>"])


async def pick(bot: Bot, s: Store, found: list, hist: dict, today: dt.date) -> None:
    """Kechki skanerdan keyin kuniga bir marta. Xatosi asosiy skanerni to'xtatmaydi."""
    try:
        if not kunlik.on(s, SWITCH) or not scan.trading_day(today) or json.loads(s.get(KEY, "{}")).get("for") == str(today):
            return
        now = dt.datetime.now(dt.timezone.utc)
        good = {a.company.ticker: a.company.name for a, _ in found if a.gate("health").status != gates.BAD and not scan.pinned(a.company)}
        rows = await asyncio.to_thread(find, {t: h for t, h in hist.items() if t in good}, busy(s, now), now)
        s.set(KEY, json.dumps({"for": str(today), "rows": rows}))
        if rows:
            await A.tell(bot, s, evening(rows, good), kb=lambda lang: kunlik.in_lang(lang, lambda: kunlik.signal_kb(s, [x["t"] for x in rows])))
    except Exception:
        A.log.exception("kunlik sinov signali")


async def at_open(bot: Bot, s: Store) -> None:
    """Birja ochilgach: haqiqiy narx, stop va TP1. Shu narx yoziladi, natija ham shundan hisoblanadi."""
    now, d = dt.datetime.now(A.NEW_YORK), json.loads(s.get(KEY, "{}"))
    if d.get("for") != str(now.date()) or not d["rows"] or not OPEN_FROM <= now.time() <= OPEN_TO:
        return
    try:
        prices = await asyncio.to_thread(data.quotes, [x["t"] for x in d["rows"]])
    except Exception as e:
        A.log.warning("kunlik sinov narxi: %s", e)
        return
    at, stamp, L, left = now.astimezone(dt.timezone.utc).isoformat(timespec="seconds"), int(time.time() * 1000), [], []
    for i, x in enumerate(d["rows"]):
        p = prices.get(x["t"])
        if p is None:
            left.append(x)
            continue
        stop, tp = p - STOP_ATR * x["atr"], p + TP_ATR * x["atr"]
        if stop <= 0:
            continue
        s.run("INSERT INTO posted(chan,ticker,at,price,stop,tp1,msg,seen) VALUES(?,?,?,?,?,?,?,?)", CHAN, x["t"], at, p, stop, tp, stamp + i, at)
        L += ["", f"<b>{x['t']}</b> kirish {usd(p)}", f"Stop: {usd(stop)} ({stop / p - 1:+.1%}) · TP1: {usd(tp)} ({tp / p - 1:+.1%})", f"Nechta olish: <code>/hajm {x['t']} {p:.2f} {stop:.2f}</code>"]
    s.set(KEY, json.dumps(d | {"rows": left}))
    if L:
        try:
            await A.tell(bot, s, "\n".join(["🟢 <b>KIRISH</b> · 🧪 <b>sinovdagi signal</b>", *L, "", "Muddati 60 savdo kuni. Stop, TP1 yoki muddat tugasa, natijasini yozaman.", "<i>Ustunligi isbotlanmagan, moliyaviy maslahat emas.</i>"]))
        except TelegramError as e:
            A.log.warning("kunlik sinov xabari: %s", e)
