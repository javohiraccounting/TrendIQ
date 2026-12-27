"""IBKR hisobidagi pozitsiya va savdolarni o'qish: Flex Web Service, faqat hisobot beradi, buyurtma bera olmaydi.

Token va so'rov raqami faqat server o'zgaruvchilaridan olinadi: IBKR_TOKEN, IBKR_QUERY (alohida login bo'lsa, IBKR_TOKEN2, IBKR_QUERY2).
Activity hisoboti kuniga bir marta, savdo kuni yopilgach yangilanadi, shuning uchun bugungi bitim ertasiga ko'rinadi.
"""
from __future__ import annotations

import asyncio
import datetime as dt
import logging
import os
import re
import xml.etree.ElementTree as ET
from collections import defaultdict
from dataclasses import dataclass, field

import httpx

from . import data
from .storage import Store

log = logging.getLogger(__name__)
URL = "https://ndcdyn.interactivebrokers.com/AccountManagement/FlexWebService/"
WAIT = (3, 5, 10, 15, 20, 30, 40)       # hisobot tayyorlanishini kutish, soniya (cheklov: daqiqasiga 10 so'rov)
LATER = {"1001", "1004", "1005", "1006", "1007", "1008", "1009", "1018", "1019", "1021"}
ERRORS = {
    "1012": "IBKR tokenining muddati tugagan. IBKR'da yangi token yarating va Railway'dagi IBKR_TOKEN qiymatini almashtiring.",
    "1013": "IBKR tokeniga IP cheklovi qo'yilgan. IBKR'da tokenni IP maydonini bo'sh qoldirib qayta yarating.",
    "1014": "IBKR_QUERY raqami noto'g'ri. IBKR'da Flex Queries sahifasidagi Query ID ni tekshiring.",
    "1015": "IBKR_TOKEN noto'g'ri. Railway'dagi qiymat to'liq va bo'sh joysiz ko'chirilganini tekshiring.",
}


class FlexError(Exception):
    pass


@dataclass
class Report:
    """Bitta hisobning hisoboti. positions None: Open Positions bo'limi so'rovga qo'shilmagan."""
    account: str
    day: str = ""
    positions: list[dict] | None = None
    trades: list[dict] | None = None
    other: list[str] = field(default_factory=list)


def keys() -> list[tuple[str, str]]:
    """(token, so'rov raqami) juftlari. IBKR_QUERY da vergul bilan bir nechta raqam bo'lishi mumkin."""
    out = []
    for n in ("", "2"):
        token, q = os.getenv("IBKR_TOKEN" + n, "").strip(), os.getenv("IBKR_QUERY" + n, "")
        out += [(token, x) for x in re.findall(r"\d+", q) if token]
    return out


def day_of(text: str | None) -> str:
    """20261224, 2026-12-24 yoki 2026-12-24;101500 -> 2026-12-24."""
    d = re.sub(r"\D", "", text or "")[:8]
    try:
        return dt.datetime.strptime(d, "%Y%m%d").date().isoformat()
    except ValueError:
        return ""


def ticker_of(x: ET.Element) -> str | None:
    """Faqat dollardagi aksiya va ETF: Yahoo narxi shularga mos keladi."""
    if x.get("assetCategory", "STK") != "STK" or x.get("currency", "USD") != "USD":
        return None
    t = (x.get("symbol") or "").strip().upper().replace(" ", "-").replace(".", "-")
    return t if data.TICKER_RE.match(t) else None


def parse(text: str) -> list[Report]:
    try:
        root = ET.fromstring(text)
    except ET.ParseError:
        raise FlexError("IBKR hisoboti XML emas. So'rov sozlamasida Format maydonini XML qiling.") from None
    out: dict[str, Report] = {}
    for st in sorted(root.iter("FlexStatement"), key=lambda s: day_of(s.get("toDate"))):      # kunlarga bo'lingan bo'lsa, oxirgisi qoladi
        r = out.setdefault(st.get("accountId", ""), Report(st.get("accountId", "")))
        r.day = day_of(st.get("toDate")) or r.day
        box = st.find("OpenPositions")
        if box is not None:
            r.positions, r.other = positions(box)
        if st.find("Trades") is not None:
            r.trades = (r.trades or []) + trades(st.find("Trades"))
    if not out:
        raise FlexError("IBKR hisobotida hisob ma'lumoti yo'q. So'rovda hisob tanlanganini tekshiring.")
    return list(out.values())


def positions(box: ET.Element) -> tuple[list[dict], list[str]]:
    rows = box.findall("OpenPosition")
    opened: dict[str, str] = {}
    for x in rows:
        t, d = ticker_of(x), day_of(x.get("openDateTime"))
        if t and d:
            opened[t] = min(d, opened.get(t, d))
    total = [x for x in rows if x.get("levelOfDetail") == "SUMMARY"]
    qty, cost, other = defaultdict(float), defaultdict(float), {}
    for x in total or rows:
        t, q = ticker_of(x), data.f(x.get("position"))
        if not q:
            continue
        price, money = data.f(x.get("costBasisPrice")), data.f(x.get("costBasisMoney"))
        price = price if price is not None else abs(money / q) if money is not None else None
        if t is None:
            other[x.get("description") or x.get("symbol") or "?"] = 1
        elif price is None:
            raise FlexError("IBKR hisobotida tannarx yo'q. Open Positions bo'limida Select All ni belgilang.")
        else:
            qty[t] += q
            cost[t] += q * price
    return [{"t": t, "q": q, "e": cost[t] / q, "opened": opened.get(t, "")} for t, q in qty.items() if abs(q) > 1e-9], list(other)


def trades(box: ET.Element) -> list[dict]:
    out = []
    for x in box.findall("Trade"):
        t, q, p, d = ticker_of(x), data.f(x.get("quantity")), data.f(x.get("tradePrice")), day_of(x.get("tradeDate") or x.get("dateTime"))
        if x.get("levelOfDetail", "EXECUTION") != "EXECUTION" or not (t and q and p and d):
            continue
        key = x.get("tradeID") or x.get("transactionID") or x.get("ibExecID") or f"{t}:{x.get('dateTime')}:{q}:{p}"
        out.append({"id": key, "t": t, "d": d, "q": abs(q) if x.get("buySell", "BUY" if q > 0 else "SELL").startswith("BUY") else -abs(q),
                    "p": p, "fee": abs(data.f(x.get("ibCommission")) or 0.0), "pnl": data.f(x.get("fifoPnlRealized")) or 0.0})
    return out


# ---------- yuklab olish ----------
async def call(http: httpx.AsyncClient, path: str, token: str, q: str) -> str:
    try:
        r = await http.get(URL + path, params={"t": token, "q": q, "v": "3"})
    except httpx.HTTPError as e:        # xato matnida manzil, unda esa token bo'lishi mumkin: jurnalga faqat turi tushadi
        log.warning("flex %s: %s", path, type(e).__name__)
        raise FlexError("IBKR serveri javob bermadi, keyinroq o'zim qayta urinaman.") from None
    if r.status_code != 200:
        log.warning("flex %s: HTTP %s", path, r.status_code)
        raise FlexError("IBKR serveri javob bermadi, keyinroq o'zim qayta urinaman.")
    return r.text


def answer(text: str) -> tuple[str, str, str]:
    """Xizmat javobi: (holat, ma'lumot raqami, xato kodi). Hisobotning o'zida Status yo'q."""
    if "<FlexStatementResponse" not in text[:500]:
        return "", "", ""
    tag = lambda n: m[1].strip() if (m := re.search(rf"<{n}>(.*?)</{n}>", text, re.S)) else ""  # noqa: E731
    return tag("Status"), tag("ReferenceCode"), tag("ErrorCode")


def problem(code: str) -> FlexError:
    return FlexError(ERRORS.get(code) or f"IBKR hisobot bermadi (kod {code or 'nomalum'}), keyinroq o'zim qayta urinaman.")


async def fetch(token: str, query: str, transport: httpx.AsyncBaseTransport | None = None) -> str:
    async with httpx.AsyncClient(timeout=60, follow_redirects=True, transport=transport, headers={"User-Agent": "flex-client/1.0"}) as http:
        path, q, code = "SendRequest", query, ""
        for pause in (0, *WAIT):
            await asyncio.sleep(pause)
            text = await call(http, path, token, q)
            status, ref, code = answer(text)
            if path == "SendRequest" and status == "Success" and ref:
                path, q = "GetStatement", ref
            elif path == "GetStatement" and not status:
                return text
            elif code not in LATER:
                raise problem(code)
        raise problem(code)


# ---------- botga yozish ----------
def number_of(s: Store, account: str) -> int:
    """Hisob raqami o'rniga ko'rsatiladigan tartib raqami: 1, 2."""
    have = s.get("ibkr_accounts").split()
    if account not in have:
        have.append(account)
        s.set("ibkr_accounts", " ".join(have))
    return have.index(account) + 1


def save(s: Store, r: Report) -> list[dict]:
    """Hisobotni bazaga yozadi, yangi savdolarni qaytaradi. Stop va TP IBKR hisobotida yo'q, botdagisi saqlanadi."""
    n = number_of(s, r.account)
    if r.day < s.get(f"ibkr_day:{n}"):          # eskirgan hisobot yangisini o'chirmasin
        return []
    old: dict = {}
    if r.positions is not None:
        with s.db:
            old = {x["ticker"]: x for x in s.db.execute("SELECT * FROM positions ORDER BY acct=?", (n,))}
            s.db.execute("DELETE FROM positions WHERE acct=?", (n,))
            for p in r.positions:
                o = old.get(p["t"])
                s.db.execute("DELETE FROM positions WHERE acct=0 AND ticker=?", (p["t"],))      # qo'lda kiritilgani takror sanalmasin
                s.db.execute("INSERT INTO positions(ticker,qty,entry,stop,tp,opened,hit,acct) VALUES(?,?,?,?,?,?,?,?)",
                             (p["t"], p["q"], p["e"], o and o["stop"], o and o["tp"], p["opened"] or (o and o["opened"]) or r.day, o["hit"] if o else "", n))
        s.set(f"ibkr_other:{n}", ", ".join(r.other))
    new = []
    for x in sorted(r.trades or [], key=lambda x: x["d"]):
        if s.run("INSERT OR IGNORE INTO trades VALUES(?,?,?,?,?,?,?,?) RETURNING id", f"{n}:{x['id']}", n, x["t"], x["d"], x["q"], x["p"], x["fee"], x["pnl"]):
            new.append(x | {"acct": n})
    journal(s, new, old)
    if r.day:
        s.set(f"ibkr_day:{n}", r.day)
    return new


def journal(s: Store, new: list[dict], old: dict) -> None:
    """old: hisobotdan oldingi pozitsiyalar, stop va TP shulardan olinadi. Yopilgan bitimlar jurnalga: bir kunda bir aksiyaning bo'lak sotuvlari bitta qator. Foyda IBKR hisoblagani, komissiya bilan."""
    group: dict[tuple, list[dict]] = defaultdict(list)
    for x in new:
        if x["pnl"]:
            group[x["d"], x["t"], x["acct"], x["q"] > 0].append(x)
    for (day, t, _, buy), xs in group.items():
        n = sum(abs(x["q"]) for x in xs)
        price, q = sum(abs(x["q"]) * x["p"] for x in xs) / n, -n if buy else n       # sotib olib yopilgan: short edi
        if not s.run("SELECT 1 FROM journal WHERE ibkr=0 AND ticker=? AND abs(qty-?)<1e-6 AND abs(julianday(closed)-julianday(?))<=1", t, q, day):
            o = old.get(t)
            o = o if o and o["qty"] * q > 0 and (o["opened"] or "9") <= day else None      # savdo o'sha pozitsiyaniki ekani aniq bo'lsa
            s.run("INSERT INTO journal(ticker,qty,entry,exit,closed,opened,stop,tp,plan,ibkr) VALUES(?,?,?,?,?,?,?,?,?,1)", t, q, price - sum(x["pnl"] for x in xs) / q, price, day,
                  o and o["opened"], o and o["stop"], o and o["tp"], int(o is not None))


async def sync(s: Store) -> tuple[list[dict], list[str]]:
    """Hamma so'rovlarni yangilaydi: (yangi savdolar, xatolar)."""
    new, bad = [], []
    for token, query in keys():
        try:
            for r in parse(await fetch(token, query)):
                new += save(s, r)
                if r.positions is None:
                    bad.append("IBKR so'rovida Open Positions bo'limi yo'q. So'rovni tahrirlab, uni qo'shing.")
                if r.trades is None:
                    bad.append("IBKR so'rovida Trades bo'limi yo'q. So'rovni tahrirlab, uni qo'shing.")
        except FlexError as e:
            bad.append(str(e))
    return new, list(dict.fromkeys(bad))
