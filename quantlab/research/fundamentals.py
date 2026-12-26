"""Company financial statements from the SEC's quarterly "Financial Statement Data Sets" (2009 onwards).

Each quarterly zip holds ``sub.txt`` (one row per filing: company, CIK, SIC code, form, period, filing date) and
``num.txt`` (one row per reported number). Everything here is pure and works on the zip's bytes in memory: nothing is
extracted to disk, the member names and sizes are checked first, and only a short list of balance-sheet, income and
cash-flow items for whole-company (no segment) values is kept. The download and the file handling are in
``studies.sec_fundamentals``.

The filing date (``filed``) is kept so that later analysis can use only what was public on a given day.
"""

from __future__ import annotations

import io
import re
import zipfile
from collections.abc import Iterator

import pandas as pd

QUARTER = re.compile(r"^(20\d\d)q([1-4])$")
FORMS = frozenset({"10-K", "10-Q", "10-K/A", "10-Q/A", "10-KT", "10-QT"})
MAX_UNZIPPED = 6_000_000_000  # bytes; a recent quarter is about 1 GB unzipped
CHUNK = 1_000_000  # rows of num.txt read at a time

TAGS = frozenset({
    # balance sheet
    "Assets", "AssetsCurrent", "Liabilities", "LiabilitiesCurrent", "LiabilitiesAndStockholdersEquity",
    "StockholdersEquity", "StockholdersEquityIncludingPortionAttributableToNoncontrollingInterest",
    "CashAndCashEquivalentsAtCarryingValue", "CashCashEquivalentsRestrictedCashAndRestrictedCashEquivalents",
    "LongTermDebt", "LongTermDebtNoncurrent", "LongTermDebtCurrent", "DebtCurrent", "ShortTermBorrowings",
    "LongTermDebtAndCapitalLeaseObligations", "RetainedEarningsAccumulatedDeficit",
    # income statement
    "Revenues", "RevenueFromContractWithCustomerExcludingAssessedTax", "SalesRevenueNet", "GrossProfit",
    "OperatingIncomeLoss", "InterestExpense", "NetIncomeLoss",
    "IncomeLossFromContinuingOperationsBeforeIncomeTaxesExtraordinaryItemsNoncontrollingInterest",
    # cash flow
    "NetCashProvidedByUsedInOperatingActivities",
    # shares outstanding on the cover page
    "EntityCommonStockSharesOutstanding",
})
SUB_COLUMNS = ["adsh", "cik", "name", "sic", "form", "period", "fy", "fp", "filed", "prevrpt"]
NUM_COLUMNS = ["adsh", "tag", "ddate", "qtrs", "uom", "segments", "coreg", "value"]


def quarters(first: str, last: str) -> list[str]:
    """['2009q1', ..., '2026q3'] from ``first`` to ``last`` inclusive."""
    out = []
    for text in (first, last):
        if not QUARTER.match(text):
            raise ValueError(f"not a quarter: {text}")
    y, q = int(first[:4]), int(first[5])
    while f"{y}q{q}" <= last:
        out.append(f"{y}q{q}")
        y, q = (y + 1, 1) if q == 4 else (y, q + 1)
    return out


def check_archive(z: zipfile.ZipFile) -> None:
    """Raise unless the archive is a plain flat zip with sub.txt and num.txt of a sensible size."""
    infos = z.infolist()
    names = [i.filename for i in infos]
    if any("/" in n or "\\" in n or ".." in n or n.startswith(".") for n in names):
        raise ValueError(f"unexpected member names: {names[:6]}")
    if not {"sub.txt", "num.txt"} <= set(names):
        raise ValueError(f"sub.txt or num.txt missing: {names[:6]}")
    if sum(i.file_size for i in infos) > MAX_UNZIPPED:
        raise ValueError("archive is larger than expected when unzipped")


def read_filings(z: zipfile.ZipFile) -> pd.DataFrame:
    """The 10-K / 10-Q filings of the quarter (columns SUB_COLUMNS; ``filed`` and ``period`` as dates)."""
    with z.open("sub.txt") as f:
        sub = pd.read_csv(f, sep="\t", dtype=str, usecols=lambda c: c in SUB_COLUMNS, quoting=3, encoding="utf-8", encoding_errors="replace")
    sub = sub[sub["form"].isin(FORMS)].copy()
    sub["cik"] = pd.to_numeric(sub["cik"], errors="coerce").astype("Int64")
    sub["filed"] = pd.to_datetime(sub["filed"], format="%Y%m%d", errors="coerce")
    sub["period"] = pd.to_datetime(sub["period"], format="%Y%m%d", errors="coerce")
    return sub


def _chunks(z: zipfile.ZipFile) -> Iterator[pd.DataFrame]:
    with z.open("num.txt") as f:
        yield from pd.read_csv(f, sep="\t", dtype=str, usecols=lambda c: c in NUM_COLUMNS, chunksize=CHUNK,
                               quoting=3, encoding="utf-8", encoding_errors="replace")


def read_numbers(z: zipfile.ZipFile, adsh: set[str]) -> pd.DataFrame:
    """The wanted items of the given filings: whole-company values in dollars or shares (columns adsh, tag, ddate, qtrs, value)."""
    kept = []
    for chunk in _chunks(z):
        keep = chunk["tag"].isin(TAGS) & chunk["adsh"].isin(adsh) & chunk["uom"].isin(["USD", "shares"])
        if "segments" in chunk:
            keep &= chunk["segments"].isna()
        if "coreg" in chunk:
            keep &= chunk["coreg"].isna()
        if keep.any():
            kept.append(chunk.loc[keep, ["adsh", "tag", "ddate", "qtrs", "value"]])
    if not kept:
        return pd.DataFrame(columns=["adsh", "tag", "ddate", "qtrs", "value"])
    out = pd.concat(kept, ignore_index=True)
    out["ddate"] = pd.to_datetime(out["ddate"], format="%Y%m%d", errors="coerce")
    out["qtrs"] = pd.to_numeric(out["qtrs"], errors="coerce").astype("Int64")
    out["value"] = pd.to_numeric(out["value"], errors="coerce")
    return out.dropna(subset=["ddate", "value"]).drop_duplicates(["adsh", "tag", "ddate", "qtrs"])


def parse_quarter(archive: bytes | str) -> pd.DataFrame:
    """One quarter as a long table: filing facts (cik, name, sic, form, period, fy, fp, filed) beside tag, ddate, qtrs, value.

    ``archive`` is the zip's bytes or a path to it.
    """
    source = io.BytesIO(archive) if isinstance(archive, bytes) else archive
    with zipfile.ZipFile(source) as z:
        check_archive(z)
        sub = read_filings(z)
        nums = read_numbers(z, set(sub["adsh"]))
    return nums.merge(sub.drop(columns=["prevrpt"]), on="adsh", how="inner")
