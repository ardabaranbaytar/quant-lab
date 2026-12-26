"""Tie index members to their SEC filings and store the balance-sheet numbers in the database.

Inputs (all read from ``.cache``): the parsed SEC quarters (``studies.sec_fundamentals``), the SEC ticker list
(``sec_tickers/company_tickers.json``) and Wikipedia's table of index changes (``wikipedia_hist/page.json``, fetched
here when missing: the page "Historical components of the S&P 500" through the MediaWiki API, https only, size capped).

Output: table ``company_cik`` (ticker -> CIK, SIC code, how it was matched) and table ``fundamentals`` (the kept numbers
of every matched company, each with the day it was filed).

Usage:  python -m studies.sec_store [--dry-run]
"""

from __future__ import annotations

import argparse
import io
import json
from pathlib import Path

import numpy as np
import pandas as pd
import requests

from quantlab.db import init_db, session_scope
from quantlab.db import repository as repo
from quantlab.research.cik_map import match_members
from quantlab.universe import current_members, load_sp500_spells

CACHE = Path(".cache")
PARSED = CACHE / "sec_fsds" / "parsed"
TICKERS = CACHE / "sec_tickers" / "company_tickers.json"
WIKI = CACHE / "wikipedia_hist" / "page.json"
WIKI_PAGE = "Historical components of the S&P 500"
MAX_WIKI = 20_000_000


def log(msg: str) -> None:
    print(msg, flush=True)


def wikipedia_names() -> dict[str, set[str]]:
    """ticker -> the company names Wikipedia gives it in the table of index changes (added and removed columns)."""
    if not WIKI.exists():
        WIKI.parent.mkdir(parents=True, exist_ok=True)
        r = requests.get("https://en.wikipedia.org/w/api.php", timeout=60, stream=True,
                         params={"action": "parse", "page": WIKI_PAGE, "prop": "text", "format": "json", "formatversion": "2"},
                         headers={"User-Agent": "quant-lab-research/1.0 (personal study project)"})
        r.raise_for_status()
        raw = r.raw.read(MAX_WIKI + 1, decode_content=True)
        if len(raw) > MAX_WIKI:
            raise SystemExit("Wikipedia page is larger than expected")
        WIKI.write_bytes(raw)
    html = json.loads(WIKI.read_bytes())["parse"]["text"]
    table = pd.read_html(io.StringIO(html))[0]
    table.columns = ["date", "add_t", "add_n", "rem_t", "rem_n", "reason", "refs"]
    names: dict[str, set[str]] = {}
    for tcol, ncol in (("add_t", "add_n"), ("rem_t", "rem_n")):
        for t, n in zip(table[tcol], table[ncol], strict=True):
            if isinstance(t, str) and isinstance(n, str):
                names.setdefault(t.strip().upper(), set()).add(n)
    return names


def load_parsed() -> pd.DataFrame:
    files = sorted(PARSED.glob("*.parquet"))
    if not files:
        raise SystemExit("no parsed SEC quarters: run studies.sec_fundamentals first")
    return pd.concat([pd.read_parquet(f) for f in files], ignore_index=True)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--dry-run", action="store_true", help="match and report, write nothing to the database")
    args = ap.parse_args()
    if not TICKERS.exists():
        raise SystemExit(f"{TICKERS} is missing (SEC's company_tickers.json)")
    sec = json.loads(TICKERS.read_bytes())
    sec_tickers = {v["ticker"].upper(): int(v["cik_str"]) for v in sec.values()}
    sec_titles = {v["ticker"].upper(): str(v["title"]) for v in sec.values()}

    parsed = load_parsed()
    parsed["cik"] = parsed["cik"].astype("int64")
    log(f"{len(parsed):,} numbers from {parsed['cik'].nunique():,} companies in {len(list(PARSED.glob('*.parquet')))} quarters")
    names = parsed[["cik", "name"]].drop_duplicates()
    assets = parsed.loc[parsed["tag"] == "Assets", ["cik", "filed"]].drop_duplicates()
    filings = {int(str(c)): np.sort(g["filed"].to_numpy(dtype="datetime64[ns]")) for c, g in assets.groupby("cik")}

    spells = load_sp500_spells()
    today = pd.Timestamp.today().normalize()
    mapping = match_members(spells, today=today, sec_tickers=sec_tickers, wiki_names=wikipedia_names(),
                            current=set(current_members(spells)), names=names, filings=filings, sec_titles=sec_titles)
    matched = mapping[mapping["cik"].notna()].copy()
    latest = parsed.sort_values("filed").drop_duplicates("cik", keep="last").set_index("cik")[["name", "sic"]]
    matched["name"] = matched["cik"].astype("int64").map(latest["name"])
    matched["sic"] = matched["cik"].astype("int64").map(latest["sic"])
    log(f"matched {len(matched)} of {len(mapping)} index tickers: {matched['method'].value_counts().to_dict()}")

    # how much of the index at the start of each year has a balance sheet filed by then
    cik_of = dict(zip(matched["ticker"], matched["cik"].astype("int64"), strict=True))
    first_filed = assets.groupby("cik")["filed"].min()
    for year in (2010, 2012, 2015, 2018, 2021, 2024):
        day = pd.Timestamp(f"{year}-01-04")
        members = spells[(spells["start_date"] <= day) & (spells["end_date"].isna() | (spells["end_date"] > day))]["ticker"].unique()
        ok = sum(1 for t in members if t in cik_of and first_filed.get(cik_of[t], pd.Timestamp.max) <= day)
        log(f"  {year}: {ok} of {len(members)} members have a balance sheet filed ({ok / max(len(members), 1):.0%})")
    if args.dry_run:
        return

    facts = parsed[parsed["cik"].isin(set(cik_of.values()))][["cik", "tag", "ddate", "qtrs", "filed", "value", "form"]]
    facts = facts.drop_duplicates(["cik", "tag", "ddate", "qtrs", "filed"], keep="last")
    init_db()
    with session_scope() as s:
        n_map = repo.save_company_cik(s, matched)
    with session_scope() as s:
        n_facts = repo.save_fundamentals(s, facts)
    log(f"stored {n_map} ticker -> CIK rows and {n_facts:,} numbers for {facts['cik'].nunique()} companies")


if __name__ == "__main__":
    main()
