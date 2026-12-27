"""24-versiyaning Telegramdagi ko'rinishi: Instagram rasmi, do'st taklif qilish, 7 kunlik reja, savdo xatolari va dividendlar.

Hisob-kitob asos.py da, rasm chizish rasm.py da. Bu yerda faqat xabarlar, tugmalar va vaqtli ishlar.
"""
from __future__ import annotations

import asyncio
import datetime as dt
import json
import re
import time
from html import escape as esc, unescape
from pathlib import Path
from urllib.parse import quote

from telegram import Bot, InlineKeyboardButton as Btn, InlineKeyboardMarkup as Kb, InputMediaPhoto, Update
from telegram.constants import ParseMode
from telegram.error import TelegramError

from . import app as A, asos, darslik, data, rasm, sevimli, xizmat
from .report import usd
from .storage import Store
from .til import LANG, tr

OWNER_ONLY = "Bu bo'lim faqat bot egasiga ochiq."


def today() -> dt.date:
    return dt.datetime.now(A.TASHKENT).date()


async def send(bot: Bot, s: Store, uid: str, text: str, kb: object = None) -> bool:
    """Bitta odamga, o'z tilida. Botni to'xtatgan bo'lsa, False."""
    lang, was = A.lang_of(s, uid), LANG.get()
    LANG.set(lang)
    try:
        await bot.send_message(uid, tr(text), parse_mode=ParseMode.HTML, disable_web_page_preview=True, reply_markup=kb() if callable(kb) else kb)
        return True
    except TelegramError as e:
        A.log.warning("xabar bormadi: %s", e)
        return False
    finally:
        LANG.set(was)


# ---------- 1. Instagram uchun rasm ----------
LOGO = re.compile(r"/?logo(?:tip)?\b", re.I)


def insta_on(s: Store) -> bool:
    return s.get("insta", "1") == "1"


def logo_file(s: Store) -> Path:
    """Logotip bazaning yonida turadi, yangilanishda yo'qolmaydi."""
    return Path(s.run("PRAGMA database_list")[0]["file"]).parent / "logo.png"


def handle(s: Store) -> str:
    user = s.get("channel_user")
    return f"@{user}" if user else s.get("channel_name") or "TrendIQ"


async def picture(bot: Bot, s: Store, post: str, chart: bytes = b"") -> bool:
    """Postdan rasm va izoh yasab, faqat egasiga yuboradi."""
    owner, f = s.get("owner"), logo_file(s)
    logo = f.read_bytes() if f.exists() else None
    pics = await asyncio.to_thread(rasm.slides, post, f"{today():%d.%m.%Y}", handle(s), logo, chart)
    lang = A.lang_of(s, owner)
    head = tr("🖼 <b>Instagram uchun rasm tayyor</b>" + (f"\n{len(pics)} ta rasm: karusel qilib, shu tartibda yuklang." if len(pics) > 1 else ""), lang)
    if len(pics) > 1:
        await bot.send_media_group(owner, [InputMediaPhoto(p, caption=head if i == 0 else None, parse_mode=ParseMode.HTML) for i, p in enumerate(pics)])
    else:
        await bot.send_photo(owner, pics[0], caption=head, parse_mode=ParseMode.HTML)
    await bot.send_message(owner, tr("📋 Izoh, bosib nusxalang:", lang) + f"\n<pre>{esc(rasm.caption(post, handle(s)), quote=False)}</pre>", parse_mode=ParseMode.HTML, disable_web_page_preview=True,
                           reply_markup=Kb([[Btn(tr("🖼 Rasmni o'chirib qo'yish", lang), callback_data="m:instasw:")]]))
    return True


async def after_post(bot: Bot, s: Store, post: str, chart: bytes = b"") -> None:
    """Post kanalga chiqdi. Rasmdagi xato postga ham, botga ham xalaqit bermaydi."""
    s.set("insta_last", post)
    if not insta_on(s) or not s.get("owner"):
        return
    try:
        await picture(bot, s, post, chart)
    except Exception as e:
        A.log.warning("Instagram rasmi: %s", e)


def keep_draft(s: Store, key: str, text: str, chart: str = "") -> None:
    """Qoralama matni va grafigining Telegramdagi raqami: tugma bosilganda rasm shundan yasaladi. Oxirgi 20 tasi saqlanadi."""
    s.set(f"insta:{key}", f"{chart}\n{text}")
    s.run("DELETE FROM settings WHERE key LIKE 'insta:%' AND rowid NOT IN (SELECT rowid FROM settings WHERE key LIKE 'insta:%' ORDER BY rowid DESC LIMIT 20)")


async def after_draft(bot: Bot, s: Store, key: str) -> None:
    """Tasdiqlangan qoralama kanalga chiqdi."""
    chart, _, text = s.get(f"insta:{key}").partition("\n")
    if not text:
        return
    blob = b""
    if chart and insta_on(s):
        try:
            blob = bytes(await (await bot.get_file(chart)).download_as_bytearray())
        except TelegramError as e:
            A.log.warning("grafik olinmadi: %s", e)
    await after_post(bot, s, text, blob)


async def rasm_cmd(update: Update, ctx: A.Ctx) -> None:
    """/rasm: holati va oxirgi post. /rasm matn: shu matndan rasm, birinchi qatori sarlavha."""
    s = ctx.bot_data["store"]
    if not A.qulaylik.is_owner(update, ctx):
        await A.say(update, OWNER_ONLY)
        return
    m = update.message
    text = (m.text or "").partition("/rasm")[2].partition(" ")[2].strip() if m and ctx.args else ""
    if text.lower() == "logosiz":
        logo_file(s).unlink(missing_ok=True)
        await A.say(update, "✅ Logotip olib tashlandi, rasmda faqat TrendIQ yozuvi qoladi.")
        return
    if text:
        title, _, body = text.partition("\n")
        await picture(ctx.bot, s, f"<b>{esc(title)}</b>\n\n{esc(body.strip())}" if body.strip() else f"<b>{esc(title)}</b>")
        return
    await A.say(update, "🖼 <b>Instagram uchun rasm</b>\n\n" + ("Kanalga post chiqqanda rasmi va tayyor izohi sizga ham keladi." if insta_on(s) else "Rasm o'chirilgan: kanal postidan keyin o'zi kelmaydi.")
                + "\n\nO'z matningizdan: <code>/rasm Sarlavha</code>, keyingi qatordan matnni yozing.\nLogotip: rasmini <b>logo</b> degan izoh bilan shu yerga yuboring. Hozir: "
                + ("qo'yilgan. Olib tashlash: <code>/rasm logosiz</code>" if logo_file(s).exists() else "yo'q, faqat TrendIQ yozuvi."),
                reply_markup=Kb([*([[Btn(tr("🖼 Oxirgi postdan rasm"), callback_data="m:instaol:")]] if s.get("insta_last") else []), [insta_button(s)]]))


def insta_button(s: Store) -> Btn:
    return Btn(tr("🖼 Instagram rasmi: o'chirish" if insta_on(s) else "🖼 Instagram rasmi: yoqish"), callback_data="m:instasw:")


async def insta_switch(update: Update, ctx: A.Ctx, x: str = "") -> None:
    s = ctx.bot_data["store"]
    if A.qulaylik.is_owner(update, ctx):
        s.set("insta", int(not insta_on(s)))
        await A.say(update, "🖼 Instagram rasmi yoqildi: har kanal postidan keyin keladi." if insta_on(s) else "🖼 Instagram rasmi o'chirildi. Kerak bo'lganda: /rasm", reply_markup=Kb([[insta_button(s)]]))


async def insta_last(update: Update, ctx: A.Ctx, x: str = "") -> None:
    s = ctx.bot_data["store"]
    if A.qulaylik.is_owner(update, ctx) and s.get("insta_last"):
        await picture(ctx.bot, s, s.get("insta_last"))


async def logo_save(update: Update, ctx: A.Ctx, file: object) -> None:
    """Egasi "logo" izohi bilan yuborgan rasm. Keyingi rasmlarda TrendIQ yozuvi oldida turadi."""
    s = ctx.bot_data["store"]
    blob = bytes(await (await file.get_file()).download_as_bytearray())
    try:
        out = await asyncio.to_thread(rasm.logo, blob)
    except Exception as e:
        A.log.warning("logotip: %s", e)
        await A.say(update, "Bu fayldan rasm ochilmadi. PNG yoki JPG yuboring.")
        return
    logo_file(s).write_bytes(out)
    await A.say(update, "✅ Logotip saqlandi. Ko'rinishi: /rasm Namuna")


def is_logo(update: Update, ctx: A.Ctx) -> bool:
    return bool(LOGO.fullmatch((update.message.caption or "").strip())) and A.qulaylik.is_owner(update, ctx)


# ---------- 2. do'st taklif qilish ----------
def ref_link(bd: dict, uid: str, name: str) -> str:
    s = bd["store"]
    return f"https://t.me/{s.get('bot_name')}?start={asos.REF}{asos.ref_code(s, uid, name)}"


async def taklif(update: Update, ctx: A.Ctx) -> None:
    s, user = ctx.bot_data["store"], update.effective_user
    uid, boss = str(user.id), A.qulaylik.is_owner(update, ctx)
    if not s.get("bot_name") or s.get("open", "1") != "1":
        await A.say(update, "🎁 Bot hozir yopiq, shuning uchun taklif havolasi ishlamaydi." + (" Ochish: /ruxsat" if boss else ""))
        return
    link = ref_link(ctx.bot_data, uid, user.first_name or "")
    n, live = asos.ref_count(s, uid)
    L = ["🎁 <b>Do'stlaringizni taklif qiling</b>", "", "Sizning havolangiz:", f"<code>{link}</code>", "",
         f"Havola bilan kirganlar: <b>{n}</b>", f"Botdan foydalana boshlaganlar: <b>{live}</b>", ""]
    if boss:
        L.append("Bu havolani kanal va Instagram'ga ham qo'ysangiz bo'ladi: nechta odam kelgani ko'rinadi.")
        top = asos.ref_top(s)
        if top:
            L += ["", "<b>Eng ko'p taklif qilganlar</b>", *(f"{i}. {esc(r['name']) or '-'}: {r['live']} faol, {r['n']} kirgan" for i, r in enumerate(top, 1))]
    else:
        L += [f"Botdan foydalana boshlagan har bir do'stingiz uchun bitta sovg'a dars ochiladi, jami {len(asos.SOVGA)} ta. Ismingiz va natijangiz bot egasiga ko'rinadi, do'stlaringizning ismi esa sizga ko'rinmaydi."]
    share = f"https://t.me/share/url?url={quote(link, safe='')}&text={quote(tr('Aksiyalarni tekshirish va investitsiyani o‘rganish uchun bepul bot:'.replace('‘', chr(39))))}"
    have = len(asos.SOVGA) if boss else live
    await A.say(update, "\n".join(L), reply_markup=Kb([[Btn(tr("📤 Do'stga yuborish"), url=share)],
                                                       *[[Btn(f"{'🎁' if i <= have else '🔒'} {i}. {t}", callback_data=f"m:sovga:{i}")] for i, (t, _) in enumerate(asos.SOVGA, 1)]]))


async def gift(update: Update, ctx: A.Ctx, x: str) -> None:
    n, s, uid = int(x) if x.isdigit() else 0, ctx.bot_data["store"], str(update.effective_user.id)
    live = asos.ref_count(s, uid)[1]
    if not 1 <= n <= len(asos.SOVGA):
        return
    if n > live and not A.qulaylik.is_owner(update, ctx):
        await A.say(update, f"🔒 Bu dars {n} ta do'stingiz botdan foydalana boshlagach ochiladi. Hozir: {live}. Havolangiz: /taklif")
        return
    title, text = asos.SOVGA[n - 1]
    await A.say(update, f"🎁 <b>{esc(title)}</b>\n\n{text}", raw=True)


def arrive(bd: dict, uid: str, text: str) -> None:
    """Botga birinchi marta kirgan mehmon: havola bilan kelgan bo'lsa yoziladi."""
    m = re.fullmatch(rf"/start {asos.REF}([0-9a-f]{{10}})", text)
    if m:
        asos.ref_arrive(bd["store"], uid, m[1], today())


async def alive(bot: Bot, bd: dict, uid: str) -> None:
    """Mehmon START dan boshqa narsa qildi. Taklif bilan kelgan bo'lsa, taklif qilganga bir marta xabar boradi."""
    s = bd["store"]
    by = asos.ref_live(s, uid)
    if not by:
        return
    n = asos.ref_count(s, by)[1]
    if by == s.get("owner"):
        await send(bot, s, by, f"🎉 Havolangiz bilan kelgan odam botdan foydalana boshladi. Jami: {n}. Batafsil: /taklif")
        return
    home = s if A.allowed(s, by) else next((g for u, g in xizmat.visitors(bd) if u == by), None)
    if home:
        gift_ = Kb([[Btn(f"🎁 {asos.SOVGA[n - 1][0]}", callback_data=f"m:sovga:{n}")]]) if n <= len(asos.SOVGA) else None
        await send(bot, home, by, f"🎉 Do'stingiz botdan foydalana boshladi. Jami: {n}." + (" Sizga yangi dars ochildi:" if gift_ else " Rahmat!"), gift_)


# ---------- 3. 7 kunlik reja ----------
PLAN_AT = (10, 21)      # kunlik topshiriq yuboriladigan soatlar, Toshkent


def day_text(p: dict, best: dict[int, int]) -> str:
    n = p["n"]
    lesson, topic, task, _ = asos.REJA[n - 1]
    test, ex = asos.plan_done(p, best, n)
    return "\n".join([f"🚀 <b>{n}-kun / 7: {topic}</b>", "", f"📖 Dars: {lesson}-dars, 5-10 daqiqa", f"{'✅' if test else '📝'} Test: 5 ta savol" + (f", eng yaxshi ball {best[lesson]}/5" if test else ""),
                      f"{'✅' if ex else '📊'} Mashq: {task}", "", "Demo savdo o'yin puli bilan, haqiqiy buyurtma berilmaydi."])


def day_kb(p: dict) -> Kb:
    n, lesson = p["n"], asos.REJA[p["n"] - 1][0]
    done = Btn(tr("✅ Mashqni bajardim"), callback_data=f"m:reja:ex:{n}")
    return Kb([[Btn(tr("📖 Dars"), callback_data=f"d:{lesson}"), Btn(tr("📝 Test"), callback_data=f"d:q{lesson}")], [Btn(tr("📊 Demo savdo"), callback_data="m:demo:")] + ([] if n in p["ex"] else [done]),
               [Btn(tr("⏹ Rejani to'xtatish"), callback_data="m:reja:off")]])


def finish_text(p: dict, best: dict[int, int]) -> str:
    tests = sum(x[0] in best for x in asos.REJA)
    return "\n".join(["🏁 <b>7 kunlik reja tugadi</b>", "", f"Testlar: {tests}/7", f"Mashqlar: {len(p['ex'])}/7", "",
                      "Keyingi qadamlar:", "▫️ Qolgan ikki dars: 7 va 9, /dars", "▫️ Maqsad va oylik summa: /maqsad", "▫️ Demo hisobda kamida bir oy mashq qiling, haqiqiy pulga shoshilmang."])


async def reja(update: Update, ctx: A.Ctx) -> None:
    s, uid = A.store(ctx), str(update.effective_user.id)
    p, best = asos.plan(s, uid), xizmat.best(s, uid)
    state = p.get("state")
    if state == "on":
        await A.say(update, day_text(p, best) + ("" if p["n"] == len(asos.REJA) else "\n\nKeyingi kun topshirig'i ertaga 10:00 dan keyin keladi."), reply_markup=day_kb(p))
    elif state == "pause":
        await A.say(update, f"⏸ Rejangiz {p['n']}-kunda to'xtab turibdi.", reply_markup=resume_kb())
    else:
        head = finish_text(p, best) + "\n\n" if state == "done" else "🚀 <b>7 kunlik boshlovchi rejasi</b>\n\nHar kuni bitta qisqa dars, 5 savollik test va demo savdoda bitta mashq. Kuniga 15-20 daqiqa, bepul.\n\n"
        await A.say(update, head + "\n".join(f"{i}-kun: {x[1]}" for i, x in enumerate(asos.REJA, 1)), reply_markup=Kb([[Btn(tr("🔄 Qaytadan boshlash" if state == "done" else "🚀 Boshlash"), callback_data="m:reja:go")]]))


def resume_kb() -> Kb:
    return Kb([[Btn(tr("▶️ Davom ettirish"), callback_data="m:reja:on"), Btn(tr("🔄 Qaytadan"), callback_data="m:reja:go")]])


async def reja_press(update: Update, ctx: A.Ctx, x: str) -> None:
    s, uid = A.store(ctx), str(update.effective_user.id)
    p, best = asos.plan(s, uid), xizmat.best(s, uid)
    act, _, n = x.partition(":")
    if act == "go" and p.get("state") != "on":
        p = asos.plan_start(s, uid, today())
        note(ctx.bot_data, uid, "reja_bosh")
        await A.say(update, day_text(p, best) + "\n\nKeyingi kunlar har kuni 10:00 dan keyin keladi.", reply_markup=day_kb(p))
    elif act == "on" and p.get("state") in ("pause", "off"):
        n_ = min(p["n"] + (any(asos.plan_done(p, best, p["n"])) and p["sent"] < str(today())), len(asos.REJA))
        asos.plan_save(s, uid, p | {"state": "on", "idle": 0, "n": n_, "sent": str(today())})
        await reja(update, ctx)
    elif act == "off" and p.get("state") == "on":
        asos.plan_save(s, uid, p | {"state": "pause"})
        await A.say(update, "⏹ Reja to'xtatildi, endi topshiriq kelmaydi.", reply_markup=resume_kb())
    elif act == "ex" and p and n.isdigit() and 1 <= int(n) <= p["n"]:
        n = int(n)
        kind = asos.REJA[n - 1][3]
        A.tugma.demo_open(s, uid)
        _, cash, live, done = A.tugma.demo_state(s, uid)
        if n not in p["ex"] and not asos.exercise_ok(kind, live, done, cash):
            await A.say(update, f"Hali bajarilmagan. {asos.NEED[kind]}", reply_markup=Kb([[Btn(tr("📊 Demo savdo"), callback_data="m:demo:")]]))
            return
        if n not in p["ex"]:
            p["ex"].append(n)
            asos.plan_save(s, uid, p)
        await A.say(update, f"✅ {n}-kun mashqi bajarildi. Mashqlar: {len(p['ex'])}/7")
    elif x in ("go", "on"):
        await reja(update, ctx)


def note(bd: dict, uid: str, what: str) -> None:
    """Nechta mehmon rejani boshlagani va tugatgani, egasining statistikasi uchun."""
    if not A.allowed(bd["store"], uid):
        A.qulaylik.visit(bd["store"], uid, what, once=True)


def stats_lines(s: Store) -> list[str]:
    """/mehmonlar uchun qo'shimcha qatorlar."""
    n = {r["what"]: r["c"] for r in s.run("SELECT what, count(DISTINCT uid) AS c FROM visits WHERE what IN ('reja_bosh','reja_tugadi') GROUP BY what")}
    r = s.run("SELECT count(*) AS n, coalesce(sum(live),0) AS live FROM kelganlar")[0]
    return ([f"7 kunlik reja: {n['reja_bosh']} kishi boshlagan, {n.get('reja_tugadi', 0)} kishi tugatgan"] if n.get("reja_bosh") else []) + ([f"Taklif havolasi bilan: {r['n']} kishi kirgan, {r['live']} kishi faol. /taklif"] if r["n"] else [])


async def plan_job(ctx: A.Ctx) -> None:
    """Kuniga bir marta 10:00 dan keyin: rejada bo'lgan har kimga keyingi kun."""
    bd, now = ctx.bot_data, dt.datetime.now(A.TASHKENT)
    s, day = bd["store"], now.date()
    if not s.get("owner") or not PLAN_AT[0] <= now.hour < PLAN_AT[1] or s.get("reja_day") == str(day):
        return
    s.set("reja_day", day)
    people = [(u, s) for u in (s.get("owner"), *A.members(s))] + (xizmat.visitors(bd) if s.get("open", "1") == "1" else [])
    for uid, b in people:
        try:
            p, best = asos.plan(b, uid), xizmat.best(b, uid)
            step = asos.plan_step(p, best, day)
            if not step:
                continue
            asos.plan_save(b, uid, p)
            if step == "done":
                note(bd, uid, "reja_tugadi")
            text = {"next": lambda: day_text(p, best), "done": lambda: finish_text(p, best),
                    "pause": lambda: "⏸ Ikki kundan beri dars va mashqqa vaqt bo'lmadi, shuning uchun rejani to'xtatib turaman. Tayyor bo'lsangiz, shu joyidan davom etamiz."}[step]()
            if not await send(ctx.bot, b, uid, text, {"next": lambda: day_kb(p), "pause": resume_kb}.get(step)):
                asos.plan_save(b, uid, p | {"state": "pause"})
        except Exception:           # bitta odamdagi xato qolganlarni to'xtatmasin
            A.log.exception("reja")


# ---------- 4. savdo xatolari ----------
XATO = {
    "nostop": ("Stop yozilmagan", "{n} ta savdoda botga stop yozilmagan ({of} tadan).", "Kirishdan oldin stopni belgilang va /stop bilan yozing. IBKR'da stop qo'ygan bo'lsangiz ham, botga yozing: aks holda bot uni ko'rmaydi."),
    "late": ("Stopdan keyin ham ushlab turish", "{n} ta savdo stopdan 1% dan ham pastda yopilgan ({of} tadan).", "Stopni IBKR'da haqiqiy buyurtma qilib qo'ying, shunda qarorni qaytadan qilishga to'g'ri kelmaydi."),
    "early": ("Foydani erta olish", "{n} ta foydali savdo TP gacha bo'lgan yo'lning yarmiga yetmay yopilgan ({of} tadan).", "Yarmini soting, qolganining stopini kirish narxiga ko'taring."),
    "payoff": ("Zarar foydadan katta", "O'rtacha zarar {lose}, o'rtacha foyda {win}.", "Foyda/risk 1.5 dan past bo'lgan savdoga kirmang va stopni kengaytirmang."),
    "big": ("Bitta aksiyaga juda ko'p pul", "{n} ta savdo hozirgi kapitalning 10% idan katta bo'lgan ({of} tadan).", "Kirishdan oldin /hajm bilan nechta aksiya olishni hisoblang."),
    "down": ("Tushayotganda qo'shib olish", "{n} marta o'rtacha narxdan 3% dan ko'p pastda yana sotib olingan.", "Qo'shib olishni oldindan rejalang. Rejada bo'lmasa, stop ishlashi kerak."),
    "back": ("Zarardan keyin darrov qaytish", "{n} marta zarar bilan yopilgan aksiyaga 3 kun ichida yana kirilgan.", "Zarardan keyin shu aksiyaga kamida bir hafta kirmang yoki yangi signal kuting."),
    "slow": ("Zararni uzoq ushlash", "Zarardagi savdo o'rtacha {lose} kun, foydadagi {win} kun ushlangan.", "Muddat ham belgilang: reja ishlamasa, belgilangan kunda yoping."),
    "many": ("Juda ko'p savdo", "Oxirgi 30 kunda {n} ta savdo yopilgan.", "Haftasiga nechta savdo qilishingizga chegara qo'ying. Har savdo komissiya va shoshilinch qaror degani."),
}


def mistakes_text(d: dict) -> str:
    L = ["🧠 <b>Takrorlanayotgan xatolar</b>", ""]
    if d["n"] < asos.ENOUGH:
        return "\n".join([*L, f"Oxirgi 6 oyda yopilgan savdo {d['n']} ta. Xulosa uchun kamida {asos.ENOUGH} ta kerak.", "",
                          "Savdolarni yozib boring: /pozitsiya TEVA 10 39.4 37.8 41.1, yopganda /yop TEVA 41. IBKR ulangan bo'lsa, ular o'zi tushadi."])
    L += [f"Oxirgi 6 oy: {d['n']} ta yopilgan savdo, natija <b>{d['total']:+,.2f} $</b>"]
    for i, x in enumerate(d["found"][:4], 1):
        name, fact, tip = XATO[x["key"]]
        show = (lambda v: f"{v:.0f}") if x["key"] == "slow" else (lambda v: f"${v:,.2f}")
        L += ["", f"<b>{i}. {name}</b>", fact.format(n=x["n"], of=x["of"], **{k: show(x[k]) for k in ("win", "lose") if k in x})]
        L += ["Misol: " + ", ".join(x["tickers"])] if x["tickers"] else []
        L += [f"Shu savdolardagi zarar jami: ${x['loss']:,.2f}"] if x["loss"] > 0 else []
        L.append(f"💡 {tip}")
    if d["found"]:
        L += ["", f"Birinchisidan boshlang: keyingi 5 ta savdoda faqat shuni tuzating."] + ([f"Yana {len(d['found']) - 4} ta kichikroq xato bor."] if len(d["found"]) > 4 else [])
    else:
        L += ["", "✅ Takrorlanadigan xato topilmadi."]
    if d["unknown"]:
        L += ["", f"{d['unknown']} ta savdoning stop va TP darajasi noma'lum, stop haqidagi xulosaga ular kirmadi. Yangi savdolarda /stop bilan yozib boring."]
    return "\n".join([*L, "", "<i>Bir savdo bir nechta xatoga kirishi mumkin. Chegaralar taxminiy, bu moliyaviy maslahat emas.</i>"])


async def xatolarim(update: Update, ctx: A.Ctx) -> None:
    await A.say(update, mistakes_text(asos.mistakes(A.store(ctx), today())))


async def mistakes_job(ctx: A.Ctx) -> None:
    """Yakshanba 11:00 dan: yangi takrorlanadigan xato paydo bo'lsa, egasiga."""
    s, now = ctx.bot_data["store"], dt.datetime.now(A.TASHKENT)
    if not s.get("owner") or now.weekday() != 6 or not 11 <= now.hour < 21 or s.get("xato_day") == str(now.date()):
        return
    s.set("xato_day", now.date())
    d = asos.mistakes(s, now.date())
    keys = [x["key"] for x in d["found"]]
    if set(keys) - set(json.loads(s.get("xato_told", "[]"))):
        await A.tell(ctx.bot, s, mistakes_text(d))
    s.set("xato_told", json.dumps(keys))


# ---------- 5. dividend taqvimi ----------
AHEAD, BATCH, LATER = 3, 15, 6 * 3600       # ex-kundan necha kun oldin aytiladi; bir yurishda nechta aksiya yangilanadi; Yahoo xatosidan keyin kutish


async def load(bd: dict, names: list[str], most: int = BATCH) -> None:
    """Eskirgan dividend ma'lumotini Yahoo'dan yangilaydi. Kelmagani keyinroq qayta so'raladi."""
    s, bad = bd["store"], bd.setdefault("div_bad", {})
    for t in [t for t in asos.dividend_stale(s, names, today()) if time.monotonic() - bad.get(t, -LATER) >= LATER][:most]:
        try:
            asos.dividend_save(s, t, await asyncio.to_thread(data.dividend, t), today())
        except Exception as e:
            A.log.warning("dividend %s: %s", t, e)
            bad[t] = time.monotonic()
        await asyncio.sleep(bd["pause"] / 2)


def short(d: dt.date) -> str:
    return f"{d:%d.%m}" if d.year == today().year else f"{d:%d.%m.%Y}"


def due_line(x: dict) -> str:
    each = f"{usd(x['amount'])} bitta aksiyaga"
    return f"<b>{x['t']}</b>: " + (f"{x['qty']:g} ta × {usd(x['amount'])} = <b>{usd(x['qty'] * x['amount'])}</b>" if x["qty"] else each)


def dividend_text(rows: list[dict], none: list[str], wait: list[str]) -> str:
    L = ["💵 <b>Dividend taqvimi</b>", "Pozitsiyalaringiz va sevimlilar bo'yicha."]
    soon = sorted((x for x in rows if x["soon"]), key=lambda x: x["soon"]["pay"])
    if soon:
        L += ["", "<b>Puli yo'lda</b>", *(f"{short(x['soon']['pay'])} {due_line(x)}" for x in soon)]
    for head, sure in (("E'lon qilingan ex-dividend kunlari", True), ("Taxminiy, hali e'lon qilinmagan", False)):
        some = [x for x in rows if x["ex"] and x["sure"] == sure]
        if some:
            L += ["", f"<b>{head}</b>", *(f"{short(x['ex'])} {due_line(x)}" + (f", to'lov {short(x['pay'])}" if x["pay"] else "") for x in some[:25])]
    year = sum(x["qty"] * x["year"] for x in rows)
    if year:
        L += ["", f"Pozitsiyalardan yillik taxmin: <b>{usd(year)}</b>, soliqqacha"]
    if none:
        L += ["", "Dividend to'lamaydi: " + ", ".join(none[:30])]
    if wait:
        L += ["", "Ma'lumoti hali olinmadi: " + ", ".join(wait[:30])]
    return "\n".join([*L, "", "Dividend olish uchun aksiyani ex-kundan oldin olgan bo'lish kerak. Summa oxirgi to'lovga qarab olingan, yangisi boshqacha bo'lishi mumkin. AQSH odatda 30% gacha soliq ushlaydi. "
                      "O'sha kuni narx ham shunga yaqin tushadi, shuning uchun faqat dividend uchun olish foyda bermaydi."])


async def dividend(update: Update, ctx: A.Ctx) -> None:
    s, bd = A.store(ctx), ctx.bot_data
    names = sevimli.own(s)
    if not names:
        await A.say(update, "💵 <b>Dividend taqvimi</b>\n\nOchiq pozitsiya ham, sevimli aksiya ham yo'q. Pozitsiya qo'shing: <code>/pozitsiya KO 10 70</code> yoki ilovada yulduzchani bosing.")
        return
    if len(asos.dividend_stale(bd["store"], names, today())) > 3:
        await A.say(update, "⏳ Dividend ma'lumoti yuklanyapti, yarim daqiqa kuting.")
    await load(bd, names)
    on = s.get("div_note", "1") == "1"
    await A.say(update, dividend_text(*asos.dividends(s, names, today())), reply_markup=Kb([[Btn(tr("🔕 Eslatmani o'chirish" if on else "🔔 Eslatmani yoqish"), callback_data="m:divsw:")]]))


async def dividend_switch(update: Update, ctx: A.Ctx, x: str = "") -> None:
    s = A.store(ctx)
    s.set("div_note", int(s.get("div_note", "1") != "1"))
    await A.say(update, f"🔔 Dividend eslatmasi yoqildi: ex-kundan {AHEAD} kun oldin xabar beraman." if s.get("div_note") == "1" else "🔕 Dividend eslatmasi o'chirildi.")


def dividend_note(s: Store) -> tuple[str, list[str]]:
    """Yaqin kunlarda ex-kuni keladigan, hali aytilmagan aksiyalar: (xabar, belgilari). Faqat e'lon qilingan kunlar."""
    if s.get("div_note", "1") != "1":
        return "", []
    told, day = json.loads(s.get("div_told", "[]")), today()
    rows = [x for x in asos.dividends(s, sevimli.own(s), day)[0] if x["sure"] and 1 <= (x["ex"] - day).days <= AHEAD and f"{x['t']}:{x['ex']}" not in told]
    if not rows:
        return "", []
    L = ["💵 <b>Dividend yaqin</b>", ""]
    L += [f"Ex-kun {short(x['ex'])}: {due_line(x)}" + (f", to'lov {short(x['pay'])}" if x["pay"] else "") + (" · 💼 sizda bor" if x["qty"] else " · ⭐ sevimli") for x in rows]
    return "\n".join([*L, "", "Ex-kundan oldin egasi bo'lganlar oladi. Summa oxirgi to'lovga qarab, soliqqacha. Hammasi: /dividend"]), [f"{x['t']}:{x['ex']}" for x in rows]


async def dividend_job(ctx: A.Ctx) -> None:
    """Ma'lumotni oz-ozdan yangilab turadi, 17:00 dan keyin kuniga bir marta eslatadi. Egasiga ham, mehmonlarga ham."""
    bd, now = ctx.bot_data, dt.datetime.now(A.TASHKENT)
    s = bd["store"]
    if not s.get("owner") or not 9 <= now.hour < 22 or s.get("div_day") == str(now.date()):
        return
    guests = xizmat.visitors(bd) if s.get("open", "1") == "1" else []
    names = sorted({t for b in (s, *(g for _, g in guests)) for t in sevimli.own(b)})
    await load(bd, names)
    if now.hour < 17:
        return
    s.set("div_day", now.date())

    def told(b: Store, new: list[str]) -> None:
        b.set("div_told", json.dumps((json.loads(b.get("div_told", "[]")) + new)[-100:]))
    text, new = dividend_note(s)
    if text:
        await A.tell(ctx.bot, s, text)
        told(s, new)
    for uid, g in guests:
        text, new = dividend_note(g)
        if text and await send(ctx.bot, g, uid, text):
            told(g, new)


PRESS = {"instasw": insta_switch, "instaol": insta_last, "sovga": gift, "reja": reja_press, "divsw": dividend_switch,
         "xatol": lambda u, c, x: xatolarim(u, c), "divid": lambda u, c, x: dividend(u, c), "taklif": lambda u, c, x: taklif(u, c)}
JOBS = (plan_job, mistakes_job, dividend_job)
