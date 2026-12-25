"""Mini App uchun ma'lumot: python -m bot.webdata web/data.json"""
from __future__ import annotations

import datetime as dt
import json
import sys
import time
from pathlib import Path

from . import data, gates, halal, signallar
from .scan import entry_state

UNIVERSE = """AAPL MSFT NVDA AVGO ORCL AMD GOOGL META NFLX DIS TMUS VZ AMZN TSLA HD NKE MCD SBUX LLY JNJ ABT TEVA PFE EW
JPM V BRK-B GS MS PGR CAT GE UNP HON DE LMT PG KO COST WMT PM BUD XOM CVX COP SLB LNG EOG
LIN SHW FCX NEM NUE ECL PLD AMT EQIX O SPG WELL NEE CEG VST SO DUK AWK""".split()


def row(a: gates.Analysis) -> dict:
    c, p = a.company, (a.tech and a.tech["plan"]) or None
    r = lambda x, n=2: None if x is None else round(x, n)  # noqa: E731
    h = halal.screen(c)
    pro, con = signallar.reasons(a, dt.date.today())
    closes = [] if c.history is None else [round(float(x), 2) for x in c.history["Close"].tail(60)]
    return {
        "t": c.ticker, "n": c.name, "s": c.sector, "i": c.industry, "p": r(c.price), "cap": r(c.market_cap, 0),
        "chg": r(closes[-1] / closes[-2] - 1, 4) if len(closes) > 1 else None, "hist": closes,
        "score": r(a.composite, 0), "gates": [g.status for g in a.gates], "why": a.verdict_why, "pro": pro, "con": con, "state": entry_state(a),
        "fair": r(a.val["fair"]), "target": r(c.target_mean), "max": a.max_position, "earn": c.earnings_date,
        "plan": p and {k: r(p[k]) for k in ("entry", "stop", "tp1", "tp2", "rr")},
        "halal": {"st": h["status"], "why": h["why"], "checks": [list(x) for x in h["checks"]], "purify": r(h["purify"], 4), "debt": r(h["debt"], 3), "cash": r(h["cash"], 3)},
    }


def build(path: Path, tickers: list[str]) -> None:
    old = {x["t"]: x for x in json.loads(path.read_text())["rows"]} if path.exists() else {}
    for t in tickers:
        try:
            c = data.fetch(t, peers=False)
            if c.sector:                    # qisman javob kelsa, eski to'liq qator qoladi
                old[t] = row(gates.analyse(c))
            print(t, "ok" if c.sector else "qisman", flush=True)
        except data.DataError as e:
            print(t, e, flush=True)
        path.write_text(json.dumps({"at": dt.datetime.now(dt.timezone.utc).isoformat(timespec="minutes"),
                                    "rows": [old[k] for k in UNIVERSE if k in old]}, ensure_ascii=False))
        time.sleep(1)


if __name__ == "__main__":
    out = Path(sys.argv[1])
    out.parent.mkdir(parents=True, exist_ok=True)
    build(out, sys.argv[2:] or UNIVERSE)
