import math

import numpy as np
import pandas as pd
import pytest

from quantlab.research.trade_stats import (
    cash_interest,
    drawdown_detail,
    drawdown_sources,
    flag_stats,
    forced_close_fate,
    negative_beta,
    risk_table,
    rolling_sharpe,
    selection_persistence,
    spy_flags,
    trip_summary,
    trips_by_flag,
    trips_trend,
    window_flags,
)
from quantlab.risk.synthetic import generate_pair
from quantlab.strategies.pair_portfolio import (
    PairTally,
    cointegration_pvalues,
    leg_weights,
    run_pair_portfolio,
    select_pairs,
)
from quantlab.strategies.pair_selectors import distance_selector, ssd_then_eg_selector


def _trips(rows: list[tuple]) -> pd.DataFrame:
    cols = ["period_start", "a", "b", "group", "entry_k", "entry", "exit", "days", "pnl", "reason"]
    frame = pd.DataFrame(rows, columns=cols)
    frame["period_start"], frame["entry"], frame["exit"] = (pd.to_datetime(frame[c]) for c in ("period_start", "entry", "exit"))
    frame["converged"] = frame["reason"] == "exit"
    return frame


# ------------------------------------------------------------------ the engine's new options


def test_equal_dollar_legs_take_the_side_the_spread_needs():
    assert leg_weights(1, 0.5, 1, "beta") == pytest.approx((1 / 1.5, -0.5 / 1.5))
    assert leg_weights(1, 0.5, 2, "equal") == pytest.approx((0.25, -0.25))
    assert leg_weights(-1, 0.5, 1, "equal") == pytest.approx((-0.5, 0.5))
    assert leg_weights(1, -0.5, 1, "equal") == pytest.approx((0.5, 0.5))     # negative ratio: both legs on one side
    assert leg_weights(1, -0.5, 1, "beta") == pytest.approx((1 / 1.5, 0.5 / 1.5))
    with pytest.raises(ValueError):
        leg_weights(1, 1.0, 1, "half")


def test_a_trade_is_recorded_from_entry_to_exit_and_an_open_one_closes_with_the_period():
    z = np.array([0.0, 2.5, 1.5, -0.2, 0.0, 2.3, 2.4, 2.6])
    tally = PairTally()
    for k, (held, event) in enumerate([(0, None), (-1, "entry"), (-1, None), (0, "exit"), (0, None), (-1, "entry"), (-1, None), (-1, None)]):
        tally.step(k, held, event, z, 1.0, 0.01, 0.0)
    tally.finish(len(z) - 1)
    assert [t["reason"] for t in tally.trips] == ["exit", "period_end"]
    assert [(t["entry_k"], t["exit_k"]) for t in tally.trips] == [(1, 3), (5, 7)]
    assert sum(t["pnl"] for t in tally.trips) == pytest.approx(tally.pnl)
    tally.finish(7)
    assert len(tally.trips) == 2                                              # nothing open, nothing added


def _prices(n_days: int = 1500, seed: int = 9) -> tuple[pd.DataFrame, dict]:
    p1 = generate_pair("stable", seed=1, n_days=n_days).prices.rename(columns={"A": "A1", "B": "B1"})
    p2 = generate_pair("stable", seed=2, n_days=n_days).prices.rename(columns={"A": "A2", "B": "B2"})
    rng = np.random.default_rng(seed)
    noise = pd.DataFrame(50 * np.exp(np.cumsum(rng.normal(0, 0.015, (n_days, 2)), axis=0)), index=p1.index, columns=["R1", "R2"])
    p2.index = p1.index
    prices = pd.concat([p1, p2, noise], axis=1)
    return prices, dict.fromkeys(prices.columns, "g")


def test_trips_add_up_to_the_pair_returns_and_the_new_options_leave_the_default_alone():
    prices, groups = _prices()
    kw = {"formation_days": 252, "trading_days": 63, "top_k": 2, "max_pairs_per_stock": 1,
          "selector": distance_selector(groups, top_k=2, max_pairs_per_stock=1)}
    plain = run_pair_portfolio(prices, groups, **kw)
    beta = run_pair_portfolio(prices, groups, ledger=True, leg_mode="beta", **kw)
    pd.testing.assert_frame_equal(plain.weights, beta.weights)
    assert plain.trips.empty and len(beta.trips) > 0
    per_pair = beta.trips.groupby(["period_start", "a", "b"])["pnl"].sum()
    for row in beta.ledger.itertuples():
        assert per_pair.get((row.period_start, row.a, row.b), 0.0) == pytest.approx(row.pnl)
    assert (beta.trips["days"] >= 0).all() and set(beta.trips["reason"]) <= {"exit", "period_end", "stop", "risk_exit", "delisted"}
    assert (beta.trips["converged"] == (beta.trips["reason"] == "exit")).all()

    equal = run_pair_portfolio(prices, groups, ledger=True, leg_mode="equal", **kw)
    held = equal.weights.ffill().fillna(0.0)
    open_rows = held[(held.abs().sum(axis=1) > 0)]
    assert len(open_rows)
    # distance pairs have a hedge ratio of 1, so both leg modes put the same dollars in each leg
    pd.testing.assert_frame_equal(held, beta.weights.ffill().fillna(0.0))


def test_the_dependent_stock_can_be_swapped_and_the_index_is_tested_as_well():
    prices, groups = _prices(756)
    log_px = np.log(prices)
    base = cointegration_pvalues(log_px, groups)
    rev = cointegration_pvalues(log_px, groups, direction="reverse")
    best = cointegration_pvalues(log_px, groups, direction="min_p")
    index = cointegration_pvalues(log_px, groups, test_input="index")
    assert len(base) == len(rev) == len(best) == len(index)
    # the reverse test names the other stock first, and reports a (usually slightly) different p-value
    pair = {frozenset(x): p for x, p in zip(zip(base["a"], base["b"]), base["pvalue"], strict=True)}
    assert all(r.a > r.b for r in rev.itertuples())
    assert any(abs(pair[frozenset((r.a, r.b))] - r.pvalue) > 1e-9 for r in rev.itertuples())
    low = {frozenset((r.a, r.b)): r.pvalue for r in base.itertuples()}
    low_rev = {frozenset((r.a, r.b)): r.pvalue for r in rev.itertuples()}
    assert all(r.pvalue == pytest.approx(min(low[frozenset((r.a, r.b))], low_rev[frozenset((r.a, r.b))])) for r in best.itertuples())
    assert not np.allclose(base["pvalue"], index["pvalue"])
    with pytest.raises(ValueError):
        cointegration_pvalues(log_px, groups, direction="both")
    with pytest.raises(ValueError):
        cointegration_pvalues(log_px, groups, test_input="returns")


def test_a_pair_filter_and_a_half_life_ranking_change_who_is_chosen():
    prices, groups = _prices(756)
    log_px = np.log(prices)
    loose = {"max_pvalue": 1.0, "half_life_range": (0.0, np.inf), "top_k": 5, "max_pairs_per_stock": 5}
    plain = select_pairs(log_px, groups, **loose)
    kept = select_pairs(log_px, groups, pair_filter=lambda p: p.std > plain["std"].median(), **loose)
    assert (kept["std"] > plain["std"].median()).all() and len(kept) == 5
    fast = select_pairs(log_px, groups, rank_by="half_life", **loose)
    assert fast["half_life"].is_monotonic_increasing
    with pytest.raises(ValueError):
        select_pairs(log_px, groups, rank_by="fame", **loose)


def test_ssd_then_eg_tests_only_the_closest_pairs():
    prices, groups = _prices(756)
    log_px = np.log(prices)
    close = distance_selector(groups, top_k=3, max_pairs_per_stock=10**9)(log_px)
    pick = ssd_then_eg_selector(groups, prefilter=3, max_pvalue=1.0, half_life_range=(0.0, np.inf), top_k=20,
                                max_pairs_per_stock=10)(log_px)
    assert {frozenset(x) for x in zip(pick["a"], pick["b"], strict=True)} <= {frozenset(x) for x in zip(close["a"], close["b"], strict=True)}
    assert pick["pvalue"].notna().all() and (pick["pvalue"] <= 1).all()          # cointegration p-values, not distances
    with pytest.raises(ValueError):
        ssd_then_eg_selector(groups, prefilter=0)


# ------------------------------------------------------------------ trade statistics


def test_the_trade_summary_splits_converged_from_the_rest():
    t = _trips([
        ("2020-01-01", "A", "B", "g", 0, "2020-01-02", "2020-01-12", 10, 0.010, "exit"),
        ("2020-01-01", "A", "B", "g", 20, "2020-02-01", "2020-02-11", 10, 0.001, "exit"),
        ("2020-01-01", "C", "D", "g", 30, "2020-02-10", "2020-03-20", 40, -0.020, "period_end"),
        ("2020-01-01", "E", "F", "g", 10, "2020-01-15", "2020-01-20", 5, -0.030, "risk_exit"),
    ])
    s = trip_summary(t, cost_rate=0.001, period_days=63)
    assert s["trips"] == 4 and s["converged"]["share"] == 0.5
    assert s["converged"]["days_mean"] == 10 and s["not_converged"]["days_median"] == 22.5
    assert s["converged"]["profitable_gross"] == 1.0 and s["converged"]["profitable_net"] == 0.5     # 0.001 - 0.002 < 0
    assert s["reasons"]["period_end"] == 0.25 and s["reasons"]["stop"] == 0
    assert s["gross_total"] == pytest.approx(-0.039) and s["net_total"] == pytest.approx(-0.039 - 4 * 0.002)
    assert trip_summary(t.iloc[:0])["trips"] == 0


def test_what_happens_to_trades_that_are_still_open_when_the_period_ends():
    t = _trips([
        ("2020-01-01", "A", "B", "g", 40, "2020-03-01", "2020-03-31", 20, -0.01, "period_end"),
        ("2020-01-01", "C", "D", "g", 40, "2020-03-01", "2020-03-31", 20, -0.01, "period_end"),
        ("2020-04-01", "B", "A", "g", 0, "2020-04-01", "2020-04-10", 9, 0.02, "exit"),
    ])
    selections = pd.DataFrame({"period_start": pd.to_datetime(["2020-01-01"] * 2 + ["2020-04-01"]),
                               "a": ["A", "C", "B"], "b": ["B", "D", "A"]})
    fate = forced_close_fate(t, selections)
    assert fate == {"trips": 2, "again": 0.5, "again_day_one": 0.5}              # pair order does not matter
    assert selection_persistence(selections) == 0.5


def test_negative_hedge_ratios_are_counted():
    sel = pd.DataFrame({"period_start": pd.to_datetime(["2020-01-01"] * 2 + ["2020-04-01"] * 2),
                        "a": list("ACEG"), "b": list("BDFH"), "beta": [0.8, -0.2, 1.1, 0.9]})
    out = negative_beta(sel)
    assert out["negative"] == 0.25 and out["periods_with_any"] == 0.5


def test_the_yearly_trade_count_trend_is_scaled_to_a_year():
    periods = pd.date_range("2013-01-01", periods=40, freq="QS")
    rows = []
    for i, p in enumerate(periods):
        for k in range(10 - i // 8):                                          # fewer trades every two years
            rows.append((p, "A", "B", "g", 0, p, p, 1, 0.0, "exit"))
    out = trips_trend(_trips(rows), pd.Index(periods), 63)
    assert out["mean"] == pytest.approx(8 * 4.0, rel=0.2)
    assert out["slope"] < 0 and out["ci"][1] < 0
    assert set(out["per_year"]) == {str(y) for y in range(2013, 2023)}


# ------------------------------------------------------------------ distribution, drawdown and crises


def test_the_risk_table_reads_the_shape_of_returns():
    rng = np.random.default_rng(1)
    idx = pd.bdate_range("2015-01-01", periods=2000)
    normal = pd.Series(rng.normal(0.0004, 0.01, len(idx)), index=idx)
    out = risk_table(normal)
    assert abs(out["daily"]["skew"]) < 0.3 and abs(out["daily"]["kurtosis"]) < 0.6 and out["daily"]["jb_p"] > 0.01
    assert out["omega"] > 1 and out["sortino"] > out["sharpe"] * 0.9 and out["max_drawdown"] < 0
    spiky = normal.copy()
    spiky.iloc[::50] = 0.08                                                   # occasional large gains: positive skew, fat tails
    skewed = risk_table(spiky)
    assert skewed["daily"]["skew"] > 1 and skewed["daily"]["jb_p"] < 1e-6 and skewed["monthly"]["n"] > 50
    assert math.isnan(risk_table(pd.Series(0.0, index=idx))["omega"])                                        # no crash


def test_the_worst_drawdown_is_located_and_its_trades_are_listed():
    idx = pd.bdate_range("2020-01-01", periods=10)
    r = pd.Series([0.01, 0.01, -0.05, -0.05, 0.0, 0.02, 0.02, 0.05, 0.05, 0.0], index=idx)
    d = drawdown_detail(r)
    assert d["peak"] == str(idx[1].date()) and d["trough"] == str(idx[3].date()) and d["days_down"] == 2
    assert d["recovered"] is not None and d["depth"] == pytest.approx(0.95**2 - 1)
    t = _trips([("2020-01-01", "A", "B", "tech", 2, idx[2], idx[5], 3, -0.04, "period_end"),
                ("2020-01-01", "C", "D", "bank", 0, idx[0], idx[1], 1, 0.03, "exit"),
                ("2020-01-01", "E", "F", "tech", 3, idx[3], idx[4], 1, -0.01, "stop")])
    src = drawdown_sources(t, str(idx[1].date()), str(idx[3].date()))
    assert src["trips"] == 3 and src["worst"][0]["pair"] == "A/B" and src["groups"][0]["group"] == "tech"


def test_a_rolling_sharpe_needs_five_years_and_the_crisis_flags_come_from_the_market():
    idx = pd.bdate_range("2010-01-01", periods=252 * 7)
    rng = np.random.default_rng(2)
    r = pd.Series(rng.normal(0.0005, 0.005, len(idx)), index=idx)
    roll = rolling_sharpe(r)
    assert len(roll["points"]) > 20 and roll["min"] <= roll["last"] <= roll["max"]
    assert rolling_sharpe(r.iloc[:300])["points"] == []

    spy = pd.Series(rng.normal(0.0004, 0.003, len(idx)), index=idx)      # calm: no 10% fall by chance
    spy.iloc[1000:1040] = -0.01                                               # a 40-day slide of about a third
    flags = spy_flags(spy)
    assert flags["drawdown"].iloc[1040:1100].any() and not flags["drawdown"].iloc[:900].any()
    assert flags["volatility"].mean() == pytest.approx(0.1, abs=0.03)
    inside = flag_stats(r, flags["drawdown"])
    assert inside["inside"]["days"] + inside["outside"]["days"] == len(r)

    cal = window_flags(idx, {"x": ("2010-02-01", "2010-02-28")})
    assert cal.sum() == len(pd.bdate_range("2010-02-01", "2010-02-28"))
    trips = _trips([("2010-01-01", "A", "B", "g", 0, idx[10], idx[20], 10, 0.01, "exit"),
                    ("2010-01-01", "C", "D", "g", 0, idx[1500], idx[1510], 10, -0.01, "period_end")])
    both = trips_by_flag(trips, flags["drawdown"])
    assert both["inside"]["trips"] + both["outside"]["trips"] == 2


def test_idle_capital_earns_the_risk_free_rate():
    idx = pd.bdate_range("2020-01-01", periods=500)
    weights = pd.DataFrame({"A": 0.25, "B": -0.25}, index=idx)               # half the capital in use
    net = pd.Series(0.0002, index=idx)
    rf = pd.Series(0.04 / 252, index=idx)
    c = cash_interest(weights, net, rf)
    assert c["idle"] == pytest.approx(0.5, abs=0.01) and c["avg_rf"] == pytest.approx(0.04)
    assert c["extra"] == pytest.approx(0.02, abs=0.002)
    assert c["annual_return_with_cash"] == pytest.approx(c["annual_return"] + c["extra"])
    assert c["over_rf"] == pytest.approx(c["annual_return_with_cash"] - 0.04)


def test_a_flat_or_copied_series_is_skipped_instead_of_crashing_the_test():
    prices, groups = _prices(756)
    prices = prices.copy()
    prices["FLAT"] = 50.0                                                    # a stock that never moved in the window
    prices["COPY"] = prices["R1"] * 2.0                                      # an exact copy of another one, up to scale
    groups = dict.fromkeys(prices.columns, "g")
    tested = cointegration_pvalues(np.log(prices), groups, max_return_corr=1.0)
    assert tested["pvalue"].between(0, 1).all()
    assert "FLAT" not in set(tested["a"]) | set(tested["b"])
    pairs = {frozenset(x) for x in zip(tested["a"], tested["b"], strict=True)}
    assert frozenset(("R1", "COPY")) not in pairs
    for direction in ("reverse", "min_p"):
        assert len(cointegration_pvalues(np.log(prices), groups, max_return_corr=1.0, direction=direction)) == len(tested)
