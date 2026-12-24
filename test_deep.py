"""To'liq hisobot va Baffet indikatori."""
import copy
from html.parser import HTMLParser

import numpy as np
import pandas as pd
import pytest

from bot import ai, app as A, buffett, charts, data, deep, gates
from tests.teva import teva
from tests.test_bot import play, texts  # noqa: F401


def market(last=1.0, spx=None):
    """1970-2026: nisbat yiliga 2% o'sadi, kichik to'lqin bilan. last: oxirgi chorakni ko'paytirish."""
    q = pd.date_range("1970-01-01", "2026-07-01", freq="QS")
    gdp = pd.Series(1000 * 1.015 ** np.arange(len(q)), index=q)
    r = 0.5 * 1.005 ** np.arange(len(q)) * (1 + 0.2 * np.sin(np.arange(len(q)) / 9))
    r[-1] *= last
    return buffett.indicator(gdp * r * 1000, gdp, spx)


class Balanced(HTMLParser):
    VOID = {"meta", "img", "br", "hr"}

    def __init__(self):
        super().__init__()
        self.s = []

    def handle_starttag(self, t, _):
        if t not in self.VOID:
            self.s.append(t)

    def handle_endtag(self, t):
        assert self.s.pop() == t, t


def check(html):
    x = Balanced()
    x.feed(html)
    assert not x.s
    plain = html.split("<body>")[1]
    assert "None" not in plain and ">nan" not in plain and "$nan" not in plain


def test_indicator_units_and_estimate():
    q = pd.date_range("1970-01-01", periods=60, freq="QS")
    b = buffett.indicator(pd.Series(2_000_000.0, index=q), pd.Series(1000.0, index=q))
    assert b["now"] == pytest.approx(2.0) and b["quarter"] == "1984 Q4" and b["move"] == 0
    end = pd.Timestamp("2026-09-30")
    spx = pd.Series([100.0, 200.0, 220.0], index=[end - pd.Timedelta(days=1), end, end + pd.Timedelta(days=60)])
    b = market(spx=spx)
    assert b["quarter"] == "2026 Q3" and b["move"] == pytest.approx(0.10) and b["now"] == pytest.approx(b["official"] * 1.10)


def test_indicator_levels():
    assert market(3.0)["status"] == "juda qimmat" and market(0.2)["status"] == "juda arzon"
    assert "voz kechmang" in buffett.advice(market(3.0))


def test_indicator_survives_fred_outage(monkeypatch):
    monkeypatch.setattr(buffett, "_cache", None)
    monkeypatch.setattr(buffett, "fred", lambda s: (_ for _ in ()).throw(OSError("x")))
    with pytest.raises(data.DataError):
        buffett.get()


def test_report_has_every_requested_part():
    html = deep.build(gates.analyse(teva()), market(3.0))
    check(html)
    for x in ("1. Xulosa", "2. Kompaniya", "ESG", "3. Moliyaviy", "Quick Ratio", "4. Bozor kayfiyati", "5. Texnik", "6. Raqobatchilar",
              "7. Qiymat investori", "NAV", "8. O'sish investori", "PEG", "TAM", "Kuchli tomonlar", "Tahdidlar", "Ssenariylar",
              "Investor turi", "Baffet indikatori", "Manbalar", 'id="1"'):
        assert x.replace("'", "&#x27;") in html or x in html, x
    assert html.count("<img") >= 6


def test_report_with_no_data_at_all():
    c = copy.deepcopy(teva())
    c.annual, c.ttm, c.years, c.history = {}, {}, [], None
    c.target_mean = c.target_low = c.target_high = c.rec_mean = c.market_cap = c.beta = None
    check(deep.build(gates.analyse(c)))


def test_weak_company_suits_no_long_term_investor():
    a = gates.analyse(teva())
    assert a.verdict == "CHETLANG"
    assert not [n for n, s, _ in deep.investor_types(a)[:3] if s in (gates.OK, gates.WARN)]


def test_ai_text_is_sanitised_and_sources_do_not_clash():
    html = deep.build(gates.analyse(teva()), None, "# TEVA\nA & B <script>x</script> [y](javascript:alert) [1]\n\n| a | b |\n|---|---|\n| 1 | 2 |\n\n## Manbalar\n1. T: https://e.com")
    check(html)
    assert "<script" not in html and "javascript:" not in html and "<td>1</td>" in html and "[B1]" in html


def test_extra_data_and_peers():
    class Y:
        recommendations = pd.DataFrame([{"period": "0m", "strongBuy": 3, "buy": 2, "hold": 1, "sell": 0, "strongSell": 0}])
        news = [{"content": {"title": "T <b>", "pubDate": "2026-12-20T10:00:00Z", "provider": {"displayName": "R"}, "canonicalUrl": {"url": "https://r.com/1"}}},
                {"content": {"title": "yomon", "canonicalUrl": {"url": "javascript:x"}}}, "buzuq"]
        cols = pd.to_datetime(["2026-09-30", "2026-06-30", "2026-03-31"])
        quarterly_income_stmt = pd.DataFrame([[3e9, 2e9, 1e9], [3e8, None, 1e8], [0.3, 0.2, 0.1]], index=["Total Revenue", "Net Income", "Diluted EPS"], columns=cols)
    c = teva()
    data.fetch_extra(c, Y(), {"companyOfficers": [{"name": "N", "title": "CEO"}], "auditRisk": 4, "shortRatio": 2.5}, 1.0)
    assert c.quarters == ["03.2026", "06.2026", "09.2026"] and c.quarterly["eps"] == [0.1, 0.2, 0.3]
    assert len(c.news) == 1 and c.recs["strongBuy"] == 3 and c.officers == ["N, CEO"]
    c.peer_self = {"ticker": "TEVA", "rev": 1e9, "pe": 10.0}
    c.peers = [{"ticker": f"P{i}", "rev": 1e9, "pe": 9.0 + i} for i in range(5)]
    html = deep.build(gates.analyse(c))
    check(html)
    assert "ulushi 17%" in html and "T &lt;b&gt;" in html and "Choraklik EPS" in html


def test_commands_without_ai_key(play, monkeypatch):  # noqa: F811
    monkeypatch.setattr(buffett, "get", lambda: market(3.0))

    async def no_key(*a, **k):
        raise ai.AIError("AI yoqilmagan")
    monkeypatch.setattr(ai, "ask", no_key)
    sent, _ = play(["/baffet", "/hisobot TEVA", ("b", "r:TEVA")])
    t = texts(sent)
    assert [n for n, _, _ in sent].count("sendDocument") == 2 and "sendPhoto" in [n for n, _, _ in sent]
    assert "juda qimmat" in t and "AI matni qo'shilmadi: AI yoqilmagan" in t and "Kutilmagan" not in t


def test_buffett_chart():
    assert charts.png(charts.buffett_panel, market())[:4] == b"\x89PNG"
    assert "baffet" in dict(A.COMMANDS)


def test_negative_cash_flow_gives_no_zero_dollar_scenarios():
    """AMZN 2026: yillik FCF musbat, oxirgi 12 oy manfiy. DCF $0 ssenariy bo'lib chiqmasin."""
    c = teva()
    c.ttm["fcf"] = -1e9
    c.peer_self, c.peers = {"ticker": "TEVA", "pe": 10.0}, [{"ticker": f"P{i}", "pe": 9.0 + i} for i in range(5)]
    a = gates.analyse(c)
    rows = deep.scenarios(a)
    assert not [r for r in rows if r[3] == "-100%"] and rows[1][2] == f"${2.83 * 11:.2f}"
    assert not [x for x in deep.swot(a, None)["Kuchli tomonlar"] if "Erkin pul" in x]
    html = deep.build(a)
    check(html)
    assert "DCF bu yerda ishonchli emas" in html

def test_unknown_growth_is_not_called_unsuitable():
    c = teva()
    c.annual["op_income"] = [None] * 4
    a = gates.analyse(c)
    assert a.gate("growth").status == gates.NA and deep.investor_types(a)[1][1] == gates.NA
