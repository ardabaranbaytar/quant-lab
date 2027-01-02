from __future__ import annotations

import numpy as np
import pandas as pd
import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from quantlab.bot import store
from quantlab.db import repository as repo
from quantlab.db.models import Base, BotState
from studies.check_prices import compare, verdicts
from studies.repair_prices import repair

DAYS = pd.bdate_range("2026-01-01", periods=60)
TRUTH = pd.DataFrame({t: np.linspace(100.0, 160.0, len(DAYS)) for t in ("A", "B")}, index=DAYS)


def download(tickers, start, end):
    return TRUTH.loc[start:end, tickers].copy()


@pytest.fixture
def session():
    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    with Session(engine) as s:
        mixed = TRUTH.copy()
        mixed.iloc[:40, 0] *= 1.01
        repo.save_prices(s, mixed)
        yield s


def first_close(session):
    return repo.load_prices(session, ["A"], DAYS[0].date(), DAYS[-1].date()).A.iloc[0]


def test_dry_run_writes_nothing(session):
    replaced, skipped, ratios = repair(session, download, apply=False)
    assert (replaced, skipped, ratios) == (["A"], [], {})
    assert first_close(session) == pytest.approx(101.0)


def test_apply_replaces_the_mixed_series(session):
    repair(session, download, apply=True)
    assert first_close(session) == pytest.approx(100.0)
    assert verdicts(*compare(session, download))["A"][0] == "ok"


def test_incomplete_download_is_skipped(session):
    def short(tickers, start, end):
        return download(tickers, start, end).iloc[20:]

    replaced, skipped, _ = repair(session, short, apply=True)
    assert (replaced, skipped) == ([], ["A"])
    assert first_close(session) == pytest.approx(101.0)


def test_bots_are_rescaled_when_the_newest_close_moves(session, monkeypatch):
    stale = TRUTH[["B"]] * 4.0
    repo.save_prices(session, stale)
    session.add(BotState(name="bot", config={}, state={}))
    session.flush()
    calls = []
    monkeypatch.setattr(store, "apply_adjustments", lambda s, name, ratios: calls.append((name, ratios)))
    repair(session, download, apply=True)
    assert calls == [("bot", pytest.approx({"B": 0.25}))]
