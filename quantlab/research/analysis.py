"""Questions asked of a finished backtest: what costs do to it, how much capital it really uses,
which side and which sectors earn the money, how it changes over time, and what delistings do.

Everything works on a :class:`~quantlab.engine.BacktestResult`; returns are fractions of NAV
(committed capital: every pair slot counts whether or not it is open).
"""

from __future__ import annotations

import math
from collections.abc import Iterable, Mapping

import numpy as np
import pandas as pd

from quantlab.engine import DELISTING_RETURNS, BacktestResult
from quantlab.metrics import TRADING_DAYS, drawdown
from quantlab.research.trend import trend


def sharpe_ratio(r: pd.Series, ppy: int = TRADING_DAYS) -> float:
    std = r.std()
    return float(r.mean() / std * math.sqrt(ppy)) if std > 0 else float("nan")


def cost_table(
    bt: BacktestResult,
    costs_bps: Iterable[float] = (5, 10, 20, 30),
    borrow: Iterable[float] = (0.005, 0.01, 0.02),
    base_bps: float = 10,
    ppy: int = TRADING_DAYS,
) -> dict:
    """Net Sharpe and annual return at several trading costs, with borrow fees, and the break-even cost.

    Costs are per unit of notional traded (one way): 10 bps on a pair that is opened and closed is
    40 bps of the pair's leg value in total. Borrow is a flat annual fee on the short notional held
    overnight, a scenario rather than a measurement.
    """
    gross, turnover = bt.gross_returns, bt.turnover
    short = (-bt.weights.clip(upper=0)).sum(axis=1).shift(1).fillna(0.0)

    def row(net: pd.Series) -> dict:
        return {"sharpe": sharpe_ratio(net, ppy), "annual_return": float(net.mean() * ppy)}

    cost_rows = [{"bps": float(c), **row(gross - turnover * c / 1e4)} for c in costs_bps]
    borrow_rows = [{"pct": float(b), **row(gross - turnover * base_bps / 1e4 - short * b / ppy)} for b in borrow]
    mean_turnover = float(turnover.mean())
    breakeven = float(gross.mean() / mean_turnover * 1e4) if mean_turnover > 0 else float("nan")
    return {"costs": cost_rows, "borrow": borrow_rows, "base_bps": base_bps, "breakeven_bps": breakeven}


def capital_view(bt: BacktestResult, ppy: int = TRADING_DAYS) -> dict:
    """Return on committed capital (all pair slots, open or not) and on capital actually in open pairs."""
    r = bt.net_returns
    in_use = float(bt.weights.abs().sum(axis=1).mean())
    committed = float(r.mean() * ppy)
    vol = float(r.std() * math.sqrt(ppy))
    return {
        "capital_in_use": in_use,
        "annual_return_committed": committed,
        "annual_return_in_use": committed / in_use if in_use > 0 else float("nan"),
        "volatility_committed": vol,
        "volatility_in_use": vol / in_use if in_use > 0 else float("nan"),
    }


def leg_split(bt: BacktestResult, ppy: int = TRADING_DAYS) -> dict:
    """Annual gross return (before costs) earned by the long and by the short positions."""
    return {"long": float(bt.long_returns.mean() * ppy), "short": float(bt.short_returns.mean() * ppy),
            "total": float(bt.gross_returns.mean() * ppy)}


def sector_split(bt: BacktestResult, sectors: Mapping[str, str], ppy: int = TRADING_DAYS) -> list[dict]:
    """Annual gross return and share of exposure by sector (needs ``run_backtest(attribution=True)``).

    Every pair sits inside one sub-industry, so summing its two legs by sector is exactly its sector's P&L.
    """
    if bt.asset_returns is None:
        raise ValueError("run_backtest(..., attribution=True) is needed for a sector split")
    contrib = bt.asset_returns.astype("float64").mean() * ppy  # kept in float32 to save memory
    exposure = bt.weights.abs().mean()
    total_exposure = float(exposure.sum())
    rows = []
    for sector in sorted({sectors[t] for t in contrib.index if t in sectors}):
        names = [t for t in contrib.index if sectors.get(t) == sector]
        rows.append({"sector": sector, "annual_return": float(contrib[names].sum()),
                     "exposure_share": float(exposure[names].sum() / total_exposure) if total_exposure > 0 else 0.0})
    return sorted(rows, key=lambda x: -x["annual_return"])


def window_stats(r: pd.Series, start: str, end: str) -> dict:
    """Compounded return, worst drawdown and day count of ``r`` between two dates (inclusive)."""
    w = r.loc[start:end]
    if w.empty:
        return {"days": 0, "total_return": float("nan"), "max_drawdown": float("nan")}
    return {"days": len(w), "total_return": float(np.prod(1 + w.to_numpy()) - 1), "max_drawdown": float(drawdown(w).min())}


def time_view(
    r: pd.Series,
    split: str = "2020-01-01",
    windows: Mapping[str, tuple[str, str]] | None = None,
    ppy: int = TRADING_DAYS,
) -> dict:
    """Does the return decay? Yearly returns, two halves, a trend line through the years and named windows."""
    yearly = (1 + r).groupby(pd.DatetimeIndex(r.index).year).prod() - 1
    cut = pd.Timestamp(split)
    first, second = r[r.index < cut], r[r.index >= cut]
    halves = {name: {"from": str(part.index[0].date()), "to": str(part.index[-1].date()),
                     "sharpe": sharpe_ratio(part, ppy), "annual_return": float(part.mean() * ppy)}
              for name, part in (("first", first), ("second", second)) if len(part) > 1}
    # How the annual return changes per year: the monthly returns on calendar time with AR(1) errors,
    # times 12 (about 150 points; see quantlab.research.trend for how often such a test cries wolf).
    months = pd.DatetimeIndex(r.index)
    monthly = (1 + r).groupby([months.year, months.month]).prod() - 1
    monthly.index = pd.to_datetime([f"{y}-{m:02d}-01" for y, m in monthly.index])
    fit = trend(monthly, 12.0)
    return {
        "yearly": {str(y): float(v) for y, v in yearly.items()},
        "halves": halves,
        "trend_per_year": fit["slope"] if fit else float("nan"),
        "trend_ci": fit["ci"] if fit else [float("nan"), float("nan")],
        "trend_months": fit["points"] if fit else 0,
        "windows": {name: window_stats(r, *span) for name, span in (windows or {}).items()},
    }


def rolling_band(
    r: pd.Series, lengths: Iterable[int] = (63, 126, 252), quantiles: Iterable[float] = (5, 25, 50, 75, 95)
) -> dict[str, dict]:
    """Distribution of compounded returns over every window of each length: the band a live track record is judged against."""
    log_growth = np.log1p(r)
    out: dict[str, dict] = {}
    for n in lengths:
        windows = np.expm1(log_growth.rolling(n).sum()).dropna()
        out[str(n)] = {"windows": len(windows),
                       **{f"q{int(q)}": float(np.quantile(windows, q / 100)) for q in quantiles}}
    return out


def delisting_view(bt: BacktestResult, writedown: float = DELISTING_RETURNS["shumway"]) -> dict:
    """Held positions hit by a delisting: how many, how big, and what the writedown cost (share of NAV)."""
    d = bt.delistings
    exposure = float(d["weight"].abs().sum()) if len(d) else 0.0
    loss = float((d["weight"] * writedown).sum()) if len(d) else 0.0
    return {"events": len(d), "exposure": exposure, "writedown": writedown, "effect": loss,
            "effect_total_loss": float((d["weight"] * DELISTING_RETURNS["total_loss"]).sum()) if len(d) else 0.0}


def left_index_share(selections: pd.DataFrame, membership: pd.DataFrame, period_ends: Mapping) -> float:
    """Share of traded pair-periods in which a leg had left the index by the end of the trading window."""
    if selections.empty:
        return float("nan")
    gone = 0
    for row in selections.itertuples():
        end = period_ends[row.period_start]
        gone += not (bool(membership.at[end, row.a]) and bool(membership.at[end, row.b]))
    return gone / len(selections)


def pair_overlap(a: pd.DataFrame, b: pd.DataFrame) -> dict:
    """Do two selection rules choose the same pairs? Per period: pairs each picked, shared, and the Jaccard index.

    Both frames need one row per pair per period (``period_start``, ``a``, ``b``) on the same period starts.
    """
    periods = sorted(set(a["period_start"]) & set(b["period_start"])) if len(a) and len(b) else []
    rows = []
    for p in periods:
        sa = {frozenset(x) for x in zip(a.loc[a["period_start"] == p, "a"], a.loc[a["period_start"] == p, "b"])}
        sb = {frozenset(x) for x in zip(b.loc[b["period_start"] == p, "a"], b.loc[b["period_start"] == p, "b"])}
        shared = len(sa & sb)
        union = len(sa | sb)
        rows.append({"period_start": str(pd.Timestamp(p).date()), "n_a": len(sa), "n_b": len(sb), "shared": shared,
                     "jaccard": shared / union if union else float("nan")})
    df = pd.DataFrame(rows)
    return {"periods": rows, "avg_a": float(df["n_a"].mean()) if rows else float("nan"),
            "avg_b": float(df["n_b"].mean()) if rows else float("nan"),
            "avg_shared": float(df["shared"].mean()) if rows else float("nan"),
            "avg_jaccard": float(df["jaccard"].mean()) if rows else float("nan"),
            "periods_with_overlap": int((df["shared"] > 0).sum()) if rows else 0}
