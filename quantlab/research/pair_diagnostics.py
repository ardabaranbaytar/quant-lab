"""Which pairs work, and why: questions asked of a pair ledger (``run_pair_portfolio(..., ledger=True)``).

A ledger row is one pair in one trading period. The outcome of a row is its gross return on its own
capital (``pnl``), whether it traded, and whether it came back to its mean (``converged``).
Everything here treats periods as the unit of independence: averages of per-period rank correlations,
regressions with standard errors clustered by period. Nothing is tuned; every function reports what it
finds and how many observations that rests on.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping, Sequence
from itertools import pairwise
from typing import Any

import numpy as np
import pandas as pd
import statsmodels.api as sm

from quantlab.research.pair_groups import GROUPS, classify

NAN = float("nan")


def with_outcomes(ledger: pd.DataFrame) -> pd.DataFrame:
    """The ledger plus ``traded``, ``converged`` and ``never_back`` flags."""
    traded = ledger["entries"] > 0
    converged = ledger["convergences"] > 0
    return ledger.assign(traded=traded, converged=converged, never_back=traded & ~converged)


def within_period_rank(ledger: pd.DataFrame, column: str, ascending: bool = True) -> pd.Series:
    """Rank of each pair among the pairs of its own period, 1 = first (ties share the average rank)."""
    return ledger.groupby("period_start")[column].rank(method="average", ascending=ascending)


def _bin_row(part: pd.DataFrame, lo: float, hi: float) -> dict[str, Any]:
    traded = part[part["traded"]]
    return {
        "lo": lo, "hi": hi, "pairs": len(part),
        "traded": float(part["traded"].mean()) if len(part) else NAN,
        "converged": float(traded["converged"].mean()) if len(traded) else NAN,   # of the pairs that traded
        "pnl": float(part["pnl"].mean()) if len(part) else NAN,
    }


def value_bins(ledger: pd.DataFrame, column: str, edges: Sequence[float]) -> list[dict[str, Any]]:
    """Outcomes by bins of a value, ``edges`` closing the last bin with infinity: ``[e0, e1)``, ``[e1, e2)``, ..."""
    frame = with_outcomes(ledger)
    bounds = [*edges, np.inf]
    return [_bin_row(frame[(frame[column] >= lo) & (frame[column] < hi)], lo, hi)
            for lo, hi in pairwise(bounds)]


def rank_bins(ledger: pd.DataFrame, column: str, edges: Sequence[int]) -> list[dict[str, Any]]:
    """Outcomes by within-period rank of a value (1 = smallest): ``edges`` are the first rank of each bin."""
    frame = with_outcomes(ledger).assign(rank=within_period_rank(ledger, column))
    bounds = [*edges, np.inf]
    return [_bin_row(frame[(frame["rank"] >= lo) & (frame["rank"] < hi)], lo, hi)
            for lo, hi in pairwise(bounds)]


def rank_ic(ledger: pd.DataFrame, column: str, outcome: str = "pnl", traded_only: bool = False,
            min_pairs: int = 10) -> dict[str, Any]:
    """Average over periods of the Spearman correlation between a value and an outcome, and its t-statistic.

    Each period counts once however many pairs it holds, so 40,000 pair-periods do not pass for 40,000
    independent observations. ``traded_only`` keeps the pairs that opened a trade (to ask "which of the
    pairs that trade come back?").
    """
    frame = with_outcomes(ledger)
    if traded_only:
        frame = frame[frame["traded"]]
    ics: list[float] = []
    for _, g in frame.groupby("period_start"):
        g = g[[column, outcome]].astype(float).dropna()
        if len(g) >= min_pairs and g[column].nunique() > 1 and g[outcome].nunique() > 1:
            ics.append(float(g[column].corr(g[outcome], method="spearman")))
    if len(ics) < 3:
        return {"ic": NAN, "t": NAN, "periods": len(ics)}
    arr = np.asarray(ics)
    return {"ic": float(arr.mean()), "t": float(arr.mean() / (arr.std(ddof=1) / np.sqrt(len(arr)))), "periods": len(arr)}


def cross_section(ledger: pd.DataFrame, regressors: Iterable[str], outcome: str = "pnl") -> dict[str, Any]:
    """Outcome on several criteria at once, each as a within-period percentile rank in standard deviations.

    A coefficient reads "what the outcome does when a pair moves one standard deviation up the ranking of
    that criterion, holding the others fixed". Standard errors are clustered by period.
    """
    names = list(regressors)
    frame = with_outcomes(ledger)
    ranks = pd.DataFrame({n: frame.groupby("period_start")[n].rank(pct=True) for n in names})
    ranks = (ranks - ranks.mean()) / ranks.std(ddof=0)
    keep = ranks.notna().all(axis=1) & frame[outcome].notna()
    if keep.sum() < 30:
        return {"n": int(keep.sum()), "periods": 0, "r2": NAN, "coefs": {}}
    codes = pd.factorize(frame.loc[keep, "period_start"])[0]
    fit = sm.OLS(frame.loc[keep, outcome].astype(float), sm.add_constant(ranks[keep])).fit(
        cov_type="cluster", cov_kwds={"groups": codes})
    return {"n": int(keep.sum()), "periods": int(codes.max() + 1), "r2": float(fit.rsquared),
            "coefs": {n: {"coef": float(fit.params[n]), "t": float(fit.tvalues[n])} for n in names}}


def shift_share(a: pd.DataFrame, b: pd.DataFrame) -> dict[str, Any]:
    """Why does the return per pair differ between two sets of pair-periods?

    The mean return per pair is the sum over the four groups of (share of pairs in the group) x (mean
    return of a pair in it). Between ``a`` and ``b`` the change splits exactly into

    ``mix``   more or fewer pairs landing in each group, at the groups' average returns (the share of
              pairs that never come back moving: the arbitrage-risk side)
    ``rate``  the pairs of a group earning more or less, at the groups' average shares (what a converging
              or a failing pair is worth: the efficiency side)

    A group empty in one set contributes only mix. This is a plain two-way decomposition, not the one
    in any particular paper.
    """
    ga, gb = classify(a), classify(b)
    out: dict[str, Any] = {"a": float(a["pnl"].mean()), "b": float(b["pnl"].mean()), "groups": {}}
    mix = rate = 0.0
    for g in GROUPS:
        sa, sb = float((ga == g).mean()), float((gb == g).mean())
        pa = float(a.loc[ga == g, "pnl"].mean()) if sa else NAN
        pb = float(b.loc[gb == g, "pnl"].mean()) if sb else NAN
        pa, pb = (pb if np.isnan(pa) else pa), (pa if np.isnan(pb) else pb)
        if np.isnan(pa):                      # empty in both
            pa = pb = 0.0
        g_mix, g_rate = (sb - sa) * (pa + pb) / 2, (sa + sb) / 2 * (pb - pa)
        mix, rate = mix + g_mix, rate + g_rate
        out["groups"][g] = {"share_a": sa, "share_b": sb, "pnl_a": pa, "pnl_b": pb, "mix": g_mix, "rate": g_rate}
    out.update(total=out["b"] - out["a"], mix=mix, rate=rate)
    return out


def sector_volatility(ledger: pd.DataFrame, outcome: str = "pnl", column: str = "sector_vol", bins: int = 5) -> dict[str, Any]:
    """Does the return rise and then fall with the volatility of the pair's sector (an inverted U)?

    Pairs sorted into ``bins`` equal-count groups of sector volatility, and a quadratic fit of the
    outcome on volatility with standard errors clustered by period. An inverted U needs a negative
    squared term, significant (|t| > 2), with its peak inside the range of volatilities seen.
    """
    frame = ledger.dropna(subset=[column, outcome])
    if len(frame) < 30 or frame[column].nunique() < bins:
        return {"n": len(frame), "bins": [], "quadratic": None, "inverted_u": False}
    cut = pd.qcut(frame[column], bins, duplicates="drop")
    table = [{"lo": float(k.left), "hi": float(k.right), "pairs": len(g), "pnl": float(g[outcome].mean())}
             for k, g in frame.groupby(cut, observed=True)]
    x = frame[column].astype(float)
    design = sm.add_constant(pd.DataFrame({"vol": x, "vol2": x**2}))
    codes = pd.factorize(frame["period_start"])[0]
    fit = sm.OLS(frame[outcome].astype(float), design).fit(cov_type="cluster", cov_kwds={"groups": codes})
    b1, b2 = float(fit.params["vol"]), float(fit.params["vol2"])
    peak = -b1 / (2 * b2) if b2 else NAN
    inverted = bool(b2 < 0 and abs(float(fit.tvalues["vol2"])) > 2 and float(x.min()) < peak < float(x.max()))
    return {"n": len(frame), "bins": table,
            "quadratic": {"linear": b1, "squared": b2, "t_squared": float(fit.tvalues["vol2"]), "peak": peak},
            "inverted_u": inverted}


def sub_industry_loss(ledger: pd.DataFrame, min_pairs: int = 30, draws: int = 2000, seed: int = 0,
                      shown: int = 6) -> dict[str, Any]:
    """Which sub-industries lose least when a pair that traded does not come back?

    Mean return of the never-came-back pair-periods by sub-industry (those with at least ``min_pairs``),
    best and worst. With a hundred sub-industries one is bound to look best, so the lead is compared
    with what random labels give: the labels are shuffled ``draws`` times among the same pair-periods and
    the share of shuffles whose best (worst) sub-industry does at least as well (as badly) is reported.
    """
    bad = with_outcomes(ledger)
    bad = bad[bad["never_back"]]
    counts = bad["group"].value_counts()
    keep = counts[counts >= min_pairs].index
    bad = bad[bad["group"].isin(keep)]
    if len(keep) < 5:
        return {"groups": len(keep), "best": [], "worst": [], "p_best": NAN, "p_worst": NAN}
    means = bad.groupby("group")["pnl"].mean().sort_values(ascending=False)
    rng = np.random.default_rng(seed)
    labels, pnl = bad["group"].to_numpy(), bad["pnl"].to_numpy()
    codes = pd.factorize(labels)[0]
    sizes = np.bincount(codes)
    best_sim, worst_sim = np.empty(draws), np.empty(draws)
    for d in range(draws):
        sums = np.bincount(rng.permutation(codes), weights=pnl, minlength=len(sizes))
        mean = sums / sizes
        best_sim[d], worst_sim[d] = mean.max(), mean.min()
    row = lambda name: {"group": str(name), "pnl": float(means[name]), "pairs": int(counts[name])}
    return {"groups": len(keep), "pairs": len(bad), "best": [row(n) for n in means.index[:shown]],
            "worst": [row(n) for n in means.index[::-1][:shown]],
            "p_best": float((best_sim >= means.iloc[0]).mean()), "p_worst": float((worst_sim <= means.iloc[-1]).mean())}


def monthly_returns(r: pd.Series) -> pd.Series:
    """Compounded return of each calendar month, indexed by month."""
    monthly = (1 + r).groupby(pd.DatetimeIndex(r.index).to_period("M")).prod() - 1
    return monthly


def regime_table(r: pd.Series, windows: Mapping[str, tuple[str, str]]) -> dict[str, dict[str, float]]:
    """Monthly return statistics in normal times and inside each named window (months touching the window).

    Per regime: months, mean, median, Sharpe (monthly mean over monthly standard deviation, times
    sqrt(12)) and the share of negative months.
    """
    monthly = monthly_returns(r)
    crisis: dict[str, pd.Series] = {}
    flagged = pd.Series(False, index=monthly.index)
    for name, (start, end) in windows.items():
        inside = pd.Series((monthly.index >= pd.Period(start, "M")) & (monthly.index <= pd.Period(end, "M")), index=monthly.index)
        crisis[name] = monthly[inside]
        flagged |= inside
    parts = {"normal": monthly[~flagged], **crisis}
    out: dict[str, dict[str, float]] = {}
    for name, m in parts.items():
        std = float(m.std()) if len(m) > 1 else NAN
        out[name] = {"months": float(len(m)), "mean": float(m.mean()) if len(m) else NAN,
                     "median": float(m.median()) if len(m) else NAN,
                     "sharpe": float(m.mean() / std * np.sqrt(12)) if std and std > 0 else NAN,
                     "negative": float((m < 0).mean()) if len(m) else NAN}
    return out
