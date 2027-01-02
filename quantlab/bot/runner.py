"""Catch the bot up to the latest available close.

Idempotent: days already processed are skipped, so it is safe to schedule
daily or to re-run after a failure.
"""

from __future__ import annotations

import logging
from collections.abc import Callable, Collection

import pandas as pd
from sqlalchemy.orm import Session

from quantlab.bot import store
from quantlab.bot.config import BotConfig
from quantlab.bot.core import StatArbBot, StepReport

log = logging.getLogger(__name__)

Eligible = Callable[[pd.Timestamp], Collection[str]]

QUOTE_GRACE = 5  # sessions a close may be late before the ticker is treated as delisted
MIN_QUOTED = 0.95  # share of yesterday's quoted tickers that must have a close today


def missing_quotes(bot: StatArbBot, prices: pd.DataFrame, date: pd.Timestamp) -> list[str]:
    """Tickers whose close for ``date`` may still arrive; the day must not be processed while any are listed."""
    history = prices.loc[:date]
    if len(prices) - len(history) >= QUOTE_GRACE:
        return []
    today = history.iloc[-1]
    needed = set(bot.broker.positions) | {o.ticker for o in bot.broker.pending}
    needed |= {t for p in bot.pairs for t in (p.a, p.b)}
    recent = history.tail(QUOTE_GRACE + 1)
    late = {t for t in needed if t in history.columns and pd.isna(today[t]) and recent[t].notna().any()}
    if len(history) > 1:
        quoted = today[history.iloc[-2].notna()]
        if len(quoted) and quoted.notna().mean() < MIN_QUOTED:
            late |= set(quoted.index[quoted.isna()])
    return sorted(late)


def run_bot(
    session: Session,
    name: str,
    prices: pd.DataFrame,
    config: BotConfig | None = None,
    start=None,
    until=None,
    eligible: Eligible | None = None,
) -> list[StepReport]:
    """Step bot ``name`` through every unprocessed date in ``prices``.

    A new bot (``config`` required) starts at ``start`` — or at the last
    date in ``prices`` — so it never silently backfills years of history.
    """
    bot = store.load_bot(session, name)
    if bot is None:
        if config is None:
            raise ValueError(f"bot '{name}' does not exist; pass a config to create it")
        bot = StatArbBot(config)
        first = pd.Timestamp(start) if start is not None else prices.index[-1]
        dates = prices.index[prices.index >= first]
    else:
        dates = prices.index[prices.index > bot.last_date]
    if until is not None:
        dates = dates[dates <= pd.Timestamp(until)]

    reports = []
    for d in dates:
        late = missing_quotes(bot, prices, d)
        if late:
            log.warning("%s not processed: no close yet for %d ticker(s), e.g. %s",
                        d.date(), len(late), ", ".join(late[:10]))
            break
        report = bot.step(d, prices.loc[:d], None if eligible is None else eligible(d))
        store.record_step(session, name, bot, report)
        reports.append(report)
    return reports
