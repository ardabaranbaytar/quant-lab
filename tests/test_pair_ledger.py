import numpy as np
import pandas as pd
import pytest

from quantlab.research.pair_groups import (
    GROUPS,
    classify,
    group_summary,
    overall,
    period_table,
    summarise,
    trend,
)
from quantlab.risk.monitor import NORMAL
from quantlab.risk.synthetic import generate_pair
from quantlab.strategies.pair_portfolio import PairTally, next_position, run_pair_portfolio
from quantlab.strategies.pair_selectors import distance_selector


def _drive(z: np.ndarray, ret_a: float, ret_b: float, beta: float = 1.0) -> tuple[PairTally, int]:
    """Run the real state machine over a z-score path and tally it, as run_pair_portfolio does."""
    tally, pos, armed = PairTally(), 0, True
    for k in range(len(z)):
        pos, armed, event = next_position(pos, armed, z[k], NORMAL, 2.0, 0.0, None)
        tally.step(k, pos, event, z, beta, ret_a, ret_b)
    return tally, pos


def test_a_tally_counts_round_trips_days_and_next_day_reversion():
    #              flat   short  hold  exit   flat  short  hold   hold(open)
    z = np.array([0.0,   2.5,   1.5,  -0.2,  0.0,  2.3,   2.4,   2.6])
    tally, pos = _drive(z, ret_a=0.01, ret_b=0.0)
    assert (tally.entries, tally.convergences, tally.forced_exits) == (2, 1, 0)
    assert tally.trip_days == [2]                               # opened on day 1, converged on day 3
    assert tally.days_in_trade == 5 and pos == -1               # days 1, 2, 5, 6, 7; still open at the end
    assert tally.reversions == pytest.approx([1.0, -0.1])       # |2.5| -> |1.5|, then |2.3| -> |2.4|
    assert tally.pnl == pytest.approx(5 * -0.005)               # short the rising leg A: -(0.01 - 0) / 2 a day


def test_forced_exits_are_not_convergences():
    z = np.array([0.0, 2.5, 2.6])
    tally = PairTally()
    tally.step(1, -1, "entry", z, 1.0, 0.0, 0.0)
    tally.step(2, 0, "risk_exit", z, 1.0, 0.0, 0.0)
    assert (tally.entries, tally.convergences, tally.forced_exits) == (1, 0, 1)
    assert tally.trip_days == []


def _book(seed: int = 9) -> tuple[pd.DataFrame, dict]:
    p1 = generate_pair("stable", seed=1, n_days=1500).prices.rename(columns={"A": "A1", "B": "B1"})
    rng = np.random.default_rng(seed)
    noise = pd.DataFrame(50 * np.exp(np.cumsum(rng.normal(0, 0.015, (1500, 2)), axis=0)),
                         index=p1.index, columns=["R1", "R2"])
    prices = pd.concat([p1, noise], axis=1)
    groups = dict.fromkeys(prices.columns, "g")
    kw = {"formation_days": 252, "trading_days": 63, "top_k": 1, "max_pairs_per_stock": 1,
          "selector": distance_selector(groups, top_k=1, max_pairs_per_stock=1)}
    return prices, {"groups": groups, **kw}


def test_the_ledger_does_not_change_the_portfolio_and_matches_the_book():
    prices, kw = _book()
    groups = kw.pop("groups")
    plain = run_pair_portfolio(prices, groups, **kw)
    logged = run_pair_portfolio(prices, groups, ledger=True, **kw)
    pd.testing.assert_frame_equal(plain.weights, logged.weights)
    assert plain.ledger.empty and len(logged.ledger) == len(logged.selections)

    book = logged.weights.ffill().abs().sum(axis=1) > 0
    for _, row in logged.ledger.iterrows():
        start = prices.index.get_loc(row["period_start"])
        assert row["days_in_trade"] == book.iloc[start : start + 63].sum()
    assert logged.ledger["entries"].sum() > 0                    # the synthetic pair really trades
    assert (logged.ledger["convergences"] <= logged.ledger["entries"]).all()
    assert (logged.ledger["formation_crossings"] > 0).all()


def _ledger(rows: list[tuple]) -> pd.DataFrame:
    cols = ["period_start", "entries", "convergences", "trip_days", "pnl", "reversion"]
    frame = pd.DataFrame(rows, columns=cols).assign(period_start=lambda d: pd.to_datetime(d["period_start"]))
    # an unconverged trade is still open when the period ends; a converged one took 10 days of 63
    return frame.assign(open_at_end=lambda d: (d["entries"] > 0) & (d["convergences"] == 0),
                        days_in_trade=lambda d: np.where(d["entries"] > 0, 10, 0))


def test_pairs_fall_into_four_groups_and_the_shares_add_up():
    ledger = _ledger([("2020-01-01", 0, 0, np.nan, 0.0, np.nan), ("2020-01-01", 1, 0, np.nan, -0.04, 0.2),
                      ("2020-01-01", 1, 1, 10.0, 0.03, 0.1), ("2020-01-01", 3, 2, 6.0, 0.05, -0.1)])
    assert classify(ledger).tolist() == list(GROUPS)
    row = period_table(ledger).iloc[0]
    assert [row[g] for g in GROUPS] == [0.25] * 4
    assert row["trips"] == 3 and row["trip_days"] == pytest.approx((10 * 1 + 6 * 2) / 3)
    assert overall(ledger)["pnl"] == pytest.approx(0.01)
    groups = group_summary(ledger)
    assert groups["no_convergence"]["pnl"] == pytest.approx(-0.04) and groups["no_convergence"]["still_open"] == 1.0
    assert groups["single"]["still_open"] == 0.0 and groups["no_trade"]["days_in_trade"] == 0


def test_a_trend_test_finds_a_real_slope_and_refuses_a_short_series():
    quarters = pd.date_range("2015-01-01", periods=24, freq="QS")
    rng = np.random.default_rng(0)
    rising = pd.Series(0.20 + 0.04 * np.arange(24) / 4 + rng.normal(0, 0.005, 24), index=quarters)
    fit = trend(rising, 100.0)
    assert fit is not None and fit["slope"] == pytest.approx(4.0, abs=0.5)    # 4 points a year
    assert fit["ci"][0] > 0 and fit["p"] < 0.01
    flat = pd.Series(np.random.default_rng(5).normal(0.2, 0.05, 24), index=quarters)
    flat_fit = trend(flat, 100.0)
    assert flat_fit is not None and flat_fit["ci"][0] < 0 < flat_fit["ci"][1]
    assert trend(rising.iloc[:5]) is None


def test_the_summary_is_plain_json_ready_numbers():
    quarters = pd.date_range("2018-01-01", periods=16, freq="QS")
    rows = [(q, 1, i % 2, 8.0 if i % 2 else np.nan, 0.01 * (i % 3 - 1), 0.1) for i, q in enumerate(quarters) for _ in range(3)]
    out = summarise(_ledger(rows))
    assert out["periods_per_year"] == pytest.approx(4, abs=0.1)
    assert set(out["groups"]) == set(GROUPS) and set(out["halves"]) == {"first", "second"}
    assert len(out["periods"]) == 16 and out["trend"]["no_convergence"] is not None
