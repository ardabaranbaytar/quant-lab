"""Fetch the SEC's quarterly Financial Statement Data Sets and keep a short list of balance-sheet items per filing.

For every quarter from 2009q1: download ``<quarter>.zip`` from sec.gov, read it in memory (nothing is extracted), keep the
whole-company values of a few dozen items (assets, debt, equity, cash, revenue, net income, ...) of the 10-K and 10-Q
filings, write them to ``.cache/sec_fsds/parsed/<quarter>.parquet`` and delete the zip. An interrupted run resumes.

SEC asks automated clients to declare who they are and to stay under 10 requests a second; this run makes one request
at a time with a pause. The contact string for the User-Agent comes from the environment (``SEC_CONTACT``), is sent only
to sec.gov and is never printed or written anywhere.

Usage:  SEC_CONTACT=<e-mail> python -m studies.sec_fundamentals [--first 2009q1] [--last 2026q3] [--limit N]
Writes: .cache/sec_fsds/parsed/<quarter>.parquet
"""

from __future__ import annotations

import argparse
import os
import time
from pathlib import Path

import pandas as pd
import requests

from quantlab.research.fundamentals import parse_quarter, quarters

BASE = "https://www.sec.gov/files/dera/data/financial-statement-data-sets"
ROOT = Path(".cache/sec_fsds")
PARSED = ROOT / "parsed"
MAX_ZIP = 400_000_000  # bytes; recent quarters are 60-125 MB
PAUSE = 2.0  # seconds between requests
T0 = time.time()


def log(msg: str) -> None:
    print(f"[{(time.time() - T0) / 60:6.1f} min] {msg}", flush=True)


def download(http: requests.Session, quarter: str, target: Path) -> int:
    url = f"{BASE}/{quarter}.zip"
    if not url.startswith("https://www.sec.gov/"):
        raise ValueError("unexpected host")
    for attempt in range(1, 4):
        try:
            with http.get(url, stream=True, timeout=180, allow_redirects=False) as r:
                if r.status_code in (403, 429):
                    raise SystemExit(f"SEC answered {r.status_code} for {quarter}: stopping, not retrying")
                if r.status_code != 200:
                    raise requests.HTTPError(f"HTTP {r.status_code}")
                size = 0
                with open(target, "wb") as f:
                    for chunk in r.iter_content(1 << 20):
                        size += len(chunk)
                        if size > MAX_ZIP:
                            raise ValueError("zip is larger than expected")
                        f.write(chunk)
                return size
        except (requests.RequestException, OSError) as exc:
            log(f"{quarter}: attempt {attempt} failed ({type(exc).__name__}); retrying")
            time.sleep(10 * attempt)
    raise SystemExit(f"{quarter}: download failed three times")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--first", default="2009q1")
    ap.add_argument("--last", default="2026q3")
    ap.add_argument("--limit", type=int, default=None, help="stop after this many quarters")
    args = ap.parse_args()
    contact = os.environ.get("SEC_CONTACT")
    if not contact:
        raise SystemExit("SEC_CONTACT is not set (the e-mail for the User-Agent)")
    PARSED.mkdir(parents=True, exist_ok=True)
    http = requests.Session()
    http.headers.update({"User-Agent": f"quant-lab research {contact}", "Accept-Encoding": "gzip, deflate"})
    done = 0
    for q in quarters(args.first, args.last):
        out = PARSED / f"{q}.parquet"
        if out.exists():
            continue
        if args.limit is not None and done >= args.limit:
            log(f"stopping after {done} quarters (--limit)")
            break
        zip_path = ROOT / f"{q}.zip"
        if not zip_path.exists():
            size = download(http, q, zip_path)
            log(f"{q}: downloaded {size / 1e6:.1f} MB")
            time.sleep(PAUSE)
        table = parse_quarter(str(zip_path))
        table.to_parquet(out)
        zip_path.unlink()
        log(f"{q}: {table['adsh'].nunique():,} filings, {table['cik'].nunique():,} companies, {len(table):,} numbers kept")
        done += 1
    have = sorted(p.stem for p in PARSED.glob("*.parquet"))
    log(f"{len(have)} quarters parsed ({have[0] if have else '-'} .. {have[-1] if have else '-'})")
    if have:
        all_ = pd.concat([pd.read_parquet(PARSED / f"{q}.parquet", columns=["cik"]) for q in have])
        log(f"{all_['cik'].nunique():,} different companies in all quarters")


if __name__ == "__main__":
    main()
