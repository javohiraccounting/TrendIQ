"""Telegram bot: buyruqlar va kuzatuv vazifalari."""
from __future__ import annotations

import asyncio
import datetime as dt
import hashlib
import io
import json
import logging
import os
import re
import secrets
import sqlite3
import sys
import time
from collections import OrderedDict, deque
from collections.abc import Callable
from contextvars import ContextVar
from dataclasses import replace
from html import escape as esc
from pathlib import Path
from zoneinfo import ZoneInfo

import httpx
from dotenv import load_dotenv
from telegram import (Bot, BotCommand, BotCommandScopeChat, ChatAdministratorRights, InlineKeyboardButton as Btn, InlineKeyboardMarkup as Kb, MenuButtonWebApp, Message, MessageOriginChannel,
                      KeyboardButtonRequestChat, Update, User, WebAppInfo)
from telegram.constants import ChatAction, ParseMode
from telegram.error import BadRequest, Forbidden, InvalidToken, NetworkError, TelegramError, TimedOut
from telegram.ext import (Application, ApplicationBuilder, ApplicationHandlerStop, CallbackQueryHandler, ChatMemberHandler, CommandHandler,
                          ContextTypes, MessageHandler, TypeHandler, filters)
from telegram.request import BaseRequest

if not __package__:     # "python app.py" deb, fayllar papkasiz yuklangan holda ishga tushirilsa ham ishlasin
    import types
    sys.modules["bot"] = types.ModuleType("bot")
    sys.modules["bot"].__path__ = [str(Path(__file__).resolve().parent)]
    from bot.app import main
    main()
    sys.exit()

from . import ai, birja, calc, charts, darslik, data, gates, ibkr, miniapp, news, report, royxat as royxat524, scan, signallar, taymfreym, webdata
from .lessons import LESSONS
from .model import Company
from .report import usd
from .storage import Guest, Store, position_size
from .til import ABOUT, LANG, LANGS, tr

try:        # kripto rejasi alohida fayl: app.py yonida yoki bitta papka yuqorida turishi mumkin
    from . import crypto_signal
except ImportError:
    try:
        sys.path.append(str(Path(__file__).resolve().parent.parent))
        import crypto_signal
    except ImportError:
        crypto_signal = None

log = logging.getLogger("bot")
HERE = Path(__file__).resolve().parent
ROOT = HERE if (HERE / "requirements.txt").exists() else HERE.parent
# Serverda disk har yangilanishda tozalanadi: saqlanadigan narsa ulangan volume'da turadi
DATA_DIR = Path(os.getenv("DATA_DIR") or os.getenv("RAILWAY_VOLUME_MOUNT_PATH") or ROOT)
TASHKENT, NEW_YORK = ZoneInfo("Asia/Tashkent"), ZoneInfo("America/New_York")
Ctx = ContextTypes.DEFAULT_TYPE

COMMANDS = [
    ("ilova", "Ilovani ochish"),
    ("signal", "Signallar: kirish, TP1 va sababi"),
    ("texnik", "4 taymfreymli texnik tahlil"), ("tahlil", "Aksiyaning to'liq tahlili"), ("solishtir", "Ikki aksiyani solishtirish"), ("qiymat", "O'z farazingiz bilan DCF"),
    ("hisobot", "AI: 3000+ so'zli hisobot"), ("ai", "AI ga savol"),
    ("royxat", "Kuzatuv ro'yxati"), ("qosh", "Ro'yxatga qo'shish"), ("ochir", "Ro'yxatdan o'chirish"),
    ("skaner", "Ikkala ro'yxatni hozir tekshirish"), ("kuch", "Kirish xabari uchun kuch chegarasi"), ("haftalik", "Haftalik reja va saralash"), ("ogoh", "Narx ogohlantirishlari"),
    ("pozitsiyalar", "Ochiq pozitsiyalar"), ("pozitsiya", "Pozitsiya qo'shish"), ("stop", "Pozitsiyaga stop va TP qo'yish"), ("yop", "Pozitsiyani yopish"), ("ibkr", "IBKR pozitsiya va savdolari"),
    ("kripto", "Kripto: trend chiziqlari, kirish va sabablari"), ("olindi", "Kripto xaridini yozish"), ("bekor", "Oxirgi kripto xaridini o'chirish"),
    ("jurnal", "Bitimlar statistikasi"), ("portfel", "Kapital va riskni sozlash"), ("hajm", "Nechta aksiya olish"),
    ("zakot", "Zakot hisobi (2.5%)"), ("dars", "Darslik: 9 ta dars va test"), ("eslatma", "Kunlik skanerni yoqish yoki o'chirish"),
    ("yangiliklar", "Kunlik yangilik va hisobotlar taqvimi"), ("post", "Kanal uchun post tayyorlash"), ("kanal", "Kanalni ulash"), ("natija", "Kanal signallari natijasi"), ("sinov", "KIRISH signalini sinash va natijasi"),
    ("maqsad", "Maqsad: oyiga qancha qo'yish kerak"), ("soha", "Diversifikatsiya: sohalar bo'yicha ulushlar"), ("sorov", "Kanalda so'rovnoma va viktorina"),
    ("mehmonlar", "Mehmonlar statistikasi"), ("zaxira", "Zaxira nusxa olish va tiklash"),
    ("ruxsat", "Boshqa akkauntimga ruxsat berish"), ("til", "Tilni almashtirish"), ("sozlama", "Joriy sozlamalar"), ("yordam", "Barcha buyruqlar"), ("xato", "Xato haqida xabar berish"),
    ("reja", "7 kunlik boshlovchi rejasi"), ("taklif", "Do'st taklif qilish va sovg'a darslar"), ("xatolarim", "Savdolarimdagi takrorlanadigan xatolar"), ("dividend", "Dividend taqvimi"),
    ("opsion", "Opsion: g'oyalar, zanjir va zarar-foyda hisobi"), ("xarita", "Bozor xaritasi: S&P 500"), ("rasm", "Instagram uchun rasm"), ("panel", "Pastki tugmalarni qaytarish yoki olib tashlash"),
]

VERSION = 40
CARDS = "9"         # signal kartasining ko'rinishi o'zgarsa oshiriladi: kartalar yangilanishdan keyin qayta hisoblanadi

HELP = """<b>Tahlil</b>
/tahlil TEVA: 7 darvoza, ball, qiymat, kirish/stop/TP
/signal TEVA: kirish, stop, TP1 va nima uchun · /signal: hamma kompaniyalar
/texnik TEVA: 4 taymfreymli texnik tahlil
/qiymat TEVA 8 9 2200: o'sish 8%, WACC 9%, FCF $2200 mln (oxirgi ikkitasi ixtiyoriy)
/solishtir KO PEP: ikki aksiya yonma-yon
/xarita: bozor xaritasi rasmi · /xarita halol: faqat dastlab moslar
/hisobot TEVA: AI bilan 3000+ so'zli tahlil (Gemini kaliti kerak)
/ai savolingiz

<b>Ro'yxatlar va skaner</b>
/qosh 1 TEVA AMZN: birinchi ro'yxatga
/qosh 2 NVDA LLY: ikkinchi ro'yxatga
/ochir 2 NVDA · /royxat
/skaner: hozir tekshirish (har ish kuni 18:00 da o'zi ishlaydi)
/haftalik: haftalik reja va saralash (shanba 10:00 da o'zi keladi)
/kuch 5: faqat kamida 5 ta darvozasi yashillar bo'yicha kirish xabari

<b>Ogohlantirish</b>
/ogoh TEVA 39.4: narx shu darajaga yetganda xabar
/ogoh: ro'yxat · /ogoh ochir 3

<b>Pozitsiyalar</b>
/pozitsiya TEVA 10 39.4 37.8 41.1: soni, kirish, stop, TP
/pozitsiyalar · /yop TEVA 41 5 (narx, soni) · /jurnal
/stop TEVA 37.8 41.1: stop va TP qo'yish
/ibkr: IBKR'dagi pozitsiya va savdolarni o'zi olib keladi
/soha: portfel qaysi sohalarga yig'ilgani
/xatolarim: savdolarda takrorlanayotgan xatolar
/dividend: dividend kunlari va taxminiy summasi

<b>Kripto</b>
/kripto: 18 ta tanga holati · /kripto BTC: grafik, kirish, stop, TP va sabablari
/olindi BTC 45000: xaridni yozish · /bekor BTC: oxirgi yozuvni o'chirish
/kripto kapital 2000: kripto uchun ajratilgan summa

<b>Opsion</b>
/opsion AAPL: rejaga mos opsion g'oyalari, zanjir va natija grafigi

<b>Risk</b>
/portfel 5000 1: kapital $5000, bitta bitimda 1% risk
/hajm TEVA 39.4 37.8: nechta aksiya olish mumkin

<b>Oddiy so'z bilan ham yozing</b>
"TEVA ni tahlil qil", keyin "shuni kanalga qo'y"
"Kanalga yangilik tashla", "nega kanalga chiqmayapti", "bugun qanday signal bor"
"TEVA 39 ga tushsa xabar ber", "TEVA ni ro'yxatga qo'sh"

<b>Yangiliklar va kanal</b>
/yangiliklar: hozirgi xabarnoma (har kuni 08:30 da o'zi keladi)
/yangiliklar 9:00: vaqtini o'zgartirish · /yangiliklar ochir
/post: kanal uchun tayyor post, siz tasdiqlagach chiqadi
/kanal @kanalingiz: kanalni ulash · /kanal avto: kunlik post o'zi chiqadi
/natija: kanalga chiqqan hamma signal, foydasi va zarari bilan
/sinov: KIRISH signallari natijasi va sinov xabari
/sorov: kanalda haftalik so'rovnoma va viktorina
/rasm: kanal postidan Instagram uchun rasm
/ilova: hamma bo'lim bitta oynada · /panel: pastki tugmalarni qaytarish
Signallar, muhim yangilik, kompaniya hisoboti, SEC va Fed qarorlari haqida o'zim xabar beraman.

<b>Boshqa</b>
/maqsad 50000 10: 10 yilda $50 000 uchun oyiga qancha kerak
/reja: 7 kunlik boshlovchi rejasi · /taklif: do'st taklif qilish
/zakot 5000 · /dars · /eslatma · /sozlama
/mehmonlar: botga kim qancha kirgani
/zaxira: ma'lumotlaringiz nusxasi, tiklash uchun o'sha faylni botga yuboring
/ruxsat: boshqa akkauntingizga ruxsat berish
/til: tilni almashtirish

Ticker yoki kompaniya nomini yozsangiz ham tahlil qilaman. Grafik skrinshotini yuborsangiz, AI o'qib beradi. Bot buyurtma bermaydi, bitimni IBKR'da o'zingiz qilasiz."""


GUEST_HELP = """<b>Tahlil</b>
/tahlil TEVA: 7 darvoza, ball, qiymat, kirish/stop/TP
/signal TEVA: kirish, stop, TP1 va nima uchun · /signal: hamma kompaniyalar
/texnik TEVA: 4 taymfreymli texnik tahlil
/solishtir KO PEP: ikki aksiya yonma-yon
/xarita: bozor xaritasi rasmi · /xarita halol: faqat dastlab moslar
/qiymat TEVA 8 9 2200: o'sish 8%, WACC 9%, FCF $2200 mln (oxirgi ikkitasi ixtiyoriy)
/ai savolingiz
/natija: kanalga chiqqan hamma signal, foydasi va zarari bilan

<b>O'z ro'yxatingiz va ogohlantirish</b>
/qosh 1 TEVA AMZN · /ochir 1 TEVA · /royxat
/ogoh TEVA 39.4: narx shu darajaga yetganda xabar
/ogoh: ro'yxat · /ogoh ochir 3

<b>O'z pozitsiyalaringiz</b>
/pozitsiya TEVA 10 39.4 37.8 41.1: soni, kirish, stop, TP
/pozitsiyalar · /yop TEVA 41 5 (narx, soni) · /jurnal
/stop TEVA 37.8 41.1: stop va TP qo'yish
/xatolarim: savdolarda takrorlanayotgan xatolar
/dividend: dividend kunlari va taxminiy summasi

<b>Risk</b>
/portfel 5000 1: kapital $5000, bitta bitimda 1% risk
/hajm TEVA 39.4 37.8: nechta aksiya olish mumkin

<b>Boshqa</b>
/maqsad 50000 10: 10 yilda $50 000 uchun oyiga qancha kerak
/reja: 7 kunlik boshlovchi rejasi · /taklif: do'st taklif qilish
/yangiliklar · /zakot 5000 · /dars · /sozlama · /panel
/til: tilni almashtirish
/xato: bot xato qilsa yoki taklifingiz bo'lsa, egasiga yozing

Ticker yoki kompaniya nomini yozsangiz ham tahlil qilaman. Bot buyurtma bermaydi va moliyaviy maslahat emas."""

# Mehmon: egasi ruxsat bermagan, lekin bot ochiq bo'lgani uchun foydalanayotgan akkaunt. Ro'yxatda yo'q narsa unga yopiq
GUEST_COMMANDS = ("ilova", "haftalik", "signal", "texnik", "tahlil", "qiymat", "hisobot", "ai", "royxat", "qosh", "ochir", "skaner", "ogoh", "pozitsiyalar", "pozitsiya",
                  "stop", "yop", "jurnal", "portfel", "hajm", "zakot", "dars", "yangiliklar", "til", "sozlama", "yordam", "xato", "solishtir", "natija", "soha", "maqsad",
                  "reja", "taklif", "xatolarim", "dividend", "panel", "xarita")
GUEST_PRESS = ("hafta", "sig", "taqvim", "t", "k", "kapital", "til", "poz", "tf", "nega", "keyin", "demo", "buy", "xarid", "sot", "yangi", "forget", "soha", "maqsad", "sovga", "reja", "divsw", "xatol", "divid", "taklif")
GUESTS_MAX, GUEST_MINUTE, APP_MINUTE, GUEST_DAY = 200, 20, 60, 500      # nechta mehmon; bittasiga daqiqasiga va kuniga nechta so'rov
AI_USER, AI_ALL, FAULTS = 5, 60, 10     # kuniga: bir mehmonga AI, hamma mehmonga AI, bir mehmondan xato xabari
SLOW = "Juda tez yozyapsiz yoki bugungi chegara tugadi. Bir ozdan keyin urinib ko'ring."
FULL = "Mehmon uchun chegaraga yetdingiz: 10 ta ogohlantirish, 30 ta pozitsiya, ro'yxatda 60 ta aksiya. Keraksizini o'chiring."
WHO: ContextVar[Guest | None] = ContextVar("who", default=None)         # shu so'rovni yuborgan mehmonning bazasi; egasi va fon ishlarida None


OWNED = "{} IBKR hisobingizdan keladi: sotib olsangiz yoki sotsangiz, bot o'zi yangilaydi. Stop va TP qo'yish: /stop"
SECRET = re.compile(r"(?<!\d)\d{18,}(?!\d)|\b\d{8,}:[\w-]{30,}|\bAIza[\w-]{30,}")      # IBKR Flex, Telegram va Google kalitlari
IBKR_HELP = """🏦 <b>IBKR'ni ulash</b> (faqat o'qish, bir marta, 5 daqiqa)

<b>1. Hisobot yaratish</b>
interactivebrokers.com saytiga kiring: Performance &amp; Reports > Flex Queries. Activity Flex Query yonidagi + ni bosing.
Query Name: TrendIQ
Sections: Open Positions (Summary, Select All) va Trades (Execution, Select All)
Accounts: ikkala hisobni tanlang
Format: XML
Period: Last 365 Calendar Days
Continue, keyin Create. Ro'yxatda so'rov yonidagi (i) belgisini bosib, Query ID raqamini yozib oling.

<b>2. Token</b>
Shu sahifadagi Flex Web Service Configuration bo'limida xizmatni yoqing va token yarating. Muddat: 1 year. IP maydonini bo'sh qoldiring.

<b>3. Railway</b>
Bot xizmati > Variables bo'limiga ikkita o'zgaruvchi qo'shing:
IBKR_QUERY: Query ID
IBKR_TOKEN: token
Keyin Deploy ni bosing.

⚠️ Tokenni hech qayerga, shu chatga ham yubormang. U faqat Railway'ga yoziladi.

Ikkinchi hisobingiz alohida login bilan ochilsa, xuddi shu ishni o'sha loginda qiling va IBKR_QUERY2, IBKR_TOKEN2 nomi bilan qo'shing."""


def number(s: str) -> float:
    v = float(s.replace("$", "").replace("%", "").replace(" ", "").replace(",", "."))
    if not 0 < v < 1e12:
        raise ValueError(s)
    return v


def guest() -> Guest | None:
    return WHO.get()


def view(bd: dict) -> Store:
    """So'rov kimdan kelgan bo'lsa, o'shaning bazasi."""
    return WHO.get() or bd["store"]


def store(ctx: Ctx) -> Store:
    return view(ctx.bot_data)


def lang_of(s: Store, uid: object) -> str:
    """Har akkauntning o'z tili bor."""
    return s.get(f"lang:{uid}", "uz")


async def say(update: Update, text: str, raw: bool = False, **kw) -> None:
    for part in split(text if raw else tr(text)):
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


async def haftalik(update: Update, ctx: Ctx) -> None:
    await qoshimcha.weekly_now(update, ctx)


async def analyse(ticker: str) -> gates.Analysis:
    return gates.analyse(await asyncio.to_thread(data.fetch, ticker))


# ---------- kirish nazorati ----------
def members(s: Store) -> dict[str, str]:
    """Egasi ruxsat bergan qo'shimcha akkauntlar: {id: ism}."""
    return json.loads(s.get("members", "{}"))


def allowed(s: Store, uid: str) -> bool:
    return bool(uid) and (uid == s.get("owner") or uid in members(s))


def invited(s: Store, text: str) -> bool:
    """Bir martalik, 1 soatlik havola. 5 marta xato kiritilsa, bekor bo'ladi."""
    code, _, until = s.get("invite").partition(" ")
    if not code or not text.startswith("/start ") or text[7:].startswith(imkon.asos.REF) or time.time() > float(until):
        return False
    ok = secrets.compare_digest(text[7:].strip().encode(), code.encode())
    wrong = int(s.get("invite_wrong", "0")) + 1
    s.set("invite_wrong", 0 if ok else wrong)
    if ok or wrong >= 5:
        s.set("invite", "")
    return ok


def used(s: Store, key: str) -> int:
    """Bugun necha marta ishlatilgan."""
    day, _, n = s.get(key).partition(" ")
    return int(n) if day == str(dt.datetime.now(TASHKENT).date()) else 0


def use(s: Store, key: str, n: int = 1) -> None:
    s.set(key, f"{dt.datetime.now(TASHKENT).date()} {used(s, key) + n}")


def guest_file(bd: dict, uid: str) -> Path:
    return bd["db"].parent / "mehmonlar" / f"{int(uid)}.db"


def guests(bd: dict) -> list[str]:
    return [f.stem for f in guest_file(bd, "0").parent.glob("*.db")]


def open_guest(bd: dict, uid: str) -> Guest | None:
    """Mehmon bazasi. Joy qolmagan bo'lsa None."""
    have: OrderedDict = bd["guests"]
    if uid not in have:
        if not guest_file(bd, uid).exists() and len(guests(bd)) >= GUESTS_MAX:
            return None
        have[uid] = Guest(guest_file(bd, uid), bd["db"])
        while len(have) > 50:
            have.popitem(last=False)
    have.move_to_end(uid)
    return have[uid]


def too_fast(bd: dict, uid: str, app: bool | str) -> bool:
    """app: ilovadanmi. "tick" jonli grafikning o'zi yuboradigan so'rovi, alohida sanaladi: grafik ochiq tursa, odamning kunlik chegarasi tugab qolmasin."""
    now, day = time.monotonic(), dt.datetime.now(TASHKENT).date()
    if bd.get("rate_day") != day:
        bd["rate_day"], bd["rate"], bd["rate_sum"] = day, {}, {}
    q = bd["rate"].setdefault((uid, app), deque())
    while q and now - q[0] > 60:
        q.popleft()
    total = bd["rate_sum"].get((uid, app), 0)
    if len(q) >= (APP_MINUTE if app else GUEST_MINUTE) or total >= GUEST_DAY * (8 if app == "tick" else 3 if app else 1):
        return True
    q.append(now)
    bd["rate_sum"][uid, app] = total + 1
    return False


def admit(bd: dict, uid: str, app: bool | str = False) -> str:
    """Kim yozayotganini aniqlaydi. Egasi va ruxsatli akkaunt umumiy bazani ko'radi, mehmon faqat o'zinikini. Kira olmasa, sababini qaytaradi."""
    s: Store = bd["store"]
    WHO.set(None)
    ai.SPEND.set(None)
    if allowed(s, uid):
        return ""
    if s.get(f"ask:{uid}") == "denied":
        return "Bot egasi bu akkauntga ruxsat bermagan."
    if not s.get("owner") or s.get("open", "1") != "1":
        return "Bu shaxsiy ilova. Kirish uchun botga /start yuborib, ruxsat so'rang."
    if too_fast(bd, uid, app):
        return SLOW
    g = open_guest(bd, uid)
    if g is None:
        return "Hozir sinov uchun joylar to'lgan. Keyinroq urinib ko'ring."

    def spend(n: int) -> None:
        if used(s, f"ai:{uid}") + n > AI_USER:
            raise ai.AIError(f"Bugungi AI so'rovlaringiz tugadi (kuniga {AI_USER} ta, uzun hisobot 3 ta hisoblanadi). Ertaga yana so'rang.")
        if used(s, "ai_guests") + n > AI_ALL:
            raise ai.AIError("Mehmonlar uchun bugungi AI limiti tugadi, ertaga ochiladi. Signal va tahlillar ishlayveradi.")
        use(s, f"ai:{uid}", n)
        use(s, "ai_guests", n)
    WHO.set(g)
    ai.SPEND.set(spend)
    return ""


def permitted(update: Update) -> bool:
    """Mehmonga ochiq bo'lgan so'rovmi."""
    if update.callback_query:
        kind, _, rest = (update.callback_query.data or "").partition(":")
        return kind in ("g", "w", "r", "s", "l") or kind == "d" and not rest.startswith("f") or kind == "m" and rest.partition(":")[0] in GUEST_PRESS
    text = update.message.text or ""
    if text.startswith("/"):
        return text[1:].split()[0].split("@")[0].lower() in (*GUEST_COMMANDS, "start") if text[1:].split() else False
    return bool(text or update.message.photo)


async def ask_access(bot: Bot, s: Store, user: User) -> str:
    """Notanish akkaunt yozsa, egasiga tugmali so'rov. Bir akkauntdan kuniga 1 ta, hammasi bo'lib kuniga 5 ta."""
    now, key = time.time(), f"ask:{user.id}"
    last = s.get(key, "0")
    if last == "denied":
        return "Bot egasi bu akkauntga ruxsat bermagan."
    sent = [t for t in json.loads(s.get("asks", "[]")) if now - t < 86400]
    if now - float(last) < 86400:
        return "So'rov bot egasiga yuborilgan, javobini kuting."
    if len(sent) >= 5:
        return "Bu shaxsiy bot. Ruxsat uchun egasiga murojaat qiling."
    s.set(key, now)
    s.set("asks", json.dumps([*sent, now]))
    owner = s.get("owner")
    lang, who = lang_of(s, owner), esc(user.full_name[:60]) + (f" (@{user.username})" if user.username else "")
    try:
        await bot.send_message(owner, tr("🔐 <b>Botga kirish so'rovi</b>", lang) + f"\n{who}\nID: {user.id}\n\n" + tr(
            "Ruxsat bersangiz, u ro'yxat va pozitsiyalaringizni ko'radi va o'zgartira oladi. Tanimasangiz, rad eting.", lang),
            parse_mode=ParseMode.HTML, reply_markup=Kb([[Btn(tr("✅ Ruxsat berish", lang), callback_data=f"a:y:{user.id}"),
                                                         Btn(tr("❌ Rad etish", lang), callback_data=f"a:n:{user.id}")]]))
    except TelegramError as e:
        log.warning("so'rov bormadi: %s", e)
        s.set(key, 0)
        return "Bu shaxsiy bot. Ruxsat uchun egasiga murojaat qiling."
    s.set(f"name:{user.id}", user.full_name[:60])
    return "Bot egasiga so'rov yubordim. U \"Ruxsat berish\" tugmasini bossa, shu yerga xabar keladi."


async def answer_access(update: Update, ctx: Ctx, act: str, uid: str) -> None:
    s, m = store(ctx), update.callback_query.message
    if str(update.effective_user.id) != s.get("owner"):
        return
    if act == "o":              # botni hammaga ochish yoki yopish
        s.set("open", int(uid == "1"))
        await say(update, "🌐 Bot hammaga ochiq. Mehmon faqat o'z ma'lumotini ko'radi." if uid == "1" else "🔒 Bot yopildi. Endi faqat siz va ruxsat berganlaringiz foydalanadi.")
        return
    if act in ("b", "u") and uid.isdigit():
        s.set(f"ask:{uid}", "denied" if act == "b" else "")
        await say(update, f"🚫 {uid} bloklandi. Qaytarish: /ruxsat" if act == "b" else f"✅ {uid} blokdan chiqdi.")
        return
    if not s.get(f"ask:{uid}"):
        return
    name = s.get(f"name:{uid}")
    if act == "y":
        s.set("members", json.dumps(members(s) | {uid: name}))
        s.set(f"ask:{uid}", 0)
        await say(update, f"✅ {esc(name)} botga qo'shildi. Ro'yxat va o'chirish: /ruxsat")
    else:
        left = members(s)
        left.pop(uid, None)
        s.set("members", json.dumps(left))
        s.set(f"ask:{uid}", "denied")
        await say(update, f"❌ {esc(name)} rad etildi, undan boshqa so'rov kelmaydi. Fikringiz o'zgarsa: /ruxsat")
    await ctx.bot.edit_message_reply_markup(m.chat.id, m.message_id)
    if act == "y":
        await ctx.bot.send_message(uid, tr("✅ Ruxsat berildi. Boshlash: /start", lang_of(s, uid)))


async def guard(update: Update, ctx: Ctx) -> None:
    """Faqat egasi va u ruxsat bergan akkauntlar. Birinchi bog'lanish oynada chiqqan kod bilan."""
    if update.channel_post:
        await channel_seen(update, ctx)
        raise ApplicationHandlerStop
    user = update.effective_user
    if user is None:
        raise ApplicationHandlerStop
    s = ctx.bot_data["store"]
    owner, uid = s.get("owner"), str(user.id)
    new = not guest_file(ctx.bot_data, uid).exists()
    refused = admit(ctx.bot_data, uid)
    if allowed(s, uid):
        if update.message and (update.message.text or "").startswith("/"):
            ctx.user_data.pop("wait", None)         # buyruq berildi, avval so'ralgan javob kutilmaydi
        LANG.set(lang_of(s, uid))
        return
    text = (update.message.text or "").strip() if update.message else ""
    if not owner and secrets.compare_digest(text.encode(), f"/start {ctx.bot_data['code']}".encode()):
        s.set("owner", uid)
        return
    if owner and invited(s, text):
        WHO.set(None)
        ai.SPEND.set(None)
        s.set("members", json.dumps(members(s) | {uid: user.full_name}))
        await ctx.bot.send_message(owner, tr(f"✅ {user.full_name} botga qo'shildi. Ro'yxat va o'chirish: /ruxsat", lang_of(s, owner)))
        return
    if owner and s.get("open", "1") == "1":
        await receive(update, ctx, refused)
        if new and guest():
            imkon.arrive(ctx.bot_data, uid, text)
        elif not text.startswith("/start"):
            await imkon.alive(ctx.bot, ctx.bot_data, uid)
        return
    if not owner and text.startswith("/start "):
        ctx.bot_data["wrong"] += 1
        if ctx.bot_data["wrong"] % 5 == 0:      # kodni terib topishga yo'l qo'ymaydi
            ctx.bot_data["code"] = new_code()
            print("Noto'g'ri kod ko'p kiritildi, yangi kod:  /start " + ctx.bot_data["code"], flush=True)
    if update.message and update.message.chat.type == "private":
        await update.message.reply_text(tr(
            await ask_access(ctx.bot, s, user) if owner else
            "Bu shaxsiy bot. Ishga tushgan oynadagi (serverda: Deploy Logs) 6 xonali raqamni yuboring, masalan: /start 123456",
            user.language_code if user.language_code in LANGS else "uz"))
    raise ApplicationHandlerStop


async def receive(update: Update, ctx: Ctx, refused: str) -> None:
    """Ochiq botga mehmon yozdi. Ruxsat etilmagan so'rov shu yerda to'xtaydi."""
    m, q, user, uid = update.message, update.callback_query, update.effective_user, str(update.effective_user.id)
    if not (m or q) or not update.effective_chat or update.effective_chat.type != "private":
        raise ApplicationHandlerStop
    g = guest()
    if g and not g.get(f"lang:{uid}"):
        g.set(f"lang:{uid}", user.language_code if user.language_code in LANGS else "uz")
    LANG.set(lang_of(g, uid) if g else user.language_code if user.language_code in LANGS else "uz")
    why = refused or ("" if permitted(update) else "Bu bo'lim faqat bot egasiga ochiq.")
    if not why:
        if m and (m.text or "").startswith("/"):
            ctx.user_data.pop("wait", None)
        qulaylik.visit(ctx.bot_data["store"], uid, qulaylik.part_of(update, ctx))
        return
    if q:
        await q.answer(tr(why)[:200])
    elif refused != SLOW or time.monotonic() - ctx.user_data.get("slow", -60) >= 60:       # ortiqcha xabarga har safar javob berilmaydi
        ctx.user_data["slow"] = time.monotonic() if refused == SLOW else -60
        await m.reply_text(tr(why))
    raise ApplicationHandlerStop


async def xato(update: Update, ctx: Ctx) -> None:
    if ctx.args:
        await send_fault(update, ctx, " ".join(ctx.args))
        return
    tugma.expect(ctx, "xato")
    await say(update, "🐞 Nima noto'g'ri ishladi yoki nimani yaxshilash kerak? Bitta xabarda yozing yoki izohi bilan skrinshot yuboring. Xabar bot egasiga boradi.")


async def send_fault(update: Update, ctx: Ctx, text: str, photo: str = "") -> None:
    """Xato xabari egasiga. Egasi unga javob (reply) yozsa, javobi mehmonga boradi."""
    s, user = ctx.bot_data["store"], update.effective_user
    if used(s, f"fault:{user.id}") >= FAULTS:
        await say(update, "Bugun yetarlicha xabar yubordingiz, rahmat. Qolganini ertaga yozing.")
        return
    use(s, f"fault:{user.id}")
    owner = s.get("owner")
    lang = lang_of(s, owner)
    body = (tr("🐞 <b>Xato xabari</b>", lang) + f"\n{esc(user.full_name[:60])}" + (f" (@{user.username})" if user.username else "") + f", ID {user.id}\n\n{esc(text[:700] or '-')}\n\n"
            + tr("<i>Javob berish uchun shu xabarga reply qiling.</i>", lang))
    kw = {"parse_mode": ParseMode.HTML, "reply_markup": Kb([[Btn(tr("🚫 Bloklash", lang), callback_data=f"a:b:{user.id}")]])}
    await (ctx.bot.send_photo(owner, photo, caption=body, **kw) if photo else ctx.bot.send_message(owner, body, **kw))
    await say(update, "✅ Rahmat! Xabaringiz bot egasiga yetdi.")


def fault_from(m: Message | None) -> str:
    """Javob berilgan xabar xato xabari bo'lsa, uni yozgan akkaunt."""
    return next((str(b.callback_data)[4:] for row in (m.reply_markup.inline_keyboard if m and m.reply_markup else ()) for b in row
                 if str(b.callback_data).startswith("a:b:")), "")


async def forget(update: Update, ctx: Ctx, x: str) -> None:
    """Mehmon o'z ma'lumotini o'chiradi."""
    g, uid = guest(), str(update.effective_user.id)
    if not g:
        return
    if x != "ha":
        await say(update, "Ro'yxat, pozitsiya, jurnal, kapital va demo savdoyingiz butunlay o'chadi. Davom etamizmi?",
                  reply_markup=Kb([[Btn(tr("🗑 Ha, o'chirish"), callback_data="m:forget:ha")]]))
        return
    ctx.bot_data["guests"].pop(uid, None)
    guest_file(ctx.bot_data, uid).unlink(missing_ok=True)
    ctx.bot_data["store"].run("DELETE FROM visits WHERE uid=?", uid)
    imkon.asos.ref_forget(ctx.bot_data["store"], uid)
    ctx.user_data.clear()
    await say(update, "✅ Hamma ma'lumotingiz o'chirildi. Qaytadan boshlash: /start")


async def tell(bot: Bot, s: Store, text: str | Callable[[str], str], skip: str = "", kb: Callable[[str], Kb] | None = None) -> None:
    """Xabarni hamma ruxsatli akkauntlarga o'z tilida yuboradi (text funksiya bo'lsa, u tayyor tarjimani beradi). Biri botni bloklagan bo'lsa, qolganlariga baribir boradi."""
    sent, last = 0, None
    for uid in [u for u in (s.get("owner"), *members(s)) if u != skip]:
        try:
            lang = lang_of(s, uid)
            parts = split(text(lang) if callable(text) else tr(text, lang))
            for i, part in enumerate(parts, 1):
                await bot.send_message(uid, part, parse_mode=ParseMode.HTML, disable_web_page_preview=True, reply_markup=kb(lang) if kb and i == len(parts) else None)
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
    is_open = s.get("open", "1") == "1"
    shut = [r["key"][4:] for r in s.run("SELECT key FROM settings WHERE key LIKE 'ask:%' AND value='denied' ORDER BY rowid DESC LIMIT 10")]
    await say(update, (f"🌐 <b>Bot hammaga ochiq</b>\nMehmonlar: {len(guests(ctx.bot_data))} ta, eng ko'pi {GUESTS_MAX}. Bugun ular ishlatgan AI: {used(s, 'ai_guests')}/{AI_ALL}.\n"
                       "Mehmon signal, tahlil va darslarni ko'radi. Sizning pozitsiya, jurnal, kapital, IBKR, kanal va sozlamalaringiz unga ko'rinmaydi." if is_open else
                       "🔒 <b>Bot yopiq</b>\nFaqat siz va ruxsat berganlaringiz foydalanadi."),
              reply_markup=Kb([[Btn(tr("🔒 Botni yopish" if is_open else "🌐 Botni hammaga ochish"), callback_data=f"a:o:{int(not is_open)}")],
                               *[[Btn(tr(f"Blokdan chiqarish: {u}"), callback_data=f"a:u:{u}")] for u in shut]]))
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
    known = isinstance(e, (data.DataError, ai.AIError))
    msg = (str(e) if known else FULL if isinstance(e, sqlite3.IntegrityError) else "Kutilmagan xato. Bizga yozing: /xato" if guest() else
           "Kutilmagan xato, tafsiloti jurnalda (bot.log yoki Deploy Logs).")
    if not known:
        log.error("xato", exc_info=e)
    if isinstance(update, Update) and update.effective_message:
        await update.effective_message.reply_text(tr(msg))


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
    b = [Btn(tr(v), callback_data=f"g:{k}:{t}") for k, v in report.GATE_BTN.items()]
    return Kb([b[0:3], b[3:5], b[5:7], [Btn(tr("➕ Ro'yxatga"), callback_data=f"w:{t}"), Btn(tr("📄 AI hisobot"), callback_data=f"r:{t}")],
               [Btn(tr("📊 Demo xarid"), callback_data=f"m:buy:{t}"), Btn(tr("☪️ Musaffa'da tekshirish"), url=f"https://musaffa.com/stock/{t.replace('-', '.')}/")]])


async def trend_photo(m: Message, t: str, h: object, plan: dict | None) -> None:
    """Kunlik grafik: trend chiziqlari, kirish zonasi, stop va maqsadlar."""
    if h is None or len(h) < 40:
        return
    d = await asyncio.to_thread(qoshimcha.trend_of, h)
    png = await asyncio.to_thread(qoshimcha.stock_chart, t, h, plan, d)
    await m.reply_photo(png, caption=tr("\n".join(qoshimcha.trend_text(d))) or None, parse_mode=ParseMode.HTML)


async def do_analysis(update: Update, ctx: Ctx, ticker: str) -> None:
    ticker = await qoshimcha.resolve(update, ctx, ticker)
    if not ticker:
        return
    m = update.effective_message
    await ctx.bot.send_chat_action(m.chat_id, ChatAction.TYPING)
    a = await analyse(ticker)
    qoshimcha.remember(update, ctx, a.company.ticker)
    png = await asyncio.to_thread(charts.render, a)
    if png:
        await m.reply_photo(png)
    await trend_photo(m, a.company.ticker, a.company.history, a.tech and a.tech["plan"])
    await say(update, signallar.card(signallar.build(a, dt.datetime.now(TASHKENT).date()), a.company.price),
              reply_markup=qoshimcha.card_buttons(a.company.ticker, full=False))
    await say(update, report.summary(a), reply_markup=buttons(a.company.ticker))


@usage("/tahlil TEVA")
async def tahlil(update: Update, ctx: Ctx) -> None:
    await do_analysis(update, ctx, ctx.args[0])


async def plain(update: Update, ctx: Ctx) -> None:
    text = update.message.text.strip()
    if SECRET.search(text):         # AI ga yoki jurnalga ketmasin
        try:
            await update.message.delete()
            gone = "Xabarni chatdan o'chirdim."
        except TelegramError:
            gone = "Xabarni chatdan o'zingiz o'chiring."
        await say(update, f"⚠️ Bu maxfiy token yoki kalitga o'xshaydi, uni saqlamadim. {gone} Token faqat Railway > Variables bo'limiga yoziladi, "
                          "chatga emas. Ishonch uchun uni yangisiga almashtiring.")
        return
    who = "" if guest() else fault_from(update.message.reply_to_message)
    if who and str(update.effective_user.id) == store(ctx).get("owner"):
        try:
            await ctx.bot.send_message(who, "💬 <b>TrendIQ</b>\n" + esc(text), parse_mode=ParseMode.HTML)
            await say(update, "✅ Javobingiz yuborildi.")
        except TelegramError:
            await say(update, "Javob bormadi: u botni to'xtatgan bo'lishi mumkin.")
        return
    old = "" if guest() else draft_of(update.message.reply_to_message)
    if old and tugma.to_channel(text) and len(text.split()) <= 8:       # qoralamaga "shuni kanalga qo'y" deb javob berildi
        await say(update, await release(ctx.bot, store(ctx), old, update.message.chat_id, update.message.reply_to_message.message_id))
        return
    if old:
        await edit_draft(update, ctx, old)
        return
    if text.lower().rstrip("/").endswith(".railway.app") and not guest():       # Railway bergan manzil buyruqsiz yuborilsa ham bo'ladi
        ctx.args = [text]
        await ilova(update, ctx)
        return
    if await tugma.on_text(update, ctx, text):
        return
    if len(text.split()) == 1 and (text.startswith("@") or "t.me/" in text) and not guest():
        ctx.args = [text]
        await kanal(update, ctx)
        return
    if await tugma.understand(update, ctx, text):
        return
    name = qoshimcha.company_in(store(ctx), text)
    if name:
        await do_analysis(update, ctx, name)
    elif len(text.split()) == 1 and len(text) <= 9:
        await do_analysis(update, ctx, text)
    elif not await tugma.guess(update, ctx, text):       # erkin yozilgan gap AI ga savol
        ctx.args = text.split()
        await ai_cmd(update, ctx)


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
    if ai.SPEND.get():
        ai.SPEND.get()(2)       # uzun hisobot jami 3 ta so'rovga teng
    a = await analyse(ticker)
    t, today = a.company.ticker, dt.date.today().isoformat()
    await say(update, f"{t}: hisobot yozilyapti, bir necha daqiqa kuting.")
    text, searched = await ai.report(t, today, report.facts(a))
    note = "" if searched else " Bepul kalitda Google qidiruvi yo'q, manbalar Yahoo'dan olindi."
    await update.effective_message.reply_document(io.BytesIO(text.encode()), filename=f"{t}_{today}.md",
                                                  caption=tr(f"{t}: to'liq tahlil, {len(text.split())} so'z.{note} AI xato qilishi mumkin, "
                                                             "muhim raqamni manbadan tekshiring."))


@usage("/hisobot TEVA")
async def hisobot(update: Update, ctx: Ctx) -> None:
    await send_report(update, ctx, ctx.args[0])


@usage("/ai TEVA qarzini qanday kamaytiryapti?")
async def ai_cmd(update: Update, ctx: Ctx) -> None:
    if not ctx.args:
        raise ValueError
    await ctx.bot.send_chat_action(update.effective_chat.id, ChatAction.TYPING)
    q = " ".join(ctx.args)
    ans = await ai.ask(q + qoshimcha.context(store(ctx), q))
    await say(update, esc(ans), raw=True)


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
    elif kind == "a":
        act, _, uid = rest.partition(":")
        await answer_access(update, ctx, act, uid)
    elif kind == "s":
        await signal_press(update, ctx, rest)
    elif kind == "d":
        await lesson_button(update, ctx, rest)
    elif kind == "m":
        await tugma.on_press(update, ctx, rest)
    elif kind == "c":
        await coin_say(update, ctx, rest)
    elif kind == "o":
        await opsion.press(update, ctx, rest)
    elif kind == "l":
        await set_lang(update, ctx, rest)
    elif kind == "p":
        act, _, key = rest.partition(":")
        await (publish(update, ctx, key) if act == "y" else rewrite(update, ctx))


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


async def refresh(bd: dict, tickers: list[str], day: str, wait: int = 30) -> None:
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
            await asyncio.sleep(wait * bd["pause"])
        await asyncio.sleep(bd["pause"])


async def prices(bd: dict, tickers: list[str]) -> dict:
    """Narx tarixi 100 tadan bo'lib olinadi: bitta qism qotib qolsa, qolganlari to'xtab turmaydi."""
    out: dict = {}
    for i in range(0, len(tickers), 100):
        bd["progress"] = (i, len(tickers))
        try:
            out |= await asyncio.wait_for(asyncio.to_thread(data.histories, tickers[i:i + 100]), 150)
        except Exception as e:
            log.warning("narxlar %s-%s: %s", i, i + 100, e or type(e).__name__)
    return out


async def score(s: Store, hist: dict, tickers: list[str], today: dt.date, add: bool = False) -> tuple[list, list[str], dict[str, dict]]:
    """Tahlil, reja va signal kartalarini hisoblab saqlaydi: (tahlil va avvalgi holat, ma'lumoti yo'qlari, kartalar). add: eskilariga qo'shadi."""
    done, failed = await asyncio.to_thread(scan.examine, s.companies(), hist, tickers, today)
    found = [(a, s.save_signal(a.company.ticker, scan.entry_state(a), a.tech and a.tech["plan"], scan.green(a),
                               scan.armed(a), scan.note(a, today))) for a in done]
    if not done:
        return found, failed, {}
    keep = ("t", "n", "p", "chg", "score", "gates", "state", "earn", "plan")

    def work() -> tuple[list[dict], dict[str, dict]]:
        return ([{k: x[k] for k in keep} | {"hist": x["hist"][-30:], "halal": x["halal"]["st"], "green": scan.green(a), "armed": scan.armed(a)}
                 for a, x in ((a, webdata.row(a)) for a in done)], {x["t"]: x for x in (signallar.build(a, today) for a in done)})
    rows, cards = await asyncio.to_thread(work)
    signallar.save(s, list(cards.values()))
    if add:
        rows += [r for r in json.loads(s.get("web_rows", "{}")).get("rows", []) if r["t"] not in cards]
    s.set("web_rows", json.dumps({"at": time.time(), "rows": rows}, ensure_ascii=False))
    s.set("cards_v", CARDS)
    return found, failed, cards


async def run_scan(bot: Bot, bd: dict) -> None:
    """Bor ma'lumot bilan darhol hisoblaydi va xabar yuboradi. Hisoboti hali yuklanmagan kompaniyalar keyin, bo'lib-bo'lib qo'shiladi."""
    s, lock = bd["store"], bd["scan_lock"]
    if lock.locked():
        await tell(bot, s, busy_text(bd))
        return
    async with lock:
        now, tickers, new = dt.datetime.now(TASHKENT), s.watchlist(), set(s.missing())
        today = now.date()
        bd["scan_at"] = time.monotonic()
        if len(new) < 10:           # bir nechtasini kutsa bo'ladi, ko'pi esa keyin bo'lib-bo'lib yuklanadi
            await refresh(bd, sorted(new), today.isoformat(), wait=3)      # signallar ularni uzoq kutib turmasin
            new = set()
        hist = await prices(bd, tickers)
        bd["progress"] = (len(tickers), len(tickers))
        if not hist and tickers:
            if s.get("yahoo_told") != today.isoformat():
                s.set("yahoo_told", today.isoformat())
                await tell(bot, s, "⚠️ Yahoo hozir narx bermayapti, shuning uchun signallar hisoblanmadi. Har 10-15 daqiqada o'zim qayta urinaman.")
            return
        await proboy.update(s, hist)
        found, failed, cards = await score(s, hist, [t for t in tickers if t not in new], today)
        bd["seen"].clear()
        if found:
            s.set("no_data", " ".join(failed))
        if found or not new:
            vix = await qoshimcha.vix()
            if found and now.hour >= 18 and scan.trading_day(today) and s.get("sig_day") != str(today):       # kunning birinchi kechki skaneri: kunlik signallar
                await kunlik.daily_signals(bot, bd, cards, hist, today, vix, scan.tail(found, failed))
            else:
                await tell(bot, s, scan.digest(found, failed, today, int(s.get("least", str(scan.LEAST))), vix, cards))
        await xizmat.halal_watch(bot, bd, [a.company for a, _ in found])
        if found and now.hour >= 18:        # ertalabki qo'lda tekshiruv kechki skanerni bekor qilmasin
            s.set("scanned", today.isoformat())
            await qoshimcha.channel_daily(bot, s, cards, vix, today)
            await kunda.pick(bot, s, found, hist, today)
    if bd.get("filling"):
        return
    bd["filling"] = True
    try:
        if new:
            await fill(bot, bd, hist, sorted(new), today, first=not found)
        old = scan.stale(s.companies(), tickers, today)
        await refresh(bd, old, today.isoformat())     # ertangi skaner uchun
        await xizmat.halal_rest(bot, bd, hist, old, today)
    finally:
        bd["filling"], bd["fill_at"] = False, time.monotonic()


async def fill(bot: Bot, bd: dict, hist: dict, new: list[str], today: dt.date, first: bool) -> None:
    """Hisoboti yo'q kompaniyalarni 10 tadan yuklaydi, signali har qismdan keyin chiqadi."""
    s, ready, empty = bd["store"], 0, 0
    if len(new) >= 10:
        await tell(bot, s, f"⏳ {len(new)} ta kompaniyaning hisoboti hali yuklanmagan, hozir yuklayapman. Signallari 10 tadan qo'shilib boradi, Signallar bo'limida ko'rasiz.")
    for i in range(0, len(new), 10):
        bd["fill"] = (i, len(new))
        await refresh(bd, new[i:i + 10], today.isoformat())
        left = set(s.missing())
        part = [t for t in new[i:i + 10] if t not in left]
        found, _, _ = await score(s, hist, part, today, add=True) if part else ([], [], {})
        await xizmat.halal_watch(bot, bd, [a.company for a, _ in found])
        ready, empty = ready + len(found), 0 if part else empty + 1
        if empty >= 2:          # Yahoo cheklab qo'ydi, bir soatdan keyin davom etadi
            break
    bd.pop("fill", None)
    s.set("no_data", " ".join(t for t in s.watchlist() if not signallar.load(s, t)))
    if ready and (first or len(new) >= 10):
        await tell(bot, s, f"✅ Yana {ready} ta kompaniyaning signali tayyor: /signal")


def busy_text(bd: dict) -> str:
    done, n = bd.get("progress") or (0, len(bd["store"].watchlist()))
    spent = int((time.monotonic() - bd.get("scan_at", time.monotonic())) // 60)
    step = f"narxlar {done}/{n}" if done < n else "narxlar keldi, hisoblanyapti"
    return f"⏳ Signallar tayyorlanyapti: {step}. Boshlanganiga {spent} daqiqa bo'ldi. Tayyor bo'lgach xabar beraman."


@usage("/kuch 5")
async def kuch(update: Update, ctx: Ctx) -> None:
    n = int(ctx.args[0])
    if not 1 <= n <= 7:
        raise ValueError
    store(ctx).set("least", n)
    await say(update, f"Endi kamida {n} ta darvozasi yashil aksiyalar bo'yicha kirish xabari beraman.")


async def skaner(update: Update, ctx: Ctx) -> None:
    if guest():         # hamma uchun bitta skaner, uni mehmon ishga tushirmaydi
        if json.loads(store(ctx).get("web_rows", "{}")).get("at"):
            await tugma.last_scan(update, ctx)
        else:
            await say(update, "⏳ Signallar hisoblanyapti, bir necha daqiqadan keyin qayta bosing.")
        return
    w = store(ctx).watchlist()
    if not w:
        await royxat(update, ctx)
        return
    if ctx.bot_data["scan_lock"].locked():
        await say(update, busy_text(ctx.bot_data))
        return
    await say(update, f"{len(w)} ta aksiya tekshirilyapti, odatda 1-3 daqiqa ketadi. Yangi qo'shilganlariga uzoqroq.")
    await run_scan(ctx.bot, ctx.bot_data)


# ---------- signallar ----------
def signal_home(s: Store, bd: dict) -> tuple[str, Kb]:
    n = signallar.counts(s)
    at = json.loads(s.get("web_rows", "{}")).get("at")
    L = [f"📡 <b>Signallar: {sum(n.values())} ta kompaniya</b>", qoshimcha.market_line(dt.datetime.now(NEW_YORK))]
    if at:
        L.append(f"Hisoblangan vaqti: {dt.datetime.fromtimestamp(at, TASHKENT):%d.%m %H:%M}. Har birja kuni 18:00 da yangilanadi.")
    if bd.get("fill"):
        L.append(f"⏳ Yangi kompaniyalar yuklanyapti: {bd['fill'][0]}/{bd['fill'][1]}")
    if not n and bd["scan_lock"].locked():
        L.append(busy_text(bd))
    if not scan.trading_day(dt.datetime.now(NEW_YORK).date()):
        L.append("Bugun birja yopiq: narx zonaga tushgani haqidagi xabarlar birja ochilgach keladi.")
    if n and not n.get(signallar.ZONE):
        L += ["", "Hozir tasdiqlangan signal yo'q. Bu odatiy: shartlar qat'iy, signal ko'p kunlarda chiqmaydi. Narx va hajm mos kelganda o'zim xabar beraman."]
    L += ["", "Bo'limni tanlang yoki kompaniyani so'rang: <code>/signal AAPL</code>"]
    lost = [t for t in s.get("no_data").split() if t in s.watchlist()]
    if lost:
        L += ["", "Ma'lumot yo'q yoki savdosi to'xtagan: " + ", ".join(lost[:30])]
    return tr("\n".join(L)), Kb([[Btn(f"{tr(name)} ({n.get(k, 0)})", callback_data=f"s:p:{k}:0")] for k, name in signallar.NAMES.items()])


def signal_page(s: Store, st: str, n: int) -> tuple[str, Kb]:
    rows, last = signallar.page(s, st, n)
    L = [f"<b>{signallar.NAMES[st]}</b> ({n + 1}/{last})", ""] + ([signallar.line(x) for x in rows] or ["Hozir bu bo'limda aksiya yo'q."])
    if rows:
        L += ["", "f/r: foyda/risk. " + ("Kattasi oldinda." if st in (signallar.ZONE, signallar.CONF, signallar.NEAR, signallar.FAR) else "Kuchlisi oldinda."), "Sababini ko'rish uchun tickerni bosing."]
    ts = [Btn(x["t"], callback_data=f"s:t:{x['t']}") for x in rows]
    move = [Btn(tr(t), callback_data=f"s:p:{st}:{i}") for t, i in (("◀️ Oldingi", n - 1), ("Keyingi ▶️", n + 1)) if 0 <= i < last]
    return tr("\n".join(L)), Kb([*[ts[i:i + 4] for i in range(0, len(ts), 4)], move, [Btn(tr("📡 Bo'limlar"), callback_data="s:home")]])


async def signal(update: Update, ctx: Ctx) -> None:
    s = store(ctx)
    if ctx.args:
        await signal_card(update, ctx, data.norm(ctx.args[0]))
    elif signallar.counts(s):
        text, kb = signal_home(s, ctx.bot_data)
        await say(update, text, raw=True, reply_markup=kb)
    elif ctx.bot_data["scan_lock"].locked():
        await say(update, busy_text(ctx.bot_data))
    elif ctx.bot_data.get("fill"):
        k, n = ctx.bot_data["fill"]
        await say(update, f"⏳ Yangi kompaniyalar yuklanyapti: {k}/{n}. Birinchi signallar bir necha daqiqada chiqadi.")
    else:
        await skaner(update, ctx)


async def signal_card(update: Update, ctx: Ctx, t: str) -> None:
    """Saqlangan karta jonli narx bilan. Karta bo'lmasa, tahlil qilib tuzadi."""
    qoshimcha.remember(update, ctx, t)
    x, live, h = signallar.load(store(ctx), t), None, None
    if x:
        try:
            h = (await asyncio.to_thread(data.histories, [t])).get(t)
            if h is not None and len(h) >= 40:
                live, x["conf"], x["day"] = float(h["Close"].iloc[-1]), taymfreym.confirm(h), h.index[-1].date().isoformat()
        except Exception as e:
            log.warning("jonli narx %s: %s", t, e)
    else:
        a = await analyse(t)
        x, live, h = signallar.build(a, dt.datetime.now(TASHKENT).date()), a.company.price, a.company.history
    p = x["plan"]
    now, closed = dt.datetime.now(NEW_YORK), ""
    if signallar.place(live or x["p"], p, x["armed"], x["avoid"], x["conf"]) in (signallar.ZONE, signallar.CONF) and not market_open(now):
        closed = f"\n\n{qoshimcha.market_line(now)}\nOchilganda narx hali zonada bo'lsagina kiring."
    await trend_photo(update.effective_message, t, h, p)
    await say(update, signallar.card(x, live) + closed + (f"\n\nNechta olish: <code>/hajm {t} {p['entry']:.2f} {p['stop']:.2f}</code>" if p and x["armed"] else ""),
              reply_markup=qoshimcha.card_buttons(t))


async def signal_press(update: Update, ctx: Ctx, what: str) -> None:
    act, _, x = what.partition(":")
    if act == "t":
        await signal_card(update, ctx, x)
        return
    st, _, n = x.partition(":")
    text, kb = signal_home(store(ctx), ctx.bot_data) if act == "home" else signal_page(store(ctx), st, int(n))
    try:
        await update.callback_query.edit_message_text(text, parse_mode=ParseMode.HTML, disable_web_page_preview=True, reply_markup=kb)
    except BadRequest as e:
        if "not modified" not in str(e).lower():
            raise


async def first_cards(ctx: Ctx) -> None:
    """Yangilanishdan keyin signallar hali yo'q yoki eski ko'rinishda bo'lsa, 18:00 ni kutmasdan bir marta hisoblaydi.
    Yahoo javob bermagan yoki hisobotlar yuklanib bo'lmagan bo'lsa, keyingi safar davom etadi."""
    s, bd = store(ctx), ctx.bot_data
    if not s.get("owner") or not s.watchlist() or bd["scan_lock"].locked() or bd.get("filling"):
        return
    waited = time.monotonic() - bd.get("fill_at", -3600) >= 3600
    if s.get("cards_v") != CARDS and waited or len(s.missing()) >= 10 and waited:
        await run_scan(ctx.bot, bd)


# ---------- kripto (faqat egasi va u ruxsat bergan akkauntlar) ----------
COIN_FRESH = 900        # tangalar grafigi shuncha soniyada bir qayta hisoblanadi


async def crypto(bd: dict, work: Callable) -> object:
    """crypto_signal.Signal bilan alohida oqimda ishlaydi: undagi tarmoq so'rovi botni to'xtatib qo'ymaydi, baza ham shu oqimda ochiladi."""
    def run() -> object:
        db = crypto_signal.open_db(bd["db"].parent / "crypto.db")
        try:
            return work(crypto_signal.Signal(db, None, capital=bd["store"].get("crypto_capital") or None))
        finally:
            db.close()
    async with bd["crypto_lock"]:       # bitta xarid ikki marta yozilmasin
        return await asyncio.to_thread(run)


async def coins_load(bd: dict, names: list[str]) -> dict[str, dict]:
    """Tangalarning yangi grafigi va rejasi. Kelmagani eski holida qoladi."""
    def work(c: object) -> tuple[dict, dict, dict]:
        return qoshimcha.coin_bars(names), {t: c.buys(t) for t in crypto_signal.PLAN}, {t: c.amount(t) for t in crypto_signal.PLAN}
    bars, buys, size = await crypto(bd, work)
    have = bd.setdefault("coins", {})
    for t, h in bars.items():
        d = await asyncio.to_thread(taymfreym.coin, h, min((b[0] for b in buys[t]), default=None))
        if d:
            have[t] = d | {"t": t, "h": h, "at": time.monotonic(), "time": dt.datetime.now(TASHKENT), "buys": [b[0] for b in buys[t]], "size": size[t]}
    return have


async def coins(bd: dict) -> dict[str, dict]:
    have = bd.get("coins", {})
    old = [t for t in crypto_signal.PLAN if t not in have or time.monotonic() - have[t]["at"] > COIN_FRESH]
    return await coins_load(bd, old) if old else have


async def coin_say(update: Update, ctx: Ctx, t: str = "", head: str = "") -> None:
    """Tanga nomi berilsa grafik va sabablar, berilmasa hammasining holati."""
    if guest():
        return
    if not crypto_signal:
        await say(update, "crypto_signal.py fayli topilmadi. Uni GitHub'da app.py turgan papkaga yuklang.")
        return
    if t and t not in crypto_signal.PLAN:
        await say(update, f"{esc(t)} rejada yo'q. Rejadagilar: {', '.join(crypto_signal.PLAN)}")
        return
    await ctx.bot.send_chat_action(update.effective_chat.id, ChatAction.TYPING)
    bd = ctx.bot_data
    have = await coins(bd)
    if t:
        have = await coins_load(bd, [t])
    if not have or t and t not in have:
        await say(update, head + "Binance narxlari hozir olinmadi, birozdan keyin qayta urinib ko'ring.")
        return
    if not t:
        names = [Btn(c, callback_data=f"c:{c}") for c in crypto_signal.PLAN]
        await say(update, qoshimcha.coins_text(have, crypto_signal.PLAN), reply_markup=Kb([names[i:i + 6] for i in range(0, len(names), 6)]))
        return
    d = have[t]
    store(ctx).set(f"last:{update.effective_chat.id}", f"c:{t}")
    await update.effective_message.reply_photo(await asyncio.to_thread(qoshimcha.coin_chart, d))
    await say(update, head + qoshimcha.coin_text(d, have.get("BTC"), crypto_signal), reply_markup=Kb([[
        Btn(tr("🔄 Yangilash"), callback_data=f"c:{t}"), Btn(tr("🪙 Hamma tangalar"), callback_data="c:")]]))


async def kripto(update: Update, ctx: Ctx) -> None:
    if ctx.args and ctx.args[0].lower() == "kapital":
        x = number("".join(ctx.args[1:])) if ctx.args[1:] else 0
        if not 0 < x < 1e9:
            await say(update, "Bunday yozing: <code>/kripto kapital 2000</code>")
            return
        store(ctx).set("crypto_capital", x)
        ctx.bot_data.pop("coins", None)
        await say(update, f"✅ Kripto kapitali: {usd(x)}. Har kirishdagi summa shundan hisoblanadi.")
        return
    await coin_say(update, ctx, ctx.args[0].upper() if ctx.args else "")


async def coin_record(update: Update, ctx: Ctx, cmd: str) -> None:
    """/olindi va /bekor: yozuvni crypto_signal yuritadi, javobga yangi reja qo'shiladi."""
    if not crypto_signal:
        await coin_say(update, ctx)
        return
    t = ctx.args[0].upper() if ctx.args else ""

    def work(c: object) -> tuple[int, str, list]:
        was = len(c.buys(t))
        return was, c.handle(" ".join([cmd, *ctx.args])), c.buys(t)
    was, ans, buys = await crypto(ctx.bot_data, work)
    if len(buys) == was:        # yozilmadi: sababi crypto_signal javobida
        await say(update, "Bunday yozing: <code>/bekor BTC</code>" if cmd == "/bekor" and not t else esc(ans, quote=False))
        return
    store(ctx).set(f"coin_told:{t}", "")
    ctx.bot_data.get("coins", {}).pop(t, None)
    head = f"✅ Yozib qo'ydim: {t}, {len(buys)}-xarid, {crypto_signal.num(buys[-1][0])} $." if len(buys) > was else "✅ Oxirgi yozuv o'chirildi."
    await coin_say(update, ctx, t, head + "\n\n")


async def olindi(update: Update, ctx: Ctx) -> None:
    await coin_record(update, ctx, "/olindi")


async def bekor(update: Update, ctx: Ctx) -> None:
    await coin_record(update, ctx, "/bekor")


async def crypto_job(ctx: Ctx) -> None:
    """Har daqiqada narx, har 15 daqiqada grafik. Narx zonaga tushganda va kirish tasdiqlanganda egasiga xabar, bir holat 5 kunda bir marta."""
    bd, s = ctx.bot_data, ctx.bot_data["store"]
    if not crypto_signal or not s.get("owner"):
        return
    try:
        have = await coins(bd)
        price = await crypto(bd, lambda c: c.live(list(crypto_signal.PLAN)))
        fell = [t for t, d in have.items() if d["st"] == taymfreym.LATER and d["plan"]["stop"] < price.get(t, 0) <= d["plan"]["entry"]]
        if fell:
            have = await coins_load(bd, fell)
        today, L, told = dt.datetime.now(TASHKENT).date(), [], []
        for t in crypto_signal.PLAN:
            d = have.get(t)
            if not d or d["st"] not in (taymfreym.BUY, taymfreym.HOLD_ON) or len(d["buys"]) >= crypto_signal.ENTRIES:
                continue
            st, _, day = s.get(f"coin_told:{t}").partition(" ")
            recent = bool(day) and (today - dt.date.fromisoformat(day)).days < 5
            if recent and (st == d["st"] or d["st"] == taymfreym.HOLD_ON):
                continue
            L.append(qoshimcha.coin_alert(d))
            told.append((t, d["st"]))
        if L:
            await tell(ctx.bot, s, "🔔 <b>Kripto signal</b>\n\n" + "\n\n".join(L) + "\n\nGrafik va to'liq sabablari: tanga tugmasini bosing. Olsangiz, yozib qo'ying: <code>/olindi BTC 45000</code>",
                       kb=lambda lang: Kb([[Btn(t, callback_data=f"c:{t}") for t, _ in told[i:i + 5]] for i in range(0, len(told), 5)]))
            for t, st in told:          # faqat yuborilgach belgilanadi
                s.set(f"coin_told:{t}", f"{st} {today}")
    except (TelegramError, TimeoutError, OSError, ValueError, KeyError) as e:
        log.warning("kripto tekshiruvi: %s", e)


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
    return scan.trading_day(n.date()) and dt.time(9, 30) <= n.time() <= scan.close_time(n.date()).replace(minute=5)


async def watch_prices(ctx: Ctx) -> None:
    """Har 3 daqiqada: skaner rejalari, ogohlantirishlar hamda pozitsiyalarning stop va TP darajalari."""
    s, owner = store(ctx), store(ctx).get("owner")
    if not owner or not market_open(dt.datetime.now(dt.timezone.utc)):
        return
    await kunda.at_open(ctx.bot, s)
    alerts, pos = s.run("SELECT * FROM alerts"), s.positions()
    watched = set(s.watchlist())
    plans = [dict(r) for r in s.run("SELECT * FROM signals WHERE armed=1 AND told=0 AND green>=?", int(s.get("least", str(scan.LEAST))))
             if r["ticker"] in watched]
    await qoshimcha.late_confirm(ctx, watched)
    seen = ctx.bot_data["seen"]
    theirs = await asyncio.to_thread(followed, ctx.bot_data)
    need = ({r["ticker"] for _, _, x, y in theirs for r in (*x, *y)} | {r["ticker"] for r in alerts} | {p["ticker"] for p in pos if p["stop"] or p["tp"]}
            | set(scan.due(plans, seen, time.monotonic())))
    if not need:
        return
    prices = await asyncio.to_thread(data.quotes, sorted(need))
    seen.update({t: (time.monotonic(), p) for t, p in prices.items()})
    hits = [(r, prices[r["ticker"]]) for r in plans
            if r["ticker"] in prices and scan.in_zone(prices[r["ticker"]], r["entry"], r["stop"])]
    if hits:
        cards = {r["ticker"]: signallar.load(s, r["ticker"]) for r, _ in hits}
        conf = await qoshimcha.confirmed([r["ticker"] for r, _ in hits])
        mine = sinov.sure(s, conf, [r["ticker"] for r, _ in hits])        # kanal qoidasi o'zgarmaydi: u faqat bugungi tasdiqqa qaraydi
        await kunlik.entry_note(ctx.bot, ctx.bot_data, scan.alert(hits, {t: x["pro"] for t, x in cards.items() if x}, mine, {t: x["con"] for t, x in cards.items() if x}), hits, mine)
        sinov.record(s, hits, mine)
        for r, _ in hits:
            s.run("UPDATE signals SET told=? WHERE ticker=?", 1 if mine.get(r["ticker"], {"ok": False})["ok"] else 2, r["ticker"])
        await qoshimcha.channel_alert(ctx.bot, s, hits, cards, conf)
    await levels(s, alerts, pos, prices, lambda text: tell(ctx.bot, s, text))
    for g, uid, alerts, pos in theirs:
        try:
            await levels(g, alerts, pos, prices, lambda text, uid=uid, g=g: ctx.bot.send_message(uid, tr(text, lang_of(g, uid)), parse_mode=ParseMode.HTML))
        except TelegramError as e:          # botni bloklagan mehmon boshqalarga xalaqit bermasin
            log.warning("mehmonga xabar bormadi: %s", e)


def followed(bd: dict) -> list[tuple[Guest, str, list, list]]:
    """Ogohlantirish yoki stop qo'ygan mehmonlar: (bazasi, akkaunti, ogohlantirishlar, pozitsiyalar)."""
    out = []
    if bd["store"].get("open", "1") != "1":
        return out
    for uid in guests(bd):
        if bd["store"].get(f"ask:{uid}") == "denied":
            continue
        g = bd["guests"].get(uid) or Guest(guest_file(bd, uid), bd["db"])
        alerts, pos = g.run("SELECT * FROM alerts"), [p for p in g.positions() if p["stop"] or p["tp"]]
        if alerts or pos:
            out.append((g, uid, alerts, pos))
    return out


async def levels(s: Store, alerts: list, pos: list, prices: dict[str, float], send: Callable) -> None:
    """Narx ogohlantirishlari hamda pozitsiyalarning stop va TP darajalari."""
    for r in alerts:
        p = prices.get(r["ticker"])
        if p is not None and (p >= r["level"] if r["up"] else p <= r["level"]):
            await send(f"🔔 {r['ticker']} {usd(r['level'])} darajaga yetdi. Hozir {usd(p)}. {esc(r['note'])}".strip())
            s.run("DELETE FROM alerts WHERE id=?", r["id"])
    for r in pos:
        if r["qty"] < 0:            # short: daraja teskari ishlaydi, bot uni kuzatmaydi
            continue
        p = prices.get(r["ticker"])
        hit = "" if p is None else "stop" if r["stop"] and p <= r["stop"] else "tp" if r["tp"] and p >= r["tp"] else ""
        if hit and hit != r["hit"]:
            name = "🛑 Stop" if hit == "stop" else "🎯 TP"
            await send(f"{name}: {r['ticker']} {usd(p)} (daraja {usd(r[hit])}). "
                                   "Bot sotmaydi, IBKR'da tekshiring." + ("" if r["acct"] else f" Yopgach: /yop {r['ticker']} narx"))
            s.run("UPDATE positions SET hit=? WHERE id=?", hit, r["id"])


# ---------- yangiliklar va kanal ----------
def draft_buttons(key: str, again: bool) -> Kb:
    return Kb([[Btn(tr("✅ Kanalga chiqarish"), callback_data=f"p:y:{key}")] + [Btn(tr("🔄 Boshqacha yoz"), callback_data="p:n:")] * again])


async def offer(bot: Bot, s: Store, chat: str, text: str, png: object = None, again: bool = False) -> tuple[str, int]:
    """Post qoralamasi: (kaliti, xabar raqami). Kanalga tugma bosilganda (yoki avto rejimda) aynan shu ko'rinishda nusxalanadi."""
    LANG.set(lang_of(s, chat))      # tugmalar akkaunt tilida, post esa kanal tilida (o'zbekcha)
    key = secrets.token_hex(4)
    s.set(f"draft:{key}", "open")
    kw = {"parse_mode": ParseMode.HTML, "reply_markup": draft_buttons(key, again)}
    if png and news.plain_len(text) <= news.CAPTION:
        m = await bot.send_photo(chat, png, caption=text, **kw)
    else:
        m = await bot.send_message(chat, text, disable_web_page_preview=True, **kw)
    imkon.keep_draft(s, key, text, m.photo[-1].file_id if m.photo else "")
    return key, m.message_id


def draft_of(m: Message | None) -> str:
    """Javob berilgan xabar qoralama bo'lsa, uning kaliti."""
    for b in (b for row in (m.reply_markup.inline_keyboard if m and m.reply_markup else ()) for b in row):
        if str(b.callback_data).startswith("p:y:"):
            return b.callback_data[4:]
    return ""


async def edit_draft(update: Update, ctx: Ctx, old: str) -> None:
    m, s = update.message, store(ctx)
    s.set(f"draft:{old}", "closed")
    photo = m.reply_to_message.photo
    await offer(ctx.bot, s, str(m.chat_id), m.text_html, photo[-1].file_id if photo else None)


async def release(bot: Bot, s: Store, key: str, chat: object, message: int) -> str:
    """Qoralamani kanalga bir marta chiqaradi, natijasini matn qilib qaytaradi."""
    if not s.get("channel"):
        return "Kanal hali ulanmagan, shuning uchun post chiqmadi. Ulash: /kanal"
    if not s.run("UPDATE settings SET value='closed' WHERE key=? AND value='open' RETURNING key", f"draft:{key}"):
        return "Bu post allaqachon chiqarilgan yoki yangisi bilan almashtirilgan."
    try:
        await bot.copy_message(s.get("channel"), chat, message)
    except Exception as e:
        log.warning("kanalga chiqmadi: %s", e)
        if isinstance(e, TimedOut):         # post chiqqan bo'lishi mumkin: takrorlamaymiz
            return "Telegram javob bermadi. Kanalni tekshiring: post chiqqan bo'lishi mumkin."
        s.set(f"draft:{key}", "open")
        qoshimcha.mark(s, qoshimcha.reason(e))
        return f"❌ Kanalga chiqmadi: {qoshimcha.reason(e)}. Tuzatish: /kanal, keyin post ostidagi tugmani qayta bosing."
    qoshimcha.mark(s)
    await bot.edit_message_reply_markup(chat, message)
    await imkon.after_draft(bot, s, key)
    return f"✅ {esc(s.get('channel_name'))} kanaliga chiqdi."


async def publish(update: Update, ctx: Ctx, key: str) -> None:
    m = update.callback_query.message
    if not store(ctx).get("channel"):
        await ask_channel(update, store(ctx), "Kanal hali ulanmagan, shuning uchun post chiqmadi. Ulagach, shu postning tugmasini qayta bosing.")
        return
    await say(update, await release(ctx.bot, store(ctx), key, m.chat.id, m.message_id))


def mine(s: Store) -> set[str]:
    return set(s.watchlist()) | {r["ticker"] for r in s.positions()}


def open_pack(p: news.Pack, s: Store) -> news.Pack:
    """Mehmonga: egasining pozitsiyalari hisobotlar ro'yxatidan bilinib qolmasin, AI kalitiga oid xato ham ko'rinmasin."""
    if not guest():
        return p
    seen = {r["ticker"] for r in s.run(s.scope)}
    return replace(p, earnings=[x for x in p.earnings if x[1] in seen], error="")


async def get_pack(bd: dict) -> news.Pack:
    """20 daqiqa ichida qayta so'ralsa, manba va AI limitini behuda sarflamaydi. Mehmonga 6 soatlik nusxa ham bo'ladi, xatodan keyin yarim soat kutiladi."""
    async with bd["news_lock"]:
        at, p = bd.get("pack") or (0.0, None)
        if guest():
            if p and time.monotonic() - at < 21600:
                return p
            tried, bad = bd.get("pack_bad") or (0.0, None)
            if bad and time.monotonic() - tried < 1800:
                return bad
            ai.SPEND.set(None)          # umumiy xabarnoma, mehmonning shaxsiy limitidan olinmaydi
        if p is None or time.monotonic() - at > 1200:
            p = await news.gather(mine(bd["store"]), dt.datetime.now(dt.timezone.utc), qoshimcha.firms(bd["store"]), qoshimcha.caps(bd["store"]))
            bd["pack_bad" if p.error else "pack"] = (time.monotonic(), p)
        return p


NOTHING = "Bugungi xabarlarda kanal qoidasiga mos (AAOIFI bo'yicha dastlab mos kompaniyalar yoki umumiy bozor) mavzu topilmadi"


async def send_post(bot: Bot, s: Store, chat: str, p: news.Pack, auto: bool = False) -> None:
    """Qoralama yuboradi. auto: kanalga o'zi chiqaradi, manbada yo'q raqam bo'lsa esa tasdiq kutadi."""
    day = dt.datetime.now(TASHKENT).date()
    if not p.text or not p.text["bandlar"]:
        s.set("post_note", f"{day} post tayyor bo'lmadi: {p.error or NOTHING}")
        await bot.send_message(chat, tr("Post tayyorlanmadi. " + (p.error or NOTHING), lang_of(s, chat)))
        return
    text, doubt = news.post(p, day)
    if auto and (doubt or p.stray):     # manbada yo'q raqam yoki mos bo'lmagan kompaniya chiqsa, bir marta qayta yozdiriladi
        again = replace(p, text=None, error="", stray=[])
        await news.write(again, day)
        if again.text and again.text["bandlar"]:
            p, (text, doubt) = again, news.post(again, day)
        if doubt and not p.stray:       # baribir qolsa, o'sha gaplar tashlab yuboriladi va post kutib qolmaydi
            p = news.trim(p, day)
            text, doubt = news.post(p, day)
    png = await asyncio.to_thread(charts.card, p.market, day) if p.market else None
    key, message = await offer(bot, s, chat, text, png, again=True)
    if auto and not doubt and not p.stray:
        said = await release(bot, s, key, chat, message)
        s.set("post_note", f"{day} " + ("post chiqdi" if s.get(f"draft:{key}") == "closed" else "post chiqmadi, sababi yuqorida"))
        await bot.send_message(chat, tr(said + ("\nAvtomatik rejimni o'chirish: /kanal tasdiq" if qoshimcha.auto(s) else ""), lang_of(s, chat)), parse_mode=ParseMode.HTML)
        return
    if auto:
        s.set("post_note", f"{day} post tasdig'ingizni kutyapti: " + (f"mos bo'lmagan kompaniya {', '.join(p.stray)}" if p.stray else f"manbada yo'q raqam {', '.join(doubt)}"))
    else:
        s.set(f"last:{chat}", f"p:{key}:{message}")
    await bot.send_message(chat, tr(("⚠️ Manbada topilmagan raqamlar, tekshiring: " + ", ".join(doubt) + "\n\n" if doubt else "")
                           + (f"⚠️ AAOIFI bo'yicha dastlab mos deb topilmagan kompaniya bor: {', '.join(p.stray)}. Shuning uchun kanalga o'zi chiqmadi.\n\n" if p.stray else "")
                           + "Post sarlavhalar asosida yozildi, chiqarishdan oldin havolalarni ko'rib chiqing. "
                             "Matnni o'zgartirish uchun postga javob (reply) qilib yangi matnni yuboring."
                           + ("" if s.get("channel") else "\n\n📢 Kanal ulanmagan, shuning uchun bu post kanalga o'zi chiqmadi. Ulash: pastdagi \"📢 Kanalni tanlash\" tugmasi."), lang_of(s, chat)),
                           reply_markup=None if s.get("channel") else tugma.keyboard(lang_of(s, chat), pick=True, s=s))


async def rewrite(update: Update, ctx: Ctx) -> None:
    old = await get_pack(ctx.bot_data)
    p = replace(old, text=None, error="")
    await ctx.bot.send_chat_action(update.effective_chat.id, ChatAction.TYPING)
    await news.write(p, dt.datetime.now(TASHKENT).date())
    if p.text:
        ctx.bot_data["pack"] = (time.monotonic(), p)
        s = store(ctx)
        s.set(f"draft:{draft_of(update.callback_query.message)}", "closed")
    await send_post(ctx.bot, store(ctx), str(update.effective_chat.id), p)


async def post(update: Update, ctx: Ctx) -> None:
    await say(update, "Post tayyorlanyapti, 1-2 daqiqa kuting.")
    await send_post(ctx.bot, store(ctx), str(update.effective_chat.id), await get_pack(ctx.bot_data))


async def news_now(update: Update, ctx: Ctx) -> None:
    """Egasi "kanalga yangilik tashla" dedi: bugungi post hozir chiqadi."""
    s, day = store(ctx), str(dt.datetime.now(TASHKENT).date())
    if not s.get("channel"):
        await ask_channel(update, store(ctx), "Kanal hali ulanmagan, shuning uchun yangilik chiqara olmayman. Ulangach, bugungi post o'zi chiqadi.")
        return
    if s.get("post_note") == f"{day} post chiqdi":
        await say(update, "Bugungi yangilik posti kanalga chiqqan. Yana bitta kerak bo'lsa, tayyorlab beraman, siz tasdiqlaysiz.",
                  reply_markup=Kb([[Btn(tr("📝 Hozir post tayyorlash"), callback_data="m:post:")]]))
        return
    if s.get("post_day") == day and time.time() - float(s.get("post_try", "0")) < 180:
        await say(update, "Post hozir tayyorlanyapti, 1-2 daqiqa kuting.")
        return
    s.set("post_day", day)          # avtomatik post ham shu paytda chiqib ketmasin
    s.set("post_try", time.time())
    await say(update, "Post tayyorlanyapti, 1-2 daqiqa kuting.")
    p = await get_pack(ctx.bot_data)
    if not (p.text and p.text["bandlar"]):
        s.set("post_day", "")
    await send_post(ctx.bot, s, str(update.effective_chat.id), p, auto=True)


@usage("/yangiliklar 8:30")
async def yangiliklar(update: Update, ctx: Ctx) -> None:
    s, a = store(ctx), "" if guest() else " ".join(ctx.args).lower()
    if a in ("ochir", "yoq"):
        s.set("news", int(a == "yoq"))
        await say(update, "Kunlik xabarnoma " + (f"yoqildi, vaqti {s.get('news_time', '08:30')}." if a == "yoq" else "o'chirildi. Yoqish: /yangiliklar yoq"))
    elif a:
        t = dt.datetime.strptime(a, "%H:%M")
        s.set("news_time", f"{t:%H:%M}")
        s.set("news", 1)
        await say(update, f"Kunlik xabarnoma endi har kuni {t:%H:%M} da keladi (Toshkent vaqti).")
    else:
        await ctx.bot.send_chat_action(update.effective_chat.id, ChatAction.TYPING)
        await say(update, news.brief(open_pack(await get_pack(ctx.bot_data), s), dt.datetime.now(TASHKENT).date(), LANG.get()), raw=True)


def channel_mode(s: Store) -> str:
    if qoshimcha.auto(s):
        on = s.get("chan_signals", "1") == "1"
        return (f"Rejim: avtomatik. Kunlik post har kuni {s.get('news_time', '08:30')} da kanalga o'zi chiqadi, Fed qarorlari va iqtisodiy ma'lumotlar chiqishi bilan. "
                "Manbada topilmagan raqam bo'lsa, sizdan tasdiq kutadi. Tasdiqli rejimga qaytish: /kanal tasdiq\n"
                + ("Signallar: tasdiq kelganda alohida post, kuniga ko'pi bilan 5 ta. Natijasi javob bo'lib, haftalik hisobot shanba 10:00 da chiqadi. Birja kunlari 18:00 da kuzatuvdagi eng kuchli 3 ta aksiya. Kanalga faqat AAOIFI bo'yicha dastlab mos aksiyalar chiqadi, botda esa hammasi keladi. Pozitsiya va summalaringiz kanalga chiqmaydi."
                   if on else "Signallar kanalga chiqmaydi.") + ("\n💡 Har kuni 13:00 da bitta bilim posti chiqadi." if xizmat.tips_on(s) else "") + ("\n🗳 Har yakshanba 17:00 da so'rovnoma yoki viktorina chiqadi." if qulaylik.polls_on(s) else ""))
    return "Rejim: tasdiqli. Post faqat siz tugmani bosganda chiqadi. O'zi chiqishi uchun: /kanal avto"


CONNECT = """1. Pastdagi "📢 Kanalni tanlash" tugmasini bosing.
2. Kanalingizni tanlang va botga ruxsat bering. Kanal o'zi ulanadi.

Tugma ko'rinmasa: botni kanalga administrator qiling, keyin kanaldagi istalgan postni shu yerga yuboring (forward)."""


def pick_channel() -> KeyboardButtonRequestChat:
    """Telegramning o'z oynasi: egasi kanalini tanlaydi, bot unda administrator bo'ladi, kanal raqami botga keladi. Yopiq kanalga ham yaraydi."""
    no = dict.fromkeys(("is_anonymous", "can_delete_messages", "can_manage_video_chats", "can_restrict_members", "can_change_info", "can_invite_users",
                        "can_post_stories", "can_edit_stories", "can_delete_stories"), False)
    return KeyboardButtonRequestChat(1, chat_is_channel=True, bot_administrator_rights=ChatAdministratorRights(**no, can_manage_chat=True, can_promote_members=False, can_post_messages=True),
                                     user_administrator_rights=ChatAdministratorRights(**no, can_manage_chat=True, can_promote_members=True, can_post_messages=True))


async def ask_channel(update: Update, s: Store, head: str = "") -> None:
    await say(update, (head + "\n\n" if head else "") + CONNECT, reply_markup=tugma.keyboard(pick=True, s=s))


async def writable(bot: Bot, channel: object) -> str:
    """Bot kanalga yoza oladimi. Yozolmasa, sababi."""
    try:
        me = await bot.get_chat_member(channel, bot.id)
    except TelegramError as e:
        return qoshimcha.reason(e)
    return "" if getattr(me, "can_post_messages", False) else "botda \"Xabar joylash\" huquqi yo'q"


async def connect(bot: Bot, bd: dict, uid: str, channel: object, title: str = "") -> str:
    """Kanalni tekshirib ulaydi va egasiga aytadi. Ulanmasa, sababini qaytaradi."""
    s = bd["store"]
    try:
        chat = await bot.get_chat(channel)
    except TelegramError as e:
        return qoshimcha.reason(e)
    why = "bu kanal emas" if chat.type != "channel" else await writable(bot, chat.id)
    if why:
        return why
    name = title or chat.title or "Kanal"
    for k, v in {"channel": chat.id, "channel_name": name, "channel_user": chat.username or "", "auto": 1, "chan_err": "", "chan_off": ""}.items():
        s.set(k, v)
    if s.get("post_note") != f"{dt.datetime.now(TASHKENT).date()} post chiqdi":       # bugungi post hali chiqmagan bo'lsa, hozir chiqadi
        s.set("post_day", "")
        s.set("post_try", 0)
    lang = lang_of(s, uid)
    await bot.send_message(uid, tr(f"✅ {esc(name)} ulandi. {qoshimcha.first_post(s)}", lang), parse_mode=ParseMode.HTML, reply_markup=tugma.keyboard(lang, s=s))
    await bot.send_message(uid, tr(channel_mode(s), lang), parse_mode=ParseMode.HTML, reply_markup=channel_buttons(s))
    await qoshimcha.resume(bot, s, bd, uid)
    return ""


async def picked(update: Update, ctx: Ctx) -> None:
    """Egasi "Kanalni tanlash" tugmasida kanalini tanladi."""
    if guest():
        return
    why = await connect(ctx.bot, ctx.bot_data, str(update.effective_user.id), update.message.chat_shared.chat_id, update.message.chat_shared.title or "")
    if why:
        await ask_channel(update, store(ctx), f"Kanal ulanmadi: {why}.")


async def forwarded(update: Update, ctx: Ctx) -> None:
    """Kanaldagi post botga yuborilsa ham kanal ulanadi. Boshqa forwardlar oddiy xabar kabi ishlaydi."""
    m, s = update.message, store(ctx)
    o = m.forward_origin
    if isinstance(o, MessageOriginChannel) and not guest() and str(o.chat.id) != s.get("channel") and (not s.get("channel") or not await writable(ctx.bot, o.chat.id)):
        why = await connect(ctx.bot, ctx.bot_data, str(update.effective_user.id), o.chat.id)
        if why:
            await ask_channel(update, store(ctx), f"{esc(o.chat.title or 'Kanal')} ulanmadi: {why}.")
        return
    fn = plain if m.text else qoshimcha.photo if m.photo else lesson_file if m.document else None
    if fn:
        await fn(update, ctx)


async def channel_seen(update: Update, ctx: Ctx) -> None:
    """Bot oldindan administrator bo'lgan, lekin ulanmagan kanalda yangi post chiqdi: kanal egasiniki bo'lsa, ulanadi."""
    s, chat = ctx.bot_data["store"], update.channel_post.chat
    owner, seen = s.get("owner"), ctx.bot_data.setdefault("chan_seen", {})
    if s.get("channel") or not owner or s.get("chan_off") == str(chat.id) or time.monotonic() - seen.get(chat.id, -3600) < 3600:
        return
    seen[chat.id] = time.monotonic()
    try:
        who = await ctx.bot.get_chat_member(chat.id, int(owner))
    except TelegramError as e:
        log.warning("kanal egasi tekshirilmadi: %s", e)
        return
    if who.status in ("creator", "administrator"):       # begona kanalga hech narsa chiqmasin
        await connect(ctx.bot, ctx.bot_data, owner, chat.id)


async def channel_state(bot: Bot, s: Store) -> str:
    """Kanal ishlayaptimi va bugun nega post chiqmagani."""
    now, why = dt.datetime.now(TASHKENT), await writable(bot, s.get("channel"))
    day, _, note = s.get("post_note").partition(" ")
    L = [f"Ulangan kanal: <b>{esc(s.get('channel_name'))}</b>. Uzish: <code>/kanal ochir</code>",
         f"❌ Hozir yoza olmayman: {why}. Botni kanalda administrator qilib, \"Xabar joylash\" huquqini bering." if why else "✅ Kanalga yoza olaman.",
         f"Oxirgi post: {s.get('chan_last') or "hali yo'q"}"]
    if s.get("chan_err"):
        L.append(f"Oxirgi xato: {s.get('chan_err')}")
    if day == str(now.date()):
        L.append(f"Bugungi yangilik: {note}")
    elif not qoshimcha.auto(s):
        L.append("Bugungi yangilik: tasdiqli rejim, tugmani bosganingizda chiqadi")
    else:
        L.append("Bugungi yangilik: " + (f"{s.get('news_time', '08:30')} dan keyin chiqadi" if now.time() < dt.time.fromisoformat(s.get("news_time", "08:30")) else
                                            "5-10 daqiqada chiqadi" if qoshimcha.post_time(s, now) else "bugun chiqmadi, ertaga chiqadi"))
    if not scan.trading_day(dt.datetime.now(NEW_YORK).date()):
        L.append("Bugun birja yopiq: signal chiqmaydi, faqat yangilik.")
    if miniapp.on_server() and DATA_DIR == ROOT:
        L.append("⚠️ Railway'da Volume ulanmagan: har yangilanishda kanal va boshqa sozlamalar o'chib ketadi.")
    return "\n".join(L)


async def kanal(update: Update, ctx: Ctx) -> None:
    s = store(ctx)
    if not ctx.args:
        if not s.get("channel"):
            tugma.expect(ctx, "kanal")
            await ask_channel(update, store(ctx), "📢 <b>Kanal ulanmagan</b>\nShuning uchun yangilik va signallar kanalga chiqmayapti.")
            return
        await say(update, await channel_state(ctx.bot, s) + "\n\n" + channel_mode(s), reply_markup=channel_buttons(s))
        return
    if ctx.args[0].lower() in ("avto", "tasdiq"):
        s.set("auto", int(ctx.args[0].lower() == "avto"))
        await say(update, channel_mode(s) + ("" if s.get("channel") else "\n\nKanal hali ulanmagan: /kanal"), reply_markup=channel_buttons(s))
        return
    if ctx.args[0].lower() == "ochir":
        s.set("chan_off", s.get("channel"))
        s.set("channel", "")
        await say(update, "Kanal uzildi, endi post chiqarib bo'lmaydi.")
        return
    name = "@" + ctx.args[0].rstrip("/").rsplit("/", 1)[-1].lstrip("@")
    why = await connect(ctx.bot, ctx.bot_data, str(update.effective_user.id), name)
    if why:
        await ask_channel(update, store(ctx), f"{esc(name)} ulanmadi: {why}.")
        return
    ctx.user_data.pop("wait", None)


def channel_buttons(s: Store) -> Kb | None:
    if not s.get("channel"):
        return None
    auto, on = qoshimcha.auto(s), s.get("chan_signals", "1") == "1"
    return Kb([[Btn(tr("👆 Tasdiqlab chiqaraman" if auto else "🤖 O'zi chiqsin"), callback_data=f"m:kanal:{'tasdiq' if auto else 'avto'}")],
               *([[Btn(tr("📡 Signallarni kanalga chiqarmaslik" if on else "📡 Signallarni kanalga chiqarish"), callback_data="m:kansig:")]] if auto else []),
               [Btn(tr("💡 Kunlik bilim: o'chirish" if xizmat.tips_on(s) else "💡 Kunlik bilim: yoqish"), callback_data="m:kanbil:")],
               [Btn(tr("🗳 So'rovnoma va viktorina"), callback_data="m:sorsee:")],
               [Btn(tr("📊 Kanal natijalari"), callback_data="m:kannat:")],
               [imkon.insta_button(s)],
               [Btn(tr("📝 Hozir post tayyorlash"), callback_data="m:post:")]])


async def joined(update: Update, ctx: Ctx) -> None:
    """Ruxsatli akkaunt botni kanalga administrator qilsa, kanal o'zi ulanadi."""
    s, m, uid = store(ctx), update.my_chat_member, str(update.effective_user.id)
    if m.chat.type != "channel" or not getattr(m.new_chat_member, "can_post_messages", False) or s.get("channel") not in ("", str(m.chat.id)):
        return
    if not s.get("channel"):
        await connect(ctx.bot, ctx.bot_data, uid, m.chat.id, m.chat.title or "")


async def fed_watch(ctx: Ctx) -> None:
    s = store(ctx)
    items = sorted(await news.feed(news.FED, "Federal Reserve"), key=lambda i: i.at)
    if not items:
        return
    seen = s.get("fed_seen")
    for i in [i for i in items if seen and i.at.isoformat() > seen][-3:]:
        owner = s.get("owner")
        langs = {"uz"} | {lang_of(s, u) for u in (owner, *members(s))} | {lang_of(g, u) for u, g in (xizmat.visitors(ctx.bot_data) if s.get("open", "1") == "1" else [])}
        out = {lang: await news.fed_post(i, lang) for lang in sorted(langs)}
        ready = out["uz"][1]
        if ready:           # kanalga yaraydi: avtomatik rejimda o'zi chiqadi, aks holda egasi tugmani bosadi
            key, message = await offer(ctx.bot, s, owner, out["uz"][0])
            if s.get("channel") and qoshimcha.auto(s):
                await ctx.bot.send_message(owner, tr(await release(ctx.bot, s, key, owner, message), lang_of(s, owner)), parse_mode=ParseMode.HTML)
        if kunlik.on(s, "al_sec"):
            await tell(ctx.bot, s, lambda lang: out[lang][0], skip=owner if ready and lang_of(s, owner) == "uz" else "")
        await kunlik.public_note(ctx.bot, ctx.bot_data, f"fed:{i.url}", i.at, {k: v[0] for k, v in out.items()}, i.url)
    s.set("fed_seen", items[-1].at.isoformat())


async def data_watch(ctx: Ctx) -> None:
    """Iqtisodiy ma'lumot chiqqach, raqami paydo bo'lishini kutadi va bir marta xabar beradi."""
    s, bd, now = store(ctx), ctx.bot_data, dt.datetime.now(dt.timezone.utc)
    day, told = now.date(), json.loads(s.get("told_data", "[]"))
    load = lambda: asyncio.to_thread(news.calendar, day - dt.timedelta(days=1), day + dt.timedelta(days=2))  # noqa: E731
    at, events = bd.get("calendar") or (0.0, [])
    if not at or time.monotonic() - at > 3600:
        fresh = await load()
        if fresh is not None:       # olinmasa, keyingi safar yana urinadi
            events = fresh
            bd["calendar"] = (time.monotonic(), events)
    due = {e.key for e in events if dt.timedelta(0) <= now - e.at < dt.timedelta(hours=3) and not e.name.startswith("Fed")} - set(told)
    if due:
        out = [e for e in await load() or [] if e.key in due and e.actual is not None]
        if out:
            if kunlik.on(s, "al_sec"):
                await tell(ctx.bot, s, news.results(out))
            await qoshimcha.to_channel(ctx.bot, s, news.results(out))
            await kunlik.public_note(ctx.bot, bd, "data:" + out[0].key, out[0].at, {k: tr(news.results(out), k) for k in LANGS})
            s.set("told_data", json.dumps((told + [e.key for e in out])[-60:]))


async def morning(ctx: Ctx) -> None:
    s, now = store(ctx), dt.datetime.now(TASHKENT)
    due = dt.datetime.combine(now.date(), dt.time.fromisoformat(s.get("news_time", "08:30")), TASHKENT)
    if s.get("news", "1") != "1" or s.get("news_day") == str(now.date()) or not dt.timedelta(0) <= now - due < dt.timedelta(hours=8):
        return
    s.set("news_day", now.date())
    p = await get_pack(ctx.bot_data)
    await tell(ctx.bot, s, lambda lang: news.brief(p, now.date(), lang))
    if not (s.get("channel") and qoshimcha.auto(s)) and (p.text or s.get("channel")):      # post yozilmasa, sababi aytiladi
        await send_post(ctx.bot, s, s.get("owner"), p)


async def autopost(ctx: Ctx) -> None:
    """Kunlik post kanalga o'zi chiqadi. AI yoki manba javob bermasa, yarim soatdan keyin qayta uriniladi, sababi bir marta aytiladi."""
    s, now = store(ctx), dt.datetime.now(TASHKENT)
    today = str(now.date())
    if (not s.get("channel") or not qoshimcha.auto(s) or s.get("post_day") == today or not qoshimcha.post_time(s, now)
            or time.time() - float(s.get("post_try", "0")) < 1800):
        return
    s.set("post_try", time.time())
    p = await get_pack(ctx.bot_data)
    if p.text and p.text["bandlar"]:
        s.set("post_day", today)
        await send_post(ctx.bot, s, s.get("owner"), p, auto=True)
    elif s.get("post_fail") != today:
        s.set("post_fail", today)
        s.set("post_note", f"{today} hali tayyor emas: {p.error or NOTHING}")
        await ctx.bot.send_message(s.get("owner"), tr(f"Kanal posti hali tayyor emas: {p.error or NOTHING}. Har 30 daqiqada qayta urinaman.", lang_of(s, s.get("owner"))))


async def newsroom(ctx: Ctx) -> None:
    if not store(ctx).get("owner"):
        return
    for job in (fed_watch, data_watch, morning, autopost, qoshimcha.weekly, qoshimcha.review, qoshimcha.follow_job, qoshimcha.channel_week, xizmat.tip_job, qulaylik.backup_job, qulaylik.spread_job, qulaylik.poll_job, sevimli.remind_job, *imkon.JOBS, *kunlik.JOBS):
        try:
            await job(ctx)
        except Exception:       # bittasi ishlamasa, qolganlari to'xtamasin
            log.exception("%s", job.__name__)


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
    if s.from_ibkr(t):
        await say(update, OWNED.format(t))
        return
    s.run("INSERT INTO positions(ticker,qty,entry,stop,tp) VALUES(?,?,?,?,?)", t, q, e, stop, tp)
    msg = f"Qo'shildi: {t} {q:g} ta, {usd(e)}."
    if not stop:
        msg += "\n⚠️ Stop belgilanmadi."
    cap = float(s.get("capital", "0"))
    total = sum(p["qty"] * p["entry"] for p in s.positions() if p["ticker"] == t)
    if cap and total > 0.10 * cap:
        msg += f"\n⚠️ {t} kapitalning {total / cap:.0%} qismi. Dars qoidasi: 10% dan oshmasin."
    await say(update, msg + qulaylik.warn_added(s, ctx.bot_data, t))


@usage("/stop TEVA 37.8 41.1")
async def stop(update: Update, ctx: Ctx) -> None:
    s, t = store(ctx), data.norm(ctx.args[0])
    low, high = number(ctx.args[1]), number(ctx.args[2]) if len(ctx.args) > 2 else None
    rows = [r for r in s.positions() if r["ticker"] == t]
    if not rows:
        await say(update, f"{t} bo'yicha ochiq pozitsiya yo'q. /pozitsiyalar")
        return
    if any(r["qty"] < 0 for r in rows):
        await say(update, f"{t} short pozitsiya, bot uning stop darajasini kuzatmaydi.")
        return
    if high and high <= low:
        await say(update, "Stop TP dan past bo'lishi kerak.")
        return
    s.levels(t, low, high)
    await say(update, f"✅ {t}: stop {usd(low)}, TP {usd(high)}. Narx yetganda xabar beraman. Bu faqat botdagi ogohlantirish, IBKR'ga buyurtma qo'yilmadi.")


def position_buttons(some: bool) -> Kb | None:
    """some: ochiq pozitsiya bor."""
    rows = [[Btn(tr("🧩 Diversifikatsiya"), callback_data="m:soha:"), Btn(tr("💵 Dividendlar"), callback_data="m:divid:")]] if some else []
    if not guest():
        rows.append([Btn(tr("🏦 IBKR savdolari" if ibkr.keys() else "🏦 IBKR'ni ulash"), callback_data="m:ibkr:")])
    return Kb(rows) if rows else None


async def pozitsiyalar(update: Update, ctx: Ctx) -> None:
    rows = store(ctx).positions()
    if not rows:
        await say(update, "Ochiq pozitsiya yo'q. Misol: <code>/pozitsiya TEVA 10 39.4 37.8 41.1</code>", reply_markup=position_buttons(False))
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
        line = f"<b>{r['ticker']}</b> {r['qty']:g} ta, {usd(r['entry'])}" + (f" · IBKR {r['acct']}" if r["acct"] else "")
        if p is None:
            line += ", narx olinmadi"
        else:
            total += r["qty"] * (p - r["entry"])
            line += f" → {usd(p)} ({(p / r['entry'] - 1) * (1 if r['qty'] > 0 else -1):+.1%})"
        L.append(line + f"\n   stop {usd(r['stop']) if r['stop'] else '⚠️ yo‘q'} · TP {usd(r['tp'])}")
    L.append(f"\nJami foyda/zarar: <b>{total:+,.2f} $</b>" + (" (narxi olinmaganlarsiz)" if None in prices.values() else ""))
    if any(not r["stop"] and r["qty"] > 0 for r in rows):
        L.append("Stop qo'yish: <code>/stop TEVA 37.8 41.1</code>")
    await say(update, "\n".join(L), reply_markup=position_buttons(True))


# ---------- IBKR ----------
def ibkr_status(s: Store) -> str:
    """Hisoblar bo'yicha holat va oxirgi savdolar. Hisob raqami ko'rsatilmaydi."""
    L = ["🏦 <b>IBKR</b> (faqat o'qish, bot buyurtma bera olmaydi)", ""]
    for n in range(1, len(s.get("ibkr_accounts").split()) + 1):
        count = s.run("SELECT count(*) AS c FROM positions WHERE acct=?", n)[0]["c"]
        L.append(f"<b>{n}-hisob</b>: {count} ta pozitsiya, holat {s.get(f'ibkr_day:{n}') or 'nomalum'}")
        if s.get(f"ibkr_other:{n}"):
            L.append(f"Bot kuzatmaydi (opsion, valyuta yoki dollardan boshqa): {esc(s.get(f'ibkr_other:{n}'))}")
    last = s.run("SELECT * FROM trades ORDER BY day DESC, rowid DESC LIMIT 10")
    L += ["", "<b>Oxirgi savdolar</b>"] + [trade_line(dict(r) | {"t": r["ticker"], "d": r["day"], "q": r["qty"], "p": r["price"]}) for r in last]
    if not last:
        L.append("Savdo topilmadi.")
    if s.get("ibkr_error"):
        L += ["", "⚠️ " + s.get("ibkr_error")]
    return "\n".join([*L, "", "IBKR bu hisobotni kuniga bir marta, savdo kuni yopilgach yangilaydi. Bugungi savdo ertaga ko'rinadi."])


def trade_line(x: dict) -> str:
    return (f"{x['d'][8:]}.{x['d'][5:7]} <b>{x['t']}</b> {'🟢 olindi' if x['q'] > 0 else '🔴 sotildi'} {abs(x['q']):g} ta, {usd(x['p'])}"
            + (f", natija {x['pnl']:+,.2f} $" if x["pnl"] else ""))


async def ibkr_sync(bd: dict) -> list[dict]:
    """Hisobotni oladi. Xato saqlanadi, uni bot egasi bir marta biladi."""
    s = bd["store"]
    async with bd["ibkr_lock"]:
        s.set("ibkr_try", time.time())
        new, bad = await ibkr.sync(s)
        s.set("ibkr_error", " ".join(bad))
        return new


async def ibkr_cmd(update: Update, ctx: Ctx) -> None:
    s = store(ctx)
    if not ibkr.keys():
        await say(update, IBKR_HELP)
        return
    if ctx.bot_data["ibkr_lock"].locked():
        await say(update, "IBKR hisoboti hozir olinyapti, biroz kuting.")
        return
    if time.time() - float(s.get("ibkr_try", "0")) > (60 if s.get("ibkr_error") else 600):        # ketma-ket bosilganda IBKR cheklovi ishlamasin
        await say(update, "IBKR hisoboti olinyapti, 1-2 daqiqagacha kuting.")
        await ibkr_sync(ctx.bot_data)
        s.set("ibkr_told", s.get("ibkr_error"))
    await say(update, ibkr_status(s), reply_markup=Kb([[Btn(tr("💼 Pozitsiyalar"), callback_data="m:poz:")]]))


async def ibkr_job(ctx: Ctx) -> None:
    """Har 6 soatda. Yangi savdo yoki yangi xato bo'lsa xabar beradi."""
    s, bd = store(ctx), ctx.bot_data
    if not s.get("owner") or not ibkr.keys() or bd["ibkr_lock"].locked() or time.time() - float(s.get("ibkr_try", "0")) < 6 * 3600:
        return
    first = not s.get("ibkr_accounts")
    new = await ibkr_sync(bd)
    if first and s.get("ibkr_accounts"):
        await tell(ctx.bot, s, "✅ IBKR ulandi.\n\n" + ibkr_status(s))
    elif new:
        more = f"\nva yana {len(new) - 15} ta" if len(new) > 15 else ""
        await tell(ctx.bot, s, "🏦 <b>IBKR: yangi savdolar</b>\n" + "\n".join(trade_line(x) for x in new[-15:]) + more + "\n\n/pozitsiyalar · /jurnal")
    error = s.get("ibkr_error")
    if error and "qayta urinaman" not in error and error != s.get("ibkr_told"):
        await tell(ctx.bot, s, "⚠️ " + error)
    s.set("ibkr_told", error)


@usage("/yop TEVA 41 5")
async def yop(update: Update, ctx: Ctx) -> None:
    t, price = data.norm(ctx.args[0]), number(ctx.args[1])
    if store(ctx).from_ibkr(t):
        await say(update, OWNED.format(t))
        return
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
    await say(update, "\n".join(L), reply_markup=Kb([[Btn(tr("🧠 Takrorlanayotgan xatolarim"), callback_data="m:xatol:")]]))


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


def lesson_page(n: int, best: dict[int, int]) -> tuple[str, Kb]:
    """n = 0: ro'yxat, aks holda dars matni. best: dars raqami -> testdagi eng yaxshi ball."""
    if not n:
        rows = [[Btn(f"{i}. {x.title}" + (f" · {'✅' if best[i] >= xizmat.PASS else '📝'} {best[i]}/5" if i in best else ""), callback_data=f"d:{i}")] for i, x in enumerate(darslik.ALL, 1)]
        note = "" if LANG.get() == "uz" else "\n" + tr("Dars matnlari o'zbek tilida.")
        return tr("📚 <b>Darslik</b>\nDarsni tanlang.") + note, Kb([*rows, [Btn(tr("💡 Qisqa maslahat"), callback_data="d:t")]])
    x, last = darslik.ALL[n - 1], len(darslik.ALL)
    move = [Btn(tr(t), callback_data=f"d:{i}") for t, i in (("◀️ Oldingi", n - 1), ("Keyingi ▶️", n + 1)) if 1 <= i <= last]
    return (f"📖 <b>{n}. {esc(x.title)}</b>\n\n{x.text}",
            Kb([[Btn(tr("📝 Test: 5 ta savol"), callback_data=f"d:q{n}")], [*([] if guest() else [Btn(tr("📄 Slaydlar"), callback_data=f"d:f{n}")]), Btn(tr("📚 Ro'yxat"), callback_data="d:0")], move]))


async def dars(update: Update, ctx: Ctx) -> None:
    text, kb = lesson_page(0, xizmat.best(store(ctx), str(update.effective_user.id)))
    await say(update, text, raw=True, reply_markup=kb)


async def tip(update: Update, ctx: Ctx) -> None:
    s = store(ctx)
    i = int(s.get("lesson", "0")) % len(LESSONS)
    s.set("lesson", i + 1)
    await say(update, f"<b>{esc(LESSONS[i][0])}</b> ({i + 1}/{len(LESSONS)})\n{esc(LESSONS[i][1])}")


async def lesson_button(update: Update, ctx: Ctx, what: str) -> None:
    if what == "t":
        await tip(update, ctx)
    elif what.startswith("q"):
        await xizmat.quiz(update, ctx, what)
    elif what.startswith("f"):
        n = int(what[1:])
        path = darslik.find(ctx.bot_data["files"], n)
        if path is None:
            await say(update, "Bu darsning slaydlari hali yuklanmagan. darslar.zip faylini shu yerga yuboring.")
            return
        await update.effective_message.reply_document(path.read_bytes(), filename=f"{n}-dars. {darslik.ALL[n - 1].title}{path.suffix}")
    else:
        text, kb = lesson_page(int(what), xizmat.best(store(ctx), str(update.effective_user.id)))
        try:
            await update.callback_query.edit_message_text(text, parse_mode=ParseMode.HTML, disable_web_page_preview=True, reply_markup=kb)
        except BadRequest as e:
            if "not modified" not in str(e).lower():       # tugma ikki marta bosilgan
                raise


async def lesson_file(update: Update, ctx: Ctx) -> None:
    """Botga yuborilgan dars fayli (ZIP, PDF yoki PPTX)."""
    doc = update.message.document
    if (doc.file_size or 0) > darslik.MAX:
        await say(update, "Fayl 20 MB dan katta, Telegram uni botga bermaydi. Darslarni bittalab yuboring.")
        return
    if imkon.is_logo(update, ctx):
        await imkon.logo_save(update, ctx, doc)
        return
    blob = bytes(await (await doc.get_file()).download_as_bytearray())
    if (doc.file_name or "").lower().endswith(".json") and qulaylik.is_owner(update, ctx):
        await qulaylik.restore_offer(update, ctx, blob)
        return
    done = await asyncio.to_thread(darslik.save, ctx.bot_data["files"], doc.file_name or "", blob)
    if done:
        await say(update, f"✅ Slaydlar saqlandi. Darslar: {', '.join(map(str, done))}. Ochish: /dars")
    else:
        await say(update, "Bu fayl darslardan biriga o'xshamadi. darslar.zip yoki dars nomi yozilgan PDF, PPTX yuboring.")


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
    if guest():
        await say(update, f"Kapital: {'$' + s.get('capital') if s.get('capital') else 'kiritilmagan'}\nBitim riski: {s.get('risk', '1')}%\n"
                  "Ma'lumotlaringiz boshqa foydalanuvchilarga ko'rinmaydi, lekin bot egasining serverida saqlanadi.",
                  reply_markup=Kb([[Btn(tr("💰 Portfel hajmi"), callback_data="m:kapital:"), Btn(tr("🌐 Til"), callback_data="m:til:")],
                                   [Btn(tr("🗑 Ma'lumotlarimni o'chirish"), callback_data="m:forget:")]]))
        return
    await say(update, f"Kapital: {'$' + s.get('capital') if s.get('capital') else 'kiritilmagan'}\nBitim riski: {s.get('risk', '1')}%\n"
              f"Kunlik skaner (18:00): {'yoqilgan' if s.get('daily', '1') == '1' else 'o‘chirilgan'}\n"
              f"Kirish xabari: kamida {s.get('least', str(scan.LEAST))}/7 yashil\nAI kaliti: {'bor' if ai.key() else 'yo‘q'}\n"
              f"Xabarnoma: {s.get('news_time', '08:30') if s.get('news', '1') == '1' else 'o‘chirilgan'}\nKanal: {esc(s.get('channel_name')) if s.get('channel') else 'ulanmagan'}\n"
              "Ma'lumot manbai: Yahoo Finance, Fed, CNBC",
              reply_markup=Kb([[Btn(tr("💰 Portfel hajmi"), callback_data="m:kapital:"), Btn(tr("🌐 Til"), callback_data="m:til:")],
                               [Btn(tr("📢 Kanal"), callback_data="m:kanal:"), Btn("🏦 IBKR", callback_data="m:ibkr:")],
                               [Btn(tr("🔔 Kunlik skaner: yoqish/o'chirish"), callback_data="m:eslatma:")],
                               [Btn(tr("🗓 Haftalik va oylik xulosa: yoqish/o'chirish"), callback_data="m:xulosa:")],
                               [Btn(tr("👥 Kirish: ochiq yoki yopiq"), callback_data="m:ruxsat:")],
                               [Btn(tr("📈 Mehmonlar"), callback_data="m:mehmon:"), Btn(tr("💾 Zaxira nusxa"), callback_data="m:zaxira:")]]))


async def til(update: Update, ctx: Ctx) -> None:
    await say(update, "Tilni tanlang:", reply_markup=Kb([[Btn(v, callback_data=f"l:{k}")] for k, v in LANGS.items()]))


def commands(limited: bool, lang: str) -> list[BotCommand]:
    return [BotCommand(c, tr(d, lang)) for c, d in COMMANDS if not limited or c in GUEST_COMMANDS]


async def set_lang(update: Update, ctx: Ctx, lang: str) -> None:
    if lang not in LANGS:
        return
    store(ctx).set(f"lang:{update.effective_user.id}", lang)
    LANG.set(lang)
    chat = update.effective_chat.id
    await ctx.bot.set_my_commands(commands(bool(guest()), lang), scope=BotCommandScopeChat(chat))
    await say(update, f"Til: {LANGS[lang]}\n\n{GUEST_HELP if guest() else HELP}", reply_markup=tugma.keyboard(s=store(ctx)))


async def yordam(update: Update, ctx: Ctx) -> None:
    await say(update, GUEST_HELP if guest() else HELP, reply_markup=tugma.keyboard(s=store(ctx)))


async def menu(bot: Bot, s: Store, uid: str) -> None:
    """Yozish joyi yonidagi "Ilova" tugmasi. Faqat ruxsatli akkauntlarda ko'rinadi."""
    link = miniapp.url(s)
    if link:
        try:
            await bot.set_chat_menu_button(uid, MenuButtonWebApp(tr("Ilova", lang_of(s, uid)), WebAppInfo(link)))
        except TelegramError as e:
            log.warning("ilova tugmasi qo'yilmadi: %s", e)


async def panel(update: Update, ctx: Ctx) -> None:
    """Pastki tugmalarni qaytaradi yoki yana olib tashlaydi: ilova ochilmay qolsa, bot tugmalarsiz qolmasin."""
    s = store(ctx)
    if not miniapp.url(s):
        await say(update, "Ilova manzili hali yo'q, shuning uchun tugmalar joyida turadi. Ulash: /ilova", reply_markup=tugma.keyboard())
        return
    s.set("panel", int(s.get("panel") != "1"))
    await say(update, "Pastki tugmalar qaytarildi. Olib tashlash: yana /panel" if s.get("panel") == "1" else "Pastki tugmalar olib tashlandi, hammasi ilovada. Qaytarish: /panel", reply_markup=tugma.keyboard(s=s))


async def ilova(update: Update, ctx: Ctx) -> None:
    """Ilova tugmasi. Manzil yo'q bo'lsa, uni qanday ochishni tushuntiradi; /ilova manzil bo'lsa, tekshirib saqlaydi."""
    s, uid = store(ctx), str(update.effective_user.id)
    if ctx.args and uid == s.get("owner"):
        host = ctx.args[0].lower().removeprefix("https://").split("/")[0]
        if not miniapp.HOST.fullmatch(host):
            await say(update, "Bunday yozing: <code>/ilova trendiq-production.up.railway.app</code>")
            return
        try:
            async with httpx.AsyncClient(timeout=15) as http:
                ok = (await http.get(f"https://{host}/health")).json()["bot"] == ctx.bot.id
        except (httpx.HTTPError, ValueError, KeyError, TypeError):
            ok = False
        if not ok:
            await say(update, f"{host} hali botga ulanmagan. Manzil to'g'riligini tekshiring va 2-3 daqiqadan keyin qayta yuboring.")
            return
        s.set("app_host", host)
        for u in (s.get("owner"), *members(s)):
            await menu(ctx.bot, s, u)
    link = miniapp.url(s)
    if not link and guest():
        await say(update, "Ilova hali ochilmagan. Hamma bo'lim shu chatdagi tugmalarda ishlaydi.")
        return
    if not link:
        await say(update, "Ilova uchun bir marta internet manzili ochish kerak:\n\n"
                  "1. Railway'da bot xizmatini oching: Settings > Networking > Public Networking.\n"
                  "2. Generate Domain tugmasini bosing. Port so'ralsa, taklif qilinganini qoldiring.\n"
                  "3. Chiqqan manzilni nusxalab, shu yerga yuboring.")
        return
    await menu(ctx.bot, s, uid)
    await say(update, "Bozor, yangiliklar, sevimlilar, portfel, demo savdo va AI bitta oynada. Tugma yozish joyi yonida ham turadi.",
              reply_markup=Kb([[Btn(tr("📱 Ilovani ochish"), web_app=WebAppInfo(link))]]))


async def start(update: Update, ctx: Ctx) -> None:
    if ctx.args and ctx.args[0] in ("natija", "dars"):       # kanaldagi havoladan keldi
        await say(update, "👋 Assalomu alaykum! Men TrendIQ.", reply_markup=tugma.keyboard(s=store(ctx)))
        await {"natija": xizmat.natija, "dars": dars}[ctx.args[0]](update, ctx)
        return
    if ctx.args and ctx.args[0].startswith(xizmat.CHART):       # kanaldagi "grafikni ko'ring" havolasi
        t = data.norm(ctx.args[0][len(xizmat.CHART):])
        await say(update, "👋 Assalomu alaykum! Men TrendIQ.", reply_markup=tugma.keyboard(s=store(ctx)))
        await menu(ctx.bot, store(ctx), str(update.effective_user.id))
        await signal_card(update, ctx, t)
        return
    await menu(ctx.bot, store(ctx), str(update.effective_user.id))
    new = not store(ctx).get("capital")
    text = ("👋 <b>Assalomu alaykum!</b>\nMen TrendIQ, aksiya tahlilida yordamchingizman. Aksiyani kurs darslaridagi 7 darvoza bo'yicha tekshiraman.\n\n")
    if new and not kunlik.panel_off(store(ctx)):
        text += ("Ikki qadamda boshlaymiz:\n1. Portfelingizning taxminiy hajmini tanlaysiz.\n"
                 "2. Bitta aksiyani aytasiz, men uni tekshirib, natijasini tushuntiraman.\n\n")
    text += "<i>Bot yordamchi vosita. Har bir qarorni o'zingiz tekshiring.</i>"
    if guest():
        text += ("\n\n🧪 Bot sinov rejimida. Ro'yxat va pozitsiyalaringiz boshqalarga ko'rinmaydi. Karta, parol yoki hisob raqamini yozmang. "
                 + ("Xato topsangiz, /xato yozing." if kunlik.panel_off(store(ctx)) else "Xato topsangiz, \"🐞 Xato haqida yozish\" tugmasini bosing."))
    await say(update, text, reply_markup=tugma.keyboard(s=store(ctx)))
    if kunlik.panel_off(store(ctx)):
        store(ctx).set(f"menuoff:{update.effective_user.id}", 1)
        await say(update, "Signallar, tahlil, portfel, demo savdo, darslar va AI bitta oynada:", reply_markup=Kb([[kunlik.app_btn(store(ctx), "📱 Ilovani ochish")]]))
        return
    await (tugma.ask_capital if new else tugma.ask_ticker)(update, ctx)


def new_code() -> str:
    return str(secrets.randbelow(900000) + 100000)


async def introduce(bot: Bot, s: Store) -> None:
    """START bosilmagan suhbatda chiqadigan "Bu bot nima qila oladi?" matni. Har matn bir marta qo'yiladi,
    egasi keyin @BotFather'da o'zgartirsa, uning matni qoladi."""
    for lang, text in ABOUT.items():
        mark = hashlib.sha256(text.encode()).hexdigest()[:12]
        if s.get(f"about:{lang}") == mark:
            continue
        try:
            await bot.set_my_description(text, None if lang == "uz" else lang)      # o'zbekchasi: qolgan hamma til uchun ham
            s.set(f"about:{lang}", mark)
        except TelegramError as e:
            log.warning("bot tavsifi qo'yilmadi (%s): %s", lang, e)


async def setup(app: Application) -> None:
    await app.bot.set_my_commands(commands(True, "uz"))
    me = await app.bot.get_me()
    print(f"\nBot ishlayapti: https://t.me/{me.username}")
    if not app.bot_data["store"].get("owner"):
        print(f"Botni o'zingizga bog'lash uchun Telegramda yuboring:  /start {app.bot_data['code']}")
    s = app.bot_data["store"]
    s.set("bot_name", me.username)
    await introduce(app.bot, s)
    await xizmat.know_channel(app.bot, s)
    for uid in (s.get("owner"), *members(s)):
        if uid:
            try:
                await app.bot.set_my_commands(commands(False, lang_of(s, uid)), scope=BotCommandScopeChat(uid))
            except TelegramError as e:
                log.warning("buyruqlar qo'yilmadi: %s", e)
    if s.get("ibkr_error"):         # token yangilangan bo'lishi mumkin, kutmasdan qayta uriniladi
        s.set("ibkr_try", 0)
    if miniapp.on_server():
        app.bot_data["web"] = miniapp.serve(app.bot, app.bot_data, int(os.getenv("PORT") or 8080))
        for uid in (s.get("owner"), *members(s)):
            if uid:
                await menu(app.bot, s, uid)
        print("Ilova: " + (miniapp.url(s) or "manzil yo'q. Railway > Settings > Networking > Generate Domain, keyin botga /ilova yuboring"))
    moved = kunlik.once(s)
    for uid in (s.get("owner"), *members(s)):       # yangilanishdan keyin tugmalar /start siz ham chiqsin
        if uid and not s.get(f"menu{VERSION}:{uid}"):
            try:
                lang = lang_of(s, uid)
                if kunlik.panel_off(s):
                    await kunlik.welcome(app.bot, s, uid, moved)
                    s.set(f"menu{VERSION}:{uid}", 1)
                    continue
                await app.bot.send_message(uid, tr(f"✅ Bot yangilandi ({VERSION}-versiya). Signallar bir necha daqiqada tayyor bo'ladi.", lang), reply_markup=tugma.keyboard(lang))
                s.set(f"menu{VERSION}:{uid}", 1)
            except TelegramError as e:
                log.warning("menyu yuborilmadi: %s", e)
    print(f"Kuzatuvda: {len(app.bot_data['store'].watchlist())} ta aksiya\n", flush=True)


def handlers() -> dict[str, Callable]:
    """Buyruq -> funksiyasi. Ilova ham shu jadvaldan foydalanadi."""
    table = {"start": start, "ai": ai_cmd, "texnik": qoshimcha.texnik, "solishtir": xizmat.solishtir, "natija": xizmat.natija, "reja": imkon.reja, "taklif": imkon.taklif, "xatolarim": imkon.xatolarim,
             "dividend": imkon.dividend, "rasm": imkon.rasm_cmd, "ibkr": ibkr_cmd, "xarita": xarita.xarita_cmd, "opsion": opsion.opsion, "sinov": sinov.sinov}
    return table | {c: globals()[c] for c, _ in COMMANDS if c not in table}


def build(token: str, db: Path, request: BaseRequest | None = None, seed: Path | None = None) -> Application:
    b = ApplicationBuilder().token(token).post_init(setup).concurrent_updates(True)
    if request:
        b = b.request(request).get_updates_request(request)
    app = b.build()
    app.bot_data.update(store=Store(db), db=db, guests=OrderedDict(), code=new_code(), wrong=0, files=db.parent / "darslar",
                        scan_lock=asyncio.Lock(), news_lock=asyncio.Lock(), ibkr_lock=asyncio.Lock(), crypto_lock=asyncio.Lock(), week_lock=asyncio.Lock(), pause=1.0, seen={})
    if seed:
        app.bot_data["store"].add_once("royxat524", royxat524.TICKERS)
        app.bot_data["store"].add_once("royxat665", royxat524.HALOL)
        app.bot_data["store"].add_once("royxat679", royxat524.YUBORGAN)
        app.bot_data["store"].add_once("royxat1000", royxat524.MINGTA)
        app.bot_data["store"].add_once("royxat1314", royxat524.KICHIK + royxat524.CHETEL)
        for folder in dict.fromkeys((seed, ROOT / "seed", ROOT, HERE)):      # fayllar papkali ham, papkasiz ham yuklangan bo'lishi mumkin. Ro'yxatdan keyin: yangilarining hisoboti ham shu yerda
            app.bot_data["store"].seed(folder)
        app.bot_data["store"].recheck("qayta19")
    qulaylik.prepare(app.bot_data["store"])
    data.saved = app.bot_data["store"].company
    if app.bot_data["store"].get("cards_v") != CARDS:
        signallar.expire(app.bot_data["store"])
    app.add_handler(TypeHandler(Update, guard), group=-1)
    for name, fn in handlers().items():
        app.add_handler(CommandHandler(name, fn))
    app.add_handler(CallbackQueryHandler(on_button))
    app.add_handler(ChatMemberHandler(joined, ChatMemberHandler.MY_CHAT_MEMBER))
    app.add_handler(MessageHandler(filters.StatusUpdate.CHAT_SHARED, picked))
    app.add_handler(MessageHandler(filters.FORWARDED & filters.ChatType.PRIVATE & ~filters.COMMAND, forwarded))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, plain))
    app.add_handler(MessageHandler(filters.PHOTO & filters.ChatType.PRIVATE, qoshimcha.photo))
    app.add_handler(MessageHandler(filters.Document.ALL & filters.ChatType.PRIVATE, lesson_file))
    app.add_error_handler(errors)
    app.job_queue.run_repeating(watch_prices, interval=180, first=15)
    app.job_queue.run_repeating(crypto_job, interval=60, first=40)
    app.job_queue.run_repeating(newsroom, interval=300, first=30)
    app.job_queue.run_repeating(birja.job, interval=birja.STEP, first=60)
    app.job_queue.run_repeating(ibkr_job, interval=900, first=45)
    app.job_queue.run_repeating(first_cards, interval=600, first=20)
    app.job_queue.run_repeating(proboy.first, interval=600, first=90)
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
        build(token, DATA_DIR / "bot.db", seed=seed if seed.is_dir() else ROOT).run_polling(allowed_updates=["message", "callback_query", "my_chat_member", "channel_post"])
    except InvalidToken:
        raise SystemExit("Token noto'g'ri. .env faylidagi yoki Railway Variables'dagi TELEGRAM_BOT_TOKEN ni tuzating.") from None
    except NetworkError:
        raise SystemExit("Telegramga ulanib bo'lmadi. Internetni tekshirib, qayta ishga tushiring.") from None


from . import qoshimcha, xarita, opsion, tugma, xizmat, qulaylik, sevimli, imkon, kunlik, bolim, proboy, sinov, kunda  # noqa: E402  (ular shu faylning funksiyalarini ishlatadi, shuning uchun oxirida)
from .qulaylik import maqsad, mehmonlar, soha, sorov, zaxira  # noqa: E402,F401

if __name__ == "__main__":
    main()
