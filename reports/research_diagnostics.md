# Research, which pairs work and when (exploratory)

Common window 2013-01-04 to 2025-12-31. Looks taken: 12 variants, 2 all-pairs ledgers, 4 criteria x 3 outcomes, 2 regressions, 3 volatility fits, 2 sub-industry rankings.

| variant | net Sharpe (95%) | pairs | capital in use | never came back (of all pair-periods) |
|:--|:--|--:|--:|--:|
| eg_raw | +0.04 (-0.43 to +0.51) | 20 | 33% | 49% |
| eg_raw_monitor | -0.08 (-0.57 to +0.42) | 20 | 25% | 39% |
| eg_bh | +0.16 (-0.20 to +0.48) | 1 | 2% | 51% |
| d_same | +0.11 (-0.33 to +0.59) | 20 | 39% | 51% |
| d_gatev | +0.17 (-0.41 to +0.66) | 20 | 57% | 51% |
| d_all | +0.21 (-0.31 to +0.69) | 20 | 61% | 47% |
| eg_cross | -0.17 (-0.71 to +0.33) | 20 | 36% | 51% |
| eg_cross_monitor | -0.10 (-0.63 to +0.39) | 20 | 27% | 41% |
| eg_top50 | +0.06 (-0.40 to +0.54) | 47 | 29% | 47% |
| eg_top100 | +0.04 (-0.39 to +0.49) | 60 | 18% | 46% |
| d_top50 | -0.02 (-0.60 to +0.46) | 50 | 57% | 54% |
| d_top100 | -0.04 (-0.58 to +0.41) | 100 | 55% | 57% |

## Engle-Granger (756/63): does the ranking separate good pairs from bad? (42453 pair-periods)

| rank in period | pairs | traded | converged, of traded | mean return |
|:--|--:|--:|--:|--:|
| 1-20 | 1040 | 57% | 16% | +0.18% |
| 21-50 | 1560 | 53% | 14% | +0.14% |
| 51-100 | 2600 | 51% | 11% | +0.15% |
| 101-200 | 5200 | 46% | 9% | +0.01% |
| 201-500 | 15600 | 43% | 6% | +0.09% |
| 501+ | 16453 | 53% | 3% | +0.21% |

## Distance (252/126): does the ranking separate good pairs from bad? (21532 pair-periods)

| rank in period | pairs | traded | converged, of traded | mean return |
|:--|--:|--:|--:|--:|
| 1-20 | 520 | 92% | 43% | +0.44% |
| 21-50 | 780 | 91% | 35% | -0.05% |
| 51-100 | 1300 | 87% | 33% | +0.09% |
| 101-200 | 2600 | 87% | 27% | +0.32% |
| 201-500 | 7800 | 86% | 18% | +0.15% |
| 501+ | 8532 | 89% | 11% | -0.03% |

## Limits

- Exploratory: many questions on one data set. Treat single numbers as hypotheses.
- All-pairs ledgers trade every candidate on its own capital; they describe the criteria, not a portfolio.
- Returns are gross of costs unless called net Sharpe.
- The Do & Faff and Hogan et al. papers were not accessible, so the mix/rate split is a plain two-way decomposition and no statistical-arbitrage test is reported.
