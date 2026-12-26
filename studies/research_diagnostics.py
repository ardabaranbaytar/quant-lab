"""Which pairs work and when: the questions that need a pair-by-pair record. EXPLORATORY, like
studies.research_extended and studies.research_pairs: asked after the main result, of the same data;
the looks are counted in the output.

Same data, universe, costs and rules as studies.research_extended (it reuses its code), on its common
window. Four parts:

1. Quality of the ranking. Every candidate pair (not only the top 20) is traded by itself for its
   period with no significance gate, no half-life filter and no per-stock cap, so the criteria can be
   compared across their whole range: Engle-Granger p-value (bot windows 756/63) and Gatev's sum of
   squared differences (252/126), formation zero crossings, half-life, spread volatility.
2. Selection by zero crossings instead of p-value (A/B with the bot's selection) and a wider book
   (top 20 / 50 / 100 pairs).
3. Normal months against the COVID months and 2022, and why the return per pair differs between
   calm and crisis periods and between the first and second half (mix of outcomes against return
   within an outcome).
4. Sector volatility against the return of a pair, and which sub-industries lose least.

Usage:  python -m studies.research_diagnostics
Writes: reports/research_diagnostics.json (read by the API and the Research page), reports/research_diagnostics.md
"""

from __future__ import annotations

import json
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

from quantlab.research.analysis import capital_view
from quantlab.research.pair_diagnostics import (
    cross_section,
    rank_bins,
    rank_ic,
    regime_table,
    sector_volatility,
    shift_share,
    sub_industry_loss,
    value_bins,
)
from quantlab.research.pair_groups import GROUPS, group_summary
from quantlab.strategies.pair_portfolio import run_pair_portfolio
from quantlab.strategies.pair_selectors import distance_selector
from studies.research import PARAMS, describe
from studies.research_extended import (
    CRISES,
    SPLIT,
    VARIANTS,
    Data,
    jsonable,
    load_pvalues,
    log,
    period_ends,
    run_spec,
    save_pvalues,
    sliced,
)

OUT = Path("reports")
P_EDGES = [0.0, 0.01, 0.05, 0.10, 0.25, 0.50]
RANK_EDGES = [1, 21, 51, 101, 201, 501]
CRITERIA = ("pvalue", "formation_crossings", "half_life", "spread_std")
WIDE = {"top_k": 100_000, "max_pairs_per_stock": 100_000}

# id, the variant it changes, what changes (``over`` goes to run_spec)
RUNS: list[tuple[str, str, dict[str, Any]]] = [
    ("eg_raw", "eg_raw", {}), ("eg_raw_monitor", "eg_raw_monitor", {}), ("eg_bh", "eg_bh", {}),
    ("d_same", "d_same", {}), ("d_gatev", "d_gatev", {}), ("d_all", "d_all", {}),
    ("eg_cross", "eg_raw", {"rank_by": "crossings"}), ("eg_cross_monitor", "eg_raw_monitor", {"rank_by": "crossings"}),
    ("eg_top50", "eg_raw", {"top_k": 50}), ("eg_top100", "eg_raw", {"top_k": 100}),
    ("d_top50", "d_gatev", {"top_k": 50}), ("d_top100", "d_gatev", {"top_k": 100}),
]
LOOKS = f"{len(RUNS)} variants, 2 all-pairs ledgers, 4 criteria x 3 outcomes, 2 regressions, 3 volatility fits, 2 sub-industry rankings"


# ------------------------------------------------------------------ helpers


def sector_vol_lookup(data: Data, formation: int, trading: int) -> dict[tuple[pd.Timestamp, str], float]:
    """Annualised volatility of each GICS sector (equal-weight average of its stocks) over each trading period."""
    rets = data.prices.pct_change()
    by_sector = {s: rets[[t for t in rets.columns if data.sectors.get(t) == s]].mean(axis=1) for s in set(data.sectors.values())}
    idx = data.prices.index
    out: dict[tuple[pd.Timestamp, str], float] = {}
    for start in range(formation, len(idx), trading):
        end = min(start + trading, len(idx) - 1)
        for sector, series in by_sector.items():
            window = series.iloc[start + 1 : end + 1]
            if len(window) > 5:
                out[(idx[start], sector)] = float(window.std() * np.sqrt(252))
    return out


def annotate(data: Data, ledger: pd.DataFrame, vols: dict[tuple[pd.Timestamp, str], float]) -> pd.DataFrame:
    sector = ledger["a"].map(data.sectors)
    keys = list(zip(ledger["period_start"], sector, strict=True))
    return ledger.assign(sector=sector, sector_vol=[vols.get(k, np.nan) for k in keys])


def crisis_rows(ledger: pd.DataFrame, ends: dict[pd.Timestamp, pd.Timestamp]) -> pd.Series:
    """Pair-periods whose period overlaps a crisis window."""
    spans = [(pd.Timestamp(a), pd.Timestamp(b)) for a, b in CRISES.values()]
    flags = [any(start <= wb and ends[start] >= wa for wa, wb in spans) for start in ledger["period_start"]]
    return pd.Series(flags, index=ledger.index)


def wide_ledger(data: Data, cache: dict, method: str) -> pd.DataFrame:
    """Every candidate pair of every period, each traded by itself (no gate, no filter, no cap)."""
    if method == "engle_granger":
        load_pvalues(cache, data, PARAMS["formation_days"])
        res = run_pair_portfolio(data.prices, data.groups, universe=data.mask, selection_cache=cache, companies=data.companies,
                                 ledger=True, **{**PARAMS, **WIDE, "max_pvalue": 1.0, "half_life_range": (0.0, np.inf)})
        save_pvalues(cache, data, PARAMS["formation_days"])
    else:
        kw: dict[str, Any] = {**PARAMS, **WIDE, "formation_days": 252, "trading_days": 126}
        selector = distance_selector(data.groups, top_k=WIDE["top_k"], max_pairs_per_stock=WIDE["max_pairs_per_stock"],
                                     companies=data.companies)
        res = run_pair_portfolio(data.prices, data.groups, universe=data.mask, companies=data.companies,
                                 selector=selector, ledger=True, **kw)
    return res.ledger[res.ledger["period_start"] >= data.common_start].reset_index(drop=True)


def quality(ledger: pd.DataFrame, rank_edges: list[int]) -> dict[str, Any]:
    traded = ledger[ledger["entries"] > 0]
    ic = {c: {"pnl": rank_ic(ledger, c), "converged": rank_ic(ledger.assign(converged_f=(ledger["convergences"] > 0).astype(float)), c, "converged_f"),
              "converged_if_traded": rank_ic(traded.assign(converged_f=(traded["convergences"] > 0).astype(float)), c, "converged_f")}
          for c in CRITERIA}
    return {
        "pairs": len(ledger), "periods": int(ledger["period_start"].nunique()),
        "rank_bins": rank_bins(ledger, "pvalue", rank_edges),
        "ic": ic,
        "half_life_vs_crossings": rank_ic(ledger, "half_life", outcome="formation_crossings"),
        "regression": {"pnl": cross_section(ledger, CRITERIA),
                       "converged_if_traded": cross_section(traded.assign(converged_f=(traded["convergences"] > 0).astype(float)),
                                                            CRITERIA, "converged_f")},
    }


def variant_block(data: Data, cache: dict, vols: dict[tuple[int, int], dict], run_id: str, base: str, over: dict[str, Any]) -> dict[str, Any]:
    spec = {**next(v for v in VARIANTS if v["id"] == base), "id": run_id}
    res, bt_full = run_spec(data, cache, spec, ledger=True, **over)
    bt = sliced(bt_full, data.common_start)
    d = describe(bt, data.spy)
    d.pop("yearly"), d.pop("equity")
    ledger = res.ledger[res.ledger["period_start"] >= data.common_start].reset_index(drop=True)
    ends = period_ends(data.prices.index, spec["formation"], spec["trading"])
    crisis = crisis_rows(ledger, ends)
    late = ledger["period_start"] >= pd.Timestamp(SPLIT)
    log(f"{run_id}: net Sharpe {d['sharpe_net']:+.2f}, {len(ledger)} pair-periods")
    block = {
        **{k: spec[k] for k in ("id", "method", "formation", "trading", "universe", "monitor")}, "base": base, "change": over,
        "sharpe_net": d["sharpe_net"], "sharpe_net_ci": d["sharpe_net_ci"], "sharpe_gross": d["sharpe_gross"],
        "avg_pairs": float(res.tests.loc[res.tests["period_start"] >= data.common_start, "n_selected"].mean()),
        "capital_in_use": capital_view(bt)["capital_in_use"],
        "groups": group_summary(ledger),
        "regimes": regime_table(bt.net_returns, CRISES),
        "crisis_vs_calm": shift_share(ledger[~crisis], ledger[crisis]) if crisis.any() and (~crisis).any() else None,
        "halves": shift_share(ledger[~late], ledger[late]) if late.any() and (~late).any() else None,
        "crisis_periods": int(ledger.loc[crisis, "period_start"].nunique()),
    }
    windows = (spec["formation"], spec["trading"])
    if windows not in vols:
        vols[windows] = sector_vol_lookup(data, *windows)
    block["sector_vol"] = sector_volatility(annotate(data, ledger, vols[windows]))
    return block


def markdown(report: dict[str, Any]) -> str:
    f = lambda v: "n/a" if v is None else f"{v:+.2f}"
    share = lambda v: "n/a" if v is None else f"{v:.0%}"
    ret = lambda v: "n/a" if v is None else f"{v:+.2%}"
    lines = ["# Research, which pairs work and when (exploratory)\n",
             f"Common window {report['meta']['trading_start']} to {report['meta']['trading_end']}. Looks taken: {LOOKS}.\n",
             "| variant | net Sharpe (95%) | pairs | capital in use | never came back (of all pair-periods) |", "|:--|:--|--:|--:|--:|"]
    for v in report["variants"]:
        lo, hi = v["sharpe_net_ci"]
        lines.append(f"| {v['id']} | {f(v['sharpe_net'])} ({f(lo)} to {f(hi)}) | {v['avg_pairs']:.0f} | {v['capital_in_use']:.0%} | "
                     f"{v['groups']['no_convergence']['share']:.0%} |")
    for key, label in (("engle_granger", "Engle-Granger (756/63)"), ("distance", "Distance (252/126)")):
        q = report["quality"][key]
        lines += ["", f"## {label}: does the ranking separate good pairs from bad? ({q['pairs']} pair-periods)", "",
                  "| rank in period | pairs | traded | converged, of traded | mean return |", "|:--|--:|--:|--:|--:|"]
        for b in q["rank_bins"]:
            hi = "+" if b["hi"] == float("inf") or b["hi"] is None else f"-{int(b['hi']) - 1}"
            lines.append(f"| {int(b['lo'])}{hi} | {b['pairs']} | {share(b['traded'])} | {share(b['converged'])} | {ret(b['pnl'])} |")
    lines += ["", "## Limits", "",
              "- Exploratory: many questions on one data set. Treat single numbers as hypotheses.",
              "- All-pairs ledgers trade every candidate on its own capital; they describe the criteria, not a portfolio.",
              "- Returns are gross of costs unless called net Sharpe.",
              ("- The Do & Faff and Hogan et al. papers were not accessible, so the mix/rate split is a plain two-way "
               "decomposition and no statistical-arbitrage test is reported.")]
    return "\n".join(lines) + "\n"


def main() -> None:
    data = Data()
    cache: dict = {}
    vols: dict[tuple[int, int], dict] = {}
    variants = [variant_block(data, cache, vols, rid, base, over) for rid, base, over in RUNS]

    eg = annotate(data, wide_ledger(data, cache, "engle_granger"), vols[(756, 63)])
    log(f"all-pairs ledger, Engle-Granger: {len(eg)} pair-periods")
    dist = annotate(data, wide_ledger(data, cache, "distance"), vols[(252, 126)])
    log(f"all-pairs ledger, distance: {len(dist)} pair-periods")

    spy = data.spy.loc[data.common_start :].dropna()
    spy_r = spy.copy()
    report = {
        "meta": {"generated_at": datetime.now(UTC).isoformat(timespec="seconds"), "data_end": str(data.prices.index[-1].date()),
                 "trading_start": str(data.common_start.date()), "trading_end": str(data.prices.index[-1].date())},
        "protocol": {"exploratory": True, "looks": LOOKS, "crises": CRISES, "split": SPLIT, "groups": list(GROUPS),
                     "criteria": list(CRITERIA), "p_edges": P_EDGES, "rank_edges": RANK_EDGES},
        "quality": {"engle_granger": {**quality(eg, RANK_EDGES), "p_bins": value_bins(eg, "pvalue", P_EDGES)},
                    "distance": quality(dist, RANK_EDGES)},
        "variants": variants,
        "benchmark": {"regimes": regime_table(spy_r, CRISES)},
        "sector_vol": {"engle_granger": sector_volatility(eg), "distance": sector_volatility(dist)},
        "sub_industry": {"engle_granger": sub_industry_loss(eg), "distance": sub_industry_loss(dist)},
    }
    OUT.mkdir(exist_ok=True)
    clean = jsonable(report)
    (OUT / "research_diagnostics.json").write_text(json.dumps(clean, indent=1), encoding="utf-8")
    (OUT / "research_diagnostics.md").write_text(markdown(clean), encoding="utf-8")
    log("wrote reports/research_diagnostics.json")


if __name__ == "__main__":
    main()
