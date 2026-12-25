"""To'rt taymfreymli texnik tahlil, kirish tasdig'i va strategiya. Shakl va shamlar avtomatik topiladi: taxmin, kafolat emas."""
from __future__ import annotations

import pandas as pd

from . import data, technical
from .report import usd

# kalit, nomi, davr, xulosadagi vazni. Davr EMA 200 chiqishi uchun yetarli olinadi
FRAMES = (("1wk", "🗓 Haftalik", "5y", 0.30), ("1d", "📅 Kunlik", "2y", 0.35), ("4h", "🕓 4 soatlik", "1y", 0.20), ("1h", "🕐 Soatlik", "3mo", 0.15))
UP, SIDE, DOWN = "ko'tariluvchi", "yon tomonga", "tushuvchi"
ICON = {UP: "🟢", SIDE: "🟡", DOWN: "🔴"}
FIB = (0.382, 0.5, 0.618)
PULLBACK, REVERSAL = "Pullback", "Reversal"
Points = list[tuple[int, float]]


def load(ticker: str) -> dict[str, pd.DataFrame]:
    """Har taymfreym narxlari. Kelmagani natijada bo'lmaydi."""
    import yfinance as yf
    out = {}
    for key, _, period, _ in FRAMES:
        try:
            h = yf.Ticker(ticker).history(period=period, interval=key, auto_adjust=False)
        except Exception as e:      # bittasi kelmasa, qolganlari ko'rsatiladi
            data.log.warning("%s %s: %s", ticker, key, e)
            continue
        h = h[["Open", "High", "Low", "Close", "Volume"]].dropna()
        if len(h) >= 40:
            out[key] = h
    if not out:
        raise data.DataError(f"{ticker}: narx tarixi olinmadi, birozdan keyin urinib ko'ring")
    return out


# ---------- ko'rsatkichlar ----------
def swings(h: pd.DataFrame, w: int = 4) -> tuple[Points, Points]:
    """(tublar, cho'qqilar): ikki tomonidagi w ta shamdan past yoki baland nuqtalar, (o'rni, narxi)."""
    lo, hi = h["Low"].to_numpy(), h["High"].to_numpy()
    span = range(w, len(h) - w)
    # yonma-yon teng nuqtalardan birinchisi olinadi
    return ([(i, float(lo[i])) for i in span if lo[i] == lo[i - w:i + w + 1].min() and lo[i] < lo[i - w:i].min()],
            [(i, float(hi[i])) for i in span if hi[i] == hi[i - w:i + w + 1].max() and hi[i] > hi[i - w:i].max()])


def trend(lows: Points, highs: Points, price: float) -> str:
    """Oxirgi ikki cho'qqi va ikki tub bo'yicha. Narx oxirgi tubdan pastga tushgan bo'lsa, ko'tarilish buzilgan (va aksincha)."""
    if len(lows) < 2 or len(highs) < 2:
        return SIDE
    dh, dl = highs[-1][1] - highs[-2][1], lows[-1][1] - lows[-2][1]
    if dh > 0 and dl > 0 and price > lows[-1][1]:
        return UP
    return DOWN if dh < 0 and dl < 0 and price < highs[-1][1] else SIDE


def emas(close: pd.Series) -> dict[int, float | None]:
    return {n: float(close.ewm(span=n, adjust=False).mean().iloc[-1]) if len(close) >= n else None for n in (20, 50, 200)}


def money_flow(h: pd.DataFrame, n: int = 20) -> tuple[bool, float | None]:
    """(OBV o'z o'rtachasidan yuqorimi, Chaikin Money Flow)."""
    obv = (h["Close"].diff().fillna(0).map(lambda d: (d > 0) - (d < 0)) * h["Volume"]).cumsum()
    span = (h["High"] - h["Low"]).replace(0, float("nan"))
    flow = (((2 * h["Close"] - h["High"] - h["Low"]) / span).fillna(0) * h["Volume"]).tail(n).sum()
    vol = h["Volume"].tail(n).sum()
    return bool(obv.iloc[-1] > obv.ewm(span=n, adjust=False).mean().iloc[-1]), float(flow / vol) if vol else None


def squeeze(close: pd.Series) -> bool:
    """Bollinger kengligi oxirgi 120 shamning eng tor 15% ida."""
    width = (close.rolling(20).std() / close.rolling(20).mean()).dropna().tail(120)
    return len(width) >= 60 and bool(width.iloc[-1] <= width.quantile(0.15))


def zones(points: Points, price: float, a: float) -> tuple[list[tuple[float, int]], list[tuple[float, int]]]:
    """(qo'llab-quvvatlash, qarshilik): bir-biriga yaqin burilish nuqtalari bitta zona, (narx, necha marta), yaqini oldin."""
    groups: list[list[float]] = []
    for x in sorted(p for _, p in points):
        if groups and x - groups[-1][0] <= a:
            groups[-1].append(x)
        else:
            groups.append([x])
    z = [(sum(g) / len(g), len(g)) for g in groups]
    return sorted((x for x in z if x[0] < price), reverse=True)[:2], sorted(x for x in z if x[0] > price)[:2]


def fib(h: pd.DataFrame) -> dict[float, float]:
    """Oxirgi 120 shamdagi eng katta harakatdan qaytish darajalari."""
    x = h.tail(120)
    lo, hi = float(x["Low"].min()), float(x["High"].max())
    rose = x["Low"].to_numpy().argmin() < x["High"].to_numpy().argmax()
    return {k: hi - (hi - lo) * k if rose else lo + (hi - lo) * k for k in FIB}


def candle(h: pd.DataFrame, a: float) -> tuple[str, int] | None:
    """Oxirgi sham shakli: (nomi, yo'nalishi +1 / 0 / -1)."""
    o, hi, lo, c = (h[k].to_numpy() for k in ("Open", "High", "Low", "Close"))
    size, body, pre = hi[-1] - lo[-1], abs(c[-1] - o[-1]), abs(c[-2] - o[-2])
    if size <= 0:
        return None
    green, was = c[-1] > o[-1], c[-2] > o[-2]
    top, bottom = max(o[-1], c[-1]), min(o[-1], c[-1])
    if body > pre > 0 and green != was and top >= max(o[-2], c[-2]) and bottom <= min(o[-2], c[-2]):
        return ("yutuvchi yashil sham (bullish engulfing)", 1) if green else ("yutuvchi qizil sham (bearish engulfing)", -1)
    if body >= 0.9 * size and size >= 0.8 * a:
        return ("to'la yashil sham (marubozu)", 1) if green else ("to'la qizil sham (marubozu)", -1)
    if bottom - lo[-1] >= 2 * body and hi[-1] - top <= 0.25 * size and body > 0.05 * size:
        return ("bolg'a (hammer)", 1) if c[-6] > c[-2] else ("osilgan odam (hanging man)", -1)
    if pre >= 0.5 * a and body <= 0.5 * pre and green != was and top <= max(o[-2], c[-2]) and bottom >= min(o[-2], c[-2]):
        return ("yashil harami", 1) if green else ("qizil harami", -1)
    return ("doji: xaridor va sotuvchi teng", 0) if body <= 0.1 * size and size >= 0.5 * a else None


def fit(points: Points) -> tuple[float, float]:
    """Nuqtalar orqali to'g'ri chiziq: (qiyaligi, boshlanishi)."""
    n = len(points)
    mx, my = sum(x for x, _ in points) / n, sum(y for _, y in points) / n
    k = sum((x - mx) * (y - my) for x, y in points) / sum((x - mx) ** 2 for x, _ in points)
    return k, my - k * mx


def shape(h: pd.DataFrame, lows: Points, highs: Points, a: float) -> tuple[str, int] | None:
    """Oxirgi burilish nuqtalaridan grafik shakli: (nomi va hal qiluvchi darajasi, yo'nalishi)."""
    n, p = len(h), float(h["Close"].iloc[-1])
    hi, lo = h["High"].to_numpy(), h["Low"].to_numpy()

    def state(level: float, up: bool) -> str:
        done = p > level if up else p < level
        return f"tasdiqlangan, {usd(level)} yorib o'tilgan" if done else f"tasdiqlanmagan, hal qiluvchi daraja {usd(level)}"

    if len(highs) >= 3 and n - highs[-1][0] <= 30:
        (i, l), (_, m), (j, r) = highs[-3:]
        neck = float(lo[i:j + 1].min())
        if m - max(l, r) >= a and abs(l - r) <= 1.5 * a and p < r and min(l, r) - neck >= a:
            return f"bosh va yelka ({state(neck, False)})", -1
    if len(lows) >= 3 and n - lows[-1][0] <= 30:
        (i, l), (_, m), (j, r) = lows[-3:]
        neck = float(hi[i:j + 1].max())
        if min(l, r) - m >= a and abs(l - r) <= 1.5 * a and p > r and neck - max(l, r) >= a:
            return f"teskari bosh va yelka ({state(neck, True)})", 1
    if len(lows) >= 2 and n - lows[-1][0] <= 30:
        (i, l), (j, r) = lows[-2:]
        neck = float(hi[i:j + 1].max())
        if j - i >= 8 and abs(l - r) <= 0.75 * a and neck - max(l, r) >= 2.5 * a and p > min(l, r):
            return f"ikki tub ({state(neck, True)})", 1
    if len(highs) >= 2 and n - highs[-1][0] <= 30:
        (i, l), (j, r) = highs[-2:]
        neck = float(lo[i:j + 1].min())
        if j - i >= 8 and abs(l - r) <= 0.75 * a and min(l, r) - neck >= 2.5 * a and p < max(l, r):
            return f"ikki cho'qqi ({state(neck, False)})", -1
    top, low = [x for x in highs if n - x[0] <= 70], [x for x in lows if n - x[0] <= 70]
    if len(top) >= 3 and len(low) >= 3:
        (k1, b1), (k2, b2) = fit(top), fit(low)
        x0 = min(top[0][0], low[0][0])
        first, last = (k1 - k2) * x0 + b1 - b2, (k1 - k2) * (n - 1) + b1 - b2
        inside = k2 * (n - 1) + b2 <= p <= k1 * (n - 1) + b1
        if inside and 0 < last <= 0.7 * first:
            if k1 < k2 < 0:
                return f"tushuvchi pona, falling wedge (yuqori chizig'i {usd(k1 * (n - 1) + b1)})", 1
            if 0 < k1 < k2:
                return f"ko'tariluvchi pona, rising wedge (pastki chizig'i {usd(k2 * (n - 1) + b2)})", -1
    return None


def study(h: pd.DataFrame) -> dict:
    """Bitta taymfreymning hamma ko'rsatkichi va 100 ballik bahosi (vaznlar bizning tanlov)."""
    close, vol = h["Close"], h["Volume"]
    p, a = float(close.iloc[-1]), float(technical.atr(h).iloc[-1])
    r, (line, sig) = float(technical.rsi(close).iloc[-1]), technical.macd(close)
    x = h.tail(160)
    lows, highs = swings(x)
    t, e, (obv, cmf) = trend(lows, highs, p), emas(close), money_flow(h)
    sup, res = zones(lows + highs, p, a)
    base = vol.iloc[-51:-1].mean()
    known = [p > v for v in e.values() if v]
    points = {UP: 30, SIDE: 15, DOWN: 0}[t] + 26 * sum(known) / max(len(known), 1)
    points += 14 if 45 <= r <= 68 else 8 if 30 <= r < 45 else 4
    points += 10 * bool(line.iloc[-1] > sig.iloc[-1]) + 10 * obv + (5 if cmf is None else 10 * min(max(0.5 + cmf * 2.5, 0), 1))
    return {"price": p, "atr": a, "trend": t, "ema": e, "rsi": r, "macd": bool(line.iloc[-1] > sig.iloc[-1]), "obv": obv, "cmf": cmf,
            "vol": float(vol.iloc[-6:-1].mean() / base) if base else None, "squeeze": squeeze(close), "sup": sup, "res": res,
            "fib": fib(h), "candle": candle(h, a), "shape": shape(x, lows, highs, a), "score": round(points)}


# ---------- kirish tasdig'i va strategiya (kunlik) ----------
def confirm(h: pd.DataFrame) -> dict:
    """Qaytish belgilari. Hajm belgisi shart, yoniga qolgan ikkitasidan kamida bittasi kerak:
    5 yillik sinovda hajmsiz tasdiq oddiy kirishdan yaxshi natija bermagan."""
    o, hi, lo, c = (h[k].to_numpy() for k in ("Open", "High", "Low", "Close"))
    r = technical.rsi(h["Close"]).to_numpy()
    avg = h["Volume"].iloc[-21:-1].mean()
    mark = candle(h, float(technical.atr(h).iloc[-1]))
    strong = c[-1] > o[-1] and c[-1] > c[-2] and c[-1] - lo[-1] >= 0.5 * (hi[-1] - lo[-1])
    items = [("Yashil qaytish shami", bool(strong or mark and mark[1] > 0)),
             ("RSI pastdan yuqoriga burildi", bool(r[-1] > r[-2] + 1 and r[-4:-1].min() < 45)),
             ("Xarid hajmi o'rtachadan 20% ko'p", bool(c[-1] > c[-2] and avg and h["Volume"].iloc[-1] >= 1.2 * avg))]
    return {"ok": items[2][1] and sum(x for _, x in items) >= 2, "items": items}


def falling(h: pd.DataFrame | None) -> bool:
    """Kunlik cho'qqi va tublar pasayyaptimi."""
    return h is not None and trend(*swings(h.tail(160)), float(h["Close"].iloc[-1])) == DOWN


def strategy(h: pd.DataFrame, t: dict) -> dict:
    """Ikki strategiyadan sharti ko'proq bajarilgani. t: technical.analyse natijasi."""
    close = h["Close"]
    r, (line, sig) = technical.rsi(close), technical.macd(close)
    p, hist, (lows, highs) = t["price"], (line - sig).tail(3).to_numpy(), swings(h.tail(160))
    long, near = emas(close)[200], bool(t["support"] and p - t["support"][0] <= t["atr"])
    rx, div = r.tail(160).to_numpy(), False
    if len(lows) >= 2:
        (i, a), (j, b) = lows[-2:]
        div = b < a and rx[j] > rx[i]
    zone = ("Narx qo'llab-quvvatlash yonida (1 ATR ichida)", near)
    sets = {PULLBACK: [("Narx 200 kunlik EMA dan yuqori", bool(long and p > long)), ("Cho'qqi va tublar ko'tarilyapti", trend(lows, highs, p) == UP),
                       zone, ("RSI 35-55: sokin tuzatish", 35 <= t["rsi"] <= 55)],
            REVERSAL: [("RSI yaqinda 35 dan past bo'lgan", bool(r.tail(10).min() < 35)), ("Narx yangi tub qildi, RSI qilmadi (divergensiya)", bool(div)),
                       ("MACD gistogrammasi o'syapti", bool(hist[0] < hist[1] < hist[2])), zone, ("Yashil qaytish shami", confirm(h)["items"][0][1])]}
    name = max(sets, key=lambda k: sum(x for _, x in sets[k]) / len(sets[k]))
    met = sum(x for _, x in sets[name])
    return {"name": name, "met": met, "of": len(sets[name]), "clear": met >= 3, "items": sets[name]}


# ---------- matn ----------
def arrow(ok: bool) -> str:
    return "▲" if ok else "▼"


def frame_text(name: str, s: dict, full: bool) -> list[str]:
    p = s["price"]
    level = lambda z: " · ".join(f"{usd(x)} ({n}x)" for x, n in z)  # noqa: E731
    L = ["", f"<b>{name}</b>: {ICON[s['trend']]} {s['trend']}, ball {s['score']}/100",
         "EMA: " + " · ".join(f"{n} {usd(v)} {arrow(p > v)}" for n, v in s["ema"].items() if v),
         f"RSI {s['rsi']:.0f} · MACD {arrow(s['macd'])} · OBV {arrow(s['obv'])}" + (f" · CMF {s['cmf']:+.2f}" if s["cmf"] is not None else "") + f" · ATR {s['atr'] / p:.1%}"]
    if s["vol"]:
        L.append(f"Hajm (oxirgi 5 sham): o'rtachaning {s['vol']:.0%} qismi")
    if s["squeeze"]:
        L.append("Bollinger siqilgan: keskin harakat yaqin bo'lishi mumkin")
    if s["res"]:
        L.append(f"Qarshilik: {level(s['res'])}")
    if s["sup"]:
        L.append(f"Qo'llab-quvvatlash: {level(s['sup'])}")
    if full:
        L.append("Fibonacci: " + " · ".join(f"{k:.1%} {usd(v)}" for k, v in s["fib"].items()))
    if s["shape"]:
        L.append(f"Shakl: {s['shape'][0]}")
    if s["candle"]:
        L.append(f"Sham: {s['candle'][0]}")
    return L


def total(got: dict[str, dict]) -> int:
    w = {k: x for k, _, _, x in FRAMES if k in got}
    return round(sum(got[k]["score"] * x for k, x in w.items()) / sum(w.values()))


def verdict(got: dict[str, dict]) -> list[str]:
    """Taymfreymlarni birga o'qish."""
    tr = {k: s["trend"] for k, s in got.items()}
    big, small, L = [tr[k] for k in ("1wk", "1d") if k in tr], [tr[k] for k in ("4h", "1h") if k in tr], []
    if set(tr.values()) == {UP}:
        L.append("Hamma taymfreym ko'tariluvchi: trend kuchli, lekin narx tepada bo'lishi mumkin")
    elif set(tr.values()) == {DOWN}:
        L.append("Hamma taymfreym tushuvchi: xaridga shoshilmang")
    elif big and set(big) == {UP} and DOWN in small:
        L.append("Katta trend yuqoriga, kichigi pastga: bu odatda tuzatish, qo'llab-quvvatlashda kirish izlanadi")
    elif big and set(big) == {DOWN} and UP in small:
        L.append("Katta trend pastga, kichigi yuqoriga: bu vaqtincha qaytish bo'lishi mumkin")
    else:
        L.append("Taymfreymlar bir tomonni ko'rsatmayapti: aniq trend yo'q")
    d = got.get("1d")
    if d:
        if d["rsi"] > 70:
            L.append("Kunlik RSI 70 dan yuqori: narx qizigan, tuzatish ehtimoli oshadi")
        elif d["rsi"] < 30:
            L.append("Kunlik RSI 30 dan past: haddan ortiq sotilgan, lekin o'zi kirish signali emas")
        if d["obv"] and d["cmf"] is not None and d["cmf"] > 0.05:
            L.append("Hajm xaridorlar tomonida: OBV va CMF musbat")
        elif not d["obv"] and d["cmf"] is not None and d["cmf"] < -0.05:
            L.append("Hajm sotuvchilar tomonida: OBV va CMF manfiy")
    return L


def text(ticker: str, got: dict[str, dict]) -> str:
    L = [f"📐 <b>{ticker}: 4 taymfreymli texnik tahlil</b>", f"Umumiy texnik ball: <b>{total(got)}/100</b>"]
    for key, name, _, _ in FRAMES:
        if key in got:
            L += frame_text(name, got[key], key in ("1wk", "1d"))
    lost = [n for k, n, _, _ in FRAMES if k not in got]
    if lost:
        L += ["", "Narxi kelmadi: " + ", ".join(lost)]
    return "\n".join(L + ["", "<b>Xulosa</b>"] + [f"• {x}" for x in verdict(got)]
                     + ["", "<i>▲ yaxshi, ▼ yomon tomonda. (3x): narx shu zonadan 3 marta qaytgan. Shakl va shamlarni bot o'zi topadi, xato qilishi mumkin.</i>"])
