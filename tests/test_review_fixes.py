from __future__ import annotations

import numpy as np
import pandas as pd
import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from quantlab.bot.config import BotConfig
from quantlab.bot.core import PairBook, StatArbBot
from quantlab.bot.runner import QUOTE_GRACE, missing_quotes
from quantlab.db import repository as repo
from quantlab.db.models import ApiPrice, Base
from quantlab.engine import run_backtest
from quantlab.strategies.pair_portfolio import SelectedPair, _cache_get, _cache_put, pair_zscore
from quantlab.strategies.pairs import pairs_trading

DAYS = pd.bdate_range("2026-01-01", periods=40)


def source(factor, missing=()):
    def fetch(tickers, start, end):
        index = DAYS[(DAYS >= start) & (DAYS < end)]
        frame = pd.DataFrame({t: factor * np.arange(100.0, 100.0 + len(DAYS)) for t in tickers}, index=DAYS)
        frame[[t for t in tickers if t in missing]] = np.nan
        return frame.loc[index]

    return fetch


@pytest.fixture
def session():
    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    with Session(engine) as s:
        yield s


def stored(session, ticker, table=None):
    args = (table,) if table else ()
    return repo.load_prices(session, [ticker], DAYS[0].date(), DAYS[-1].date(), *args)[ticker]


def seed(session):
    repo.get_prices(session, ["A", "B"], str(DAYS[0].date()), str(DAYS[29].date()), fetch=source(1.0))


def test_split_reloads_the_whole_series_and_reports_the_ratio(session):
    seed(session)
    adjustments: dict[str, float] = {}
    repo.refresh_prices(session, ["A", "B"], str(DAYS[25].date()), str(DAYS[35].date()),
                        fetch=source(0.25), adjustments=adjustments)
    assert adjustments == pytest.approx({"A": 0.25, "B": 0.25})
    series = stored(session, "A")
    assert series.iloc[0] == pytest.approx(25.0)
    assert series.pct_change().min() > 0


def test_failed_download_keeps_stored_closes(session):
    seed(session)
    before = stored(session, "B").notna().sum()
    repo.refresh_prices(session, ["A", "B"], str(DAYS[25].date()), str(DAYS[35].date()),
                        fetch=source(1.0, missing=("B",)))
    assert stored(session, "B").notna().sum() == before


def test_public_table_does_not_touch_bot_prices(session):
    seed(session)
    repo.get_prices(session, ["A"], str(DAYS[0].date()), str(DAYS[35].date()), fetch=source(0.5), table=ApiPrice)
    assert stored(session, "A").iloc[0] == pytest.approx(100.0)
    assert stored(session, "A", ApiPrice).iloc[0] == pytest.approx(50.0)


def test_rescale_keeps_value_and_z_score():
    bot = StatArbBot(BotConfig(groups={"A": "g", "B": "g"}))
    pair = SelectedPair(a="A", b="B", group="g", pvalue=0.01, half_life=10, beta=1.5, alpha=0.2, mean=0.0, std=0.1)
    bot.pairs = [pair]
    bot.books = {"A/B": PairBook(pos=1, shares_a=10, shares_b=-5, entry_price_a=100.0, entry_price_b=50.0)}
    bot.broker.positions = {"A": 10.0, "B": -5.0}
    z = pair_zscore(pair, 120.0, 60.0)
    bot.rescale({"A": 0.25})
    assert bot.broker.positions == {"A": 40.0, "B": -5.0}
    assert bot.books["A/B"].entry_price_a == 25.0
    assert pair_zscore(bot.pairs[0], 30.0, 60.0) == pytest.approx(z)


def test_missing_quote_waits_then_counts_as_delisted():
    bot = StatArbBot(BotConfig(groups={}))
    bot.broker.positions = {"A": 1.0}
    prices = pd.DataFrame(100.0, index=DAYS[:20], columns=["A", "B"])
    prices.iloc[10:, 0] = np.nan
    assert missing_quotes(bot, prices.iloc[:11], DAYS[10]) == ["A"]
    assert missing_quotes(bot, prices.iloc[:11 + QUOTE_GRACE], DAYS[10]) == []
    assert missing_quotes(bot, prices, DAYS[19]) == []


def test_delisting_on_timezone_aware_prices():
    index = DAYS[:20].tz_localize("UTC")
    prices = pd.DataFrame(100.0, index=index, columns=["A", "B"])
    prices.iloc[5:, 1] = np.nan
    weights = pd.DataFrame(0.5, index=index, columns=["A", "B"])
    assert len(run_backtest(prices, weights, delisting="last_price").delistings) == 1


def test_unknown_pair_asset_is_a_value_error():
    prices = pd.DataFrame(100.0, index=DAYS, columns=["A", "B"])
    with pytest.raises(ValueError, match="unknown asset"):
        pairs_trading(prices, asset_a="ZZZ")


def test_cache_entry_from_other_data_is_not_reused():
    cache: dict = {}
    frame = pd.DataFrame({"x": [1]})
    _cache_put(cache, ("k",), "first", frame)
    assert _cache_get(cache, ("k",), "first") is frame
    assert _cache_get(cache, ("k",), "second") is None
    cache[("preloaded",)] = frame
    assert _cache_get(cache, ("preloaded",), "anything") is frame


def test_old_seam_reloads_history_without_rescaling_the_book(session):
    seed(session)
    mixed = source(1.0)(["A"], str(DAYS[0].date()), str(DAYS[29].date()))
    mixed.iloc[:27] *= 1.01
    repo.save_prices(session, mixed)
    adjustments: dict[str, float] = {}
    repo.refresh_prices(session, ["A"], str(DAYS[25].date()), str(DAYS[29].date()),
                        fetch=source(1.0), adjustments=adjustments)
    assert adjustments == {}
    assert stored(session, "A").iloc[0] == pytest.approx(100.0)
