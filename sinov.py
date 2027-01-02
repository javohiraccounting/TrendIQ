"""39-versiya: KIRISH signallarini sinash. Botning hamma KIRISH xabari narxi bilan yozib boriladi, natijasi haqiqiy narxlardan hisoblanadi.

Yozuvlar kanal signallari bilan bitta jadvalda (posted), kanali OWN: hisob-kitob ham bitta, qoshimcha.follow(). Kanal hisobotiga aralashmaydi.
"""
from __future__ import annotations

import asyncio
import datetime as dt
import time
from html import escape as esc

from telegram import Bot, InlineKeyboardButton as Btn, InlineKeyboardMarkup as Kb, Update
from telegram.error import TelegramError

from . import app as A, data, kunda, kunlik, qoshimcha as Q, scan, signallar
from .report import usd
from .storage import Store
from .til import tr

OWN = "own"
NEED = 30       # shuncha yakunlangan signalgacha foizlarga ishonib bo'lmaydi
# 2022-2026, 1307 aksiya, 5 yillik kunlik narx, qoida o'zgarmagan holda. Bir aksiyaning 10 kun ichidagi takrori bitta signal. Xarajat 0.2%
PAST = {"n": 348, "win": 36, "stop": 64, "avg": -0.03, "spy": -0.43, "year": 61}


def last_day(today: dt.date) -> dt.date:
    """Bugundan oldingi savdo kuni."""
    d = today - dt.timedelta(days=1)
    while not scan.trading_day(d):
        d -= dt.timedelta(days=1)
    return d


def sure(s: Store, conf: dict[str, dict], tickers: list[str], now: dt.datetime | None = None) -> dict[str, dict]:
    """Oxirgi yopilishda tasdiqlangan aksiya (kechki xabarda KIRISH bo'lgan) birja ochilganda KUTISH ga qaytmasin.
    Ochilishda bugungi hajm hali yo'q: bugungi sham bo'yicha tasdiq faqat kun oxirida ko'rinadi."""
    day, out = last_day((now or dt.datetime.now(A.NEW_YORK)).date()).isoformat(), dict(conf)
    for t in tickers:
        x = signallar.load(s, t)
        if x and x["day"] == day and x["st"] == signallar.ZONE and not (conf.get(t) or {}).get("ok"):
            out[t] = (conf.get(t) or {}) | {"ok": True, "items": x["conf"]["items"]}
    return out


def record(s: Store, hits: list[tuple[dict, float]], conf: dict[str, dict]) -> None:
    """KIRISH xabari ketgan paytdagi narx. Oldingi signali ochiq aksiya qayta yozilmaydi."""
    at, stamp = dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"), int(time.time() * 1000)
    for i, (r, p) in enumerate(hits):
        if (conf.get(r["ticker"]) or {}).get("ok") and r["stop"] < p < r["tp1"] and not s.run("SELECT 1 FROM posted WHERE ticker=? AND chan=? AND state=''", r["ticker"], OWN):
            s.run("INSERT INTO posted(chan,ticker,at,price,stop,tp1,msg,seen) VALUES(?,?,?,?,?,?,?,?)", OWN, r["ticker"], at, p, r["stop"], r["tp1"], stamp + i, at)


def rows(s: Store, chan: str = OWN) -> list[dict]:
    return [dict(r) | {"n": i} for i, r in enumerate(s.run("SELECT * FROM posted WHERE chan=? ORDER BY id", chan), 1)]


async def report(bot: Bot, s: Store) -> None:
    """Yakunlangan signal haqida egasiga bir marta xabar."""
    for r in rows(s) + rows(s, kunda.CHAN):
        if r["state"] and not r["told"]:
            try:
                await A.tell(bot, s, ("🧪 Sinovdagi kunlik signal\n" if r["chan"] == kunda.CHAN else "") + Q.outcome(r, r["n"]))
                s.run("UPDATE posted SET told=1 WHERE id=?", r["id"])
            except TelegramError as e:
                A.log.warning("sinov natijasi bormadi: %s", e)


def ready(s: Store) -> list[dict]:
    """Xabar chiqishi mumkin bo'lgan aksiyalar: rejasi tayyor, yashili yetarli."""
    return s.run(f"SELECT * FROM signals WHERE armed=1 AND green>=? AND ticker IN ({s.scope}) ORDER BY green DESC, rr DESC", int(s.get("least", str(scan.LEAST))))


def log_lines(head: str, got: list[dict], n: int = 10) -> list[str]:
    done, live = [r for r in got if r["state"]], [r for r in got if not r["state"]]
    L = [f"<b>{head}</b>"]
    if done:
        L += [*Q.tally(done), *(f"{'🟢' if r['r'] > 0 else '🔴'} #{r['n']} {r['ticker']} {r['r']:+.2f}R ({r['exit'] / r['price'] - 1:+.1%})" for r in done[-n:])]
    L += [f"⏳ #{r['n']} {r['ticker']}: kirish {usd(r['price'])}, stop {usd(r['stop'])}, TP1 {usd(r['tp1'])}" for r in live[-n:]]
    if len(live) > n:
        L.append(f"Yana {len(live) - n} ta ochiq signal bor")
    return L + ([f"Xulosa uchun kamida {NEED} ta yakunlangan signal kerak, hozir {len(done)} ta."] if len(done) < NEED else [])


def text(s: Store) -> str:
    plans = [signallar.load(s, r["ticker"]) for r in ready(s)]
    plans = [x for x in plans if x]
    pick = lambda st: [x["t"] for x in plans if x["st"] == st]  # noqa: E731
    go, wait, day = pick(signallar.ZONE), pick(signallar.CONF), max((x["day"] for x in plans), default="")
    L = ["🧪 <b>KIRISH signalini sinash</b>", ""]
    if plans:
        L += [f"Oxirgi hisob: {day[8:]}.{day[5:7]}.{day[:4]} yopilishi", f"Rejasi tayyor: {len(plans)} ta aksiya",
              f"Zonada, tasdiq kutilmoqda: {len(wait)} ta" + (f" ({', '.join(wait[:10])})" if wait else ""), f"Zonada va tasdiqlangan (KIRISH): {len(go)} ta" + (f" ({', '.join(go[:10])})" if go else "")]
    else:
        L.append("Rejasi tayyor aksiya yo'q. Skaner hali ishlamagan bo'lishi mumkin: /skaner")
    if not kunlik.on(s, "al_sig"):
        L.append("⚠️ Signal xabarlari o'chirilgan: Sozlamalarda yoqing.")
    L += ["", *log_lines(f"Yozib borilgan KIRISH signallari: {len(rows(s))} ta", rows(s)), "", *log_lines(f"Kunlik sinov signallari: {len(rows(s, kunda.CHAN))} ta", rows(s, kunda.CHAN))]
    q = kunda.PAST
    L += ["Qoida 2025-2026 narxlarida:", f"{q['n']} ta signal: {q['win']}% foyda bilan, {q['stop']}% stop bilan yopilgan", f"O'rtacha natija {q['avg']:+.2f}%, shu kunlardagi S&P 500 ga nisbatan {q['spy']:+.2f}%",
          "Farq hali tasodif bo'lishi mumkin: ustunligi isbotlanmagan."]
    p = PAST
    return "\n".join([*L, "", "<b>Asosiy KIRISH qoidasi eski narxlarda, 2022-2026</b>", f"{p['n']} ta signal: {p['win']}% foyda bilan, {p['stop']}% stop bilan yopilgan",
                      f"O'rtacha natija {p['avg']:+.2f}%, shu kunlardagi S&P 500 ga nisbatan {p['spy']:+.2f}%", f"2026-yilda {p['year']} ta KIRISH chiqardi, ya'ni oyiga taxminan 5 ta",
                      "Ustunligi isbotlanmagan: signalni foyda va'dasi bilan sotmang."])


async def sinov(update: Update, ctx: A.Ctx) -> None:
    await A.say(update, text(A.store(ctx)), reply_markup=Kb([[Btn(tr("🧪 Sinov xabarini yuborish"), callback_data="m:sinov:")], [Btn(tr("📆 Kunlik sinov signallari: yoqish/o'chirish"), callback_data="m:kundasw:")]]))


async def switch(update: Update, ctx: A.Ctx) -> None:
    s = A.store(ctx)
    s.set(kunda.SWITCH, int(not kunlik.on(s, kunda.SWITCH)))
    await A.say(update, "📆 Kunlik sinov signallari yoqildi: birja kunlari 18:00 da ko'pi bilan 2 ta." if kunlik.on(s, kunda.SWITCH) else "📆 Kunlik sinov signallari o'chirildi. Ochiq signallar natijasi baribir keladi.")


async def send_test(update: Update, ctx: A.Ctx) -> None:
    """Haqiqiy KIRISH xabari bilan bir xil yo'ldan o'tadi: matn, tugma, grafik. Kanal va mehmonlarga bormaydi, natijaga yozilmaydi."""
    s = A.store(ctx)
    found = ready(s)
    if not found:
        await A.say(update, "Rejasi tayyor aksiya yo'q. Skaner hali ishlamagan bo'lishi mumkin: /skaner")
        return
    r = dict(found[0])
    t, price = r["ticker"], r["entry"]
    conf = {t: {"ok": True, "items": [("Yashil qaytish shami", True), ("Xarid hajmi o'rtachadan 20% ko'p", True)]}}
    head = "🧪 <b>SINOV XABARI, SIGNAL EMAS</b>\nDarajalar haqiqiy, lekin narx va tasdiq sinov uchun to'qilgan. Haqiqiy KIRISH xabari shunday ko'rinadi:"
    await kunlik.tell(ctx.bot, s, head + "\n\n" + scan.alert([(r, price)], None, conf), lambda: kunlik.signal_kb(s, [t]))
    try:
        hist = await asyncio.to_thread(data.histories, [t])
    except Exception as e:
        A.log.warning("sinov grafigi: %s", e)
        hist = {}
    await kunlik.send_charts(ctx.bot, s, [(t, r, f"<b>{esc(t)}</b>: 🧪 SINOV, SIGNAL EMAS")], hist)
