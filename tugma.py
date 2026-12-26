"""Yozish joyi ostidagi doimiy tugmalar, portfel hajmini tanlash, demo savdo va taqvim."""
from __future__ import annotations

import asyncio
import datetime as dt
import json
import time
from html import escape as esc

from telegram import InlineKeyboardButton as Btn, InlineKeyboardMarkup as Kb, KeyboardButton, ReplyKeyboardMarkup, Update
from telegram.error import BadRequest

from . import app as A, data, news, qoshimcha as Q, scan
from .report import usd
from .storage import Store
from .til import LANGS, tr

MENU = [["🤖 TrendIQ AI: savol bering"], ["📡 Signallar"], ["📈 Tahlil", "🔍 Skaner"], ["⭐ Kuzatuv", "📓 Jurnal"], ["💼 Pozitsiyalar", "⚙️ Sozlama"],
        ["📊 Demo savdo", "📅 Taqvim"], ["📚 Darslik", "📰 Yangiliklar"], ["❓ Yordam", "📱 Ilova"]]
APP, CRYPTO = "📱 Ilova", "🪙 Kripto"      # egasida Ilova o'rnida Kripto turadi, mehmonda Ilova
REPORT = "🐞 Xato haqida yozish"        # faqat mehmonda
SIZES = (1_000, 10_000, 100_000)
SHARES = (3, 5, 10)
START = 10_000.0        # kapital kiritilmagan bo'lsa, demo hisob shu summadan boshlanadi
WAIT = 900              # so'ralgan javobni kutish vaqti, soniya


def keyboard(lang: str | None = None) -> ReplyKeyboardMarkup:
    rows = [*MENU, [REPORT]] if A.guest() else [[CRYPTO if b == APP else b for b in row] for row in MENU]
    return ReplyKeyboardMarkup([[KeyboardButton(tr(b, lang)) for b in row] for row in rows], resize_keyboard=True, is_persistent=True)


def pressed(text: str) -> str | None:
    """Tugma yozuvi (istalgan tilda) -> o'zbekcha nomi."""
    return next((b for row in [*MENU, [REPORT, CRYPTO]] for b in row for lang in LANGS if tr(b, lang) == text), None)


def expect(ctx: A.Ctx, what: str) -> None:
    ctx.user_data["wait"] = (what, time.monotonic())


async def on_text(update: Update, ctx: A.Ctx, text: str) -> bool:
    """Menyu tugmasi yoki bot so'ragan javob bo'lsa bajaradi."""
    b = pressed(text)
    what, at = ctx.user_data.pop("wait", None) or ("", 0.0)
    if b == CRYPTO and A.guest():
        await A.say(update, "Bu bo'lim faqat bot egasiga ochiq.")
        return True
    if b:
        ctx.args = []
        await ACTIONS[b](update, ctx)
        return True
    if not what or time.monotonic() - at > WAIT:
        return False
    if what == "ai":
        ctx.args = text.split()
        await A.ai_cmd(update, ctx)
    elif what == "tahlil":
        if len(text.split()) > 1 and not Q.company_in(A.store(ctx), text):
            return False
        await A.do_analysis(update, ctx, text)
    elif what == "kapital":
        ctx.args = [text.replace(" ", "")]
        await set_capital(update, ctx)
    elif what == "demo":
        await demo_pick(update, ctx, text)
    elif what == "xato":
        await A.send_fault(update, ctx, text)
    elif what == "kanal":
        if len(text.split()) > 1:
            return False
        ctx.args = [text]
        await A.kanal(update, ctx)
    return True


async def on_press(update: Update, ctx: A.Ctx, what: str) -> None:
    """m:... tugmalari."""
    act, _, x = what.partition(":")
    if act == "t":
        await A.do_analysis(update, ctx, x)
    elif act == "k":
        if x:
            ctx.args = [x]
            await set_capital(update, ctx)
        else:
            expect(ctx, "kapital")
            await A.say(update, "Portfelingiz hajmini dollarda yozing, masalan: 5000")
    elif act == "kapital":
        await ask_capital(update, ctx)
    elif act == "skan":
        await A.skaner(update, ctx)
    elif act in ("til", "eslatma"):
        await {"til": A.til, "eslatma": A.eslatma}[act](update, ctx)
    elif act == "kanal":
        ctx.args = [x] if x in ("avto", "tasdiq") else []
        await A.kanal(update, ctx)
    elif act in ("post", "ibkr", "poz"):
        await {"post": A.post, "ibkr": A.ibkr_cmd, "poz": A.pozitsiyalar}[act](update, ctx)
    elif act in ("tf", "nega", "keyin"):
        await {"tf": Q.frames, "nega": Q.why, "keyin": Q.after}[act](update, ctx, x)
    elif act in ("kansig", "xulosa", "kannat"):
        await {"kansig": Q.channel_signals, "xulosa": Q.review_switch, "kannat": Q.channel_results}[act](update, ctx)
    elif act == "hafta":
        await Q.weekly_now(update, ctx)
    elif act == "sig":
        ctx.args = []
        await A.signal(update, ctx)
    elif act == "taqvim":
        await calendar(update, ctx)
    elif act == "ruxsat":
        ctx.args = []
        await A.ruxsat(update, ctx)
    elif act == "forget":
        await A.forget(update, ctx, x)
    elif act == "demo":
        await demo(update, ctx)
    elif act == "buy":
        if x:
            await demo_pick(update, ctx, x)
        else:
            expect(ctx, "demo")
            await A.say(update, "Qaysi aksiyani olamiz? Ticker yozing, masalan: AAPL")
    elif act in ("xarid", "sot", "yangi"):
        try:        # ikki marta bosilganda bitim takrorlanmasin
            await update.callback_query.edit_message_reply_markup(None)
        except BadRequest:
            return
        await {"xarid": demo_buy, "sot": demo_sell, "yangi": demo_reset}[act](update, ctx, x)


# ---------- portfel hajmi ----------
async def ask_capital(update: Update, ctx: A.Ctx) -> None:
    risk = A.store(ctx).get("risk", "1")
    await A.say(update, "🎯 <b>Portfelingiz hajmi</b>\n\nNechta aksiya olish va risk shu raqamga qarab hisoblanadi "
                f"(bitta bitimda risk {risk}%).\nTaxminiy summani tanlang, keyin Sozlama orqali o'zgartirasiz.",
                reply_markup=Kb([[Btn(f"${x:,}".replace(",", " "), callback_data=f"m:k:{x}") for x in SIZES], [Btn(tr("✏️ Boshqa summa"), callback_data="m:k:")]]))


async def set_capital(update: Update, ctx: A.Ctx) -> None:
    ctx.args = [ctx.args[0], A.store(ctx).get("risk", "1")]
    await A.portfel(update, ctx)


# ---------- menyu bo'limlari ----------
async def ask_ai(update: Update, ctx: A.Ctx) -> None:
    expect(ctx, "ai")
    await A.say(update, "🤖 Savolingizni yozing. Masalan: P/E nima va qachon aldaydi?")


async def ask_ticker(update: Update, ctx: A.Ctx) -> None:
    s = A.store(ctx)
    expect(ctx, "tahlil")
    ts = list(dict.fromkeys([p["ticker"] for p in s.positions()] + [r["t"] for r in near(s)] + ["AAPL", "NVDA", "MSFT", "AMZN"]))[:8]
    await A.say(update, "📈 Ticker yoki kompaniya nomini yozing, yoki tanlang:",
                reply_markup=Kb([[Btn(t, callback_data=f"m:t:{t}") for t in ts[i:i + 4]] for i in range(0, len(ts), 4)]))


def near(s: Store) -> list[dict]:
    """Oxirgi skanerda kirishga yaqin chiqqanlar, kuchlisi oldin."""
    rows = [r for r in json.loads(s.get("web_rows", "{}")).get("rows", []) if r["armed"]]
    if A.guest():
        seen = {r["ticker"] for r in s.run(s.scope)}
        rows = [r for r in rows if r["t"] in seen]
    return sorted(rows, key=lambda r: (-r["green"], -(r["score"] or 0)))


async def last_scan(update: Update, ctx: A.Ctx) -> None:
    s = A.store(ctx)
    at = json.loads(s.get("web_rows", "{}")).get("at")
    if not at:
        await A.skaner(update, ctx)
        return
    top = near(s)[:10]
    L = [f"🔍 <b>Oxirgi skaner: {dt.datetime.fromtimestamp(at, A.TASHKENT):%d.%m %H:%M}</b>", Q.market_line(dt.datetime.now(A.NEW_YORK)), ""]
    L += [f"<b>{r['t']}</b> {usd(r['p'])} · kirish {usd(r['plan']['entry'])} · stop {usd(r['plan']['stop'])} · {r['green']}/7 yashil" for r in top if r["plan"]]
    if not top:
        L.append("Hozir mos kirish yo'q. Kutish ham qaror.")
    await A.say(update, "\n".join(L), reply_markup=Kb([
        *[[Btn(r["t"], callback_data=f"m:t:{r['t']}") for r in top[i:i + 5]] for i in range(0, len(top), 5)],
        [Btn(tr("🗓 Haftalik saralash"), callback_data="m:hafta:")],
        *([] if A.guest() else [[Btn(tr("🔄 Hozir tekshirish"), callback_data="m:skan:")]])]))


async def calendar(update: Update, ctx: A.Ctx) -> None:
    """Yaqin 8 kun: iqtisodiy ma'lumotlar, Fed va kuzatuvdagi kompaniyalar hisoboti."""
    now = dt.datetime.now(A.TASHKENT)
    day, bd = now.date(), ctx.bot_data
    at, events = bd.get("calendar") or (0.0, None)
    if events is None or time.monotonic() - at > 1200:
        events = await asyncio.to_thread(news.calendar, day, day + dt.timedelta(days=8))
        bd["calendar"] = (time.monotonic(), events)
    L = ["📅 <b>Taqvim (Toshkent vaqti)</b>", ""]
    if events is None:
        L.append("Iqtisodiy taqvim hozir olinmadi, birozdan keyin qayta bosing.")
    else:
        L += [news.event_line(e, day=True) for e in events if e.at > now][:15] or ["Muhim iqtisodiy ma'lumot yo'q."]
    fomc = next((d for d in news.FOMC if d >= day), None)
    if fomc:
        L.append(f"Keyingi Fed qarori: {fomc:%d.%m.%Y}, kechasi")
    s = A.store(ctx)
    watched = set(s.watchlist())
    own, end = {p["ticker"] for p in s.positions()}, (day + dt.timedelta(days=14)).isoformat()
    rep = sorted((c.earnings_date, t not in own, t, c.name) for t, (_, c) in s.companies().items()
                 if c.earnings_date and day.isoformat() <= c.earnings_date <= end and t in own | watched)
    if rep:
        L += ["", "<b>Kuzatuvdagi hisobotlar, 14 kun</b>"]
        L += [f"{d[8:]}.{d[5:7]} <b>{esc(t)}</b> {esc(n)}" for d, _, t, n in rep[:25]]
        if len(rep) > 25:
            L.append(f"va yana {len(rep) - 25} ta")
    shut = [d for d in (day + dt.timedelta(days=i) for i in range(8)) if d.weekday() < 5 and not scan.trading_day(d)]
    if shut:
        L += ["", "Birja yopiq kunlar: " + ", ".join(f"{d:%d.%m}" for d in shut)]
    await A.say(update, "\n".join(L))


# ---------- demo savdo: har akkauntniki alohida, haqiqiy pozitsiyalarga tegmaydi ----------
def demo_db(update: Update, ctx: A.Ctx) -> tuple[Store, str]:
    s, uid = A.store(ctx), str(update.effective_user.id)
    s.run("CREATE TABLE IF NOT EXISTS demo(id INTEGER PRIMARY KEY AUTOINCREMENT, uid TEXT NOT NULL, ticker TEXT NOT NULL, qty REAL NOT NULL, "
          "entry REAL NOT NULL, exit REAL)")
    if not s.run("SELECT 1 FROM demo WHERE uid=?", uid):       # bitim ochilguncha demo hisob kiritilgan kapitalga teng
        s.set(f"demo:{uid}", s.get("capital") or START)
    return s, uid


def demo_state(s: Store, uid: str) -> tuple[float, float, list, list]:
    """(boshlang'ich summa, bo'sh pul, ochiq bitimlar, yopilgan bitimlar)."""
    rows, start = s.run("SELECT * FROM demo WHERE uid=? ORDER BY id", uid), float(s.get(f"demo:{uid}"))
    live, done = [r for r in rows if r["exit"] is None], [r for r in rows if r["exit"] is not None]
    cash = start + sum(r["qty"] * (r["exit"] - r["entry"]) for r in done) - sum(r["qty"] * r["entry"] for r in live)
    return start, cash, live, done


async def last_price(t: str) -> float:
    try:
        return (await asyncio.to_thread(data.quotes, [t]))[t]
    except Exception as e:
        raise data.DataError(f"{t}: narx olinmadi") from e


async def demo(update: Update, ctx: A.Ctx) -> None:
    s, uid = demo_db(update, ctx)
    start, cash, live, done = demo_state(s, uid)
    price: dict[str, float] = {}
    if live:
        try:
            price = await asyncio.to_thread(data.quotes, sorted({r["ticker"] for r in live}))
        except Exception:
            A.log.warning("demo narxlari olinmadi")
    total = cash + sum(r["qty"] * price.get(r["ticker"], r["entry"]) for r in live)
    L = ["📊 <b>Demo savdo</b>", "O'yin puli bilan mashq, haqiqiy buyurtma berilmaydi.", "",
         f"Hisob: <b>{usd(total)}</b> ({total / start - 1:+.2%})", f"Bo'sh pul: {usd(cash)}"]
    for r in live:
        p = price.get(r["ticker"])
        L.append(f"<b>{r['ticker']}</b> {r['qty']:g} ta, {usd(r['entry'])}" + (f" → {usd(p)} ({p / r['entry'] - 1:+.1%})" if p else ", narx olinmadi"))
    if done:
        pnl = [r["qty"] * (r["exit"] - r["entry"]) for r in done]
        L += ["", f"Yopilgan: {len(done)} ta, foydali {sum(x > 0 for x in pnl) / len(pnl):.0%}, natija {sum(pnl):+,.2f} $"]
    sell = [Btn(tr("Sotish: {}").format(r["ticker"]), callback_data=f"m:sot:{r['id']}") for r in live[:20]]
    await A.say(update, "\n".join(L), reply_markup=Kb([
        [Btn(tr("➕ Sotib olish"), callback_data="m:buy:")], *[sell[i:i + 2] for i in range(0, len(sell), 2)],
        *([[Btn(tr("🔄 Qaytadan boshlash"), callback_data="m:yangi:")]] if live or done else [])]))


async def demo_pick(update: Update, ctx: A.Ctx, text: str) -> None:
    s, uid = demo_db(update, ctx)
    t = data.norm(text)
    p = await last_price(t)
    _, cash, live, _ = demo_state(s, uid)
    base = cash + sum(r["qty"] * r["entry"] for r in live)
    await A.say(update, f"<b>{esc(t)}</b>: {usd(p)}\nBo'sh pul: {usd(cash)}\nQancha olamiz? Dars qoidasi: bitta aksiya 10% dan oshmasin.",
                reply_markup=Kb([[Btn(f"{x}% (${base * x / 100:,.0f})", callback_data=f"m:xarid:{t}:{x}") for x in SHARES]]))


async def demo_buy(update: Update, ctx: A.Ctx, x: str) -> None:
    s, uid = demo_db(update, ctx)
    t, _, share = x.rpartition(":")
    p = await last_price(t)
    _, cash, live, _ = demo_state(s, uid)
    spend = (cash + sum(r["qty"] * r["entry"] for r in live)) * int(share) / 100
    if spend > cash or spend <= 0:
        await A.say(update, f"Demo hisobda bo'sh pul yetmaydi: {usd(cash)}. Avval biror aksiyani soting.")
        return
    q = round(spend / p, 4)
    s.run("INSERT INTO demo(uid,ticker,qty,entry) VALUES(?,?,?,?)", uid, t, q, p)
    await A.say(update, f"✅ Demo: {t} {q:g} ta, {usd(p)} dan olindi.")
    await demo(update, ctx)


async def demo_sell(update: Update, ctx: A.Ctx, x: str) -> None:
    s, uid = demo_db(update, ctx)
    r = next(iter(s.run("SELECT * FROM demo WHERE id=? AND uid=? AND exit IS NULL", int(x), uid)), None)
    if r:
        p = await last_price(r["ticker"])
        s.run("UPDATE demo SET exit=? WHERE id=? AND exit IS NULL", p, r["id"])
        await A.say(update, f"✅ Demo: {r['ticker']} {usd(p)} dan sotildi. Natija <b>{r['qty'] * (p - r['entry']):+,.2f} $</b>")
    await demo(update, ctx)


async def demo_reset(update: Update, ctx: A.Ctx, x: str) -> None:
    if x != "ha":
        await A.say(update, "Demo hisobdagi hamma bitim o'chadi. Haqiqiy pozitsiyalaringizga tegilmaydi.",
                    reply_markup=Kb([[Btn(tr("Ha, qaytadan"), callback_data="m:yangi:ha"), Btn(tr("Yo'q"), callback_data="m:demo:")]]))
        return
    s, uid = demo_db(update, ctx)
    s.run("DELETE FROM demo WHERE uid=?", uid)
    await demo(update, ctx)


ACTIONS = dict(zip((b for row in MENU for b in row),
                   (ask_ai, A.signal, ask_ticker, last_scan, A.royxat, A.jurnal, A.pozitsiyalar, A.sozlama, demo, calendar, A.dars, A.yangiliklar, A.yordam, A.ilova))) | {REPORT: A.xato, CRYPTO: A.kripto}
