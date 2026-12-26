import io
import zipfile

import pandas as pd
import pytest

from quantlab.research.tiingo import (
    choose_listing,
    fetch_plan,
    known_days_only,
    members_without_prices,
    parse_supported,
    quality,
    rows_inside,
    series_from_rows,
    tiingo_symbol,
)

T = pd.Timestamp


def archive(csv: str, name: str = "supported_tickers.csv") -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        z.writestr(name, csv)
    return buf.getvalue()


LIST = (
    "ticker,exchange,assetType,priceCurrency,startDate,endDate\n"
    "AAA,NYSE,Stock,USD,1990-01-02,2010-06-30\n"
    "BBB,NYSE,Stock,USD,2015-01-02,2026-10-30\n"
    "CCC,NYSE,ETF,USD,1990-01-02,2026-10-30\n"
    "DDD,SHE,Stock,CNY,2007-01-04,2026-10-30\n"
    "EEE,NYSE,Stock,USD,,\n"
    "BRK-B,NYSE,Stock,USD,1996-05-09,2026-10-30\n"
)


def test_parse_supported_keeps_dated_us_dollar_stocks_only():
    out = parse_supported(archive(LIST))
    assert list(out["ticker"]) == ["AAA", "BBB", "BRK-B"]
    assert out.loc[0, "start"] == T("1990-01-02")


def test_parse_supported_rejects_unexpected_archives():
    with pytest.raises(ValueError, match="unexpected archive"):
        parse_supported(archive(LIST, name="../evil.csv"))
    with pytest.raises(ValueError, match="lacks columns"):
        parse_supported(archive("ticker,exchange\nAAA,NYSE\n"))


def test_symbol_uses_a_dash_for_share_classes():
    assert tiingo_symbol("BRK.B") == "BRK-B"
    assert tiingo_symbol("AAA") == "AAA"


def spells() -> pd.DataFrame:
    return pd.DataFrame({
        "ticker": ["AAA", "BBB", "CUR", "OK", "BRK.B"],
        "start_date": ["1996-01-02", "1996-01-02", "1996-01-02", "1996-01-02", "1998-01-02"],
        "end_date": ["2005-06-30", "2001-03-01", None, "2005-06-30", "2008-01-02"],
    })


def test_members_without_prices():
    stored = pd.DataFrame({
        "ticker": ["BBB", "OK", "CUR"],
        # BBB: prices begin long after the member left (a reused symbol); OK: prices inside the membership; CUR: current member
        "first": ["2015-01-02", "1990-01-02", "1990-01-02"],
        "last": ["2026-10-30", "2005-06-30", "2026-10-30"],
    })
    out = members_without_prices(spells(), stored, current=["CUR"])
    assert sorted(out.index) == ["AAA", "BBB", "BRK.B"]  # no stored price, reused symbol, no stored price
    assert out.loc["AAA", "first"] == T("1996-01-02") and out.loc["AAA", "last"] == T("2005-06-30")


def test_choose_listing_rejects_a_later_company_and_accepts_the_member():
    supported = parse_supported(archive(LIST))
    ok = choose_listing(supported, "AAA", T("1996-01-02"), T("2005-06-30"))
    assert ok is not None and ok["covers_start"] and ok["overlap_days"] > 3000
    # BBB's Tiingo history starts in 2015, after the member left in 2001: a different company
    assert choose_listing(supported, "BBB", T("1996-01-02"), T("2001-03-01")) is None
    assert choose_listing(supported, "ZZZ", T("1996-01-02"), T("2001-03-01")) is None  # not at Tiingo
    share_class = choose_listing(supported, "BRK.B", T("1998-01-02"), T("2008-01-02"))
    assert share_class is not None and share_class["covers_start"] is True


def test_choose_listing_marks_a_late_start_and_needs_a_year_of_overlap():
    late = pd.DataFrame({"ticker": ["LATE", "TINY"], "start": [T("1999-06-01"), T("2004-12-01")], "end": [T("2005-06-30")] * 2})
    got = choose_listing(late, "LATE", T("1996-01-02"), T("2005-06-30"))
    assert got is not None and got["covers_start"] is False
    assert choose_listing(late, "TINY", T("1996-01-02"), T("2005-06-30")) is None  # seven months of overlap


def test_fetch_plan_puts_full_histories_first():
    supported = pd.DataFrame({
        "ticker": ["LATE", "FULL", "LONG"],
        "start": [T("1999-06-01"), T("1990-01-02"), T("1980-01-02")],
        "end": [T("2005-06-30"), T("2004-06-30"), T("2005-06-30")],
    })
    missing = pd.DataFrame({"first": [T("1996-01-02")] * 3, "last": [T("2005-06-30")] * 3}, index=["LATE", "FULL", "LONG"])
    plan = fetch_plan(supported, missing)
    assert list(plan["ticker"]) == ["LONG", "FULL", "LATE"]


def test_series_from_rows_adjusted_close_and_volume():
    rows = [
        {"date": "2000-01-04T00:00:00.000Z", "adjClose": 10.0, "volume": 100},
        {"date": "2000-01-03T00:00:00.000Z", "adjClose": 9.0, "volume": 0},
        {"date": "2000-01-04T00:00:00.000Z", "adjClose": 11.0, "volume": 120},  # duplicate day: the last one wins
        {"date": "2000-01-05T00:00:00.000Z", "adjClose": 0.0, "volume": 5},  # not a price
    ]
    out = series_from_rows(rows)
    assert list(out.index) == [T("2000-01-03"), T("2000-01-04"), T("2000-01-05")]
    assert out["close"].iloc[1] == 11.0 and pd.isna(out["close"].iloc[2])
    assert out["volume"].iloc[0] == 0


def test_quality_record():
    idx = pd.to_datetime(["1996-01-03", "1996-01-04", "1996-01-05", "2001-02-20"])
    s = pd.DataFrame({"close": [10.0, 4.0, 4.2, 4.0], "volume": [5, 6, 0, 7]}, index=idx)
    q = quality(s, T("1996-01-02"), T("2001-03-01"))
    assert q["rows"] == 4 and q["from"] == "1996-01-03" and q["to"] == "2001-02-20"
    assert q["covers_start"] is True and q["reaches_end"] is True
    assert q["big_moves"] == 1  # the 60% drop on 1996-01-04
    assert q["volume_days"] == pytest.approx(0.75)
    short = quality(s.iloc[:3], T("1996-01-02"), T("2001-03-01"))
    assert short["reaches_end"] is False


def test_rows_inside_counts_priced_days_in_the_membership():
    idx = pd.to_datetime(["1999-12-30", "2000-01-03", "2000-01-04", "2000-01-05", "2001-06-01"])
    s = pd.DataFrame({"close": [1.0, 2.0, float("nan"), 3.0, 4.0], "volume": [1, 1, 1, 1, 1]}, index=idx)
    assert rows_inside(s, T("2000-01-01"), T("2000-12-31")) == 2  # the missing price and the days outside do not count
    assert rows_inside(s, T("2005-01-01"), T("2006-01-01")) == 0  # a later company with the same symbol


def test_known_days_only_drops_days_no_other_source_has():
    idx = pd.to_datetime(["2000-01-03", "2000-01-04", "2000-01-05"])
    frame = pd.DataFrame({"AAA": [1.0, 2.0, 3.0]}, index=idx)
    out, extra = known_days_only(frame, pd.DatetimeIndex(["2000-01-03", "2000-01-05"]))
    assert list(out.index) == [T("2000-01-03"), T("2000-01-05")] and list(extra) == [T("2000-01-04")]
