"""Pastor-Stambaugh liquidity factor, and the monthly regression that uses it.

Data: the authors' monthly series (JPE 2003, updated by them), a plain-text file on Robert Stambaugh's page at
Wharton. Columns: month (YYYYMM), level of aggregate liquidity, innovation in aggregate liquidity (the non-traded
factor) and the traded liquidity factor LIQ_V (the return on a 10-1 portfolio sorted on liquidity betas). -99 marks a
missing value. Lines that start with ``%`` are comments; the parser reads only lines that start with a six-digit month.

The series is monthly, so the regression is monthly too: daily strategy and factor returns are compounded to months.
"""

from __future__ import annotations

import re
from collections.abc import Sequence
from pathlib import Path
from typing import cast

import pandas as pd
import statsmodels.api as sm

LIQUIDITY_URL = "https://faculty.wharton.upenn.edu/wp-content/uploads/2016/11/liq_data_1962_2025.txt"
CACHE_DIR = Path(".cache/factors")
CACHE_NAME = "liq.txt"
MAX_BYTES = 1_000_000  # the real file is about 37 kB
MISSING = -99.0
COLUMNS = ["LIQ_LEVEL", "LIQ_INNOV", "LIQ_V"]
FF_FACTORS = ["Mkt-RF", "SMB", "HML", "RMW", "CMA", "MOM"]

_ROW = re.compile(r"^\s*(\d{6})\s+(.*)$")


def parse_liquidity(text: str) -> pd.DataFrame:
    """Monthly liquidity series (PeriodIndex) with LIQ_LEVEL, LIQ_INNOV and LIQ_V; -99 becomes NaN."""
    months: list[str] = []
    rows: list[list[float]] = []
    for line in text.splitlines():
        m = _ROW.match(line)
        if not m:
            continue
        values: list[float] = []
        for token in m.group(2).split()[: len(COLUMNS)]:
            try:
                values.append(float(token))
            except ValueError:
                values.append(float("nan"))
        values += [float("nan")] * (len(COLUMNS) - len(values))
        months.append(m.group(1))
        rows.append(values)
    if not rows:
        raise ValueError("not a Pastor-Stambaugh liquidity file: no rows that start with a YYYYMM month")
    frame = pd.DataFrame(rows, columns=COLUMNS, index=pd.PeriodIndex(pd.to_datetime(months, format="%Y%m"), freq="M"))
    return frame.where(frame != MISSING)


def _fetch() -> str:
    import time

    import requests

    for attempt in range(3):
        try:
            res = requests.get(LIQUIDITY_URL, timeout=30, allow_redirects=False,
                               headers={"User-Agent": "quant-lab research (educational)"})
            res.raise_for_status()
            break
        except requests.RequestException:
            if attempt == 2:
                raise
            time.sleep(5 * (attempt + 1))
    if res.status_code != 200 or len(res.content) > MAX_BYTES:
        raise ValueError("unexpected response for the liquidity file")
    return res.content.decode("ascii", errors="replace")


def load_liquidity(cache_dir: Path | str | None = CACHE_DIR, refresh: bool = False) -> pd.DataFrame:
    path = Path(cache_dir) / CACHE_NAME if cache_dir else None
    if path is not None and path.exists() and not refresh:
        return parse_liquidity(path.read_text(encoding="ascii", errors="replace"))
    text = _fetch()
    frame = parse_liquidity(text)  # parse before caching, so a wrong file is never kept
    if path is not None:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="ascii", newline="\n")
    return frame


def monthly_compound(x: pd.Series | pd.DataFrame) -> pd.Series | pd.DataFrame:
    """Daily returns compounded to calendar months (PeriodIndex)."""
    period = pd.DatetimeIndex(x.index).to_period("M")
    return (1 + x).groupby(period).prod() - 1


def liquidity_regression(
    returns: pd.Series,
    daily_factors: pd.DataFrame,
    liquidity: pd.DataFrame,
    use: Sequence[str] = FF_FACTORS,
    lags: int = 3,
) -> dict | None:
    """Monthly strategy return on the Fama-French five, momentum and the traded liquidity factor (LIQ_V).

    Newey-West (HAC) standard errors. ``None`` when fewer than 36 months overlap or the strategy never moves.
    """
    y = cast(pd.Series, monthly_compound(returns.dropna())).rename("y")
    factors = cast(pd.DataFrame, monthly_compound(daily_factors[list(use)].dropna()))
    data = pd.concat([y, factors, liquidity["LIQ_V"]], axis=1, join="inner").dropna()
    cols = [*use, "LIQ_V"]
    if len(data) < 36 or not data["y"].std() > 0:
        return None
    fit = sm.OLS(data["y"], sm.add_constant(data[cols])).fit(cov_type="HAC", cov_kwds={"maxlags": lags})
    return {
        "alpha_annual": float(fit.params["const"] * 12),
        "alpha_t": float(fit.tvalues["const"]),
        "betas": {f: {"beta": float(fit.params[f]), "t": float(fit.tvalues[f])} for f in cols},
        "r2": float(fit.rsquared),
        "n_obs": len(data),
        "from": str(data.index[0]),
        "to": str(data.index[-1]),
    }
