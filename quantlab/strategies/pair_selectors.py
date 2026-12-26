"""Pair-selection rules that plug into ``run_pair_portfolio(selector=...)``.

``distance_selector``  Gatev, Goetzmann & Rouwenhorst (2006): normalise every price to 1 at the start
                       of the formation window and take the pairs with the smallest sum of squared
                       differences. The spread is the gap between the two normalised log prices
                       (``beta = 1``, so legs are traded dollar for dollar), it is traded from zero
                       (``mean = 0``: the pair is expected to cross back, not to return to a
                       formation average) in units of its formation standard deviation, and no
                       cointegration test or half-life filter is involved.
``ssd_then_eg_selector``  The distance method as a pre-screen, Engle-Granger as the test: the ``prefilter`` pairs
                       with the smallest sum of squared differences are tested for cointegration, and
                       the ones that pass are ranked and capped like the plain cointegration rule.
``random_selector``    The same number of pairs drawn at random from the same candidates, with the
                       same spread model but no selection: the null that "choosing" pairs beats.
"""

from __future__ import annotations

from dataclasses import asdict

import numpy as np
import pandas as pd

from quantlab.strategies.pair_portfolio import (
    PAIR_COLUMNS,
    PairFilter,
    SelectedPair,
    Selector,
    _eg_pvalue,
    _half_life,
    select_pairs,
)


def _frame(pairs: list[SelectedPair]) -> pd.DataFrame:
    return pd.DataFrame([asdict(p) for p in pairs], columns=PAIR_COLUMNS)


def _candidates(
    cols: list[str], groups: dict[str, str], companies: dict[str, str] | None
) -> tuple[np.ndarray, np.ndarray]:
    """Index arrays (i, j) of every pair of columns in one group, share classes of one issuer excluded."""
    group = np.array([groups[c] for c in cols])
    ia, ib = np.triu_indices(len(cols), 1)
    keep = group[ia] == group[ib]
    if companies:
        issuer = np.array([companies.get(c, c) for c in cols])
        keep &= issuer[ia] != issuer[ib]
    return ia[keep], ib[keep]


def _distance_model(a: str, b: str, group: str, la: np.ndarray, lb: np.ndarray, score: float) -> SelectedPair | None:
    spread = (la - la[0]) - (lb - lb[0])
    std = float(spread.std())
    if not std > 1e-12:
        return None
    return SelectedPair(a=a, b=b, group=group, pvalue=score, half_life=_half_life(spread), beta=1.0,
                        alpha=float(la[0] - lb[0]), mean=0.0, std=std)


def _ols_model(a: str, b: str, group: str, la: np.ndarray, lb: np.ndarray) -> SelectedPair | None:
    beta, alpha = np.polyfit(lb, la, 1)
    resid = la - beta * lb - alpha
    std = float(resid.std())
    if not std > 1e-12:
        return None
    return SelectedPair(a=a, b=b, group=group, pvalue=float("nan"), half_life=_half_life(resid),
                        beta=float(beta), alpha=float(alpha), mean=float(resid.mean()), std=std)


def distance_selector(
    groups: dict[str, str],
    top_k: int = 20,
    max_pairs_per_stock: int = 2,
    rank_offset: int = 0,
    max_return_corr: float = 0.97,
    companies: dict[str, str] | None = None,
    pair_filter: PairFilter | None = None,
) -> Selector:
    """Gatev's distance method. ``pvalue`` of a chosen pair holds its sum of squared differences.

    ``pair_filter(pair)`` can reject a pair before it takes a place in the ranking.

    ``rank_offset`` skips that many pairs from the top of the ranking, to build the
    "pairs 101-120" portfolio Gatev compares with the top 20. Pairs whose daily returns
    correlate above ``max_return_corr`` (share classes) are skipped, as in the cointegration rule.
    """

    def select(log_px: pd.DataFrame) -> pd.DataFrame:
        cols = [c for c in log_px.columns if c in groups]
        if len(cols) < 2:
            return _frame([])
        lp = log_px[cols].to_numpy()
        norm = np.exp(lp - lp[0])
        gram = norm.T @ norm
        sq = np.diag(gram)
        ssd = sq[:, None] + sq[None, :] - 2 * gram
        with np.errstate(invalid="ignore", divide="ignore"):  # a flat price series has no correlation
            corr = np.corrcoef(np.diff(lp, axis=0), rowvar=False)
        ia, ib = _candidates(cols, groups, companies)
        used: dict[int, int] = {}
        chosen: list[SelectedPair] = []
        for k in np.argsort(ssd[ia, ib], kind="stable"):
            i, j = int(ia[k]), int(ib[k])
            if corr[i, j] > max_return_corr:
                continue
            if used.get(i, 0) >= max_pairs_per_stock or used.get(j, 0) >= max_pairs_per_stock:
                continue
            pair = _distance_model(cols[i], cols[j], groups[cols[i]], lp[:, i], lp[:, j], float(ssd[i, j]))
            if pair is None or (pair_filter is not None and not pair_filter(pair)):
                continue
            chosen.append(pair)
            used[i] = used.get(i, 0) + 1
            used[j] = used.get(j, 0) + 1
            if len(chosen) == rank_offset + top_k:
                break
        return _frame(chosen[rank_offset:])

    return select


def ssd_then_eg_selector(
    groups: dict[str, str],
    prefilter: int = 100,
    max_pvalue: float = 0.05,
    half_life_range: tuple[float, float] = (5, 60),
    top_k: int = 20,
    max_pairs_per_stock: int = 2,
    max_return_corr: float = 0.97,
    companies: dict[str, str] | None = None,
    rank_by: str = "pvalue",
    pair_filter: PairFilter | None = None,
) -> Selector:
    """Pre-screen by distance, then test for cointegration (the "SSD first, Engle-Granger second" pipeline).

    The ``prefilter`` closest pairs (smallest sum of squared differences of the normalised prices, no
    per-stock cap yet) are tested; the ones with p < ``max_pvalue`` and a half-life inside
    ``half_life_range`` are ranked by ``rank_by`` and capped like :func:`select_pairs`. The hedge ratio,
    mean and standard deviation come from the cointegration fit, not from the distance model.
    """
    if prefilter < 1:
        raise ValueError("the pre-screen must keep at least one pair")
    screen = distance_selector(groups, top_k=prefilter, max_pairs_per_stock=10**9, max_return_corr=max_return_corr,
                               companies=companies)

    def select(log_px: pd.DataFrame) -> pd.DataFrame:
        close = screen(log_px)
        if close.empty:
            return _frame([])
        rows = []
        for a, b, group in zip(close["a"], close["b"], close["group"]):
            first, second = sorted((str(a), str(b)))  # the same dependent stock as the plain cointegration rule
            rows.append((first, second, str(group), _eg_pvalue(log_px[first].to_numpy(), log_px[second].to_numpy())))
        tested = pd.DataFrame(rows, columns=["a", "b", "group", "pvalue"])
        return select_pairs(log_px, groups, max_pvalue, half_life_range, top_k, max_pairs_per_stock, max_return_corr,
                            companies, "none", tested, rank_by, pair_filter)

    return select


def random_selector(
    groups: dict[str, str],
    rng: np.random.Generator,
    model: str = "ols",
    top_k: int = 20,
    max_pairs_per_stock: int = 2,
    max_return_corr: float = 0.97,
    companies: dict[str, str] | None = None,
) -> Selector:
    """``top_k`` random same-group pairs, with the spread model of the method being compared.

    ``model="ols"`` fits hedge ratio and spread mean on the formation window (the cointegration
    rule's model); ``"distance"`` uses Gatev's normalised-price spread. Same share-class filter and
    per-stock cap as the real selection, but no significance test, no half-life filter, no ranking.
    """
    if model not in ("ols", "distance"):
        raise ValueError(f"unknown spread model '{model}' (use 'ols' or 'distance')")

    def select(log_px: pd.DataFrame) -> pd.DataFrame:
        cols = [c for c in log_px.columns if c in groups]
        if len(cols) < 2:
            return _frame([])
        lp = log_px[cols].to_numpy()
        rets = np.diff(lp, axis=0)
        ia, ib = _candidates(cols, groups, companies)
        used: dict[int, int] = {}
        chosen: list[SelectedPair] = []
        for k in rng.permutation(len(ia)):
            i, j = int(ia[k]), int(ib[k])
            if used.get(i, 0) >= max_pairs_per_stock or used.get(j, 0) >= max_pairs_per_stock:
                continue
            with np.errstate(invalid="ignore", divide="ignore"):
                too_close = np.corrcoef(rets[:, i], rets[:, j])[0, 1] > max_return_corr
            if too_close:
                continue
            group = groups[cols[i]]
            pair = (_ols_model(cols[i], cols[j], group, lp[:, i], lp[:, j]) if model == "ols"
                    else _distance_model(cols[i], cols[j], group, lp[:, i], lp[:, j], float("nan")))
            if pair is None:
                continue
            chosen.append(pair)
            used[i] = used.get(i, 0) + 1
            used[j] = used.get(j, 0) + 1
            if len(chosen) == top_k:
                break
        return _frame(chosen)

    return select
