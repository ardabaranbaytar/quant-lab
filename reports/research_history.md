# Research, the longest free history (exploratory, an upper bound)

Panel 1962-01-02 to 2026-10-30: 931 stocks. No delisted stocks, and no index membership before 1996, so every number flatters the strategy.

| rule | before_1980 | 1980_1995 | 1996_2002 | 2003_2012 | 2013_2025 |
|:--|--:|--:|--:|--:|--:|
| eg_raw | +0.66 (+0.35 to +0.75) | +1.54 (+1.21 to +1.41) | +1.17 (+0.81 to +1.14) | +0.22 (+0.02 to +0.36) | +0.00 (-0.06 to +0.05) |
| d_same | +0.28 (+0.12 to +0.42) | +0.87 (+0.66 to +0.79) | +0.64 (+0.22 to +0.96) | +0.88 (+0.48 to +1.08) | +0.11 (-0.03 to +0.28) |
| d_gatev | +0.40 (+0.24 to +0.48) | +2.02 (+1.49 to +1.54) | +1.04 (+0.55 to +0.99) | +0.44 (+0.26 to +0.41) | +0.01 (-0.11 to +0.15) |
| d_all | +0.64 (+0.31 to +0.63) | +1.76 (+1.02 to +1.37) | +0.91 (+0.38 to +1.05) | +0.59 (+0.32 to +0.66) | -0.09 (-0.18 to +0.09) |
| d_all_wide | +0.67 (+0.24 to +0.77) | +1.85 (+1.10 to +1.44) | +0.89 (+0.10 to +0.98) | +0.41 (+0.12 to +0.55) | +0.06 (-0.12 to +0.18) |

Net Sharpe after 10 bps per unit traded: the blend of four re-selection grids, and in brackets the lowest and highest of the four single grids (the size of the timing noise). The blend can sit above all four, because four staggered portfolios diversify each other. n/a: too little trading.

## Higher costs (Sharpe at 30 and 50 bps per unit traded, and the cost that eats the whole return)

| rule | before_1980 | 1980_1995 | 1996_2002 | 2003_2012 | 2013_2025 |
|:--|--:|--:|--:|--:|--:|
| eg_raw | +0.43 / +0.20, break-even 68 bps | +1.02 / +0.49, break-even 69 bps | +0.75 / +0.34, break-even 67 bps | -0.07 / -0.35, break-even 25 bps | -0.46 / -0.91, break-even 10 bps |
| d_same | +0.12 / -0.05, break-even 44 bps | +0.37 / -0.12, break-even 45 bps | +0.26 / -0.12, break-even 43 bps | +0.57 / +0.26, break-even 67 bps | -0.48 / -1.05, break-even 14 bps |
| d_gatev | +0.15 / -0.09, break-even 43 bps | +1.35 / +0.68, break-even 70 bps | +0.51 / -0.01, break-even 50 bps | -0.11 / -0.66, break-even 26 bps | -0.74 / -1.47, break-even 10 bps |
| d_all | +0.18 / -0.27, break-even 38 bps | +0.96 / +0.17, break-even 54 bps | +0.32 / -0.27, break-even 41 bps | -0.07 / -0.73, break-even 28 bps | -0.93 / -1.76, break-even 8 bps |
| d_all_wide | +0.20 / -0.27, break-even 38 bps | +1.04 / +0.22, break-even 56 bps | +0.25 / -0.38, break-even 38 bps | -0.29 / -0.98, break-even 22 bps | -0.80 / -1.63, break-even 11 bps |

## Quality filter (stocks without a trade on more than 10% of the formation window's days are left out)

It changes the average number of usable stocks by at most 8 and the net Sharpe by at most 0.09 (see the JSON, `eras_filtered`); a change that small is inside the timing noise above.

## Reproduction check (2013-2025)

| rule | earlier study | same tickers and start | full panel, blend | single grids |
|:--|--:|--:|--:|:--|
| eg_raw | +0.04 | +0.04 | +0.00 | -0.06 to +0.05 |
| d_same | +0.11 | +0.11 | +0.11 | -0.03 to +0.28 |
| d_gatev | +0.17 | +0.17 | +0.01 | -0.11 to +0.15 |
| d_all | +0.21 | +0.21 | -0.09 | -0.18 to +0.09 |

## Limits

- Exploratory, and an upper bound: Yahoo lacks most delisted stocks; membership is known only from 1996.
- Before 1996 the panel is firms that later joined the S&P 500, a look-ahead; only 27 stocks have a price in 1962.
- A symbol later taken by another company can carry that company's prices; free data cannot show it.
- Sub-industries are today's classification applied to every year.
