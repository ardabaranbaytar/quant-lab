"""Helpers for the long-history study: how one rule did in each era, and how much of the index the free data covers.

Everything works on finished results (daily returns, membership spells, a prices frame); nothing steers a backtest.
"""

from __future__ import annotations

import math
from collections.abc import Mapping, Sequence
from typing import Any

import numpy as np
import pandas as pd

from quantlab.metrics import TRADING_DAYS, drawdown, sharpe_interval
from quantlab.universe import members_on

NAN = float("nan")
MIN_DAYS = 63  # fewer trading days than this in an era and the numbers are not reported


def _sharpe(r: pd.Series) -> float:
    std = r.std()
    return float(r.mean() / std * math.sqrt(TRADING_DAYS)) if len(r) > 1 and std > 0 else NAN


def era_stats(
    net: pd.Series, gross: pd.Series, start: str | None, end: str | None, pairs: pd.Series | None = None,
    trips: pd.DataFrame | None = None, cost_rate: float = 0.001,
) -> dict[str, Any] | None:
    """One rule over one stretch of time: Sharpe (net, with a block-bootstrap interval, and gross), annual return,
    worst fall, pairs held, and what its trades did. ``None`` when the stretch has too little data to say anything.

    ``pairs`` is the number of pairs chosen per period (index = period start), ``trips`` the trade table of
    ``run_pair_portfolio(..., ledger=True)``; a round trip costs twice ``cost_rate`` of the pair's capital.
    """
    n = net.loc[start:end].dropna()
    if len(n) < MIN_DAYS:
        return None
    # A rule that has not started trading yet earns exactly 0 every day; the stretch begins at its first trade day.
    live = n[(n != 0).cumsum().gt(0)]
    if len(live) < MIN_DAYS:
        return None
    days = pd.DatetimeIndex(live.index)
    lo_t, hi_t = days[0], days[-1]
    g = gross.loc[lo_t:hi_t].dropna()
    lo, hi = sharpe_interval(live) if len(live) >= 42 else (NAN, NAN)
    out: dict[str, Any] = {
        "from": str(lo_t.date()), "to": str(hi_t.date()), "days": len(live),
        "sharpe_net": _sharpe(live), "sharpe_net_ci": [lo, hi], "sharpe_gross": _sharpe(g),
        "annual_net": float(live.mean() * TRADING_DAYS), "annual_gross": float(g.mean() * TRADING_DAYS),
        "max_drawdown": float(drawdown(live).min()),
        "volatility": float(live.std() * math.sqrt(TRADING_DAYS)),
    }
    if pairs is not None:
        p = pairs[(pairs.index >= lo_t) & (pairs.index <= hi_t)]
        out["avg_pairs"] = float(p.mean()) if len(p) else NAN
    if trips is not None and len(trips):
        t = trips[(trips["entry"] >= lo_t) & (trips["entry"] <= hi_t)]
        years = len(live) / TRADING_DAYS
        out["trades_per_year"] = len(t) / years if years > 0 else NAN
        out["converged"] = float(t["converged"].mean()) if len(t) else NAN
        out["trade_net_mean"] = float((t["pnl"] - 2 * cost_rate).mean()) if len(t) else NAN
    return out


def yearly_returns(r: pd.Series) -> dict[str, float]:
    """Calendar-year return, for the years in which the series has traded."""
    live = r[(r != 0).cumsum().gt(0)]
    if live.empty:
        return {}
    by_year = (1 + live).groupby(pd.DatetimeIndex(live.index).year).prod() - 1
    return {str(y): float(v) for y, v in by_year.items()}


def growth(r: pd.Series, every: int = 21) -> list[list[Any]]:
    """Growth of 1 from the first trade day, sampled every ``every`` days: ``[[date, value], ...]``."""
    live = r[(r != 0).cumsum().gt(0)]
    if live.empty:
        return []
    equity = (1 + live).cumprod()
    keep = np.zeros(len(equity), dtype=bool)
    keep[::every] = True
    keep[-1] = True  # the last day is always in
    days = pd.DatetimeIndex(equity.index[keep]).strftime("%Y-%m-%d")
    return [[str(d), float(v)] for d, v in zip(days, equity.to_numpy()[keep], strict=True)]


def coverage_by_year(
    spells: pd.DataFrame, prices: pd.DataFrame, years: Sequence[int],
) -> list[dict[str, Any]]:
    """For each year: stocks the S&P 500 held on the first trading day, how many of them have prices in the data,
    and how many tickers of any kind have a price in that year. Before the membership list starts the member
    count is ``None``."""
    first_member_day = pd.Timestamp(spells["start_date"].min())
    rows = []
    for year in years:
        in_year = prices.loc[f"{year}-01-01":f"{year}-12-31"]
        if in_year.empty:
            continue
        day = in_year.index[0]
        row: dict[str, Any] = {"year": year, "tickers_with_price": int(in_year.notna().any(axis=0).sum()),
                               "members": None, "with_prices": None, "share": None}
        if day >= first_member_day:
            members = members_on(spells, day)
            have = [t for t in members if t in prices.columns and in_year[t].notna().any()]
            row |= {"members": len(members), "with_prices": len(have),
                    "share": len(have) / len(members) if members else NAN}
        rows.append(row)
    return rows


def eligible_counts(
    prices: pd.DataFrame, mask: pd.DataFrame, groups: Mapping[str, str], formation: int, trading: int,
) -> pd.Series:
    """Stocks a rule can use in each period: grouped, a member on the period's first day, and priced on every day
    of the formation window. Index = period start."""
    have = prices.notna().astype(np.int32).rolling(formation).sum().to_numpy() == formation
    cols = [c for c in prices.columns if c in groups]
    pos = {c: i for i, c in enumerate(prices.columns)}
    keep = np.array([pos[c] for c in cols], dtype=int)
    member = mask.reindex(index=prices.index, columns=prices.columns, fill_value=False).to_numpy()
    out: dict[pd.Timestamp, int] = {}
    for start in range(formation, len(prices), trading):
        ok = have[start, keep] & member[start, keep]  # the formation window ends on the period's first day
        out[prices.index[start]] = int(ok.sum())
    return pd.Series(out, dtype=float)


def thin_share(prices: pd.DataFrame, volume: pd.DataFrame, window: int) -> pd.DataFrame:
    """Share of the last ``window`` days on which a priced stock had no trade (volume missing or zero).

    Prices are forward-filled inside a stock's life, so a day without a trade looks like a zero return; volume is what
    tells them apart. Stocks without volume data count as never trading.
    """
    traded = volume.reindex(index=prices.index, columns=prices.columns).gt(0)
    stale = (prices.notna() & ~traded).astype(np.float32)
    return stale.rolling(window).mean()


def cost_ladder(
    gross: pd.Series, turnover: pd.Series, start: str, end: str, costs: Sequence[float] = (10, 30, 50),
) -> dict[str, Any]:
    """Sharpe of a rule at several trading costs (bps per unit traded) over one stretch, and the break-even cost.

    The break-even cost is the one at which the stretch's mean return is exactly eaten: mean gross return divided by
    mean daily turnover. ``start`` and ``end`` are the stretch's first and last trading day.
    """
    g = gross.loc[start:end]
    t = turnover.loc[start:end]
    out: dict[str, Any] = {"sharpe": {}, "break_even_bps": NAN}
    for c in costs:
        out["sharpe"][str(int(c))] = _sharpe(g - t * c / 1e4)
    mean_turnover = float(t.mean())
    if mean_turnover > 0:
        out["break_even_bps"] = float(g.mean() / mean_turnover * 1e4)
    return out
