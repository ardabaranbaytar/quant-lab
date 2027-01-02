"""Read-only check of the stored ``prices`` table for mixed adjustment bases.

    python -m studies.check_prices

Every ticker is downloaded again over its stored span and compared day by day. A series from one
download differs from a fresh one by a constant factor (1 if nothing happened since). A factor that
changes along the series means two bases were stitched together. Nothing is written to the database.
Exit status: 0 no mixed series, 1 at least one.
"""

from __future__ import annotations

from collections.abc import Callable

import pandas as pd
from sqlalchemy import select
from sqlalchemy.orm import Session

from quantlab.data import _download_close
from quantlab.db import session_scope
from quantlab.db.models import BotState, Price

TOLERANCE = 5e-4


def classify(stored: pd.Series, fresh: pd.Series) -> tuple[str, list[tuple[pd.Timestamp, float]]]:
    """``(verdict, steps)``: ok, stale (consistent but old basis), mixed or unchecked.

    ``steps`` lists the dates where the stored/fresh factor jumps, with the size of the jump.
    A single odd day (a corrected bar) is smoothed away by a short median.
    """
    factor = (stored / fresh.reindex(stored.index)).dropna()
    if len(factor) < 2:
        return "unchecked", []
    smooth = factor.rolling(5, center=True, min_periods=1).median()
    moves = smooth / smooth.shift(1) - 1
    steps = [(pd.Timestamp(str(d)), float(m)) for d, m in moves[moves.abs() > TOLERANCE].items()]
    if steps:
        return "mixed", steps
    return ("stale" if abs(float(smooth.median()) - 1) > TOLERANCE else "ok"), []


Download = Callable[[list[str], str, str], pd.DataFrame]


def compare(session: Session, download: Download) -> tuple[pd.DataFrame, pd.DataFrame]:
    """The stored closes and a fresh download of the same tickers and span (both dates x tickers)."""
    rows = session.execute(select(Price.date, Price.ticker, Price.close)).all()
    if not rows:
        return pd.DataFrame(), pd.DataFrame()
    stored = pd.DataFrame(rows, columns=["date", "ticker", "close"]).pivot(
        index="date", columns="ticker", values="close").sort_index()
    stored.index = pd.DatetimeIndex(stored.index)
    fresh = download(
        [str(t) for t in stored.columns],
        str(stored.index[0].date()),
        str((stored.index[-1] + pd.Timedelta(days=1)).date()),
    )
    fresh.index = pd.DatetimeIndex(fresh.index).tz_localize(None)
    return stored, fresh


def verdicts(stored: pd.DataFrame, fresh: pd.DataFrame) -> dict:
    empty = pd.Series(dtype=float, index=stored.index)
    return {
        str(t): classify(stored[t].dropna(), fresh[t] if t in fresh.columns else empty)
        for t in stored.columns
    }


def held_tickers(session: Session) -> set[str]:
    """Tickers with an open position or a pair in any bot's book."""
    held: set[str] = set()
    for state in session.scalars(select(BotState.state)):
        held |= set(state["broker"]["positions"])
        held |= {t for pair in state["pairs"] for t in (pair["a"], pair["b"])}
    return held


def main() -> None:
    with session_scope() as session:
        results = verdicts(*compare(session, _download_close))
        held = held_tickers(session)
    if not results:
        print("the prices table is empty")
        return
    by_verdict: dict[str, list[str]] = {}
    for ticker, (verdict, _) in results.items():
        by_verdict.setdefault(verdict, []).append(ticker)
    print(f"{len(results)} tickers: " + ", ".join(f"{len(v)} {k}" for k, v in sorted(by_verdict.items())))
    for ticker in sorted(by_verdict.get("mixed", []), key=lambda t: (t not in held, t)):
        steps = results[ticker][1]
        shown = ", ".join(f"{d.date()} ({m:+.2%})" for d, m in steps[:4])
        mark = "  [in a bot's book]" if ticker in held else ""
        print(f"  mixed {ticker:8s} {len(steps)} jump(s): {shown}{mark}")
    for verdict in ("stale", "unchecked"):
        if by_verdict.get(verdict):
            print(f"{verdict}: {', '.join(sorted(by_verdict[verdict]))}")
    if by_verdict.get("mixed"):
        raise SystemExit(1)


if __name__ == "__main__":
    main()
