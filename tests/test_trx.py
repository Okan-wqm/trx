import json

import numpy as np
import pandas as pd
import pytest

from trx import bist, french, journal, paper, screen
from trx.cli import main
from trx.data import fetch_yahoo, parse_ecb, parse_yahoo, validate
from trx.engine import Costs, Risk, run
from trx.portfolio import simulate, trend_weights
from trx.research import alpha_test, detectable_sharpe, p_value, walk_forward
from trx.strategies import CANDIDATES, Candidate, Sizing, target_weights

FREE = Costs(0, 0, 0)
LOOSE = Risk(max_drawdown=1.0, daily_loss=1.0, band=0.0)


def bars(n=900, seed=0, drift=0.0, vol=0.01, freq="B"):
    rng = np.random.default_rng(seed)
    close = 100 * np.exp(np.cumsum(rng.normal(drift, vol, n)))
    open_ = np.concatenate([[100], close[:-1]]) * np.exp(rng.normal(0, vol / 5, n))
    top, low = np.maximum(open_, close) * 1.001, np.minimum(open_, close) * 0.999
    return validate(pd.DataFrame({"open": open_, "high": top, "low": low, "close": close},
                                 index=pd.date_range("2015-01-01", periods=n, freq=freq)))


def frame(opens, closes, index=None):
    index = index if index is not None else pd.date_range("2024-01-01", periods=len(opens))
    df = pd.DataFrame({"open": opens, "close": closes}, index=index, dtype=float)
    df["high"], df["low"] = df.max(axis=1), df.min(axis=1)
    return validate(df)


@pytest.mark.parametrize("candidate", CANDIDATES, ids=str)
def test_no_lookahead(candidate):
    """Changing the future must not change past decisions."""
    df = bars()
    full = target_weights(df, candidate, Sizing())
    for cut in (300, 555, 800):
        pd.testing.assert_series_equal(full.iloc[:cut], target_weights(df.iloc[:cut], candidate, Sizing()),
                                       check_freq=False)


def test_signal_trades_at_next_open_not_same_close():
    df = frame([100, 110, 120], [105, 115, 130])
    result = run(df, pd.Series(1.0, index=df.index), FREE, LOOSE, start=1000)
    assert result.equity.iloc[0] == pytest.approx(1000 * 115 / 110)
    assert result.equity.iloc[1] == pytest.approx(1000 * 130 / 110)


def test_short_profits_when_price_falls():
    df = frame([100, 100, 90], [100, 90, 80])
    result = run(df, pd.Series(-1.0, index=df.index), FREE, Risk(1.0, 1.0, 10.0), start=1000)
    assert result.account.trades == 0  # the band filters it out
    result = run(df, pd.Series(-1.0, index=df.index), FREE, Risk(1.0, 1.0, 0.5), start=1000)
    assert result.equity.iloc[-1] == pytest.approx(1200)


def test_trade_and_holding_costs():
    df = frame([100] * 4, [100] * 4)
    w = pd.Series([1.0, 1.0, 0.0, 0.0], index=df.index)
    result = run(df, w, Costs(10, 0, 0), Risk(1.0, 1.0, 0.1), start=1000)
    assert result.account.trades == 2
    assert result.equity.iloc[-1] == pytest.approx(1000 - 2)
    held = run(df, pd.Series(1.0, index=df.index), Costs(0, 0.365, 0), Risk(1.0, 1.0, 0.1), start=1000)
    assert held.equity.iloc[-1] == pytest.approx(1000 - 2 * 1000 * 0.365 / 365.25)


def test_drawdown_halts_for_good():
    df = frame([100, 100, 70, 70, 70], [100, 70, 70, 140, 140])
    result = run(df, pd.Series(1.0, index=df.index), FREE, Risk(0.2, 1.0, 0.1), start=1000)
    assert result.account.halted and result.account.units == 0
    assert result.equity.iloc[-1] == pytest.approx(700)


def test_daily_loss_blocks_until_next_day():
    index = pd.to_datetime(["2024-01-01 09:00", "2024-01-01 10:00", "2024-01-01 11:00",
                            "2024-01-01 12:00", "2024-01-02 09:00"])
    df = frame([100, 100, 95, 95, 95], [100, 95, 95, 190, 190], index)
    df.loc[index[4], "open"] = 190
    result = run(df, pd.Series(1.0, index=index), FREE, Risk(1.0, 0.03, 0.1), start=1000)
    assert result.equity.iloc[2] == pytest.approx(950)  # missed the rally: blocked
    assert result.account.units == pytest.approx(5)  # back in the next day


def test_random_market_rarely_passes():
    """The gate must reject noise."""
    passed = sum(walk_forward(bars(1500, seed=s), Costs(), Risk(), Sizing(), 500, 125).verdict()[0]
                 for s in range(12))
    assert passed <= 1


def test_real_edge_passes():
    """The gate must be able to say yes: long calm trends in both directions."""
    n, rng = 3000, np.random.default_rng(1)
    drift = np.where((np.arange(n) // 300) % 2 == 0, 0.002, -0.002)
    close = 100 * np.exp(np.cumsum(drift + rng.normal(0, 0.006, n)))
    df = frame(np.concatenate([[100], close[:-1]]), close, pd.date_range("2005-01-03", periods=n, freq="B"))
    ok, reasons = walk_forward(df, Costs(), Risk(), Sizing(), 750, 250).verdict()
    assert ok, reasons


def test_walk_forward_ignores_the_future():
    df = bars(1500)
    a = walk_forward(df, Costs(), Risk(), Sizing(), 500, 125).result.equity
    b = walk_forward(df.iloc[:1200], Costs(), Risk(), Sizing(), 500, 125).result.equity
    pd.testing.assert_series_equal(a.loc[b.index], b, check_freq=False)


def test_p_value():
    index = pd.date_range("2020-01-01", periods=1000)
    noise = np.random.default_rng(0).normal(0, 0.01, 1000)
    noise -= noise.mean()
    assert p_value(pd.Series(noise + 0.002, index=index)) < 0.01
    assert p_value(pd.Series(noise, index=index)) > 0.3


def test_alpha_ignores_market_exposure():
    """Half the market is not skill; half the market plus a steady gain is."""
    index = pd.date_range("2010-01-01", periods=2500, freq="B")
    rng = np.random.default_rng(3)
    market = pd.Series(rng.normal(0.001, 0.01, 2500), index=index)
    noise = rng.normal(0, 0.003, 2500)
    noise -= noise.mean()
    _, p_beta = alpha_test(0.5 * market + noise, market)
    alpha, p_skill = alpha_test(0.5 * market + noise + 0.0004, market)
    assert p_beta > 0.1
    assert p_skill < 0.001 and alpha == pytest.approx(0.0004 * 261, abs=0.02)


def test_detectable_sharpe():
    assert detectable_sharpe(25, 0.05) == pytest.approx(0.497, abs=0.001)
    assert detectable_sharpe(25, 0.005) > detectable_sharpe(25, 0.05)


def test_journal_counts_distinct_trials(tmp_path):
    path, seen = tmp_path / "j.jsonl", []
    for config in ({"a": 1}, {"a": 2}, {"a": 1}):
        journal.record(path, "x", config, lambda n: seen.append(n) or {})
    assert seen == [1, 2, 2]
    assert len(path.read_text().splitlines()) == 2


def test_more_trials_raise_the_bar():
    wf = walk_forward(bars(1600, drift=0.0012), Costs(), Risk(), Sizing(), 500, 125)
    assert len(wf.verdict(10**6)[1]) >= len(wf.verdict(1)[1])
    assert any("anlamlı" in r for r in wf.verdict(10**6)[1])


def test_paper_matches_backtest_in_pieces(tmp_path):
    df, sizing, risk = bars(600), Sizing(), Risk()
    candidate = Candidate("momentum", {"lookback": 60})
    state = tmp_path / "s.json"
    paper.create(state, df.iloc[:400], candidate, Costs(), risk, sizing, 10_000)
    for end in (400, 401, 450, 450, 600):
        paper.update(state, df.iloc[:end])
    expected = run(df, target_weights(df, candidate, sizing), Costs(), risk, begin=400)
    history = json.loads(state.read_text())["history"]
    assert len(history) == 200
    assert [h[1] for h in history] == pytest.approx(expected.equity.round(2).tolist())


def test_paper_survives_price_readjustment(tmp_path):
    """A split rewrites old adjusted prices; the balance must not move."""
    df = bars(500)
    candidate, state = Candidate("momentum", {"lookback": 60}), tmp_path / "s.json"
    paper.create(state, df.iloc[:400], candidate, Costs(), Risk(), Sizing(), 10_000)
    paper.update(state, df.iloc[:450])
    after, _ = paper.update(state, df / 2)
    expected = run(df, target_weights(df, candidate, Sizing()), Costs(), Risk(), begin=400)
    assert after["history"][-1][1] == pytest.approx(expected.equity.iloc[-1], abs=0.02)


def test_validate_rejects_bad_data():
    good = bars(50)
    for broken in (good.assign(high=good["low"] * 0.5), good.assign(close=np.nan),
                   pd.concat([good, good.iloc[:1]]), good.drop(columns="open")):
        with pytest.raises(ValueError):
            validate(broken)


def test_parse_yahoo_adjusts_and_drops_today():
    stamps = [int(pd.Timestamp(t, tz="America/New_York").timestamp())
              for t in ("2024-01-02 09:30", "2024-01-03 09:30", "2024-01-04 09:30")]
    prices = [100.0, 50.0, 51.0]
    payload = {"chart": {"result": [{
        "timestamp": stamps, "meta": {"exchangeTimezoneName": "America/New_York"},
        "indicators": {"quote": [{c: prices for c in ("open", "high", "low", "close")}],
                       "adjclose": [{"adjclose": [50.0, 50.0, 51.0]}]}}]}}
    df = parse_yahoo(payload, now=pd.Timestamp("2024-01-04 15:00", tz="UTC"))
    assert df["close"].tolist() == [50.0, 50.0]
    assert df.index[-1] == pd.Timestamp("2024-01-03")


def test_ecb_cross_rate_and_yahoo_fx_refused():
    table = pd.DataFrame({"USD": ["1.10", "1.20"], "TRY": ["33.0", "N/A"]},
                         index=pd.to_datetime(["2024-01-02", "2024-01-03"]))
    df = parse_ecb(table, "usd/try")
    assert df["close"].tolist() == pytest.approx([30.0])
    assert parse_ecb(table, "EUR/USD")["open"].tolist() == [1.10, 1.20]
    with pytest.raises(ValueError):
        parse_ecb(table, "EUR/XXX")
    with pytest.raises(ValueError):
        fetch_yahoo("EURUSD=X")


def panel(n=700):
    parts = {s: bars(n, seed=i) for i, s in enumerate("abc")}
    open_ = pd.DataFrame({s: b["open"] for s, b in parts.items()})
    return open_, pd.DataFrame({s: b["close"] for s, b in parts.items()})


def test_portfolio_no_lookahead():
    open_, close = panel()
    cash = pd.Series(np.linspace(1, 1.1, len(close)), index=close.index)
    full = trend_weights(close, cash, 1.0, True)
    part = trend_weights(close.iloc[:500], cash.iloc[:500], 1.0, True)
    assert len(part) > 5
    pd.testing.assert_frame_equal(full.loc[part.index], part)
    assert (full.abs().sum(axis=1) <= 1 + 1e-12).all()
    a = simulate(open_, close, full, cash, "2016-06-01").equity
    b = simulate(open_.iloc[:500], close.iloc[:500], part, cash.iloc[:500], "2016-06-01").equity
    pd.testing.assert_series_equal(a.loc[b.index], b, check_freq=False)


def test_portfolio_accounting():
    index = pd.to_datetime(["2024-01-30", "2024-01-31", "2024-02-01", "2024-02-02"])
    open_ = pd.DataFrame({"a": [100.0, 100, 110, 121], "b": [50.0, 50, 50, 50]}, index=index)
    close = pd.DataFrame({"a": [100.0, 100, 121, 121], "b": [50.0, 50, 45, 45]}, index=index)
    weights = pd.DataFrame({"a": [0.5], "b": [-0.5]}, index=index[[1]])
    flat = pd.Series(1.0, index=index)
    result = simulate(open_, close, weights, flat, "2024-01-31", trade_bps=0, borrow=0)
    assert result.equity.tolist() == pytest.approx([1.0, 1.1, 1.1])  # +5% long, +5% short
    fee = simulate(open_, close, weights, flat, "2024-01-31", trade_bps=10, borrow=0)
    assert fee.equity.iloc[-1] == pytest.approx(1.099)
    # Holding only cash must give exactly zero excess return.
    growing = pd.Series([1, 1.01, 1.02, 1.03], index=index)
    idle = simulate(open_, close, weights * 0, growing, "2024-01-31")
    assert idle.equity.tolist() == pytest.approx([1, 1, 1])


def test_cli_end_to_end(tmp_path, capsys):
    csv, state = tmp_path / "x.csv", tmp_path / "s.json"
    bars(1600, drift=0.0008).to_csv(csv)
    assert main(["test", str(csv), "--train", "500", "--journal", str(tmp_path / "j.jsonl")]) == 0
    assert "KARAR" in capsys.readouterr().out
    assert main(["paper-start", str(csv), "--state", str(state)]) == 0
    assert main(["paper", str(csv), "--state", str(state)]) == 0
    assert "hedef pozisyon" in capsys.readouterr().out


def test_french_parser_picks_the_right_table():
    text = """Notes 202401, not data

  Average Value Weighted Returns -- Monthly
,LO,HI
202311,  1.00, -2.00
202312, -99.99,  4.00

  Average Equal Weighted Returns -- Monthly
,LO,HI
202311,  9.00,  9.00
"""
    df = french.parse(text, "Average Value Weighted Returns -- Monthly")
    assert df.shape == (2, 2) and np.isnan(df["LO"].iloc[1])
    assert df["HI"].tolist() == pytest.approx([-0.02, 0.04])
    assert df.index[1] == pd.Timestamp("2023-12-31")
    assert french.parse(text, "Equal")["LO"].tolist() == pytest.approx([0.09])


def company(**changes):
    row = dict(revenue=2e9, revenue_prev=1.8e9, revenue_3y=1.5e9, revenue_q=6e8, revenue_q_prev=5e8,
               cost=1e9, cost_prev=1e9, gross=np.nan, gross_prev=np.nan, income=2e8, income_prev=1e8,
               operating=3e8, operating_q=8e7, cash_flow=4e8, cash_flow_prev=3e8, capex=5e7, stock_pay=5e7,
               shares=1e8, shares_prev=1.1e8, shares_q=1e8, assets=2e9, assets_prev=2e9,
               current_assets=9e8, current_assets_prev=8e8, current_debts=4e8, current_debts_prev=4e8,
               debt=np.nan, debt_prev=1e8)
    return row | changes


def test_screen_health_rules():
    table = pd.DataFrame([company(), company(income=-1e8, cash_flow=-1e8), company(revenue_q=4e8),
                          company(stock_pay=4e8), company(shares=np.nan, current_assets=np.nan)])
    assert screen.fscore(table).tolist() == [9, 5, 9, 9, 7]
    assert screen.healthy(table).index.tolist() == [0, 4]
    assert screen.healthy(table)["free_cash"].iloc[0] == pytest.approx(3e8)


def test_bist_inflation_is_removed_once():
    """BIM: last year is already restated by Yahoo, the year before is one step behind."""
    statements = {
        "annualOperatingRevenue": {"2023-12": 474.2, "2024-12": 680.073, "2025-12": 721.063},
        "quarterlyOperatingRevenue": {"2025-09": 233.121, "2026-09": 245.736},
        "trailingOperatingIncome": {"2026-09": 26.0}, "trailingOperatingRevenue": {"2026-09": 888.8},
        "quarterlyOrdinarySharesNumber": {"2026-09": 118.3}, "annualOrdinarySharesNumber": {"2025-12": 1.186},
        "quarterlyTotalDebt": {"2026-09": 0.0}, "quarterlyCashAndCashEquivalents": {"2026-09": 6.5},
    }
    m = bist.measure(statements, "TRY", 2025, "2026-09")
    assert m["growth_2y"] == pytest.approx((721.063 / 474.2 / 1.3089) ** 0.5 - 1)
    assert m["growth_q"] == pytest.approx(245.736 / 233.121 - 1)
    assert m["shares"] == 1.186  # misplaced decimal point corrected
    assert m["net_debt"] == -6.5
    assert np.isnan(m["free_cash"])
    # Books in dollars: a lira that halves turns doubled lira revenue into no growth.
    days = pd.date_range("2023-01-01", "2026-12-31")
    usd = pd.Series(np.where(days.year >= 2025, 40.0, 20.0), index=days)
    statements["annualOperatingRevenue"] = {"2023-12": 10.0, "2025-12": 20.0}
    assert bist.measure(statements, "TRY", 2025, "2026-09", usd)["growth_2y"] == pytest.approx(0)
