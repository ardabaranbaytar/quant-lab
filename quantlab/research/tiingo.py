"""Tiingo end-of-day history for former S&P 500 members that Yahoo no longer serves.

Tiingo's free plan serves old prices for companies that were bought out or merged. It does not serve bankrupt ones
(Enron, Lehman, WorldCom and Countrywide have a name record but no prices; checked on 14 symbols), so this fills the
bought-out part of the gap and leaves the bankruptcies missing.

Everything here is pure: parsing Tiingo's ticker list, choosing which members to fetch, turning the JSON into series.
The network and database parts are in ``studies.tiingo_history``.

A member is fetched only when Tiingo's own start and end dates for that symbol overlap the member's time in the index by
at least a year. That is how a reused symbol (a later company with the same letters) is kept out: its Tiingo dates begin
after the member left.
"""

from __future__ import annotations

import io
import zipfile
from collections.abc import Iterable
from typing import Any, cast

import pandas as pd

LIST_FILE = "supported_tickers.csv"
MAX_UNZIPPED = 50_000_000  # bytes; the real file is about 5 MB
MIN_OVERLAP_DAYS = 365
START_SLACK_DAYS = 30  # Tiingo's history may begin this long after the member joined and still count as "from the start"
END_SLACK_DAYS = 30
MIN_ROWS_IN_MEMBERSHIP = 120  # a fetched history with fewer priced days inside the membership is another company's
BIG_MOVE = 0.5  # a daily move of more than 50% is counted in the quality record, not removed


def tiingo_symbol(ticker: str) -> str:
    """Tiingo writes share classes with a dash (BRK-B), the index list with a dot."""
    return ticker.replace(".", "-")


def parse_supported(archive: bytes) -> pd.DataFrame:
    """US-dollar stocks in Tiingo's ``supported_tickers.zip`` (columns ticker, start, end), read in memory.

    The archive must hold exactly the one expected file and stay below ``MAX_UNZIPPED`` bytes unzipped; nothing is
    extracted to disk.
    """
    with zipfile.ZipFile(io.BytesIO(archive)) as z:
        if z.namelist() != [LIST_FILE]:
            raise ValueError(f"unexpected archive contents: {z.namelist()[:5]}")
        with z.open(LIST_FILE) as f:
            raw = f.read(MAX_UNZIPPED + 1)
    if len(raw) > MAX_UNZIPPED:
        raise ValueError("ticker list is larger than expected")
    frame = pd.read_csv(io.BytesIO(raw), dtype=str)
    missing = {"ticker", "assetType", "priceCurrency", "startDate", "endDate"} - set(frame.columns)
    if missing:
        raise ValueError(f"ticker list lacks columns {sorted(missing)}")
    frame["start"] = pd.to_datetime(frame["startDate"], errors="coerce")
    frame["end"] = pd.to_datetime(frame["endDate"], errors="coerce")
    stocks = frame[(frame["assetType"] == "Stock") & (frame["priceCurrency"] == "USD") & frame["start"].notna() & frame["end"].notna()]
    return stocks[["ticker", "start", "end"]].reset_index(drop=True)


def members_without_prices(spells: pd.DataFrame, stored: pd.DataFrame, current: Iterable[str]) -> pd.DataFrame:
    """Former index members with no stored price inside their time in the index (index ticker; columns first, last).

    A ticker whose stored prices lie wholly outside its membership window carries another company's prices (the symbol
    was reused), so it counts as missing too. ``stored`` has the columns ticker, first, last (``history_coverage``).
    """
    span = spells.groupby("ticker").agg(first=("start_date", "min"), last=("end_date", lambda e: pd.NaT if e.isna().any() else e.max()))
    span["first"] = pd.to_datetime(span["first"])
    span["last"] = pd.to_datetime(span["last"])
    span = span[~span.index.isin(set(current)) & span["last"].notna()]
    stored_first = pd.to_datetime(stored.set_index("ticker")["first"])
    stored_last = pd.to_datetime(stored.set_index("ticker")["last"])
    missing = []
    for ticker, row in span.iterrows():
        if ticker in stored_first.index:
            lo = max(row["first"], stored_first[str(ticker)])
            hi = min(row["last"], stored_last[str(ticker)])
            if cast(pd.Timedelta, hi - lo).days > 0:
                continue
        missing.append(ticker)
    return span.loc[missing]


def choose_listing(supported: pd.DataFrame, ticker: str, first: pd.Timestamp, last: pd.Timestamp) -> dict[str, Any] | None:
    """Tiingo's entry for ``ticker`` that overlaps the member's time in the index the most, or None.

    None when Tiingo has no such symbol or when the overlap is shorter than a year (a different company's history).
    ``covers_start``: Tiingo's history begins no later than a month after the member joined.
    """
    best: dict[str, Any] | None = None
    rows = supported[supported["ticker"] == tiingo_symbol(ticker)]
    for start, end in zip(rows["start"], rows["end"], strict=True):
        overlap = cast(pd.Timedelta, min(last, end) - max(first, start)).days
        if best is None or overlap > best["overlap_days"]:
            best = {"start": start, "end": end, "overlap_days": overlap,
                    "covers_start": bool(start <= first + pd.Timedelta(days=START_SLACK_DAYS))}
    if best is None or best["overlap_days"] < MIN_OVERLAP_DAYS:
        return None
    return best


def fetch_plan(supported: pd.DataFrame, missing: pd.DataFrame) -> pd.DataFrame:
    """The members to fetch, best first: histories that cover the start of the membership, then the longest overlaps."""
    rows = []
    for ticker, row in missing.iterrows():
        listing = choose_listing(supported, str(ticker), row["first"], row["last"])
        if listing is not None:
            rows.append({"ticker": ticker, "first": row["first"], "last": row["last"], **listing})
    plan = pd.DataFrame(rows, columns=["ticker", "first", "last", "start", "end", "overlap_days", "covers_start"])
    return plan.sort_values(["covers_start", "overlap_days"], ascending=[False, False]).reset_index(drop=True)


def series_from_rows(rows: list[dict[str, Any]]) -> pd.DataFrame:
    """Adjusted close and volume by day (columns close, volume) from Tiingo's price rows; one row per day."""
    frame = pd.DataFrame(rows)
    dates = pd.to_datetime(frame["date"], utc=True).dt.tz_localize(None).dt.normalize()
    out = pd.DataFrame({"close": frame["adjClose"].astype(float).to_numpy(), "volume": frame["volume"].astype(float).to_numpy()},
                       index=pd.DatetimeIndex(dates, name="date"))
    out = out[~out.index.duplicated(keep="last")].sort_index()
    out.loc[out["close"] <= 0, "close"] = float("nan")
    return out


def quality(series: pd.DataFrame, first: pd.Timestamp, last: pd.Timestamp) -> dict[str, Any]:
    """What a fetched history looks like against the member's time in the index (kept in the run record)."""
    close = series["close"].dropna()
    moves = close.pct_change().abs()
    return {
        "rows": len(close),
        "from": str(close.index[0].date()) if len(close) else None,
        "to": str(close.index[-1].date()) if len(close) else None,
        "covers_start": bool(len(close)) and close.index[0] <= first + pd.Timedelta(days=START_SLACK_DAYS),
        "reaches_end": bool(len(close)) and close.index[-1] >= last - pd.Timedelta(days=END_SLACK_DAYS),
        "big_moves": int((moves > BIG_MOVE).sum()),
        "volume_days": float((series["volume"] > 0).mean()) if len(series) else float("nan"),
    }


def rows_inside(series: pd.DataFrame, first: pd.Timestamp, last: pd.Timestamp) -> int:
    """Priced days of a fetched history that fall inside the member's time in the index.

    Tiingo answers a request by symbol with the newest company that uses it, so a reused symbol can pass the date test on
    Tiingo's list (an older entry overlaps the membership) and still return a later company that never overlaps it.
    """
    close = series["close"].dropna()
    return int(((close.index >= first) & (close.index <= last)).sum())


def known_days_only(frame: pd.DataFrame, calendar: pd.DatetimeIndex) -> tuple[pd.DataFrame, pd.DatetimeIndex]:
    """``frame`` (dates x tickers) without the days that are not in ``calendar``, and the days left out.

    The study counts its re-selection dates in rows from the first day of the panel, so a day that only one source has
    (Tiingo carries a few days the exchange was closed) moves every later date by a row.
    """
    extra = pd.DatetimeIndex(frame.index.difference(calendar))
    return frame.drop(index=extra), extra
