"""Tie index tickers to SEC company numbers (CIK), so a ticker can be given its balance sheets.

The SEC's data sets carry a CIK and a company name but no ticker. Today's members are found through the SEC's own
ticker list. Former members are found by name: Wikipedia's table of index changes names every company that was added
or removed since 2007, and the SEC data carries the name each company had when it filed.

A candidate counts only if it filed at least ``MIN_FILINGS`` balance sheets while the ticker was in the index. That
test removes most wrong matches (a later company that reused the ticker, a different company with a similar name).
Everything here is pure; the files and the database are handled in ``studies.sec_store``.
"""

from __future__ import annotations

import difflib
import re
from collections.abc import Iterable, Mapping

import numpy as np
import pandas as pd

MIN_FILINGS = 2
FIRST_FILING = pd.Timestamp("2009-06-01")  # the first large companies filed XBRL statements in mid-2009
SLACK_BEFORE = pd.Timedelta(days=90)
SLACK_AFTER = pd.Timedelta(days=365)
CLOSE_CUTOFF = 0.88
PRIORITY = {"sec_ticker": 0, "name_exact": 1, "name_close": 2}
_DROP = frozenset({
    "INC", "CORP", "CORPORATION", "CO", "COMPANY", "LTD", "LLC", "PLC", "LP", "THE", "HOLDINGS", "HOLDING", "GROUP",
    "CLASS", "SERIES", "NEW", "DE", "AND", "OF", "INCORPORATED", "LIMITED", "A", "B", "C", "K",
})


def norm_name(name: str) -> str:
    """A name reduced to its distinguishing words (upper case, no punctuation, no legal suffixes)."""
    text = re.sub(r"\s*/[A-Za-z]{2,4}/?\s*$", " ", str(name))  # the SEC marks the state of incorporation: "AETNA INC /PA/"
    text = re.sub(r"\(.*?\)", " ", text.upper().replace("&", " AND ").replace("'", "").replace("’", ""))
    text = re.sub(r"[^A-Z0-9 ]", " ", text)
    return " ".join(w for w in text.split() if w not in _DROP)


def _squash(key: str) -> str:
    return key.replace(" ", "")


def window(first: pd.Timestamp, last: pd.Timestamp | None, today: pd.Timestamp) -> tuple[pd.Timestamp, pd.Timestamp]:
    """Filing dates that count for a ticker: from a quarter before it joined (not before 2009) to a year after it left."""
    start = max(first, FIRST_FILING) - SLACK_BEFORE
    end = (last if last is not None and not pd.isna(last) else today) + SLACK_AFTER
    return start, end


def count_filings(filed: np.ndarray | None, start: pd.Timestamp, end: pd.Timestamp) -> int:
    """How many of the (sorted, datetime64) filing dates fall between start and end."""
    if filed is None or len(filed) == 0:
        return 0
    return int(np.searchsorted(filed, np.datetime64(end), side="right") - np.searchsorted(filed, np.datetime64(start), side="left"))


def match_ticker(
    ticker: str,
    first: pd.Timestamp,
    last: pd.Timestamp | None,
    *,
    today: pd.Timestamp,
    sec_cik: int | None,
    wiki_names: Iterable[str],
    by_key: Mapping[str, set[int]],
    filings: Mapping[int, np.ndarray],
) -> tuple[int, str, int] | None:
    """(cik, method, filings in the window) of the best candidate for the ticker, or None."""
    start, end = window(first, last, today)
    found: dict[int, str] = {}
    if sec_cik is not None:
        found[sec_cik] = "sec_ticker"
    keys = list(by_key)
    for name in wiki_names:
        key = norm_name(name)
        if not key:
            continue
        for cik in by_key.get(key, ()):
            found.setdefault(cik, "name_exact")
        if key not in by_key:
            for hit in difflib.get_close_matches(key, keys, n=3, cutoff=CLOSE_CUTOFF):
                if _squash(hit)[:4] == _squash(key)[:4]:
                    for cik in by_key[hit]:
                        found.setdefault(cik, "name_close")
    scored = [(count_filings(filings.get(cik), start, end), cik, how) for cik, how in found.items()]
    scored = [s for s in scored if s[0] >= MIN_FILINGS]
    if not scored:
        return None
    n, cik, how = min(scored, key=lambda s: (-s[0], PRIORITY[s[2]], s[1]))
    return cik, how, n


def name_index(names: pd.DataFrame) -> dict[str, set[int]]:
    """normalized name -> the CIKs that filed under it (``names`` has the columns cik, name)."""
    index: dict[str, set[int]] = {}
    for cik, name in zip(names["cik"], names["name"], strict=True):
        key = norm_name(name)
        if key:
            index.setdefault(key, set()).add(int(cik))
    return index


def match_members(
    spells: pd.DataFrame,
    *,
    today: pd.Timestamp,
    sec_tickers: Mapping[str, int],
    wiki_names: Mapping[str, set[str]],
    current: set[str],
    names: pd.DataFrame,
    filings: Mapping[int, np.ndarray],
    sec_titles: Mapping[str, str] | None = None,
) -> pd.DataFrame:
    """One row per index ticker: ticker, cik (or <NA>), method, filings. ``spells`` has ticker, start_date, end_date.

    ``sec_titles`` (the SEC ticker list's company names) is a second name for a current member: it finds the old company
    when the SEC list already points to a newer holding company (a reorganization) that has filed too little.
    """
    by_key = name_index(names)
    rows = []
    for ticker, group in spells.groupby("ticker"):
        t = str(ticker)
        first = pd.Timestamp(group["start_date"].min())
        last = None if group["end_date"].isna().any() else pd.Timestamp(group["end_date"].max())
        sec_cik = sec_tickers.get(t.replace(".", "-")) if t in current else None
        known = set(wiki_names.get(t.upper(), ()))
        if t in current and sec_titles and t.replace(".", "-") in sec_titles:
            known.add(sec_titles[t.replace(".", "-")])
        hit = match_ticker(t, first, last, today=today, sec_cik=sec_cik, wiki_names=sorted(known), by_key=by_key, filings=filings)
        rows.append({"ticker": t, "cik": hit[0] if hit else pd.NA, "method": hit[1] if hit else None, "filings": hit[2] if hit else 0})
    out = pd.DataFrame(rows)
    out["cik"] = out["cik"].astype("Int64")
    return out
