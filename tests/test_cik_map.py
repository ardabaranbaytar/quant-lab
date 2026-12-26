import numpy as np
import pandas as pd

from quantlab.research.cik_map import count_filings, match_members, name_index, norm_name

T = pd.Timestamp
TODAY = T("2026-11-01")


def dates(*days: str) -> np.ndarray:
    return np.array(sorted(np.datetime64(d) for d in days), dtype="datetime64[ns]")


def test_norm_name_drops_legal_suffixes_and_punctuation():
    assert norm_name("Kohl's Corporation") == "KOHLS"
    assert norm_name("The Goodyear Tire & Rubber Company") == "GOODYEAR TIRE RUBBER"
    assert norm_name("Under Armour (Class A)") == "UNDER ARMOUR"
    assert norm_name("AETNA INC /PA/") == "AETNA" and norm_name("DUN & BRADSTREET CORP/NW") == "DUN BRADSTREET"


def test_count_filings_in_window():
    f = dates("2010-03-01", "2011-03-01", "2012-03-01")
    assert count_filings(f, T("2010-06-01"), T("2012-06-01")) == 2
    assert count_filings(None, T("2010-06-01"), T("2012-06-01")) == 0


def test_match_members_by_sec_list_by_name_and_rejects_reused_symbols():
    spells = pd.DataFrame({
        "ticker": ["NOW", "OLD", "REUSED", "SIMILAR"],
        "start_date": [T("2015-01-02"), T("2005-01-03"), T("2008-12-02"), T("2008-01-02")],
        "end_date": [pd.NaT, T("2013-06-03"), T("2017-04-05"), T("2014-01-02")],
    })
    names = pd.DataFrame({
        "cik": [1, 2, 3, 4, 5],
        "name": ["NOW CORP", "OLD INDUSTRIES INC", "REUSED CO", "REUSED CO", "CA TECHNOLOGIES"],
    })
    filings = {
        1: dates("2016-02-01", "2017-02-01", "2018-02-01"),
        2: dates("2010-02-01", "2011-02-01", "2012-02-01", "2013-02-01"),
        3: dates("2010-02-01", "2011-02-01", "2012-02-01", "2015-02-01"),  # the old company, inside the membership
        4: dates("2020-02-01", "2021-02-01", "2022-02-01"),  # a later company with the same name
        5: dates("2009-08-01", "2010-08-01", "2011-08-01"),
    }
    out = match_members(
        spells, today=TODAY, sec_tickers={"NOW": 1}, current={"NOW"},
        wiki_names={"OLD": {"Old Industries"}, "REUSED": {"Reused Co."}, "SIMILAR": {"USA Technologies"}},
        names=names, filings=filings,
    ).set_index("ticker")
    assert out.loc["NOW", "cik"] == 1 and out.loc["NOW", "method"] == "sec_ticker"
    assert out.loc["OLD", "cik"] == 2 and out.loc["OLD", "method"] == "name_exact"
    assert out.loc["REUSED", "cik"] == 3  # the CIK that filed while the ticker was in the index, not the later one
    assert pd.isna(out.loc["SIMILAR", "cik"])  # "USA Technologies" is not "CA Technologies"
    assert name_index(names)["REUSED"] == {3, 4}


def test_a_candidate_needs_two_balance_sheets_in_the_window():
    spells = pd.DataFrame({"ticker": ["X"], "start_date": [T("2010-01-04")], "end_date": [T("2012-01-03")]})
    names = pd.DataFrame({"cik": [9], "name": ["X CORP"]})
    out = match_members(spells, today=TODAY, sec_tickers={}, current=set(), wiki_names={"X": {"X Corp"}},
                        names=names, filings={9: dates("2011-02-01")})
    assert pd.isna(out.loc[0, "cik"])
