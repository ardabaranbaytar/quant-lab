"""Persist bot state and history (MySQL in production, SQLite in tests)."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any

import pandas as pd
from sqlalchemy import select
from sqlalchemy.orm import Session

from quantlab.bot.config import BotConfig
from quantlab.bot.core import StatArbBot, StepReport
from quantlab.db.models import BotEquity, BotEvent, BotState, BotTrade, PaperFill


def load_bot(session: Session, name: str) -> StatArbBot | None:
    row = session.get(BotState, name)
    if row is None:
        return None
    bot = StatArbBot(BotConfig.from_dict(row.config), row.state)
    _restore_entry_prices(session, name, bot)
    return bot


def _restore_entry_prices(session: Session, name: str, bot: StatArbBot) -> None:
    """Trades opened before prices were kept: read them from the recorded fills."""
    for key, book in bot.books.items():
        if not book.pos or book.entry_price_a is not None or book.entry_date is None:
            continue
        a, b = key.split("/")
        rows = session.scalars(select(PaperFill).where(
            PaperFill.bot == name, PaperFill.ticker.in_((a, b)),
            PaperFill.order_date == pd.Timestamp(book.entry_date).date()))
        found = {f.ticker: f for f in rows}
        if a in found and b in found:
            book.entry_fill_date = str(found[a].fill_date)
            book.entry_price_a, book.entry_price_b = found[a].price, found[b].price


def update_config(session: Session, name: str, config: BotConfig) -> None:
    row = session.get(BotState, name)
    assert row is not None
    row.config = config.to_dict()
    session.flush()


def apply_adjustments(session: Session, name: str, ratios: dict[str, float]) -> None:
    """Move the stored book of ``name`` to the new price basis after a split or dividend."""
    bot = load_bot(session, name)
    if bot is None or not ratios:
        return
    bot.rescale(ratios)
    row = session.get(BotState, name)
    assert row is not None
    row.state = bot.state_dict()
    session.flush()


def record_step(session: Session, name: str, bot: StatArbBot, report: StepReport) -> None:
    """Write one step's results and the bot's new state (same transaction)."""
    day = report.date.date()
    session.add(BotEquity(bot=name, date=day, equity=report.equity, cash=report.cash,
                          gross_exposure=report.gross_exposure, open_pairs=report.open_pairs))
    session.add_all(
        PaperFill(bot=name, order_date=pd.Timestamp(f.order_date).date(), fill_date=day,
                  ticker=f.ticker, qty=f.qty, price=f.price, cost=f.cost)
        for f in report.fills
    )
    session.add_all(
        BotEvent(bot=name, date=day, pair=e["pair"], event=e["event"], z=e.get("z"),
                 detail=str(e["detail"])[:255] if e.get("detail") else None)
        for e in report.events
    )
    session.add_all(
        BotTrade(bot=name, **{k: pd.Timestamp(v).date() if k.endswith("_date") else v
                              for k, v in t.items()})
        for t in report.closed_trades
    )
    row = session.get(BotState, name)
    if row is None:
        row = BotState(name=name, config=bot.config.to_dict())
        session.add(row)
    row.state = bot.state_dict()
    row.last_date = day
    # Explicit naive UTC: MySQL NOW() would use the server's local time zone.
    row.updated_at = datetime.now(UTC).replace(tzinfo=None)
    session.flush()


def list_bots(session: Session) -> list[BotState]:
    return list(session.scalars(select(BotState).order_by(BotState.name)))


def equity_curve(session: Session, name: str) -> list[BotEquity]:
    return list(session.scalars(
        select(BotEquity).where(BotEquity.bot == name).order_by(BotEquity.date)
    ))


def fills(session: Session, name: str, limit: int = 200) -> list[PaperFill]:
    return list(session.scalars(
        select(PaperFill).where(PaperFill.bot == name).order_by(PaperFill.id.desc()).limit(limit)
    ))


def events(session: Session, name: str, limit: int = 200) -> list[BotEvent]:
    return list(session.scalars(
        select(BotEvent).where(BotEvent.bot == name).order_by(BotEvent.id.desc()).limit(limit)
    ))


def trades(session: Session, name: str, limit: int = 200) -> list[BotTrade]:
    return list(session.scalars(
        select(BotTrade).where(BotTrade.bot == name).order_by(BotTrade.id.desc()).limit(limit)
    ))


def status(session: Session, name: str) -> dict[str, Any] | None:
    """Current book: cash, positions, pending orders, open pair trades and the
    settings the bot runs with (ticker maps summarised, not dumped)."""
    row = session.get(BotState, name)
    if row is None:
        return None
    s = row.state
    config = {k: v for k, v in row.config.items() if k not in ("groups", "companies")}
    config["universe_size"] = len(row.config.get("groups") or {})
    return {
        "name": name,
        "last_date": row.last_date,
        "updated_at": row.updated_at,
        "cash": s["broker"]["cash"],
        "positions": s["broker"]["positions"],
        "pending_orders": s["broker"]["pending"],
        "days_in_period": s["days_in_period"],
        "pairs": [f"{p['a']}/{p['b']}" for p in s["pairs"]],
        "open_pairs": [{"pair": k, **b} for k, b in s["books"].items() if b["pos"]],
        "config": config,
    }
