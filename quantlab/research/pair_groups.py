"""Sorting every pair of every period by what it did, and how that mix changes over time.

Four groups, from the pair ledger (``run_pair_portfolio(..., ledger=True)``):

``no_trade``        the spread never moved far enough to open a trade
``no_convergence``  traded, but the spread never came back to its mean (it was stopped, flagged by the
                    break monitor, or still open when the pair was dropped at the next re-selection)
``single``          one round trip: opened and converged once
``multi``           two or more round trips

Pairs that do not converge are where a pairs strategy loses, so the share of them over time is the
first thing to look at when performance changes.
"""

from __future__ import annotations

from typing import Any

import numpy as np
import pandas as pd

from quantlab.research.trend import trend

GROUPS = ("no_trade", "no_convergence", "single", "multi")


def classify(ledger: pd.DataFrame) -> pd.Series:
    """The group of every row of the ledger."""
    conv = ledger["convergences"].to_numpy()
    label = np.select(
        [ledger["entries"].to_numpy() == 0, conv == 0, conv == 1],
        ["no_trade", "no_convergence", "single"], default="multi",
    )
    return pd.Series(label, index=ledger.index, name="group4")


def period_table(ledger: pd.DataFrame) -> pd.DataFrame:
    """One row per period: pairs, the share of each group, converged trips and their average length."""
    if ledger.empty:
        return pd.DataFrame(columns=["period_start", "pairs", *GROUPS, "trips", "trip_days", "pnl"])
    frame = ledger.assign(group4=classify(ledger))
    rows: list[dict[str, Any]] = []
    for start, g in frame.groupby("period_start", sort=True):
        trips = int(g["convergences"].sum())
        weighted = (g["trip_days"].fillna(0) * g["convergences"]).sum()
        rows.append({
            "period_start": start, "pairs": len(g),
            **{name: float((g["group4"] == name).mean()) for name in GROUPS},
            "trips": trips, "trip_days": float(weighted / trips) if trips else np.nan,
            "pnl": float(g["pnl"].mean()),
        })
    return pd.DataFrame(rows)


def group_summary(ledger: pd.DataFrame) -> dict[str, dict[str, float]]:
    """Per group: share of all pair-periods, mean gross return per pair-period, mean trades, days held,
    the share still holding a trade when the period ended, and the length of a converged trip."""
    frame = ledger.assign(group4=classify(ledger))
    out: dict[str, dict[str, float]] = {}
    for name in GROUPS:
        g = frame[frame["group4"] == name]
        trips = g["convergences"].sum()
        nan = float("nan")
        out[name] = {
            "share": float(len(g) / len(frame)),
            "pnl": float(g["pnl"].mean()) if len(g) else nan,
            "entries": float(g["entries"].mean()) if len(g) else nan,
            "days_in_trade": float(g["days_in_trade"].mean()) if len(g) else nan,
            "still_open": float(g["open_at_end"].mean()) if len(g) else nan,
            "trip_days": float((g["trip_days"].fillna(0) * g["convergences"]).sum() / trips) if trips else nan,
        }
    return out


def overall(ledger: pd.DataFrame) -> dict[str, float]:
    """All pair-periods together: how many, converged trips, their average length in days, mean gross return."""
    trips = int(ledger["convergences"].sum())
    weighted = (ledger["trip_days"].fillna(0) * ledger["convergences"]).sum()
    return {"pairs": float(len(ledger)), "trips": float(trips),
            "trip_days": float(weighted / trips) if trips else float("nan"), "pnl": float(ledger["pnl"].mean())}


def next_day_reversion(ledger: pd.DataFrame) -> dict[str, Any]:
    """How far the spread moves back the day after a trade is opened, in z units (positive = back toward its mean)."""
    r = ledger["reversion"].dropna()
    return {"mean": float(r.mean()) if len(r) else float("nan"),
            "share_positive": float((r > 0).mean()) if len(r) else float("nan"), "observations": len(r)}


def summarise(ledger: pd.DataFrame, split: str = "2020-01-01") -> dict[str, Any]:
    """Everything the Pairs tab shows for one variant, as plain numbers."""
    table = period_table(ledger).set_index("period_start")
    gap_days = np.diff(table.index.to_numpy()).astype("timedelta64[D]").astype(float)
    cut = pd.Timestamp(split)
    halves = {}
    for name, part in (("first", ledger[ledger["period_start"] < cut]), ("second", ledger[ledger["period_start"] >= cut])):
        if len(part):
            halves[name] = {**overall(part), "no_convergence": group_summary(part)["no_convergence"]["share"]}
    return {
        "periods_per_year": float(365.25 / np.median(gap_days)),
        "overall": overall(ledger),
        "groups": group_summary(ledger),
        "reversion": next_day_reversion(ledger),
        "trend": {
            # percentage points a year; trip length in days a year
            "no_convergence": trend(table["no_convergence"], 100.0),
            "no_trade": trend(table["no_trade"], 100.0),
            "multi": trend(table["multi"], 100.0),
            "trip_days": trend(table["trip_days"]),
        },
        "halves": halves,
        "periods": [{"period_start": str(pd.Timestamp(str(d)).date()),
                     **{k: (None if pd.isna(v) else float(v)) for k, v in row.items()}}
                    for d, row in table.iterrows()],
    }
