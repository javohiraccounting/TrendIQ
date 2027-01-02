"""25-versiya: chatdagi hamma bo'lim ilovaning ichida.

Ikki xil bo'lim bor. Signallar, xabarlar, taqvim va sozlamalar ilovaning o'z sahifalari, ularga shu yerdan ma'lumot beriladi.
Qolganlari (darslik, reja, taklif, kripto, taymfreymlar, solishtirish va boshqalar) chatdagi funksiyaning o'zi bilan ishlaydi: `run` unga
chat o'rniga Screen beradi, javobi esa ilova oynasida ko'rinadi. Shuning uchun chat va ilova hech qachon har xil natija bermaydi.
"""
from __future__ import annotations

import base64
import datetime as dt
import json
import re
from contextvars import ContextVar
from html import escape as esc
from html.parser import HTMLParser
from types import SimpleNamespace as NS

from telegram import Bot, InlineKeyboardMarkup, ReplyKeyboardMarkup, User

from . import app as A, darak, data, miniapp as M, news, proboy, scan, sevimli
from .storage import Store
from .til import LANG, tr

ME: ContextVar[dict] = ContextVar("men", default={})        # Telegram imzolagan foydalanuvchi: ismi taklif va xato xabari uchun
READ = ("signal", "tahlil", "texnik", "solishtir", "kripto", "hisobot", "opsion")      # argumenti bilan bosilganda darhol ishlaydi, qolganlari avval yozish joyiga tushadi
IN_CHAT = "📩 Davomi bot bilan chatda: u yerga xabar yuborildi."


# ---------- Telegram matni -> xavfsiz HTML ----------
class Clean(HTMLParser):
    """Faqat Telegram teglari qoladi. Buyruqlar bosiladigan bo'ladi."""
    TAGS = {"b": "b", "strong": "b", "i": "i", "em": "i", "u": "u", "s": "s", "code": "code", "pre": "pre", "blockquote": "blockquote"}

    def __init__(self, names: tuple[str, ...]) -> None:
        super().__init__(convert_charrefs=True)
        self.out, self.open = [], []
        self.cmd = re.compile(rf"(?<![\w/:.])/({'|'.join(sorted(names, key=len, reverse=True))})(?!\w)((?: +(?:[A-Z0-9$][A-Z0-9.$-]*(?::\d\d)?(?![\w'%])|avto|tasdiq|ochir|yoq|kapital))*)")

    def handle_starttag(self, tag: str, attrs: list) -> None:
        href = dict(attrs).get("href") or ""
        if tag == "a" and re.match(r"https?://", href):
            self.out.append(f'<a href="{esc(href)}" data-url>')
        elif tag in self.TAGS:
            self.out.append(f"<{self.TAGS[tag]}>")
        else:
            return
        self.open.append(self.TAGS.get(tag, "a"))

    def handle_endtag(self, tag: str) -> None:
        tag = self.TAGS.get(tag, tag)
        if tag in self.open:
            while True:
                last = self.open.pop()
                self.out.append(f"</{last}>")
                if last == tag:
                    break

    def handle_data(self, text: str) -> None:
        self.out.append(esc(text) if "a" in self.open else self.link(text))

    def link(self, text: str) -> str:
        out, last = [], 0
        for m in self.cmd.finditer(text):
            whole, args = m[0].rstrip(".-"), m[2].strip()
            out += [esc(text[last:m.start()]), f'<button type="button" class="cmd" data-{"run" if not args or m[1] in READ else "fill"}="{esc(whole)}">{esc(whole)}</button>']
            last = m.start() + len(whole)
        return "".join(out) + esc(text[last:])


def to_html(text: str, names: tuple[str, ...]) -> str:
    p = Clean(names)
    p.feed(text)
    p.close()
    return "".join(p.out) + "".join(f"</{t}>" for t in reversed(p.open))


# ---------- chat o'rnidagi oyna ----------
class Screen:
    """Chat funksiyalari yuborgan narsani yig'adi. Fayl, kanal qoralamasi va faqat Telegramda ishlaydigan tugmalar haqiqiy chatga ketadi."""

    def __init__(self, bot: Bot, uid: str) -> None:
        self.real, self.uid, self.out, self.edit = bot, uid, [], False

    def add(self, text: str = "", png: object = None, kb: object = None) -> NS:
        x = {"text": text or "", "kb": [[{"t": b.text, **({"u": b.url} if b.url else {"d": b.callback_data})} for b in row if b.url or b.callback_data] for row in kb.inline_keyboard] if isinstance(kb, InlineKeyboardMarkup) else []}
        if png is not None:
            blob = png if isinstance(png, bytes) else png.read()
            x["img"] = f"data:image/{'jpeg' if blob[:2] == b'\xff\xd8' else 'png'};base64,{base64.b64encode(blob).decode()}"
        self.out.append(x)
        return NS(message_id=0, chat_id=int(self.uid))

    def note(self) -> None:
        if not any(x["text"] == tr(IN_CHAT) for x in self.out):
            self.add(tr(IN_CHAT))


def only_chat(kb: object) -> bool:
    """Kanal tanlash tugmasi va kanal qoralamasi (u chatdagi xabardan nusxa olib chiqariladi)."""
    if isinstance(kb, ReplyKeyboardMarkup):
        return any(getattr(b, "request_chat", None) for row in kb.keyboard for b in row)
    return isinstance(kb, InlineKeyboardMarkup) and any((b.callback_data or "").startswith("p:") for row in kb.inline_keyboard for b in row)


class Mirror:
    """Haqiqiy bot, faqat shu odamga yuborilgani oynaga tushadi."""

    def __init__(self, scr: Screen) -> None:
        self.scr = scr

    def __getattr__(self, name: str) -> object:
        return getattr(self.scr.real, name)

    def here(self, chat: object) -> bool:
        return str(chat) == self.scr.uid

    async def send_message(self, chat_id: object, text: str, reply_markup: object = None, **kw: object) -> object:
        if not self.here(chat_id):
            return await self.scr.real.send_message(chat_id, text, reply_markup=reply_markup, **kw)
        if only_chat(reply_markup):
            sent = await self.scr.real.send_message(chat_id, text, reply_markup=reply_markup, **kw)
            self.scr.note()
            return sent
        return self.scr.add(text, kb=reply_markup)

    async def send_photo(self, chat_id: object, photo: object, caption: str | None = None, reply_markup: object = None, **kw: object) -> object:
        if not self.here(chat_id) or only_chat(reply_markup):
            sent = await self.scr.real.send_photo(chat_id, photo, caption=caption, reply_markup=reply_markup, **kw)
            if self.here(chat_id):
                self.scr.note()
            return sent
        return self.scr.add(caption or "", photo, reply_markup)

    async def send_document(self, chat_id: object, *a: object, **kw: object) -> object:
        sent = await self.scr.real.send_document(chat_id, *a, **kw)
        if self.here(chat_id):
            self.scr.note()
        return sent

    async def send_media_group(self, chat_id: object, *a: object, **kw: object) -> object:
        sent = await self.scr.real.send_media_group(chat_id, *a, **kw)
        if self.here(chat_id):
            self.scr.note()
        return sent

    async def send_chat_action(self, *a: object, **kw: object) -> None: ...

    async def edit_message_reply_markup(self, chat_id: object = None, message_id: object = None, **kw: object) -> object:
        return None if self.here(chat_id) and not message_id else await self.scr.real.edit_message_reply_markup(chat_id, message_id, **kw)


class Words:
    """Xabar (telegram.Message) o'rnida: funksiyalar ishlatadigan qismlarigina bor."""
    reply_to_message = reply_markup = photo = caption = document = forward_origin = None
    message_id = 0

    def __init__(self, bot: Mirror, chat: NS, text: str) -> None:
        self.bot, self.chat, self.chat_id, self.text = bot, chat, chat.id, text

    async def reply_text(self, text: str, reply_markup: object = None, **kw: object) -> object:
        return await self.bot.send_message(self.chat_id, text, reply_markup=reply_markup, **kw)

    async def reply_photo(self, photo: object, caption: str | None = None, reply_markup: object = None, **kw: object) -> object:
        return await self.bot.send_photo(self.chat_id, photo, caption=caption, reply_markup=reply_markup, **kw)

    async def reply_document(self, *a: object, **kw: object) -> object:
        return await self.bot.send_document(self.chat_id, *a, **kw)

    async def delete(self) -> None: ...


class Press:
    """Bosilgan tugma (CallbackQuery) o'rnida."""

    def __init__(self, scr: Screen, message: Words, what: str) -> None:
        self.scr, self.message, self.data = scr, message, what

    async def answer(self, *a: object, **kw: object) -> None: ...

    async def edit_message_reply_markup(self, *a: object, **kw: object) -> None: ...

    async def edit_message_text(self, text: str, reply_markup: object = None, **kw: object) -> None:
        self.scr.add(text, kb=reply_markup)


async def run(bot: Bot, bd: dict, uid: str, q: dict) -> dict:
    """q: {text} yozilgan buyruq yoki gap, {press} chat tugmasi. Javob: {out: [{html, img, kb}], wait: javob kutilyapti}."""
    text, what = str(q.get("text") or "").strip()[:2000], str(q.get("press") or "")[:64]
    if not (text or what):
        raise ValueError
    scr = Screen(bot, uid)
    mirror, chat, me = Mirror(scr), NS(id=int(uid), type="private"), ME.get()
    m = Words(mirror, chat, text)
    up = NS(message=None if what else m, effective_message=m, callback_query=Press(scr, m, what) if what else None, effective_chat=chat, channel_post=None,
            effective_user=User(int(uid), str(me.get("first_name") or "-")[:64], False, last_name=me.get("last_name"), username=me.get("username")))
    ctx = NS(bot=mirror, bot_data=bd, user_data=bd.setdefault("app_wait", {}).setdefault(uid, {}), args=[])
    name = text[1:].split()[0].split("@")[0].lower() if re.match(r"/\w", text) else ""
    if A.guest():
        if not A.permitted(up):
            raise M.ApiError(403, "Bu bo'lim faqat bot egasiga ochiq.")
        A.qulaylik.visit(bd["store"], uid, A.qulaylik.part_of(up, ctx) or "ilova")
    if name == "skaner" and not A.guest() or what.startswith("m:skan"):       # natijasi hamma akkauntning chatiga ketadi, oyna esa kutib turmaydi
        await M.rescan(bot, bd, uid, {})
        scr.add(tr("🔄 Tekshirish boshlandi, odatda 1-3 daqiqa ketadi. Natijasi Signallar bo'limida va chatda chiqadi."))
    elif what:
        await A.on_button(up, ctx)
    elif name:
        fn = A.handlers().get(name)
        if not fn or name == "start":
            raise M.ApiError(422, "Bunday buyruq yo'q. Hammasi: /yordam")
        ctx.user_data.pop("wait", None)
        ctx.args = text.split()[1:]
        try:
            await fn(up, ctx)
        except (IndexError, ValueError) as e:
            if isinstance(e, data.DataError):
                raise
            scr.add(tr("Buyruq to'liq emas. Misollar: /yordam"))
    else:
        await A.plain(up, ctx)
    names = tuple(c for c, _ in A.COMMANDS if not A.guest() or c in A.GUEST_COMMANDS)
    return {"out": [{"html": to_html(x.pop("text"), names), **x} for x in scr.out], "wait": bool(ctx.user_data.get("wait")), "lang": A.lang_of(A.view(bd), uid)}


# ---------- signallar, xabarlar, taqvim ----------
async def signals(bot: Bot, bd: dict, uid: str, q: dict) -> dict:
    s, least = A.view(bd), int(bd["store"].get("least", str(scan.LEAST)))
    return darak.signals(s, 200, least) | {"pb": proboy.view(s), "least": least, "busy": bd["scan_lock"].locked(), "at": json.loads(s.get("web_rows", "{}")).get("at")}


async def events(bot: Bot, bd: dict, uid: str, q: dict) -> dict:
    """Bot yuborgan ogohlantirishlar. Mehmonga boshqalar kuzatayotgan aksiyalar ko'rinmaydi."""
    s = A.view(bd)
    return {"items": darak.recent(s, LANG.get(), sevimli.own(s) if A.guest() else None, 60)}


async def cal(bot: Bot, bd: dict, uid: str, q: dict) -> dict:
    """Taqvimning qolgan qismi: keyingi Fed qarori, birja yopiq kunlar va kuzatuvdagi hisobotlar, 14 kun."""
    s, day = A.view(bd), dt.datetime.now(A.TASHKENT).date()
    days = [day + dt.timedelta(days=i) for i in range(15)]
    return {"fomc": str(next((d for d in news.FOMC if d >= day), "")), "shut": [str(d) for d in days if d.weekday() < 5 and not scan.trading_day(d)],
            "reports": sevimli.reports(s, s.watchlist(), day, days[-1])[:60]}


async def pos_levels(bot: Bot, bd: dict, uid: str, q: dict) -> dict:
    """Ochiq pozitsiyaning stop va TP darajasi. IBKR'dan kelganiga ham qo'yiladi: bu faqat botdagi ogohlantirish."""
    s, t = A.view(bd), data.norm(str(q["t"]))
    stop, tp = (A.number(str(q[k])) if str(q.get(k) or "").strip() else None for k in ("stop", "tp"))
    mine = [r for r in s.positions() if r["ticker"] == t]
    if not mine:
        raise ValueError(t)
    if any(r["qty"] < 0 for r in mine):
        raise M.ApiError(422, f"{t} short pozitsiya, bot uning stop darajasini kuzatmaydi.")
    if stop and tp and tp <= stop:
        raise M.ApiError(422, "Stop TP dan past bo'lishi kerak.")
    s.run("UPDATE positions SET stop=?, tp=? WHERE ticker=?", stop, tp, t)
    return {}


# ---------- sozlamalar ----------
ALERTS = (("al_sig", "Signallar: KIRISH va KUTISH", "Birja kunlari 18:00 dan keyin, narx zonaga tushganda darhol"),
          ("al_news", "Muhim yangiliklar", "Bozorga katta ta'sir qiladiganlari, kuniga ko'pi bilan 8 ta"),
          ("al_earn", "Kompaniya hisobotlari", "Natijasi chiqqanda: EPS kutilganidan yaxshimi yoki yomon"),
          ("al_sec", "SEC, Fed va boshqa qarorlar", "Fed, SEC, Oq uy qarorlari va aksiyalaringizning SEC hujjatlari"),
          ("fav_note", "Hisobotdan bir kun oldin eslatish", "Sevimli va portfeldagi aksiyalar, 17:00 da"),
          ("div_note", "Dividend eslatmasi", "Ex-kundan 1-3 kun oldin"))
OWN = (("daily", "Kunlik skaner", "Birja kunlari 18:00 da o'zi ishlaydi"), ("news", "Ertalabki xabarnoma", "Bozor, asosiy yangiliklar va bugungi taqvim"),
       ("review", "Haftalik va oylik xulosa", "Portfel va bitimlar natijasi"))
CHANNEL = (("auto", "Kanalga o'zi chiqsin", "O'chirilsa, har postni siz tasdiqlaysiz"), ("chan_signals", "Signallar kanalga chiqsin", "Faqat dastlab mos aksiyalar"),
           ("chan_tip", "Kunlik bilim posti", "Har kuni 13:00 da"), ("chan_poll", "So'rovnoma va viktorina", "Har yakshanba 17:00 da"))
BOSS = (("insta", "Instagram uchun rasm", "Har kanal postidan keyin chatga keladi"), ("open", "Bot hammaga ochiq", "Mehmon faqat o'z ma'lumotini ko'radi"),
        ("guest_push", "Mehmonlarga ham xabar yuborilsin", "Signal, yangilik va hisobotlar, har biri o'zi o'chira oladi"), ("backup", "Haftalik zaxira nusxa", "Yakshanba 10:00 da chatga fayl bo'lib keladi"))


def groups(s: Store, uid: str) -> list[tuple[str, tuple]]:
    """Shu odamga ruxsat berilgan sozlamalar."""
    if A.guest():
        return [("Xabarlar", ALERTS)]
    return [("Xabarlar", (*ALERTS, *OWN)), *([("Kanal", CHANNEL)] if s.get("channel") else []), *([("Bot", BOSS)] if uid == s.get("owner") else [])]


async def prefs(bot: Bot, bd: dict, uid: str, q: dict) -> dict:
    """q bo'sh bo'lsa, o'qiydi. {k, on} tugma, {least} yoki {time} qiymat."""
    s = A.view(bd)
    rows = groups(s, uid)
    if q.get("k"):
        if q["k"] not in {k for _, g in rows for k, _, _ in g}:
            raise M.ApiError(403, "Bu bo'lim faqat bot egasiga ochiq.")
        s.set(q["k"], int(bool(q["on"])))
    if not A.guest():
        if "least" in q:
            if not 1 <= int(q["least"]) <= 7:
                raise ValueError
            s.set("least", int(q["least"]))
        if "time" in q:
            s.set("news_time", f"{dt.datetime.strptime(str(q['time']), '%H:%M'):%H:%M}")
    return {"groups": [[tr(name), [[k, tr(label), tr(about), s.get(k, "1") == "1"] for k, label, about in g]] for name, g in rows], "guest": bool(A.guest()), "owner": uid == bd["store"].get("owner"),
            "least": int(s.get("least", str(scan.LEAST))), "time": s.get("news_time", "08:30"), "channel": "" if A.guest() else s.get("channel_name")}


API = {f.__name__: f for f in (run, signals, events, cal, pos_levels, prefs)}
