"""Texnik tahlil: fundamental NIMA olishni, texnik QACHON kirishni aytadi."""
from __future__ import annotations

import pandas as pd


def rsi(close: pd.Series, n: int = 14) -> pd.Series:
    d = close.diff()
    up = d.clip(lower=0).ewm(alpha=1 / n, min_periods=n, adjust=False).mean()
    dn = (-d.clip(upper=0)).ewm(alpha=1 / n, min_periods=n, adjust=False).mean()
    return 100 - 100 / (1 + up / dn)


def macd(close: pd.Series) -> tuple[pd.Series, pd.Series]:
    line = close.ewm(span=12, adjust=False).mean() - close.ewm(span=26, adjust=False).mean()
    return line, line.ewm(span=9, adjust=False).mean()


def atr(h: pd.DataFrame, n: int = 14) -> pd.Series:
    pc = h["Close"].shift()
    tr = pd.concat([h["High"] - h["Low"], (h["High"] - pc).abs(), (h["Low"] - pc).abs()], axis=1).max(axis=1)
    return tr.ewm(alpha=1 / n, min_periods=n, adjust=False).mean()


def ichimoku(h: pd.DataFrame) -> str | None:
    if len(h) < 78:
        return None

    def mid(n: int) -> pd.Series:
        return (h["High"].rolling(n).max() + h["Low"].rolling(n).min()) / 2

    a = ((mid(9) + mid(26)) / 2).shift(26).iloc[-1]
    b = mid(52).shift(26).iloc[-1]
    p = h["Close"].iloc[-1]
    return "yuqorida" if p > max(a, b) else "pastda" if p < min(a, b) else "ichida"


def pivots(h: pd.DataFrame, w: int = 4, look: int = 126) -> tuple[list[float], list[float]]:
    """Ikki tomonidagi w kundan past/baland nuqtalar: qo'llab-quvvatlash va qarshilik."""
    x = h.tail(look)
    lo, hi = x["Low"].to_numpy(), x["High"].to_numpy()
    lows = [float(lo[i]) for i in range(w, len(x) - w) if lo[i] == lo[i - w:i + w + 1].min()]
    highs = [float(hi[i]) for i in range(w, len(x) - w) if hi[i] == hi[i - w:i + w + 1].max()]
    return lows, highs


def distinct(xs: list[float], gap: float) -> list[float]:
    """Bir-biriga yopishgan darajalarni bitta deb oladi."""
    out: list[float] = []
    for x in xs:
        if all(abs(x - y) >= gap for y in out):
            out.append(x)
    return out


MIN_RR = 1.5


def ratio(price: float, p: dict) -> float:
    """Shu narxdan kirilsa, foyda/risk."""
    return (p["tp1"] - price) / (price - p["stop"]) if price > p["stop"] else 0.0


def scheme(p: float, a: float, s: float, res: list[float], floor: float) -> dict:
    """Kirish rejasi. p: narx, a: ATR, s: qo'llab-quvvatlash, res: qarshiliklar, floor: oxirgi 10 kunning eng past narxi.
    Stop tayanchdan ham, oxirgi tubdan ham past. Zonaning yuqori chegarasida ham foyda/risk 1.5 dan kam bo'lmaydi."""
    top, stop = s + 0.25 * a, min(s - a, floor - 0.25 * a)
    goals = [x for x in res if x - top >= 1.25 * a] or [top + 2.5 * a]
    limit = (goals[0] + MIN_RR * stop) / (1 + MIN_RR)
    entry = limit if s <= limit < top else top
    out = {"low": s, "entry": entry, "stop": stop, "tp1": goals[0],
           "tp2": next((x for x in goals if x > goals[0] * 1.02), max(entry + 3 * (entry - stop), goals[0] + entry - stop)), "wait": p > entry + 0.5 * a}
    return out | {"rr": ratio(min(p, entry), out)}


def analyse(h: pd.DataFrame | None) -> dict | None:
    if h is None or len(h) < 40:
        return None
    close = h["Close"]
    p, a = float(close.iloc[-1]), float(atr(h).iloc[-1])
    line, sig = macd(close)
    sma = {n: float(close.rolling(n).mean().iloc[-1]) if len(h) >= n else None for n in (50, 100, 200)}
    lows, highs = pivots(h)
    sup = distinct(sorted((x for x in lows if x < p), reverse=True), a / 2)
    res = distinct(sorted(x for x in highs if x > p), a / 2)
    out = {
        "price": p, "atr": a, "sma": sma, "rsi": float(rsi(close).iloc[-1]),
        "macd_up": bool(line.iloc[-1] > sig.iloc[-1]), "cloud": ichimoku(h),
        "vol_ratio": float(h["Volume"].tail(5).mean() / h["Volume"].tail(50).mean()),
        "high52": float(h["High"].tail(252).max()), "low52": float(h["Low"].tail(252).min()),
        "support": sup[:3], "resistance": res[:3], "bars": len(h), "plan": None,
    }
    if sup:
        out["plan"] = scheme(p, a, sup[0], res, float(h["Low"].tail(10).min()))
    return out
