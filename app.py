"""Telegram bot: buyruqlar va kuzatuv vazifalari."""
from __future__ import annotations

import asyncio
import datetime as dt
import io
import json
import logging
import os
import secrets
import sys
import time
from html import escape as esc
from pathlib import Path
from zoneinfo import ZoneInfo

from dotenv import load_dotenv
from telegram import Bot, BotCommand, InlineKeyboardButton as Btn, InlineKeyboardMarkup as Kb, Update
from telegram.constants import ChatAction, ParseMode
from telegram.error import InvalidToken, NetworkError, TelegramError
from telegram.ext import (Application, ApplicationBuilder, ApplicationHandlerStop, CallbackQueryHandler, CommandHandler,
                          ContextTypes, MessageHandler, TypeHandler, filters)
from telegram.request import BaseRequest

if not __package__:     # "python app.py" deb, fayllar papkasiz yuklangan holda ishga tushirilsa ham ishlasin
    import types
    sys.modules["bot"] = types.ModuleType("bot")
    sys.modules["bot"].__path__ = [str(Path(__file__).resolve().parent)]
    from bot.app import main
    main()
    sys.exit()

from . import ai, calc, charts, data, gates, report, scan
from .lessons import LESSONS
from .model import Company
from .report import usd
from .storage import Store, position_size

log = logging.getLogger("bot")
HERE = Path(__file__).resolve().parent
ROOT = HERE if (HERE / "requirements.txt").exists() else HERE.parent
# Serverda disk har yangilanishda tozalanadi: saqlanadigan narsa ulangan volume'da turadi
DATA_DIR = Path(os.getenv("DATA_DIR") or os.getenv("RAILWAY_VOLUME_MOUNT_PATH") or ROOT)
TASHKENT, NEW_YORK = ZoneInfo("Asia/Tashkent"), ZoneInfo("America/New_York")
Ctx = ContextTypes.DEFAULT_TYPE

COMMANDS = [
    ("tahlil", "Aksiyaning to'liq tahlili"), ("qiymat", "O'z farazingiz bilan DCF"),
    ("hisobot", "AI: 3000+ so'zli hisobot"), ("ai", "AI ga savol"),
    ("royxat", "Kuzatuv ro'yxati"), ("qosh", "Ro'yxatga qo'shish"), ("ochir", "Ro'yxatdan o'chirish"),
    ("skaner", "Ikkala ro'yxatni hozir tekshirish"), ("kuch", "Kirish xabari uchun kuch chegarasi"), ("ogoh", "Narx ogohlantirishlari"),
    ("pozitsiyalar", "Ochiq pozitsiyalar"), ("pozitsiya", "Pozitsiya qo'shish"), ("yop", "Pozitsiyani yopish"),
    ("jurnal", "Bitimlar statistikasi"), ("portfel", "Kapital va riskni sozlash"), ("hajm", "Nechta aksiya olish"),
    ("zakot", "Zakot hisobi (2.5%)"), ("dars", "1 daqiqalik dars"), ("eslatma", "Kunlik skanerni yoqish yoki o'chirish"),
    ("ruxsat", "Boshqa akkauntimga ruxsat berish"), ("sozlama", "Joriy sozlamalar"), ("yordam", "Barcha buyruqlar"),
]

HELP = """<b>Tahlil</b>
/tahlil TEVA: 7 darvoza, ball, qiymat, kirish/stop/TP
/qiymat TEVA 8 9 2200: o'sish 8%, WACC 9%, FCF $2200 mln (oxirgi ikkitasi ixtiyoriy)
/hisobot TEVA: AI bilan 3000+ so'zli tahlil (Gemini kaliti kerak)
/ai savolingiz

<b>Ro'yxatlar va skaner</b>
/qosh 1 TEVA AMZN: birinchi ro'yxatga
/qosh 2 NVDA LLY: ikkinchi ro'yxatga
/ochir 2 NVDA · /royxat
/skaner: hozir tekshirish (har ish kuni 18:00 da o'zi ishlaydi)
/kuch 5: faqat kamida 5 ta darvozasi yashillar bo'yicha kirish xabari

<b>Ogohlantirish</b>
/ogoh TEVA 39.4: narx shu darajaga yetganda xabar
/ogoh: ro'yxat · /ogoh ochir 3

<b>Pozitsiyalar</b>
/pozitsiya TEVA 10 39.4 37.8 41.1: soni, kirish, stop, TP
/pozitsiyalar · /yop TEVA 41 5 (narx, soni) · /jurnal

<b>Risk</b>
/portfel 5000 1: kapital $5000, bitta bitimda 1% risk
/hajm TEVA 39.4 37.8: nechta aksiya olish mumkin

<b>Boshqa</b>
/zakot 5000 · /dars · /eslatma · /sozlama
/ruxsat: boshqa akkauntingizga ruxsat berish

Ticker yozsangiz ham tahlil qilaman. Bot buyurtma bermaydi, bitimni IBKR'da o'zingiz qilasiz."""


def number(s: str) -> float:
    v = float(s.replace("$", "").replace("%", "").replace(" ", "").replace(",", "."))
    if not 0 < v < 1e12:
        raise ValueError(s)
    return v


def store(ctx: Ctx) -> Store:
    return ctx.bot_data["store"]


async def say(update: Update, text: str, **kw) -> None:
    for part in split(text):
        await update.effective_message.reply_text(part, parse_mode=ParseMode.HTML, disable_web_page_preview=True, **kw)


def split(text: str, n: int = 4000) -> list[str]:
    """Telegram chegarasi 4096 belgi: qatorlar bo'yicha bo'ladi."""
    out, cur = [], ""
    for line in text.split("\n"):
        while len(line) > n:
            out += [cur] if cur else []
            cur, line = "", (out.append(line[:n]) or line[n:])
        if len(cur) + len(line) + 1 > n:
            out.append(cur)
            cur = line
        else:
            cur = f"{cur}\n{line}" if cur else line
    return out + [cur] if cur else out


async def analyse(ticker: str) -> gates.Analysis:
    return gates.analyse(await asyncio.to_thread(data.fetch, ticker))


# ---------- kirish nazorati ----------
def members(s: Store) -> dict[str, str]:
    """Egasi ruxsat bergan qo'shimcha akkauntlar: {id: ism}."""
    return json.loads(s.get("members", "{}"))


def invited(s: Store, text: str) -> bool:
    """Bir martalik, 1 soatlik havola. 5 marta xato kiritilsa, bekor bo'ladi."""
    code, _, until = s.get("invite").partition(" ")
    if not code or not text.startswith("/start ") or time.time() > float(until):
        return False
    ok = secrets.compare_digest(text[7:].strip().encode(), code.encode())
    wrong = int(s.get("invite_wrong", "0")) + 1
    s.set("invite_wrong", 0 if ok else wrong)
    if ok or wrong >= 5:
        s.set("invite", "")
    return ok


async def guard(update: Update, ctx: Ctx) -> None:
    """Faqat egasi va u ruxsat bergan akkauntlar. Birinchi bog'lanish oynada chiqqan kod bilan."""
    user, s = update.effective_user, store(ctx)
    if user is None:
        raise ApplicationHandlerStop
    owner, uid = s.get("owner"), str(user.id)
    if owner and (uid == owner or uid in members(s)):
        return
    text = (update.message.text or "").strip() if update.message else ""
    if not owner and secrets.compare_digest(text.encode(), f"/start {ctx.bot_data['code']}".encode()):
        s.set("owner", uid)
        return
    if owner and invited(s, text):
        s.set("members", json.dumps(members(s) | {uid: user.full_name}))
        await ctx.bot.send_message(owner, f"✅ {user.full_name} botga qo'shildi. Ro'yxat va o'chirish: /ruxsat")
        return
    if not owner and text.startswith("/start "):
        ctx.bot_data["wrong"] += 1
        if ctx.bot_data["wrong"] % 5 == 0:      # kodni terib topishga yo'l qo'ymaydi
            ctx.bot_data["code"] = new_code()
            print("Noto'g'ri kod ko'p kiritildi, yangi kod:  /start " + ctx.bot_data["code"], flush=True)
    if update.message and update.message.chat.type == "private":
        await update.message.reply_text(
            "Bot ishlayapti, lekin bu akkauntga ruxsat berilmagan. Botga ulangan birinchi akkauntdan /ruxsat yuboring va "
            "chiqqan havolani shu akkauntda oching." if owner else
            "Bu shaxsiy bot. Ishga tushgan oynadagi (serverda: Deploy Logs) 6 xonali raqamni yuboring, masalan: /start 123456")
    raise ApplicationHandlerStop


async def tell(bot: Bot, s: Store, text: str) -> None:
    """Xabarni hamma ruxsatli akkauntlarga yuboradi. Biri botni bloklagan bo'lsa, qolganlariga baribir boradi."""
    sent, last = 0, None
    for uid in [s.get("owner"), *members(s)]:
        try:
            for part in split(text):
                await bot.send_message(uid, part, parse_mode=ParseMode.HTML, disable_web_page_preview=True)
            sent += 1
        except TelegramError as e:
            log.warning("xabar bormadi: %s", e)
            last = e
    if not sent and last:
        raise last


async def ruxsat(update: Update, ctx: Ctx) -> None:
    """Boshqa akkauntga ruxsat berish yoki uni olib tashlash. Faqat egasi."""
    s = store(ctx)
    if str(update.effective_user.id) != s.get("owner"):
        await say(update, "Ruxsatni faqat botga birinchi ulangan akkaunt beradi.")
        return
    m = members(s)
    if len(ctx.args) == 2 and ctx.args[0].lower() == "ochir":
        gone = m.pop(ctx.args[1], None)
        s.set("members", json.dumps(m))
        await say(update, f"{esc(gone)} endi botdan foydalana olmaydi." if gone else "Bunday akkaunt yo'q. Ro'yxat: /ruxsat")
        return
    code = secrets.token_urlsafe(12)
    s.set("invite", f"{code} {time.time() + 3600:.0f}")
    s.set("invite_wrong", 0)
    await say(update, f"Boshqa akkauntingizda shu havolani ochib, START bosing:\nhttps://t.me/{ctx.bot.username}?start={code}\n\n"
              f"Havola ochilmasa, o'sha akkauntdan botga shuni yuboring:\n<code>/start {code}</code>\n\n"
              "Havola 1 soat ishlaydi va bitta akkauntga yaraydi. Uni ochgan odam ro'yxat va pozitsiyalaringizni ko'radi, "
              "shuning uchun boshqaga bermang."
              + ("\n\n<b>Ruxsati bor akkauntlar</b>\n" + "\n".join(f"{esc(n)}: o'chirish <code>/ruxsat ochir {i}</code>" for i, n in m.items()) if m else ""))


async def errors(update: object, ctx: Ctx) -> None:
    e = ctx.error
    msg = str(e) if isinstance(e, (data.DataError, ai.AIError)) else "Kutilmagan xato, tafsiloti jurnalda (bot.log yoki Deploy Logs)."
    if not isinstance(e, (data.DataError, ai.AIError)):
        log.error("xato", exc_info=e)
    if isinstance(update, Update) and update.effective_message:
        await update.effective_message.reply_text(msg)


def usage(example: str):
    """Noto'g'ri argument bo'lsa, misol ko'rsatadi."""
    def deco(fn):
        async def wrapped(update: Update, ctx: Ctx) -> None:
            try:
                await fn(update, ctx)
            except (IndexError, ValueError):
                await say(update, f"Bunday yozing: <code>{esc(example)}</code>")
        return wrapped
    return deco


# ---------- tahlil ----------
def buttons(t: str) -> Kb:
    b = [Btn(v, callback_data=f"g:{k}:{t}") for k, v in report.GATE_BTN.items()]
    return Kb([b[0:3], b[3:5], b[5:7], [Btn("➕ Ro'yxatga", callback_data=f"w:{t}"), Btn("📄 AI hisobot", callback_data=f"r:{t}")]])


async def do_analysis(update: Update, ctx: Ctx, ticker: str) -> None:
    m = update.effective_message
    await ctx.bot.send_chat_action(m.chat_id, ChatAction.TYPING)
    a = await analyse(ticker)
    png = await asyncio.to_thread(charts.render, a)
    if png:
        await m.reply_photo(png)
    await say(update, report.summary(a), reply_markup=buttons(a.company.ticker))


@usage("/tahlil TEVA")
async def tahlil(update: Update, ctx: Ctx) -> None:
    await do_analysis(update, ctx, ctx.args[0])


async def plain(update: Update, ctx: Ctx) -> None:
    text = update.message.text.strip()
    if len(text.split()) == 1 and len(text) <= 9:
        await do_analysis(update, ctx, text)
    else:
        await say(update, "Ticker yozing (masalan TEVA) yoki savolni /ai bilan bering. Buyruqlar: /yordam")


@usage("/qiymat TEVA 8 9 2200")
async def qiymat(update: Update, ctx: Ctx) -> None:
    c = await asyncio.to_thread(data.fetch, ctx.args[0])
    g = float(ctx.args[1].replace(",", ".")) / 100
    r = number(ctx.args[2]) / 100 if len(ctx.args) > 2 else None
    f = number(ctx.args[3]) * 1e6 if len(ctx.args) > 3 else None
    if not -0.3 <= g <= 0.5 or (r is not None and not 0.05 <= r <= 0.25):
        raise ValueError
    d = calc.dcf(c, g, r, f)
    if not d:
        await say(update, f"{c.ticker}: DCF qo'llab bo'lmaydi (FCF manfiy yoki moliya kompaniyasi).")
        return
    mos = f"{(d['base'] - c.price) / d['base']:.0%}" if d["base"] > 0 else "yo'q (qarz qiymatdan katta)"
    await say(update, f"<b>{c.ticker} DCF</b>\nFCF {report.big(d['fcf0'])}, o'sish {d['g']:.1%}, WACC {d['wacc']:.1%}, abadiy 2.5%\n\n"
              f"Yomon (-5 p.p.): {usd(d['bear'])}\nO'rta: <b>{usd(d['base'])}</b>\nYaxshi (+5 p.p.): {usd(d['bull'])}\n\n"
              f"Narx {usd(c.price)}, xavfsizlik chegarasi {mos}")


async def send_report(update: Update, ctx: Ctx, ticker: str) -> None:
    a = await analyse(ticker)
    t, today = a.company.ticker, dt.date.today().isoformat()
    await say(update, f"{t}: hisobot yozilyapti, bir necha daqiqa kuting.")
    text, searched = await ai.report(t, today, report.facts(a))
    note = "" if searched else " Bepul kalitda Google qidiruvi yo'q, manbalar Yahoo'dan olindi."
    await update.effective_message.reply_document(io.BytesIO(text.encode()), filename=f"{t}_{today}.md",
                                                  caption=f"{t}: to'liq tahlil, {len(text.split())} so'z.{note} AI xato qilishi mumkin, "
                                                          "muhim raqamni manbadan tekshiring.")


@usage("/hisobot TEVA")
async def hisobot(update: Update, ctx: Ctx) -> None:
    await send_report(update, ctx, ctx.args[0])


@usage("/ai TEVA qarzini qanday kamaytiryapti?")
async def ai_cmd(update: Update, ctx: Ctx) -> None:
    if not ctx.args:
        raise ValueError
    await ctx.bot.send_chat_action(update.effective_chat.id, ChatAction.TYPING)
    ans = await ai.ask(" ".join(ctx.args))
    await say(update, esc(ans))


async def on_button(update: Update, ctx: Ctx) -> None:
    q = update.callback_query
    await q.answer()
    kind, _, rest = q.data.partition(":")
    if kind == "g":
        key, _, t = rest.partition(":")
        a = await analyse(t)
        await say(update, report.gate_text(a, a.gate(key)))
    elif kind == "w":
        store(ctx).watch(1, rest)
        await say(update, f"{rest} ro'yxatga qo'shildi. /royxat")
    elif kind == "r":
        await send_report(update, ctx, rest)


# ---------- ro'yxat va skaner ----------
def pick_list(args: list[str]) -> tuple[int, list[str]]:
    """Birinchi so'z 1 yoki 2 bo'lsa, ro'yxat raqami."""
    words = " ".join(args).replace(",", " ").split()
    if words and words[0] in ("1", "2"):
        return int(words[0]), words[1:]
    return 1, words


@usage("/qosh 2 TEVA AMZN NVDA")
async def qosh(update: Update, ctx: Ctx) -> None:
    n, words = pick_list(ctx.args)
    if not words:
        raise ValueError
    bad = []
    for w in words:
        try:
            store(ctx).watch(n, data.norm(w))
        except data.DataError:
            bad.append(w)
    if bad:
        await say(update, "Ticker emas, o'tkazib yuborildi: " + esc(", ".join(bad)))
    await royxat(update, ctx)


@usage("/ochir 2 TEVA")
async def ochir(update: Update, ctx: Ctx) -> None:
    n, words = pick_list(ctx.args)
    if not words:
        raise ValueError
    for w in words:
        store(ctx).run("DELETE FROM lists WHERE list=? AND ticker=?", n, data.norm(w))
    await royxat(update, ctx)


async def royxat(update: Update, ctx: Ctx) -> None:
    s, L = store(ctx), []
    for n in scan.LISTS:
        w = s.watchlist(n)
        L.append(f"<b>{n}-ro'yxat ({len(w)})</b>\n" + (", ".join(w) or f"bo'sh, qo'shish: <code>/qosh {n} TEVA AMZN</code>"))
    await say(update, "\n\n".join(L) + "\n\nSkaner har ish kuni 18:00 da o'zi ishlaydi. Hozir tekshirish: /skaner")


async def refresh(bd: dict, tickers: list[str], day: str) -> None:
    """Moliyaviy ma'lumotni bittalab yangilaydi. Yahoo cheklasa, kutadi; to'liq kelmasa, eskisi qoladi."""
    s, slow = bd["store"], 0
    for t in tickers:
        try:
            c = await asyncio.to_thread(lambda t=t: data.fetch(t, peers=False, history=False))
        except data.NotStock:
            c = Company(ticker=t, name=t, source=scan.FUND)
        except Exception as e:              # bitta ticker qolganlarini to'xtatmasin
            log.warning("yangilash %s: %s", t, e)
            c = None
        if c and scan.complete(c):
            s.save_company(c, day)
            slow = 0
        else:
            slow += 1
            if slow >= 5:                   # cheklov uzoq davom etyapti, ertaga davom etadi
                return
            await asyncio.sleep(30 * bd["pause"])
        await asyncio.sleep(bd["pause"])


async def run_scan(bot: Bot, bd: dict) -> None:
    """Ro'yxatlardagi hamma aksiyani bugungi narx bilan tekshiradi, rejalarni saqlaydi va xabar yuboradi."""
    s, lock = bd["store"], bd["scan_lock"]
    if lock.locked():
        await tell(bot, s, "Skaner allaqachon ishlayapti, natijasini kuting.")
        return
    async with lock:
        now, tickers = dt.datetime.now(TASHKENT), s.watchlist()
        today = now.date()
        await refresh(bd, [t for t in tickers if t not in s.companies()], today.isoformat())
        hist = await asyncio.to_thread(data.histories, tickers)
        saved = s.companies()
        done, failed = await asyncio.to_thread(scan.examine, saved, hist, tickers, today)
        found = [(a, s.save_signal(a.company.ticker, scan.entry_state(a), a.tech and a.tech["plan"], scan.green(a),
                                   scan.armed(a), scan.note(a, today))) for a in done]
        bd["seen"].clear()
        await tell(bot, s, scan.digest(found, failed, today, int(s.get("least", str(scan.LEAST)))))
        if found and now.hour >= 18:        # ertalabki qo'lda tekshiruv kechki skanerni bekor qilmasin
            s.set("scanned", today.isoformat())
        await refresh(bd, scan.stale(saved, tickers, today), today.isoformat())     # ertangi skaner uchun


@usage("/kuch 5")
async def kuch(update: Update, ctx: Ctx) -> None:
    n = int(ctx.args[0])
    if not 1 <= n <= 7:
        raise ValueError
    store(ctx).set("least", n)
    await say(update, f"Endi kamida {n} ta darvozasi yashil aksiyalar bo'yicha kirish xabari beraman.")


async def skaner(update: Update, ctx: Ctx) -> None:
    w = store(ctx).watchlist()
    if not w:
        await royxat(update, ctx)
        return
    await say(update, f"{len(w)} ta aksiya tekshirilyapti, odatda 1-3 daqiqa ketadi. Yangi qo'shilganlariga uzoqroq.")
    await run_scan(ctx.bot, ctx.bot_data)


# ---------- ogohlantirish ----------
@usage("/ogoh TEVA 39.4")
async def ogoh(update: Update, ctx: Ctx) -> None:
    s, a = store(ctx), ctx.args
    if a and a[0].lower() == "ochir":
        s.run("DELETE FROM alerts WHERE id=?", int(a[1]))
    elif a:
        t, level = data.norm(a[0]), number(a[1])
        now = await asyncio.to_thread(data.quote, t)
        s.run("INSERT INTO alerts(ticker,level,up,note) VALUES(?,?,?,?)", t, level, int(level > now), " ".join(a[2:]))
        await say(update, f"Qo'yildi: {t} {usd(level)} ga {'ko‘tarilsa' if level > now else 'tushsa'} xabar beraman (hozir {usd(now)}).")
        return
    rows = s.run("SELECT * FROM alerts ORDER BY ticker, level")
    await say(update, "<b>Ogohlantirishlar</b>\n" + "\n".join(
        f"#{r['id']} {r['ticker']} {'↑' if r['up'] else '↓'} {usd(r['level'])} {esc(r['note'])}" for r in rows)
        + "\n\nO'chirish: <code>/ogoh ochir 3</code>" if rows else "Ogohlantirish yo'q. Misol: <code>/ogoh TEVA 39.4</code>")


def market_open(now: dt.datetime) -> bool:
    n = now.astimezone(NEW_YORK)
    return scan.trading_day(n.date()) and dt.time(9, 30) <= n.time() <= dt.time(16, 5)


async def watch_prices(ctx: Ctx) -> None:
    """Har 3 daqiqada: skaner rejalari, ogohlantirishlar hamda pozitsiyalarning stop va TP darajalari."""
    s, owner = store(ctx), store(ctx).get("owner")
    if not owner or not market_open(dt.datetime.now(dt.timezone.utc)):
        return
    alerts, pos = s.run("SELECT * FROM alerts"), s.positions()
    watched = set(s.watchlist())
    plans = [dict(r) for r in s.run("SELECT * FROM signals WHERE armed=1 AND told=0 AND green>=?", int(s.get("least", str(scan.LEAST))))
             if r["ticker"] in watched]
    seen = ctx.bot_data["seen"]
    need = ({r["ticker"] for r in alerts} | {p["ticker"] for p in pos if p["stop"] or p["tp"]}
            | set(scan.due(plans, seen, time.monotonic())))
    if not need:
        return
    prices = await asyncio.to_thread(data.quotes, sorted(need))
    seen.update({t: (time.monotonic(), p) for t, p in prices.items()})
    hits = [(r, prices[r["ticker"]]) for r in plans
            if r["ticker"] in prices and scan.in_zone(prices[r["ticker"]], r["entry"], r["stop"])]
    if hits:
        await tell(ctx.bot, s, scan.alert(hits))
        for r, _ in hits:
            s.run("UPDATE signals SET told=1 WHERE ticker=?", r["ticker"])
    for r in alerts:
        p = prices.get(r["ticker"])
        if p is not None and (p >= r["level"] if r["up"] else p <= r["level"]):
            await tell(ctx.bot, s, f"🔔 {r['ticker']} {usd(r['level'])} darajaga yetdi. Hozir {usd(p)}. {esc(r['note'])}".strip())
            s.run("DELETE FROM alerts WHERE id=?", r["id"])
    for r in pos:
        p = prices.get(r["ticker"])
        hit = "" if p is None else "stop" if r["stop"] and p <= r["stop"] else "tp" if r["tp"] and p >= r["tp"] else ""
        if hit and hit != r["hit"]:
            name = "🛑 Stop" if hit == "stop" else "🎯 TP"
            await tell(ctx.bot, s, f"{name}: {r['ticker']} {usd(p)} (daraja {usd(r[hit])}). "
                                   f"Bot sotmaydi, IBKR'da tekshiring. Yopgach: /yop {r['ticker']} narx")
            s.run("UPDATE positions SET hit=? WHERE id=?", hit, r["id"])


# ---------- pozitsiyalar ----------
@usage("/pozitsiya TEVA 10 39.4 37.8 41.1")
async def pozitsiya(update: Update, ctx: Ctx) -> None:
    a = ctx.args
    t, q, e = data.norm(a[0]), number(a[1]), number(a[2])
    stop, tp = (number(a[i]) if len(a) > i else None for i in (3, 4))
    if (stop and stop >= e) or (tp and tp <= e):
        await say(update, "Stop kirishdan past, TP esa yuqori bo'lishi kerak.")
        return
    s = store(ctx)
    s.run("INSERT INTO positions(ticker,qty,entry,stop,tp) VALUES(?,?,?,?,?)", t, q, e, stop, tp)
    msg = f"Qo'shildi: {t} {q:g} ta, {usd(e)}."
    if not stop:
        msg += "\n⚠️ Stop belgilanmadi."
    cap = float(s.get("capital", "0"))
    total = sum(p["qty"] * p["entry"] for p in s.positions() if p["ticker"] == t)
    if cap and total > 0.10 * cap:
        msg += f"\n⚠️ {t} kapitalning {total / cap:.0%} qismi. Dars qoidasi: 10% dan oshmasin."
    await say(update, msg)


async def pozitsiyalar(update: Update, ctx: Ctx) -> None:
    rows = store(ctx).positions()
    if not rows:
        await say(update, "Ochiq pozitsiya yo'q. Misol: <code>/pozitsiya TEVA 10 39.4 37.8 41.1</code>")
        return
    prices: dict[str, float | None] = {}
    for t in {r["ticker"] for r in rows}:
        try:
            prices[t] = await asyncio.to_thread(data.quote, t)
        except Exception:
            prices[t] = None
    L, total = ["<b>Ochiq pozitsiyalar</b>"], 0.0
    for r in rows:
        p = prices[r["ticker"]]
        line = f"<b>{r['ticker']}</b> {r['qty']:g} ta, {usd(r['entry'])}"
        if p is None:
            line += ", narx olinmadi"
        else:
            total += r["qty"] * (p - r["entry"])
            line += f" → {usd(p)} ({p / r['entry'] - 1:+.1%})"
        L.append(line + f"\n   stop {usd(r['stop']) if r['stop'] else '⚠️ yo‘q'} · TP {usd(r['tp'])}")
    L.append(f"\nJami foyda/zarar: <b>{total:+,.2f} $</b>" + (" (narxi olinmaganlarsiz)" if None in prices.values() else ""))
    await say(update, "\n".join(L))


@usage("/yop TEVA 41 5")
async def yop(update: Update, ctx: Ctx) -> None:
    t, price = data.norm(ctx.args[0]), number(ctx.args[1])
    q = number(ctx.args[2]) if len(ctx.args) > 2 else None
    try:
        n, pnl = store(ctx).close(t, price, q)
    except ValueError as e:
        await say(update, f"{t}: ochiq {e.args[0]:g} ta bor, shundan ko'pini yopib bo'lmaydi.")
        return
    await say(update, f"Yopildi: {t} {n:g} ta, {usd(price)}. Natija <b>{pnl:+,.2f} $</b> (komissiyasiz). /jurnal")


async def jurnal(update: Update, ctx: Ctx) -> None:
    s = store(ctx).stats()
    if not s:
        await say(update, "Jurnal bo'sh. Pozitsiya yopilganda bu yerda ko'rinadi.")
        return
    L = [f"<b>Jurnal: {s['n']} ta bitim</b>", f"Jami: <b>{s['total']:+,.2f} $</b>", f"Foydali bitimlar: {s['win']:.0%}",
         f"O'rtacha foyda ${s['avg_win']:,.2f}, o'rtacha zarar ${s['avg_loss']:,.2f}"]
    if s["payoff"] is not None:
        L.append(f"Foyda/zarar nisbati: {s['payoff']:.2f}" + (" ⚠️ zararlar foydadan katta, stopni erta qo'ying" if s["payoff"] < 1 else ""))
    L += [f"Bitta bitimdan o'rtacha: {s['expect']:+,.2f} $", ""]
    L += [f"{r['closed']} {r['ticker']} {r['qty']:g} ta: {r['qty'] * (r['exit'] - r['entry']):+,.2f} $" for r in s["last"]]
    await say(update, "\n".join(L))


# ---------- risk ----------
@usage("/portfel 5000 1")
async def portfel(update: Update, ctx: Ctx) -> None:
    s = store(ctx)
    if ctx.args:
        cap, risk = number(ctx.args[0]), number(ctx.args[1]) if len(ctx.args) > 1 else 1.0
        if risk > 5:
            await say(update, "Bitta bitimda 5% dan ortiq risk juda xavfli. 0.5 dan 2 gacha yozing.")
            return
        s.set("capital", cap)
        s.set("risk", risk)
    if not s.get("capital"):
        raise ValueError
    cap, risk = float(s.get("capital")), float(s.get("risk", "1"))
    await say(update, f"Kapital ${cap:,.0f}, bitta bitimda risk {risk:g}% (${cap * risk / 100:,.0f}).")


@usage("/hajm TEVA 39.4 37.8")
async def hajm(update: Update, ctx: Ctx) -> None:
    s = store(ctx)
    t, entry, stop = data.norm(ctx.args[0]), number(ctx.args[1]), number(ctx.args[2])
    if stop >= entry:
        raise ValueError
    if not s.get("capital"):
        await say(update, "Avval kapitalni kiriting: <code>/portfel 5000 1</code>")
        return
    try:
        mx, note = (await analyse(t)).max_position, "xavf baliga ko'ra"
    except data.DataError:
        mx, note = 0.10, "umumiy qoida, tahlil olinmadi"
    r = position_size(float(s.get("capital")), float(s.get("risk", "1")), entry, stop, mx)
    if not r["qty"]:
        await say(update, f"{t}: bu risk chegarasida 1 ta ham aksiya sig'maydi.")
        return
    await say(update, f"<b>{t}: {r['qty']} ta</b>, {usd(r['cost'])}\nStop ishlasa zarar: {usd(r['loss'])}\n"
              f"Chegara: {'bitim riski' if r['limit'] == 'risk' else f'eng katta ulush {mx:.0%}'} ({note})")


# ---------- boshqa ----------
@usage("/zakot 5000")
async def zakot(update: Update, ctx: Ctx) -> None:
    x = number(ctx.args[0])
    await say(update, f"${x:,.2f} dan zakot (2.5%): <b>${x * 0.025:,.2f}</b>\nNisob, muddat va aksiyaning qaysi qismi hisobga "
              "kirishini ulamodan aniqlang: bu faqat arifmetika.")


async def dars(update: Update, ctx: Ctx) -> None:
    s = store(ctx)
    i = int(s.get("lesson", "0")) % len(LESSONS)
    s.set("lesson", i + 1)
    await say(update, f"<b>{esc(LESSONS[i][0])}</b> ({i + 1}/{len(LESSONS)})\n{esc(LESSONS[i][1])}")


async def eslatma(update: Update, ctx: Ctx) -> None:
    s = store(ctx)
    on = s.get("daily", "1") != "1"
    s.set("daily", int(on))
    await say(update, "Kunlik skaner yoqildi: birja ish kunlari 18:00, Toshkent vaqti." if on else
              "Kunlik skaner o'chirildi. Avval topilgan kirish rejalari bo'yicha xabarlar kelaveradi.")


async def daily(ctx: Ctx) -> None:
    """18:00 da, birja ochilishidan oldin. Kompyuter o'sha payt o'chiq bo'lsa, bot yoqilganda bajariladi."""
    s, now = store(ctx), dt.datetime.now(TASHKENT)
    if (not s.get("owner") or s.get("daily", "1") != "1" or now.hour < 18 or not s.watchlist()
            or not scan.trading_day(now.date()) or ctx.bot_data["scan_lock"].locked() or s.get("scanned") == now.date().isoformat()):
        return
    await run_scan(ctx.bot, ctx.bot_data)
    no_stop = sorted({r["ticker"] for r in s.positions() if not r["stop"]})
    if no_stop:
        await tell(ctx.bot, s, "⚠️ Stop belgilanmagan pozitsiyalar: " + ", ".join(no_stop))


async def sozlama(update: Update, ctx: Ctx) -> None:
    s = store(ctx)
    await say(update, f"Kapital: {'$' + s.get('capital') if s.get('capital') else 'kiritilmagan'}\nBitim riski: {s.get('risk', '1')}%\n"
              f"Kunlik skaner (18:00): {'yoqilgan' if s.get('daily', '1') == '1' else 'o‘chirilgan'}\n"
              f"Kirish xabari: kamida {s.get('least', str(scan.LEAST))}/7 yashil\nAI kaliti: {'bor' if ai.key() else 'yo‘q'}\nMa'lumot manbai: Yahoo Finance")


async def yordam(update: Update, ctx: Ctx) -> None:
    await say(update, HELP)


async def start(update: Update, ctx: Ctx) -> None:
    await say(update, "Salom! Men aksiyani kurs darslaridagi 7 darvoza bo'yicha tekshiraman.\n\n" + HELP)


def new_code() -> str:
    return str(secrets.randbelow(900000) + 100000)


async def setup(app: Application) -> None:
    await app.bot.set_my_commands([BotCommand(c, d) for c, d in COMMANDS])
    me = await app.bot.get_me()
    print(f"\nBot ishlayapti: https://t.me/{me.username}")
    if not app.bot_data["store"].get("owner"):
        print(f"Botni o'zingizga bog'lash uchun Telegramda yuboring:  /start {app.bot_data['code']}")
    print(f"Kuzatuvda: {len(app.bot_data['store'].watchlist())} ta aksiya\n", flush=True)


def build(token: str, db: Path, request: BaseRequest | None = None, seed: Path | None = None) -> Application:
    b = ApplicationBuilder().token(token).post_init(setup).concurrent_updates(True)
    if request:
        b = b.request(request).get_updates_request(request)
    app = b.build()
    app.bot_data.update(store=Store(db), code=new_code(), wrong=0,
                        scan_lock=asyncio.Lock(), pause=1.0, seen={})
    if seed:
        app.bot_data["store"].seed(seed)
    app.add_handler(TypeHandler(Update, guard), group=-1)
    table = {"start": start, "ai": ai_cmd} | {c: globals()[c] for c, _ in COMMANDS if c != "ai"}
    for name, fn in table.items():
        app.add_handler(CommandHandler(name, fn))
    app.add_handler(CallbackQueryHandler(on_button))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, plain))
    app.add_error_handler(errors)
    app.job_queue.run_repeating(watch_prices, interval=180, first=15)
    app.job_queue.run_daily(daily, dt.time(18, 0, tzinfo=TASHKENT), job_kwargs={"misfire_grace_time": 3600})
    app.job_queue.run_repeating(daily, interval=900, first=20)      # 18:00 da o'chiq bo'lgan bo'lsa
    return app


def main() -> None:
    logging.captureWarnings(True)       # yfinance filtrni qayta yoqadi, shuning uchun ogohlantirishlar jurnal orqali o'chiriladi
    load_dotenv(ROOT / ".env")
    local = sys.stdin is not None and sys.stdin.isatty()
    where = {"filename": ROOT / "bot.log", "encoding": "utf-8"} if local else {"stream": sys.stdout}
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s", **where)
    for noisy in ("apscheduler", "yfinance", "py.warnings"):
        logging.getLogger(noisy).setLevel(logging.ERROR)
    logging.getLogger("httpx").setLevel(logging.WARNING)      # token logga tushmasin
    token = os.getenv("TELEGRAM_BOT_TOKEN", "").strip()
    if not token and not local:
        raise SystemExit("TELEGRAM_BOT_TOKEN topilmadi. Railway'da: xizmat > Variables > New Variable.")
    if not token:
        token = input("@BotFather bergan tokenni shu yerga qo'ying va Enter bosing: ").strip()
        with open(ROOT / ".env", "a", encoding="utf-8") as fh:
            fh.write(f"\nTELEGRAM_BOT_TOKEN={token}\n")
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    seed = ROOT / "seed"
    try:
        build(token, DATA_DIR / "bot.db", seed=seed if seed.is_dir() else ROOT).run_polling(allowed_updates=["message", "callback_query"])
    except InvalidToken:
        raise SystemExit("Token noto'g'ri. .env faylidagi yoki Railway Variables'dagi TELEGRAM_BOT_TOKEN ni tuzating.") from None
    except NetworkError:
        raise SystemExit("Telegramga ulanib bo'lmadi. Internetni tekshirib, qayta ishga tushiring.") from None


if __name__ == "__main__":
    main()
