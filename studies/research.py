"""Research question: do same-industry cointegrated pairs in the S&P 500 still earn money
after correcting for multiple testing and after costs?

Protocol, fixed before the first run (nothing below is tuned on the results):

* Data 2010-01-01 .. 2025-12-31, point-in-time S&P 500 membership, pairs inside one GICS
  sub-industry. The first 756 trading days are the first formation window, so trading
  starts at the end of 2012.
* Walk-forward by construction: every 63 trading days the pairs are re-selected from the
  previous 756 days only, then traded, untouched, until the next re-selection.
* Every setting is the live paper bot's own (read from ``BotConfig``): top 20 pairs, at most
  2 per stock, half-life 5-60 days, entry |z| > 2, exit z = 0, 10 bps cost per unit traded,
  break monitor with its default thresholds and 3 votes. Delisted holdings are written down 30%.
* Exactly four variants, a 2 x 2: p < 0.05 raw or Benjamini-Hochberg corrected at 5%,
  each with the break monitor off or on. SPY buy & hold is the yardstick. Nothing else is run.
* Primary outcome: net Sharpe ratio of the corrected variant with the monitor on, with a 95%
  block-bootstrap interval. Verdict rule: interval above 0 -> "edge", below 0 -> "negative",
  never traded -> "no_trades", otherwise "no_evidence" (the Sharpe cannot be told from 0).

Usage:  python -m studies.research
Writes: reports/research.json (read by the API and the Research page) and reports/research.md
"""

from __future__ import annotations

import json
import math
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

from quantlab.bot.config import BotConfig
from quantlab.data import clean_prices, load_prices
from quantlab.engine import BacktestResult, run_backtest
from quantlab.metrics import performance_summary, sharpe_interval
from quantlab.risk import BreakMonitor
from quantlab.strategies.pair_portfolio import PairPortfolioResult, run_pair_portfolio, significant
from quantlab.universe import (
    current_members,
    ever_members,
    load_sp500_gics,
    load_sp500_spells,
    members_on,
    membership_mask,
)

START, END = "2010-01-01", "2025-12-31"
OUT = Path("reports")
EQUITY_EVERY = 5  # one point per week keeps the page's payload small

BOT = BotConfig(groups={})
PARAMS: dict[str, Any] = {
    "formation_days": BOT.formation_days, "trading_days": BOT.reselect_every, "top_k": BOT.top_k,
    "max_pvalue": BOT.max_pvalue, "half_life_range": BOT.half_life_range,
    "max_pairs_per_stock": BOT.max_pairs_per_stock, "entry_z": BOT.entry_z, "exit_z": BOT.exit_z,
    "stop_z": BOT.stop_z,
}
COST = BOT.cost_rate
ALPHA = BOT.max_pvalue

# id, multiple-testing rule, break monitor on
VARIANTS: list[tuple[str, str, bool]] = [
    ("raw", "none", False),
    ("raw_monitor", "none", True),
    ("bh", "bh", False),
    ("bh_monitor", "bh", True),
]
PRIMARY = "bh_monitor"


def num(x: float | None, digits: int = 6) -> float | None:
    """JSON-safe number: NaN and infinity become null."""
    return None if x is None or not math.isfinite(x) else round(float(x), digits)


def verdict(sharpe_ci: list[float | None]) -> str:
    lo, hi = sharpe_ci
    if lo is None or hi is None:
        return "no_trades"
    if lo > 0:
        return "edge"
    if hi < 0:
        return "negative"
    return "no_evidence"


def describe(bt: BacktestResult, spy: pd.Series) -> dict[str, Any]:
    r = bt.net_returns
    net = performance_summary(r, turnover=bt.turnover)
    gross = performance_summary(bt.gross_returns)
    both = pd.concat([r, spy.reindex(r.index)], axis=1).dropna()
    spy_var = both.iloc[:, 1].var()
    beta = both.iloc[:, 0].cov(both.iloc[:, 1]) / spy_var if spy_var > 0 else float("nan")
    lo, hi = sharpe_interval(r)
    equity = (1 + r).cumprod()
    yearly = (1 + r).groupby(pd.DatetimeIndex(r.index).year).prod() - 1
    return {
        "sharpe_net": num(net["sharpe"], 3), "sharpe_net_ci": [num(lo, 3), num(hi, 3)],
        "sharpe_gross": num(gross["sharpe"], 3), "cagr": num(net["cagr"], 4),
        "total_return": num(net["total_return"], 4), "volatility": num(net["volatility"], 4),
        "max_drawdown": num(net["max_drawdown"], 4), "beta_to_spy": num(beta, 3),
        "avg_gross_exposure": num(bt.weights.abs().sum(axis=1).mean(), 4),
        "annual_turnover": num(net["annual_turnover"], 2),
        "yearly": {str(y): num(v, 4) for y, v in yearly.items()},
        "equity": [num(v, 4) for v in equity.iloc[::EQUITY_EVERY]] + [num(equity.iloc[-1], 4)],
    }


def pair_counts(cache: dict, index: pd.Index, raw: PairPortfolioResult, bh: PairPortfolioResult) -> dict[str, Any]:
    """How many pairs each gate lets through, per quarter: the multiple-testing picture."""
    rows = []
    for key in sorted((k for k in cache if k[0] == "pvalues"), key=lambda k: k[1]):
        tested = cache[key]
        p = tested["pvalue"].to_numpy()
        bh_mask = significant(p, ALPHA, "bh")
        passing_bh = set(zip(tested["a"][bh_mask], tested["b"][bh_mask]))
        date = index[key[1]]
        picked = raw.selections[raw.selections["period_start"] == date] if len(raw.selections) else raw.selections
        picked_pairs = list(zip(picked["a"], picked["b"])) if len(picked) else []
        raw_row = raw.tests[raw.tests["period_start"] == date].iloc[0]
        bh_row = bh.tests[bh.tests["period_start"] == date].iloc[0]
        rows.append({
            "period_start": str(date.date()), "n_tested": len(p),
            "n_raw": int((p < ALPHA).sum()), "n_bh": len(passing_bh),
            "n_bonferroni": int(significant(p, ALPHA, "bonferroni").sum()),
            "n_selected_raw": int(raw_row["n_selected"]), "n_selected_bh": int(bh_row["n_selected"]),
            "raw_selected_not_bh": sum(1 for pair in picked_pairs if pair not in passing_bh),
        })
    df = pd.DataFrame(rows)
    selected_raw = df["n_selected_raw"].sum()
    return {
        "periods": rows,
        "summary": {
            "n_periods": len(df),
            "avg_tested": num(df["n_tested"].mean(), 1),
            "avg_by_luck_alone": num(df["n_tested"].mean() * ALPHA, 1),
            "avg_raw": num(df["n_raw"].mean(), 1),
            "avg_bh": num(df["n_bh"].mean(), 1),
            "avg_bonferroni": num(df["n_bonferroni"].mean(), 1),
            "avg_selected_raw": num(df["n_selected_raw"].mean(), 1),
            "avg_selected_bh": num(df["n_selected_bh"].mean(), 1),
            "periods_without_bh_pairs": int((df["n_selected_bh"] == 0).sum()),
            "share_raw_selected_not_bh": num(df["raw_selected_not_bh"].sum() / selected_raw, 3) if selected_raw else None,
        },
    }


def coverage(spells: pd.DataFrame, prices: pd.DataFrame, groups: dict[str, str], index: pd.Index) -> dict[str, Any]:
    """How much of the index at the time the study could actually trade (the survivorship that is left)."""
    shares = []
    for start in range(PARAMS["formation_days"], len(index), PARAMS["trading_days"]):
        members = members_on(spells, index[start])
        usable = [t for t in members if t in groups and t in prices.columns and pd.notna(prices[t].iloc[start])]
        shares.append(len(usable) / len(members))
    return {"avg_members_tradable": num(float(np.mean(shares)), 3), "min_members_tradable": num(float(np.min(shares)), 3)}


def write_markdown(report: dict[str, Any]) -> str:
    def pct(v: float | None) -> str:
        return "-" if v is None else f"{v:.1%}"

    def f2(v: float | None) -> str:
        return "-" if v is None else f"{v:.2f}"

    meta = report["meta"]
    years = (pd.Timestamp(meta["trading_end"]) - pd.Timestamp(meta["trading_start"])).days / 365.25
    lines = [
        (f"# Research: do cointegrated S&P 500 pairs still pay after multiple-testing correction and costs? "
         f"({START[:4]}-{END[:4]})"),
        "",
        (f"Data {START} to {meta['data_end']}; trading {meta['trading_start']} to {meta['trading_end']} "
         f"(the first 3 years are the first formation window). Point-in-time S&P 500, pairs inside one GICS "
         f"sub-industry, re-selected every {PARAMS['trading_days']} trading days from the previous "
         f"{PARAMS['formation_days']} days. Settings are the paper bot's own; costs {COST * 1e4:.0f} bps per "
         f"unit traded. Four variants, fixed in advance."),
        "",
        "| variant | Sharpe gross | Sharpe net | net Sharpe 95% interval | CAGR | max drawdown | beta to SPY | turnover/yr |",
        "|:--|--:|--:|:--|--:|--:|--:|--:|",
    ]
    for v in report["variants"]:
        lo, hi = v["sharpe_net_ci"]
        lines.append(f"| {v['id']} | {f2(v['sharpe_gross'])} | {f2(v['sharpe_net'])} | {f2(lo)} to {f2(hi)} | "
                     f"{pct(v['cagr'])} | {pct(v['max_drawdown'])} | {f2(v['beta_to_spy'])} | {f2(v['annual_turnover'])} |")
    b = report["benchmark"]
    lines.append(f"| SPY buy & hold | - | {f2(b['sharpe_net'])} | - | {pct(b['cagr'])} | {pct(b['max_drawdown'])} | 1.00 | - |")
    s = report["pairs"]["summary"]
    lines += [
        "",
        "## Pairs per quarter, before and after correction",
        "",
        (f"- Tested: {s['avg_tested']} pairs per quarter. By luck alone p < {ALPHA} lets through about "
         f"{s['avg_by_luck_alone']}."),
        (f"- Passing raw p < {ALPHA}: {s['avg_raw']}. After Benjamini-Hochberg: {s['avg_bh']}. "
         f"After Bonferroni: {s['avg_bonferroni']}."),
        (f"- Pairs actually traded per quarter: {s['avg_selected_raw']} raw, {s['avg_selected_bh']} corrected "
         f"({s['periods_without_bh_pairs']} of {s['n_periods']} quarters had no corrected pair at all)."),
        f"- Of the pairs the raw rule trades, {pct(s['share_raw_selected_not_bh'])} would not survive the correction.",
        "",
        f"## Verdict (rule fixed in advance, variant `{PRIMARY}`): `{report['verdict']}`",
        "",
        "## Limits",
        "",
        (f"- Sectors come from today's GICS table, so index members that were later removed cannot be grouped. "
         f"On average {pct(report['coverage']['avg_members_tradable'])} of the index members at each re-selection "
         f"were tradable (worst quarter {pct(report['coverage']['min_members_tradable'])}); the rest is residual "
         f"survivorship bias."),
        "- Pairs share stocks, so the tests are not independent and false positives arrive in clusters.",
        "- Fills at the close, a flat cost, no borrow fee and no market impact: real results would be lower.",
        f"- One sample path of {years:.0f} years; the Sharpe interval says how much of it could be noise.",
        "",
    ]
    return "\n".join(lines)


def main() -> None:
    spells = load_sp500_spells()
    gics = load_sp500_gics()
    groups = dict(zip(gics["ticker"], gics["sub_industry"]))
    companies = dict(zip(gics["ticker"], gics["company"]))

    # Yahoo's end date is exclusive.
    end_exclusive = str((pd.Timestamp(END) + pd.Timedelta(days=1)).date())
    wanted = sorted(set(ever_members(spells, START, END)) | set(current_members(spells)) | {"SPY"})
    prices = clean_prices(load_prices(wanted, START, end_exclusive))
    spy = prices.pop("SPY").pct_change()
    tradable = [t for t in prices.columns if t in groups and prices[t].notna().any()]
    prices = prices[tradable]
    mask = membership_mask(spells, prices.index, tradable)
    print(f"{len(tradable)} tradable tickers of {len(wanted)} wanted, prices {prices.index[0].date()} .. {prices.index[-1].date()}")

    cache: dict = {}
    runs: dict[str, PairPortfolioResult] = {}
    backtests: dict[str, BacktestResult] = {}
    for vid, correction, monitor in VARIANTS:
        runs[vid] = run_pair_portfolio(
            prices, groups, universe=mask, selection_cache=cache, companies=companies, correction=correction,
            break_monitor=BreakMonitor(break_votes=BOT.break_votes) if monitor else None, **PARAMS)
        backtests[vid] = run_backtest(prices, runs[vid].weights, COST)
        r = backtests[vid].net_returns
        print(f"{vid:12s} net Sharpe {performance_summary(r)['sharpe']:+.2f}  pairs/qtr {runs[vid].tests['n_selected'].mean():.1f}")

    variants = []
    for vid, correction, monitor in VARIANTS:
        d = describe(backtests[vid], spy)
        d.update({"id": vid, "correction": correction, "monitor": monitor, "risk_exits": len(runs[vid].risk_exits)})
        variants.append(d)

    first = backtests["raw"].net_returns
    spy_r = spy.reindex(first.index).fillna(0)
    spy_eq = (1 + spy_r).cumprod()
    spy_s = performance_summary(spy_r)
    benchmark = {
        "id": "spy", "sharpe_net": num(spy_s["sharpe"], 3), "cagr": num(spy_s["cagr"], 4),
        "max_drawdown": num(spy_s["max_drawdown"], 4), "total_return": num(spy_s["total_return"], 4),
        "yearly": {str(y): num(v, 4) for y, v in ((1 + spy_r).groupby(pd.DatetimeIndex(spy_r.index).year).prod() - 1).items()},
        "equity": [num(v, 4) for v in spy_eq.iloc[::EQUITY_EVERY]] + [num(spy_eq.iloc[-1], 4)],
    }
    dates = [str(d.date()) for d in first.index[::EQUITY_EVERY]] + [str(first.index[-1].date())]

    primary = next(v for v in variants if v["id"] == PRIMARY)
    report = {
        "meta": {
            "generated_at": datetime.now(UTC).strftime("%Y-%m-%d"), "data_start": START,
            "data_end": str(prices.index[-1].date()), "trading_start": str(first.index[0].date()),
            "trading_end": str(first.index[-1].date()), "n_tickers": len(tradable),
        },
        "protocol": {**{k: (list(v) if isinstance(v, tuple) else v) for k, v in PARAMS.items()},
                     "cost_rate": COST, "alpha": ALPHA, "delisting_writedown": 0.30, "primary": PRIMARY,
                     "variants": [{"id": v, "correction": c, "monitor": m} for v, c, m in VARIANTS]},
        "dates": dates,
        "variants": variants,
        "benchmark": benchmark,
        "pairs": pair_counts(cache, prices.index, runs["raw"], runs["bh"]),
        "coverage": coverage(spells, prices, groups, prices.index),
        "verdict": verdict(primary["sharpe_net_ci"]),
    }
    OUT.mkdir(exist_ok=True)
    (OUT / "research.json").write_text(json.dumps(report, allow_nan=False, indent=1), encoding="utf-8")
    (OUT / "research.md").write_text(write_markdown(report), encoding="utf-8")
    print(f"verdict: {report['verdict']}\nWrote {OUT / 'research.json'} and {OUT / 'research.md'}")


if __name__ == "__main__":
    main()
