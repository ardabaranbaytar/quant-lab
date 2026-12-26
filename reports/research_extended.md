# Research, second look (exploratory)

Common window 2013-01-04 to 2025-12-31. This study asks many more questions of the same data as the first one; nothing here was declared in advance, and the looks it took are counted: 10 variants, 2 depth portfolios, 600 random-pair runs, 36 grid cells, 10 factor regressions.

| variant | method | windows | universe | monitor | Sharpe net | 95% interval | Sharpe gross | breakeven bps | pairs/period | capital in use |
|:--|:--|:--|:--|:--|--:|:--|--:|--:|--:|--:|
| eg_raw | engle_granger | 756/63 | sub_industry | off | +0.04 | -0.43 to +0.51 | +0.23 | 12.1 | 20.0 | 33% |
| eg_raw_monitor | engle_granger | 756/63 | sub_industry | on | -0.08 | -0.57 to +0.42 | +0.14 | 6.4 | 20.0 | 25% |
| eg_bh | engle_granger+BH | 756/63 | sub_industry | off | +0.16 | -0.20 to +0.48 | +0.23 | 30.7 | 1.2 | 2% |
| eg_bh_monitor | engle_granger+BH | 756/63 | sub_industry | on | -0.03 | -0.45 to +0.34 | +0.05 | 6.3 | 1.2 | 2% |
| d_same | distance | 756/63 | sub_industry | off | +0.11 | -0.33 to +0.59 | +0.36 | 14.4 | 20.0 | 39% |
| d_same_monitor | distance | 756/63 | sub_industry | on | +0.13 | -0.33 to +0.61 | +0.44 | 14.3 | 20.0 | 29% |
| d_gatev | distance | 252/126 | sub_industry | off | +0.17 | -0.41 to +0.66 | +0.45 | 16.1 | 20.0 | 57% |
| d_gatev_monitor | distance | 252/126 | sub_industry | on | +0.05 | -0.46 to +0.54 | +0.36 | 11.5 | 20.0 | 44% |
| d_all | distance | 252/126 | all | off | +0.21 | -0.31 to +0.69 | +0.52 | 16.8 | 20.0 | 61% |
| d_all_monitor | distance | 252/126 | all | on | -0.18 | -0.69 to +0.30 | +0.14 | 4.4 | 20.0 | 48% |

## Do the two methods choose the same pairs?

Engle-Granger raw (20.0 pairs/quarter) and distance (20.0) share +2.21 pairs per quarter on average (Jaccard +0.06); 47 of 52 quarters share any.

## Random pairs versus selected pairs (net Sharpe)

| null | compared with | selected | random median | random 5%-95% | share of random draws at least as good |
|:--|:--|--:|--:|:--|--:|
| null_ols | eg_raw | +0.04 | -0.03 | -0.36 to +0.29 | 39% |
| null_distance | d_same | +0.11 | -0.15 | -0.49 to +0.27 | 14% |
| null_gatev | d_gatev | +0.17 | -0.05 | -0.33 to +0.33 | 14% |

## Parameter grid (net Sharpe, every cell reported in the JSON)

Engle-Granger: 27 cells, min -0.34, median +0.04, max +0.39; the bot's default is rank 12.
Distance: 9 cells, min -0.06, median +0.09, max +0.15; default rank 3.

## Limits

- Exploratory: many questions on one data set. Treat single numbers as hypotheses.
- Borrow fees are flat scenarios, not measured. No bid-ask data, so the 10 bps is a convention, not an estimate.
- Delisted names mostly have no free price data, so delisting losses are under-represented.
- Gatev's own design used overlapping portfolios and all stocks from 1962; this is an adaptation (log prices, dollar-neutral legs).
