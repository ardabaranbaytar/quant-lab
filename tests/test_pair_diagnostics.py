import numpy as np
import pandas as pd
import pytest

from quantlab.research.pair_diagnostics import (
    cross_section,
    monthly_returns,
    rank_bins,
    rank_ic,
    regime_table,
    sector_volatility,
    shift_share,
    sub_industry_loss,
    value_bins,
    with_outcomes,
)
from quantlab.research.pair_groups import GROUPS, classify


def _book(periods: int = 30, pairs: int = 40, seed: int = 0) -> pd.DataFrame:
    """A made-up ledger: independent criteria, nothing predicts anything unless a test says so."""
    rng = np.random.default_rng(seed)
    n = periods * pairs
    entries = rng.integers(0, 3, n)
    conv = np.minimum(entries, rng.integers(0, 3, n))
    return pd.DataFrame({
        "period_start": np.repeat(pd.date_range("2013-01-01", periods=periods, freq="QS"), pairs),
        "group": rng.choice([f"g{i}" for i in range(8)], n),
        "pvalue": rng.uniform(0, 1, n), "half_life": rng.uniform(1, 90, n),
        "formation_crossings": rng.integers(0, 40, n), "spread_std": rng.uniform(0.01, 0.1, n),
        "entries": entries, "convergences": conv, "pnl": rng.normal(0, 0.03, n),
        "sector_vol": rng.uniform(0.1, 0.5, n),
        "trip_days": np.nan, "open_at_end": False, "days_in_trade": 5, "reversion": np.nan,
    })


def test_outcome_flags_follow_entries_and_convergences():
    ledger = _book().iloc[:3].assign(entries=[0, 2, 1], convergences=[0, 0, 1])
    flags = with_outcomes(ledger)
    assert flags["traded"].tolist() == [False, True, True]
    assert flags["never_back"].tolist() == [False, True, False]
    assert flags["converged"].tolist() == [False, False, True]


def test_value_bins_and_rank_bins_cover_every_pair_once():
    ledger = _book()
    bins = value_bins(ledger, "pvalue", [0, 0.05, 0.5])
    assert sum(b["pairs"] for b in bins) == len(ledger)
    assert bins[0]["pairs"] == (ledger["pvalue"] < 0.05).sum()
    ranked = rank_bins(ledger, "pvalue", [1, 11, 31])
    assert [b["pairs"] for b in ranked] == [300, 600, 300]                  # ranks 1-10, 11-30, 31-40 of 30 periods
    assert ranked[0]["traded"] == pytest.approx(with_outcomes(ledger)["traded"].mean(), abs=0.1)


def test_rank_ic_finds_a_criterion_that_predicts_and_stays_quiet_on_noise():
    ledger = _book()
    assert abs(rank_ic(ledger, "half_life")["t"]) < 3
    predictive = ledger.assign(pnl=-ledger["formation_crossings"] * 0.001 + np.random.default_rng(1).normal(0, 0.01, len(ledger)))
    hit = rank_ic(predictive, "formation_crossings")
    assert hit["ic"] < -0.2 and hit["t"] < -8 and hit["periods"] == 30


def test_cross_section_attributes_the_effect_to_the_right_criterion():
    ledger = _book(periods=40, pairs=60)
    ledger["pnl"] = 0.01 * ledger["formation_crossings"] + np.random.default_rng(2).normal(0, 0.1, len(ledger))
    fit = cross_section(ledger, ["pvalue", "half_life", "formation_crossings"])
    assert fit["periods"] == 40
    assert fit["coefs"]["formation_crossings"]["t"] > 5
    assert abs(fit["coefs"]["pvalue"]["t"]) < 3 and abs(fit["coefs"]["half_life"]["t"]) < 3


def test_shift_share_splits_a_change_exactly_into_mix_and_rate():
    a = _book(seed=1).assign(entries=0, convergences=0, pnl=0.0)
    a.loc[a.index[:200], ["entries", "convergences", "pnl"]] = [1, 1, 0.05]        # 200 one-trip pairs earning +5%
    b = _book(seed=2).assign(entries=1, convergences=0, pnl=-0.02)
    b.loc[b.index[:600], ["convergences", "pnl"]] = [1, 0.04]                      # 600 one-trip pairs earning +4%
    out = shift_share(a, b)
    assert out["total"] == pytest.approx(out["b"] - out["a"])
    assert out["mix"] + out["rate"] == pytest.approx(out["total"])
    assert sum(g["mix"] + g["rate"] for g in out["groups"].values()) == pytest.approx(out["total"])
    assert set(out["groups"]) == set(GROUPS)
    # the one-trip group grows from 200/1200 to 600/1200 pairs while earning less each: both effects show up
    single = out["groups"]["single"]
    assert single["mix"] > 0 > single["rate"]
    assert (classify(b) == "single").sum() == 600


def test_sector_volatility_recognises_an_inverted_u_and_not_a_straight_line():
    ledger = _book(periods=40, pairs=60)
    noise = np.random.default_rng(3).normal(0, 0.02, len(ledger))
    u = sector_volatility(ledger.assign(pnl=-3 * (ledger["sector_vol"] - 0.3) ** 2 + noise))
    assert u["inverted_u"] and 0.2 < u["quadratic"]["peak"] < 0.4 and len(u["bins"]) == 5
    line = sector_volatility(ledger.assign(pnl=0.2 * ledger["sector_vol"] + noise))
    assert not line["inverted_u"]


def test_sub_industry_loss_separates_a_real_difference_from_the_luck_of_the_best_label():
    ledger = _book(periods=30, pairs=80).assign(entries=1, convergences=0)
    plain = sub_industry_loss(ledger, draws=300)
    assert plain["groups"] == 8 and len(plain["best"]) == 6 and plain["p_best"] > 0.05
    rigged = ledger.assign(pnl=np.where(ledger["group"] == "g3", 0.05, ledger["pnl"]))
    out = sub_industry_loss(rigged, draws=300)
    assert out["best"][0]["group"] == "g3" and out["p_best"] < 0.05


def test_regime_table_separates_normal_months_from_the_named_window():
    idx = pd.bdate_range("2019-01-01", "2020-12-31")
    r = pd.Series(0.0005, index=idx)
    r.loc["2020-03-01":"2020-04-30"] = -0.004
    table = regime_table(r, {"crash": ("2020-03-01", "2020-04-30")})
    assert table["crash"]["months"] == 2 and table["crash"]["negative"] == 1.0 and table["crash"]["mean"] < 0
    assert table["normal"]["months"] == 22 and table["normal"]["negative"] == 0.0
    assert len(monthly_returns(r)) == 24
