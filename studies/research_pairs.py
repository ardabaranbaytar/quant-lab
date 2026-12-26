"""What did each pair do? A diagnostic on top of the Research page: every pair of every period is sorted
into four groups (no trade / traded but never converged / one round trip / several) and the mix, the
length of a round trip and the next-day correction are followed over time.

EXPLORATORY, like studies.research_extended: three variants of the same data, none declared in advance.
Same data, universe, costs and rules as that study (it reuses its code), on the same common window:

* ``eg_raw_monitor``  cointegration with the live bot's own settings (break monitor on)
* ``eg_raw``          the same without the break monitor
* ``d_gatev``         Gatev's distance method with his windows (252 days of formation, 126 of trading)

``pnl`` in the ledger is gross of costs and ignores drift between rebalances; the output reports it next
to the engine's own gross return so the two can be compared.

Usage:  python -m studies.research_pairs
Writes: reports/research_pairs.json (read by the API and the Research page), reports/research_pairs.md
"""

from __future__ import annotations

import json
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from quantlab.research.pair_groups import GROUPS, summarise
from studies.research import PARAMS
from studies.research_extended import VARIANTS, Data, jsonable, log, run_spec

OUT = Path("reports")
IDS = ("eg_raw_monitor", "eg_raw", "d_gatev")


def variant_block(data: Data, cache: dict, spec: dict[str, Any]) -> dict[str, Any]:
    res, bt = run_spec(data, cache, spec, ledger=True)
    ledger = res.ledger[res.ledger["period_start"] >= data.common_start]
    # the ledger is a sum of pair returns on 1/top_k of capital each; the engine compounds the whole book
    ledger_gross = float(ledger["pnl"].sum() / PARAMS["top_k"])
    engine_gross = float(bt.gross_returns.loc[data.common_start :].sum())
    log(f"{spec['id']}: {len(ledger)} pair-periods; gross return {ledger_gross:+.3f} (ledger) vs {engine_gross:+.3f} (engine)")
    return {
        **{k: spec[k] for k in ("id", "method", "formation", "trading", "universe", "monitor")},
        "own_trading_start": str(bt.net_returns.index[0].date()),
        "check": {"ledger_gross": ledger_gross, "engine_gross": engine_gross},
        "summary": summarise(ledger),
    }


def markdown(report: dict[str, Any]) -> str:
    lines = [
        "# Research, what each pair did (exploratory)\n",
        (f"Common window {report['meta']['trading_start']} to {report['meta']['trading_end']}. "
         "Every pair of every period sorted by what it did; gross of costs.\n"),
        ("| variant | pair-periods | no trade | no convergence | one trip | several trips | trip, days | "
         "no-convergence share, points a year (95%) |"),
        "|:--|--:|--:|--:|--:|--:|--:|:--|",
    ]
    for v in report["variants"]:
        s, g = v["summary"], v["summary"]["groups"]
        t = s["trend"]["no_convergence"]
        slope = "n/a" if t is None else f"{t['slope']:+.1f} ({t['ci'][0]:+.1f} to {t['ci'][1]:+.1f})"
        lines.append(f"| {v['id']} | {s['overall']['pairs']:.0f} | " + " | ".join(f"{g[k]['share']:.0%}" for k in GROUPS)
                     + f" | {s['overall']['trip_days']:.1f} | {slope} |")
    lines += ["", "## Limits", "",
              "- Exploratory: three variants of the same data. Treat single numbers as hypotheses.",
              ("- Convergence means the exit rule fired: the spread came back to its formation mean. A trade still open "
               "when the pair is dropped at the next re-selection counts as not converged."),
              "- The pair return ignores costs and drift; compare `check` in the JSON with the engine's own gross return."]
    return "\n".join(lines) + "\n"


def main() -> None:
    data = Data()
    cache: dict = {}
    specs = [next(v for v in VARIANTS if v["id"] == i) for i in IDS]
    report = {
        "meta": {"generated_at": datetime.now(UTC).isoformat(timespec="seconds"), "data_end": str(data.prices.index[-1].date()),
                 "trading_start": str(data.common_start.date()), "trading_end": str(data.prices.index[-1].date())},
        "protocol": {"exploratory": True, "variants": list(IDS), "groups": list(GROUPS), "split": "2020-01-01",
                     "looks": f"{len(IDS)} variants"},
        "variants": [variant_block(data, cache, s) for s in specs],
    }
    OUT.mkdir(exist_ok=True)
    (OUT / "research_pairs.json").write_text(json.dumps(jsonable(report), indent=1), encoding="utf-8")
    (OUT / "research_pairs.md").write_text(markdown(jsonable(report)), encoding="utf-8")
    log("wrote reports/research_pairs.json")


if __name__ == "__main__":
    main()
