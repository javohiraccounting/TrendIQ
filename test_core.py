import copy
from types import SimpleNamespace as NS

import pytest

from bot import ai, calc, charts, gates, report, technical
from bot.app import split
from bot.storage import Store, position_size
from tests.teva import teva


@pytest.fixture
def a():
    return gates.analyse(teva())


def test_teva_verdict(a):
    assert a.verdict == "CHETLANG"
    assert a.gate("health").status == gates.BAD
    assert a.gate("profit").status == gates.OK
    assert a.gate("price").status == gates.BAD


def test_dcf_by_hand():
    c = teva()
    d = calc.dcf(c, 0.05, 0.10, 1e9)
    pv = sum(1e9 * 1.05 ** t / 1.1 ** t for t in range(1, 6))
    f = 1e9 * 1.05 ** 5
    assert d["bear"] < d["base"] < d["bull"]
    # tanlangan bosqichlar soni qanday bo'lmasin, 5 yillik oqim va qoldiq qiymat quyi chegara
    assert d["base"] * c.shares + c.last("debt") - c.last("cash") > pv + f * 1.025 / 0.075 / 1.1 ** 5 * 0.9


def test_missing_data_never_buys():
    c = copy.deepcopy(teva())
    c.annual = {k: [None] * len(v) for k, v in c.annual.items()}
    c.ttm = {}
    c.history = None
    r = gates.analyse(c)
    assert r.verdict != "SOTIB OLSA BO'LADI"
    report.summary(r)
    for g in r.gates:
        report.gate_text(r, g)
    report.facts(r)


def test_texts_are_balanced_html(a):
    from html.parser import HTMLParser

    class P(HTMLParser):
        def __init__(self):
            super().__init__()
            self.s = []

        def handle_starttag(self, t, _):
            self.s.append(t)

        def handle_endtag(self, t):
            assert self.s.pop() == t

    for t in [report.summary(a)] + [report.gate_text(a, g) for g in a.gates]:
        p = P()
        p.feed(t)
        assert not p.s and "None" not in t and "nan" not in t
    assert len(report.summary(a)) < 4096


def test_chart(a):
    assert charts.render(a)[:4] == b"\x89PNG"


def test_distinct_levels():
    assert technical.distinct([41.0, 40.8, 39.0], 0.6) == [41.0, 39.0]


def test_position_size():
    r = position_size(5000, 1, 39.4, 37.8, 0.10)
    assert r["qty"] == 12 and r["limit"] == "ulush"
    assert position_size(5000, 1, 40, 30, 0.10)["qty"] == 5


def test_close_fifo():
    s = Store(":memory:")
    for q, e in ((10, 40), (5, 50)):
        s.run("INSERT INTO positions(ticker,qty,entry) VALUES('T',?,?)", q, e)
    with pytest.raises(ValueError):
        s.close("T", 45, 16)
    assert s.close("T", 45, 12) == (12, 10 * 5 - 2 * 5)
    assert [r["qty"] for r in s.positions()] == [3]
    assert s.stats()["n"] == 2 and s.stats()["total"] == 40


def test_split():
    t = "\n".join("x" * 50 for _ in range(300)) + "\n" + "y" * 9000
    p = split(t)
    assert all(0 < len(x) <= 4000 for x in p) and sum(x.count("y") for x in p) == 9000


def test_sources_numbered():
    c = lambda u: NS(url=u, title="T")
    out = ai.with_sources([NS(type="thinking"), NS(type="text", text="A", citations=[c("u1"), c("u1")]),
                           NS(type="text", text=" B", citations=[c("u2"), c("u1")])])
    assert out.startswith("A [1] B [2] [1]") and "2. T: u2" in out


def test_ttm_fcf_uses_quarters_when_yahoo_disagrees():
    import pandas as pd
    from bot.data import fix_ttm_fcf
    c = teva()
    c.ttm["fcf"] = 529e6
    fix_ttm_fcf(c, pd.DataFrame([[75e6, 307e6, -208e6, 1016e6, 221e6]], index=["Free Cash Flow"],
                                columns=pd.to_datetime(["2026-09-30", "2026-06-30", "2026-03-31", "2025-12-31", "2025-09-30"])), 1.0)
    assert c.ttm["fcf"] == 1190e6 and c.warnings


def test_one_off_recovery_is_not_growth():
    c = teva()
    c.growth_est = 0.51
    assert calc.distorted(c) and calc.base_growth(c)[0] < 0.06


def test_halal_screen_and_web_row():
    from bot import halal, webdata
    c = teva()
    c.industry = "Drug Manufacturers"
    r = webdata.row(gates.analyse(c))
    assert r["halal"]["st"] == halal.NO and r["state"] == "avoid" and len(r["gates"]) == 7
    c.ttm["debt"] = 0.1 * c.market_cap
    assert halal.screen(c)["status"] == halal.OK
    c.industry = "Restaurants"
    assert halal.screen(c)["status"] == halal.CHECK
    c.industry = "Banks - Diversified"
    assert halal.screen(c)["status"] == halal.NO
