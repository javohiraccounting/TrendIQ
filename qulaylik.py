"""21-versiya: haftalik zaxira nusxa va tiklash, sohalar bo'yicha diversifikatsiya, mehmonlar statistikasi,
kanalda haftalik so'rovnoma yoki viktorina, maqsad hisoblagichi."""
from __future__ import annotations

import asyncio
import datetime as dt
import io
import json
import math
import re
import sqlite3
import time
from html import escape as esc

from telegram import Bot, InlineKeyboardButton as Btn, InlineKeyboardMarkup as Kb, Update
from telegram.constants import ParseMode
from telegram.error import BadRequest, Forbidden, TelegramError, TimedOut

from . import app as A, bilim, data, qoshimcha as Q, scan, tugma, xizmat
from .storage import Store
from .til import tr

OWNER_ONLY = "Bu bo'lim faqat bot egasiga ochiq."


def is_owner(update: Update, ctx: A.Ctx) -> bool:
    """Ruxsat berilgan akkauntlar ham emas: nusxada va statistikada faqat egasiga tegishli ma'lumot bor."""
    return not A.guest() and str(update.effective_user.id) == ctx.bot_data["store"].get("owner")


# ---------- 1. zaxira nusxa ----------
# Nusxaga faqat shu sozlamalar tushadi. Yangi sozlama qo'shilsa, KEEP yoki SKIP ga yozing (test tekshiradi)
KEEP = ("capital", "risk", "least", "daily", "news", "news_time", "review", "auto", "chan_signals", "chan_tip", "chan_poll", "channel", "channel_name", "channel_user", "chan_off",
        "tip_n", "lesson", "members", "open", "app_host", "crypto_capital", "seeded", "qayta19", "poll_n", "quiz_n", "poll_kind", "polls", "backup", "fav", "fav_note", "insta", "div_note", "al_sig", "al_news", "al_earn", "al_sec", "guest_push", "panel", "avto25", "al_day")
KEEP_LIKE = ("royxat", "lang:", "quiz:", "demo:", "reja:")
# Maxfiy (taklif kodi, IBKR hisob raqami), vaqtinchalik yoki qayta tiklansa xabar va postlarni takrorlab yuboradigan belgilar
SKIP = ("owner", "invite", "invite_wrong", "ibkr_accounts", "ibkr_error", "ibkr_told", "ibkr_try", "asks", "bot_name", "cards_v", "chan_count", "chan_daily", "chan_err", "chan_fail",
        "chan_last", "chan_week", "fed_seen", "news_day", "no_data", "post_day", "post_fail", "post_note", "post_try", "scanned", "tip_day", "tip_try", "told_data", "web_rows", "proboy",
        "week_plan", "yahoo_told", "backup_day", "backup_try", "soha_day", "soha_told", "visits_from", "poll_live", "poll_day", "poll_try", "fav_day", "insta_last", "ref_salt", "reja_day", "xato_day", "xato_told", "div_day", "div_told", "sig_day", "darak_soni", "kunda")
SKIP_LIKE = ("ask:", "coin_told:", "draft:", "ibkr_day:", "ibkr_other:", "last:", "menu", "about:", "insta:", "name:", "share:", "shared:", "ai", "fault:")
REPLACE, UNITE = ("lists", "positions", "journal", "alerts", "demo"), ("trades", "posted")


def saved_key(k: str, v: str) -> bool:
    return k in KEEP or k.startswith(KEEP_LIKE) or k.startswith("ask:") and v == "denied"


def crypto_buys(bd: dict) -> list[list]:
    path = bd["db"].parent / "crypto.db"
    if not A.crypto_signal or not path.exists():
        return []
    db = A.crypto_signal.open_db(path)
    try:
        return [list(r) for r in db.execute("SELECT coin,price,atr,at FROM crypto_buys ORDER BY id")]
    finally:
        db.close()


def tables(s: Store) -> set[str]:
    return {r["name"] for r in s.run("SELECT name FROM sqlite_master WHERE type='table'")}


def snapshot(bd: dict) -> dict:
    """Egasining ma'lumotlari. Hisobot va kartalar kirmaydi (qayta yuklanadi), mehmonlarniki ham: u ularning shaxsiy ma'lumoti."""
    s = bd["store"]
    have = tables(s)
    return {"app": "TrendIQ", "v": 1, "version": A.VERSION, "at": dt.datetime.now(A.TASHKENT).isoformat(timespec="seconds"),
            "settings": {r["key"]: r["value"] for r in s.run("SELECT key,value FROM settings") if saved_key(r["key"], r["value"])},
            "tables": {t: [dict(r) for r in s.run(f"SELECT * FROM {t} ORDER BY rowid")] for t in (*REPLACE, *UNITE) if t in have}, "crypto": crypto_buys(bd)}


def contents(d: dict) -> str:
    """Nusxada nima borligi."""
    t = d["tables"]
    n = lambda k: len(t.get(k, []))  # noqa: E731
    lists = [sum(r.get("list") == i for r in t.get("lists", [])) for i in (1, 2)]
    L = [f"Ro'yxatlar: {lists[0]} va {lists[1]} ta aksiya", f"Pozitsiyalar: {n('positions')} · Jurnal: {n('journal')}", f"Ogohlantirishlar: {n('alerts')} · Kanal signallari: {sum(r.get('chan') not in ('own', 'kunda') for r in t.get('posted', []))}",
         f"Kripto xaridlar: {len(d['crypto'])}", f"Kanal: {esc(str(d['settings'].get('channel_name') or 'ulanmagan'))}"]
    members = json.loads(d["settings"].get("members") or "{}")
    return "\n".join(L + ([f"Ruxsatli akkauntlar: {len(members)}"] if members else []))


async def send_backup(bot: Bot, bd: dict, head: str) -> None:
    """Fayl faqat egasiga ketadi."""
    s, d = bd["store"], snapshot(bd)
    owner = s.get("owner")
    text = f"{head}\n{contents(d)}\n\nTiklash uchun shu faylni botga qaytarib yuboring. Unda shaxsiy ma'lumotlaringiz bor, boshqaga bermang. Token va kalitlar faylga kirmaydi."
    await bot.send_document(owner, io.BytesIO(json.dumps(d, ensure_ascii=False, indent=1).encode()), filename=f"trendiq-zaxira-{d['at'][:16].replace('T', '-').replace(':', '')}.json",
                            caption=tr(text, A.lang_of(s, owner)), parse_mode=ParseMode.HTML)


def backup_due(s: Store, now: dt.datetime) -> bool:
    """Yakshanba 10:00 dan. O'sha kuni bot o'chiq bo'lsa, keyingi kunlarda. Birinchisi kutmasdan yuboriladi."""
    sunday = now.date() - dt.timedelta(days=(now.weekday() + 1) % 7)
    return bool(s.get("owner")) and s.get("backup", "1") == "1" and 10 <= now.hour < 22 and s.get("backup_day") < str(sunday)


async def backup_job(ctx: A.Ctx) -> None:
    s, now = ctx.bot_data["store"], dt.datetime.now(A.TASHKENT)
    if not backup_due(s, now) or time.time() - float(s.get("backup_try", "0")) < 1800:
        return
    s.set("backup_try", time.time())
    await send_backup(ctx.bot, ctx.bot_data, "💾 <b>Haftalik zaxira nusxa</b>")
    s.set("backup_day", now.date())


async def zaxira(update: Update, ctx: A.Ctx) -> None:
    if not is_owner(update, ctx):
        await A.say(update, OWNER_ONLY)
        return
    s = ctx.bot_data["store"]
    await send_backup(ctx.bot, ctx.bot_data, "💾 <b>Zaxira nusxa</b>")
    s.set("backup_day", dt.datetime.now(A.TASHKENT).date())
    on = s.get("backup", "1") == "1"
    await A.say(update, "Nusxa har yakshanba 10:00 da o'zi keladi." if on else "Haftalik nusxa o'chirilgan, faqat /zaxira yozganingizda keladi.",
                reply_markup=Kb([[Btn(tr("💾 Haftalik nusxa: o'chirish" if on else "💾 Haftalik nusxa: yoqish"), callback_data="m:zaxsw:")]]))


async def backup_switch(update: Update, ctx: A.Ctx) -> None:
    if not is_owner(update, ctx):
        return
    s = ctx.bot_data["store"]
    s.set("backup", int(s.get("backup", "1") != "1"))
    await A.say(update, "💾 Haftalik nusxa yoqildi: har yakshanba 10:00 da keladi." if s.get("backup") == "1" else "💾 Haftalik nusxa o'chirildi. Qo'lda olish: /zaxira")


def read_backup(blob: bytes) -> dict | None:
    """Fayl shu botning nusxasi bo'lsa, tarkibi. Shakli buzilgan bo'lsa None."""
    try:
        d = json.loads(blob)
        ok = (d["app"] == "TrendIQ" and d["v"] == 1 and isinstance(d["at"], str) and all(isinstance(v, str) for v in d["settings"].values())
              and isinstance(json.loads(d["settings"].get("members") or "{}"), dict)
              and all(isinstance(r, dict) for rows in d["tables"].values() for r in rows) and all(len(r) == 4 for r in d["crypto"]))
        return d if ok else None
    except (ValueError, KeyError, TypeError, AttributeError):
        return None


async def restore_offer(update: Update, ctx: A.Ctx, blob: bytes) -> None:
    d = read_backup(blob)
    if not d:
        await A.say(update, "Bu fayl botning zaxira nusxasi emas yoki buzilgan.")
        return
    ctx.bot_data["restore"] = d
    await A.say(update, f"♻️ <b>Zaxira nusxadan tiklash</b>\nNusxa vaqti: {esc(d['at'][:16].replace('T', ' '))}\n\n{contents(d)}\n\nHozirgi ro'yxat, pozitsiya, jurnal, ogohlantirish va sozlamalar shu nusxadagisiga almashadi. "
                "Avval hozirgi holatning nusxasini yuboraman, fikringizdan qaytsangiz, o'shani tiklaysiz.",
                reply_markup=Kb([[Btn(tr("♻️ Ha, tiklash"), callback_data="m:tikla:ha"), Btn(tr("Yo'q"), callback_data="m:tikla:yoq")]]))


def restore(bd: dict, d: dict) -> None:
    """Hammasi bitta tranzaksiyada: xato bo'lsa, baza o'zgarmaydi. Savdolar va kanal signallari birlashtiriladi, nusxadan keyingilari yo'qolmaydi."""
    s = bd["store"]
    cols = {t: [r["name"] for r in s.run(f"PRAGMA table_info({t})")] for t in (*REPLACE, *UNITE)}
    if d["tables"].get("demo") and not cols["demo"]:
        s.run(tugma.DEMO)
        cols["demo"] = [r["name"] for r in s.run("PRAGMA table_info(demo)")]

    def put(t: str, r: dict, skip: tuple = (), word: str = "INSERT") -> None:
        ks = [c for c in cols[t] if c in r and c not in skip]
        s.db.execute(f"{word} INTO {t}({','.join(ks)}) VALUES({','.join('?' * len(ks))})", [r[k] for k in ks])
    with s.db:
        for t in REPLACE:
            if t in d["tables"]:
                s.db.execute(f"DELETE FROM {t}")
                for r in d["tables"][t]:
                    put(t, r)
        for r in d["tables"].get("trades", []):
            put("trades", r, word="INSERT OR IGNORE")
        now = [dict(r) for r in s.db.execute("SELECT * FROM posted")]
        have = {(r["chan"], r["msg"]) for r in now}
        lost = [r for r in d["tables"].get("posted", []) if (r["chan"], r["msg"]) not in have]
        if lost:            # signal raqami tartibdan olinadi, shuning uchun vaqti bo'yicha qayta teriladi
            s.db.execute("DELETE FROM posted")
            for r in sorted(now + lost, key=lambda r: r["at"]):
                put("posted", r, skip=("id",))
        for k, v in d["settings"].items():
            if saved_key(k, v):
                s.db.execute("INSERT INTO settings VALUES(?,?) ON CONFLICT(key) DO UPDATE SET value=excluded.value", (k, v))
        # nusxadan keyingi versiyada qo'shilgan tayyor ro'yxatlar keyingi ishga tushishda yana qo'shilsin
        for (k,) in s.db.execute("SELECT key FROM settings WHERE key LIKE 'royxat%'").fetchall():
            if k not in d["settings"]:
                s.db.execute("DELETE FROM settings WHERE key=?", (k,))
        s.db.execute("DELETE FROM settings WHERE key='ibkr_try'")
        if A.crypto_signal and (d["crypto"] or crypto_buys(bd)):
            db = A.crypto_signal.open_db(bd["db"].parent / "crypto.db")
            try:
                with db:
                    db.execute("DELETE FROM crypto_buys")
                    db.execute("DELETE FROM crypto_sent")
                    db.executemany("INSERT INTO crypto_buys(coin,price,atr,at) VALUES(?,?,?,?)", d["crypto"])
            finally:
                db.close()
    bd.pop("coins", None)


async def restore_press(update: Update, ctx: A.Ctx, x: str) -> None:
    if not is_owner(update, ctx):
        return
    d = ctx.bot_data.pop("restore", None)
    if x != "ha":
        await A.say(update, "Tiklanmadi, hammasi avvalgidek.")
        return
    if not d:
        await A.say(update, "Fayl topilmadi. Zaxira faylini qayta yuboring.")
        return
    try:
        await send_backup(ctx.bot, ctx.bot_data, "💾 <b>Tiklashdan oldingi holat</b>")
    except TelegramError as e:
        A.log.warning("tiklashdan oldingi nusxa bormadi: %s", e)
        await A.say(update, "Hozirgi holat nusxasini yubora olmadim, shuning uchun tiklamadim. Faylni qayta yuborib ko'ring.")
        return
    try:
        restore(ctx.bot_data, d)
    except (sqlite3.Error, KeyError, TypeError) as e:
        A.log.warning("tiklanmadi: %s", e)
        await A.say(update, "❌ Fayl buzilgan, tiklanmadi. Ma'lumotlaringiz o'zgarmadi.")
        return
    await A.say(update, f"✅ Tiklandi.\n{contents(snapshot(ctx.bot_data))}\n\nSignallar keyingi skanerda yangilanadi yoki hozir: /skaner")


# ---------- 2. diversifikatsiya ----------
HEAVY, CALM, FEW = 0.40, 0.35, 3         # ogohlantirish chegarasi; shundan pastga tushsa, qayta aytiladi; shuncha aksiyadan kam bo'lsa, o'zi yozmaydi
FUND, UNKNOWN = "Fondlar", "Sohasi noma'lum"
SECTORS = {"Technology": "Texnologiya", "Healthcare": "Sog'liqni saqlash", "Financial Services": "Moliya", "Consumer Cyclical": "Nozarur iste'mol", "Consumer Defensive": "Kundalik iste'mol",
           "Communication Services": "Aloqa va media", "Industrials": "Sanoat", "Energy": "Energetika", "Basic Materials": "Xomashyo", "Real Estate": "Ko'chmas mulk", "Utilities": "Kommunal xizmatlar"}


def sector(s: Store, bd: dict, t: str) -> str:
    """Saqlangan hisobotdan. Hisoboti yo'q bo'lsa, bo'sh."""
    r = s.run("SELECT json_extract(body,'$.sector') AS s, json_extract(body,'$.source') AS src FROM companies WHERE ticker=?", t)
    if r:
        return FUND if r[0]["src"] == scan.FUND else SECTORS.get(r[0]["s"], UNKNOWN)
    return bd.get("sectors", {}).get(t, "")


async def learn(s: Store, bd: dict, tickers: list[str]) -> None:
    """Bazada yo'q aksiyalarning sohasi Yahoo'dan, xotirada saqlanadi. Kelmasa, keyingi safar yana uriniladi."""
    for t in [t for t in tickers if not sector(s, bd, t)][:10]:
        try:
            c = await asyncio.to_thread(lambda t=t: data.fetch(t, peers=False, history=False))
            bd.setdefault("sectors", {})[t] = SECTORS.get(c.sector, UNKNOWN)
        except data.NotStock:
            bd.setdefault("sectors", {})[t] = FUND
        except Exception as e:
            A.log.warning("soha %s: %s", t, e)


def spread(s: Store, bd: dict, price: dict[str, float]) -> dict[str, dict[str, float]]:
    """Soha -> {aksiya: portfeldagi ulushi}, kattasi oldin. Narxi kelmagani tannarxda hisoblanadi."""
    worth: dict[str, float] = {}
    for p in s.positions():
        worth[p["ticker"]] = worth.get(p["ticker"], 0) + abs(p["qty"]) * price.get(p["ticker"], p["entry"])
    total, out = sum(worth.values()), {}
    for t, v in sorted(worth.items(), key=lambda x: -x[1]):
        out.setdefault(sector(s, bd, t) or UNKNOWN, {})[t] = v / total
    return dict(sorted(out.items(), key=lambda x: -sum(x[1].values())))


def heavy(d: dict[str, dict[str, float]], level: float = HEAVY) -> dict[str, float]:
    """Chegaradan oshgan sohalar. Fond ichida ko'p soha bo'lishi mumkin, shuning uchun hisobga kirmaydi."""
    return {k: sum(v.values()) for k, v in d.items() if k not in (FUND, UNKNOWN) and sum(v.values()) > level}


def spread_text(d: dict[str, dict[str, float]], lost: list[str]) -> str:
    L = ["🧩 <b>Diversifikatsiya: sohalar bo'yicha</b>"]
    for name, ts in d.items():
        share = sum(ts.values())
        L += ["", f"<b>{name}: {share:.0%}</b>", "▓" * max(1, round(share * 10)) + "░" * (10 - max(1, round(share * 10))),
              ", ".join(f"{t} {v:.0%}" for t, v in list(ts.items())[:8]) + (f" +{len(ts) - 8}" if len(ts) > 8 else "")]
    n, big = sum(map(len, d.values())), heavy(d)
    L.append("")
    if n < FEW:
        L.append("Pozitsiyalar kam, shuning uchun ulushlar katta ko'rinadi.")
    if big:
        L += [f"⚠️ Portfelning {v:.0%} qismi bitta sohada: {k}." for k, v in big.items()]
        L.append("Bu soha tushsa, portfelning katta qismi birga tushadi. Keyingi xaridni boshqa sohadan tanlash ulushni kamaytiradi.")
    elif n >= FEW:
        L.append(f"✅ Hech bir soha {HEAVY:.0%} dan oshmagan.")
    if lost:
        L.append("Narxi olinmadi, tannarxda hisoblandi: " + ", ".join(lost[:20]))
    return "\n".join([*L, "", f"Ulushlar faqat ochiq pozitsiyalardan, naqd pul va kriptosiz. {HEAVY:.0%} chegara qat'iy qoida emas, ehtiyot chorasi."])


async def measure(s: Store, bd: dict) -> tuple[dict[str, dict[str, float]], list[str]]:
    names = sorted({p["ticker"] for p in s.positions()})
    try:
        price = await asyncio.to_thread(data.quotes, names)
    except Exception as e:
        A.log.warning("diversifikatsiya narxlari: %s", e)
        price = {}
    await learn(s, bd, names)
    return spread(s, bd, price), [t for t in names if t not in price]


async def soha(update: Update, ctx: A.Ctx) -> None:
    s = A.store(ctx)
    if not s.positions():
        await A.say(update, "Ochiq pozitsiya yo'q. Misol: <code>/pozitsiya TEVA 10 39.4 37.8 41.1</code>")
        return
    await A.say(update, spread_text(*await measure(s, ctx.bot_data)))


def warn_added(s: Store, bd: dict, t: str) -> str:
    """Pozitsiya qo'shilganda, tannarx bo'yicha: aksiyaning sohasi chegaradan oshgan bo'lsa, ogohlantirish."""
    d, name = spread(s, bd, {}), sector(s, bd, t)
    v = heavy(d).get(name)
    return f"\n⚠️ Portfelning {v:.0%} qismi bitta sohada: {name}. Batafsil: /soha" if v and sum(map(len, d.values())) >= FEW else ""


async def spread_job(ctx: A.Ctx) -> None:
    """Kuniga bir marta, 18:00 dan keyin. Soha chegaradan yangi oshganda yoki yana 10 foizga ko'payganda aytiladi."""
    s, now = ctx.bot_data["store"], dt.datetime.now(A.TASHKENT)
    if not s.get("owner") or not 18 <= now.hour < 23 or s.get("soha_day") == str(now.date()):
        return
    s.set("soha_day", now.date())
    if len({p["ticker"] for p in s.positions()}) < FEW:
        return
    d, lost = await measure(s, ctx.bot_data)
    told = {k: v for k, v in json.loads(s.get("soha_told", "{}")).items() if k in heavy(d, CALM)}
    fresh = {k: v for k, v in heavy(d).items() if k not in told or v >= told[k] + 0.10}
    if fresh:
        await A.tell(ctx.bot, s, spread_text(d, lost))
    s.set("soha_told", json.dumps(told | fresh, ensure_ascii=False))


# ---------- 3. mehmonlar statistikasi ----------
VISITS = "CREATE TABLE IF NOT EXISTS visits(day TEXT NOT NULL, uid TEXT NOT NULL, what TEXT NOT NULL, n INTEGER NOT NULL, PRIMARY KEY(day, uid, what))"
PARTS = {"tahlil": "Aksiya tahlili", "signal": "Signallar", "texnik": "Texnik tahlil", "solishtir": "Solishtirish", "qiymat": "DCF", "hisobot": "AI hisobot", "ai": "AI savol-javob", "royxat": "Kuzatuv ro'yxati",
         "skaner": "Skaner", "haftalik": "Haftalik reja", "ogoh": "Narx ogohlantirishi", "pozitsiyalar": "Pozitsiyalar", "soha": "Diversifikatsiya", "jurnal": "Jurnal", "portfel": "Kapital va hajm",
         "zakot": "Zakot", "dars": "Darslik va testlar", "yangiliklar": "Yangiliklar", "natija": "Signallar natijasi", "demo": "Demo savdo", "taqvim": "Taqvim", "maqsad": "Maqsad hisoblagichi",
         "ilova": "Ilova", "grafik": "Grafik skrinshoti", "reja": "7 kunlik reja", "taklif": "Do'st taklif qilish", "xatolarim": "Savdo xatolari", "dividend": "Dividend taqvimi"}
SAME = {"qosh": "royxat", "ochir": "royxat", "pozitsiya": "pozitsiyalar", "yop": "pozitsiyalar", "stop": "pozitsiyalar", "hajm": "portfel", "kapital": "portfel", "nega": "tahlil"}
PRESS = {"g": "tahlil", "w": "royxat", "r": "hisobot", "s": "signal", "d": "dars", "m:t": "tahlil", "m:tf": "texnik", "m:nega": "tahlil", "m:keyin": "tahlil", "m:hafta": "haftalik", "m:sig": "signal",
         "m:taqvim": "taqvim", "m:poz": "pozitsiyalar", "m:k": "portfel", "m:kapital": "portfel", "m:soha": "soha", "m:maqsad": "maqsad", "m:reja": "reja", "m:taklif": "taklif", "m:sovga": "taklif", "m:xatol": "xatolarim", "m:divid": "dividend", "m:divsw": "dividend", **dict.fromkeys(("m:demo", "m:buy", "m:xarid", "m:sot", "m:yangi"), "demo")}
MENU = dict(zip((b for row in tugma.MENU for b in row), ("ai", "signal", "tahlil", "skaner", "royxat", "jurnal", "pozitsiyalar", "", "demo", "taqvim", "maqsad", "dars", "yangiliklar", "reja", "taklif", "", "ilova")))
FROM_CHANNEL = "kanaldan"


def prepare(s: Store) -> None:
    s.run(VISITS)
    if not s.get("visits_from"):
        s.set("visits_from", dt.datetime.now(A.TASHKENT).date())


def part_of(update: Update, ctx: A.Ctx) -> str:
    """So'rov qaysi bo'limga tegishli. Yozilgan matnning o'zi hech qayerda saqlanmaydi."""
    q, m = update.callback_query, update.message
    if q:
        kind, _, rest = (q.data or "").partition(":")
        return PRESS.get(f"m:{rest.partition(':')[0]}" if kind == "m" else kind, "")
    text = (m.text or "").strip()
    if not text:
        return "grafik"
    if text.startswith("/"):
        name = text[1:].split()[0].split("@")[0].lower()
        if name == "start":
            return FROM_CHANNEL if text[6:].strip() in ("natija", "dars") else ""
        return SAME.get(name, name)
    b = tugma.pressed(text)
    if b:
        return MENU.get(b, "")
    wait = (ctx.user_data.get("wait") or ("", 0.0))[0]
    if wait:
        return SAME.get(wait, wait)
    norm = tugma.norm(text)
    if parse_goal(text):
        return "maqsad"
    if xizmat.VERSUS.search(norm):
        return "solishtir"
    if len(text.split()) == 1 and len(text) <= 9:
        return "tahlil"
    if tugma.ASK.search(norm) or tugma.MEANING.search(norm):
        return "ai"
    return next((name for p, name in tugma.RULES if p.search(norm)), "") or ("tahlil" if Q.company_in(A.store(ctx), text) else "ai")


def visit(s: Store, uid: str, what: str, once: bool = False) -> None:
    """Faqat kun, akkaunt raqami, bo'lim va soni. Statistika xatosi botni to'xtatmasin."""
    try:
        s.run(f"INSERT INTO visits VALUES(?,?,?,1) ON CONFLICT(day,uid,what) DO UPDATE SET n=n+{int(not once)}", str(dt.datetime.now(A.TASHKENT).date()), uid, what)
    except sqlite3.Error as e:
        A.log.warning("statistika: %s", e)


def stats_text(bd: dict, today: dt.date) -> str:
    s = bd["store"]
    since = lambda n: str(today - dt.timedelta(days=n - 1))  # noqa: E731
    people = lambda n: s.run("SELECT count(DISTINCT uid) AS c FROM visits WHERE day>=?", since(n))[0]["c"]  # noqa: E731
    start = s.get("visits_from")
    L = ["📈 <b>Mehmonlar statistikasi</b>", f"Hisob {start[8:]}.{start[5:7]}.{start[:4]} dan beri. Siz va ruxsatli akkauntlar kirmaydi.", "",
         f"Jami mehmonlar: <b>{len(A.guests(bd))}</b>", f"Bugun: {people(1)} · 7 kunda: {people(7)} · 30 kunda: {people(30)}"]
    first = s.run("SELECT count(*) AS c FROM (SELECT uid FROM visits GROUP BY uid HAVING min(day)>=?)", since(7))[0]["c"]
    back = s.run("SELECT count(*) AS c FROM (SELECT uid FROM visits WHERE day>=? GROUP BY uid HAVING count(DISTINCT day)>1)", since(30))[0]["c"]
    came = s.run("SELECT count(DISTINCT uid) AS c FROM visits WHERE day>=? AND what=?", since(30), FROM_CHANNEL)[0]["c"]
    if start < since(7):        # hisob endi boshlangan bo'lsa, eski mehmon ham yangi ko'rinadi
        L.append(f"7 kunda birinchi marta kelganlar: {first}")
    L += [f"30 kunda bir necha kun qaytganlar: {back}", f"30 kunda kanaldagi havoladan kelganlar: {came}", *A.imkon.stats_lines(s)]
    rows = [r for r in s.run("SELECT what, count(DISTINCT uid) AS c, sum(n) AS n FROM visits WHERE day>=? GROUP BY what ORDER BY c DESC, n DESC, what", since(30)) if r["what"] in PARTS]
    L += ["", "<b>Bo'limlar, 30 kun</b>"] + [f"{i}. {PARTS[r['what']]}: {r['c']} kishi, {r['n']} marta" for i, r in enumerate(rows[:12], 1)] if rows else ["", "Hali mehmon kirmagan."]
    if rows:
        idle = [v for k, v in PARTS.items() if k not in {r["what"] for r in rows}]
        L += ["", "Hech kim ochmagan: " + ", ".join(idle)] if idle else []
        L += ["", "Tartib odam soni bo'yicha. Mehmon nima yozgani saqlanmaydi."]
    return "\n".join(L)


async def mehmonlar(update: Update, ctx: A.Ctx) -> None:
    await A.say(update, stats_text(ctx.bot_data, dt.datetime.now(A.TASHKENT).date()) if is_owner(update, ctx) else OWNER_ONLY)


# ---------- 4. kanalda so'rovnoma va viktorina ----------
POLL_TIME, POLL_OPEN = dt.time(17), 6        # yakshanba 17:00, shuncha kundan keyin yopiladi va natijasi egasiga keladi
POLL, QUIZ = "poll", "quiz"
SOROV: list[tuple[str, tuple[str, ...]]] = [
    ("Investitsiya bo'yicha tajribangiz qancha?", ("Hali boshlamaganman", "1 yilgacha", "1-3 yil", "3 yildan ko'p")),
    ("Kanalda nimani ko'proq ko'rishni xohlaysiz?", ("Kompaniya tahlili", "Boshlovchilar uchun darslar", "Bozor yangiliklari", "Shaxsiy byudjet va jamg'arma", "Halol investitsiya")),
    ("Boshlashingizga nima xalaqit beryapti?", ("Bilim yetishmaydi", "Pul yetishmaydi", "Zarardan qo'rqaman", "Halolligiga ishonchim yo'q", "Hech narsa, boshlaganman")),
    ("Har oy daromadingizning qancha qismini jamg'arasiz?", ("Jamg'ara olmayapman", "10% gacha", "10-20%", "20% dan ko'p")),
    ("Pulingizni necha yilga investitsiya qilasiz?", ("1 yilgacha", "1-3 yil", "3-10 yil", "10 yildan ko'p", "Hali o'ylab ko'rmaganman")),
    ("Aksiyangiz 20% tushsa, nima qilasiz?", ("Darrov sotaman", "Sababini o'rganaman", "Yana sotib olaman", "Kutaman")),
    ("Jamg'armangizning ko'p qismi qayerda?", ("Naqd pulda", "Bank omonatida", "Aksiyalarda", "Ko'chmas mulkda", "Oltinda", "Jamg'armam yo'q")),
    ("Qaysi mavzuda dars kerak?", ("Moliyaviy hisobot o'qish", "Aksiya qiymatini hisoblash", "Texnik tahlil", "Risk va portfel", "Broker hisobini ochish")),
    ("Investitsiyadan asosiy maqsadingiz nima?", ("Uy yoki mashina", "Farzandlar kelajagi", "Qarilik uchun zaxira", "Qo'shimcha daromad", "Pul qadrini saqlash")),
    ("Kanaldagi postlar uzunligi qanday bo'lsin?", ("Qisqa, 1 daqiqalik", "O'rtacha, 3 daqiqalik", "Batafsil tahlil", "Farqi yo'q")),
]


def polls_on(s: Store) -> bool:
    return s.get("chan_poll", "1") == "1"


def next_kind(s: Store) -> str:
    return QUIZ if s.get("poll_kind") == POLL else POLL


def poll_item(s: Store, kind: str) -> tuple[str, tuple[str, ...], int | None, str]:
    """(savol, javoblar, to'g'risi, izoh). Viktorina savollari darslardagi testlardan, har safar boshqa darsdan."""
    n = int(s.get(f"{kind}_n", "0"))
    if kind == POLL:
        return (*SOROV[n % len(SOROV)], None, "")
    k = len(bilim.TESTS)
    n %= k * 5
    return bilim.TESTS[n % k + 1][n // k]


async def close_poll(bot: Bot, s: Store) -> None:
    """Ochiq so'rovnomani yopadi va natijasini egasiga aytadi. Tarmoq xatosida keyingi safar qayta uriniladi."""
    live = json.loads(s.get("poll_live") or "{}")
    if not live:
        return
    try:
        p = await bot.stop_poll(live["chan"], live["msg"])
    except (BadRequest, Forbidden) as e:         # post o'chirilgan yoki kanalda qo'lda yopilgan
        A.log.warning("so'rovnoma yopilmadi: %s", e)
        s.set("poll_live", "")
        return
    s.set("poll_live", "")
    r = {"day": live["at"][:10], "kind": live["kind"], "q": p.question, "votes": [[o.text, o.voter_count] for o in p.options], "right": live["right"]}
    s.set("polls", json.dumps([*json.loads(s.get("polls") or "[]"), r][-30:], ensure_ascii=False))
    await A.tell(bot, s, "🗳 <b>Kanal so'rovnomasi yakunlandi</b>\n\n" + poll_result(r))


def poll_result(r: dict) -> str:
    total = sum(n for _, n in r["votes"])
    rows = list(enumerate(r["votes"]))
    if r["right"] is None:
        rows.sort(key=lambda x: -x[1][1])
    return "\n".join([f"<b>{esc(r['q'])}</b>", f"Ovozlar: {total}",
                      *(f"{'✅' if i == r['right'] else '▫️'} {esc(o)}: {n}" + (f" ({n / total:.0%})" if total else "") for i, (o, n) in rows)])


async def post_poll(bot: Bot, s: Store, kind: str) -> str:
    """Kanalga chiqaradi. Chiqmasa, sababini qaytaradi va navbat siljimaydi."""
    ask, options, right, why = poll_item(s, kind)
    link = xizmat.bot_link(s, "dars")
    more = {"type": "quiz", "correct_option_ids": [right], "explanation": why} if kind == QUIZ else {}
    chan, now = s.get("channel"), dt.datetime.now(A.TASHKENT)
    try:
        await close_poll(bot, s)
    except TelegramError as e:
        return Q.reason(e)
    try:
        m = await bot.send_poll(chan, ask, list(options), is_anonymous=True, reply_markup=Kb([[Btn("📚 Bepul darslar va testlar", url=link)]]) if link else None, **more)
    except TimedOut:                # chiqqan-chiqmagani noma'lum: ikkinchi nusxa chiqib ketmasin
        s.set("poll_day", now.date())
        return "Telegram vaqtida javob bermadi, kanalni tekshiring"
    except TelegramError as e:
        Q.mark(s, Q.reason(e))
        return Q.reason(e)
    Q.mark(s)
    for k, v in {"poll_live": json.dumps({"chan": chan, "msg": m.message_id, "kind": kind, "right": right, "at": now.isoformat()}), f"{kind}_n": int(s.get(f"{kind}_n", "0")) + 1,
                 "poll_kind": kind, "poll_day": now.date()}.items():
        s.set(k, v)
    return ""


async def poll_job(ctx: A.Ctx) -> None:
    """Yakshanba 17:00 dan 22:00 gacha bitta, navbat bilan so'rovnoma va viktorina. Tasdiqli rejimda avval egasidan so'raladi."""
    s, now = ctx.bot_data["store"], dt.datetime.now(A.TASHKENT)
    live = json.loads(s.get("poll_live") or "{}")
    if live and now - dt.datetime.fromisoformat(live["at"]) >= dt.timedelta(days=POLL_OPEN):
        await close_poll(ctx.bot, s)
    if (not s.get("channel") or not polls_on(s) or now.weekday() != 6 or not POLL_TIME <= now.time() < dt.time(22) or s.get("poll_day") == str(now.date())
            or time.time() - float(s.get("poll_try", "0")) < 1800):
        return
    if s.get("poll_live") and now - dt.datetime.fromisoformat(live["at"]) < dt.timedelta(days=3):       # yaqinda qo'lda chiqarilgan, ovoz yig'ib tursin
        return
    kind = next_kind(s)
    if not Q.auto(s):
        await A.tell(ctx.bot, s, poll_preview(s, kind), kb=lambda lang: Kb([[Btn(tr("✅ Kanalga chiqarish", lang), callback_data=f"m:sorov:{kind}:{s.get(f'{kind}_n', '0')}")]]))
        s.set("poll_day", now.date())
        return
    s.set("poll_try", time.time())
    why = await post_poll(ctx.bot, s, kind)
    if why and s.get("chan_fail") != str(now.date()):
        s.set("chan_fail", now.date())
        await A.tell(ctx.bot, s, f"Kanalga chiqmadi: {why}. Tuzatish: /kanal")


def poll_preview(s: Store, kind: str) -> str:
    ask, options, right, _ = poll_item(s, kind)
    return "\n".join([("🧠 <b>Navbatdagi viktorina</b>" if kind == QUIZ else "🗳 <b>Navbatdagi so'rovnoma</b>"), f"<b>{esc(ask)}</b>", *(f"{'✅' if i == right else '▫️'} {esc(o)}" for i, o in enumerate(options))])


async def sorov(update: Update, ctx: A.Ctx) -> None:
    """Navbatdagi savol, oxirgi natijalar va tugmalar."""
    if A.guest():
        return
    s = A.store(ctx)
    if not s.get("channel"):
        await A.ask_channel(update, A.store(ctx), "📢 <b>Kanal ulanmagan</b>")
        return
    past = json.loads(s.get("polls") or "[]")[-3:]
    await A.say(update, poll_preview(s, next_kind(s)) + "\n\n" + ("Har yakshanba 17:00 da navbat bilan so'rovnoma yoki viktorina chiqadi. 6 kundan keyin yopiladi, natijasi sizga keladi." if polls_on(s) else
                                                                    "Haftalik so'rovnoma o'chirilgan.") + ("\n\n<b>Oxirgi natijalar</b>\n\n" + "\n\n".join(map(poll_result, past[::-1])) if past else ""),
                reply_markup=Kb([[Btn(tr(t), callback_data=f"m:sorov:{k}:{s.get(f'{k}_n', '0')}") for k, t in ((POLL, "🗳 So'rovnoma chiqarish"), (QUIZ, "🧠 Viktorina chiqarish"))], [poll_button(s)]]))


def poll_button(s: Store) -> Btn:
    return Btn(tr("🗳 Haftalik so'rovnoma: o'chirish" if polls_on(s) else "🗳 Haftalik so'rovnoma: yoqish"), callback_data="m:sorsw:")


async def poll_switch(update: Update, ctx: A.Ctx) -> None:
    s = A.store(ctx)
    s.set("chan_poll", int(not polls_on(s)))
    await A.say(update, "🗳 Haftalik so'rovnoma yoqildi: har yakshanba 17:00 da kanalga chiqadi." if polls_on(s) else "🗳 Haftalik so'rovnoma o'chirildi.")


async def poll_order(update: Update, ctx: A.Ctx, x: str) -> None:
    """Egasi buyurdi. x: turi, yoki tugmadagi "turi:navbat raqami", eski tugma bosilsa, ikkinchi savol chiqib ketmaydi."""
    s = A.store(ctx)
    kind, _, n = x.partition(":")
    if not s.get("channel"):
        await A.ask_channel(update, A.store(ctx), "📢 <b>Kanal ulanmagan</b>")
        return
    if kind not in (POLL, QUIZ) or n and n != s.get(f"{kind}_n", "0") or ctx.bot_data.get("polling"):
        await A.say(update, "Bu savol allaqachon chiqqan. Navbatdagisi: /sorov")
        return
    if not n and s.get("poll_day") == str(dt.datetime.now(A.TASHKENT).date()):
        await A.say(update, "Bugun kanalga so'rovnoma chiqqan. Yana chiqaraymi? Avvalgisi yopiladi.", reply_markup=Kb([[Btn(tr("✅ Kanalga chiqarish"), callback_data=f"m:sorov:{kind}:{s.get(f'{kind}_n', '0')}")]]))
        return
    ctx.bot_data["polling"] = True
    try:
        why = await post_poll(ctx.bot, s, kind)
    finally:
        ctx.bot_data["polling"] = False
    await A.say(update, f"❌ Post kanalga chiqmadi: {why}. Tuzatish: /kanal" if why else "✅ Viktorina kanalga chiqdi." if kind == QUIZ else "✅ So'rovnoma kanalga chiqdi.")


# ---------- 5. maqsad hisoblagichi ----------
RATES, INFLATION = (0.0, 0.05, 0.08), 0.03       # misol sur'atlar: bashorat emas
NUM = r"(\d{1,3}(?:[ .,]\d{3})+(?!\d)|\d+(?:[.,]\d+)?)(?!\d)\s*((?:ming|tisyach|thousand|mln|million|mlrd|milliard|billion)[a-z]*|[km](?![a-z]))?"
UNIT = (("milliard", 1e9), ("mlrd", 1e9), ("billion", 1e9), ("mln", 1e6), ("million", 1e6), ("ming", 1e3), ("tis", 1e3), ("thousand", 1e3), ("k", 1e3), ("m", 1e6))
YEARS, MONTHS = re.compile(r"(\d+(?:[.,]\d+)?)[ -]*(?:yil|let\b|god|year)\w*"), re.compile(r"(\d+)[ -]*(?:oy(?!ig)|mes|month)\w*")
PERCENT = re.compile(r"(\d+(?:[.,]\d+)?)\s*(?:%|foiz|pro[ts]+ent|percent)\w*")
HAVE = re.compile(rf"(?:\bhozir|\bboshlan|\bstart|\bnachal|\buje)[^\d]{{0,20}}?{NUM}|{NUM}\s*(?:\$|dollar\w*|som\w*)?\s*(?:im|pulim)?\s*bor\b")
GOAL = re.compile(r"\b(?:yig(?!irma)|jamg|topla|maqsad|nakop|sobra|skop|save|accumulate)|(?:oyiga|har oy).*(?:qancha|necha)|(?:qancha|necha).*(?:oyiga|har oy)")
EACH = re.compile(r"(?:oyiga|har oy|v mesyats|monthly)\s*\$?\d|\d\s*(?:\$|dollar\w*|som\w*)?\s*(?:dan)?\s*(?:har oy|oyiga|v mesyats|a month|per month)(?!\s*(?:\w+\s+)?(?:qancha|necha))")     # oylik summa aytilgan: bu boshqa savol
GOAL_HELP = "🎯 <b>Maqsad hisoblagichi</b>\n\nQancha va necha yilda yig'moqchisiz? Masalan: <code>50000 10</code> yoki \"10 yilda 50 000$, hozir 5000 bor\"."


def money(num: str, unit: str | None) -> float:
    x = float(re.sub(r"[ .,]", "", num)) if re.fullmatch(r"\d{1,3}(?:[ .,]\d{3})+", num) else float(num.replace(",", "."))
    return x * next((k for u, k in UNIT if (unit or "").startswith(u)), 1.0)


def parse_goal(text: str, loose: bool = False) -> tuple[float, int, float, float | None, bool] | None:
    """(maqsad, oylar, boshlang'ich pul, yillik foiz, so'mdami). loose: /maqsad dan keyin faqat raqamlar bo'lishi mumkin."""
    q = tugma.norm(text)
    if EACH.search(q) or not loose and not GOAL.search(q):
        return None
    pct = PERCENT.search(q)
    q = PERCENT.sub(" ; ", q)
    y, m = YEARS.search(q), MONTHS.search(q)
    q = MONTHS.sub(" ; ", YEARS.sub(" ; ", q))
    h, start = HAVE.search(q), 0.0
    if h:
        start = money(h[1] or h[3], h[2] if h[1] else h[4])
        q = q[:h.start()] + " ; " + q[h.end():]
    rest = [money(*x) for x in re.findall(NUM, q)]
    if h and not rest:
        rest, start = [start], 0.0
    months = round(float(y[1].replace(",", ".")) * 12) if y else 0
    months += int(m[1]) if m else 0
    if loose and not months and len(rest) > 1:
        months = round(rest.pop(1) * 12)
    if loose and len(rest) > 1 and not h:
        start = rest[1]
    if not rest or not (10 if loose else 100) <= rest[0] <= 1e13 or not 1 <= months <= 720:
        return None
    rate = float(pct[1].replace(",", ".")) / 100 if pct else None
    if rate is not None and rate > 0.5:
        return None
    return rest[0], months, start, rate, bool(re.search(r"\b(?:som|sum|uzs)", tugma.norm(text)))


def monthly(goal: float, months: int, start: float, year: float) -> float:
    """Har oy oxirida qo'yiladigan bir xil summa."""
    i = (1 + year) ** (1 / 12) - 1
    k = (1 + i) ** months
    return max(0.0, (goal - start * k) * i / (k - 1) if i else (goal - start) / months)


def goal_text(goal: float, months: int, start: float, rate: float | None, som: bool) -> str:
    show = lambda x: f"{math.ceil(x - 1e-6):,} so'm".replace(",", " ") if som else f"${math.ceil(x - 1e-6):,}"  # noqa: E731
    span = " ".join([f"{months // 12} yil"] * (months >= 12) + [f"{months % 12} oy"] * (months % 12 > 0))
    L = [f"🎯 <b>Maqsad: {show(goal)}</b>", f"Muddat: {span}", f"Hozir bor: {show(start)}", "", "<b>Oyiga qancha qo'yish kerak</b>"]
    if start >= goal:
        return "\n".join([*L[:3], "", "Pulingiz maqsadga yetarli ekan."])
    for r in sorted({0.0, rate}) if rate is not None else RATES:
        x = monthly(goal, months, start, r)
        name = f"Yiliga {r * 100:g}% o'ssa" if r else "O'sishsiz, faqat yig'ib borsangiz"
        L.append(f"▫️ {name}: <b>{show(x)}</b>")
    L += ["", "Foizlar misol, va'da emas: bozor ayrim yillari tushadi, zarar ham bo'lishi mumkin. Rejani o'sishsiz raqamga yaqin tutsangiz, ishonchliroq."]
    if rate is not None and rate > 0.12:
        L.append(f"⚠️ {rate * 100:g}% juda umidli: yillar davomida bunday o'sishga tayanib reja tuzmang.")
    if months < 36:
        L.append("⚠️ Muddat 3 yildan qisqa: aksiya shu vaqt ichida tushib, tiklanishga ulgurmasligi mumkin.")
    if som:
        L.append("So'mda narxlar oshishini ham hisobga oling: maqsad summasini vaqti-vaqti bilan yangilang.")
    elif months >= 36:
        L.append(f"Narxlar yiliga {INFLATION:.0%} oshsa, {show(goal)} o'sha paytda bugungi {show(goal / (1 + INFLATION) ** (months / 12))} ga teng bo'ladi.")
    return "\n".join([*L, "", "<i>Bu hisob-kitob, moliyaviy maslahat emas.</i>"])


async def goal_say(update: Update, goal: float, months: int, start: float, rate: float | None, som: bool) -> None:
    tail = f"{start:.0f}:{'' if rate is None else f'{rate:g}'}:{int(som)}"
    await A.say(update, goal_text(goal, months, start, rate, som), reply_markup=Kb([[Btn(tr(f"{y} yil"), callback_data=f"m:maqsad:{goal:.0f}:{y * 12}:{tail}") for y in (3, 5, 10, 15, 20) if y * 12 != months]]))


async def goal_press(update: Update, ctx: A.Ctx, x: str) -> None:
    if not x:
        ctx.args = []
        await maqsad(update, ctx)
        return
    goal, months, start, rate, som = x.split(":")
    await goal_say(update, float(goal), int(months), float(start), float(rate) if rate else None, som == "1")


async def maqsad(update: Update, ctx: A.Ctx) -> None:
    got = parse_goal(" ".join(ctx.args), loose=True) if ctx.args else None
    if got:
        await goal_say(update, *got)
        return
    tugma.expect(ctx, "maqsad")
    await A.say(update, GOAL_HELP)
