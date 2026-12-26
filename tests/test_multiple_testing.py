from typing import cast

import numpy as np
import pandas as pd
import pytest

from quantlab.risk.synthetic import generate_pair
from quantlab.strategies.pair_portfolio import (
    cointegration_pvalues,
    run_pair_portfolio,
    select_pairs,
    significant,
)

# 10 tests: the first three look like discoveries, the next two only by luck.
P = np.array([0.001, 0.009, 0.012, 0.03, 0.04, 0.5, 0.7, 0.8, 0.9, 0.99])


def test_none_judges_every_test_alone():
    assert significant(P, 0.05, "none").sum() == 5


def test_bonferroni_divides_the_level_by_the_number_of_tests():
    assert significant(P, 0.05, "bonferroni").tolist() == [True] + [False] * 9


def test_benjamini_hochberg_sits_between_the_two():
    # Thresholds alpha * k / m = 0.005, 0.010, 0.015, 0.020, 0.025 ...
    assert significant(P, 0.05, "bh").tolist() == [True, True, True] + [False] * 7


def test_benjamini_hochberg_is_step_up_and_keeps_input_order():
    # 0.04 sits above its own line (0.0333) but 0.045 is under the last one (0.05):
    # everything up to the last p-value under the line passes.
    p = np.array([0.045, 0.001, 0.04])
    assert significant(p, 0.05, "bh").tolist() == [True, True, True]


def test_nothing_passes_when_nothing_is_significant():
    assert not significant([0.2, 0.5, 0.9], 0.05, "bh").any()
    assert significant([], 0.05, "bh").size == 0


def test_unknown_correction_is_rejected():
    with pytest.raises(ValueError, match="unknown correction"):
        significant(P, 0.05, "fdr")


def _random_walks(n_stocks: int, n_days: int, seed: int) -> pd.DataFrame:
    rng = np.random.default_rng(seed)
    steps = rng.normal(0, 0.015, (n_days, n_stocks))
    return pd.DataFrame(np.cumsum(steps, axis=0), columns=[f"S{i:02d}" for i in range(n_stocks)])


def test_unrelated_stocks_pass_the_raw_gate_by_luck_but_not_the_corrected_one():
    # Six windows of 30 independent random walks in one group (435 pairs each), none of them
    # cointegrated. One window alone swings between ~1% and ~9% passing, because pairs share
    # stocks and are not independent tests, so the check pools fixed seeds.
    pvalues = []
    for seed in range(6):
        log_px = _random_walks(30, 756, seed=seed)
        tested = cointegration_pvalues(log_px, dict.fromkeys(log_px.columns, "g"))
        assert len(tested) == 435
        pvalues.append(tested["pvalue"].to_numpy())
    raw = sum(int(significant(p, 0.05, "none").sum()) for p in pvalues)
    share = raw / sum(len(p) for p in pvalues)
    assert 0.02 <= share <= 0.09                            # roughly the nominal 5%, all of it luck
    assert sum(int(significant(p, 0.05, "bh").sum()) for p in pvalues) <= raw // 10
    assert sum(int(significant(p, 0.05, "bonferroni").sum()) for p in pvalues) <= raw // 10


def _planted(seeds: tuple[int, int], noise_seed: int = 5) -> pd.DataFrame:
    """Two cointegrated pairs (A1/B1, A2/B2) hidden among 20 unrelated random walks, one group."""
    p1 = generate_pair("stable", seed=seeds[0], n_days=756).prices.rename(columns={"A": "A1", "B": "B1"})
    p2 = generate_pair("stable", seed=seeds[1], n_days=756).prices.rename(columns={"A": "A2", "B": "B2"})
    noise = _random_walks(20, 756, seed=noise_seed)
    noise.index = p1.index
    return pd.concat([cast(pd.DataFrame, np.log(p1)), cast(pd.DataFrame, np.log(p2)), noise + 4.0], axis=1)


def _found(log_px: pd.DataFrame, correction: str) -> set[tuple[str, str]]:
    chosen = select_pairs(log_px, dict.fromkeys(log_px.columns, "g"), top_k=5, correction=correction)
    return {(min(a, b), max(a, b)) for a, b in zip(chosen["a"], chosen["b"])}


def test_clearly_cointegrated_pairs_survive_the_correction():
    log_px = _planted(seeds=(2, 3))                         # p-values ~1e-5 and ~0
    for correction in ("none", "bh", "bonferroni"):
        assert {("A1", "B1"), ("A2", "B2")} <= _found(log_px, correction), correction


def test_the_correction_costs_power_a_weaker_true_pair_is_lost():
    # Seed 1 is truly cointegrated (p = 0.0014) but, among 231 tests, no longer clears the
    # Benjamini-Hochberg line (0.05 * 2 / 231 = 0.0004) while the strong pair still does.
    log_px = _planted(seeds=(1, 3))
    assert ("A1", "B1") in _found(log_px, "none")
    assert ("A1", "B1") not in _found(log_px, "bh")
    assert ("A2", "B2") in _found(log_px, "bh")


def test_sharing_the_tests_changes_nothing():
    p1 = generate_pair("stable", seed=1, n_days=756).prices.rename(columns={"A": "A1", "B": "B1"})
    noise = _random_walks(8, 756, seed=3)
    noise.index = p1.index
    log_px = pd.concat([np.log(p1), noise + 4.0], axis=1)
    groups = dict.fromkeys(log_px.columns, "g")
    tested = cointegration_pvalues(log_px, groups)
    for correction in ("none", "bh"):
        alone = select_pairs(log_px, groups, correction=correction)
        shared = select_pairs(log_px, groups, correction=correction, pvalues=tested)
        pd.testing.assert_frame_equal(alone, shared)


def test_portfolio_reports_how_many_pairs_each_gate_let_through():
    p1 = generate_pair("stable", seed=1, n_days=1500).prices.rename(columns={"A": "A1", "B": "B1"})
    noise = _random_walks(12, 1500, seed=4)
    noise.index = p1.index
    prices = pd.concat([p1, 50 * np.exp(noise)], axis=1)
    groups = dict.fromkeys(prices.columns, "g")
    cache: dict = {}
    raw = run_pair_portfolio(prices, groups, formation_days=756, top_k=5, selection_cache=cache)
    bh = run_pair_portfolio(prices, groups, formation_days=756, top_k=5, selection_cache=cache, correction="bh")
    for res in (raw, bh):
        assert list(res.tests.columns) == ["period_start", "n_tested", "n_raw", "n_significant", "n_selected"]
        assert (res.tests["n_selected"] <= res.tests["n_significant"]).all()
        assert (res.tests["n_significant"] <= res.tests["n_tested"]).all()
    # Same tests, stricter gate: the corrected run can only keep fewer pairs.
    assert (raw.tests["n_tested"] == bh.tests["n_tested"]).all()
    assert (raw.tests["n_raw"] == bh.tests["n_raw"]).all()
    assert (raw.tests["n_significant"] == raw.tests["n_raw"]).all()
    assert (bh.tests["n_significant"] <= bh.tests["n_raw"]).all()
    assert len(bh.selections) <= len(raw.selections)
