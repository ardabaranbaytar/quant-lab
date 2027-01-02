"""Read/write helpers so the rest of the code never writes raw ORM queries."""

from __future__ import annotations

import logging
import math
from collections.abc import Callable, Iterable, Sequence
from typing import Any, cast

import pandas as pd
from sqlalchemy import delete, func, insert, select
from sqlalchemy.engine import CursorResult
from sqlalchemy.orm import Session

from quantlab.db.models import (
    ApiPrice,
    BacktestPoint,
    BacktestRun,
    CompanyCik,
    Fundamental,
    Price,
    PriceHistory,
    VolumeHistory,
)
from quantlab.engine import BacktestResult
from quantlab.metrics import drawdown

log = logging.getLogger(__name__)

PriceTable = type[Price] | type[ApiPrice]
# Relative change of an already stored close that means the source re-based the series (split, dividend).
REBASE_TOLERANCE = 1e-4

# ----------------------------------------------------------------- prices


def save_prices(session: Session, prices: pd.DataFrame, table: PriceTable = Price) -> int:
    """Insert or replace the (ticker, date) closes present in ``prices``; other stored rows are kept."""
    long = cast(pd.Series, prices.stack(future_stack=True)).dropna().rename("close").reset_index()
    long.columns = ["date", "ticker", "close"]
    if long.empty:
        return 0
    long["date"] = pd.to_datetime(long["date"]).dt.date
    for ticker, rows in long.groupby("ticker"):
        session.execute(delete(table).where(table.ticker == str(ticker), table.date.in_(rows["date"].tolist())))
    records = cast(list[dict[str, Any]], long.to_dict("records"))
    session.execute(insert(table), records)
    return len(long)


def load_prices(session: Session, tickers: Iterable[str], start, end, table: PriceTable = Price) -> pd.DataFrame:
    rows = session.execute(
        select(table.date, table.ticker, table.close).where(
            table.ticker.in_(list(tickers)), table.date >= start, table.date <= end
        )
    ).all()
    if not rows:
        return pd.DataFrame()
    df = pd.DataFrame(rows, columns=["date", "ticker", "close"])
    wide = df.pivot(index="date", columns="ticker", values="close").sort_index()
    wide.index = pd.DatetimeIndex(wide.index)
    wide.columns.name = None
    return wide


HISTORY_CHUNK = 20_000


def save_price_history(session: Session, prices: pd.DataFrame) -> int:
    """Replace the stored research history of every ticker in ``prices`` (dates x tickers) and return the rows written.

    Whole tickers are replaced, never merged: adjusted closes of different download dates do not line up, so a
    ticker's history is always one consistent download. Rows go in chunks to keep each statement small.
    """
    long = cast(pd.Series, prices.stack(future_stack=True)).dropna().rename("close").reset_index()
    long.columns = ["date", "ticker", "close"]
    if long.empty:
        return 0
    long["date"] = pd.to_datetime(long["date"]).dt.date
    tickers = sorted(long["ticker"].unique())
    for i in range(0, len(tickers), 200):
        session.execute(delete(PriceHistory).where(PriceHistory.ticker.in_(tickers[i : i + 200])))
    records = cast(list[dict[str, Any]], long.to_dict("records"))
    for i in range(0, len(records), HISTORY_CHUNK):
        session.execute(insert(PriceHistory), records[i : i + HISTORY_CHUNK])
    return len(records)


def load_price_history(session: Session, tickers: Iterable[str] | None = None, start=None, end=None) -> pd.DataFrame:
    """Research history as a wide frame (dates x tickers); every stored ticker when ``tickers`` is None."""
    query = select(PriceHistory.date, PriceHistory.ticker, PriceHistory.close)
    if tickers is not None:
        query = query.where(PriceHistory.ticker.in_(list(tickers)))
    if start is not None:
        query = query.where(PriceHistory.date >= start)
    if end is not None:
        query = query.where(PriceHistory.date <= end)
    rows = session.execute(query).all()
    if not rows:
        return pd.DataFrame()
    wide = pd.DataFrame(rows, columns=["date", "ticker", "close"]).pivot(index="date", columns="ticker", values="close").sort_index()
    wide.index = pd.DatetimeIndex(wide.index)
    wide.columns.name = None
    return wide


def save_volume_history(session: Session, volume: pd.DataFrame) -> int:
    """Replace the stored research volume of every ticker in ``volume`` (dates x tickers) and return the rows written."""
    long = cast(pd.Series, volume.stack(future_stack=True)).dropna().rename("volume").reset_index()
    long.columns = ["date", "ticker", "volume"]
    if long.empty:
        return 0
    long["date"] = pd.to_datetime(long["date"]).dt.date
    tickers = sorted(long["ticker"].unique())
    for i in range(0, len(tickers), 200):
        session.execute(delete(VolumeHistory).where(VolumeHistory.ticker.in_(tickers[i : i + 200])))
    records = cast(list[dict[str, Any]], long.to_dict("records"))
    for i in range(0, len(records), HISTORY_CHUNK):
        session.execute(insert(VolumeHistory), records[i : i + HISTORY_CHUNK])
    return len(records)


def delete_history(session: Session, tickers: Iterable[str]) -> None:
    """Remove the research prices and volume of the given tickers."""
    wanted = sorted(set(tickers))
    for i in range(0, len(wanted), 200):
        session.execute(delete(PriceHistory).where(PriceHistory.ticker.in_(wanted[i : i + 200])))
        session.execute(delete(VolumeHistory).where(VolumeHistory.ticker.in_(wanted[i : i + 200])))


def load_volume_history(session: Session, tickers: Iterable[str] | None = None) -> pd.DataFrame:
    """Research volume as a wide frame (dates x tickers)."""
    query = select(VolumeHistory.date, VolumeHistory.ticker, VolumeHistory.volume)
    if tickers is not None:
        query = query.where(VolumeHistory.ticker.in_(list(tickers)))
    rows = session.execute(query).all()
    if not rows:
        return pd.DataFrame()
    wide = pd.DataFrame(rows, columns=["date", "ticker", "volume"]).pivot(index="date", columns="ticker", values="volume").sort_index()
    wide.index = pd.DatetimeIndex(wide.index)
    wide.columns.name = None
    return wide


# ----------------------------------------------------------------- company statements (SEC)


def save_company_cik(session: Session, table: pd.DataFrame) -> int:
    """Replace the whole ticker -> CIK table (columns ticker, cik, name, sic, method)."""
    session.execute(delete(CompanyCik))
    records = cast(list[dict[str, Any]], table[["ticker", "cik", "name", "sic", "method"]].astype(object).where(table.notna(), None).to_dict("records"))
    for rec in records:
        rec["cik"] = int(rec["cik"])
    for i in range(0, len(records), HISTORY_CHUNK):
        session.execute(insert(CompanyCik), records[i : i + HISTORY_CHUNK])
    return len(records)


def load_company_cik(session: Session) -> pd.DataFrame:
    """Public library API: not called by the app or the published studies."""
    rows = session.execute(select(CompanyCik.ticker, CompanyCik.cik, CompanyCik.name, CompanyCik.sic, CompanyCik.method)).all()
    return pd.DataFrame(rows, columns=["ticker", "cik", "name", "sic", "method"]).sort_values("ticker").reset_index(drop=True)


def save_fundamentals(session: Session, facts: pd.DataFrame) -> int:
    """Replace the stored statements of every company in ``facts`` (columns cik, tag, ddate, qtrs, filed, value, form)."""
    if facts.empty:
        return 0
    facts = facts.copy()
    for col in ("ddate", "filed"):
        facts[col] = pd.to_datetime(facts[col]).dt.date
    ciks = sorted(int(c) for c in facts["cik"].unique())
    for i in range(0, len(ciks), 200):
        session.execute(delete(Fundamental).where(Fundamental.cik.in_(ciks[i : i + 200])))
    records = cast(list[dict[str, Any]], facts[["cik", "tag", "ddate", "qtrs", "filed", "value", "form"]].astype(object).to_dict("records"))
    for rec in records:
        rec["cik"], rec["qtrs"], rec["value"] = int(rec["cik"]), int(rec["qtrs"]), float(rec["value"])
    for i in range(0, len(records), HISTORY_CHUNK):
        session.execute(insert(Fundamental), records[i : i + HISTORY_CHUNK])
    return len(records)


def load_fundamentals(session: Session, ciks: Iterable[int] | None = None) -> pd.DataFrame:
    """Stored statement numbers (columns cik, tag, ddate, qtrs, filed, value, form); every company when ``ciks`` is None.

    Public library API: exercised by the tests, not called by the app or the published studies.
    """
    query = select(Fundamental.cik, Fundamental.tag, Fundamental.ddate, Fundamental.qtrs, Fundamental.filed, Fundamental.value, Fundamental.form)
    if ciks is not None:
        query = query.where(Fundamental.cik.in_([int(c) for c in ciks]))
    out = pd.DataFrame(session.execute(query).all(), columns=["cik", "tag", "ddate", "qtrs", "filed", "value", "form"])
    out["ddate"] = pd.to_datetime(out["ddate"])
    out["filed"] = pd.to_datetime(out["filed"])
    return out


def history_coverage(session: Session) -> pd.DataFrame:
    """First date, last date and number of days stored for each ticker of the research history."""
    rows = session.execute(
        select(PriceHistory.ticker, func.min(PriceHistory.date), func.max(PriceHistory.date), func.count())
        .group_by(PriceHistory.ticker)
    ).all()
    out = pd.DataFrame(rows, columns=["ticker", "first", "last", "days"])
    return out.sort_values("ticker").reset_index(drop=True)


def price_coverage(session: Session, tickers: Iterable[str], table: PriceTable = Price) -> dict[str, tuple]:
    rows = session.execute(
        select(table.ticker, func.min(table.date), func.max(table.date))
        .where(table.ticker.in_(list(tickers)))
        .group_by(table.ticker)
    ).all()
    return {t: (lo, hi) for t, lo, hi in rows}


def _store_consistent(
    session: Session,
    fresh: pd.DataFrame,
    fetch: Callable[[list[str], str, str], pd.DataFrame],
    table: PriceTable,
    adjustments: dict[str, float] | None,
) -> int:
    """Store ``fresh`` without ever mixing two adjustment bases in one ticker's series.

    A ticker whose stored closes differ from the fresh ones has been re-based by the
    source, so its whole stored span is downloaded again. If that fails, the old
    series is left untouched. ``adjustments`` receives new / old for each re-based ticker.
    """
    if fresh.empty:
        return 0
    fresh = fresh.copy()
    fresh.index = pd.DatetimeIndex(fresh.index)
    tickers = [str(t) for t in fresh.columns]
    stored = load_prices(session, tickers, fresh.index.min().date(), fresh.index.max().date(), table)
    rebased: dict[str, float] = {}
    for t in tickers:
        if t not in stored.columns:
            continue
        both = pd.concat([stored[t], fresh[t]], axis=1, keys=["old", "new"]).dropna()
        moves = both["new"] / both["old"]
        # A split or dividend moves every older close; a corrected last bar moves only itself.
        # Open positions are on the basis of the newest stored bar, so that one gives the ratio.
        if len(moves) and abs(moves.iloc[0] - 1) > REBASE_TOLERANCE:
            rebased[t] = float(moves.iloc[-1])
    written = save_prices(session, fresh.drop(columns=list(rebased)), table)
    if not rebased:
        return written

    coverage = price_coverage(session, rebased, table)
    first = min(coverage[t][0] for t in rebased)
    last = max(max(coverage[t][1] for t in rebased), fresh.index.max().date())
    try:
        full = fetch(sorted(rebased), str(first), str(last + pd.Timedelta(days=1)))
    except ValueError:
        full = pd.DataFrame()
    full.index = pd.DatetimeIndex(full.index)
    for t, ratio in rebased.items():
        column = full[t].dropna() if t in full.columns else pd.Series(dtype=float)
        if column.empty or column.index[0] > pd.Timestamp(coverage[t][0]) + pd.Timedelta(days=5):
            log.warning("%s was re-based but its history could not be reloaded; keeping the old series", t)
            continue
        session.execute(delete(table).where(table.ticker == t))
        written += save_prices(session, column.to_frame(t), table)
        if adjustments is not None and abs(ratio - 1) > REBASE_TOLERANCE:
            adjustments[t] = ratio
    return written


def get_prices(
    session: Session,
    tickers: Iterable[str],
    start: str,
    end: str,
    fetch: Callable[[list[str], str, str], pd.DataFrame] | None = None,
    allow_missing: bool = False,
    table: PriceTable = Price,
    adjustments: dict[str, float] | None = None,
) -> pd.DataFrame:
    """Serve prices from the DB, downloading tickers whose history is missing.

    ``fetch`` defaults to Yahoo Finance; tests inject a fake. With
    ``allow_missing`` unknown tickers are dropped instead of raising.
    """
    tickers = sorted({t.upper() for t in tickers})
    start_d, end_d = pd.Timestamp(start).date(), pd.Timestamp(end).date()
    coverage = price_coverage(session, tickers, table)
    tolerance = pd.Timedelta(days=5)  # weekends/holidays at the edges
    missing = [
        t
        for t in tickers
        if t not in coverage
        or pd.Timestamp(coverage[t][0]) - tolerance > pd.Timestamp(start_d)
        or pd.Timestamp(coverage[t][1]) + tolerance < pd.Timestamp(end_d)
    ]
    if missing:
        # Download the union of the stored and the requested span, so a series stays one download.
        stored = [coverage[t] for t in missing if t in coverage]
        first = min([start_d, *(lo for lo, _ in stored)])
        last = max([end_d, *(hi + pd.Timedelta(days=1) for _, hi in stored)])
        source = fetch or _fetch_yahoo
        try:
            _store_consistent(session, source(missing, str(first), str(last)), source, table, adjustments)
            session.flush()
        except ValueError:
            if not allow_missing:
                raise

    prices = load_prices(session, tickers, start_d, end_d, table)
    absent = [t for t in tickers if t not in prices.columns]
    if absent and not allow_missing:
        raise ValueError(f"No price data for: {', '.join(absent)}")
    return prices[[t for t in tickers if t in prices.columns]]


def refresh_prices(
    session: Session,
    tickers: Iterable[str],
    start: str,
    end: str,
    fetch: Callable[[list[str], str, str], pd.DataFrame] | None = None,
    adjustments: dict[str, float] | None = None,
) -> int:
    """Re-download closes in [start, end] and replace what is stored.

    ``get_prices`` treats a few days at the edges as covered (weekends,
    holidays): right for research, but it would starve a daily job of new
    closes. This also overwrites intraday bars stored by an earlier run while
    the market was open. Rows after ``end`` are never stored.
    """
    tickers = sorted({t.upper() for t in tickers})
    source = fetch or _fetch_yahoo
    try:
        fresh = source(tickers, start, str((pd.Timestamp(end) + pd.Timedelta(days=1)).date()))
    except ValueError:  # no rows at all in the window (e.g. a long holiday)
        return 0
    n = _store_consistent(session, fresh.loc[: pd.Timestamp(end)], source, Price, adjustments)
    session.flush()
    return n


def _fetch_yahoo(tickers: list[str], start: str, end: str) -> pd.DataFrame:
    from quantlab.data import load_prices as fetch_yahoo

    return fetch_yahoo(tickers, start, end, cache_dir=None)


# ------------------------------------------------------------- backtests


def _clean(d: dict) -> dict:
    """JSON columns can't hold NaN/inf."""
    return {k: (None if isinstance(v, float) and not math.isfinite(v) else v) for k, v in d.items()}


def save_backtest(
    session: Session,
    *,
    strategy: str,
    params: dict,
    tickers: list[str],
    cost_rate: float,
    result: BacktestResult,
    metrics: dict,
    risk_free_rate: float = 0.0,
    benchmark: str | None = None,
) -> BacktestRun:
    rets = result.net_returns
    run = BacktestRun(
        strategy=strategy,
        params=params,
        tickers=tickers,
        start_date=rets.index[0].date(),
        end_date=rets.index[-1].date(),
        cost_rate=cost_rate,
        risk_free_rate=risk_free_rate,
        benchmark_ticker=benchmark,
        metrics=_clean(metrics),
    )
    dd = drawdown(rets)
    equity = result.equity
    run.points = [
        BacktestPoint(date=d.date(), net_return=float(r), equity=float(e), drawdown=float(x))
        for d, r, e, x in zip(rets.index, rets, equity, dd)
    ]
    session.add(run)
    session.flush()
    return run


def prune_backtests(session: Session, keep: int) -> int:
    """Delete the oldest runs beyond the newest ``keep`` (``keep <= 0`` keeps everything).

    The public API stores every backtest it serves; without a cap anonymous traffic
    would grow the database without bound. Returns the number of runs removed.
    """
    if keep <= 0:
        return 0
    cutoff = session.scalar(
        select(BacktestRun.id).order_by(BacktestRun.id.desc()).offset(keep).limit(1)
    )
    if cutoff is None:
        return 0
    old_runs = select(BacktestRun.id).where(BacktestRun.id <= cutoff)
    session.execute(delete(BacktestPoint).where(BacktestPoint.run_id.in_(old_runs)))
    result = cast("CursorResult[Any]", session.execute(
        delete(BacktestRun).where(BacktestRun.id <= cutoff)
    ))
    return result.rowcount


def delete_backtests(session: Session, ids: Sequence[int] | None = None) -> int:
    """Delete the given runs with their curves, or every run when ``ids`` is None.

    Returns the number of runs removed. Curves go first so the delete also works on engines
    that do not enforce ``ON DELETE CASCADE`` (SQLite).
    """
    points = delete(BacktestPoint)
    runs = delete(BacktestRun)
    if ids is not None:
        points = points.where(BacktestPoint.run_id.in_(ids))
        runs = runs.where(BacktestRun.id.in_(ids))
    session.execute(points)
    result = cast("CursorResult[Any]", session.execute(runs))
    return result.rowcount


def list_backtests(session: Session, limit: int = 50) -> list[BacktestRun]:
    return list(
        session.scalars(select(BacktestRun).order_by(BacktestRun.id.desc()).limit(limit))
    )


def get_backtest(session: Session, run_id: int) -> BacktestRun | None:
    return session.get(BacktestRun, run_id)
