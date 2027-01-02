"""One-time repair of mixed or stale series in the ``prices`` table.

    python -m studies.repair_prices            # dry run: prints the plan, writes nothing
    python -m studies.repair_prices --apply    # rewrites the series and moves the bot books

Back up the database first and run it while the bot is not running. A series is replaced only
when the new download reaches back to its first stored day. Share counts, entry prices and pair
intercepts are rescaled by new / old on the newest stored day, all in one transaction.
"""

from __future__ import annotations

import argparse

import pandas as pd
from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from quantlab.bot import store
from quantlab.data import _download_close
from quantlab.db import repository as repo
from quantlab.db import session_scope
from quantlab.db.models import BotState, Price
from studies.check_prices import Download, compare, verdicts


def repair(session: Session, download: Download, apply: bool) -> tuple[list[str], list[str], dict[str, float]]:
    """``(replaced, skipped, ratios)``; ``ratios`` holds the tickers whose newest close changes basis."""
    stored, fresh = compare(session, download)
    replaced: list[str] = []
    skipped: list[str] = []
    ratios: dict[str, float] = {}
    for ticker, (verdict, _) in verdicts(stored, fresh).items():
        if verdict not in ("mixed", "stale"):
            continue
        old = stored[ticker].dropna()
        new = fresh[ticker].dropna()
        if new.empty or new.index[0] > old.index[0] + pd.Timedelta(days=5) or old.index[-1] not in new.index:
            skipped.append(ticker)
            continue
        replaced.append(ticker)
        ratio = float(new.loc[old.index[-1]] / old.iloc[-1])
        if abs(ratio - 1) > repo.REBASE_TOLERANCE:
            ratios[ticker] = ratio
        if apply:
            session.execute(delete(Price).where(Price.ticker == ticker))
            repo.save_prices(session, new.to_frame(ticker))
    if apply:
        for name in session.scalars(select(BotState.name)).all():
            store.apply_adjustments(session, name, ratios)
    return replaced, skipped, ratios


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(prog="python -m studies.repair_prices", description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--apply", action="store_true", help="write the changes (default: dry run)")
    args = parser.parse_args(argv)
    with session_scope() as session:
        replaced, skipped, ratios = repair(session, _download_close, args.apply)
    print(f"{'replaced' if args.apply else 'would replace'}: {len(replaced)} series")
    if skipped:
        print(f"skipped (download incomplete): {', '.join(skipped)}")
    moved = ", ".join(f"{t} x{r:.4f}" for t, r in sorted(ratios.items()))
    print(f"newest close changes basis for {len(ratios)}: {moved or 'none'}")


if __name__ == "__main__":
    main()
