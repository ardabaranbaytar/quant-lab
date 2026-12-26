import numpy as np
import pandas as pd
import pytest

from quantlab.engine import run_backtest
from quantlab.research.analysis import (
    capital_view,
    cost_table,
    delisting_view,
    left_index_share,
    leg_split,
    pair_overlap,
    rolling_band,
    sector_split,
    time_view,
    window_stats,
)
from quantlab.research.french import factor_regression, parse_french_csv

FRENCH_SAMPLE = """This file was created by CMPT_ME_BEME_RETS using the 202509 CRSP database.

,Mkt-RF,SMB,HML,RMW,CMA,RF
20100104,   1.69,   0.62,   1.14,  -0.35,   0.39,   0.000
20100105,   0.31,  -0.60,   1.21,  -0.24,   0.36,   0.000
20100106, -99.99,   0.10,   0.20,   0.00,   0.00,   0.000

Copyright 2025 Kenneth R. French
"""


@pytest.fixture
def long_short_book(prices):
    """A book that flips between long A / short B and the reverse, so both sides trade."""
    w = pd.DataFrame(np.nan, index=prices.index, columns=prices.columns)
    for k, day in enumerate(range(5, len(prices) - 1, 40)):
        w.iloc[day] = [0.4, -0.4, 0.0, 0.0] if k % 2 == 0 else [-0.3, 0.3, 0.2, -0.2]
    return run_backtest(prices, w, cost_rate=0.001, attribution=True)


def test_french_csv_is_parsed_into_decimals_and_missing_values_become_nan():
    f = parse_french_csv(FRENCH_SAMPLE)
    assert list(f.columns) == ["Mkt-RF", "SMB", "HML", "RMW", "CMA", "RF"]
    assert f.index[0] == pd.Timestamp("2010-01-04")
    assert f.loc["2010-01-04", "Mkt-RF"] == pytest.approx(0.0169)
    assert np.isnan(f.loc["2010-01-06", "Mkt-RF"])
    assert len(f) == 3


def test_momentum_and_reversal_files_get_canonical_names():
    assert list(parse_french_csv(",Mom   \n20100104,  0.5\n").columns) == ["MOM"]
    assert list(parse_french_csv(",ST_Rev\n20100104,  0.5\n").columns) == ["STR"]


def test_text_that_is_not_a_factor_file_is_rejected():
    with pytest.raises(ValueError, match="not a Fama-French"):
        parse_french_csv("<html>blocked</html>")


def test_factor_regression_recovers_alpha_and_loading():
    rng = np.random.default_rng(1)
    idx = pd.bdate_range("2015-01-01", periods=1500)
    factors = pd.DataFrame(rng.normal(0, 0.01, (len(idx), 7)), index=idx,
                           columns=["Mkt-RF", "SMB", "HML", "RMW", "CMA", "MOM", "STR"])
    y = 0.0004 + 0.5 * factors["Mkt-RF"] - 0.3 * factors["STR"] + rng.normal(0, 0.002, len(idx))
    res = factor_regression(y, factors)
    assert res is not None
    assert res["alpha_annual"] == pytest.approx(0.0004 * 252, abs=0.03)
    assert res["alpha_t"] > 3
    assert res["betas"]["Mkt-RF"]["beta"] == pytest.approx(0.5, abs=0.05)
    assert res["betas"]["STR"]["beta"] == pytest.approx(-0.3, abs=0.05)
    assert res["r2"] > res["r2_without_str"]
    assert res["n_obs"] == len(idx)


def test_factor_regression_gives_nothing_for_a_strategy_that_never_trades():
    idx = pd.bdate_range("2015-01-01", periods=300)
    factors = pd.DataFrame(0.001, index=idx, columns=["Mkt-RF", "SMB", "HML", "RMW", "CMA", "MOM", "STR"])
    assert factor_regression(pd.Series(0.0, index=idx), factors) is None


def test_higher_costs_lower_the_result_and_breakeven_is_where_it_reaches_zero(long_short_book):
    table = cost_table(long_short_book)
    sharpes = [r["sharpe"] for r in table["costs"]]
    assert sharpes == sorted(sharpes, reverse=True)
    be = table["breakeven_bps"]
    net = long_short_book.gross_returns - long_short_book.turnover * be / 1e4
    assert net.mean() == pytest.approx(0, abs=1e-12)


def test_borrow_fee_is_charged_on_the_short_book_only(long_short_book):
    table = cost_table(long_short_book, borrow=[0.0, 0.02])
    free, charged = (r["annual_return"] for r in table["borrow"])
    short = (-long_short_book.weights.clip(upper=0)).sum(axis=1).shift(1).fillna(0).mean()
    assert free - charged == pytest.approx(0.02 * short, rel=1e-6)


def test_capital_view_scales_the_return_by_what_is_actually_invested(long_short_book):
    v = capital_view(long_short_book)
    assert 0 < v["capital_in_use"] <= 1.5
    assert v["annual_return_in_use"] == pytest.approx(v["annual_return_committed"] / v["capital_in_use"])
    assert v["volatility_in_use"] > v["volatility_committed"]


def test_long_and_short_legs_add_up_to_the_total(long_short_book):
    legs = leg_split(long_short_book)
    assert legs["long"] + legs["short"] == pytest.approx(legs["total"])


def test_sector_split_adds_up_and_needs_attribution(long_short_book, prices):
    sectors = {"A": "tech", "B": "tech", "C": "energy", "D": "energy"}
    rows = sector_split(long_short_book, sectors)
    assert {r["sector"] for r in rows} == {"tech", "energy"}
    assert sum(r["annual_return"] for r in rows) == pytest.approx(leg_split(long_short_book)["total"], rel=1e-5)
    assert sum(r["exposure_share"] for r in rows) == pytest.approx(1.0)
    plain = run_backtest(prices, pd.DataFrame(np.nan, index=prices.index, columns=prices.columns).fillna(0.25))
    with pytest.raises(ValueError, match="attribution"):
        sector_split(plain, sectors)


def test_time_view_detects_a_fading_return():
    idx = pd.bdate_range("2013-01-01", "2025-12-31")
    fade = np.linspace(0.0010, -0.0004, len(idx))
    r = pd.Series(fade + np.random.default_rng(0).normal(0, 0.002, len(idx)), index=idx)
    v = time_view(r, windows={"covid": ("2020-02-19", "2020-06-30")})
    # the daily mean falls by 0.0014 over 13 years: about -2.7 points of annual return per year
    assert v["trend_per_year"] == pytest.approx(-0.027, abs=0.01) and v["trend_ci"][1] < 0
    assert v["trend_months"] == 156
    assert v["halves"]["first"]["annual_return"] > v["halves"]["second"]["annual_return"]
    assert set(v["yearly"]) == {str(y) for y in range(2013, 2026)}
    assert v["windows"]["covid"]["days"] > 50


def test_window_stats_of_an_empty_window_is_nan_not_an_error():
    r = pd.Series(0.001, index=pd.bdate_range("2020-01-01", periods=10))
    assert window_stats(r, "2030-01-01", "2030-02-01")["days"] == 0


def test_rolling_band_quantiles_are_ordered_and_windows_counted():
    r = pd.Series(np.random.default_rng(2).normal(0, 0.01, 600), index=pd.bdate_range("2020-01-01", periods=600))
    band = rolling_band(r, lengths=(63, 126))
    assert band["63"]["windows"] == 600 - 63 + 1
    q = [band["63"][k] for k in ("q5", "q25", "q50", "q75", "q95")]
    assert q == sorted(q)


def test_delisting_view_counts_held_positions_and_their_writedown(prices):
    px = prices.copy()
    px.iloc[400:, px.columns.get_loc("C")] = np.nan                       # C is delisted on day 400
    w = pd.DataFrame(np.nan, index=px.index, columns=px.columns)
    w.iloc[5] = [0.0, 0.0, 0.5, -0.5]
    bt = run_backtest(px, w, cost_rate=0.0)
    v = delisting_view(bt)
    assert v["events"] == 1
    assert v["effect"] == pytest.approx(v["exposure"] * -0.30)
    assert v["effect_total_loss"] == pytest.approx(-v["exposure"])


def test_pair_overlap_counts_shared_pairs_per_period():
    p = pd.Timestamp("2020-01-02")
    a = pd.DataFrame({"period_start": [p, p], "a": ["X", "Y"], "b": ["Z", "W"]})
    b = pd.DataFrame({"period_start": [p, p, p], "a": ["Z", "Q", "R"], "b": ["X", "S", "T"]})
    o = pair_overlap(a, b)
    assert o["periods"][0]["shared"] == 1                                 # X/Z either way round
    assert o["periods"][0]["jaccard"] == pytest.approx(1 / 4)
    assert pair_overlap(a, a.iloc[0:0])["periods_with_overlap"] == 0


def test_left_index_share_uses_membership_at_the_end_of_each_window():
    idx = pd.bdate_range("2020-01-01", periods=10)
    members = pd.DataFrame(True, index=idx, columns=["X", "Y", "Z"])
    members.loc[idx[5]:, "Z"] = False
    sel = pd.DataFrame({"period_start": [idx[0], idx[0]], "a": ["X", "X"], "b": ["Y", "Z"]})
    assert left_index_share(sel, members, {idx[0]: idx[8]}) == pytest.approx(0.5)


def test_blank_lines_between_rows_do_not_cut_the_data_short():
    # A cached copy once picked up doubled line endings on Windows; the parser must survive that.
    f = parse_french_csv(FRENCH_SAMPLE.replace("\n", "\n\n"))
    assert len(f) == 3
