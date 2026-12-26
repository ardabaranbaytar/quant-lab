"""Second look at the Research question: Gatev's distance method against Engle-Granger, robustness,
costs, where the return comes from, and change over time. EXPLORATORY: unlike studies.research, the
main result of that study was declared in advance; this one asks many more questions of the same
data, so it reports how many looks it took and shows every cell of every grid, never only the best.

Windows and settings are fixed here, not tuned on results:

* Same data, universe and costs as studies.research (point-in-time S&P 500, the paper bot's own
  settings: 10 bps per unit traded, top 20, at most 2 pairs per stock, entry |z| > 2, exit at 0).
* Ten variants: Engle-Granger raw / Benjamini-Hochberg and the distance method (same sub-industry
  with the bot's windows 756/63, same sub-industry with Gatev's windows 252/126, all stocks with
  Gatev's windows), each with the break monitor off and on.
* Every variant is scored on one common window (from the first day the bot's own windows trade).
* Random-pairs null: 3 x ``--draws`` runs of the same rules on random same-sub-industry pairs.
* Parameter grid: formation {252, 504, 756} x entry {1.5, 2, 2.5} x half-life {5-60, 5-30, 10-90}
  for Engle-Granger (27 cells) and formation x entry for the distance method (9 cells).
* Factors: Fama-French five, momentum and short-term reversal (Kenneth French's library).

Usage:  python -m studies.research_extended [--draws 200]
Writes: reports/research_extended.json (read by the API and the Research page), reports/research_extended.md
"""

from __future__ import annotations

import argparse
import json
import math
import time
from dataclasses import replace
from datetime import UTC, datetime
from itertools import product
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

from quantlab.data import clean_prices, load_prices
from quantlab.engine import BacktestResult, run_backtest
from quantlab.metrics import sharpe_interval
from quantlab.research.analysis import (
    capital_view,
    cost_table,
    delisting_view,
    left_index_share,
    leg_split,
    pair_overlap,
    rolling_band,
    sector_split,
    sharpe_ratio,
    time_view,
    window_stats,
)
from quantlab.research.french import factor_regression, load_french_factors
from quantlab.risk import BreakMonitor
from quantlab.strategies.pair_portfolio import PairPortfolioResult, run_pair_portfolio
from quantlab.strategies.pair_selectors import distance_selector, random_selector
from quantlab.universe import (
    current_members,
    ever_members,
    load_sp500_gics,
    load_sp500_spells,
    membership_mask,
)
from studies.research import BOT, COST, END, EQUITY_EVERY, PARAMS, START, describe

OUT = Path("reports")
CACHE = Path(".cache/research")
COSTS_BPS = (5, 10, 20, 30)
BORROW = (0.005, 0.01, 0.02)
CRISES = {"covid": ("2020-02-19", "2020-06-30"), "rates2022": ("2022-01-01", "2022-12-31")}
SPLIT = "2020-01-01"
DEEP_OFFSET = 100  # "pairs 101-120": skip the first 100 ranks

# id, method, formation, trading, universe, correction, monitor
VARIANTS: list[dict[str, Any]] = [
    {"id": "eg_raw", "method": "engle_granger", "formation": 756, "trading": 63, "universe": "sub_industry", "correction": "none", "monitor": False},
    {"id": "eg_raw_monitor", "method": "engle_granger", "formation": 756, "trading": 63, "universe": "sub_industry", "correction": "none", "monitor": True},
    {"id": "eg_bh", "method": "engle_granger", "formation": 756, "trading": 63, "universe": "sub_industry", "correction": "bh", "monitor": False},
    {"id": "eg_bh_monitor", "method": "engle_granger", "formation": 756, "trading": 63, "universe": "sub_industry", "correction": "bh", "monitor": True},
    {"id": "d_same", "method": "distance", "formation": 756, "trading": 63, "universe": "sub_industry", "correction": "none", "monitor": False},
    {"id": "d_same_monitor", "method": "distance", "formation": 756, "trading": 63, "universe": "sub_industry", "correction": "none", "monitor": True},
    {"id": "d_gatev", "method": "distance", "formation": 252, "trading": 126, "universe": "sub_industry", "correction": "none", "monitor": False},
    {"id": "d_gatev_monitor", "method": "distance", "formation": 252, "trading": 126, "universe": "sub_industry", "correction": "none", "monitor": True},
    {"id": "d_all", "method": "distance", "formation": 252, "trading": 126, "universe": "all", "correction": "none", "monitor": False},
    {"id": "d_all_monitor", "method": "distance", "formation": 252, "trading": 126, "universe": "all", "correction": "none", "monitor": True},
]
# (null id, variant it is compared with, spread model, formation, trading)
NULLS = [("null_ols", "eg_raw", "ols", 756, 63), ("null_distance", "d_same", "distance", 756, 63),
         ("null_gatev", "d_gatev", "distance", 252, 126)]
DEPTH = [("d_gatev", 252, 126, "sub_industry"), ("d_all", 252, 126, "all")]
GRID_FORMATION, GRID_ENTRY, GRID_HALF_LIFE = (252, 504, 756), (1.5, 2.0, 2.5), ((5, 60), (5, 30), (10, 90))

T0 = time.time()


def log(msg: str) -> None:
    print(f"[{(time.time() - T0) / 60:5.1f} min] {msg}", flush=True)


def jsonable(x: Any) -> Any:
    """Plain JSON: numpy scalars become numbers, NaN and infinity become null, floats are rounded."""
    if isinstance(x, dict):
        return {str(k): jsonable(v) for k, v in x.items()}
    if isinstance(x, list | tuple):
        return [jsonable(v) for v in x]
    if isinstance(x, np.floating | float):
        return None if not math.isfinite(float(x)) else round(float(x), 5)
    if isinstance(x, np.integer):
        return int(x)
    if isinstance(x, np.bool_):
        return bool(x)
    return x


# ------------------------------------------------------------------ data and p-value cache


class Data:
    def __init__(self) -> None:
        self.spells = load_sp500_spells()
        gics = load_sp500_gics()
        self.groups = dict(zip(gics["ticker"], gics["sub_industry"]))
        self.companies = dict(zip(gics["ticker"], gics["company"]))
        self.sectors = dict(zip(gics["ticker"], gics["sector"]))
        end_exclusive = str((pd.Timestamp(END) + pd.Timedelta(days=1)).date())
        wanted = sorted(set(ever_members(self.spells, START, END)) | set(current_members(self.spells)) | {"SPY"})
        prices = clean_prices(load_prices(wanted, START, end_exclusive))
        self.spy = prices.pop("SPY").pct_change()
        tradable = [t for t in prices.columns if t in self.groups and prices[t].notna().any()]
        self.prices = prices[tradable]
        self.mask = membership_mask(self.spells, self.prices.index, tradable)
        self.all_groups = dict.fromkeys(tradable, "all")
        self.common_start = self.prices.index[PARAMS["formation_days"]]
        log(f"{len(tradable)} tradable tickers, prices {self.prices.index[0].date()} .. {self.prices.index[-1].date()}, "
            f"common window from {self.common_start.date()}")

    def universe_groups(self, universe: str) -> dict[str, str]:
        return self.all_groups if universe == "all" else self.groups


def _pvalue_file(data: Data, formation: int) -> Path:
    idx = data.prices.index
    return CACHE / f"pvalues_{formation}_{len(idx)}_{data.prices.shape[1]}_{idx[-1].date()}.parquet"


_LOADED: set[int] = set()
_SAVED: dict[int, int] = {}


def load_pvalues(cache: dict, data: Data, formation: int) -> None:
    """Fill ``cache`` with the cointegration tests of earlier runs (they are the slow part)."""
    if formation in _LOADED:
        return
    _LOADED.add(formation)
    path = _pvalue_file(data, formation)
    if path.exists():
        for start, g in pd.read_parquet(path).groupby("start"):
            cache[("pvalues", int(str(start)), formation)] = g.drop(columns="start").reset_index(drop=True)
        _SAVED[formation] = sum(1 for k in cache if k[0] == "pvalues" and k[2] == formation)
        log(f"cointegration p-values for formation {formation}: read from disk")


def save_pvalues(cache: dict, data: Data, formation: int) -> None:
    keys = [k for k in cache if k[0] == "pvalues" and k[2] == formation]
    if len(keys) > _SAVED.get(formation, 0):
        CACHE.mkdir(parents=True, exist_ok=True)
        pd.concat([cache[k].assign(start=k[1]) for k in keys if len(cache[k])]).to_parquet(_pvalue_file(data, formation))
        _SAVED[formation] = len(keys)


# ------------------------------------------------------------------ running one variant


def run_spec(data: Data, cache: dict, spec: dict[str, Any], attribution: bool = False, **over: Any) -> tuple[PairPortfolioResult, BacktestResult]:
    kw: dict[str, Any] = {**PARAMS, "formation_days": spec["formation"], "trading_days": spec["trading"], **over}
    groups = data.universe_groups(spec["universe"])
    monitor = BreakMonitor(break_votes=BOT.break_votes) if spec.get("monitor") else None
    if spec["method"] == "distance":
        selector = distance_selector(groups, top_k=kw["top_k"], max_pairs_per_stock=kw["max_pairs_per_stock"],
                                     rank_offset=spec.get("rank_offset", 0), companies=data.companies)
        res = run_pair_portfolio(data.prices, groups, universe=data.mask, companies=data.companies,
                                 selector=selector, break_monitor=monitor, **kw)
    else:
        load_pvalues(cache, data, spec["formation"])
        res = run_pair_portfolio(data.prices, groups, universe=data.mask, selection_cache=cache,
                                 companies=data.companies, correction=spec["correction"], break_monitor=monitor, **kw)
        save_pvalues(cache, data, spec["formation"])
    return res, run_backtest(data.prices, res.weights, COST, attribution=attribution)


def sliced(bt: BacktestResult, start: pd.Timestamp) -> BacktestResult:
    """The same result restricted to the common window."""
    d = bt.delistings
    return replace(
        bt, gross_returns=bt.gross_returns.loc[start:], net_returns=bt.net_returns.loc[start:],
        weights=bt.weights.loc[start:], turnover=bt.turnover.loc[start:], costs=bt.costs.loc[start:],
        delistings=d[pd.to_datetime(d["date"]) >= start] if len(d) else d,
        long_returns=bt.long_returns.loc[start:], short_returns=bt.short_returns.loc[start:],
        asset_returns=None if bt.asset_returns is None else bt.asset_returns.loc[start:])


def period_ends(idx: pd.Index, formation: int, trading: int) -> dict[pd.Timestamp, pd.Timestamp]:
    return {idx[s]: idx[min(s + trading, len(idx)) - 1] for s in range(formation, len(idx), trading)}


def net_sharpe(bt: BacktestResult, start: pd.Timestamp) -> float:
    r = bt.net_returns.loc[start:]
    return sharpe_ratio(r) if len(r) > 1 else float("nan")


# ------------------------------------------------------------------ the sections


def variant_report(data: Data, spec: dict[str, Any], res: PairPortfolioResult, bt_full: BacktestResult,
                   factors: pd.DataFrame, with_sectors: bool) -> dict[str, Any]:
    bt = sliced(bt_full, data.common_start)
    sel = res.selections[res.selections["period_start"] >= data.common_start] if len(res.selections) else res.selections
    d = describe(bt, data.spy)
    d.pop("yearly")
    equity = d.pop("equity")
    ends = period_ends(data.prices.index, spec["formation"], spec["trading"])
    out: dict[str, Any] = {
        **{k: spec[k] for k in ("id", "method", "formation", "trading", "universe", "correction", "monitor")},
        "own_trading_start": str(bt_full.net_returns.index[0].date()),
        "avg_pairs": float(res.tests.loc[res.tests["period_start"] >= data.common_start, "n_selected"].mean()),
        **d,
        "costs": cost_table(bt, COSTS_BPS, BORROW, base_bps=COST * 1e4),
        "capital": capital_view(bt),
        "legs": leg_split(bt),
        "time": time_view(bt.net_returns, SPLIT, CRISES),
        "delisting": {**delisting_view(bt), "left_index_share": left_index_share(sel, data.mask, ends)},
        "factors": factor_regression(bt.net_returns, factors),
        "sectors": sector_split(bt, data.sectors) if with_sectors else None,
        "equity": equity,
    }
    return out


def delisting_sensitivity(data: Data, res: PairPortfolioResult) -> dict[str, float]:
    return {mode: net_sharpe(run_backtest(data.prices, res.weights, COST, delisting=mode), data.common_start)
            for mode in ("last_price", "shumway", "total_loss")}


def depth_report(data: Data, cache: dict, base: dict[str, BacktestResult], pairs_top: dict[str, float]) -> list[dict[str, Any]]:
    out = []
    for vid, formation, trading, universe in DEPTH:
        spec = {"method": "distance", "formation": formation, "trading": trading, "universe": universe,
                "correction": "none", "monitor": False, "rank_offset": DEEP_OFFSET}
        res, deep_full = run_spec(data, cache, spec)
        top = sliced(base[vid], data.common_start).gross_returns
        deep = sliced(deep_full, data.common_start).gross_returns
        both = pd.concat([top, deep], axis=1, keys=["top", "deep"]).dropna()
        when = pd.DatetimeIndex(both.index)
        monthly = (1 + both).groupby([when.year, when.month]).prod() - 1

        def corr(frame: pd.DataFrame) -> float:
            return float(frame["top"].corr(frame["deep"])) if len(frame) > 20 else float("nan")

        crisis = {name: both.loc[a:b] for name, (a, b) in CRISES.items()}
        in_crisis = pd.Series(False, index=both.index)
        for part in crisis.values():
            in_crisis.loc[part.index] = True
        rolling = both["top"].rolling(252).corr(both["deep"]).iloc[::EQUITY_EVERY]
        out.append({
            "id": vid, "offset": DEEP_OFFSET,
            "avg_pairs_top": pairs_top[vid], "avg_pairs_deep": float(res.tests["n_selected"].mean()),
            "sharpe_top": sharpe_ratio(top), "sharpe_deep": sharpe_ratio(deep),
            "corr_daily": {"all": corr(both), **{k: corr(v) for k, v in crisis.items()}, "other": corr(both[~in_crisis])},
            "corr_monthly": float(monthly["top"].corr(monthly["deep"])),
            "rolling": [None if not math.isfinite(v) else v for v in rolling.to_numpy()],
        })
        log(f"depth {vid}: daily correlation {out[-1]['corr_daily']['all']:+.2f}")  # type: ignore[index]
    return out


def null_report(data: Data, cache: dict, base: dict[str, BacktestResult], draws: int) -> list[dict[str, Any]]:
    out = []
    groups = data.groups
    for n_i, (nid, vid, model, formation, trading) in enumerate(NULLS):
        selected_net = net_sharpe(base[vid], data.common_start)
        selected_gross = sharpe_ratio(sliced(base[vid], data.common_start).gross_returns)
        net_s, gross_s = [], []
        for k in range(draws):
            sel = random_selector(groups, np.random.default_rng(10_000 * (n_i + 1) + k),
                                  model=model, top_k=PARAMS["top_k"], max_pairs_per_stock=PARAMS["max_pairs_per_stock"],
                                  companies=data.companies)
            res = run_pair_portfolio(data.prices, groups, universe=data.mask, companies=data.companies,
                                     selector=sel, **{**PARAMS, "formation_days": formation, "trading_days": trading})
            bt = sliced(run_backtest(data.prices, res.weights, COST), data.common_start)
            net_s.append(sharpe_ratio(bt.net_returns))
            gross_s.append(sharpe_ratio(bt.gross_returns))
            if (k + 1) % 20 == 0:
                log(f"{nid}: {k + 1}/{draws} draws")
        net_a, gross_a = np.array(net_s), np.array(gross_s)
        counts, edges = np.histogram(net_a, bins=20)
        out.append({
            "id": nid, "compared_with": vid, "model": model, "formation": formation, "trading": trading, "draws": draws,
            "selected_net": selected_net, "selected_gross": selected_gross,
            "random_net": {f"q{q}": float(np.quantile(net_a, q / 100)) for q in (5, 25, 50, 75, 95)} | {"mean": float(net_a.mean())},
            "random_gross": {f"q{q}": float(np.quantile(gross_a, q / 100)) for q in (5, 25, 50, 75, 95)} | {"mean": float(gross_a.mean())},
            "share_random_at_least_selected_net": float((net_a >= selected_net).mean()),
            "share_random_at_least_selected_gross": float((gross_a >= selected_gross).mean()),
            "hist": {"counts": counts.tolist(), "edges": edges.tolist()},
        })
        log(f"{nid}: selected net Sharpe {selected_net:+.2f}, random median {np.median(net_a):+.2f}, "
            f"{out[-1]['share_random_at_least_selected_net']:.0%} of random draws at least as good")
    return out


def grid_report(data: Data, cache: dict) -> dict[str, Any]:
    def cell(spec: dict[str, Any], **over: Any) -> float:
        _, bt = run_spec(data, cache, spec, **over)
        return net_sharpe(bt, data.common_start)

    eg = []
    for f_, e, hl in product(GRID_FORMATION, GRID_ENTRY, GRID_HALF_LIFE):
        spec = {"method": "engle_granger", "formation": f_, "trading": 63, "universe": "sub_industry", "correction": "none", "monitor": False}
        eg.append({"formation": f_, "entry": e, "half_life": f"{hl[0]}-{hl[1]}", "sharpe": cell(spec, entry_z=e, half_life_range=hl),
                   "default": (f_, e, hl) == (756, 2.0, (5, 60))})
        log(f"grid EG {f_}/{e}/{hl}: {eg[-1]['sharpe']:+.2f}")
    dist = []
    for f_, e in product(GRID_FORMATION, GRID_ENTRY):
        spec = {"method": "distance", "formation": f_, "trading": 63, "universe": "sub_industry", "correction": "none", "monitor": False}
        dist.append({"formation": f_, "entry": e, "sharpe": cell(spec, entry_z=e), "default": (f_, e) == (756, 2.0)})
        log(f"grid distance {f_}/{e}: {dist[-1]['sharpe']:+.2f}")

    def summary(cells: list[dict[str, Any]]) -> dict[str, Any]:
        s = np.array([c["sharpe"] for c in cells])
        default = next(c["sharpe"] for c in cells if c["default"])
        return {"cells": len(s), "min": float(s.min()), "median": float(np.median(s)), "max": float(s.max()),
                "share_positive": float((s > 0).mean()), "default": default,
                "default_rank": int((s > default).sum()) + 1}

    return {"engle_granger": {"cells": eg, "summary": summary(eg)}, "distance": {"cells": dist, "summary": summary(dist)}}


# ------------------------------------------------------------------ markdown


def write_markdown(rep: dict[str, Any]) -> str:
    def f2(v: float | None) -> str:
        return "-" if v is None else f"{v:+.2f}"

    def pct(v: float | None, d: int = 1) -> str:
        return "-" if v is None else f"{v:.{d}%}"

    def num1(v: float | None) -> str:
        return "-" if v is None else f"{v:.1f}"

    lines = [
        "# Research, second look (exploratory)", "",
        (f"Common window {rep['meta']['trading_start']} to {rep['meta']['trading_end']}. This study asks many more "
         f"questions of the same data as the first one; nothing here was declared in advance, and the looks it took "
         f"are counted: {rep['protocol']['looks']}."), "",
        "| variant | method | windows | universe | monitor | Sharpe net | 95% interval | Sharpe gross | breakeven bps | pairs/period | capital in use |",
        "|:--|:--|:--|:--|:--|--:|:--|--:|--:|--:|--:|",
    ]
    for v in rep["variants"]:
        lo, hi = v["sharpe_net_ci"]
        lines.append(f"| {v['id']} | {v['method']}{'+BH' if v['correction'] == 'bh' else ''} | {v['formation']}/{v['trading']} | "
                     f"{v['universe']} | {'on' if v['monitor'] else 'off'} | {f2(v['sharpe_net'])} | {f2(lo)} to {f2(hi)} | "
                     f"{f2(v['sharpe_gross'])} | {num1(v['costs']['breakeven_bps'])} | {num1(v['avg_pairs'])} | "
                     f"{pct(v['capital']['capital_in_use'], 0)} |")
    lines += ["", "## Do the two methods choose the same pairs?", ""]
    o = rep["overlap"]
    lines.append(f"Engle-Granger raw ({num1(o['avg_a'])} pairs/quarter) and distance ({num1(o['avg_b'])}) share "
                 f"{f2(o['avg_shared'])} pairs per quarter on average (Jaccard {f2(o['avg_jaccard'])}); "
                 f"{o['periods_with_overlap']} of {len(o['periods'])} quarters share any.")
    lines += ["", "## Random pairs versus selected pairs (net Sharpe)", "",
              "| null | compared with | selected | random median | random 5%-95% | share of random draws at least as good |", "|:--|:--|--:|--:|:--|--:|"]
    for n in rep["bootstrap"]:
        r = n["random_net"]
        lines.append(f"| {n['id']} | {n['compared_with']} | {f2(n['selected_net'])} | {f2(r['q50'])} | {f2(r['q5'])} to {f2(r['q95'])} | "
                     f"{pct(n['share_random_at_least_selected_net'], 0)} |")
    g = rep["grid"]
    eg, di = g["engle_granger"]["summary"], g["distance"]["summary"]
    lines += ["", "## Parameter grid (net Sharpe, every cell reported in the JSON)", "",
              (f"Engle-Granger: {eg['cells']} cells, min {f2(eg['min'])}, median {f2(eg['median'])}, max {f2(eg['max'])}; "
               f"the bot's default is rank {eg['default_rank']}."),
              (f"Distance: {di['cells']} cells, min {f2(di['min'])}, median {f2(di['median'])}, max {f2(di['max'])}; "
               f"default rank {di['default_rank']}."), "",
              "## Limits", "",
              "- Exploratory: many questions on one data set. Treat single numbers as hypotheses.",
              "- Borrow fees are flat scenarios, not measured. No bid-ask data, so the 10 bps is a convention, not an estimate.",
              "- Delisted names mostly have no free price data, so delisting losses are under-represented.",
              "- Gatev's own design used overlapping portfolios and all stocks from 1962; this is an adaptation (log prices, dollar-neutral legs).", ""]
    return "\n".join(lines)


# ------------------------------------------------------------------ main


def main(draws: int = 200) -> None:
    data = Data()
    cache: dict = {}
    factors = load_french_factors()
    log(f"factors {factors.index[0].date()} .. {factors.index[-1].date()}")

    results: dict[str, tuple[PairPortfolioResult, BacktestResult]] = {}
    pairs_per_period: dict[str, float] = {}
    for spec in VARIANTS:
        results[spec["id"]] = run_spec(data, cache, spec, attribution=True)
        pairs_per_period[spec["id"]] = float(results[spec["id"]][0].tests["n_selected"].mean())
        log(f"{spec['id']:16s} net Sharpe {net_sharpe(results[spec['id']][1], data.common_start):+.2f}, "
            f"pairs/period {pairs_per_period[spec['id']]:.1f}")

    variants = [variant_report(data, spec, *results[spec["id"]], factors, with_sectors=not spec["monitor"]) for spec in VARIANTS]
    for v in variants:
        if v["id"] in ("eg_raw_monitor", "d_gatev"):
            v["delisting"]["sensitivity"] = delisting_sensitivity(data, results[v["id"]][0])
    by_id = {v["id"]: v for v in variants}

    overlap = pair_overlap(results["eg_raw"][0].selections, results["d_same"][0].selections)
    base = {vid: results[vid][1] for vid in ("eg_raw", "d_same", "d_gatev", "d_all")}
    depth = depth_report(data, cache, base, pairs_per_period)
    bootstrap = null_report(data, cache, base, draws)
    grid = grid_report(data, cache)

    live_net = sliced(results["eg_raw_monitor"][1], data.common_start).net_returns
    first = sliced(results["eg_raw"][1], data.common_start).net_returns
    spy_r = data.spy.reindex(first.index).fillna(0)
    looks = (f"{len(VARIANTS)} variants, {len(DEPTH)} depth portfolios, {draws * len(NULLS)} random-pair runs, "
             f"{len(grid['engle_granger']['cells']) + len(grid['distance']['cells'])} grid cells, {len(variants)} factor regressions")
    report = {
        "meta": {"generated_at": datetime.now(UTC).strftime("%Y-%m-%d"), "data_end": str(data.prices.index[-1].date()),
                 "trading_start": str(first.index[0].date()), "trading_end": str(first.index[-1].date()),
                 "factors_end": str(factors.index[-1].date())},
        "protocol": {"exploratory": True, "looks": looks, "costs_bps": list(COSTS_BPS), "borrow": list(BORROW),
                     "draws": draws, "grid": {"formation": list(GRID_FORMATION), "entry": list(GRID_ENTRY),
                                              "half_life": [list(h) for h in GRID_HALF_LIFE]},
                     "crises": {k: list(v) for k, v in CRISES.items()}, "split": SPLIT, "deep_offset": DEEP_OFFSET},
        "dates": [str(d.date()) for d in first.index[::EQUITY_EVERY]] + [str(first.index[-1].date())],
        "variants": variants,
        "benchmark": {"sharpe_net": sharpe_ratio(spy_r), "crises": {k: window_stats(spy_r, *v) for k, v in CRISES.items()}},
        "overlap": overlap, "depth": depth, "bootstrap": bootstrap, "grid": grid,
        "live": {"variant": "eg_raw_monitor", "min_days": 63, "band": rolling_band(live_net),
                 "sharpe_ci": list(sharpe_interval(live_net))},
    }
    OUT.mkdir(exist_ok=True)
    (OUT / "research_extended.json").write_text(json.dumps(jsonable(report), allow_nan=False, indent=1), encoding="utf-8")
    (OUT / "research_extended.md").write_text(write_markdown(jsonable(report)), encoding="utf-8")
    log(f"wrote {OUT / 'research_extended.json'}; summary: {by_id['eg_raw']['sharpe_net']:+.2f} (EG) vs {by_id['d_same']['sharpe_net']:+.2f} (distance)")


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--draws", type=int, default=200, help="random-pair runs per null (default 200)")
    main(ap.parse_args().draws)
