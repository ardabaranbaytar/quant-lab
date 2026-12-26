"""Trade-level and risk statistics for the Research checks: what a trade did, how the return is distributed,
where the worst drawdown came from, and how the result looks under other crisis definitions.

Everything here reads finished results (the trade table of ``run_pair_portfolio(..., ledger=True)``, daily
returns); nothing steers a backtest. Trade returns are gross returns on the pair's own capital, so a
round trip costs ``2 * cost_rate`` of it (the pair's legs add up to 1 of its capital, traded in and out).
"""

from __future__ import annotations

import math
from collections.abc import Mapping
from itertools import pairwise
from typing import Any, cast

import numpy as np
import pandas as pd
from scipy import stats

from quantlab.metrics import TRADING_DAYS, drawdown, performance_summary
from quantlab.research.trend import trend

NAN = float("nan")
REASONS = ("exit", "period_end", "stop", "risk_exit", "delisted")


def _share(mask: pd.Series) -> float:
    return float(mask.mean()) if len(mask) else NAN


def _quantile(values: pd.Series, q: float) -> float:
    return float(values.quantile(q)) if len(values) else NAN


# ------------------------------------------------------------------ trades


def trip_summary(trips: pd.DataFrame, cost_rate: float = 0.001, period_days: int = 63) -> dict[str, Any]:
    """What the trades did: how many came back, how long they took, how many earned money, how the others ended.

    ``converged`` is the exit rule firing (the spread back at its formation mean). Everything else is a
    trade that did not converge: still open when the period ended (``period_end``), stopped, closed by the
    break monitor, or delisted. ``entry_position`` is where in the trading period the trade opened (0 = first
    day, 1 = last), to show whether the late trades are the ones that never get time.
    """
    n = len(trips)
    if n == 0:
        return {"trips": 0}
    cost = 2 * cost_rate
    conv, other = trips[trips["converged"]], trips[~trips["converged"]]

    def block(part: pd.DataFrame) -> dict[str, Any]:
        net = part["pnl"] - cost
        return {
            "trips": len(part), "share": len(part) / n,
            "days_mean": float(part["days"].mean()) if len(part) else NAN, "days_median": _quantile(part["days"], 0.5),
            "gross_mean": float(part["pnl"].mean()) if len(part) else NAN,
            "gross_median": _quantile(part["pnl"], 0.5),
            "net_mean": float(net.mean()) if len(part) else NAN,
            "profitable_gross": _share(part["pnl"] > 0), "profitable_net": _share(net > 0),
            "entry_position": float((part["entry_k"] / period_days).mean()) if len(part) else NAN,
        }

    net_all = trips["pnl"] - cost
    return {
        "trips": n,
        "converged": block(conv), "not_converged": block(other),
        "reasons": {r: float((trips["reason"] == r).mean()) for r in REASONS},
        "gross_mean": float(trips["pnl"].mean()), "net_mean": float(net_all.mean()),
        "gross_total": float(trips["pnl"].sum()), "net_total": float(net_all.sum()),
        "profitable_net": _share(net_all > 0),
    }


def trips_trend(trips: pd.DataFrame, periods: pd.Index, trading_days: int) -> dict[str, Any]:
    """Trades opened per year, period by period, and whether that number drifts over the years.

    ``periods`` are all the period starts (a period with no trade counts as 0). The count is scaled to a
    year (so quarterly and half-yearly periods are comparable); the slope is its change per year.
    """
    scale = TRADING_DAYS / trading_days
    counts = (trips.groupby("period_start").size() if len(trips) else pd.Series(dtype=float)).reindex(periods).fillna(0.0)
    annual = counts * scale
    fit = trend(annual)
    by_year = annual.groupby(pd.DatetimeIndex(annual.index).year).mean()
    return {
        "per_year": {str(y): float(v) for y, v in by_year.items()},
        "slope": fit["slope"] if fit else NAN, "ci": fit["ci"] if fit else [NAN, NAN],
        "points": len(annual), "mean": float(annual.mean()) if len(annual) else NAN,
    }


def forced_close_fate(trips: pd.DataFrame, selections: pd.DataFrame) -> dict[str, Any]:
    """What happens to a trade that is still open when the period ends.

    At the next re-selection the position is closed at that day's price. If the pair is chosen again it gets
    a fresh spread model and may open again at once. Reported: how many of the period-end trades belong to a
    pair that is selected again, and how many of those open a new trade on the first day.
    """
    if trips.empty or selections.empty:
        return {"trips": 0, "again": NAN, "again_day_one": NAN}
    ended = trips[trips["reason"] == "period_end"]
    if ended.empty:
        return {"trips": 0, "again": NAN, "again_day_one": NAN}
    chosen = _chosen_by_period(selections)
    nxt: dict[Any, Any] = dict(pairwise(sorted(chosen)))
    opened_day_one = {(r.period_start, frozenset((r.a, r.b))) for r in trips.itertuples() if r.entry_k == 0}
    again = day_one = counted = 0
    for r in ended.itertuples():
        if r.period_start not in nxt:
            continue
        counted += 1
        pair = frozenset((r.a, r.b))
        if pair in chosen[nxt[r.period_start]]:
            again += 1
            day_one += (nxt[r.period_start], pair) in opened_day_one
    return {"trips": counted, "again": again / counted if counted else NAN,
            "again_day_one": day_one / counted if counted else NAN}


def _chosen_by_period(selections: pd.DataFrame) -> dict[pd.Timestamp, set[frozenset[str]]]:
    return {pd.Timestamp(cast(Any, s)): {frozenset(x) for x in zip(g["a"], g["b"], strict=True)}
            for s, g in selections.groupby("period_start")}


def selection_persistence(selections: pd.DataFrame) -> float:
    """Average share of a period's pairs that are chosen again in the next period (pair order ignored)."""
    if selections.empty:
        return NAN
    chosen = _chosen_by_period(selections)
    shares = [len(chosen[a] & chosen[b]) / len(chosen[a]) for a, b in pairwise(sorted(chosen)) if chosen[a]]
    return float(np.mean(shares)) if shares else NAN


def negative_beta(selections: pd.DataFrame) -> dict[str, float]:
    """How many chosen pairs have a negative hedge ratio (both stocks then move together, not against each other)."""
    if selections.empty:
        return {"pairs": 0, "negative": NAN, "periods_with_any": NAN}
    neg = selections["beta"] < 0
    per_period = neg.groupby(selections["period_start"]).any()
    return {"pairs": len(selections), "negative": float(neg.mean()), "periods_with_any": float(per_period.mean())}


# ------------------------------------------------------------------ return distribution and drawdown


def monthly(r: pd.Series) -> pd.Series:
    when = pd.DatetimeIndex(r.index)
    return (1 + r).groupby([when.year, when.month]).prod() - 1


def _shape(x: pd.Series) -> dict[str, float]:
    if len(x) < 8 or not x.std() > 0:
        return {"n": float(len(x)), "skew": NAN, "kurtosis": NAN, "jb": NAN, "jb_p": NAN}
    jb = stats.jarque_bera(x.to_numpy())
    return {"n": float(len(x)), "skew": float(stats.skew(x)), "kurtosis": float(stats.kurtosis(x)),
            "jb": float(jb.statistic), "jb_p": float(jb.pvalue)}


def risk_table(r: pd.Series) -> dict[str, Any]:
    """Sharpe and its relatives, and the shape of the return distribution (daily and monthly).

    Omega is gains over losses around zero (the sum of positive returns over the sum of negative ones). Excess
    kurtosis 0 and skew 0 are the normal distribution; Jarque-Bera tests both together (p small = not normal).
    """
    r = r.dropna()
    summary = performance_summary(r)
    gains, losses = float(r.clip(lower=0).sum()), float((-r.clip(upper=0)).sum())
    return {
        "sharpe": summary["sharpe"], "sortino": summary["sortino"], "calmar": summary["calmar"],
        "omega": gains / losses if losses > 0 else NAN, "max_drawdown": summary["max_drawdown"],
        "cagr": summary["cagr"], "volatility": summary["volatility"],
        "active_days": float((r != 0).mean()), "daily": _shape(r), "monthly": _shape(monthly(r)),
    }


def drawdown_detail(r: pd.Series) -> dict[str, Any]:
    """The worst peak-to-trough fall: when it started, bottomed and (if ever) recovered."""
    r = r.dropna()
    equity = (1 + r).cumprod().to_numpy()
    dd = drawdown(r).to_numpy()
    low = int(np.argmin(dd))
    top = int(np.argmax(equity[: low + 1]))
    back = np.flatnonzero(equity[low:] >= equity[top])
    up = low + int(back[0]) if len(back) else None
    dates = r.index.strftime("%Y-%m-%d") if isinstance(r.index, pd.DatetimeIndex) else r.index.astype(str)
    day = lambda i: str(dates[i])
    return {
        "depth": float(dd[low]), "peak": day(top), "trough": day(low),
        "recovered": None if up is None else day(up),
        "days_down": low - top, "days_back": None if up is None else up - low,
    }


def drawdown_sources(trips: pd.DataFrame, start: str, end: str, top: int = 5) -> dict[str, Any]:
    """Which trades were open during a drawdown and lost the most (whole-trade returns, so only a guide)."""
    if trips.empty:
        return {"trips": 0, "worst": [], "groups": []}
    a, b = pd.Timestamp(start), pd.Timestamp(end)
    inside = trips[(trips["entry"] <= b) & (trips["exit"] >= a)]
    worst = inside.sort_values("pnl").head(top)
    groups = inside.groupby("group")["pnl"].agg(["sum", "count"]).sort_values("sum").head(top)
    return {
        "trips": len(inside), "total": float(inside["pnl"].sum()),
        "not_converged": _share(~inside["converged"]),
        "worst": [{"pair": f"{r['a']}/{r['b']}", "group": r["group"], "entry": str(pd.Timestamp(r["entry"]).date()),
                   "exit": str(pd.Timestamp(r["exit"]).date()), "reason": r["reason"], "pnl": float(r["pnl"])}
                  for r in worst.to_dict("records")],
        "groups": [{"group": str(g), "pnl": float(v["sum"]), "trips": int(v["count"])} for g, v in groups.iterrows()],
    }


def rolling_sharpe(r: pd.Series, years: int = 5, step: int = 21) -> dict[str, Any]:
    """Sharpe over a sliding window of ``years`` years, sampled every ``step`` days."""
    r = r.dropna()
    n = years * TRADING_DAYS
    if len(r) < n + 1:
        return {"years": years, "points": [], "first": NAN, "last": NAN, "min": NAN, "max": NAN}
    mean, std = r.rolling(n).mean(), r.rolling(n).std()
    sharpe = (mean / std * math.sqrt(TRADING_DAYS)).dropna().iloc[::step]
    when = pd.DatetimeIndex(sharpe.index).strftime("%Y-%m-%d")
    return {"years": years, "points": [[d, float(v)] for d, v in zip(when, sharpe.to_numpy(), strict=True)],
            "first": float(sharpe.iloc[0]), "last": float(sharpe.iloc[-1]),
            "min": float(sharpe.min()), "max": float(sharpe.max())}


# ------------------------------------------------------------------ cash and crises


def cash_interest(weights: pd.DataFrame, net: pd.Series, rf: pd.Series) -> dict[str, float]:
    """What the unused part of the capital would earn at the risk-free rate.

    A day's idle share is 1 minus the gross weight held into that day. ``rf`` is the daily risk-free rate as a
    decimal. Reported: average annual rate, the idle share, extra annual return from it, the annual return with and
    without it, and what is left over the risk-free rate earned on the whole capital. (No Sharpe ratio: a Sharpe
    of returns that include interest, without taking the interest off again, is not comparable with the others.)
    """
    rate = rf.reindex(net.index).ffill().fillna(0.0)
    idle = (1 - weights.abs().sum(axis=1)).clip(lower=0).shift(1).reindex(net.index).fillna(1.0)
    extra = idle * rate
    total = net + extra
    ppy = TRADING_DAYS
    return {
        "avg_rf": float(rate.mean() * ppy), "idle": float(idle.mean()),
        "extra": float(extra.mean() * ppy), "annual_return": float(net.mean() * ppy),
        "annual_return_with_cash": float(total.mean() * ppy),
        "over_rf": float(total.mean() * ppy - rate.mean() * ppy),
    }


def spy_flags(spy_ret: pd.Series, drawdown_limit: float = -0.10, vol_window: int = 21, vol_quantile: float = 0.9) -> dict[str, pd.Series]:
    """Two crisis definitions from the market itself, no calendar picked by hand.

    ``drawdown``: days the S&P 500 (SPY) stands at least 10% under its previous peak.
    ``volatility``: days the 21-day realised volatility of SPY is in its top decile (a stand-in for a high VIX).
    """
    spy = spy_ret.dropna()
    dd = drawdown(spy)
    vol = spy.rolling(vol_window).std() * math.sqrt(TRADING_DAYS)
    return {"drawdown": dd <= drawdown_limit, "volatility": vol >= vol.quantile(vol_quantile)}


def flag_stats(r: pd.Series, flag: pd.Series) -> dict[str, dict[str, float]]:
    """Daily return statistics on flagged days and on the others (annualised mean, volatility, Sharpe)."""
    f = flag.reindex(r.index).fillna(False).astype(bool)
    out: dict[str, dict[str, float]] = {}
    for name, part in (("inside", r[f]), ("outside", r[~f])):
        std = float(part.std()) if len(part) > 1 else NAN
        out[name] = {"days": float(len(part)), "annual_return": float(part.mean() * TRADING_DAYS) if len(part) else NAN,
                     "volatility": std * math.sqrt(TRADING_DAYS),
                     "sharpe": float(part.mean() / std * math.sqrt(TRADING_DAYS)) if std and std > 0 else NAN}
    return out


def trips_by_flag(trips: pd.DataFrame, flag: pd.Series) -> dict[str, dict[str, float]]:
    """Trades opened on flagged days against the others: how many per year-equivalent day, and the return of each.

    The count is per 252 days of that kind, so a crisis that lasts 40 days and one that lasts 400 compare.
    """
    if trips.empty:
        return {}
    f = flag.reindex(trips["entry"]).fillna(False).to_numpy(dtype=bool)
    days_in = float(flag.sum())
    days_out = float((~flag.astype(bool)).sum())
    out: dict[str, dict[str, float]] = {}
    for name, part, days in (("inside", trips[f], days_in), ("outside", trips[~f], days_out)):
        out[name] = {"trips": float(len(part)), "per_year": len(part) / days * TRADING_DAYS if days else NAN,
                     "gross_mean": float(part["pnl"].mean()) if len(part) else NAN,
                     "converged": _share(part["converged"]) if len(part) else NAN}
    return out


def window_flags(index: pd.Index, windows: Mapping[str, tuple[str, str]]) -> pd.Series:
    """True on every day inside any of the named date windows."""
    when = pd.DatetimeIndex(index)
    flag = pd.Series(False, index=index)
    for start, end in windows.values():
        flag |= pd.Series((when >= pd.Timestamp(start)) & (when <= pd.Timestamp(end)), index=index)
    return flag
