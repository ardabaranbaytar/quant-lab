from __future__ import annotations

import numpy as np
import pandas as pd

from studies.check_prices import classify

DAYS = pd.bdate_range("2026-01-01", periods=60)
FRESH = pd.Series(np.linspace(100.0, 160.0, len(DAYS)), index=DAYS)


def test_one_basis_is_ok_or_stale():
    assert classify(FRESH, FRESH) == ("ok", [])
    assert classify(FRESH * 1.003, FRESH) == ("stale", [])


def test_two_bases_are_mixed_at_the_seam():
    stored = FRESH.copy()
    stored.iloc[:40] *= 4.0
    verdict, steps = classify(stored, FRESH)
    assert verdict == "mixed"
    assert [d for d, _ in steps] == [DAYS[40]]


def test_one_corrected_bar_is_not_mixed():
    for position in (10, len(DAYS) - 1):
        stored = FRESH.copy()
        stored.iloc[position] *= 1.05
        assert classify(stored, FRESH)[0] == "ok"


def test_ticker_without_fresh_data_is_unchecked():
    assert classify(FRESH, pd.Series(np.nan, index=DAYS))[0] == "unchecked"
