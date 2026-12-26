import numpy as np
import pandas as pd

from quantlab.research.ticker_changes import RENAMES, new_symbols, recover_renamed


def _setup() -> tuple[pd.DataFrame, pd.DataFrame]:
    idx = pd.bdate_range("1990-01-01", "2010-12-31")
    prices = pd.DataFrame(np.nan, index=idx, columns=["NEWA", "NEWB", "NEWC", "OLDD", "NEWD"])
    prices["NEWA"] = np.linspace(10, 20, len(idx))                          # carries OLDA's whole history
    prices.loc["2005-01-03":, "NEWB"] = 5.0                                  # a younger company that took OLDB's symbol
    prices["NEWC"] = 7.0
    prices["OLDD"] = 3.0                                                     # OLDD still has its own prices
    prices["NEWD"] = 9.0
    spells = pd.DataFrame({
        "ticker": ["OLDA", "OLDB", "OLDD", "NEWA", "OLDX"],
        "start_date": pd.to_datetime(["1996-01-02", "1996-01-02", "1996-01-02", "2003-06-02", "1996-01-02"]),
        "end_date": pd.DatetimeIndex(["2003-06-02", "2002-01-01", "2005-01-01", pd.NaT, "2001-01-01"]),
    })
    return prices, spells


def test_a_renamed_member_gets_its_new_symbols_history_up_to_the_day_it_left_the_list():
    prices, spells = _setup()
    renames = {"OLDA": "NEWA", "OLDB": "NEWB", "OLDC": "NEWC", "OLDD": "NEWD", "OLDX": "NOSUCH"}
    frame, records = recover_renamed(prices, spells, renames)
    assert list(frame.columns) == ["OLDA"]
    series = frame["OLDA"].dropna()
    assert series.index[0] == prices.index[0] and series.index[-1] <= pd.Timestamp("2003-06-09")
    assert series.iloc[0] == prices["NEWA"].iloc[0]
    reasons = {r["old"]: r["reason"] for r in records if r["status"] == "skipped"}
    assert "after the member joined" in reasons["OLDB"]                     # the symbol's current holder is a younger company
    assert "not in the index list" in reasons["OLDC"]
    assert "already has prices" in reasons["OLDD"]
    assert "no prices" in reasons["OLDX"]
    assert [r["old"] for r in records if r["status"] == "recovered"] == ["OLDA"]


def test_a_member_still_in_the_index_is_copied_to_the_end():
    prices, spells = _setup()
    spells.loc[spells.ticker == "OLDA", "end_date"] = pd.NaT
    frame, _ = recover_renamed(prices, spells, {"OLDA": "NEWA"})
    assert frame["OLDA"].dropna().index[-1] == prices.index[-1]


def test_the_rename_table_has_no_self_loops_and_names_each_new_symbol_once_in_the_list_of_symbols():
    assert all(old != new for old, new in RENAMES.items())
    assert len(new_symbols()) == len(set(RENAMES.values()))
    assert "ARNC" not in RENAMES and "WRK" not in RENAMES                    # successors whose history is not the member's
