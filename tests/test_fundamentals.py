import io
import zipfile

import pandas as pd
import pytest

from quantlab.research.fundamentals import parse_quarter, quarters

SUB = (
    "adsh\tcik\tname\tsic\tform\tperiod\tfy\tfp\tfiled\tprevrpt\n"
    "A-1\t100\tALPHA CORP\t3674\t10-K\t20091231\t2009\tFY\t20100225\t0\n"
    "A-2\t200\tBETA INC\t6021\t8-K\t20091231\t2009\tFY\t20100301\t0\n"
    "A-3\t300\tGAMMA CO\t2810\t10-Q\t20100331\t2010\tQ1\t20100510\t0\n"
)
NUM = (
    "adsh\ttag\tversion\tddate\tqtrs\tuom\tsegments\tcoreg\tvalue\tfootnote\n"
    "A-1\tAssets\tus-gaap/2009\t20091231\t0\tUSD\t\t\t1000.0\t\n"
    "A-1\tAssets\tus-gaap/2009\t20091231\t0\tUSD\tProduct=X;\t\t400.0\t\n"  # a segment value: dropped
    "A-1\tAssets\tus-gaap/2009\t20091231\t0\tUSD\t\tSubsidiary\t300.0\t\n"  # a co-registrant: dropped
    "A-1\tCustomTag\tA-1\t20091231\t0\tUSD\t\t\t5.0\t\n"  # not a wanted item
    "A-1\tNetIncomeLoss\tus-gaap/2009\t20091231\t4\tUSD\t\t\t-50.0\t\n"
    "A-1\tEntityCommonStockSharesOutstanding\tdei/2009\t20100215\t0\tshares\t\t\t2000000.0\t\n"
    "A-2\tAssets\tus-gaap/2009\t20091231\t0\tUSD\t\t\t999.0\t\n"  # an 8-K: dropped
    "A-3\tAssets\tus-gaap/2009\t20100331\t0\tEUR\t\t\t77.0\t\n"  # not dollars: dropped
    "A-3\tLiabilities\tus-gaap/2009\t20100331\t0\tUSD\t\t\t60.0\t\n"
)


def archive(members: dict[str, str]) -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        for name, text in members.items():
            z.writestr(name, text)
    return buf.getvalue()


def test_quarters():
    assert quarters("2009q3", "2010q2") == ["2009q3", "2009q4", "2010q1", "2010q2"]
    with pytest.raises(ValueError):
        quarters("2009", "2010q2")


def test_parse_quarter_keeps_whole_company_values_of_annual_and_quarterly_reports():
    out = parse_quarter(archive({"sub.txt": SUB, "num.txt": NUM, "readme.htm": "<html></html>"}))
    got = {(r.cik, r.tag, r.qtrs): r.value for r in out.itertuples()}
    assert got == {
        (100, "Assets", 0): 1000.0,
        (100, "NetIncomeLoss", 4): -50.0,
        (100, "EntityCommonStockSharesOutstanding", 0): 2_000_000.0,
        (300, "Liabilities", 0): 60.0,
    }
    row = out[out["tag"] == "Assets"].iloc[0]
    assert row["name"] == "ALPHA CORP" and row["sic"] == "3674" and row["form"] == "10-K"
    assert row["filed"] == pd.Timestamp("2010-02-25") and row["period"] == pd.Timestamp("2009-12-31")


def test_parse_quarter_reads_the_older_layout_without_segments():
    old = (
        "adsh\ttag\tversion\tcoreg\tddate\tqtrs\tuom\tvalue\tfootnote\n"
        "A-1\tAssets\tus-gaap/2009\t\t20091231\t0\tUSD\t1000.0\t\n"
    )
    out = parse_quarter(archive({"sub.txt": SUB, "num.txt": old}))
    assert list(out["value"]) == [1000.0]


def test_parse_quarter_rejects_unexpected_archives():
    with pytest.raises(ValueError, match="member names"):
        parse_quarter(archive({"sub.txt": SUB, "num.txt": NUM, "../evil.txt": "x"}))
    with pytest.raises(ValueError, match="missing"):
        parse_quarter(archive({"sub.txt": SUB}))
