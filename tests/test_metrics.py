import numpy as np
import pandas as pd
import pytest

from quantlab.metrics import performance_summary, sharpe_interval


def _returns(mean: float, n: int = 1500, seed: int = 0) -> pd.Series:
    rng = np.random.default_rng(seed)
    return pd.Series(rng.normal(mean, 0.01, n), index=pd.bdate_range("2013-01-01", periods=n))


def test_interval_surrounds_the_point_estimate():
    r = _returns(0.0005)
    lo, hi = sharpe_interval(r)
    assert lo < performance_summary(r)["sharpe"] < hi


def test_noise_with_no_edge_straddles_zero():
    lo, hi = sharpe_interval(_returns(0.0))
    assert lo < 0 < hi


def test_a_real_edge_stays_above_zero():
    lo, _ = sharpe_interval(_returns(0.002))
    assert lo > 0


def test_more_history_narrows_the_interval():
    short_lo, short_hi = sharpe_interval(_returns(0.0005, n=500))
    long_lo, long_hi = sharpe_interval(_returns(0.0005, n=3000))
    assert long_hi - long_lo < short_hi - short_lo


def test_same_seed_same_interval():
    r = _returns(0.0003)
    assert sharpe_interval(r, seed=7) == sharpe_interval(r, seed=7)


def test_a_strategy_that_never_trades_has_no_interval():
    lo, hi = sharpe_interval(pd.Series(0.0, index=pd.bdate_range("2013-01-01", periods=300)))
    assert np.isnan(lo) and np.isnan(hi)


def test_too_short_a_series_is_rejected():
    with pytest.raises(ValueError, match="at least"):
        sharpe_interval(_returns(0.0, n=30))
