"""Baffet indikatori: AQSH kompaniyalari kapitalizatsiyasi / YaIM.

Kapitalizatsiya: Federal Reserve Z.1 (NCBEILQ027S, nomoliyaviy korporatsiyalar), YaIM: BEA. Ikkalasi FRED orqali, kalitsiz.
Z.1 choraklik va kechikib chiqadi, shuning uchun oxirgi chorakdan beri S&P 500 o'zgarishiga ko'paytirib bugungi taxmin olinadi.
Boshqa saytlar Wilshire 5000 ni ishlatadi va foizi boshqacha chiqadi: raqamni faqat o'z tarixi bilan solishtirish kerak.
"""
from __future__ import annotations

import io
import logging
import time
import urllib.request

import numpy as np
import pandas as pd

from .data import DataError

log = logging.getLogger(__name__)
URL = "https://fred.stlouisfed.org/graph/fredgraph.csv?id="
EQUITY, GDP = "NCBEILQ027S", "GDP"
START, TTL = "1970-01-01", 12 * 3600
_cache: tuple[float, dict] | None = None

# trenddan og'ish (standart og'ishlarda) -> holat
LEVELS = ((2.0, "🔴", "juda qimmat"), (1.0, "🟠", "qimmat"), (-1.0, "🟡", "tarixiy trendga yaqin"),
          (-2.0, "🟢", "arzon"), (float("-inf"), "🟢", "juda arzon"))


def fred(series: str) -> pd.Series:
    # FRED brauzerga o'xshatilgan so'rovni javobsiz qoldiradi, oddiy nom bilan ishlaydi
    req = urllib.request.Request(URL + series, headers={"User-Agent": "Python-urllib/3"})
    with urllib.request.urlopen(req, timeout=30) as r:
        df = pd.read_csv(io.BytesIO(r.read()))
    s = pd.to_numeric(df[series], errors="coerce")
    s.index = pd.to_datetime(df["observation_date"])
    return s.dropna()


def indicator(equity: pd.Series, gdp: pd.Series, spx: pd.Series | None = None) -> dict:
    """equity mln $, gdp mlrd $ (yillik sur'at), spx kunlik yopilish narxlari."""
    r = (equity / 1000 / gdp).dropna().loc[START:]
    if len(r) < 40:
        raise DataError("Baffet indikatori uchun tarix yetarli emas")
    end = r.index[-1] + pd.offsets.QuarterEnd(0)       # FRED chorakni birinchi kuni bilan belgilaydi
    move = 0.0
    if spx is not None and len(spx):
        base = spx.loc[:end + pd.Timedelta(hours=23)]
        if len(base):
            move = float(spx.iloc[-1] / base.iloc[-1] - 1)
    now = float(r.iloc[-1]) * (1 + move)
    x = np.arange(len(r), dtype=float)
    k, b = np.polyfit(x, np.log(r.to_numpy()), 1)
    sd = float(np.std(np.log(r.to_numpy()) - (k * x + b)))
    trend = pd.Series(np.exp(k * x + b), index=r.index)
    z = float((np.log(now) - (k * x[-1] + b)) / sd) if sd > 0 else 0.0
    icon, status = next((i, s) for lim, i, s in LEVELS if z >= lim)
    return {"now": now, "official": float(r.iloc[-1]), "quarter": f"{end.year} Q{end.quarter}", "move": move,
            "avg": float(r.mean()), "pct": float((r < now).mean()), "trend": float(trend.iloc[-1]), "z": z, "sd": sd,
            "icon": icon, "status": status, "history": r, "trend_line": trend,
            "peak": float(r.max()), "peak_year": int(r.idxmax().year), "low": float(r.min()), "low_year": int(r.idxmin().year)}


def get() -> dict:
    global _cache
    if _cache and time.time() - _cache[0] < TTL:
        return _cache[1]
    try:
        eq, gdp = fred(EQUITY), fred(GDP)
    except Exception as e:      # tarmoq xatolari har xil
        log.warning("FRED: %s", e)
        if _cache:
            return _cache[1]
        raise DataError("Baffet indikatori: FRED'dan ma'lumot kelmadi, birozdan keyin urinib ko'ring") from e
    spx = None
    try:
        import yfinance as yf
        spx = yf.Ticker("^GSPC").history(period="1y")["Close"].dropna()
        spx.index = spx.index.tz_localize(None)
    except Exception as e:
        log.warning("S&P 500 olinmadi, oxirgi chorak raqami ishlatiladi: %s", e)
    out = indicator(eq, gdp, spx)
    _cache = (time.time(), out)
    return out


def advice(b: dict) -> str:
    if b["z"] >= 1:
        return ("Bozor umuman qimmat: yangi xaridda darsdagi 25-30% xavfsizlik chegarasidan voz kechmang, "
                "bo'lib-bo'lib kiring va naqd zaxira saqlang")
    if b["z"] <= -1:
        return "Bozor umuman arzon: sifatli kompaniyalarni qidirish uchun qulay davr, lekin 7 darvoza baribir shart"
    return "Bozor o'z trendiga yaqin: qarorni alohida kompaniyaning qiymati belgilaydi"


def text(b: dict) -> str:
    est = f"\nOxirgi rasmiy chorak ({b['quarter']}): {b['official']:.0%}, shundan beri S&P 500 {b['move']:+.1%}" if b["move"] else \
        f"\nOxirgi rasmiy chorak: {b['quarter']}"
    return (f"<b>Baffet indikatori: {b['now']:.0%}</b> {b['icon']} {b['status']}\n"
            f"AQSH kompaniyalari kapitalizatsiyasi / YaIM{est}\n\n"
            f"1970-yildan beri o'rtacha: {b['avg']:.0%}\n"
            f"Uzoq muddatli trend: {b['trend']:.0%}, og'ish {b['z']:+.1f} standart og'ish\n"
            f"Tarixning {b['pct']:.0%} qismida bundan arzon bo'lgan\n"
            f"Eng baland chorak {b['peak']:.0%} ({b['peak_year']}), eng past {b['low']:.0%} ({b['low_year']})\n\n"
            f"{advice(b)}.\n\n"
            "Bu qachon tushishini aytmaydi: bozor yillab qimmat turishi mumkin. Boshqa saytlarda foiz farq qiladi, chunki ular "
            "Wilshire 5000 indeksini oladi. AQSH kompaniyalari foydasining bir qismi chet eldan kelishi ham nisbatni ko'taradi.\n\n"
            "Manba: Federal Reserve Z.1 va BEA (FRED), Yahoo Finance")
