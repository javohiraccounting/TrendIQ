"""Kanal uchun kunlik bilim, ochiq natijalar sahifasi, halollik o'zgarishi haqida xabar, ikki aksiyani solishtirish va darsdan keyingi test."""
from __future__ import annotations

import asyncio
import datetime as dt
import re
import time
from html import escape as esc

from telegram import Bot, InlineKeyboardButton as Btn, InlineKeyboardMarkup as Kb, Update
from telegram.constants import ChatAction, ParseMode
from telegram.error import BadRequest, TelegramError

from . import app as A, bilim, darslik, gates, halal, miniapp, news, qoshimcha as Q, report, scan, tugma
from .calc import cagr, div, ratio_series, roic
from .model import Company, Num
from .report import HALAL, HICON, usd
from .storage import Guest, Store
from .til import LANG, tr

TIP_TIME = dt.time(13)          # yangilik 08:30 da, signal kechqurun: bilim posti kun o'rtasida
QUIET = 14                      # halollik holati chegarada tebransa, shuncha kun ichida faqat yomonlashgani aytiladi
PASS = 4                        # testdan o'tish: 5 tadan kamida 4 ta


# ---------- havolalar ----------
CHART = "g_"            # havoladagi belgi: ?start=g_TEVA aksiyaning grafigi va signalini ochadi


def bot_link(s: Store, what: str) -> str:
    """Botning bo'limiga havola. Bot begonalarga yopiq bo'lsa, bo'sh."""
    return f"https://t.me/{s.get('bot_name')}?start={what}" if s.get("bot_name") and s.get("open", "1") == "1" else ""


def page_link(s: Store) -> str:
    """Natijalar sahifasi: internet manzili bo'lsa sayt, bo'lmasa botning o'zi."""
    return miniapp.url(s) + "natija" if miniapp.url(s) else bot_link(s, "natija")


def linked(s: Store, text: str) -> str:
    """Kanal posti oxiriga natijalar havolasi. Rasm ostiga sig'may qolsa, qo'shilmaydi."""
    link = page_link(s)
    out = text.replace(news.FOOT, f'📊 <a href="{link}">Barcha signallar natijasi</a>\n{news.FOOT}') if link else text
    return out if news.plain_len(out) <= news.CAPTION or news.plain_len(text) > news.CAPTION else text


async def know_channel(bot: Bot, s: Store) -> None:
    """Kanalning ochiq nomi: natijalar sahifasida har signalning asl postiga havola beriladi."""
    if s.get("channel"):
        try:
            s.set("channel_user", (await bot.get_chat(s.get("channel"))).username or "")
        except TelegramError as e:
            A.log.warning("kanal nomi: %s", e)


# ---------- 1. kunlik bilim ----------
def tips_on(s: Store) -> bool:
    return s.get("chan_tip", "1") == "1"


def tip_text(s: Store) -> str:
    title, body = bilim.POSTS[int(s.get("tip_n", "0")) % len(bilim.POSTS)]
    link = bot_link(s, "dars")
    return f"💡 <b>Kunlik bilim: {esc(title)}</b>\n\n{esc(body)}\n\n" + (f'📚 <a href="{link}">Bepul darslar va testlar</a>\n' if link else "") + news.FOOT


async def tip_now(bot: Bot, s: Store, force: bool = False) -> bool:
    """Navbatdagi bilim postini chiqaradi. Chiqmasa, navbat siljimaydi."""
    if not await Q.to_channel(bot, s, tip_text(s), force=force):
        return False
    s.set("tip_n", int(s.get("tip_n", "0")) + 1)
    s.set("tip_day", dt.datetime.now(A.TASHKENT).date())
    return True


async def tip_job(ctx: A.Ctx) -> None:
    """Har kuni 13:00 dan keyin bitta. Tasdiqli rejimda egasiga qoralama boradi."""
    s, now = A.store(ctx), dt.datetime.now(A.TASHKENT)
    if (not s.get("channel") or not tips_on(s) or s.get("tip_day") == str(now.date()) or not TIP_TIME <= now.time() < dt.time(22)
            or time.time() - float(s.get("tip_try", "0")) < 1800):
        return
    s.set("tip_try", time.time())
    if Q.auto(s):
        await tip_now(ctx.bot, s)
        return
    await A.offer(ctx.bot, s, s.get("owner"), tip_text(s))
    s.set("tip_n", int(s.get("tip_n", "0")) + 1)
    s.set("tip_day", now.date())


async def tip_order(update: Update, ctx: A.Ctx) -> None:
    """Egasi "kanalga bilim tashla" dedi."""
    s = A.store(ctx)
    if not s.get("channel"):
        await A.ask_channel(update, A.store(ctx), "📢 <b>Kanal ulanmagan</b>")
    elif await tip_now(ctx.bot, s, force=True):
        await A.say(update, "✅ Kunlik bilim posti kanalga chiqdi.")
    else:
        await A.say(update, f"❌ Post kanalga chiqmadi: {s.get('chan_err').partition(': ')[2]}. Tuzatish: /kanal")


async def tip_switch(update: Update, ctx: A.Ctx) -> None:
    s = A.store(ctx)
    s.set("chan_tip", int(not tips_on(s)))
    await A.say(update, "💡 Kunlik bilim yoqildi: har kuni 13:00 da kanalga bitta qisqa post chiqadi." if tips_on(s) else "💡 Kunlik bilim o'chirildi.",
                reply_markup=A.channel_buttons(s))


# ---------- 2. ochiq natijalar ----------
def results(s: Store) -> list[dict]:
    """Kanalga chiqqan hamma signal, eskisi oldin. s: umumiy baza. Pozitsiya va summalar bu yerda yo'q."""
    return [dict(r) | {"n": i} for i, r in enumerate(s.run("SELECT * FROM posted WHERE chan=? ORDER BY id", s.get("channel")), 1)] if s.get("channel") else []


def result_line(r: dict, user: str) -> str:
    name = f"#{r['n']} {r['ticker']}"
    name = f'<a href="https://t.me/{user}/{r["msg"]}">{name}</a>' if user else f"<b>{name}</b>"
    day = f"{r['at'][8:10]}.{r['at'][5:7]}"
    if not r["state"]:
        return f"⏳ {name} · {day} · kirish {usd(r['price'])}, stop {usd(r['stop'])}, TP1 {usd(r['tp1'])}"
    return f"{'🟢' if r['r'] > 0 else '🔴'} {name} · {day} · {usd(r['price'])} → {usd(r['exit'])} ({r['exit'] / r['price'] - 1:+.1%}, {r['r']:+.2f}R)"


async def natija(update: Update, ctx: A.Ctx) -> None:
    """Hamma signal, foydasi ham, zarari ham. Mehmonga ham ochiq."""
    s = ctx.bot_data["store"]
    rows, user = results(s), s.get("channel_user")
    link = miniapp.url(s)
    kb = Kb([[Btn(tr("🌐 To'liq sahifa"), url=link + "natija")]]) if link else None
    if not rows:
        await A.say(update, "📊 <b>Kanal signallari natijasi</b>\n\nHali signal chiqmagan. Birinchisi chiqqach, foydasi ham, zarari ham shu yerda ko'rinadi.", reply_markup=kb)
        return
    done, live = [r for r in rows if r["state"]], [r for r in rows if not r["state"]]
    L = ["📊 <b>Kanal signallari natijasi</b>", f"{rows[0]['at'][8:10]}.{rows[0]['at'][5:7]}.{rows[0]['at'][:4]} dan beri, jami {len(rows)} ta signal", "", *Q.tally(done)]
    if live:
        L += ["", f"<b>Ochiq signallar: {len(live)}</b>", *(result_line(r, user) for r in live[-15:])]
    if done:
        L += ["", "<b>Oxirgi yakunlar</b>", *(result_line(r, user) for r in done[:-16:-1])]
    await A.say(update, "\n".join([*L, "", "1R: kirishdan stopgacha bo'lgan masofa, ya'ni bitta signaldagi rejali xavf. Komissiya va soliq hisobga olinmagan. O'tgan natija kelajakni kafolatlamaydi."]),
                reply_markup=kb)


CSS = """:root{color-scheme:light dark;--bg:#f9f9f7;--card:#fcfcfb;--ink:#0b0b0b;--dim:#52514e;--line:#e1e0d9;--blue:#2a78d6;--up:#006300;--down:#b3261e}
@media(prefers-color-scheme:dark){:root{--bg:#0d0d0d;--card:#1a1a19;--ink:#fff;--dim:#c3c2b7;--line:#2c2c2a;--blue:#3987e5;--up:#4fc46a;--down:#ff8a80}}
*{box-sizing:border-box}body{margin:0;background:var(--bg);color:var(--ink);font:16px/1.5 system-ui,sans-serif}main{max-width:860px;margin:0 auto;padding:28px 16px 48px}
h1{font-size:26px;line-height:1.2;margin:0 0 4px}h2{font-size:18px;margin:32px 0 10px}p{margin:0 0 10px;color:var(--dim)}a{color:var(--blue)}
dl{display:grid;grid-template-columns:repeat(auto-fit,minmax(120px,1fr));gap:10px;margin:20px 0}dl div{background:var(--card);border:1px solid var(--line);border-radius:10px;padding:12px}
dt{color:var(--dim);font-size:13px}dd{margin:2px 0 0;font-size:22px;font-weight:650}.wrap{overflow-x:auto;background:var(--card);border:1px solid var(--line);border-radius:10px}
table{border-collapse:collapse;width:100%;font-size:14px;font-variant-numeric:tabular-nums}th,td{padding:9px 12px;text-align:right;white-space:nowrap;border-top:1px solid var(--line)}
thead th{border-top:0;color:var(--dim);font-weight:500}th:nth-child(-n+3),td:nth-child(-n+3){text-align:left}.up{color:var(--up)}.down{color:var(--down)}
svg{display:block;width:100%;max-width:600px;height:auto;background:var(--card);border:1px solid var(--line);border-radius:10px}svg text{fill:var(--dim);font-size:14px}"""
STATE = {"": "Ochiq", "tp": "TP1 ga yetdi", "stop": "Stop ishladi", "vaqt": "Muddati tugadi"}


def curve(done: list[dict]) -> str:
    """Yig'ilgan natija, R: yakunlangan tartibda. 5 tadan kam bo'lsa, chizilmaydi."""
    if len(done) < 5:
        return ""
    ys = [0.0]
    for r in sorted(done, key=lambda r: (r["closed"], r["n"])):
        ys.append(ys[-1] + r["r"])
    lo, hi = min(ys), max(ys)
    x, y = (lambda i: 48 + 416 * i / (len(ys) - 1)), (lambda v: 20 + 160 * (hi - v) / ((hi - lo) or 1))
    marks = "".join(f'<line x1="48" x2="464" y1="{y(v):.1f}" y2="{y(v):.1f}" stroke="var(--line)"/><text x="40" y="{y(v) + 5:.1f}" text-anchor="end">{f"{v:+.1f}" if v else 0}</text>'
                    for v in dict.fromkeys(([0.0] if min(hi, -lo) > (hi - lo) * 0.08 or lo == 0 or hi == 0 else []) + [lo, hi]))
    return (f'<h2>Yig\'ilgan natija, R</h2><svg viewBox="0 0 480 214" role="img" aria-label="Yig\'ilgan natija {ys[-1]:+.2f}R">{marks}'
            f'<polyline fill="none" stroke="var(--blue)" stroke-width="2" stroke-linejoin="round" points="{" ".join(f"{x(i):.1f},{y(v):.1f}" for i, v in enumerate(ys))}"/>'
            f'<circle cx="{x(len(ys) - 1):.1f}" cy="{y(ys[-1]):.1f}" r="4" fill="var(--blue)"/><text x="48" y="204">1-yakun</text><text x="464" y="204" text-anchor="end">{len(done)}-yakun</text></svg>')


def page(s: Store) -> str:
    """Hamma uchun ochiq sahifa: faqat kanalga chiqqan signallar."""
    rows, user = results(s), s.get("channel_user")
    done, name = [r for r in rows if r["state"]], esc(s.get("channel_name") or "TrendIQ")
    total = sum(r["r"] for r in done)
    tiles = [("Jami signal", len(rows)), ("Ochiq", len(rows) - len(done)), ("Foyda bilan", sum(r["r"] > 0 for r in done)), ("Zarar bilan", sum(r["r"] <= 0 for r in done)),
             ("Natija", f"{total:+.2f}R"), ("Bitta signalga", f"{total / len(done):+.2f}R" if done else "-")]
    tone = lambda r: ' class="up"' if (r["r"] or 0) > 0 else ' class="down"' if r["state"] else ""  # noqa: E731
    body = "".join(
        f"<tr><td>{r['n']}</td><td>" + (f'<a href="https://t.me/{esc(user)}/{r["msg"]}">{esc(r["ticker"])}</a>' if user else esc(r["ticker"])) +
        f"</td><td>{STATE[r['state']]}</td>"
        + (f"<td{tone(r)}>{r['exit'] / r['price'] - 1:+.1%}</td><td{tone(r)}>{r['r']:+.2f}R</td>" if r["state"] else "<td>-</td><td>-</td>")
        + f"<td>{r['at'][8:10]}.{r['at'][5:7]}.{r['at'][:4]}</td><td>{usd(r['price'])}</td><td>{usd(r['stop'])}</td><td>{usd(r['tp1'])}</td>"
        + f"<td>{usd(r['exit']) if r['state'] else '-'}</td></tr>"
        for r in reversed(rows))
    table = (f'<h2>Hamma signallar</h2><div class="wrap"><table><thead><tr><th>#</th><th>Aksiya</th><th>Holati</th><th>Foiz</th><th>R</th><th>Chiqqan kuni</th><th>Kirish</th><th>Stop</th><th>TP1</th><th>Chiqish</th>'
             f"</tr></thead><tbody>{body}</tbody></table></div>") if rows else "<p>Hali signal chiqmagan. Birinchisi chiqqach, shu yerda ko'rinadi.</p>"
    return (f'<!doctype html><html lang="uz"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>{name}: signallar natijasi</title>'
            f"<style>{CSS}</style></head><body><main><h1>{name}: signallar natijasi</h1><p>Kanalga chiqqan har bir signal, foydasi ham, zarari ham. Bot o'zi yangilaydi.</p>"
            f"<dl>{''.join(f'<div><dt>{k}</dt><dd>{v}</dd></div>' for k, v in tiles)}</dl>{curve(done)}{table}"
            "<h2>Qanday hisoblanadi</h2><p>Kirish narxi signal chiqqan paytdagi narx. Signal TP1 ga yetganda, stop ishlaganda yoki 60 savdo kunidan keyin yakunlanadi. "
            "Bir shamda stop ham, TP1 ham bo'lsa, stop deb olinadi. 1R: kirishdan stopgacha bo'lgan masofa, ya'ni bitta signaldagi rejali xavf.</p>"
            "<p>Komissiya va soliq hisobga olinmagan. O'tgan natija kelajakni kafolatlamaydi. Bu ma'lumot, moliyaviy maslahat emas.</p></main></body></html>")


# ---------- 3. halollik o'zgarsa ----------
RANK = {halal.OK: 0, halal.CHECK: 1, halal.NO: 2}


def halal_changes(s: Store, firms: list[Company], today: dt.date) -> list[dict]:
    """Holati oldingi aytilganidan o'zgargan aksiyalar. Birinchi marta ko'rilgani va ma'lumoti to'liq kelmagani aytilmaydi."""
    out = []
    for c in firms:
        if c.source == scan.FUND:
            continue
        h = halal.screen(c)
        if any("ma'lumot yo'q" in t for _, t in h["checks"]):
            continue
        old = next(iter(s.run("SELECT * FROM halal WHERE ticker=?", c.ticker)), None)
        if old:
            worse, days = RANK[h["status"]] - RANK[old["status"]], (today - dt.date.fromisoformat(old["day"])).days
            if not worse or worse < 0 and days < QUIET:
                continue
            out.append({"t": c.ticker, "n": c.name, "old": old["status"], "new": h["status"], "why": h["why"], "worse": worse > 0})
        s.run("INSERT OR REPLACE INTO halal VALUES(?,?,?)", c.ticker, h["status"], today.isoformat())
    return out


def halal_text(rows: list[dict], own: set[str], live: set[str] = frozenset()) -> str:
    """own: egasida bor aksiyalar, live: kanalda ochiq signali borlar."""
    bad, good = [x for x in rows if x["worse"]], [x for x in rows if not x["worse"]]
    L = ["☪️ <b>Halollik holati o'zgardi (AAOIFI)</b>"]
    for x in sorted(bad, key=lambda x: (x["t"] not in own, -RANK[x["new"]], x["t"]))[:20]:
        L += ["", f"{HICON[x['new']]} <b>{x['t']}</b> · {esc(x['n'])}" + (" · 💼 sizda bor" if x["t"] in own else ""), f"{HALAL[x['old']]} → {HALAL[x['new']]}", esc(x["why"])]
        if x["t"] in live:
            L.append("📢 Kanalda bu aksiyaning ochiq signali bor.")
    if len(bad) > 20:
        L += ["", f"va yana {len(bad) - 20} ta"]
    if good:
        L += ["", "<b>Yaxshilandi</b>", *(f"{HICON[x['new']]} <b>{x['t']}</b>: {HALAL[x['old']]} → {HALAL[x['new']]}" for x in good[:20])]
    if bad:
        L += ["", "Bu avtomatik saralash, fatvo emas. Sizda bor aksiya bo'yicha qarorni ulamo bilan maslahatlashib qiling."]
    return "\n".join(L)


async def halal_watch(bot: Bot, bd: dict, firms: list[Company]) -> None:
    """Egasiga kuzatuvdagi hammasi, mehmonga faqat o'zining pozitsiya va ro'yxatidagilari."""
    s = bd["store"]
    rows = halal_changes(s, firms, dt.datetime.now(A.TASHKENT).date())
    if not rows:
        return
    live = {r["ticker"] for r in s.run("SELECT ticker FROM posted WHERE state='' AND chan=?", s.get("channel"))} if s.get("channel") else set()
    await A.tell(bot, s, halal_text(rows, {p["ticker"] for p in s.positions()}, live))
    if s.get("open", "1") != "1":
        return
    for uid, g in visitors(bd):
        own = {p["ticker"] for p in g.positions()}
        mine = [x for x in rows if x["t"] in own | {r["ticker"] for r in g.run("SELECT ticker FROM lists")}]
        if mine:
            try:
                await bot.send_message(uid, tr(halal_text(mine, own), A.lang_of(g, uid)), parse_mode=ParseMode.HTML)
            except TelegramError as e:
                A.log.warning("mehmonga xabar bormadi: %s", e)


def visitors(bd: dict) -> list[tuple[str, Guest]]:
    return [(u, bd["guests"].get(u) or Guest(A.guest_file(bd, u), bd["db"])) for u in A.guests(bd) if bd["store"].get(f"ask:{u}") != "denied"]


async def halal_rest(bot: Bot, bd: dict, hist: dict, fresh: list[str], today: dt.date) -> None:
    """Skanerdan keyin: hisoboti hozir yangilanganlar darhol, kuzatuvda yo'q pozitsiyalar ham tekshiriladi."""
    s = bd["store"]
    own = {p["ticker"] for p in s.positions()}
    if s.get("open", "1") == "1":
        own |= {p["ticker"] for _, g in visitors(bd) for p in g.positions()}
    extra = sorted(own - set(s.watchlist()))[:100]
    if extra:
        saved = s.companies()
        await A.refresh(bd, [t for t in extra if t not in saved] + scan.stale(saved, extra, today), today.isoformat())
        hist = hist | await A.prices(bd, extra)
    if fresh or extra:
        done, _ = await asyncio.to_thread(scan.examine, s.companies(), hist, [*fresh, *extra], today)
        await halal_watch(bot, bd, [a.company for a in done])


# ---------- 4. ikki aksiyani solishtirish ----------
VERSUS = re.compile(r"\b(?:solishtir|taqqosla|qiyosla|sravni|sopostav|compar)\w*|\bvs\b")
VERB = re.compile(r"\b(?:solishtir|taqqosla|qiyosla|sravni|compar)\w*|(?:солиштир|таққосла|таккосла|қиёсла|сравни)\w*|\b(?:qilib|ber|bering|please|menga)\b|\b(?:бер|беринг|менга)\b", re.I)
SEP = re.compile(r"\s*[,/&+]\s*|\s+(?:bilan|va|yoki|vs\.?|and|or|with|to|i|ili|s|билан|ва|ёки|и|или|с)\s+", re.I)


async def pair(update: Update, ctx: A.Ctx, text: str) -> list[str] | None:
    """Gapdagi ikki aksiya. None: bir nechta kompaniya mos keldi, tugma bilan so'raldi."""
    parts = [p for p in SEP.split(VERB.sub(" ", text).strip(" ?!.:")) if p.strip()]
    if len(parts) == 1:
        parts = parts[0].split()
    out: list[str] = []
    for p in parts:
        p = re.sub(r"(?:\s+|')(?:ni|ning|ga|ни|нинг)$", "", p.strip(), flags=re.I)
        t = tugma.mentioned(A.store(ctx), p) or (await Q.resolve(update, ctx, p) if len(p) > 1 or p.isupper() else "")
        if not t:
            return None
        t = A.data.norm(t)
        if t not in out:
            out.append(t)
    return out


def short(x: Num) -> str:
    """Katta summa tor ustunga sig'adigan ko'rinishda: "$405 mlrd"."""
    for d, name in ((1e12, "trln"), (1e9, "mlrd"), (1e6, "mln")):
        if x is not None and abs(x) >= d:
            return tr(f"{'-' if x < 0 else ''}${abs(x) / d:.{int(abs(x) < 10 * d)}f} {name}")
    return "-" if x is None else f"${x:,.0f}"


def growth(c: Company, key: str) -> Num:
    return cagr(ratio_series(c.series("net_income"), c.series("shares")) if key == "eps" else c.series(key))


def compare_rows(a: gates.Analysis) -> dict[str, tuple[Num, str]]:
    """Ko'rsatkich -> (solishtiriladigan qiymat, ko'rinishi)."""
    c, m, n, p = a.company, a.mult, lambda x: "-" if x is None else f"{x:.1f}", lambda x: "-" if x is None else f"{x:.0%}"
    eq, fair = c.last("equity"), a.val["fair"]
    de = div(c.last("debt"), eq) if eq and eq > 0 and not c.is_financial else None
    ro = None if c.is_financial else roic(c)
    cap = halal.screen(c)["debt"]
    up = fair / c.price - 1 if fair and c.price else None
    pos = lambda x: x if x is not None and x > 0 else None  # noqa: E731
    fcf = None if c.is_financial else c.last("fcf")
    om = div(c.last("op_income"), c.last("revenue"))
    return {"P/E": (pos(m["pe"]), n(pos(m["pe"]))), "Forward P/E": (pos(m["fpe"]), n(pos(m["fpe"]))), "PEG": (pos(m["peg"]), n(pos(m["peg"]))),
            "P/FCF": (pos(m["pfcf"]), n(pos(m["pfcf"]))), "Model farqi": (up, "-" if up is None else f"{up:+.0%}"),
            "Tushum/yil": (growth(c, "revenue"), p(growth(c, "revenue"))), "EPS/yil": (growth(c, "eps"), p(growth(c, "eps"))),
            "Op. marja": (om, p(om)), "ROIC": (ro, p(ro)), "FCF": (None, short(fcf)),
            "D/E": (de, n(de)), "Qarz/kap.": (cap, p(cap))}


GROUPS = (("Baholash", ("P/E", "Forward P/E", "PEG", "P/FCF", "Model farqi")), ("O'sish", ("Tushum/yil", "EPS/yil")), ("Sifat", ("Op. marja", "ROIC", "FCF")), ("Qarz", ("D/E", "Qarz/kap.")))
SMALLER = {"P/E", "Forward P/E", "PEG", "P/FCF", "D/E", "Qarz/kap."}


def compare_text(a: gates.Analysis, b: gates.Analysis) -> str:
    """Yonma-yon jadval, foydalanuvchi tilida. ● yaxshirog'i."""
    x, y, (ca, cb) = compare_rows(a), compare_rows(b), (a.company, b.company)
    row = lambda k, u, v: f"{k[:13]:<13}{u:>10}{v:>10}"  # noqa: E731
    T, won = [row("", ca.ticker, cb.ticker), row(tr("Narx"), usd(ca.price), usd(cb.price)), row(tr("Bozor qiymati"), short(ca.market_cap), short(cb.market_cap))], []
    for name, keys in GROUPS:
        T += ["", tr(name).upper()]
        score = [0, 0]
        for k in keys:
            (u, us), (v, vs) = x[k], y[k]
            if u is not None and v is not None and u != v:
                i = int((v < u) if k in SMALLER else (v > u))
                score[i] += 1
                us, vs = (us, "●" + vs) if i else ("●" + us, vs)
            T.append(row(tr(k), us, vs))
        if score[0] != score[1]:
            i = int(score[1] > score[0])
            won.append(tr(f"{name}: {(ca, cb)[i].ticker} yaxshiroq ({score[i]}/{sum(score)})"))
    ball = lambda z: "-" if z.composite is None else f"{z.composite:.0f}"  # noqa: E731
    T += ["", row(tr("Umumiy ball"), ball(a), ball(b)), row(tr("Yashil"), f"{scan.green(a)}/7", f"{scan.green(b)}/7")]
    L = [f"⚖️ <b>{esc(ca.name)}</b> · <b>{esc(cb.name)}</b>", "", "<pre>" + esc("\n".join(T), quote=False) + "</pre>", tr("● yaxshirog'i"), "", tr("<b>Xulosa</b>"), *won]
    for z in (a, b):
        c = z.company
        h = halal.screen(c)
        L.append(tr(f"☪️ {c.ticker}: {HALAL[h['status']]}" + (f". {esc(h['why'])}" if h["status"] != halal.OK else "")))
    if ca.sector != cb.sector:
        L.append(tr("⚠️ Sohalari har xil: P/E, marja va qarzni to'g'ridan-to'g'ri solishtirish aldashi mumkin."))
    return "\n".join([*L, "", tr("<i>Avtomatik hisob, moliyaviy maslahat emas.</i>")])


async def compare(update: Update, ctx: A.Ctx, text: str) -> None:
    ts = await pair(update, ctx, text)
    if ts is None:
        return
    if len(ts) != 2:
        await A.say(update, "Ikkita aksiya yozing, masalan: <code>KO bilan PEP ni solishtir</code>")
        return
    await ctx.bot.send_chat_action(update.effective_chat.id, ChatAction.TYPING)
    a, b = [await A.analyse(t) for t in ts]
    await A.say(update, compare_text(a, b), raw=True, reply_markup=Kb([[Btn(f"📡 {t}", callback_data=f"s:t:{t}") for t in ts]]))


async def solishtir(update: Update, ctx: A.Ctx) -> None:
    if not ctx.args:
        await A.say(update, "Ikkita aksiya yozing, masalan: <code>/solishtir KO PEP</code>")
        return
    await compare(update, ctx, " ".join(ctx.args))


# ---------- 5. darsdan keyingi test ----------
def best(s: Store, uid: str) -> dict[int, int]:
    return {n: int(x) for n in bilim.TESTS if (x := s.get(f"quiz:{uid}:{n}"))}


def question(n: int, i: int, mask: int, picked: int | None = None) -> tuple[str, Kb]:
    ask, options, right, why = bilim.TESTS[n][i]
    L = [f"📝 <b>{esc(darslik.ALL[n - 1].title)}</b> · {i + 1}/{len(bilim.TESTS[n])}", "", f"<b>{esc(ask)}</b>"]
    if picked is None:
        L += ["", *(f"{'ABC'[k]}) {esc(o)}" for k, o in enumerate(options))]
        return "\n".join(L), Kb([[Btn("ABC"[k], callback_data=f"d:q{n}:a:{i}:{mask}:{k}") for k in range(len(options))]])
    L += ["", *(f"{'✅' if k == right else '❌' if k == picked else '▫️'} {'ABC'[k]}) {esc(o)}" for k, o in enumerate(options)), "",
          (tr("<b>To'g'ri!</b>") if picked == right else tr("<b>Noto'g'ri.</b>")) + f" {esc(why)}"]
    last = i + 1 == len(bilim.TESTS[n])
    return "\n".join(L), Kb([[Btn(tr("🏁 Natijani ko'rish") if last else tr("Keyingi savol ▶️"), callback_data=f"d:q{n}:n:{i + 1}:{mask}")]])


def verdict(n: int, mask: int) -> tuple[str, Kb]:
    of = len(bilim.TESTS[n])
    good = [i for i in range(of) if mask >> i & 1]
    L = [f"🏁 <b>{esc(darslik.ALL[n - 1].title)}</b>", "", tr(f"Ball: <b>{len(good)}/{of}</b>"),
         tr("A'lo, hammasi to'g'ri!") if len(good) == of else tr("Yaxshi, dars o'zlashtirilgan.") if len(good) >= PASS else tr("Darsni yana bir o'qib, qayta urinib ko'ring.")]
    if len(good) < of:
        L.append(tr("Xato savollar: ") + ", ".join(str(i + 1) for i in range(of) if i not in good))
    after = [Btn(tr("Keyingi dars ▶️"), callback_data=f"d:{n + 1}")] if n < len(darslik.ALL) else []
    return "\n".join(L), Kb([[Btn(tr("🔄 Qayta topshirish"), callback_data=f"d:q{n}"), Btn(tr("📖 Darsni o'qish"), callback_data=f"d:{n}")], [Btn(tr("📚 Ro'yxat"), callback_data="d:0"), *after]])


async def quiz(update: Update, ctx: A.Ctx, what: str) -> None:
    """q3: boshlash · q3:a:i:mask:k: i-savolga k-javob · q3:n:i:mask: i-savol yoki natija. mask: to'g'ri javoblar bitlari."""
    head, *rest = what.split(":")
    n = int(head[1:])
    if not rest:
        text, kb = question(n, 0, 0)
        await A.say(update, text, raw=True, reply_markup=kb)
        return
    i, mask = int(rest[1]), int(rest[2])
    if rest[0] == "a":
        k = int(rest[3])
        text, kb = question(n, i, mask | (k == bilim.TESTS[n][i][2]) << i, k)
    elif i < len(bilim.TESTS[n]):
        text, kb = question(n, i, mask)
    else:
        s, uid = A.store(ctx), str(update.effective_user.id)
        s.set(f"quiz:{uid}:{n}", max(mask.bit_count(), best(s, uid).get(n, 0)))
        text, kb = verdict(n, mask)
    try:
        await update.callback_query.edit_message_text(text, parse_mode=ParseMode.HTML, disable_web_page_preview=True, reply_markup=kb)
    except BadRequest as e:
        if "not modified" not in str(e).lower():       # tugma ikki marta bosilgan
            raise
