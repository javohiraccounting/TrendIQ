"""Yozish joyi ostidagi doimiy tugmalar, portfel hajmini tanlash, demo savdo va taqvim."""
from __future__ import annotations

import asyncio
import datetime as dt
import json
import re
import time
from html import escape as esc

from telegram import InlineKeyboardButton as Btn, InlineKeyboardMarkup as Kb, KeyboardButton, ReplyKeyboardMarkup, ReplyKeyboardRemove, Update
from telegram.error import BadRequest

from . import ai, app as A, data, news, qoshimcha as Q, scan
from .report import usd
from .storage import Store
from .til import LANGS, tr

MENU = [["🤖 TrendIQ AI: savol bering"], ["📡 Signallar"], ["📈 Tahlil", "🔍 Skaner"], ["⭐ Kuzatuv", "📓 Jurnal"], ["💼 Pozitsiyalar", "⚙️ Sozlama"],
        ["📊 Demo savdo", "📅 Taqvim", "🎯 Maqsad"], ["📚 Darslik", "📰 Yangiliklar"], ["🚀 7 kunlik reja", "🎁 Do'st taklif qilish"], ["❓ Yordam", "📱 Ilova"]]
APP, CRYPTO = "📱 Ilova", "🪙 Kripto"      # egasida Ilova o'rnida Kripto turadi, mehmonda Ilova
REPORT = "🐞 Xato haqida yozish"        # faqat mehmonda
PICK = "📢 Kanalni tanlash"             # faqat kanal ulanmagan paytda
SIZES = (1_000, 10_000, 100_000)
SHARES = (3, 5, 10)
START = 10_000.0        # kapital kiritilmagan bo'lsa, demo hisob shu summadan boshlanadi
DEMO = "CREATE TABLE IF NOT EXISTS demo(id INTEGER PRIMARY KEY AUTOINCREMENT, uid TEXT NOT NULL, ticker TEXT NOT NULL, qty REAL NOT NULL, entry REAL NOT NULL, exit REAL)"
WAIT = 900              # so'ralgan javobni kutish vaqti, soniya


def keyboard(lang: str | None = None, pick: bool = False, s: Store | None = None) -> ReplyKeyboardMarkup | ReplyKeyboardRemove:
    """pick: tepasida kanal tanlash tugmasi, kanal ulangach yo'qoladi. s berilsa va ilova ishlab turgan bo'lsa, panel chiqmaydi: hamma bo'lim ilovada."""
    if s is not None and A.kunlik.panel_off(s):
        return ReplyKeyboardMarkup([[KeyboardButton(tr(PICK, lang), request_chat=A.pick_channel())]], resize_keyboard=True, one_time_keyboard=True) if pick else ReplyKeyboardRemove()
    rows = [*MENU, [REPORT]] if A.guest() else [[CRYPTO if b == APP else b for b in row] for row in MENU]
    top = [[KeyboardButton(tr(PICK, lang), request_chat=A.pick_channel())]] if pick else []
    return ReplyKeyboardMarkup(top + [[KeyboardButton(tr(b, lang)) for b in row] for row in rows], resize_keyboard=True, is_persistent=True)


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
        await A.kunlik.unpanel(ctx.bot, A.store(ctx), str(update.effective_user.id))       # eski panel hali telefonda turgan bo'lsa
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
    elif what == "maqsad":
        if not A.qulaylik.parse_goal(text, loose=True) and not re.search(r"\d", text):
            return False
        ctx.args = text.split()
        await A.maqsad(update, ctx)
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
    elif act == "kanalga":
        t, _, again = x.partition(":")
        await Q.share(ctx.bot, A.store(ctx), ctx.bot_data, update.effective_chat.id, t, bool(again))
    elif act == "kanaldan":
        await Q.unshare(update, ctx, x)
    elif act == "ber":
        await run(update, ctx, *x.split(":"))
    elif act in A.imkon.PRESS:
        await A.imkon.PRESS[act](update, ctx, x)
    elif act == "kundasw":
        await A.sinov.switch(update, ctx)
    elif act == "sinov":
        await A.sinov.send_test(update, ctx)
    elif act == "kanbil":
        await A.xizmat.tip_switch(update, ctx)
    elif act in ("soha", "zaxira", "mehmon", "sorsee"):
        await {"soha": A.soha, "zaxira": A.zaxira, "mehmon": A.mehmonlar, "sorsee": A.sorov}[act](update, ctx)
    elif act in ("zaxsw", "sorsw"):
        await {"zaxsw": A.qulaylik.backup_switch, "sorsw": A.qulaylik.poll_switch}[act](update, ctx)
    elif act in ("tikla", "maqsad", "sorov"):
        await {"tikla": A.qulaylik.restore_press, "maqsad": A.qulaylik.goal_press, "sorov": A.qulaylik.poll_order}[act](update, ctx, x)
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
                reply_markup=Kb([[Btn(f"${x:,}".replace(",", " "), callback_data=f"m:k:{x}") for x in SIZES], [Btn(tr("✏️ Boshqa summa"), callback_data="m:k:")],
                                 [Btn(tr("🚀 Yangi boshlovchiman: 7 kunlik reja"), callback_data="m:reja:go")]]))


async def set_capital(update: Update, ctx: A.Ctx) -> None:
    s = A.store(ctx)
    first = not s.get("capital")
    ctx.args = [ctx.args[0], s.get("risk", "1")]
    await A.portfel(update, ctx)
    if first and s.get("capital"):      # /start dagi ikkinchi qadam
        await ask_ticker(update, ctx)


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
    await A.say(update, "\n".join(L), reply_markup=Kb([[Btn(tr("💵 Dividendlar"), callback_data="m:divid:")]]))


# ---------- demo savdo: har akkauntniki alohida, haqiqiy pozitsiyalarga tegmaydi ----------
def demo_open(s: Store, uid: str) -> None:
    s.run(DEMO)
    if not s.run("SELECT 1 FROM demo WHERE uid=?", uid):       # bitim ochilguncha demo hisob kiritilgan kapitalga teng
        s.set(f"demo:{uid}", s.get("capital") or START)


def demo_db(update: Update, ctx: A.Ctx) -> tuple[Store, str]:
    s, uid = A.store(ctx), str(update.effective_user.id)
    demo_open(s, uid)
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


# ---------- oddiy so'z bilan buyruq ----------
CYR = dict(zip("абвгдезийклмнопрстуфхыэқғҳў", "abvgdeziyklmnoprstufxieqgho")) | {"ж": "j", "ш": "sh", "щ": "sh", "ч": "ch", "ц": "ts", "ю": "yu", "я": "ya", "ё": "yo", "ь": "", "ъ": ""}
VERB = r"(?:qoy|quy|joyla|tashla|chiqar|chiqaz|yubor|jonat|yolla|otkaz|elon qil|post qil)"
STRONG = re.compile(rf"\b{VERB}(?:gin|ing|ingiz|ng|ngiz|vor|avor|voring|ver|aver|sin|ib|b|ip|p)?\b|\b(?:chiqsin|tushsin|borsin)\b|\b(?:opublikuy|vilo[jz]i|otprav|zapost|skin|pomesti|razmesti)\w*|"
                    r"\b(?:publish|send|share|post) (?:it|this|that|the|\w+ (?:to|in|on))\b")
WEAK = re.compile(rf"\b{VERB}\w* ?(?:kerak|mumkin|bola|lozim)|\b{VERB}\w*(?:moqchi|aylik|sak|sam)")
CHANNEL = re.compile(r"\b(?:kanal|channel)")
SILENT = re.compile(r"(?:chiq|tashla|kel|tush|yubor|jonat|ishla|bor|qoy|quy|chiqar)(?:may|mad|mag)|yoq(?:ku)?\b|\bnega\b|nimaga|nima uchun|holat|ulangan|ulandi|status|pochemu|\bwhy\b|ne (?:rabot|vixod|publik)|not (?:work|post)")
STOP_IT = re.compile(rf"{VERB}(?:ma|mang|mangiz|magin|masin)\b|chiqmasin")
ASK = re.compile(r"\b(?:nima|qanday|qanaqa|qachon|qancha|kim|nega|nimaga|qaysi|chto|kak|kakoy|kogda|skolko|pochemu|what|how|when|who|why|which)\b")
MEANING = re.compile(r"qanday ishla|nima deg|degani|nima bu\b|bu nima|tushuntir|farqi|chto tak|chto znach|obyasni|what is|what are|explain|mean")
PRONOUN = re.compile(r"\b(?:shu|shuni|shunin?g?|buni|bu|uni|osha|oshani|eto|ego|yego|this|it|that)\b")
WORDS = set("""ai tp tp1 tp2 sl ok usd etf ibkr fed cpi rsi macd ema pe eps ipo ceo aqsh usa bot kanal signal signallar yangilik yangiliklar kripto tahlil trend grafik chart news stock now all day new
    for the and has can are you see key big any one two out ber ayt qil qoy quy shu shuni buni menga kerak bor yoq bugun ertaga hozir narx narxi haqida aksiya aksiyani royxat royxatga hisob hisobot post
    target open global first general next good best market trade invest line lines level tahlilini liniyasi chizigi bilan keyin birinchi umumiy kunlik haftalik demo jurnal taqvim dars sozlama yordam til""".split())
NAME_END = re.compile(r"(?:'?(?:ning|ni|ga|da|dan|lar|si|s))$")


def norm(text: str) -> str:
    """Kirill va turli apostroflar bitta ko'rinishga keladi: "қўй", "qo‘y" -> "qoy"."""
    return " ".join("".join(CYR.get(c, c) for c in re.sub("['‘’ʻʼ`´]", "", text.lower())).split())


def to_channel(text: str) -> bool:
    """Aniq buyruqmi: kanalga chiqar."""
    q = norm(text)
    return bool(CHANNEL.search(q) and STRONG.search(q) and not ASK.search(q) and not STOP_IT.search(q))


def mentioned(s: Store, text: str) -> str:
    """Gapda aytilgan aksiya: "TEVA ni", "teva haqida", "Teslani", "eli lilly"."""
    known = set(s.watchlist())
    words = [w for w in re.split(r"[^\w'‘’ʻ.-]+", text) if w]
    clean = []
    for w in words:
        w = re.sub("[‘’ʻ]", "'", w).strip(".'-")
        bare = NAME_END.sub("", w)
        for x in dict.fromkeys((w, bare)):
            if norm(x) in WORDS or not x:
                continue
            if data.TICKER_RE.fullmatch(x) and x.isupper() and len(x) <= 6 and not x.isdigit() and (len(x) > 1 or x in known) or len(x) >= 3 and x.isascii() and x.upper() in known:
                return x.upper() in known and x.upper() or len(x) > 3 and Q.company_in(s, x) or x.upper().replace(".", "-")      # "APPLE" ham nom
        clean.append(bare)
    for n in (2, 1):
        for i in range(len(clean) - n + 1):
            q = " ".join(clean[i:i + n])
            if len(q) >= 4 and not (n == 1 and (norm(q) in WORDS or q.islower() and len(q) < 5)):
                t = Q.company_in(s, q)
                if t:
                    return t
    return ""


async def last_seen(update: Update, ctx: A.Ctx) -> tuple[str, str]:
    """"Shuni" nimani bildiradi: javob berilgan xabardagi yoki oxirgi ko'rilgan narsa. (turi, qiymati)."""
    m = update.message and update.message.reply_to_message
    for b in (b for row in (m.reply_markup.inline_keyboard if m and m.reply_markup else ()) for b in row):
        hit = re.match(r"(?:m:(?:tf|nega|keyin|t|buy|kanalga)|s:t|w|r|g:\w+):([A-Z0-9.-]+)", str(b.callback_data))
        if hit:
            return "a", hit[1]
    kind, _, x = A.store(ctx).get(f"last:{update.effective_chat.id}").partition(":")
    return kind, x


COMMANDS = {        # nomi: (nima qiladi, aksiya kerakmi). AI ham faqat shu ro'yxatdan tanlaydi
    "tahlil": ("aksiyani to'liq tahlil qilish", True), "signal": ("bitta aksiyaga kirish, stop, TP va trend chizig'i, yoki hamma signallar", False), "texnik": ("4 taymfreymli texnik tahlil", True),
    "nega": ("bot xulosasi sababini tushuntirish", True), "yangiliklar": ("kunlik yangiliklarni ko'rsatish", False), "skaner": ("bozorni hozir tekshirish", False),
    "royxat": ("kuzatuv ro'yxatini ko'rsatish", False), "pozitsiyalar": ("ochiq pozitsiyalarni ko'rsatish", False), "jurnal": ("bitimlar statistikasi", False),
    "taqvim": ("hisobotlar va iqtisodiy taqvim", False), "haftalik": ("haftalik reja", False), "kripto": ("tangalar holati", False), "dars": ("darslik", False), "demo": ("demo savdo", False),
    "sozlama": ("sozlamalar", False), "til": ("tilni almashtirish", False), "ilova": ("ilovani ochish", False), "ibkr": ("IBKR bilan aloqa", False), "yordam": ("bot nima qila olishi", False),
    "maqsad": ("pul yig'ish maqsadi: oyiga qancha qo'yish kerak", False), "soha": ("portfel qaysi sohalarga yig'ilgani, diversifikatsiya", False),
    "sorov": ("kanaldagi so'rovnoma va viktorina", False), "mehmonlar": ("botga kirgan mehmonlar statistikasi", False), "zaxira": ("ma'lumotlar zaxira nusxasi", False),
    "reja": ("7 kunlik boshlovchi rejasi", False), "taklif": ("do'st taklif qilish havolasi", False), "xatolarim": ("savdolardagi takrorlanadigan xatolar", False),
    "dividend": ("dividend kunlari va summasi", False), "rasm": ("kanal postidan Instagram uchun rasm", False), "xarita": ("S&P 500 bozor xaritasi, Finviz kabi", False), "opsion": ("aksiyaning opsionlari: g'oyalar va zanjir", False),
    "natija": ("kanalga chiqqan signallar natijasi, foyda va zarar", False), "post": ("kanal uchun post qoralamasi", False), "kanal": ("kanal holati, ulash, nega post chiqmayotgani", False), "kanalga": ("aksiya tahlilini kanalga chiqarish", True), "kanalyangi": ("kanalga bugungi yangilikni chiqarish", False)}

RULES = [(re.compile(p), name) for p, name in (
    (r"7 kunlik|yetti kunlik|boshlovchi reja", "reja"), (r"dost\w* taklif|taklif havola|taklif qil|referal", "taklif"), (r"xatolarim|xatoyim|savdo\w* xato|xato\w* tahlil", "xatolarim"),
    (r"\bop(?:s|ts|t)ion", "opsion"), (r"dividend", "dividend"), (r"finviz|xarita|heat ?map|kart\w* rynka|market map", "xarita"), (r"instagram|insta\b", "rasm"),
    (r"diversifik|qaysi soha|soha\w* boyicha", "soha"), (r"mehmonlar|nechta odam kir|statistika\w* mehmon", "mehmonlar"), (r"zaxira nusxa|\bbackup\b|rezervn", "zaxira"),
    (r"sorovnoma|viktorina|\bopros", "sorov"), (r"maqsad hisob|maqsadim\b", "maqsad"),
    (r"nima qila ol|buyruqlar|yordam|pomosh|chto ti umeesh|what can you|\bhelp\b", "yordam"),
    (r"post\w* (?:tayyorla|yoz)|podgotov\w* post|(?:write|prepare) (?:a )?post", "post"),
    (r"signal\w* natija|natijalar sahifa|rezultat\w* signal|signal results", "natija"),
    (r"haftalik|nedel|weekly", "haftalik"), (r"taqvim|kalendar|calendar|qachon hisobot|hisobotlar qachon", "taqvim"),
    (r"texnik|taymfreym|timeframe|tex\w* analiz|technical", "texnik"),
    (r"tahlil|taxlil|analiz|analy[sz]|baho\w* ber|korib ber|korib chiq|tekshirib ber", "tahlil"),
    (r"signal|siynal|kirish (?:nuqta|vaqti|narx)|kirsam|kirsa bola|olsam|sotib olish mumkin|trend|grafi[kg]|chizi[gq]|chart|halol|halal|shariat|aaoifi", "signal"),
    (r"yangilik|yangilk|novost|\bnews\b|xabarnoma", "yangiliklar"),
    (r"skaner|skaynir|\bskan\b|\bscan|bozorni tekshir|hammasini tekshir", "skaner"),
    (r"royxat|kuzatuv|watch ?list|spisok", "royxat"), (r"pozitsiya|poziti|position|portfelim", "pozitsiyalar"), (r"jurnal|statistika|natijalarim|journal", "jurnal"),
    (r"kripto|kripta|crypto|tangalar", "kripto"), (r"darslik|darslar|\bdars\b|urok|lesson", "dars"), (r"demo", "demo"), (r"sozlama|nastroy|settings", "sozlama"),
    (r"tilni|tilini|til ozgar|yazik|language", "til"), (r"ilova|prilojen|\bapp\b", "ilova"), (r"ibkr", "ibkr"))]


async def run(update: Update, ctx: A.Ctx, name: str, t: str = "") -> None:
    """COMMANDS dagi amalni bajaradi."""
    ctx.args = [t] if t else []
    if A.guest() and name not in (*A.GUEST_COMMANDS, "taqvim", "demo", "nega"):
        await A.say(update, "Bu bo'lim faqat bot egasiga ochiq.")
    elif COMMANDS[name][1] and not t:
        await A.say(update, "Qaysi aksiya? Nomini ham yozing, masalan: TEVA ni kanalga qo'y" if name == "kanalga" else "Qaysi aksiya? Nomini ham yozing, masalan: TEVA ni tahlil qil")
    elif name == "kanalga":
        await Q.share(ctx.bot, A.store(ctx), ctx.bot_data, update.effective_chat.id, t)
    elif name == "tahlil":
        await A.do_analysis(update, ctx, t)
    elif name == "nega":
        await Q.why(update, ctx, t)
    elif name == "texnik":
        await Q.texnik(update, ctx)
    else:
        if name not in ("signal", "kripto", "opsion"):
            ctx.args = []
        await ({"taqvim": calendar, "demo": demo, "kanalyangi": A.news_now, "natija": A.xizmat.natija, "reja": A.imkon.reja, "taklif": A.imkon.taklif, "xatolarim": A.imkon.xatolarim, "dividend": A.imkon.dividend, "rasm": A.imkon.rasm_cmd, "xarita": A.xarita.xarita_cmd, "opsion": A.opsion.opsion}.get(name) or getattr(A, name))(update, ctx)


POLLS = re.compile(r"sorovnoma|viktorina|\bopros|\bquiz|\bpoll\b")


async def channel_order(update: Update, ctx: A.Ctx, text: str, q: str) -> bool:
    """Gapda "kanal" bor: holati, rejimi yoki kanalga chiqarish."""
    s = A.store(ctx)
    own = re.search(r"kanal\w*\s+(?:shu(?:ni)?\s+)?(?:yoz|tashla|joyla|qo.?y)\w*\s*:\s*(.+)", text, re.I | re.S)
    if own:         # o'z matni: tugma bosilgach chiqadi
        key, n = await A.offer(ctx.bot, s, str(update.effective_chat.id), esc(own[1].strip()))
        s.set(f"last:{update.effective_chat.id}", f"p:{key}:{n}")
        return True
    self_, news_ = re.search(r"\bozi\b|avto|avtomat|har kun|doim|\btur\b|kajdiy|every", q), re.search(r"yangil|novost|\bnews\b", q)
    strong = bool(STRONG.search(q))
    if POLLS.search(q):
        if STOP_IT.search(q):
            s.set("chan_poll", 1)
            await A.qulaylik.poll_switch(update, ctx)
            return True
        if ASK.search(q) or MEANING.search(q):
            return False
        await (A.qulaylik.poll_order(update, ctx, A.qulaylik.QUIZ if "viktorina" in q or "quiz" in q else A.qulaylik.POLL) if strong and not self_ and "natija" not in q else A.sorov(update, ctx))
        return True
    if STOP_IT.search(q):
        if "signal" in q and s.get("chan_signals", "1") == "1":
            await Q.channel_signals(update, ctx)
        elif self_:
            ctx.args = ["tasdiq"]
            await A.kanal(update, ctx)
        else:
            await A.say(update, "Yaxshi, kanalga chiqarmayman.")
        return True
    if "natija" in q:
        await Q.channel_results(update, ctx)
        return True
    if strong and re.search(r"\b(?:bilim|dars|maslahat|saboq|foydali)", q) and not ASK.search(q) and not self_:
        await A.xizmat.tip_order(update, ctx)
        return True
    if MEANING.search(q):
        return False
    if self_ and (strong or re.search(r"yoq|chiq|rejim", q)) and not SILENT.search(q):
        ctx.args = ["avto"]
        await A.kanal(update, ctx)
        return True
    if SILENT.search(q) and not strong:
        await run(update, ctx, "kanal")
        return True
    if ASK.search(q) or not strong and not WEAK.search(q):
        if len(q.split()) <= 4 and not ASK.search(q):       # "kanal", "kanalni ula", "kanalim"
            await run(update, ctx, "kanal")
            return True
        return False
    t = mentioned(s, text)
    kind, x = ("a", t) if t else ("n", "") if news_ else await last_seen(update, ctx)
    # "kanalga reklama tashla" oxirgi tahlilni chiqarib yubormasin: nima ekani aytilmagan bo'lsa, avval so'raladi
    strong = strong and bool(t or news_ or PRONOUN.search(q) or len(q.split()) <= 2 or re.search(r"tahlil|taxlil|analiz|signal|aksiya|grafi|post|javob", q))
    if kind == "c":
        await A.say(update, f"❌ {x} kanalga chiqmaydi. Kanal qoidasi: faqat AAOIFI bo'yicha dastlab mos aksiyalar, tangalar esa bu saralashdan o'tkazilmagan.")
    elif kind == "p":
        key, _, n = x.partition(":")
        await A.say(update, await A.release(ctx.bot, s, key, update.effective_chat.id, int(n)))
    elif not kind and "signal" in q:
        if s.get("chan_signals", "1") != "1":
            await Q.channel_signals(update, ctx)
        else:
            await run(update, ctx, "kanal")
    elif not strong and x or not strong and kind == "n":        # "qo'ysam bo'ladimi", "chiqarmoqchiman": avval tasdiq
        name = "kanalyangi" if kind == "n" else "kanalga"
        await A.say(update, "Bugungi yangilik kanalga chiqsinmi?" if kind == "n" else f"{x} tahlili kanalga chiqsinmi?",
                    reply_markup=Kb([[Btn(tr("📢 Kanalga chiqarish"), callback_data=f"m:ber:{name}" + (f":{x}" if x else ""))]]))
    else:
        if not x and kind != "n" and not PRONOUN.search(q) and len(q.split()) > 2:
            return False
        await run(update, ctx, "kanalyangi" if kind == "n" else "kanalga", x)
    return True


async def understand(update: Update, ctx: A.Ctx, text: str) -> bool:
    """Oddiy gapdagi buyruqni topib bajaradi. Tushunmasa, False: gap AI ga savol bo'lib ketadi."""
    q, s = norm(text), A.store(ctx)
    n = len(q.split())
    if CHANNEL.search(q) and (n <= 25 or ":" in text):
        if A.guest():
            await A.say(update, "Bu bo'lim faqat bot egasiga ochiq.")
            return True
        return await channel_order(update, ctx, text, q)
    goal = A.qulaylik.parse_goal(text) if n <= 25 else None
    if goal:
        await A.qulaylik.goal_say(update, *goal)
        return True
    if n <= 14 and A.xizmat.VERSUS.search(q) and not MEANING.search(q):
        await A.xizmat.compare(update, ctx, text)
        return True
    if n < 2 and not any(p.fullmatch(q) for p, _ in RULES) or n > 14 or MEANING.search(q):
        return False
    t = mentioned(s, text)
    if not t and PRONOUN.search(q) and not A.guest():
        kind, x = await last_seen(update, ctx)
        t = x if kind == "a" else ""
    nums = [float(x.replace(",", ".")) for x in re.findall(r"(?<![\w.])\d+(?:[.,]\d+)?", q)]
    if t and nums and re.search(r"xabar|habar|ogoh|ayt|signal ber|soobsh|napomni|alert|notify|tell me", q) and re.search(r"tush|yet|chiq|kel|bol|ga\b|dan\b|upad|dostig|do\b|falls|hits|at\b|reach", q):
        ctx.args = [t, f"{nums[-1]:g}"]
        await A.ogoh(update, ctx)
        return True
    if t and re.search(r"royxat|kuzatuv|watch|spisok", q):
        gone = re.search(r"ochir|olib tashla|chiqar|udal|uber|remove|delete", q)
        if gone or re.search(r"qosh|kirit|sol|qoy|dobav|add", q):
            ctx.args = ["2" if re.search(r"\b2\b|ikkinchi", q) else "1", t]
            await (A.ochir if gone else A.qosh)(update, ctx)
            return True
    if t and re.search(r"sotib oldim|\boldim\b|kupil|bought", q):
        if len(nums) >= 2:
            await A.say(update, f"Pozitsiyani yozish uchun shuni bosib nusxalang va yuboring:\n<code>/pozitsiya {t} {nums[0]:g} {nums[1]:g}</code>\nTartibi: soni, kirish narxi.")
        else:
            await A.say(update, f"Nechta va qaysi narxda? Bunday yozing: <code>/pozitsiya {t} 10 39.4</code>")
        return True
    coin = next((c for c in (A.crypto_signal.PLAN if A.crypto_signal else ()) if re.search(rf"\b{c.lower()}\b", q)), "bitcoin" in q and "BTC" or "")
    if n <= 4 and STRONG.search(q) and PRONOUN.search(q) and not A.guest() and not ASK.search(q):      # "shuni qo'y": kanalga deb tushunamiz, lekin so'raymiz
        kind, x = await last_seen(update, ctx)
        if kind == "a":
            await A.say(update, f"{x} tahlili kanalga chiqsinmi?", reply_markup=Kb([[Btn(tr("📢 Kanalga chiqarish"), callback_data=f"m:ber:kanalga:{x}")]]))
            return True
    if coin == t and t not in s.watchlist():
        t = ""
    for p, name in RULES:
        if not p.search(q):
            continue
        if coin and not t and name in ("tahlil", "signal", "kripto", "texnik"):
            name, t = "kripto", coin
        elif name == "kripto":
            t = ""
        if ASK.search(q) and name not in ("signal", "yangiliklar", "taqvim", "haftalik", "yordam", "soha", "mehmonlar", "xatolarim", "dividend"):
            return False
        if ASK.search(q) and name == "signal" and "signal" not in q and not t:
            return False
        if name in ("tahlil", "texnik") and not t:
            kind, x = ("", "") if A.guest() else await last_seen(update, ctx)
            if name == "tahlil" and n > 1:          # kompaniya nomi ro'yxatda yo'q bo'lsa, qidiruv topadi
                rest = Q.FILLER.sub(" ", text).strip(" .!?")
                if rest and len(rest.split()) <= 3 and not PRONOUN.search(norm(rest)):
                    return False
            t = x if kind == "a" else ""
        await run(update, ctx, name, t)
        return True
    return False


async def guess(update: Update, ctx: A.Ctx, text: str) -> bool:
    """Qoidalar tushunmagan buyruqni AI ro'yxatdan topadi. Kanalga chiqarish faqat tugma bilan. Savollar bu yerga kelmaydi."""
    q = norm(text)
    if A.guest() or "?" in text or ASK.search(q) or MEANING.search(q) or len(q.split()) > 20 or not ORDER.search(q):
        return False
    try:
        name, t = await ai.command(text, {k: v for k, (v, _) in COMMANDS.items()})
    except ai.AIError:
        return False
    t = t if data.TICKER_RE.fullmatch(t) else mentioned(A.store(ctx), text)
    if name and not t and COMMANDS[name][1]:
        kind, x = await last_seen(update, ctx)
        t = x if kind == "a" else ""
    if not name or COMMANDS[name][1] and not t:
        return False
    if name in ("kanalga", "kanalyangi"):
        await A.say(update, f"{t} tahlili kanalga chiqsinmi?" if name == "kanalga" else "Bugungi yangilik kanalga chiqsinmi?",
                    reply_markup=Kb([[Btn(tr("📢 Kanalga chiqarish"), callback_data=f"m:ber:{name}" + (f":{t}" if name == "kanalga" else ""))]]))
        return True
    await run(update, ctx, name, t)
    return True


ORDER = re.compile(r"\b(?:qil|ber|och|kor|korsat|chiqar|yubor|top|tekshir|ayt|qosh|ochir|qoy|quy|tashla|sol|yoz|tayyorla|jonat|boshla|yoq|pokaji|otkroy|sdelay|nayd|dobav|show|open|make|find|add|give|run|check)(?:gin|ing|ib|b|sat|sin|vor|chi)?\b")


ACTIONS = dict(zip((b for row in MENU for b in row),
                   (ask_ai, A.signal, ask_ticker, last_scan, A.royxat, A.jurnal, A.pozitsiyalar, A.sozlama, demo, calendar, lambda u, c: A.maqsad(u, c), A.dars, A.yangiliklar, lambda u, c: A.imkon.reja(u, c), lambda u, c: A.imkon.taklif(u, c), A.yordam, A.ilova))) | {REPORT: A.xato, CRYPTO: A.kripto}
