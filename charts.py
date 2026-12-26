"""Telegram uchun bitta PNG: narx, moliyaviy natijalar, qiymat modellari."""
from __future__ import annotations

import io

import matplotlib
matplotlib.use("Agg")
import matplotlib.dates as mdates
import matplotlib.pyplot as plt

from .gates import Analysis
from .til import tr

INK, MUTED, GRID, BG = "#191919", "#666666", "#e8e8e8", "#ffffff"
S1, S2, S3 = "#257de0", "#f47230", "#00b894"
plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 11, "text.color": INK, "axes.labelcolor": MUTED,
                     "xtick.color": MUTED, "ytick.color": MUTED, "axes.edgecolor": GRID})


def style(ax, title: str) -> None:
    ax.set_title(tr(title), loc="left", fontsize=13, fontweight="bold", color=INK, pad=22)
    for s in ("top", "right", "left"):
        ax.spines[s].set_visible(False)
    ax.grid(axis="y", color=GRID, lw=0.8)
    ax.set_axisbelow(True)
    ax.tick_params(length=0)


def spread(ys: list[float], gap: float) -> list[float]:
    """Yozuvlar ustma-ust tushmasin."""
    order = sorted(range(len(ys)), key=lambda i: ys[i])
    out, prev = list(ys), None
    for i in order:
        if prev is not None and out[i] - prev < gap:
            out[i] = prev + gap
        prev = out[i]
    return out


def price_panel(ax, a: Analysis) -> None:
    h = a.company.history.tail(252)
    full = a.company.history["Close"]
    ax.plot(h.index, h["Close"], color=S1, lw=2, label=tr("Narx"))
    for n, col in ((50, S2), (200, S3)):
        if len(full) >= n:
            ax.plot(h.index, full.rolling(n).mean().tail(len(h)), color=col, lw=2, label=f"SMA {n}")
    style(ax, f"{a.company.ticker} narxi, $")
    if len(ax.lines) > 1:
        ax.legend(loc="lower left", bbox_to_anchor=(0, 1.0), ncol=3, frameon=False, fontsize=10, borderaxespad=0.1)
    pl = a.tech and a.tech["plan"]
    if pl:
        rows = [(pl["tp1"], "TP1"), (pl["entry"], tr("Kirish")), (pl["stop"], "Stop")]
        lo = min(h["Low"].min(), pl["stop"])
        hi = max(h["High"].max(), pl["tp1"])
        ax.set_ylim(lo - 0.03 * (hi - lo), hi + 0.05 * (hi - lo))
        for (y, name), ty in zip(rows, spread([r[0] for r in rows], 0.075 * (hi - lo))):
            ax.axhline(y, color=MUTED, lw=1, ls=(0, (4, 3)))
            ax.annotate(f"{name} {y:,.2f}", (1.01, ty), xycoords=("axes fraction", "data"), va="center", fontsize=10)
    loc = mdates.AutoDateLocator(maxticks=7)
    ax.xaxis.set_major_locator(loc)
    ax.xaxis.set_major_formatter(mdates.DateFormatter("%m.%Y" if len(h) > 130 else "%d.%m"))


def results_panel(ax, a: Analysis) -> None:
    c = a.company
    peak = max((abs(x) for x in c.series("revenue") if x is not None), default=0)
    unit, name = (1e9, "mlrd $") if peak >= 1e9 else (1e6, "mln $")
    labels, w = c.years, 0.26
    for j, (key, lab, col) in enumerate((("revenue", "Tushum", S1), ("net_income", "Sof foyda", S2), ("fcf", "FCF", S3))):
        ys = [(x or 0) / unit for x in c.series(key)]
        bars = ax.bar([i + (j - 1) * (w + 0.02) for i in range(len(ys))], ys, w, color=col, label=tr(lab))
        for b, y in zip(bars, ys):
            ax.annotate(f"{y:.1f}", (b.get_x() + w / 2, y), xytext=(0, 3 if y >= 0 else -3), textcoords="offset points",
                        ha="center", va="bottom" if y >= 0 else "top", fontsize=9)
    ax.set_xticks(range(len(labels)), labels)
    ax.axhline(0, color=MUTED, lw=0.8)
    ax.margins(y=0.12)
    style(ax, f"Moliyaviy natijalar, {name}")
    ax.legend(loc="lower left", bbox_to_anchor=(0, 1.0), ncol=3, frameon=False, fontsize=10, borderaxespad=0.1)


def value_panel(ax, a: Analysis) -> None:
    rows = [(tr(k), v) for k, v in a.val["models"].items() if v is not None]
    if a.val["fair"] is not None:
        rows.append((tr("Adolatli qiymat"), a.val["fair"]))
    if a.company.target_mean:
        rows.append((tr("Analitiklar maqsadi"), a.company.target_mean))
    rows.reverse()
    ax.barh([r[0] for r in rows], [max(r[1], 0) for r in rows], 0.55, color=S1)
    top = max([r[1] for r in rows] + [a.company.price])
    for i, (_, v) in enumerate(rows):
        ax.annotate(f"{v:,.2f}", (max(v, 0), i), xytext=(5, 0), textcoords="offset points", va="center", fontsize=10,
                    bbox={"fc": BG, "ec": "none", "pad": 1})
    ax.axvline(a.company.price, color=INK, lw=1.5, zorder=0.5)
    ax.annotate(tr("Narx") + f" {a.company.price:,.2f}", (a.company.price, 1.01), xycoords=("data", "axes fraction"), ha="center", fontsize=10)
    ax.set_xlim(0, top * 1.15)
    style(ax, "Qiymat modellari, bir aksiyaga $")
    ax.grid(axis="y", visible=False)
    ax.tick_params(axis="y", labelcolor=INK)


def render(a: Analysis) -> bytes:
    panels = []
    if a.tech:
        panels.append(price_panel)
    if a.company.years:
        panels.append(results_panel)
    if a.val["count"]:
        panels.append(value_panel)
    if not panels:
        return b""
    fig, axes = plt.subplots(len(panels), 1, figsize=(9, 4.1 * len(panels)), dpi=130, facecolor=BG, squeeze=False)
    for ax, p in zip(axes[:, 0], panels):
        p(ax, a)
    fig.tight_layout(h_pad=2.2)
    buf = io.BytesIO()
    fig.savefig(buf, format="png")
    plt.close(fig)
    return buf.getvalue()


def entry(ticker: str, h, plan: dict | None, lines: list[dict] = (), days: int = 110, fmt=lambda y: f"{y:,.2f}") -> bytes:
    """Kunlik shamlar, EMA 20/50/200, kirish zonasi, stop va maqsadlar. Reja bo'lmasa, faqat grafik.
    lines: trend chiziqlari, {"x", "y", "k", "hits", "low"}, x to'liq tarixdagi o'rni."""
    full, first, h = h["Close"], max(len(h) - days, 0), h.tail(days)
    fig, (ax, vol) = plt.subplots(2, 1, figsize=(9, 6), dpi=130, facecolor=BG, sharex=True, height_ratios=(5, 1))
    x, up = range(len(h)), (h["Close"] >= h["Open"]).to_numpy()
    colors = ["#00906f" if u else "#d6453d" for u in up]
    low, high = h[["Open", "Close"]].min(axis=1).to_numpy(), h[["Open", "Close"]].max(axis=1).to_numpy()
    lo, hi = float(h["Low"].min()), float(h["High"].max())
    ax.vlines(x, h["Low"], low, color=colors, lw=1)
    ax.vlines(x, high, h["High"], color=colors, lw=1)
    ax.bar(x, (high - low).clip((hi - lo) / 600), 0.65, low, color=[BG if u else c for u, c in zip(up, colors)], edgecolor=colors, lw=1, zorder=3)
    for n, col in ((20, "#8a63d2"), (50, S2), (200, S1)):
        if len(full) >= n:
            ax.plot(x, full.ewm(span=n, adjust=False).mean().tail(len(h)), color=col, lw=1.6, label=f"EMA {n}")
    style(ax, f"{ticker}, kunlik grafik, $")
    if plan:
        rows = [(plan["tp2"], "TP2"), (plan["tp1"], "TP1"), (plan["entry"], tr("Kirish")), (plan["stop"], "Stop")]
        lo, hi = min(lo, plan["stop"]), max(hi, plan["tp2"] if plan["tp2"] < hi * 1.25 else plan["tp1"])
        rows = [r for r in rows if r[0] <= hi * 1.001]
        ax.axhspan(plan.get("low", plan["entry"]), plan["entry"], color=S3, alpha=0.22, lw=0, label=tr("Kirish zonasi"))
        for (y, name), ty in zip(rows, spread([r[0] for r in rows], 0.06 * (hi - lo))):
            ax.axhline(y, color=INK if name != "Stop" else "#d6453d", lw=1, ls=(0, (4, 3)), zorder=2)
            ax.annotate(f"{name} {fmt(y)}", (1.01, ty), xycoords=("axes fraction", "data"), va="center", fontsize=10)
    for ln in lines:
        at = lambda i, ln=ln: ln["y"] + ln["k"] * (i - ln["x"])  # noqa: E731
        a, b, col = max(ln["x"], first), first + len(h) + 3, "#00906f" if ln["low"] else "#d6453d"
        ax.plot([a - first, b - first], [at(a), at(b)], color=col, lw=2.2, zorder=4, label=tr("Trend chizig'i (tayanch)" if ln["low"] else "Trend chizig'i (qarshilik)"))
        dots = [i for i in ln["hits"] if i >= first]
        ax.scatter([i - first for i in dots], [at(i) for i in dots], s=60, facecolors="none", edgecolors=col, lw=1.6, zorder=5)
    ax.set_ylim(lo - 0.03 * (hi - lo), hi + 0.04 * (hi - lo))
    ax.legend(loc="lower left", bbox_to_anchor=(0, 1.0), ncol=6 if lines else 4, frameon=False, fontsize=8.5 if lines else 10, borderaxespad=0.1)
    vol.bar(x, h["Volume"], 0.65, color=colors, alpha=0.55)
    vol.set_yticks([])
    vol.set_ylabel(tr("Hajm"), fontsize=9)
    for side in ("top", "right", "left"):
        vol.spines[side].set_visible(False)
    vol.tick_params(length=0)
    ticks = list(range(0, len(h), max(len(h) // 6, 1)))
    vol.set_xticks(ticks, [f"{h.index[i]:%d.%m}" for i in ticks])
    fig.tight_layout(h_pad=0.6)
    buf = io.BytesIO()
    fig.savefig(buf, format="png")
    plt.close(fig)
    return buf.getvalue()


def card(market: list[tuple[str, float, float]], day) -> bytes:
    """Kanal posti uchun rasm: bozor bir qarashda, kanal ranglarida (qora va oltin)."""
    gold, up, down, bg, tile = "#d9b35b", "#4cc38a", "#ff7a70", "#0e0f12", "#1a1c21"
    fig = plt.figure(figsize=(8, 5), dpi=150, facecolor=bg)
    ax = fig.add_axes((0, 0, 1, 1))
    ax.set_xlim(0, 80)
    ax.set_ylim(0, 50)
    ax.axis("off")
    ax.text(5, 43.5, "AQLLI INVESTOR UZ", color=gold, fontsize=19, fontweight="bold", va="center")
    ax.text(75, 43.5, f"{day:%d.%m.%Y}", color="#b9bbc0", fontsize=14, va="center", ha="right")
    for i, (name, price, change) in enumerate(market[:6]):
        x, y = 5 + i % 3 * 23.75, 23 - i // 3 * 17
        ax.add_patch(plt.Rectangle((x, y), 22.5, 15.5, color=tile, lw=0))
        ax.text(x + 1.8, y + 12.3, name, color="#b9bbc0", fontsize=12, va="center")
        ax.text(x + 1.8, y + 7.6, f"{price:,.0f}" if price >= 1000 else f"{price:,.2f}", color="#f4f4f5", fontsize=18, fontweight="bold", va="center")
        ax.text(x + 1.8, y + 3, f"{'▲' if change >= 0 else '▼'} {change:+.2%}", color=up if change >= 0 else down, fontsize=13, va="center")
    ax.text(5, 2.6, "Oxirgi savdo kuni yakuni, manba: Yahoo Finance", color="#8a8d94", fontsize=9.5, va="center")
    buf = io.BytesIO()
    fig.savefig(buf, format="png", facecolor=bg)
    plt.close(fig)
    return buf.getvalue()
