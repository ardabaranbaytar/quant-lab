import numpy as np
import pandas as pd
import pytest

from quantlab.research.pastor import (
    liquidity_regression,
    load_liquidity,
    monthly_compound,
    parse_liquidity,
)

SAMPLE = (
    "% LIQUIDITY FACTORS OF PASTOR AND STAMBAUGH\r\n"
    "% Column 1: Month\r\n"
    "%\r\n"
    "% Month\tAgg Liq.\tInnov Liq (eq8)\tTraded Liq (LIQ_V)\r\n"
    "196208\t -0.01753789\t  0.00425841\t-99\r\n"
    "196209\t -0.00415731\t  0.01112344\t  0.02500000\r\n"
    "202512\t -0.04086720\t -0.00585127\t -0.03632675\t\r\n"
    "this line is not data 123456 and is ignored\r\n"
)


def test_the_liquidity_file_is_parsed_from_dated_rows_only():
    frame = parse_liquidity(SAMPLE)
    assert list(frame.columns) == ["LIQ_LEVEL", "LIQ_INNOV", "LIQ_V"]
    assert [str(p) for p in frame.index] == ["1962-08", "1962-09", "2025-12"]
    assert np.isnan(frame.loc[pd.Period("1962-08"), "LIQ_V"])                 # -99 is missing
    assert frame.loc[pd.Period("1962-09"), "LIQ_V"] == pytest.approx(0.025)
    assert frame.loc[pd.Period("2025-12"), "LIQ_INNOV"] == pytest.approx(-0.00585127)
    with pytest.raises(ValueError):
        parse_liquidity("% only comments\n")


def test_a_cached_file_is_read_without_the_network(tmp_path):
    (tmp_path / "liq.txt").write_text(SAMPLE, encoding="ascii")
    assert len(load_liquidity(tmp_path)) == 3


def test_daily_returns_are_compounded_to_months():
    idx = pd.bdate_range("2020-01-01", periods=45)
    r = pd.Series(0.001, index=idx)
    m = monthly_compound(r)
    assert str(m.index[0]) == "2020-01"
    assert m.iloc[0] == pytest.approx(1.001 ** int((idx.month == 1).sum()) - 1)


def test_the_monthly_regression_finds_a_known_loading_and_refuses_a_short_sample():
    rng = np.random.default_rng(3)
    days = pd.bdate_range("2012-01-02", "2019-12-31")
    factors = pd.DataFrame(rng.normal(0, 0.005, (len(days), 6)), index=days,
                           columns=["Mkt-RF", "SMB", "HML", "RMW", "CMA", "MOM"])
    months = pd.period_range("2012-01", "2019-12", freq="M")
    liq = pd.DataFrame({"LIQ_V": rng.normal(0, 0.03, len(months))}, index=months)
    monthly = monthly_compound(factors)
    target = 0.5 * liq["LIQ_V"].to_numpy() + rng.normal(0, 0.002, len(months))
    # spread each month's target evenly over its days, so the compounded month equals the target
    per_day = {p: (1 + t) ** (1 / (days.to_period("M") == p).sum()) - 1 for p, t in zip(months, target, strict=True)}
    returns = pd.Series([per_day[p] for p in days.to_period("M")], index=days)
    out = liquidity_regression(returns, factors, liq)
    assert out is not None and out["n_obs"] == len(months)
    assert out["betas"]["LIQ_V"]["beta"] == pytest.approx(0.5, abs=0.1) and abs(out["betas"]["LIQ_V"]["t"]) > 4
    assert abs(out["alpha_annual"]) < 0.05 and set(out["betas"]) == {*factors.columns, "LIQ_V"}
    assert liquidity_regression(returns.iloc[:300], factors, liq) is None
    assert liquidity_regression(pd.Series(0.0, index=days), factors, liq) is None
    assert len(monthly) == len(months)
