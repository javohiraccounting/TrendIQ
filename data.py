"""Ma'lumot manbai: Yahoo Finance (yfinance orqali, kalitsiz, shaxsiy foydalanish uchun)."""
from __future__ import annotations

import logging
import math
import re
import time
from dataclasses import replace

import pandas as pd

from .model import Company, Num

log = logging.getLogger(__name__)
TICKER_RE = re.compile(r"^[A-Z][A-Z0-9]{0,5}([.-][A-Z]{1,2})?$")
CACHE_TTL, PEER_TTL, PEERS = 3600, 86400, 10
_cache: dict[str, tuple[float, Company]] = {}
_tnx: list = [0.0, None]
_peers: dict[str, tuple[float, dict | None]] = {}


SAVED = "Yahoo hozir to'liq javob bermadi: oxirgi saqlangan hisobot bugungi narx bilan ko'rsatildi"
UNSURE = "Hisobot valyutasi aniqlanmadi: chet el kompaniyasi bo'lsa, baholash raqamlariga tayanmang"


class DataError(Exception):
    """Foydalanuvchiga ko'rsatsa bo'ladigan xato."""


class NotStock(DataError):
    """Fond yoki boshqa qog'oz: moliyaviy hisoboti yo'q, faqat texnik kuzatiladi."""


def norm(ticker: str) -> str:
    t = ticker.strip().upper().lstrip("$").replace(".", "-")
    if not TICKER_RE.match(t):
        raise DataError(f"\"{ticker[:12]}\" ticker emas. Masalan: TEVA, AAPL, BRK-B")
    return t


def f(x: object) -> Num:
    try:
        v = float(x)  # type: ignore[arg-type]
    except (TypeError, ValueError):
        return None
    return v if math.isfinite(v) else None


INCOME = {
    "revenue": ["Total Revenue", "Operating Revenue"], "cogs": ["Cost Of Revenue"], "gross": ["Gross Profit"],
    "op_income": ["Operating Income", "Total Operating Income As Reported"], "ebit": ["Operating Income", "EBIT"],
    "interest": ["Interest Expense", "Interest Expense Non Operating"], "pretax": ["Pretax Income"],
    "tax": ["Tax Provision"], "net_income": ["Net Income Common Stockholders", "Net Income"],
    "shares": ["Diluted Average Shares", "Basic Average Shares"], "ebitda": ["EBITDA", "Normalized EBITDA"],
    "unusual": ["Total Unusual Items"], "int_income": ["Interest Income", "Interest Income Non Operating"],
}
CASH = {"ocf": ["Operating Cash Flow", "Cash Flow From Continuing Operating Activities"],
        "capex": ["Capital Expenditure"], "fcf": ["Free Cash Flow"]}
BALANCE = {
    "cash": ["Cash Cash Equivalents And Short Term Investments", "Cash And Cash Equivalents"],
    "receivables": ["Accounts Receivable", "Receivables"], "inventory": ["Inventory"],
    "cur_assets": ["Current Assets"], "assets": ["Total Assets"], "cur_liab": ["Current Liabilities"],
    "liab": ["Total Liabilities Net Minority Interest"], "debt": ["Total Debt"], "lease": ["Capital Lease Obligations"],
    "invest": ["Available For Sale Securities", "Held To Maturity Securities"],
    "equity": ["Stockholders Equity", "Common Stock Equity", "Total Equity Gross Minority Interest"], "retained": ["Retained Earnings"],
}


def cell(df: pd.DataFrame | None, names: list[str], col: object) -> Num:
    if df is None or df.empty or col not in df.columns:
        return None
    for n in names:
        if n in df.index:
            v = df.loc[n, col]
            v = f(v.iloc[0] if isinstance(v, pd.Series) else v)
            if v is not None:
                return v
    return None


def get(obj: object, attr: str) -> object:
    """Yahoo ayrim bo'limlarni bermasligi mumkin: bu butun tahlilni to'xtatmasin."""
    try:
        return getattr(obj, attr)
    except Exception as e:  # yfinance har xil xato chiqaradi
        log.warning("%s olinmadi: %s", attr, e)
        return None


def peer_metrics(i: dict) -> dict[str, Num]:
    """Kompaniya va tengdoshlar bitta usulda olinadi, aks holda solishtirish adolatsiz."""
    cap, fcf = f(i.get("marketCap")), f(i.get("freeCashflow"))
    return {
        "ticker": i.get("symbol"), "pe": f(i.get("trailingPE")), "peg": f(i.get("trailingPegRatio")),
        "ev_ebitda": f(i.get("enterpriseToEbitda")), "pfcf": cap / fcf if cap and fcf and fcf > 0 else None,
        "pb": f(i.get("priceToBook")), "ps": f(i.get("priceToSalesTrailing12Months")),
        "roe": f(i.get("returnOnEquity")), "rev_g": f(i.get("revenueGrowth")), "op_m": f(i.get("operatingMargins")),
    }


def fetch_peers(ticker: str, industry_key: str | None) -> list[dict]:
    import yfinance as yf
    if not industry_key:
        return []
    top = get(yf.Industry(industry_key), "top_companies")
    if top is None or len(top) == 0:
        return []
    out = []
    for s in [x for x in top.index if x != ticker][:PEERS]:
        hit = _peers.get(s)
        if not hit or time.time() - hit[0] > PEER_TTL:
            i = get(yf.Ticker(s), "info") or {}
            same = i.get("currency") == i.get("financialCurrency")
            hit = _peers[s] = (time.time(), peer_metrics(i) if i.get("marketCap") and same else None)
        if hit[1]:
            out.append(hit[1])
    return out


def in_usd(total: float | None, table: pd.DataFrame | None, fx: float) -> bool:
    """Yahoo hisobot valyutasini BRL desa ham, jadval dollarda bo'lishi mumkin.
    total: Yahoo'ning o'z yillik tushumi, hisobot valyutasida. Jadvaldagi tushum undan kurs marta kichik bo'lsa, jadval dollarda.
    Kursi 1 ga yaqin valyutalarda (EUR, CAD) buni ajratib bo'lmaydi, u yerda Yahoo aytganiga ishonamiz."""
    if 0.5 < fx < 2 or not total or total <= 0 or table is None or table.empty:
        return False
    own = cell(table, INCOME["revenue"], max(table.columns))
    if not own or own <= 0:
        return False
    same, usd = abs(math.log(total / own)), abs(math.log(total * fx / own))
    return usd < 0.3 < same


def fix_ttm_fcf(c: Company, q: pd.DataFrame | None, fx: float) -> None:
    """Yahoo TTM CapEx'i ba'zan choraklar yig'indisiga to'g'ri kelmaydi (masalan TEVA, 2026-09). Choraklarga ishonamiz."""
    if q is None or q.empty or c.ttm.get("fcf") is None:
        return
    xs = [cell(q, CASH["fcf"], k) for k in sorted(q.columns, reverse=True)[:4]]
    if len(xs) < 4 or None in xs:
        return
    total = sum(xs) * fx
    if abs(total - c.ttm["fcf"]) > 0.1 * max(abs(total), abs(c.ttm["fcf"])):
        c.warnings.append(f"Yahoo'da 12 oylik FCF (${c.ttm['fcf'] / 1e6:,.0f} mln) choraklar yig'indisiga mos emas, "
                          f"yig'indi olindi (${total / 1e6:,.0f} mln)")
        c.ttm["fcf"] = total


def fallback_info(y: object) -> dict:
    """Yahoo'ning profil qismi vaqtincha javob bermasa (429), narx va aksiya sonini ochiq qismidan oladi."""
    fi = get(y, "fast_info")
    price, n = (f(get(fi, k)) for k in ("last_price", "shares")) if fi is not None else (None, None)
    if not price:
        return {}
    return {"currentPrice": price, "currency": get(fi, "currency"), "quoteType": get(fi, "quote_type"),
            "marketCap": price * n if n else None, "averageVolume": get(fi, "three_month_average_volume")}


def quote(ticker: str) -> float:
    import yfinance as yf
    p = f(get(yf.Ticker(ticker).fast_info, "last_price"))
    if p is None:
        raise DataError(f"{ticker}: narx olinmadi")
    return p


def dividend(ticker: str) -> dict:
    """Dividend tarixi (oxirgi 12 ta) va Yahoo taqvimidagi kunlar. Dividend to'lamaydiganida tarix bo'sh."""
    import yfinance as yf
    y = yf.Ticker(ticker)
    paid, cal = y.dividends, get(y, "calendar") or {}
    return {"paid": [[str(d.date()), float(v)] for d, v in paid.tail(12).items() if v > 0],
            "ex": str(cal.get("Ex-Dividend Date") or ""), "pay": str(cal.get("Dividend Date") or "")}


def risk_free() -> Num:
    """10 yillik AQSH obligatsiyasi, soatiga bir marta so'raladi."""
    import yfinance as yf
    if time.time() - _tnx[0] > CACHE_TTL:
        _tnx[:] = [time.time(), f(get(yf.Ticker("^TNX").fast_info, "last_price"))]
    return _tnx[1] / 100 if _tnx[1] and 0.5 < _tnx[1] < 15 else None


def histories(tickers: list[str], period: str = "2y") -> dict[str, pd.DataFrame]:
    """Ko'p aksiyaning kunlik narxlari birdaniga. Kelmaganlari natijada bo'lmaydi."""
    import yfinance as yf
    out = {}
    for i in range(0, len(tickers), 100):
        part = tickers[i:i + 100]
        df = yf.download(part, period=period, auto_adjust=False, group_by="ticker", threads=4, progress=False)
        for t in part:
            if df is not None and t in df.columns.get_level_values(0):
                h = df[t][["Open", "High", "Low", "Close", "Volume"]].dropna()
                if len(h):
                    out[t] = h
    return out


def quotes(tickers: list[str]) -> dict[str, float]:
    return {t: float(h["Close"].iloc[-1]) for t, h in histories(tickers, "1d").items()}


def reprice(c: Company, h: pd.DataFrame) -> Company:
    """Saqlangan moliyaviy ma'lumotga bugungi narxni qo'yadi."""
    p = float(h["Close"].iloc[-1])
    return replace(c, price=p, market_cap=c.market_cap * p / c.price if c.market_cap else None, history=h)


def saved(ticker: str) -> Company | None:
    """Skaner saqlagan to'liq hisobot. app.build bazaga ulab qo'yadi."""
    return None


def fetch(ticker: str, peers: bool = True, history: bool = True) -> Company:
    import yfinance as yf
    t = norm(ticker)
    hit = _cache.get(t)
    if hit and time.time() - hit[0] < CACHE_TTL:
        return hit[1]
    y = yf.Ticker(t)
    i = get(y, "info") or {}
    price = f(i.get("currentPrice")) or f(i.get("regularMarketPrice"))
    partial = not price
    if partial:
        i = fallback_info(y)
        price = f(i.get("currentPrice"))
    if not price:
        raise DataError(f"{t}: Yahoo Finance'dan ma'lumot kelmadi. Tickerni tekshiring yoki bir ozdan keyin urinib ko'ring")
    if partial and (old := saved(t)) and old.sector and old.ttm:
        # Yahoo cheklaganda hisobot valyutasi ham kelmaydi: ZTO'ning yuanlari dollar deb o'qilib, adolatli qiymat 7 barobar oshib ketardi
        h = get(y, "history")(period="2y", auto_adjust=False) if history else None
        h = None if h is None or h.empty else h[["Open", "High", "Low", "Close", "Volume"]].dropna()
        c = reprice(old, h) if h is not None and len(h) else replace(old, price=price, market_cap=old.market_cap * price / old.price if old.market_cap else None)
        return replace(c, warnings=[*old.warnings, SAVED])
    if i.get("quoteType") not in (None, "EQUITY"):
        raise NotStock(f"{t} aksiya emas ({i.get('quoteType')}). Bu tahlil faqat kompaniya aksiyalari uchun")
    if i.get("currency") != "USD":
        raise DataError(f"{t}: narx {i.get('currency')} da. Hozircha faqat AQSH birjasidagi (USD) aksiyalar")

    c = Company(ticker=t, name=i.get("longName") or t, sector=i.get("sector") or "", industry=i.get("industry") or "",
                price=price, market_cap=f(i.get("marketCap")), beta=f(i.get("beta")),
                avg_volume=f(i.get("averageVolume")), source="Yahoo Finance")

    fin = i.get("financialCurrency") or "USD"
    fx = 1.0
    if fin != "USD":
        rate = f(get(yf.Ticker(f"{fin}USD=X").fast_info, "last_price"))
        if not rate:
            raise DataError(f"{t}: hisobot {fin} da, valyuta kursi olinmadi")
        fx = rate
        c.warnings.append(f"Hisobot {fin} da, bugungi kurs bilan dollarga o'girildi")

    inc, bal, cf = get(y, "income_stmt"), get(y, "balance_sheet"), get(y, "cash_flow")
    ttm = get(y, "ttm_income_stmt")
    if in_usd(f(i.get("totalRevenue")), ttm if ttm is not None and not ttm.empty else inc, fx):
        fx = 1.0                            # VALE, PBR, YPF: Yahoo jadvalni allaqachon dollarda beradi
        c.warnings = [w for w in c.warnings if not w.startswith("Hisobot ")]
    if not partial and not c.sector:
        if not c.market_cap or inc is None or inc.empty:
            raise NotStock(f"{t}: Yahoo'da hisoboti yo'q (obligatsiya yoki imtiyozli qog'oz bo'lishi mumkin)")
        c.sector = "Noma'lum"               # masalan FISV: Yahoo sohasini umuman bermaydi
        c.warnings.append("Yahoo kompaniya sohasini bermadi, sohaga bog'liq mezonlar taxminiy")
    if inc is not None and not inc.empty:
        cols = [k for k in sorted(inc.columns) if cell(inc, INCOME["revenue"], k) is not None]
        c.years = [str(k.year) for k in cols]
        for table, spec in ((inc, INCOME), (bal, BALANCE), (cf, CASH)):
            for key, names in spec.items():
                k_fx = 1.0 if key == "shares" else fx
                c.annual[key] = [None if (v := cell(table, names, k)) is None else v * k_fx for k in cols]

    for table, spec in ((ttm, INCOME), (get(y, "ttm_cash_flow"), CASH)):
        if table is not None and not table.empty:
            col = table.columns[0]
            c.ttm_label = f"{col:%Y-%m-%d}"
            for key, names in spec.items():
                if key != "shares" and (v := cell(table, names, col)) is not None:
                    c.ttm[key] = v * fx
    fix_ttm_fcf(c, get(y, "quarterly_cash_flow"), fx)
    qb = get(y, "quarterly_balance_sheet")
    if qb is not None and not qb.empty:
        col = max(qb.columns)
        for key, names in BALANCE.items():
            if (v := cell(qb, names, col)) is not None:
                c.ttm[key] = v * fx
    if partial:
        c.warnings.append("Yahoo hozir soha, analitik, insayder va tengdoshlar ma'lumotini bermadi: tahlil to'liq emas, keyinroq qaytaring. REIT bo'lsa, sog'lik mezonlari mos kelmaydi")
        c.warnings.append(UNSURE)
    if partial and c.last("cur_assets") is None:
        raise DataError(f"{t}: Yahoo hozir kompaniya sohasini bermadi (bank yoki REIT bo'lishi mumkin), bir ozdan keyin urinib ko'ring")
    if c.last("fcf") is None and c.last("ocf") is not None and c.last("capex") is not None:
        c.ttm["fcf"] = c.last("ocf") + c.last("capex")

    c.forward_eps = f(i.get("forwardEps")) if fin == "USD" else None
    ge = get(y, "growth_estimates")
    if ge is not None and not ge.empty and "+1y" in ge.index:
        c.growth_est = f(ge.loc["+1y"].iloc[0])
    c.payout = f(i.get("payoutRatio"))
    c.div_yield = (f(i.get("dividendRate")) or 0) / price or None
    c.target_mean, c.target_low, c.target_high = (f(i.get(k)) for k in ("targetMeanPrice", "targetLowPrice", "targetHighPrice"))
    c.rec_mean, c.n_analysts = f(i.get("recommendationMean")), f(i.get("numberOfAnalystOpinions"))
    c.inst_pct, c.short_float = f(i.get("heldPercentInstitutions")), f(i.get("shortPercentOfFloat"))
    ih = get(y, "institutional_holders")
    if ih is not None and {"Shares", "pctChange"} <= set(getattr(ih, "columns", [])):
        x = ih[["Shares", "pctChange"]].dropna().astype(float)
        if len(x) >= 3:
            now, before = x["Shares"].sum(), (x["Shares"] / (1 + x["pctChange"])).sum()
            c.inst_change = f(now / before - 1)
    ip = get(y, "insider_purchases")
    if ip is not None and not ip.empty and "Shares" in ip:
        row = ip[ip.iloc[:, 0].astype(str).str.contains("% Net Shares")]
        if len(row):
            c.insider_net = f(row["Shares"].iloc[0])
    cal = get(y, "calendar") or {}
    if cal.get("Earnings Date"):
        c.earnings_date = str(cal["Earnings Date"][0])

    try:
        h = y.history(period="2y", auto_adjust=False) if history else None
        c.history = h[["Open", "High", "Low", "Close", "Volume"]].dropna() if history else None
    except Exception as e:
        log.warning("%s tarix olinmadi: %s", t, e)
        c.warnings.append("Narx tarixi olinmadi, texnik tahlil yo'q")
    c.risk_free = risk_free() or c.risk_free
    if peers:
        c.peers = fetch_peers(t, i.get("industryKey"))
    c.peer_self = peer_metrics(i)
    if not partial and peers:
        _cache[t] = (time.time(), c)
    return c
