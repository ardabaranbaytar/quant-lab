"""Is a series drifting over time? One trend test for every question of that kind on the Research page."""

from __future__ import annotations

from typing import Any

import numpy as np
import pandas as pd
import statsmodels.api as sm

MIN_TREND_POINTS = 8


def year_fraction(dates: pd.Index) -> np.ndarray:
    d = pd.DatetimeIndex(dates)
    return (d.year + (d.dayofyear - 1) / 365.25).to_numpy(dtype=float)


def trend(values: pd.Series, per_year: float = 1.0) -> dict[str, Any] | None:
    """Slope per year of a series sampled every period, with a 95% interval that allows for serial correlation.

    Regression on time with AR(1) errors (iterated feasible GLS, t distribution); ``None`` when the series is
    too short or never varies. ``per_year`` rescales the slope (``100`` turns a share into percentage points).
    Simulated on pure noise with 52 points, a nominal 5% test rejects 5% of the time (iid) and 8% (AR(1) = 0.5);
    with 24 points 8% and 15%. Plain OLS rejects 24% under AR(1) = 0.5 and Newey-West (HAC) 10-20%, so
    those are not used. Still a rough guide on a few dozen points.
    """
    clean = values.dropna()
    y = clean.to_numpy(dtype=float)
    if len(clean) < MIN_TREND_POINTS or np.ptp(y) == 0:
        return None
    x = sm.add_constant(year_fraction(clean.index))
    fit = sm.GLSAR(y, x, rho=1).iterative_fit(maxiter=5)
    lo, hi = fit.conf_int()[1]
    return {"slope": float(fit.params[1]) * per_year, "ci": [float(lo) * per_year, float(hi) * per_year],
            "p": float(fit.pvalues[1]), "points": len(clean)}
