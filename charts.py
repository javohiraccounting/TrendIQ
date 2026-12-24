"""Telegram uchun bitta PNG: narx, moliyaviy natijalar, qiymat modellari."""
from __future__ import annotations

import io

import matplotlib
matplotlib.use("Agg")
import matplotlib.dates as mdates
import matplotlib.pyplot as plt

from .gates import Analysis

INK, MUTED, GRID, BG = "#191919", "#666666", "#e8e8e8", "#ffffff"
S1, S2, S3 = "#257de0", "#f47230", "#00b894"
plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 11, "text.color": INK, "axes.labelcolor": MUTED,
                     "xtick.color": MUTED, "ytick.color": MUTED, "axes.edgecolor": GRID})


def style(ax, title: str) -> None:
    ax.set_title(title, loc="left", fontsize=13, fontweight="bold", color=INK, pad=22)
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
    ax.plot(h.index, h["Close"], color=S1, lw=2, label="Narx")
    for n, col in ((50, S2), (200, S3)):
        if len(full) >= n:
            ax.plot(h.index, full.rolling(n).mean().tail(len(h)), color=col, lw=2, label=f"SMA {n}")
    style(ax, f"{a.company.ticker} narxi, $")
    if len(ax.lines) > 1:
        ax.legend(loc="lower left", bbox_to_anchor=(0, 1.0), ncol=3, frameon=False, fontsize=10, borderaxespad=0.1)
    pl = a.tech and a.tech["plan"]
    if pl:
        rows = [(pl["tp1"], "TP1"), (pl["entry"], "Kirish"), (pl["stop"], "Stop")]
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
        bars = ax.bar([i + (j - 1) * (w + 0.02) for i in range(len(ys))], ys, w, color=col, label=lab)
        for b, y in zip(bars, ys):
            ax.annotate(f"{y:.1f}", (b.get_x() + w / 2, y), xytext=(0, 3 if y >= 0 else -3), textcoords="offset points",
                        ha="center", va="bottom" if y >= 0 else "top", fontsize=9)
    ax.set_xticks(range(len(labels)), labels)
    ax.axhline(0, color=MUTED, lw=0.8)
    ax.margins(y=0.12)
    style(ax, f"Moliyaviy natijalar, {name}")
    ax.legend(loc="lower left", bbox_to_anchor=(0, 1.0), ncol=3, frameon=False, fontsize=10, borderaxespad=0.1)


def value_panel(ax, a: Analysis) -> None:
    rows = [(k, v) for k, v in a.val["models"].items() if v is not None]
    if a.val["fair"] is not None:
        rows.append(("Adolatli qiymat", a.val["fair"]))
    if a.company.target_mean:
        rows.append(("Analitiklar maqsadi", a.company.target_mean))
    rows.reverse()
    ax.barh([r[0] for r in rows], [max(r[1], 0) for r in rows], 0.55, color=S1)
    top = max([r[1] for r in rows] + [a.company.price])
    for i, (_, v) in enumerate(rows):
        ax.annotate(f"{v:,.2f}", (max(v, 0), i), xytext=(5, 0), textcoords="offset points", va="center", fontsize=10,
                    bbox={"fc": BG, "ec": "none", "pad": 1})
    ax.axvline(a.company.price, color=INK, lw=1.5, zorder=0.5)
    ax.annotate(f"Narx {a.company.price:,.2f}", (a.company.price, 1.01), xycoords=("data", "axes fraction"), ha="center", fontsize=10)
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
