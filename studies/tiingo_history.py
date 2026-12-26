"""Fetch the free Tiingo history of former S&P 500 members that Yahoo does not have (bought out or merged companies).

What it does, in order:
1. Reads Tiingo's public ticker list (``.cache/tiingo_supported/supported_tickers.zip``, in memory, never extracted).
2. Takes the former index members with no stored price inside their time in the index and keeps those that Tiingo has
   with dates that overlap the membership by at least a year (a reused symbol fails that test).
3. Fetches them one request each, best first, and keeps every answer in ``.cache/tiingo`` so an interrupted run resumes.
   The free plan allows 50 requests an hour, 1,000 a day and 500 different symbols a month: after a rate-limit answer
   the run waits an hour and goes on.
4. Stores the result in ``price_history`` and ``volume_history`` (a ticker's stored rows are replaced as a whole, so a
   reused symbol's later company is replaced by the member's own history).

The API key is read from the environment (``TIINGO_API_KEY``, loaded from ``.env``) and sent only in the request header;
it is never printed or written anywhere.

Usage:  python -m studies.tiingo_history [--plan-only] [--store-only] [--limit N]
Reads:  the S&P 500 membership spells, ``price_history`` coverage, the Tiingo ticker list
Writes: ``.cache/tiingo/<ticker>.parquet`` and ``state.json``; then ``price_history`` / ``volume_history``
"""

from __future__ import annotations

import argparse
import json
import os
import re
import time
from pathlib import Path
from typing import Any, cast

import pandas as pd
import requests
from dotenv import load_dotenv

from quantlab.data import clean_prices
from quantlab.db import init_db, session_scope
from quantlab.db import repository as repo
from quantlab.research.tiingo import (
    MIN_ROWS_IN_MEMBERSHIP,
    fetch_plan,
    known_days_only,
    members_without_prices,
    parse_supported,
    quality,
    rows_inside,
    series_from_rows,
    tiingo_symbol,
)
from quantlab.universe import current_members, load_sp500_spells

SUPPORTED = Path(".cache/tiingo_supported/supported_tickers.zip")
CACHE = Path(".cache/tiingo")
STATE = CACHE / "state.json"
BASE = "https://api.tiingo.com/tiingo/daily"
PAUSE = 1.5  # seconds between requests
WAIT_AFTER_LIMIT = 3660  # an hour and a minute
MAX_LIMIT_WAITS = 6  # in a row, without one successful request in between
SAFE_TICKER = re.compile(r"^[A-Z0-9][A-Z0-9.\-]{0,9}$")
T0 = time.time()


def log(msg: str) -> None:
    print(f"[{(time.time() - T0) / 60:6.1f} min] {msg}", flush=True)


def load_state() -> dict[str, Any]:
    return json.loads(STATE.read_text(encoding="utf-8")) if STATE.exists() else {}


def save_state(state: dict[str, Any]) -> None:
    STATE.write_text(json.dumps(state, indent=1, default=str), encoding="utf-8")


def make_plan() -> pd.DataFrame:
    supported = parse_supported(SUPPORTED.read_bytes())
    spells = load_sp500_spells()
    with session_scope() as s:
        stored = repo.history_coverage(s)
    missing = members_without_prices(spells, stored, current_members(spells))
    plan = fetch_plan(supported, missing)
    log(f"{len(missing)} former members without stored prices in their time in the index; Tiingo has {len(plan)} of them "
        f"({int(plan['covers_start'].sum())} from the start of the membership, {int((~plan['covers_start']).sum())} later)")
    return plan


def fetch(http: requests.Session, row: Any) -> tuple[str, list[dict[str, Any]], str]:
    """One price request. Returns (status, rows, note) with status ok, not_found, limit or error."""
    try:
        r = http.get(f"{BASE}/{tiingo_symbol(str(row.ticker))}/prices", timeout=90,
                     params={"startDate": str(row.start.date()), "endDate": str(row.end.date()), "format": "json"})
    except requests.RequestException as exc:
        return "error", [], type(exc).__name__
    if r.status_code == 200:
        try:
            data = r.json()
        except ValueError:
            return "error", [], "not json"
        return ("ok", data, "") if isinstance(data, list) else ("error", [], "unexpected body")
    if r.status_code == 404:
        return "not_found", [], ""
    if r.status_code == 429:
        return "limit", [], " ".join(r.text[:160].split())
    return "error", [], f"HTTP {r.status_code}"


def run_fetch(plan: pd.DataFrame, limit: int | None) -> None:
    key = os.environ.get("TIINGO_API_KEY")
    if not key:
        raise SystemExit("TIINGO_API_KEY is not set (put it in .env)")
    CACHE.mkdir(parents=True, exist_ok=True)
    state = load_state()
    http = requests.Session()
    http.headers.update({"Content-Type": "application/json", "Authorization": f"Token {key}"})
    todo = [r for r in plan.itertuples() if str(r.ticker) not in state and SAFE_TICKER.match(str(r.ticker))]
    log(f"{len(plan) - len(todo)} already done or skipped, {len(todo)} to fetch")
    waits, requests_made = 0, 0
    for i, row in enumerate(todo):
        ticker = str(row.ticker)
        if limit is not None and requests_made >= limit:
            log(f"stopping after {requests_made} requests (--limit)")
            break
        while True:
            status, rows, note = fetch(http, row)
            requests_made += 1
            if status != "limit":
                break
            if "month" in note.lower() or waits >= MAX_LIMIT_WAITS:
                save_state(state)
                raise SystemExit(f"rate limit that waiting will not clear: {note}")
            waits += 1
            log(f"rate limit ({note}); waiting an hour ({waits}/{MAX_LIMIT_WAITS})")
            save_state(state)
            time.sleep(WAIT_AFTER_LIMIT)
        waits = 0
        if status == "ok" and rows:
            series = series_from_rows(rows)
            series.to_parquet(CACHE / f"{ticker}.parquet")
            q = quality(series, cast(pd.Timestamp, row.first), cast(pd.Timestamp, row.last))
            state[ticker] = {"status": "ok", **q}
            log(f"{i + 1}/{len(todo)} {ticker:6s} {q['rows']:5d} rows {q['from']} .. {q['to']}  "
                f"start {'ok' if q['covers_start'] else 'late'}, end {'ok' if q['reaches_end'] else 'early'}, "
                f"big moves {q['big_moves']}")
        elif status in ("ok", "not_found"):
            state[ticker] = {"status": "empty" if status == "ok" else "not_found"}
            log(f"{i + 1}/{len(todo)} {ticker:6s} {state[ticker]['status']}")
        else:
            log(f"{i + 1}/{len(todo)} {ticker:6s} error: {note} (will be retried on the next run)")
        if requests_made % 10 == 0:
            save_state(state)
        time.sleep(PAUSE)
    save_state(state)


def store() -> None:
    """Write every cached history to the database (a ticker's rows are replaced as a whole)."""
    state = load_state()
    tickers = sorted(t for t, v in state.items() if v.get("status") == "ok")
    if not tickers:
        log("nothing to store")
        return
    series = {t: pd.read_parquet(CACHE / f"{t}.parquet") for t in tickers}
    spells = load_sp500_spells()
    span = spells.groupby("ticker").agg(first=("start_date", "min"), last=("end_date", lambda e: pd.NaT if e.isna().any() else e.max()))
    wrong = sorted(t for t in tickers if rows_inside(series[t], cast(pd.Timestamp, span.loc[t, "first"]), cast(pd.Timestamp, span.loc[t, "last"])) < MIN_ROWS_IN_MEMBERSHIP)
    if wrong:
        for t in wrong:
            state[t] = {"status": "wrong_period", "from": state[t]["from"], "to": state[t]["to"]}
            series.pop(t)
        save_state(state)
        init_db()
        with session_scope() as s:
            repo.delete_history(s, wrong)
        log(f"{len(wrong)} histories have fewer than {MIN_ROWS_IN_MEMBERSHIP} priced days inside the membership (a later company "
            f"with the same symbol): {', '.join(wrong)} - rejected, their stored rows removed")
        tickers = [t for t in tickers if t not in wrong]
    if not series:
        log("nothing left to store")
        return
    close = clean_prices(pd.DataFrame({t: s["close"] for t, s in series.items()}).sort_index())
    init_db()
    with session_scope() as s:
        others = repo.load_price_history(s)
    calendar = pd.DatetimeIndex(others.drop(columns=[t for t in series if t in others.columns]).dropna(how="all").index)
    close, extra = known_days_only(close, calendar)
    if len(extra):
        log(f"{len(extra)} days that no other stock has were left out: {', '.join(str(d.date()) for d in extra[:10])}")
    volume = pd.DataFrame({t: s["volume"] for t, s in series.items()}).sort_index().reindex(index=close.index)
    init_db()
    with session_scope() as s:
        rows = repo.save_price_history(s, close)
    log(f"stored {rows:,} price rows for {close.shape[1]} tickers")
    with session_scope() as s:
        vrows = repo.save_volume_history(s, volume)
    log(f"stored {vrows:,} volume rows")
    late = [t for t in tickers if not state[t]["covers_start"]]
    early = [t for t in tickers if not state[t]["reaches_end"]]
    log(f"history starts late for {len(late)}, ends before the member left for {len(early)}; "
        f"daily moves over 50%: {sum(state[t]['big_moves'] for t in tickers)} in total")
    statuses = pd.Series([v.get("status") for v in state.values()]).value_counts().to_dict()
    log(f"all answers so far: {statuses}")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--plan-only", action="store_true", help="show the plan and stop (no request)")
    ap.add_argument("--store-only", action="store_true", help="skip fetching, store what is cached")
    ap.add_argument("--limit", type=int, default=None, help="stop after this many requests")
    args = ap.parse_args()
    load_dotenv()
    if args.store_only:
        store()
    else:
        the_plan = make_plan()
        if not args.plan_only:
            run_fetch(the_plan, args.limit)
            store()
