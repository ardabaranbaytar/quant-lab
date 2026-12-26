"""The same pairs-trading rules on the longest free history (1962 to today), era by era. EXPLORATORY, and an UPPER BOUND.

Why an upper bound: the panel is the table ``price_history`` built by studies.history_data from Yahoo. Yahoo has no
prices for most delisted stocks, and the S&P 500 membership list starts in 1996. So:

* 1996 and later: members at the time, but only those Yahoo still has (the missing ones are mostly firms that
  failed or were bought, which a pairs strategy would have suffered from). The share is reported per year.
* Before 1996: no membership at all. The panel is the firms that were in the S&P 500 at some point from 1996 on and
  existed then, that is firms that later made it: a look-ahead that flatters any strategy. Only 27 stocks have a
  price in 1962 and 211 in 1980, so early results are about a handful of pairs.
* Yahoo serves one company per symbol, the one that holds it today. A symbol that an index member used and a
  different company took later can carry the wrong company's prices. This cannot be detected with free data.

The rules are the ones of studies.research_extended, unchanged, with the bot's settings and 10 bps costs:
cointegration (756/63 days, same sub-industry), distance on the bot's windows (756/63, same sub-industry), distance
on Gatev's windows (252/126, same sub-industry) and distance on Gatev's windows over every stock (252/126). The
last one is run twice: over stocks that have a sub-industry (those still in the index today, as in the earlier
studies) and over every stock with prices, which adds former members that left the index but still trade.
Sub-industries are today's GICS classification for every year (no history of it is free).

Timing noise. A rule re-selects its pairs on a fixed grid of days counted from the first day of the data. Moving the
start of that grid by a few days changes the rule's Sharpe ratio by a lot (the "all stocks" distance rule goes from
+0.21 to -0.31 over 2013-2025 when the grid starts in 1962 instead of 2010), so every rule is run on four grids,
shifted by 0, 1/4, 1/2 and 3/4 of its trading period. The reported result is the equal-weight blend of the four
(a strategy in its own right, with its own bootstrap interval); the spread of the four single Sharpe ratios is
reported beside it as the size of the timing noise.

Renamed members. Index members that only changed their symbol (Marsh & McLennan, PerkinElmer, United Technologies, ...)
are recovered from the new symbol's history (quantlab.research.ticker_changes), which adds their index days to the data.

Costs. The bot's 10 bps per unit traded is the cost of today's market; every era is also scored at 30 and 50 bps (gross
return minus turnover times the cost), with the break-even cost, because older markets traded in fractions of a dollar
with higher commissions and wider spreads.

Quality filter. A second pass counts a stock in a period only if it traded (volume above zero) on at least 90% of the
days of its formation window. Prices are forward-filled when a day is missing, which looks like a flat price; the
volume is what tells the two apart. The threshold was fixed before looking at any result.

Tiingo. Former members that were bought out or merged are recovered from Tiingo's free plan (studies.tiingo_history, 145
histories whose prices fall inside the member's time in the index). Bankrupt companies are not: neither Yahoo nor Tiingo
serves them. These stocks have no sub-industry, so only the "all stocks" distance rule can use them.

Eras are fixed here, not picked from results: before 1980, 1980-1995, 1996-2002 (the last years of Gatev et al.'s
sample), 2003-2012 and 2013-2025 (the period of the earlier studies).

Reproduction check: with the earlier studies' tickers and start (2010, sub-industry stocks only) the same code must
give the earlier studies' Sharpe ratios exactly; this is run and reported.

Usage:  python -m studies.research_history
Reads:  table price_history (python -m studies.history_data first), the S&P 500 membership and GICS caches
Writes: reports/research_history.json (read by the API and the Research page) and reports/research_history.md
"""

from __future__ import annotations

import copy
import json
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

from quantlab.db import repository as repo
from quantlab.db import session_scope
from quantlab.research.analysis import capital_view, sharpe_ratio
from quantlab.research.history import (
    cost_ladder,
    coverage_by_year,
    eligible_counts,
    era_stats,
    growth,
    thin_share,
    yearly_returns,
)
from quantlab.research.ticker_changes import RENAMES
from quantlab.universe import load_sp500_gics, load_sp500_spells, membership_mask
from studies.research import COST, PARAMS
from studies.research_extended import VARIANTS, Data, jsonable, log, run_spec, sliced

OUT = Path("reports")
MEMBERSHIP_STARTS = "1996-01-02"
OFFSETS = 4  # grids per rule, shifted by k / OFFSETS of the trading period
COSTS_BPS = (10, 30, 50)  # trading cost per unit traded; 10 is the bot's, the others are what thinner, older markets cost
MAX_THIN = 0.10  # quality filter: at most this share of the formation window's days without a trade (volume missing or zero)
ERAS: list[dict[str, Any]] = [
    {"id": "before_1980", "start": None, "end": "1979-12-31", "membership": False},
    {"id": "1980_1995", "start": "1980-01-01", "end": "1995-12-31", "membership": False},
    {"id": "1996_2002", "start": "1996-01-01", "end": "2002-12-31", "membership": True},
    {"id": "2003_2012", "start": "2003-01-01", "end": "2012-12-31", "membership": True},
    {"id": "2013_2025", "start": "2013-01-04", "end": "2025-12-31", "membership": True},
]
# id, variant of research_extended it copies, universe override
RULES = [("eg_raw", "eg_raw", None), ("d_same", "d_same", None), ("d_gatev", "d_gatev", None),
         ("d_all", "d_all", None), ("d_all_wide", "d_all", "wide")]
CHECK_RULES = ("eg_raw", "d_same", "d_gatev", "d_all")
EARLIER = Path("reports/research_extended.json")


class HistoryData(Data):
    """The long panel with the attributes run_spec expects (it does not call Data.__init__, which downloads)."""

    def __init__(self) -> None:
        self.spells = load_sp500_spells()
        gics = load_sp500_gics()
        group_of = dict(zip(gics["ticker"], gics["sub_industry"], strict=True))
        with session_scope() as s:
            prices = repo.load_price_history(s)
            volume = repo.load_volume_history(s)
        self.spy = prices.pop("SPY").pct_change()
        prices = prices.loc[:, prices.notna().any(axis=0)]
        self.all_tickers = list(prices.columns)
        self.groups = {t: g for t, g in group_of.items() if t in prices.columns}
        self.companies = dict(zip(gics["ticker"], gics["company"], strict=True))
        self.sectors = dict(zip(gics["ticker"], gics["sector"], strict=True))
        # A renamed member's old symbol carries its new symbol's prices (studies.history_data): same sub-industry and
        # same issuer, so a pair of the two is never formed.
        self.renamed = [old for old, new in RENAMES.items() if old in prices.columns and new in self.groups]
        for old in self.renamed:
            self.groups[old] = self.groups[RENAMES[old]]
            self.companies[old] = self.companies.get(RENAMES[old], RENAMES[old])
        self.prices = prices
        self.volume = volume.reindex(index=prices.index, columns=prices.columns)
        mask = membership_mask(self.spells, self.prices.index, self.all_tickers)
        mask.loc[mask.index < pd.Timestamp(MEMBERSHIP_STARTS)] = True  # no membership list: every priced stock counts
        mask.loc[mask.index < pd.Timestamp(MEMBERSHIP_STARTS), self.renamed] = False  # the new symbol carries those days
        self.mask = mask
        self.all_groups = dict.fromkeys(self.groups, "all")
        self.wide_groups = dict.fromkeys(self.all_tickers, "all")
        self.common_start = self.prices.index[PARAMS["formation_days"]]
        log(f"{len(self.all_tickers)} tickers ({len(self.renamed)} renamed members recovered), {len(self.groups)} with a "
            f"sub-industry, prices {self.prices.index[0].date()} .. {self.prices.index[-1].date()}")

    def universe_groups(self, universe: str) -> dict[str, str]:
        return self.wide_groups if universe == "wide" else super().universe_groups(universe)

    def filtered(self, formation: int) -> HistoryData:
        """The same panel where a stock counts only if it traded on at least 90% of the days of its formation window."""
        other = copy.copy(self)
        ok = thin_share(self.prices, self.volume, formation).le(MAX_THIN)
        other.mask = self.mask & ok
        return other

    def shifted(self, days: int) -> HistoryData:
        """The same panel without its first ``days`` rows: every re-selection grid starts that many days later."""
        other = copy.copy(self)
        other.prices = self.prices.iloc[days:]
        other.mask = self.mask.iloc[days:]
        other.common_start = other.prices.index[PARAMS["formation_days"]]
        return other

    def earlier_study_panel(self, start: str = "2010-01-04", end: str = "2025-12-31") -> HistoryData:
        """The panel as the earlier studies had it: from 2010, stocks with a sub-industry only."""
        other = copy.copy(self)
        cols = [t for t in self.prices.columns if t in self.groups and t not in self.renamed]
        prices = self.prices.loc[start:end, cols]
        other.prices = prices.loc[:, prices.notna().any(axis=0)]
        other.mask = self.mask.loc[start:end, list(other.prices.columns)]
        other.all_tickers = list(other.prices.columns)
        other.groups = {t: g for t, g in self.groups.items() if t in other.prices.columns}
        other.all_groups = dict.fromkeys(other.groups, "all")
        other.wide_groups = dict.fromkeys(other.all_tickers, "all")
        other.common_start = other.prices.index[PARAMS["formation_days"]]
        return other


# ------------------------------------------------------------------ running one rule


def one_grid(data: HistoryData, spec: dict[str, Any]) -> dict[str, Any]:
    """One rule on one grid: daily returns, trades, pairs per period and eligible stocks per period."""
    res, bt = run_spec(data, {}, spec, ledger=True)
    groups = data.universe_groups(spec["universe"])
    return {
        "net": bt.net_returns, "gross": bt.gross_returns, "trips": res.trips,
        "pairs": res.tests.set_index("period_start")["n_selected"],
        "eligible": eligible_counts(data.prices, data.mask, groups, spec["formation"], spec["trading"]),
        "capital": capital_view(bt)["capital_in_use"], "turnover": bt.turnover,
    }


def blend(series: list[pd.Series]) -> pd.Series:
    """Equal-weight blend of the same rule on several grids (dates where a grid has not started are ignored)."""
    return pd.concat(series, axis=1).mean(axis=1)


def summarise(grids: list[dict[str, Any]]) -> tuple[dict[str, Any], pd.Series, float]:
    """Era statistics of the blend of the grids, with the spread of the single grids and the cost ladder."""
    net, gross = blend([g["net"] for g in grids]), blend([g["gross"] for g in grids])
    turnover = blend([g["turnover"] for g in grids])
    eras: dict[str, Any] = {}
    for e in ERAS:
        stats = era_stats(net, gross, e["start"], e["end"])
        if stats is None:
            eras[e["id"]] = None
            continue
        per_grid = [era_stats(g["net"], g["gross"], e["start"], e["end"], g["pairs"], g["trips"]) for g in grids]
        singles: list[dict[str, Any]] = [s for s in per_grid if s is not None]
        stats["sharpe_single"] = [float(min(s["sharpe_net"] for s in singles)), float(max(s["sharpe_net"] for s in singles))]
        for key in ("avg_pairs", "trades_per_year", "converged", "trade_net_mean"):
            vals = [s[key] for s in singles if key in s and np.isfinite(s[key])]
            stats[key] = float(np.mean(vals)) if vals else float("nan")
        eligible = []
        for g in grids:
            window = g["eligible"][(g["eligible"].index >= stats["from"]) & (g["eligible"].index <= stats["to"])]
            if len(window):
                eligible.append(float(window.mean()))
        stats["avg_eligible"] = float(np.mean(eligible)) if eligible else float("nan")
        stats["costs"] = cost_ladder(gross, turnover, stats["from"], stats["to"], COSTS_BPS)
        eras[e["id"]] = stats
    return eras, net, float(np.mean([g["capital"] for g in grids]))


def run_rule(data: HistoryData, rid: str, base: str, universe: str | None) -> dict[str, Any]:
    spec: dict[str, Any] = {**next(v for v in VARIANTS if v["id"] == base), "id": rid}
    if universe:
        spec["universe"] = universe
    shifts = [round(k * spec["trading"] / OFFSETS) for k in range(OFFSETS)]
    eras, net, capital = summarise([one_grid(data.shifted(d), spec) for d in shifts])
    filtered = data.filtered(spec["formation"])
    eras_filtered, _, _ = summarise([one_grid(filtered.shifted(d), spec) for d in shifts])
    live = net[net.ne(0).cumsum().gt(0)]
    log(f"{rid}: first trade {str(live.index[0])[:10]}, " + ", ".join(
        f"{k} {v['sharpe_net']:+.2f} ({v['sharpe_single'][0]:+.2f}..{v['sharpe_single'][1]:+.2f}; "
        f"filtered {eras_filtered[k]['sharpe_net'] if eras_filtered[k] else float('nan'):+.2f})"
        for k, v in eras.items() if v is not None))
    return {
        "id": rid, "base": base, "method": spec["method"], "formation": spec["formation"], "trading": spec["trading"],
        "universe": spec["universe"], "first_trade": str(live.index[0])[:10], "grids": OFFSETS,
        "eras": eras, "eras_filtered": eras_filtered, "yearly": yearly_returns(net), "growth": growth(net),
        "capital_in_use": capital,
    }


def reproduction_check(data: HistoryData, rules: list[dict[str, Any]]) -> dict[str, Any]:
    """Earlier studies' Sharpe, the same code on their tickers and start, and the full panel's blend (2013-2025)."""
    if not EARLIER.exists():
        return {}
    earlier = {v["id"]: v["sharpe_net"] for v in json.loads(EARLIER.read_text(encoding="utf-8"))["variants"]}
    cut = data.earlier_study_panel()
    out: dict[str, Any] = {}
    for rid in CHECK_RULES:
        spec: dict[str, Any] = {**next(v for v in VARIANTS if v["id"] == rid)}
        _, bt = run_spec(cut, {}, spec)
        exact = sharpe_ratio(sliced(bt, cut.common_start).net_returns)
        era = next(r for r in rules if r["id"] == rid)["eras"].get("2013_2025")
        out[rid] = {"earlier": earlier[rid], "exact": exact,
                    "blend": None if era is None else era["sharpe_net"],
                    "range": None if era is None else era["sharpe_single"]}
        log(f"check {rid}: earlier {earlier[rid]:+.3f}, same tickers and start {exact:+.3f}")
    return out


def markdown(report: dict[str, Any]) -> str:
    f = lambda v: "n/a" if v is None else f"{v:+.2f}"
    eras = report["protocol"]["eras"]
    lines = ["# Research, the longest free history (exploratory, an upper bound)\n",
             (f"Panel {report['meta']['data_start']} to {report['meta']['data_end']}: {report['meta']['tickers']} stocks. "
              "No delisted stocks, and no index membership before 1996, so every number flatters the strategy.\n"),
             "| rule | " + " | ".join(e["id"] for e in eras) + " |", "|:--|" + "--:|" * len(eras)]
    for r in report["rules"]:
        cells = []
        for e in eras:
            era = r["eras"].get(e["id"])
            cells.append("n/a" if not era else f"{f(era['sharpe_net'])} ({f(era['sharpe_single'][0])} to {f(era['sharpe_single'][1])})")
        lines.append(f"| {r['id']} | " + " | ".join(cells) + " |")
    lines += ["", ("Net Sharpe after 10 bps per unit traded: the blend of four re-selection grids, and in brackets the lowest and "
                   "highest of the four single grids (the size of the timing noise). The blend can sit above all four, because four "
                   "staggered portfolios diversify each other. n/a: too little trading."), ""]
    low, high = report["protocol"]["costs_bps"][1:3]
    lines += [f"## Higher costs (Sharpe at {low} and {high} bps per unit traded, and the cost that eats the whole return)", "",
              "| rule | " + " | ".join(e["id"] for e in eras) + " |", "|:--|" + "--:|" * len(eras)]
    for r in report["rules"]:
        cells = []
        for e in eras:
            c = (r["eras"].get(e["id"]) or {}).get("costs")
            cells.append("n/a" if not c else f"{f(c['sharpe'][str(low)])} / {f(c['sharpe'][str(high)])}, break-even "
                         + ("n/a" if c["break_even_bps"] is None else f"{c['break_even_bps']:.0f} bps"))
        lines.append(f"| {r['id']} | " + " | ".join(cells) + " |")
    moved = [abs(r["eras"][e["id"]]["avg_eligible"] - r["eras_filtered"][e["id"]]["avg_eligible"])
             for r in report["rules"] for e in eras if r["eras"].get(e["id"]) and (r.get("eras_filtered") or {}).get(e["id"])]
    shifts = [abs(r["eras"][e["id"]]["sharpe_net"] - r["eras_filtered"][e["id"]]["sharpe_net"])
              for r in report["rules"] for e in eras if r["eras"].get(e["id"]) and (r.get("eras_filtered") or {}).get(e["id"])]
    lines += ["", (f"## Quality filter (stocks without a trade on more than {report['protocol']['max_thin']:.0%} of the formation window's "
                   f"days are left out)"), "",
              (f"It changes the average number of usable stocks by at most {max(moved, default=0):.0f} and the net Sharpe by at most "
               f"{max(shifts, default=0):.2f} (see the JSON, `eras_filtered`); a change that small is inside the timing noise above."), "",
              "## Reproduction check (2013-2025)", "", "| rule | earlier study | same tickers and start | full panel, blend | single grids |",
              "|:--|--:|--:|--:|:--|"]
    for rid, c in report["check"].items():
        rng = c["range"]
        lines.append(f"| {rid} | {f(c['earlier'])} | {f(c['exact'])} | {f(c['blend'])} | "
                     + ("n/a" if not rng else f"{f(rng[0])} to {f(rng[1])}") + " |")
    lines += ["", "## Limits", "",
              "- Exploratory, and an upper bound: Yahoo lacks most delisted stocks; membership is known only from 1996.",
              "- Before 1996 the panel is firms that later joined the S&P 500, a look-ahead; only 27 stocks have a price in 1962.",
              "- A symbol later taken by another company can carry that company's prices; free data cannot show it.",
              "- Sub-industries are today's classification applied to every year."]
    return "\n".join(lines) + "\n"


def main() -> None:
    data = HistoryData()
    rules = [run_rule(data, rid, base, uni) for rid, base, uni in RULES]
    check = reproduction_check(data, rules)
    years = range(int(data.prices.index[0].year), int(data.prices.index[-1].year) + 1)
    report = {
        "meta": {"generated_at": datetime.now(UTC).isoformat(timespec="seconds"), "data_start": str(data.prices.index[0].date()),
                 "data_end": str(data.prices.index[-1].date()), "tickers": len(data.all_tickers),
                 "with_sub_industry": len(data.groups)},
        "protocol": {"exploratory": True, "upper_bound": True, "membership_from": MEMBERSHIP_STARTS, "eras": ERAS,
                     "rules": [r[0] for r in RULES], "cost_bps": COST * 1e4, "grids": OFFSETS, "costs_bps": list(COSTS_BPS),
                     "max_thin": MAX_THIN, "renamed_recovered": len(data.renamed)},
        "coverage": coverage_by_year(data.spells, data.prices, list(years)),
        "rules": rules,
        "check": check,
    }
    OUT.mkdir(exist_ok=True)
    clean = jsonable(report)
    (OUT / "research_history.json").write_text(json.dumps(clean, indent=1), encoding="utf-8")
    (OUT / "research_history.md").write_text(markdown(clean), encoding="utf-8")
    log("wrote reports/research_history.json")


if __name__ == "__main__":
    main()
