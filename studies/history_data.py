"""Collect the longest free price history we can and store it in the database (tables ``price_history``, ``volume_history``).

Free data has hard limits, and every result built on this panel is labelled with them:

* Index membership is known only from 1996 (the public list this project already uses). Before that, the panel is
  "every stock that was in the S&P 500 at some point from 1996 on and that Yahoo has prices for": firms that later
  made it into the index, which flatters any strategy.
* Yahoo has no prices for most stocks that were delisted or bought out. From 1996 on the panel is point in time by
  membership but missing those names, which also flatters a strategy.
* Yahoo serves one company per symbol. Members that were only renamed are recovered from the new symbol (see
  quantlab.research.ticker_changes); everything else that is gone stays gone.

The download takes close (split and dividend adjusted) and volume together. Close is forward-filled inside each stock's
life, as everywhere in this project, which hides the days a stock had no row; volume is kept as Yahoo gives it, so a
missing or zero volume marks a day without trading.

Usage:  python -m studies.history_data [--start 1950-01-01] [--refresh]
Reads:  the S&P 500 membership spells (cached under .cache/universe)
Writes: ``price_history`` (only tickers not stored yet: new symbols and recovered old symbols) and ``volume_history``
        (every ticker, replaced) of the configured database; downloads are cached under .cache/history_cv
"""

from __future__ import annotations

import argparse
import hashlib
import time
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pandas as pd

from quantlab.data import YAHOO_BATCH, clean_prices
from quantlab.db import init_db, session_scope
from quantlab.db import repository as repo
from quantlab.research.ticker_changes import RENAMES, new_symbols, recover_renamed
from quantlab.universe import current_members, load_sp500_spells

CACHE = Path(".cache/history_cv")
T0 = time.time()


def log(msg: str) -> None:
    print(f"[{(time.time() - T0) / 60:5.1f} min] {msg}", flush=True)


def wanted_tickers() -> list[str]:
    spells = load_sp500_spells()
    return sorted(set(spells["ticker"]) | set(current_members(spells)) | set(new_symbols(RENAMES)) | {"SPY"})


def _batch(batch: list[str], start: str, end: str) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Close and volume of one batch, cached on disk."""
    key = hashlib.md5(f"{','.join(batch)}|{start}|{end}".encode(), usedforsecurity=False).hexdigest()[:16]  # a file name only
    paths = CACHE / f"{key}_close.parquet", CACHE / f"{key}_volume.parquet"
    if all(p.exists() for p in paths):
        return pd.read_parquet(paths[0]), pd.read_parquet(paths[1])
    import yfinance as yf

    raw = yf.download(batch, start=start, end=end, auto_adjust=True, progress=False)
    if raw.empty:
        return pd.DataFrame(), pd.DataFrame()
    out = []
    for field in ("Close", "Volume"):
        frame = raw[field]
        if isinstance(frame, pd.Series):
            frame = frame.to_frame(batch[0])
        frame.index = pd.DatetimeIndex(frame.index).tz_localize(None)
        frame.columns.name = None
        out.append(frame)
    CACHE.mkdir(parents=True, exist_ok=True)
    out[0].to_parquet(paths[0])
    out[1].to_parquet(paths[1])
    return out[0], out[1]


def download(tickers: list[str], start: str, end: str) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Close and volume of every ticker, batch by batch so an interrupted run resumes from the cache."""
    closes, volumes = [], []
    for i in range(0, len(tickers), YAHOO_BATCH):
        batch = tickers[i : i + YAHOO_BATCH]
        for attempt in range(3):
            close, volume = _batch(batch, start, end)
            if not close.empty:
                closes.append(close)
                volumes.append(volume)
                break
            if attempt < 2:
                time.sleep(10 * (attempt + 1))
            else:
                log(f"batch {i // YAHOO_BATCH + 1}: nothing returned for {len(batch)} tickers")
        log(f"batch {i // YAHOO_BATCH + 1}/{-(-len(tickers) // YAHOO_BATCH)} done")
    if not closes:
        return pd.DataFrame(), pd.DataFrame()
    return pd.concat(closes, axis=1).sort_index(), pd.concat(volumes, axis=1).sort_index()


def main(start: str = "1950-01-01", refresh: bool = False) -> None:
    tickers = wanted_tickers()
    end = str(datetime.now(UTC).date() + timedelta(days=1))
    log(f"{len(tickers)} tickers wanted (every S&P 500 member since 1996, the symbols that carry renamed members, SPY)")
    if refresh and CACHE.exists():
        for f in CACHE.glob("*.parquet"):
            f.unlink()
    raw_close, volume = download(tickers, start, end)
    close = clean_prices(raw_close)
    close = close.loc[:, close.notna().any(axis=0)]
    volume = volume.reindex(index=close.index, columns=close.columns)
    spells = load_sp500_spells()
    copies, records = recover_renamed(close, spells)
    recovered = [r for r in records if r["status"] == "recovered"]
    log(f"renamed members recovered: {len(recovered)} of {len(records)}")
    for r in records:
        log(f"  {r['old']:>5} <- {r['new']:<5} " + (f"{r['from']} .. {r['to']}" if r["status"] == "recovered" else f"skipped: {r['reason']}"))
    # The volume of a renamed member is copied exactly where its price was; no start check (volume may begin later).
    vol_copies, _ = recover_renamed(volume, spells, {r["old"]: r["new"] for r in recovered}, tolerance_days=36_500)
    init_db()
    with session_scope() as s:
        stored = set(repo.history_coverage(s)["ticker"])
    fresh = [c for c in close.columns if c not in stored]
    prices_out = pd.concat([close[fresh], copies], axis=1)
    volume_out = pd.concat([volume, vol_copies], axis=1)
    with session_scope() as s:
        rows = repo.save_price_history(s, prices_out)
    log(f"stored {rows:,} price rows for {prices_out.shape[1]} tickers that were not in price_history yet")
    with session_scope() as s:
        vrows = repo.save_volume_history(s, volume_out)
    log(f"stored {vrows:,} volume rows for {volume_out.shape[1]} tickers")
    with session_scope() as s:
        cov = repo.history_coverage(s)
    log(f"check: {len(cov)} tickers in price_history, {int(cov['days'].sum()):,} rows, first date {cov['first'].min()}")
    firsts = volume_out.apply(lambda c: c.first_valid_index()).dropna()
    log(f"volume starts: earliest {str(firsts.min())[:10]}; stocks with any volume before 1980: "
        f"{int((firsts < pd.Timestamp('1980-01-01')).sum())} of {len(firsts)}")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--start", default="1950-01-01")
    ap.add_argument("--refresh", action="store_true", help="delete the download cache first")
    args = ap.parse_args()
    main(args.start, args.refresh)
