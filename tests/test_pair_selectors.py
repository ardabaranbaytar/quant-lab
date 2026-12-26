from typing import cast

import numpy as np
import pandas as pd
import pytest

from quantlab.risk.synthetic import generate_pair
from quantlab.strategies.pair_portfolio import PAIR_COLUMNS, run_pair_portfolio
from quantlab.strategies.pair_selectors import distance_selector, random_selector


def _window(n_stocks: int = 12, n_days: int = 252, seed: int = 3) -> pd.DataFrame:
    """Independent random walks (log prices), plus S_close that tracks S00 closely."""
    rng = np.random.default_rng(seed)
    walks = np.cumsum(rng.normal(0, 0.015, (n_days, n_stocks)), axis=0) + 4.0
    frame = pd.DataFrame(walks, columns=[f"S{i:02d}" for i in range(n_stocks)])
    frame["S_close"] = frame["S00"] + rng.normal(0, 0.003, n_days)
    return frame


def _groups(frame: pd.DataFrame) -> dict[str, str]:
    return dict.fromkeys(frame.columns, "g")


def test_distance_method_picks_the_closest_pair_and_trades_it_from_zero():
    frame = _window()
    chosen = distance_selector(_groups(frame), top_k=3)(frame)
    assert list(chosen.columns) == PAIR_COLUMNS
    first = chosen.iloc[0]
    assert {first["a"], first["b"]} == {"S00", "S_close"}
    assert first["beta"] == 1.0 and first["mean"] == 0.0 and first["std"] > 0
    # alpha makes the spread the gap between the two cumulative log returns
    la, lb = frame[first["a"]].to_numpy(), frame[first["b"]].to_numpy()
    assert first["alpha"] == pytest.approx(la[0] - lb[0])
    assert chosen["pvalue"].is_monotonic_increasing                # ranked by distance


def test_rank_offset_skips_the_top_of_the_ranking():
    frame = _window()
    groups = _groups(frame)
    top = distance_selector(groups, top_k=4)(frame)
    deeper = distance_selector(groups, top_k=2, rank_offset=2)(frame)
    assert deeper[["a", "b"]].to_numpy().tolist() == top[["a", "b"]].to_numpy().tolist()[2:4]


def test_pairs_per_stock_cap_and_groups_are_respected():
    frame = _window()
    groups = {c: ("x" if i % 2 else "y") for i, c in enumerate(frame.columns)}
    for chosen in (distance_selector(groups, top_k=10, max_pairs_per_stock=1)(frame),
                   random_selector(groups, np.random.default_rng(0), top_k=10, max_pairs_per_stock=1)(frame)):
        assert pd.concat([chosen["a"], chosen["b"]]).value_counts().max() == 1
        assert (chosen["a"].map(groups) == chosen["b"].map(groups)).all()


def test_share_classes_of_one_issuer_are_never_paired():
    frame = _window()
    companies = {c: c for c in frame.columns}
    companies["S_close"] = "S00"
    chosen = distance_selector(_groups(frame), top_k=20, companies=companies)(frame)
    assert not any({a, b} == {"S00", "S_close"} for a, b in zip(chosen["a"], chosen["b"]))


@pytest.mark.parametrize("model", ["ols", "distance"])
def test_random_selection_is_reproducible_and_depends_on_the_seed(model):
    frame = _window()
    groups = _groups(frame)
    pick = lambda seed: random_selector(groups, np.random.default_rng(seed), model=model, top_k=5)(frame)
    pd.testing.assert_frame_equal(pick(1), pick(1))
    assert not pick(1)[["a", "b"]].equals(pick(2)[["a", "b"]])
    assert len(pick(1)) == 5


def test_random_selection_models_differ_in_how_the_spread_is_fitted():
    frame = _window()
    groups = _groups(frame)
    ols = random_selector(groups, np.random.default_rng(0), model="ols", top_k=3)(frame)
    dist = random_selector(groups, np.random.default_rng(0), model="distance", top_k=3)(frame)
    assert (dist["beta"] == 1.0).all() and (dist["mean"] == 0.0).all()
    assert not (ols["beta"] == 1.0).all()


def test_unknown_spread_model_is_rejected():
    with pytest.raises(ValueError, match="unknown spread model"):
        random_selector({}, np.random.default_rng(0), model="x")


def test_a_portfolio_built_on_the_distance_method_is_causal_and_reports_its_pairs():
    p1 = generate_pair("stable", seed=1, n_days=1500).prices.rename(columns={"A": "A1", "B": "B1"})
    rng = np.random.default_rng(9)
    noise = pd.DataFrame(50 * np.exp(np.cumsum(rng.normal(0, 0.015, (1500, 2)), axis=0)),
                         index=p1.index, columns=["R1", "R2"])
    prices = pd.concat([p1, noise], axis=1)
    groups = dict.fromkeys(prices.columns, "g")
    kw = {"formation_days": 252, "trading_days": 63, "top_k": 2, "max_pairs_per_stock": 1,
          "selector": distance_selector(groups, top_k=2, max_pairs_per_stock=1)}
    full = run_pair_portfolio(prices, groups, **kw)
    shocked = prices.copy()
    shocked.iloc[801:] *= 1.3
    part = run_pair_portfolio(shocked, groups, **kw)
    pd.testing.assert_frame_equal(cast(pd.DataFrame, full.weights.iloc[:801]), cast(pd.DataFrame, part.weights.iloc[:801]))
    assert not full.selections.empty
    assert (full.tests["n_selected"] <= 2).all()
