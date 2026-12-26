"""Index members that Yahoo no longer knows under the symbol they had, because the company was renamed.

Yahoo serves one history per symbol, under the company's current symbol. An S&P 500 member that changed its symbol (a rename,
or the old company becoming the successor of a merger) therefore has no prices under the old symbol, although the history
exists under the new one. ``RENAMES`` maps the old symbol to the one that carries it today; ``recover_renamed`` gives the old
symbol that history, up to the day the company left the index list under the old symbol, but only when the data agree:

* the new symbol has prices, the old one has none,
* the new symbol's history starts no later than ``tolerance_days`` after the old symbol entered the index list (otherwise it
  is a different, younger company, and its prices are not the member's).

Only renames and successors whose history Yahoo is known to carry are listed. Acquisitions, bankruptcies and splits into
different companies are not (nothing to recover). A wrong entry would give a member the prices of another company, so an
entry is added only with a reason to think the history is continuous, and the check above must pass.
"""

from __future__ import annotations

from typing import Any

import pandas as pd

# old symbol in the index list -> the symbol that carries its history on Yahoo today
RENAMES: dict[str, str] = {
    "BK": "BNY",       # Bank of New York Mellon, ticker changed 2025-26
    "MMC": "MRSH",     # Marsh & McLennan, ticker changed 2026
    "PKI": "RVTY",     # PerkinElmer -> Revvity, 2023
    "BLL": "BALL",     # Ball Corp, ticker changed 2022
    "GPS": "GAP",      # Gap Inc, ticker changed 2022
    "UTX": "RTX",      # United Technologies -> Raytheon Technologies (RTX), 2020
    "ANTM": "ELV",     # Anthem -> Elevance Health, 2022
    "ABC": "COR",      # AmerisourceBergen -> Cencora, 2023
    "TMK": "GL",       # Torchmark -> Globe Life, 2019
    "CTL": "LUMN",     # CenturyLink -> Lumen, 2020
    "ADS": "BFH",      # Alliance Data -> Bread Financial, 2022
    "BHGE": "BKR",     # Baker Hughes, a GE company -> Baker Hughes, 2019
    "SYMC": "GEN",     # Symantec -> NortonLifeLock -> Gen Digital
    "NLOK": "GEN",     # NortonLifeLock -> Gen Digital, 2022
    "PX": "LIN",       # Praxair -> Linde plc, 2018
    "COG": "CTRA",     # Cabot Oil & Gas -> Coterra, 2021
    "WLTW": "WTW",     # Willis Towers Watson, ticker changed 2022
    "FI": "FISV",      # Fiserv, ticker FISV -> FI -> FISV
    "RE": "EG",        # Everest Re -> Everest Group, 2023
    "HRS": "LHX",      # Harris -> L3Harris, 2019
    "JEC": "J",        # Jacobs Engineering, ticker changed 2017
    "KORS": "CPRI",    # Michael Kors -> Capri Holdings, 2019
    "FLT": "CPAY",     # Fleetcor -> Corpay, 2024
    "MYL": "VTRS",     # Mylan -> Viatris, 2020
    "HCP": "DOC",      # HCP -> Healthpeak, ticker PEAK then DOC
    "CCE": "CCEP",     # Coca-Cola Enterprises -> Coca-Cola Europacific Partners, 2016
    "DWDP": "DD",      # DowDuPont -> DuPont de Nemours, 2019
    "FBHS": "FBIN",    # Fortune Brands Home & Security -> Fortune Brands Innovations, 2022
}


def new_symbols(renames: dict[str, str] = RENAMES) -> list[str]:
    """The symbols that carry the renamed histories (some may not be in the index list themselves)."""
    return sorted(set(renames.values()))


def recover_renamed(
    prices: pd.DataFrame,
    spells: pd.DataFrame,
    renames: dict[str, str] = RENAMES,
    tolerance_days: int = 30,
) -> tuple[pd.DataFrame, list[dict[str, Any]]]:
    """Add the history of each renamed member under its old symbol; returns only the new columns and a record of each.

    The copy runs from the new symbol's first price to the day the old symbol left the index list (no end if it never
    did). A rename is skipped, with the reason in the record, when it fails the checks in the module docstring.
    """
    first_member = spells.groupby("ticker")["start_date"].min()
    last_member = spells.groupby("ticker")["end_date"].apply(lambda e: pd.NaT if e.isna().any() else e.max())
    columns: dict[str, pd.Series] = {}
    records: list[dict[str, Any]] = []
    for old, new in renames.items():
        base = {"old": old, "new": new}
        if old not in first_member.index:
            records.append({**base, "status": "skipped", "reason": "old symbol not in the index list"})
        elif old in prices.columns and prices[old].notna().any():
            records.append({**base, "status": "skipped", "reason": "old symbol already has prices"})
        elif new not in prices.columns or not prices[new].notna().any():
            records.append({**base, "status": "skipped", "reason": "new symbol has no prices"})
        else:
            first_price = prices[new].first_valid_index()
            start = pd.Timestamp(first_member[old])
            if pd.Timestamp(str(first_price)) > start + pd.Timedelta(days=tolerance_days):
                records.append({**base, "status": "skipped", "reason": f"history starts {str(first_price)[:10]}, after the member joined"})
                continue
            end = last_member[old]
            series = prices[new] if pd.isna(end) else prices[new].loc[: pd.Timestamp(end) + pd.Timedelta(days=7)]
            columns[old] = series.dropna()
            records.append({**base, "status": "recovered", "from": str(series.first_valid_index())[:10],
                            "to": str(series.last_valid_index())[:10], "days": int(series.notna().sum())})
    frame = pd.DataFrame(columns).reindex(prices.index) if columns else pd.DataFrame(index=prices.index)
    return frame, records
