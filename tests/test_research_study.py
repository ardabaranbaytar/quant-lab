import json

import numpy as np
import pandas as pd
import pytest

from quantlab.engine import run_backtest
from studies.research_extended import jsonable, net_sharpe, period_ends, sliced


def test_jsonable_turns_nan_and_numpy_into_strict_json():
    doc = {"a": np.float64(0.123456789), "b": float("nan"), "c": [np.int64(3), float("inf")], "d": (1, 2), "e": np.bool_(True)}
    out = jsonable(doc)
    assert out == {"a": 0.12346, "b": None, "c": [3, None], "d": [1, 2], "e": True}
    json.dumps(out, allow_nan=False)                      # must not raise


def test_a_sliced_result_keeps_every_series_aligned(prices):
    w = pd.DataFrame(np.nan, index=prices.index, columns=prices.columns)
    w.iloc[5] = [0.4, -0.4, 0.0, 0.0]
    w.iloc[300] = [-0.2, 0.2, 0.3, -0.3]
    bt = run_backtest(prices, w, cost_rate=0.001, attribution=True)
    cut = prices.index[400]
    s = sliced(bt, cut)
    assert s.net_returns.index[0] == cut and s.gross_returns.index.equals(s.net_returns.index)
    for part in (s.weights, s.turnover, s.costs, s.long_returns, s.short_returns, s.asset_returns):
        assert part is not None and part.index.equals(s.net_returns.index)
    assert net_sharpe(bt, cut) == pytest.approx(net_sharpe(s, cut))


def test_period_ends_map_each_period_start_to_its_last_trading_day():
    idx = pd.bdate_range("2020-01-01", periods=20)
    ends = period_ends(idx, formation=5, trading=6)
    assert list(ends) == [idx[5], idx[11], idx[17]]
    assert ends[idx[5]] == idx[10] and ends[idx[11]] == idx[16] and ends[idx[17]] == idx[19]
