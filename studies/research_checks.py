"""Checks on method, position, risk, trades, thresholds and crises: the questions a replication of the
pairs-trading literature asks, each answered by running the rule ourselves. EXPLORATORY, like
studies.research_extended, studies.research_pairs and studies.research_diagnostics: asked after the main
result, of the same data and universe, so every run is counted in the output and nothing is picked by its
return.

Same data, universe, costs and bot settings as studies.research_extended (it reuses its code), scored on its
common window (from 2013-01-04). 33 runs, all with the trade table switched on:

* base (10): the extended study's ten variants again, now with trade-level statistics, the shape of the
  return distribution, drawdown, a rolling Sharpe, the interest on idle capital and crisis definitions taken
  from the market itself (S&P 500 down 10% from its peak; top-decile 21-day volatility) and a monthly
  regression on the Fama-French five, momentum and the Pastor-Stambaugh traded liquidity factor.
* pipelines (2): distance pre-screen then Engle-Granger (the 100 closest pairs are tested), and
  Engle-Granger ranked by shortest half-life instead of smallest p-value.
* test settings (3): which stock is regressed on which (reversed, whichever gives the smaller p-value), and
  testing the cumulative-return index instead of log prices.
* hedge ratio (2): pairs with a negative ratio removed; equal-dollar legs instead of legs sized 1 : beta.
* stop-loss (4): close a trade when |z| passes 3 or 4 (cointegration and Gatev's distance).
* entry threshold (6): |z| above 1.5, 1.75 and 2.5 (cointegration and distance); 2.0 is the base run.
* minimum spread volatility (6): pairs whose formation-window spread standard deviation is below a floor are
  skipped before the ranking. The floors are roughly the quartiles of the spread volatility of the pairs the
  base runs select (cointegration 3%, 4.5%, 6%; distance 2%, 2.5%, 3%), fixed before any return was looked at.

Usage:  python -m studies.research_checks [--only id,id,...]   (--only prints and writes nothing)
Writes: reports/research_checks.json (read by the API and the Research page), reports/research_checks.md
        .cache/research/checks_partial.json keeps finished runs, so a crashed run resumes where it stopped
"""

from __future__ import annotations

import argparse
import json
from collections.abc import Callable
from datetime import UTC, datetime
from decimal import ROUND_HALF_UP, Decimal
from pathlib import Path
from typing import Any

import pandas as pd

from quantlab.engine import BacktestResult, run_backtest
from quantlab.research.analysis import capital_view, cost_table, pair_overlap
from quantlab.research.french import factor_regression, load_french_factors
from quantlab.research.pastor import liquidity_regression, load_liquidity
from quantlab.research.trade_stats import (
    cash_interest,
    drawdown_detail,
    drawdown_sources,
    flag_stats,
    forced_close_fate,
    negative_beta,
    risk_table,
    rolling_sharpe,
    selection_persistence,
    spy_flags,
    trip_summary,
    trips_by_flag,
    trips_trend,
    window_flags,
)
from quantlab.risk import BreakMonitor
from quantlab.strategies.pair_portfolio import PairPortfolioResult, SelectedPair, run_pair_portfolio
from quantlab.strategies.pair_selectors import distance_selector, ssd_then_eg_selector
from studies.research import BOT, COST, PARAMS, describe
from studies.research_extended import (
    CACHE,
    CRISES,
    VARIANTS,
    Data,
    jsonable,
    load_pvalues,
    log,
    save_pvalues,
    sliced,
)

OUT = Path("reports")
PARTIAL = CACHE / "checks_partial.json"
PREFILTER = 100
COSTS_BPS = (10, 29)  # the bot's 10 and the roughly 29 bps (commission plus market impact) of the literature
ENTRY_GRID = (1.5, 1.75, 2.5)
STOP_GRID = (3.0, 4.0)
MIN_VOL = {"engle_granger": (0.03, 0.045, 0.06), "distance": (0.02, 0.025, 0.03)}
FLAG_NAMES = ("covid", "rates2022", "spy_drawdown", "spy_volatility")


def _std_floor(floor: float) -> Callable[[SelectedPair], bool]:
    return lambda p: p.std >= floor


def _positive_beta(p: SelectedPair) -> bool:
    return p.beta > 0


def spec_of(base: str, **changes: Any) -> dict[str, Any]:
    return {**next(v for v in VARIANTS if v["id"] == base), **changes}


# id, group, base variant, what changes in the spec, what changes in the rules (``over``), plain description for the page
Run = tuple[str, str, str, dict[str, Any], dict[str, Any], dict[str, Any]]


def runs() -> list[Run]:
    out: list[Run] = [(v["id"], "base", v["id"], {}, {}, {}) for v in VARIANTS]
    out += [
        ("ssd_eg", "pipeline", "eg_raw", {"method": "ssd_eg", "id": "ssd_eg"}, {}, {"prefilter": PREFILTER}),
        ("eg_hl", "pipeline", "eg_raw", {}, {"rank_by": "half_life"}, {"rank_by": "half_life"}),
        ("eg_reverse", "test", "eg_raw", {}, {"direction": "reverse"}, {"direction": "reverse"}),
        ("eg_minp", "test", "eg_raw", {}, {"direction": "min_p"}, {"direction": "min_p"}),
        ("eg_index", "test", "eg_raw", {}, {"test_input": "index"}, {"test_input": "index"}),
        ("eg_posbeta", "beta", "eg_raw", {}, {"pair_filter": _positive_beta}, {"min_beta": 0}),
        ("eg_equal", "weights", "eg_raw", {}, {"leg_mode": "equal"}, {"leg_mode": "equal"}),
    ]
    for stop in STOP_GRID:
        out.append((f"eg_stop{stop:g}", "stop", "eg_raw", {}, {"stop_z": stop}, {"stop_z": stop}))
    for stop in STOP_GRID:
        out.append((f"d_stop{stop:g}", "stop", "d_gatev", {}, {"stop_z": stop}, {"stop_z": stop}))
    for tag, base in (("eg", "eg_raw"), ("d", "d_gatev")):
        for z in ENTRY_GRID:
            out.append((f"{tag}_entry{int(z * 100)}", "entry", base, {}, {"entry_z": z}, {"entry_z": z}))
    for tag, base, method in (("eg", "eg_raw", "engle_granger"), ("d", "d_gatev", "distance")):
        for floor in MIN_VOL[method]:
            out.append((f"{tag}_minvol{round(floor * 1000)}", "minvol", base, {},
                        {"pair_filter": _std_floor(floor)}, {"min_spread_std": floor}))
    return out


# ------------------------------------------------------------------ running one rule


def _alt_file(data: Data, formation: int, direction: str, test_input: str) -> Path:
    idx = data.prices.index
    return CACHE / f"pvalues_{direction}_{test_input}_{formation}_{len(idx)}_{data.prices.shape[1]}_{idx[-1].date()}.parquet"


def load_alt(cache: dict, data: Data, formation: int, direction: str, test_input: str) -> None:
    path = _alt_file(data, formation, direction, test_input)
    if path.exists() and not any(k[0] == "pvalues_alt" and k[3:] == (direction, test_input) for k in cache):
        for start, g in pd.read_parquet(path).groupby("start"):
            cache[("pvalues_alt", int(str(start)), formation, direction, test_input)] = g.drop(columns="start").reset_index(drop=True)
        log(f"cointegration p-values ({direction}, {test_input}): read from disk")


def save_alt(cache: dict, data: Data, formation: int, direction: str, test_input: str) -> None:
    keys = [k for k in cache if k[0] == "pvalues_alt" and k[3:] == (direction, test_input)]
    path = _alt_file(data, formation, direction, test_input)
    if keys and not path.exists():
        CACHE.mkdir(parents=True, exist_ok=True)
        pd.concat([cache[k].assign(start=k[1]) for k in keys if len(cache[k])]).to_parquet(path)


def run_rules(data: Data, cache: dict, spec: dict[str, Any], over: dict[str, Any]) -> tuple[PairPortfolioResult, BacktestResult]:
    kw: dict[str, Any] = {**PARAMS, "formation_days": spec["formation"], "trading_days": spec["trading"], **over}
    pair_filter = kw.pop("pair_filter", None)
    groups = data.universe_groups(spec["universe"])
    monitor = BreakMonitor(break_votes=BOT.break_votes) if spec.get("monitor") else None
    if spec["method"] == "distance":
        selector = distance_selector(groups, top_k=kw["top_k"], max_pairs_per_stock=kw["max_pairs_per_stock"],
                                     companies=data.companies, pair_filter=pair_filter)
        res = run_pair_portfolio(data.prices, groups, universe=data.mask, companies=data.companies, selector=selector,
                                 break_monitor=monitor, ledger=True, **kw)
    elif spec["method"] == "ssd_eg":
        selector = ssd_then_eg_selector(groups, prefilter=PREFILTER, max_pvalue=kw["max_pvalue"],
                                        half_life_range=kw["half_life_range"], top_k=kw["top_k"],
                                        max_pairs_per_stock=kw["max_pairs_per_stock"], companies=data.companies,
                                        rank_by=kw.get("rank_by", "pvalue"), pair_filter=pair_filter)
        res = run_pair_portfolio(data.prices, groups, universe=data.mask, companies=data.companies, selector=selector,
                                 break_monitor=monitor, ledger=True, **kw)
    else:
        direction, test_input = kw.get("direction", "alpha"), kw.get("test_input", "log")
        load_pvalues(cache, data, spec["formation"])
        if (direction, test_input) != ("alpha", "log"):
            load_alt(cache, data, spec["formation"], direction, test_input)
        res = run_pair_portfolio(data.prices, groups, universe=data.mask, selection_cache=cache, companies=data.companies,
                                 correction=spec["correction"], break_monitor=monitor, ledger=True, pair_filter=pair_filter, **kw)
        save_pvalues(cache, data, spec["formation"])
        if (direction, test_input) != ("alpha", "log"):
            save_alt(cache, data, spec["formation"], direction, test_input)
    return res, run_backtest(data.prices, res.weights, COST)


# ------------------------------------------------------------------ what one run reports


def run_block(data: Data, rid: str, group: str, base: str, spec: dict[str, Any], change: dict[str, Any],
              res: PairPortfolioResult, bt_full: BacktestResult, extras: dict[str, Any] | None) -> tuple[dict[str, Any], pd.DataFrame]:
    bt = sliced(bt_full, data.common_start)
    start = data.common_start
    trips = res.trips[res.trips["period_start"] >= start].reset_index(drop=True) if len(res.trips) else res.trips
    sel = res.selections[res.selections["period_start"] >= start].reset_index(drop=True)
    tests = res.tests[res.tests["period_start"] >= start]
    d = describe(bt, data.spy)
    d.pop("yearly"), d.pop("equity")
    costs = cost_table(bt, COSTS_BPS, (), base_bps=COST * 1e4)
    gross_ann, net_ann = float(bt.gross_returns.mean() * 252), float(bt.net_returns.mean() * 252)
    block: dict[str, Any] = {
        "id": rid, "group": group, "base": base, "change": change,
        **{k: spec[k] for k in ("method", "formation", "trading", "universe", "monitor")},
        "sharpe_net": d["sharpe_net"], "sharpe_net_ci": d["sharpe_net_ci"], "sharpe_gross": d["sharpe_gross"],
        "annual_return": net_ann, "annual_return_gross": gross_ann, "total_return": d["total_return"],
        "max_drawdown": d["max_drawdown"], "beta_to_spy": d["beta_to_spy"], "annual_turnover": d["annual_turnover"],
        "cost_share": (gross_ann - net_ann) / gross_ann if gross_ann > 0 else None,
        "sharpe_at_29": next(c["sharpe"] for c in costs["costs"] if c["bps"] == 29.0),
        "annual_at_29": next(c["annual_return"] for c in costs["costs"] if c["bps"] == 29.0),
        "breakeven_bps": costs["breakeven_bps"],
        "avg_pairs": float(tests["n_selected"].mean()), "capital_in_use": capital_view(bt)["capital_in_use"],
        "persistence": selection_persistence(sel), "negative_beta": negative_beta(sel),
        "trips": trip_summary(trips, COST, spec["trading"]),
        "trend": trips_trend(trips, pd.Index(tests["period_start"]), spec["trading"]),
        "fate": forced_close_fate(trips, sel),
    }
    if extras is not None:
        r = bt.net_returns
        flags = {**{n: window_flags(r.index, {n: span}) for n, span in CRISES.items()},
                 **{f"spy_{k}": v.reindex(r.index).fillna(False).astype(bool) for k, v in extras["market"].items()}}
        dd = drawdown_detail(r)
        block |= {
            "risk": risk_table(r), "drawdown": {**dd, "sources": drawdown_sources(trips, dd["peak"], dd["trough"])},
            "rolling": rolling_sharpe(r), "cash": cash_interest(bt.weights, r, extras["rf"]),
            "factors": factor_regression(r, extras["factors"]),
            "liquidity": liquidity_regression(r, extras["factors"], extras["liq"]),
            "flags": {n: {"returns": flag_stats(r, f), "trips": trips_by_flag(trips, f)} for n, f in flags.items()},
        }
    log(f"{rid}: net Sharpe {d['sharpe_net']:+.2f}, {block['trips'].get('trips', 0)} trades")
    return block, sel


def _keys(frame: pd.DataFrame) -> list[str]:
    return ["|".join(sorted(x)) for x in zip(frame["a"], frame["b"], strict=True)]


def p_value_comparison(cache: dict, data: Data) -> dict[str, Any]:
    """How much the test setting moves the verdicts: the same pairs tested both ways, in every period."""
    out: dict[str, Any] = {}
    load_pvalues(cache, data, 756)
    for direction, test_input in (("reverse", "log"), ("min_p", "log"), ("alpha", "index")):
        load_alt(cache, data, 756, direction, test_input)
    base = {k[1]: v for k, v in cache.items() if k[0] == "pvalues" and k[2] == 756 and k[1] >= PARAMS["formation_days"]}
    for variant in (("reverse", "log"), ("min_p", "log"), ("alpha", "index")):
        alt = {k[1]: v for k, v in cache.items() if k[0] == "pvalues_alt" and k[2] == 756 and k[3:] == variant}
        rows = []
        for start, b in base.items():
            if start not in alt or b.empty or data.prices.index[start] < data.common_start:
                continue
            merged = b.assign(key=_keys(b)).merge(alt[start].assign(key=_keys(alt[start])), on="key", suffixes=("", "_alt"))
            if len(merged) < 5:
                continue
            sig, sig_alt = merged["pvalue"] < 0.05, merged["pvalue_alt"] < 0.05
            rows.append({"tests": len(merged), "flip": float((sig != sig_alt).mean()), "sig": float(sig.mean()),
                         "sig_alt": float(sig_alt.mean()),
                         "rank_corr": float(merged["pvalue"].corr(merged["pvalue_alt"], method="spearman"))})
        frame = pd.DataFrame(rows)
        out["_".join(variant)] = {col: float(frame[col].mean()) for col in frame.columns} | {"periods": len(frame)} if len(frame) else {}
    return out


def overlaps(selections: dict[str, pd.DataFrame]) -> list[dict[str, Any]]:
    pairs = [("eg_raw", "ssd_eg"), ("eg_raw", "eg_hl"), ("ssd_eg", "eg_hl"), ("eg_raw", "d_same"), ("ssd_eg", "d_same"),
             ("eg_raw", "eg_reverse"), ("eg_raw", "eg_minp"), ("eg_raw", "eg_index"), ("eg_raw", "eg_posbeta")]
    out = []
    for a, b in pairs:
        if a in selections and b in selections:
            o = pair_overlap(selections[a], selections[b])
            o.pop("periods")
            out.append({"a": a, "b": b, **o})
    return out


# ------------------------------------------------------------------ output


def markdown(report: dict[str, Any]) -> str:
    # Half away from zero on the printed digits, as the page rounds (0.235 shows as 0.24 in both places).
    f = lambda v: "n/a" if v is None else f"{Decimal(str(v)).quantize(Decimal('0.01'), ROUND_HALF_UP):+}"
    share = lambda v: "n/a" if v is None else f"{v:.0%}"
    lines = ["# Research, checks (exploratory)\n",
             (f"Common window {report['meta']['trading_start']} to {report['meta']['trading_end']}. "
              f"{len(report['runs'])} runs, nothing picked by its return; every run is below.\n"),
             "| run | group | net Sharpe | 95% interval | at 29 bps | trades | converged | profitable after costs (converged) |",
             "|:--|:--|--:|:--|--:|--:|--:|--:|"]
    for r in report["runs"]:
        lo, hi = r["sharpe_net_ci"]
        t = r["trips"]
        conv = t.get("converged", {})
        lines.append(f"| {r['id']} | {r['group']} | {f(r['sharpe_net'])} | {f(lo)} to {f(hi)} | {f(r['sharpe_at_29'])} | "
                     f"{t.get('trips', 0)} | {share(conv.get('share'))} | {share(conv.get('profitable_net'))} |")
    lines += ["", "## Limits", "",
              "- Exploratory: many questions on one data set. Treat single numbers as hypotheses.",
              "- Trade returns are gross on the pair's own capital; a round trip costs twice the one-way rate.",
              ("- 'Converged' is the exit rule firing (the spread back at its formation mean); a trade still open when "
               "the period ends is closed at the next re-selection and counts as not converged."),
              "- The drawdown sources are whole trades that overlapped the fall, so they are a guide, not an attribution.",
              "- The market crisis days are classified with hindsight from the whole sample; they describe, they do not trade."]
    return "\n".join(lines) + "\n"


def main(only: set[str] | None = None) -> None:
    data = Data()
    cache: dict = {}
    factors = load_french_factors()
    spy_full = data.spy.dropna()
    extras: dict[str, Any] = {"liq": load_liquidity(), "factors": factors, "rf": factors["RF"], "market": spy_flags(spy_full)}
    plan = runs()
    done: dict[str, Any] = {}
    if only is None and PARTIAL.exists():
        done = json.loads(PARTIAL.read_text(encoding="utf-8"))
        log(f"resuming: {len(done)} runs already finished")
    blocks: list[dict[str, Any]] = []
    selections: dict[str, pd.DataFrame] = {}
    for rid, group, base, spec_change, over, change in plan:
        if only is not None and rid not in only:
            continue
        if rid in done:
            blocks.append(done[rid]["block"])
            selections[rid] = pd.DataFrame(done[rid]["sel"], columns=["period_start", "a", "b"]).assign(
                period_start=lambda d: pd.to_datetime(d["period_start"]))
            continue
        spec = spec_of(base, **spec_change)
        res, bt_full = run_rules(data, cache, spec, over)
        block, sel = run_block(data, rid, group, base, spec, change, res, bt_full, extras if group == "base" else None)
        blocks.append(jsonable(block))
        selections[rid] = sel
        if only is None:
            sel_rows = [[str(p.date()), a, b] for p, a, b in zip(sel["period_start"], sel["a"], sel["b"], strict=True)]
            done[rid] = {"block": jsonable(block), "sel": sel_rows}
            CACHE.mkdir(parents=True, exist_ok=True)
            PARTIAL.write_text(json.dumps(done), encoding="utf-8")
    if only is not None:
        for b in blocks:
            print(json.dumps({k: b[k] for k in ("id", "sharpe_net", "sharpe_at_29", "trips") if k in b}, default=str)[:600])
        return

    spy = data.spy.loc[data.common_start :].dropna()
    market = {k: v.reindex(spy.index).fillna(False).astype(bool) for k, v in extras["market"].items()}
    flags = {**{n: window_flags(spy.index, {n: span}) for n, span in CRISES.items()},
             **{f"spy_{k}": v for k, v in market.items()}}
    report = {
        "meta": {"generated_at": datetime.now(UTC).isoformat(timespec="seconds"), "data_end": str(data.prices.index[-1].date()),
                 "trading_start": str(data.common_start.date()), "trading_end": str(data.prices.index[-1].date())},
        "protocol": {"exploratory": True, "runs": len(plan), "costs_bps": list(COSTS_BPS), "prefilter": PREFILTER,
                     "entry_grid": [*ENTRY_GRID, 2.0], "stop_grid": list(STOP_GRID), "min_vol": MIN_VOL,
                     "crises": CRISES, "flags": list(FLAG_NAMES), "market_flags": "S&P 500 (SPY) at least 10% under its peak; 21-day volatility in its top decile"},
        "runs": blocks,
        "benchmark": {"risk": risk_table(spy), "rolling": rolling_sharpe(spy),
                      "flags": {n: {"returns": flag_stats(spy, f), "share": float(f.mean())} for n, f in flags.items()}},
        "overlaps": overlaps(selections),
        "tests": p_value_comparison(cache, data),
    }
    OUT.mkdir(exist_ok=True)
    clean = jsonable(report)
    (OUT / "research_checks.json").write_text(json.dumps(clean, indent=1), encoding="utf-8")
    (OUT / "research_checks.md").write_text(markdown(clean), encoding="utf-8")
    PARTIAL.unlink(missing_ok=True)
    log("wrote reports/research_checks.json")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--only", help="comma-separated run ids; prints a short summary and writes nothing")
    args = ap.parse_args()
    main(set(args.only.split(",")) if args.only else None)
