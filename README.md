# quant-lab

[![CI](https://github.com/ardabaranbaytar/quant-lab/actions/workflows/ci.yml/badge.svg)](https://github.com/ardabaranbaytar/quant-lab/actions/workflows/ci.yml)

Portfolio-level backtesting, factor research and a statistical-arbitrage paper-trading bot — one codebase, from research notebook to deployed app.

**Live demo:** [quant.ardabaranbaytar.com](https://quant.ardabaranbaytar.com) (English, Turkish, German) ·
**Author:** [ardabaranbaytar.com](https://ardabaranbaytar.com) ·
**Companion project:** [StochOpt-MDP](https://github.com/ardabaranbaytar/StochOpt-MDP)

## Summary

This project tests trading ideas on historical stock prices and then runs one of them forward with simulated
money. **The main result is negative:** once hidden advantages are removed and trading costs are charged,
none of the tested ideas shows a reliable edge in recent data. It consolidates four earlier research repos,
which are now archived.

| Question | Answer |
|---|---|
| Do cointegrated same-industry pairs earn money (2013–2025, after costs)? | No. Net Sharpe −0.08 for the bot's settings; the 95% interval contains zero. |
| How much does picking today's winners flatter a momentum backtest? | 2616% total return becomes 314% with point-in-time index membership. |
| What does a look-ahead bug do? | One pairs backtest showed +86.8%; without the bug it is −11.0%. |
| Can an ML filter pick the good trades? | No. AUC ≈ 0.49 on the larger dataset. |

The paper bot has been running since October 2026. It is an out-of-sample test, not a profit engine: a few months
of returns, positive or negative, say nothing about an edge.

Details, confidence intervals and limitations: **[findings](docs/findings.md)** · full reports in [reports/](reports/).

## What's inside

- **Engine:** portfolio-weight backtests (long, short, multi-asset), delisting-aware, point-in-time S&P 500 universe
- **Strategies:** buy & hold, time-series and cross-sectional momentum, mean reversion, pairs trading, residual stat-arb
- **Research:** rank IC, quantile spreads, pair scanning, walk-forward validation, multiple-testing correction
- **Risk:** synthetic break lab and a seven-detector monitor for pairs that break for good
- **Paper bot:** simulated broker, daily loop, SQL persistence, CLI, read-only API ([design](docs/paper_bot.md))
- **App:** FastAPI + MySQL backend and a React dashboard in English, Turkish and German

## Design

Every strategy is a function `prices -> target weights` (dates × tickers). The engine trades to those weights
at each close, earns the **next** day's return, lets holdings drift between rebalances and charges costs on
actual turnover.

```python
from quantlab.data import load_prices
from quantlab.engine import run_backtest
from quantlab.metrics import performance_summary
from quantlab.strategies import pairs_trading

prices = load_prices(["V", "MA"], "2015-01-01", "2024-12-31")
result = run_backtest(prices, pairs_trading(prices, "V", "MA"), cost_rate=0.001)
print(performance_summary(result.net_returns, turnover=result.turnover))
```

## Paper bot

Orders decided on a close fill at the **next** close; pairs are re-selected quarterly from the point-in-time
S&P 500. Bot and backtest share one decision function, and a parity test replays history through the bot and
requires the backtest's positions exactly.

```bash
python -m quantlab.bot run --name sp500-pairs     # idempotent; schedule after the US close
python -m quantlab.bot status --name sp500-pairs
```

Scheduling options are in [docs/paper_bot.md](docs/paper_bot.md#scheduling).

## Development

```bash
# backend
python -m venv .venv
.venv/Scripts/pip install -e ".[api,ml,dev]"   # Windows; use .venv/bin on macOS/Linux
cp .env.example .env                            # MySQL credentials (falls back to SQLite)
uvicorn api.main:app --port 8000
# quality gate: lint -> security -> types -> tests
ruff check --fix . && bandit -r . -ll && mypy . && pytest

# frontend (proxies /api to :8000)
cd web && npm install && npm run dev            # http://localhost:5173
```

Deploying to a VPS (Caddy + systemd + MySQL): [docs/deploy.md](docs/deploy.md).

The 292 tests use synthetic data only (no network) and include explicit look-ahead checks: perturbing future
prices must never change past weights.

*Educational and research use only. Not investment advice.*
