import numpy as np
import pandas as pd
import pytest

from quantlab.research.history import (
    cost_ladder,
    coverage_by_year,
    eligible_counts,
    era_stats,
    growth,
    thin_share,
    yearly_returns,
)


def _returns() -> tuple[pd.Series, pd.Series]:
    idx = pd.bdate_range("1965-01-04", "2005-12-30")
    rng = np.random.default_rng(1)
    net = pd.Series(rng.normal(0.0003, 0.004, len(idx)), index=idx)
    net[net.index < "1970-01-01"] = 0.0                                    # not trading yet
    return net, net + 0.0001


def test_an_era_starts_at_the_first_trade_and_refuses_too_little_data():
    net, gross = _returns()
    early = era_stats(net, gross, None, "1979-12-31")
    assert early is not None and early["from"] >= "1970-01-01" and early["days"] > 2000
    assert early["sharpe_gross"] > early["sharpe_net"] and early["max_drawdown"] < 0
    assert era_stats(net, gross, "1965-01-01", "1969-12-31") is None       # a rule that has not started
    assert era_stats(net, gross, "2005-12-01", "2005-12-31") is None       # fewer days than the minimum


def test_trades_and_pairs_are_counted_inside_the_era_only():
    net, gross = _returns()
    pairs = pd.Series([4.0, 8.0], index=pd.to_datetime(["1975-01-01", "1990-01-01"]))
    t = pd.DataFrame({"entry": pd.to_datetime(["1975-03-03", "1976-01-05", "1990-02-01"]), "pnl": [0.05, -0.02, 0.01],
                      "converged": [True, False, True]})
    out = era_stats(net, gross, "1970-01-01", "1979-12-31", pairs, t)
    assert out is not None and out["avg_pairs"] == 4.0
    assert out["converged"] == 0.5 and out["trade_net_mean"] == pytest.approx((0.048 - 0.022) / 2)
    assert out["trades_per_year"] == pytest.approx(2 / (out["days"] / 252))


def test_yearly_returns_and_growth_start_at_the_first_trade():
    net, _ = _returns()
    years = yearly_returns(net)
    assert min(years) == "1970" and "1969" not in years
    g = growth(net)
    assert g[0][0] >= "1970-01-01" and g[-1][0] == "2005-12-30" and g[0][1] == pytest.approx(1.0, abs=0.02)
    assert yearly_returns(pd.Series(0.0, index=net.index)) == {} and growth(pd.Series(0.0, index=net.index)) == []


def test_coverage_counts_members_with_prices_after_the_list_starts_and_tickers_before():
    idx = pd.bdate_range("1994-01-03", "1998-12-31")
    prices = pd.DataFrame(np.nan, index=idx, columns=["AAA", "BBB", "CCC"])
    prices["AAA"] = 1.0
    prices.loc["1996-01-01":, "BBB"] = 1.0
    spells = pd.DataFrame({"ticker": ["AAA", "BBB", "CCC"], "start_date": pd.to_datetime(["1996-01-01"] * 3),
                           "end_date": pd.to_datetime([None, None, None])})
    rows = {r["year"]: r for r in coverage_by_year(spells, prices, [1994, 1996, 1997])}
    assert rows[1994]["members"] is None and rows[1994]["tickers_with_price"] == 1
    assert rows[1996]["members"] == 3 and rows[1996]["with_prices"] == 2 and rows[1996]["share"] == pytest.approx(2 / 3)
    assert rows[1997]["tickers_with_price"] == 2


def test_eligible_stocks_need_a_full_window_a_group_and_membership():
    idx = pd.bdate_range("2000-01-03", periods=40)
    prices = pd.DataFrame(1.0, index=idx, columns=["A", "B", "C", "D"])
    prices.loc[idx[:5], "B"] = np.nan                                       # B lists late: window incomplete at first
    mask = pd.DataFrame(True, index=idx, columns=prices.columns)
    mask["C"] = False                                                      # C is not a member
    counts = eligible_counts(prices, mask, {"A": "g", "B": "g", "C": "g"}, formation=10, trading=10)  # D has no group
    assert counts.iloc[0] == 1                                             # only A: B incomplete, C not a member, D ungrouped
    assert counts.iloc[1] == 2 and list(counts.index) == [idx[10], idx[20], idx[30]]


def test_days_without_a_trade_are_told_apart_from_flat_prices_by_volume():
    idx = pd.bdate_range("2000-01-03", periods=20)
    prices = pd.DataFrame({"BUSY": np.linspace(10, 11, 20), "THIN": 5.0, "GONE": np.nan}, index=idx)
    volume = pd.DataFrame({"BUSY": 1000.0, "THIN": 0.0, "GONE": np.nan}, index=idx)
    volume.loc[idx[:10], "THIN"] = 500.0                                     # THIN trades for the first half only
    share = thin_share(prices, volume, window=10).iloc[-1]
    assert share["BUSY"] == 0 and share["THIN"] == 1.0 and share["GONE"] == 0   # not priced, so not stale
    assert thin_share(prices, volume, window=10).iloc[9]["THIN"] == 0
    assert thin_share(prices, volume.iloc[:0], window=10).iloc[-1]["BUSY"] == 1.0   # no volume data: counts as never trading


def test_higher_costs_lower_the_sharpe_and_the_break_even_cost_is_where_the_return_is_eaten():
    idx = pd.bdate_range("2000-01-03", periods=500)
    turnover = pd.Series(0.02, index=idx)
    wiggle = pd.Series(np.tile([0.0004, -0.0004], 250), index=idx)             # zero mean, so the mean is exactly the drift
    gross = wiggle + 0.00003                                                   # 0.3 bps a day on 0.02 of turnover: 15 bps per unit
    out = cost_ladder(gross, turnover, "2000-01-03", "2001-12-31")
    sh = out["sharpe"]
    assert sh["10"] > 0 > sh["30"] > sh["50"]                                  # 10 bps is below the break-even, 30 and 50 above
    assert out["break_even_bps"] == pytest.approx(15.0)
    assert np.isnan(cost_ladder(gross, turnover * 0, "2000-01-03", "2001-12-31")["break_even_bps"])
