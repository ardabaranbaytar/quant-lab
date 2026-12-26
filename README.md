# quant-lab

[![CI](https://github.com/ardabaranbaytar/quant-lab/actions/workflows/ci.yml/badge.svg)](https://github.com/ardabaranbaytar/quant-lab/actions/workflows/ci.yml)

Portfolio-level backtesting, factor research and a statistical-arbitrage paper-trading bot — one codebase, from research notebook to deployed app.

**Live demo:** [quant.ardabaranbaytar.com](https://quant.ardabaranbaytar.com) (English, Turkish, German) ·
**Author:** [ardabaranbaytar.com](https://ardabaranbaytar.com) ·
**Companion project:** [StochOpt-MDP](https://github.com/ardabaranbaytar/StochOpt-MDP)

**In plain words.** This project tests trading ideas on historical stock prices *honestly*, then runs one
strategy forward every trading day with simulated money as a real out-of-sample test. The main finding is a
negative one, and that is the point: ideas that look great in tutorials stop working once hidden advantages
(such as knowing today's winners in advance) are removed and realistic trading costs are charged.

It consolidates four earlier research repos (multi-strategy framework, momentum, pairs trading, factor
research), which are now archived.

## What's inside

- `quantlab` core: data cache, portfolio-weight backtest engine, metrics
- Strategies: buy & hold, time-series momentum, mean reversion, cross-sectional momentum, pairs trading
- Research: rank IC, quantile spreads, pair scanning (cointegration, half-life)
- Walk-forward / out-of-sample validation
- MySQL storage + FastAPI
- React dashboard (backtest, run history & comparison, pair scanner), in English, Turkish and German
- Ticker picker: search by company name or symbol (S&P 500 list in `quantlab/securities.csv`, refresh with `python -m quantlab.securities`; other names from Yahoo)
- Point-in-time S&P 500 universe + delisting-aware engine
- Break lab: synthetic pairs with known breaks + 7-detector break monitor
- Real-world break case studies ([report](reports/case_studies.md))
- Multi-pair portfolio with quarterly re-selection ([report](reports/pair_portfolio.md))
- ML entry filter, purged walk-forward + placebo ([report](reports/ml_filter.md))
- Avellaneda-Lee residual stat-arb, ETF pairs, turnover tuning with a locked hold-out ([report](reports/al_tuning.md))
- Stat-arb paper-trading bot: paper broker, daily loop, SQL persistence, CLI, read-only API ([design](docs/paper_bot.md))
- Bot dashboard page: equity curve, open book, fills, BreakMonitor events
- Research page: one fixed, reproducible 2013–2025 walk-forward study with multiple-testing correction ([report](reports/research.md))
- Research page, second look: Gatev's distance method next to cointegration, random-pair bootstrap, parameter grid, cost / borrow / capital views, long vs short, Fama-French + momentum + reversal alpha, by-year and crisis windows ([report](reports/research_extended.md); exploratory, every look counted)
- Research page, what each pair did: a per-pair ledger sorts every pair of every period into never traded / never came back / one round trip / several, and follows the mix and the round-trip length over time ([report](reports/research_pairs.md); exploratory)
- Research page, which pairs work and when: every candidate pair traded on its own to test the ranking criteria (p-value, distance, zero crossings, half-life), a zero-crossing selection A/B, 20 / 50 / 100 pairs, normal against crisis months, what changes the return per pair in a crisis, sector volatility and sub-industries ([report](reports/research_diagnostics.md); exploratory)
- Research page, checks: 33 more full backtests that vary one thing at a time: the order of the selection tests, which stock is regressed on which, the test input, negative hedge ratios, equal-dollar legs, stop-loss against the break monitor, the entry threshold and a minimum spread volatility; plus risk beyond Sharpe (Sortino, Omega, Calmar, skew, Jarque-Bera), a rolling 5-year Sharpe, trade-level outcomes, interest on idle capital and crisis days defined from the market ([report](reports/research_checks.md); exploratory)
- Research page, longer history: the same rules on the longest free price history (1962 to today, 931 stocks, stored in the database tables `price_history` and `volume_history`), era by era, with every rule on four shifted re-selection calendars and a reproduction check against the earlier studies ([report](reports/research_history.md); exploratory, an upper bound)
- CI (GitHub Actions: ruff, bandit, mypy, pytest, web lint + build); the daily bot runs on a systemd timer on the live server (an Actions cron and Windows Task Scheduler work too — [deploy/](deploy/))

## Design

Every strategy is a function `prices -> target weights` (dates × tickers). The
engine trades to those weights at each close, earns the **next** day's return,
lets holdings drift between rebalances and charges costs on actual turnover.
Long, short and multi-asset portfolios all go through the same code path.

```python
from quantlab.data import load_prices
from quantlab.engine import run_backtest
from quantlab.metrics import performance_summary
from quantlab.strategies import pairs_trading

prices = load_prices(["V", "MA"], "2015-01-01", "2024-12-31")
result = run_backtest(prices, pairs_trading(prices, "V", "MA"), cost_rate=0.001)
print(performance_summary(result.net_returns, turnover=result.turnover))
```

## Notable findings

**Do cointegrated same-industry pairs still earn money after multiple-testing correction and costs? ([report](reports/research.md), live on the Research page).**
Fixed protocol, written before the run: point-in-time S&P 500, data 2010–2025 (trading from 2013, after the
first 756-day formation window), re-selection every quarter from the previous three years, the paper bot's own
settings, four variants (raw p < 0.05 or Benjamini-Hochberg, break monitor off or on). Each quarter about 817
same-industry pairs are tested; p < 0.05 lets 78 through, of which about 41 are expected by luck alone;
Benjamini-Hochberg keeps 1.3, and in 26 of 52 quarters none. 94% of the pairs the uncorrected rule trades
would not survive the correction. Net Sharpe with a 95% block-bootstrap interval: uncorrected 0.04 (−0.43 to
0.51), the live bot's configuration with the break monitor −0.08 (−0.57 to 0.42), corrected with the monitor
−0.03 (−0.45 to 0.34, the main result declared in advance). None can be told apart from zero. The corrected
versions hold about 2% of capital on average, so their Sharpe describes an almost empty book. Residual
survivorship remains: only about 75% of the index members of the time could be traded (sectors come from
today's GICS table).

**A second look: is it the method, the luck, or the costs? ([report](reports/research_extended.md), Research page tabs).**
Exploratory, and counted as such: 10 variants, 600 random-pair runs, a 36-cell parameter grid and 10 factor
regressions on the same data, none declared in advance. Gatev's distance method (squared-distance matching,
dollar-neutral legs, exit when the spread crosses zero) on the same engine, costs and break monitor gives net
Sharpe 0.11 with the bot's 756/63-day windows, 0.17 with Gatev's own 252/126, and 0.21 across all stocks,
against 0.04 for cointegration; every 95% interval still contains zero. The two methods share about 2 of 20
pairs per quarter. Random same-sub-industry pairs on the same rules do about as well: 39% of random draws match
or beat the cointegration selection, 14% the distance selection. Across the grid, cointegration runs from −0.34
to +0.39 (median 0.04; the bot's setting is mid-table) and distance from −0.06 to +0.15. Costs decide it:
break-even is 12 bps for cointegration and 16–17 bps for distance; at 20 bps every 20-pair variant is negative
(the corrected one is +0.08 at 20 bps, but it trades about one pair and holds 2% of capital), and a 1–2%
stock-borrow fee takes the best distance variants to roughly zero or below. Those books are only 25–61%
invested; without the monitor the return on committed capital is 0.1–0.4% a year. The long side earns and the
short side gives most of it back. After Fama-French five factors plus momentum and short-term reversal the
alpha is +0.25% a year for distance (t = 0.5) and −0.5% for cointegration (t = −0.9); a significant reversal
loading (t 2.5–4.3 in those three) shows part of the return is the known short-term-reversal effect. There is
no decay over time (20-pair variants without the monitor: 2013–2019 Sharpe about −0.3, 2020–2025 +0.2 to +0.6;
the annual return changes by +0.0 to +0.1 points a year, every 95% range containing zero, from 156 monthly
returns with AR(1) errors),
but the whole positive total sits in 2020: leave that year out and the yearly returns add up to −0.1% to −5.5%
for the variants without the break monitor. In the COVID
crash the top-20 and 101st–120th-ranked baskets moved together (correlation 0.57–0.71 versus 0.18 in calm
periods). The bot's own backtest band for 63/126/252-day windows is on the Live tab; the live bot is too young
to judge. Not covered: delisted names mostly have no free price data, so no held pair ever hit a delisting
and that risk is untested; the 10 bps cost and the borrow fees are assumptions, not measurements.

**What does a pair actually do in its quarter? ([report](reports/research_pairs.md), "What the pairs did" tab).**
A per-pair ledger (the same trades, with the weights unchanged; its gross return is within 0.1 points of the engine's) sorts each pair-period into four groups. With the bot's setting, 54% of pair-periods never open a
trade and only 7% complete a round trip; of the pairs that do trade, 85% never come back to their mean before
they are dropped at the next re-selection (94% of those were simply still open when the quarter ended, the rest
closed by the break monitor), and they lose 0.9% each, gross, while one round trip earns +5.6% and several
+14%. Gatev's distance method trades far more pairs (91%) and 56% of those never come back (−2.0% each; one
trip +2.8%). The mix does not change over the years: the never-came-back share is 39% before and after 2020
for the bot, 48% and 50% for cointegration without the monitor, 54% and 48% for distance, with trends of
−0.0, +0.5 and −0.9 points a year whose 95% ranges all contain zero (a regression with AR(1) errors: on simulated
noise it finds a trend that is not there 5–8% of the time at 52 points, where plain OLS or Newey-West do so
10–25% of the time under serial correlation). A round trip takes about 23 days
(38 for distance) with no measurable trend. The day after a trade opens the spread moves back in 51–55% of
cases, about a coin flip. The share-class filter was checked on the real data: GOOGL/GOOG, FOXA/FOX and
NWSA/NWS were removed from 100 of 42,598 same-group pair-quarters by the issuer name, the return-correlation
backstop caught none beyond that, and the most correlated selected pair (CFG/KEY) sits at 0.95.

**Which pairs work, and when? ([report](reports/research_diagnostics.md), "Which pairs work" and "Crises and sectors" tabs).**
Exploratory again (12 versions, two runs that trade every candidate pair on its own, 4 criteria x 3 outcomes,
2 regressions, 3 volatility fits). The ranking separates pairs that come back from pairs that do not, but not
winners from losers: of the cointegration pairs that traded, the 20 best by p-value come back 16% of the time and
those ranked 501+ 3% (distance: 43% against 11%), yet the mean gross return per pair is +0.18% against +0.21%,
and no criterion predicts the return (all |t| < 2). Zero crossings in the formation window do predict coming
back (t 14.7 cointegration, 20.8 distance), as do half-life and spread volatility. In cointegration crossings
and half-life are one measure (rank correlation −0.70, and crossings add nothing once the half-life is in,
t 1.3); in the distance method they complement each other (t 6.4). Ranking by crossings instead of p-value gives
a net Sharpe of −0.17 (−0.71 to 0.33) against 0.04. A wider book does not help: 50 and 100 pairs give 0.06
and 0.04 for cointegration (the p < 0.05 gate leaves about 47 and 60 pairs) and −0.02 and −0.04 for distance
against 0.17 for the top 20. Crisis months: in the COVID months (Feb–Jun 2020) the cointegration book without the break monitor
made +0.8% a month (Sharpe 2.8, 20% losing months; with the monitor +0.6%) while the S&P made −0.2%; in 2022 it
lost 0.16% a month with 83% losing months (distance about flat, S&P −1.5%); outside the crises its mean month
is −0.01%. The
extra return per pair in a crisis comes mostly from more pairs finishing round trips (mix +0.65 points, within-outcome
return −0.32 for cointegration; mix +0.46, within-outcome +0.28 for distance on Gatev's windows), and the same
holds for the years from 2020. There is no inverted U against sector volatility: the
more volatile the sector, the better the return per pair (+0.75% in the top fifth against −0.24% in the bottom
fifth for cointegration); three of the twelve versions did flag one (|t| from 2.0 to 3.0, the strongest on a book of about one pair a
quarter), none of the all-pairs sets does, and with twelve looks that is not surprising.
No sub-industry loses less than shuffled labels would (cointegration: the best one is beaten by chance 82% of
the time); in the distance method semiconductors, aerospace and pharmaceuticals lose 3 to 4% when a pair does
not come back. Not done: the statistical-arbitrage test of Hogan et al. and the exact decomposition of Do &
Faff, because neither paper was accessible (the split above is a plain mix-against-rate one), and the
Fama-French 48 comparison, which needs a SIC code per stock that the data does not have.

**Do the method, the position rule or the thresholds change the answer? ([report](reports/research_checks.md), "Risk", "Trades" and "Rules and thresholds" tabs).**
Exploratory again (33 full backtests, every one listed, one change at a time). None of them turns the result into a profit:
every 95% interval for the net Sharpe contains 0 (the values run from −0.51 for a stop at 3 standard deviations to +0.22), and at
29 bp per unit traded (commission plus market impact) all are negative but the luck-corrected cointegration book (+0.01, about one
pair a quarter). Costs eat 83% of the cointegration return before costs and 59–69% of the distance returns; break-even is 12–17 bp.
The 39–67% of the capital that is idle earns +0.6 to +1.1 points a year at the risk-free rate (1.7% on average), which lifts the
return to 1.0–1.2% a year: still 0.5–0.7 points under what the same money earns in treasury bills.
*Shape of the returns.* Positive skew (daily 1.9 for the bot's rule, 2.8–3.4 for distance; monthly 0.4–1.2) and very fat tails
(excess kurtosis 70–200); never normal (Jarque-Bera p < 0.001). Sortino 0.06–0.34, Omega 1.01–1.07, Calmar 0.01–0.07, against 1.26,
1.19 and 0.43 for the S&P 500. The worst fall is −7% to −8% for every rule, so cointegration is not deeper than distance; it is a
slide from 2013–16 to the March 2020 low (recovered within 2–6 months), and the Multi-Utilities pairs, the ones with PCG, lose the
most. The rolling 5-year Sharpe stays between −0.7 and +0.8 and ends 2025 at −0.2 for cointegration and about 0.2 for distance.
*Trades.* Only 16% of the cointegration trades come back to the mean before their period ends (distance: 9% on the bot's windows,
40–46% on Gatev's six-month periods); the others are closed at the next re-selection, on average at −1% of the pair's capital. A trade
that does come back makes money after costs in every case (+5.6% in 24 days for the bot's rule). Trades a year do not fall over 2013–2025: 49 for the bot's rule,
change +0.4 a year (95%: −1.0 to +1.9), with a peak of 81 in 2020. Entering at |z| > 1.5 gives 71 a year and more gross profit (0.79% a
year against 0.59%), but the costs take it back: net Sharpe 0.03 against 0.04 (distance 0.22 against 0.17).
*Market and factors.* Beta to the S&P 500 is 0.00–0.04 (Fama-French market +0.031, t 2.2, for the bot's rule); momentum is negative
(−0.013, t −2.0; −0.021, t −5.3 for distance on Gatev's windows), short-term reversal positive (+0.03 to +0.05, t 2.1–4.3), alpha not
different from 0 (−0.5% a year, t −0.9). Adding the Pástor-Stambaugh traded liquidity factor in a monthly regression (Fama-French five + momentum + liquidity, 156 months, data from the authors' Wharton page) changes nothing: the liquidity loading is 0 for every rule (|t| ≤ 1.1), alpha stays insignificant (|t| ≤ 1.6, +0.1% to +0.9% a year) and momentum stays negative (−0.05, t −2.9 for the bot's rule; −0.02 to −0.07, t −2.3 to −4.8 for distance).
*Crises.* In the COVID days (19 Feb – 30 Jun 2020) the bot's rule made +10% a year (Sharpe 1.19) with 98 trades a year against 47 and
+2.9% per trade against +0.08%, because 44% of its trades came back against 14%; in 2022 it lost 1.9% (distance about flat). With the
market's own definitions (S&P 500 at least 10% under its peak; top-decile volatility) the rules earn +1.0 to +2.3% and −0.5 to +4.3% a year.
*Rules.* Testing the 100 closest pairs by distance for cointegration gives −0.24 (−0.71 to +0.22) against 0.04 and picks 5.8 of the same 20
pairs; ranking by the shortest half-life gives 0.05 (13.7 of 20 shared). Regressing the other stock (0.00), taking the smaller p-value (0.02)
or testing the cumulative-return index (−0.04) changes the verdict for 3–7% of the pairs tested (rank correlation of the p-values 0.53,
0.80 and 0.97) and 4–7 of the 20 chosen pairs, but not the result. 5% of the chosen pairs have a negative hedge ratio (at least one in
40% of the quarters); leaving them out gives 0.12, equal dollars in both legs 0.08, both within the noise. A stop-loss is worse than the
break monitor, which is worse than nothing: −0.21 and −0.11 at 3 and 4 standard deviations (distance −0.51 and −0.27), against −0.08 with
the monitor and 0.04 with neither (distance 0.05 and 0.17). A floor on the spread's volatility does not help reliably: 3%, 4.5% and 6% give
−0.06, 0.12 and 0.10 for cointegration, and 2%, 2.5% and 3% give 0.22, 0.14 and −0.14 for distance. Not tested: a 2010 start (the
three-year formation window puts the first trade in 2013).

**How far back can free data go? ([report](reports/research_history.md), "Longer history" tab).**
Yahoo has prices from 2 January 1962 for the stocks that still trade, so the earlier rules were run on 931 stocks over 1962–2026
(`python -m studies.history_data` stores prices and volume in the tables `price_history` and `volume_history`, apart from the bot's `prices`;
`python -m studies.research_history` runs the rules). Index members that were only renamed (Praxair → Linde, Anthem → Elevance and others; 27 were recovered, 21 of them have a sub-industry and so enter the study) have
no prices under their old symbol on Yahoo; their history is copied from the new symbol, but only when the new symbol's history starts within 30
days of the old one joining the index (`quantlab/research/ticker_changes.py`). That lifted the average share of members with prices by 2 to 3
points. Former members that were bought out or merged and that Yahoo dropped are fetched from Tiingo's free plan (`python -m studies.tiingo_history`; 50 requests an hour, `TIINGO_API_KEY` in `.env`, which is read from the environment and sent only in the request header): 145 stocks were recovered, 18 had no prices, and 7 were rejected because the symbol now belongs to another company (Tiingo answers by symbol with the newest company, so a history with fewer than 120 priced days inside the membership is dropped). Six days that only Tiingo has (1970–1977) are left out, because the re-selection calendar is counted in rows from the first day and one extra row moves every later date. Bankrupt companies (Enron, Lehman, WorldCom) are not available from Yahoo or Tiingo, and since 2009 only 4 of the 317 index exits with a known reason were bankruptcies (Wikipedia's table of index changes: PG&E, SVB, Signature, First Republic; most exits are acquisitions or demotions after a fall in market value). The recovered stocks have no sub-industry, so only the "all stocks" distance rule can use them: the four sub-industry rules gave exactly the same numbers as before, and the "all stocks" rule moved by between −0.20 and +0.16 in Sharpe (more stocks: 304 instead of 269 eligible on average in 1980–1995, 480 instead of 436 in 2013–2025), which is inside the timing noise. It is an **upper bound, not an estimate**: Yahoo and Tiingo together still lack the prices of most bankrupt stocks, so of the S&P 500 members on the
first trading day of the year only 48% have prices in 1996, 58% in 2000, 67% in 2005, 85% in 2010, 91% in 2015, 97% in 2020 and 100% in 2025; the
membership list starts in 1996, so before that the panel is firms that later joined the index (a look-ahead); only 27 stocks have a price in
1962 and 211 in 1980; a symbol later taken by another company can carry that company's prices. Net Sharpe after 10 bp, blend of four
re-selection calendars (cointegration / distance on the bot's windows / distance on Gatev's windows / distance over all stocks):
before 1980 +0.7 / +0.3 / +0.4 / +0.6 (few stocks, 7 to 14 pairs held), 1980–1995 +1.5 / +0.9 / +2.0 / +1.8 (about +3% to +3.6% a year on committed
capital), 1996–2002 +1.2 / +0.6 / +1.0 / +0.9, 2003–2012 +0.2 / +0.9 / +0.4 / +0.6, 2013–2025 0.00 / +0.11 / +0.01 / −0.09. The profit of
this family of strategies falls era after era and is gone in the last one, the same shape the literature reports, but with a bias that
flatters every number here, so the size of the early profits should not be trusted.
*Timing noise.* A rule re-selects its pairs on a fixed calendar counted from the first day of the data. Moving that calendar by a few days
moves the 2013–2025 Sharpe of the "all stocks" distance rule from +0.21 to −0.31, and of the others by 0.1 to 0.3 (the four calendars of each
rule are reported as a range). The same code with the earlier studies' tickers and start reproduces their numbers exactly (+0.039, +0.110,
+0.171, +0.211), so those numbers were one draw of this noise: on four calendars the 2013–2025 blends are 0.00, +0.11, +0.01 and −0.09 (they were −0.04, +0.06, +0.06 and −0.09 before the renamed
members were added: 21 more stocks moved a Sharpe by up to 0.05, which is the same noise). It
reinforces the earlier reading (no rule can be told from zero, and distance is no better than cointegration), and it means differences
between rules smaller than about 0.2 in a Sharpe ratio should not be read as differences. (The blend can lie above all four single calendars,
because four staggered portfolios diversify each other.)
*Costs.* The bot assumes 10 bp per unit traded; older markets cost more (prices in fractions, higher commissions, wider spreads). At 30 bp the
1980–1995 Sharpe is +1.0 / +0.4 / +1.4 / +1.0 and at 50 bp +0.5 / −0.1 / +0.7 / +0.2; 1996–2002 is +0.8 / +0.3 / +0.5 / +0.3 at 30 bp and
+0.3 / −0.1 / 0.0 / −0.3 at 50 bp; in 2013–2025 the cost that eats the whole return is only 8 to 14 bp, so every rule is negative at 30 bp (−0.5 to −0.9).
*Thin trading.* Leaving out stocks that did not trade on more than 10% of the days of their formation window removes at most 8 stocks from the
average and moves a Sharpe by at most 0.22, inside the timing noise. Yahoo has volume on 97% to 100% of the days with a price, so the 18% of
zero-return days before 1996 are most likely price steps in fractions, not stale quotes (volume points that way; not proven).

**Company statements from the SEC (2009 onwards).** The SEC publishes every 10-K and 10-Q as numbers in quarterly zip files (`python -m studies.sec_fundamentals` downloads 2009q1 to the latest quarter one at a time, reads each in memory and keeps assets, liabilities, equity, cash, debt, revenue and net income; it declares a contact address in the User-Agent through the environment variable `SEC_CONTACT`). `python -m studies.sec_store` ties index tickers to SEC company numbers (today's members through the SEC ticker list, former members by the names in Wikipedia's table of index changes, accepted only when the company filed at least two balance sheets while the ticker was in the index) and stores the tables `company_cik` (775 tickers, with SIC code) and `fundamentals` (1.7 million numbers, each with its filing date so that only what was public on a day can be used). Share of members at the start of the year with a balance sheet already filed: 63% in 2010 (XBRL began with the largest companies in mid-2009), 88% in 2012, 91% in 2015, 96% in 2021, 97% in 2024. There is nothing before 2009, and no study uses these numbers yet.

**Survivorship bias ([full report](reports/survivorship.md)).** The same monthly
momentum strategy (top 20 by 60-day return, 2010–2024):

| Universe | Total return | CAGR | Sharpe |
|---|---:|---:|---:|
| Today's S&P 500 constituents (typical tutorial setup) | 2616% | 25.1% | 1.09 |
| Point-in-time S&P 500 membership | 314% | 10.1% | 0.55 |
| SPY buy & hold | 557% | 13.6% | 0.83 |

45% of the biased version's positions were in stocks *not yet in the index* —
TSLA, SMCI, AXON… bought because we already know they will become large caps.
Even the point-in-time result is an upper bound: 27% of historical members have
no free price data (mostly failed or acquired firms), which is why the engine
supports delisting returns for when a full-history data source is plugged in.

**Detecting pairs that break for good ([full report](reports/break_lab.md)).**
A z-score of −4 is either the best trade of the year or a company dying. The
break monitor combines seven causal detectors (rolling Dickey-Fuller, CUSUM,
z persistence, correlation drop, divergence, idiosyncratic volatility, trend
t-stat), each calibrated to a 1% daily false-flag rate on stable pairs, and
requires three to agree on 8 of 10 days. On 100 synthetic pairs per scenario:

| Scenario | Caught ≤ 6 months | Worst-5% return: naive → with monitor |
|---|---:|---:|
| Company collapse | 82% (median 78 days) | −56.6% → −17.4% |
| Hedge-ratio re-rating | 96% (median 34 days) | −19.9% → −10.9% |
| Stable pair (false alarm) | 8% of paths | mean return 24.9% → 24.6% |
| Temporary 4.5σ shock (missed opportunity) | 31% of paths | mean return 28.3% → 23.7% |

Building it exposed a quieter bug: a 1-year rolling OLS hedge ratio is so noisy
on autocorrelated spreads that stable pairs look broken (spread volatility 4×
the truth). A 3-year window fixes it — and alone turns the V–MA backtest from
−11.0% to +4.0%.

**Honest baseline: classic pairs trading has no edge in large caps anymore
([report](reports/pair_portfolio.md)).** Quarterly re-selection of the 20 best
cointegrated same-sub-industry pairs on the point-in-time S&P 500 (2013–2024)
is market-neutral (beta to SPY ≈ 0.03) but earns a Sharpe of 0.16 *before*
costs and slightly negative after 10 bps — consistent with the literature on
the decay of pairs-trading profits. Its one good year is 2020 (+7.8%), when
dislocations were large. The break monitor cannot fix a strategy without an
edge; that is the next research problem.

**An ML filter that didn't work — and how we know ([report](reports/ml_filter.md)).**
Every entry signal became a training example (21 entry-time features incl. the
break detectors; label = trade profitable after costs). Purged, yearly
walk-forward: a small first dataset (1,334 trades) gave AUC 0.52–0.53 and a
tempting per-trade spread, but a placebo run confirmed no leakage *and* the
3× larger dataset (4,298 trades) collapsed to AUC ≈ 0.49. Yearly AUC also
flipped below 0.5 in 2022–23 as the rate regime changed. Conclusion: with
price-based features, individual pair-trade outcomes are not predictable here.

**Edge search with a locked hold-out ([edge search](reports/edge_search.md), [tuning](reports/al_tuning.md)).**
Avellaneda-Lee (2010) residual stat-arb with the paper's own parameters has a
real *gross* edge in 2013–2018 (Sharpe 1.22) but trades ~180× its capital a
year, so 5 bps per side turns it negative. Turnover controls were tuned on
2013–2018 only (24 variants; best: net Sharpe +0.32, turnover 46×) and the
2019–2024 hold-out was opened once: net Sharpe −0.14, the gross edge having
decayed to 0.15. ETF pairs showed no gross edge at all. With free daily data
on large caps, none of the classic stat-arb approaches survives costs
out-of-sample — the tuned result would have looked like a success without the
hold-out.

**Look-ahead in pairs trading.** The original V–MA pairs backtest estimated its hedge ratio on the full sample
(look-ahead bias) and reported **+86.8%**. With a rolling 252-day hedge ratio
frozen per trade, the same rules return **−11.0%** over 2015–2024. Fixing
this bias is the starting point for the stat-arb bot.

## Paper-trading bot

The multi-pair strategy runs forward one close at a time against a simulated
broker ([design and requirements](docs/paper_bot.md)). Orders decided on a
close fill at the **next** close; pairs are re-selected quarterly from the
point-in-time S&P 500; the break monitor gates entries and forces exits. Bot and
backtest share one decision function, and a parity test replays history
through the bot and requires the backtest's positions exactly. Given the
research above, this is an out-of-sample test, not a profit engine. Its equity
curve, open positions and fills are public on the live dashboard's
[Paper bot page](https://quant.ardabaranbaytar.com/), the dashboard's home page.

```bash
python -m quantlab.bot run --name sp500-pairs     # idempotent; schedule after the US close
python -m quantlab.bot status --name sp500-pairs
```

Scheduling options (all DST-safe, all after the 16:00 New York close) are in
[docs/paper_bot.md](docs/paper_bot.md#scheduling).

## Development

```bash
# backend
python -m venv .venv
.venv/Scripts/pip install -e ".[api,dev]"   # Windows; use .venv/bin on macOS/Linux
cp .env.example .env                         # MySQL credentials (falls back to SQLite)
uvicorn api.main:app --port 8000
# quality gate: lint -> security -> types -> tests
ruff check --fix . && bandit -r . -ll && mypy . && pytest

# frontend (proxies /api to :8000)
cd web && npm install && npm run dev         # http://localhost:5173
```

Deploying to a VPS next to the other apps under ardabaranbaytar.com (Caddy + systemd + MySQL, one script per app): [docs/deploy.md](docs/deploy.md).

The 140+ tests use synthetic data only (no network) and include explicit look-ahead
checks: perturbing future prices must never change past weights.

*Educational and research use only. Not investment advice.*
