"""Share classes of one company (GOOG/GOOGL, FOX/FOXA, NWS/NWSA) must never become a pair.

Two layers keep them out of every selection rule: the issuer name (``companies``) and, as a backstop
for classes the name table misses, a daily-return correlation above ``max_return_corr``.
"""

import numpy as np
import pandas as pd

from quantlab.strategies.pair_portfolio import cointegration_pvalues, select_pairs


def _log_prices(noise: float, n: int = 756, seed: int = 4) -> pd.DataFrame:
    """Three independent walks, plus Y: the first walk and a stationary gap of size ``noise``."""
    rng = np.random.default_rng(seed)
    walks = np.cumsum(rng.normal(0, 0.015, (n, 3)), axis=0) + 4.0
    frame = pd.DataFrame(walks, columns=["X", "U", "V"])
    frame["Y"] = frame["X"] + rng.normal(0, noise, n)
    return frame


def _pairs(frame: pd.DataFrame, **kw) -> set[frozenset[str]]:
    tested = cointegration_pvalues(frame, dict.fromkeys(frame.columns, "g"), **kw)
    return {frozenset(p) for p in zip(tested["a"], tested["b"])}


def test_the_issuer_name_removes_a_pair_even_when_their_returns_differ():
    frame = _log_prices(noise=0.02)                    # returns correlate far below the 0.97 backstop
    assert frozenset({"X", "Y"}) in _pairs(frame)
    named = _pairs(frame, companies={"X": "Acme", "Y": "Acme", "U": "U Inc", "V": "V Inc"})
    assert frozenset({"X", "Y"}) not in named
    assert frozenset({"U", "V"}) in named              # an unrelated pair is untouched


def test_the_return_correlation_catches_share_classes_the_name_table_misses():
    frame = _log_prices(noise=0.002)                   # Y is X to within a rounding error
    assert frozenset({"X", "Y"}) not in _pairs(frame)
    assert frozenset({"X", "Y"}) in _pairs(frame, max_return_corr=1.1)    # only the filter keeps it out


def test_select_pairs_never_returns_the_share_class_pair():
    frame = _log_prices(noise=0.02)
    companies = {"X": "Acme", "Y": "Acme", "U": "U Inc", "V": "V Inc"}
    chosen = select_pairs(frame, dict.fromkeys(frame.columns, "g"), max_pvalue=1.0, half_life_range=(0, np.inf),
                          companies=companies)
    assert not any({a, b} == {"X", "Y"} for a, b in zip(chosen["a"], chosen["b"]))
    assert len(chosen) > 0


def _mean_reverting_book(n: int = 756, seed: int = 8) -> pd.DataFrame:
    """Three pairs sharing no stock; the gap of each is an AR(1) that mean-reverts slower and slower."""
    rng = np.random.default_rng(seed)
    cols = {}
    for k, phi in enumerate((0.5, 0.9, 0.985)):
        base = np.cumsum(rng.normal(0, 0.015, n)) + 4.0
        gap = np.zeros(n)
        for i in range(1, n):
            gap[i] = phi * gap[i - 1] + rng.normal(0, 0.02)
        cols[f"A{k}"], cols[f"B{k}"] = base + gap, base
    return pd.DataFrame(cols)


def test_pairs_can_be_ranked_by_zero_crossings_instead_of_p_value():
    from quantlab.strategies.pair_portfolio import SelectedPair, formation_crossings

    frame = _mean_reverting_book()
    groups = dict.fromkeys(frame.columns, "g")
    kw = {"max_pvalue": 1.0, "half_life_range": (0, np.inf), "top_k": 100, "max_pairs_per_stock": 99}

    def crossings(row) -> int:
        pair = SelectedPair(a=row.a, b=row.b, group=row.group, pvalue=row.pvalue, half_life=row.half_life,
                            beta=row.beta, alpha=row.alpha, mean=row["mean"], std=row["std"])
        return formation_crossings(pair, frame[row.a].to_numpy(), frame[row.b].to_numpy())

    by_p = select_pairs(frame, groups, **kw)
    by_x = select_pairs(frame, groups, rank_by="crossings", **kw)
    assert set(zip(by_p["a"], by_p["b"])) == set(zip(by_x["a"], by_x["b"]))      # same pairs, different order
    assert by_p["pvalue"].is_monotonic_increasing
    counts = [crossings(r) for _, r in by_x.iterrows()]
    assert counts == sorted(counts, reverse=True) and counts[0] > counts[-1]
    assert by_x.iloc[0]["a"] != by_x.iloc[-1]["a"]


def test_an_unknown_ranking_is_rejected():
    import pytest

    frame = _log_prices(noise=0.02)
    with pytest.raises(ValueError, match="unknown ranking"):
        select_pairs(frame, dict.fromkeys(frame.columns, "g"), rank_by="luck")
