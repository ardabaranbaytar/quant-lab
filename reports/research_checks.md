# Research, checks (exploratory)

Common window 2013-01-04 to 2025-12-31. 33 runs, nothing picked by its return; every run is below.

| run | group | net Sharpe | 95% interval | at 29 bps | trades | converged | profitable after costs (converged) |
|:--|:--|--:|:--|--:|--:|--:|--:|
| eg_raw | base | +0.04 | -0.43 to +0.51 | -0.32 | 634 | 16% | 100% |
| eg_raw_monitor | base | -0.08 | -0.57 to +0.42 | -0.48 | 496 | 16% | 100% |
| eg_bh | base | +0.16 | -0.20 to +0.48 | +0.01 | 45 | 24% | 100% |
| eg_bh_monitor | base | -0.03 | -0.45 to +0.34 | -0.18 | 35 | 20% | 100% |
| d_same | base | +0.11 | -0.33 to +0.59 | -0.36 | 589 | 9% | 100% |
| d_same_monitor | base | +0.13 | -0.33 to +0.61 | -0.45 | 453 | 9% | 100% |
| d_gatev | base | +0.17 | -0.41 to +0.66 | -0.36 | 654 | 40% | 100% |
| d_gatev_monitor | base | +0.05 | -0.46 to +0.54 | -0.55 | 514 | 38% | 100% |
| d_all | base | +0.21 | -0.31 to +0.69 | -0.37 | 785 | 46% | 100% |
| d_all_monitor | base | -0.18 | -0.69 to +0.30 | -0.80 | 627 | 43% | 100% |
| ssd_eg | pipeline | -0.24 | -0.71 to +0.22 | -0.70 | 502 | 15% | 100% |
| eg_hl | pipeline | +0.05 | -0.36 to +0.51 | -0.35 | 693 | 16% | 100% |
| eg_reverse | test | -0.00 | -0.54 to +0.48 | -0.38 | 644 | 15% | 100% |
| eg_minp | test | +0.02 | -0.50 to +0.49 | -0.35 | 636 | 16% | 100% |
| eg_index | test | -0.04 | -0.56 to +0.49 | -0.35 | 610 | 15% | 100% |
| eg_posbeta | beta | +0.12 | -0.37 to +0.60 | -0.28 | 625 | 16% | 100% |
| eg_equal | weights | +0.08 | -0.43 to +0.61 | -0.40 | 634 | 16% | 96% |
| eg_stop3 | stop | -0.21 | -0.73 to +0.33 | -0.92 | 708 | 13% | 100% |
| eg_stop4 | stop | -0.11 | -0.59 to +0.44 | -0.61 | 654 | 15% | 100% |
| d_stop3 | stop | -0.51 | -1.09 to +0.06 | -2.06 | 924 | 22% | 100% |
| d_stop4 | stop | -0.27 | -0.81 to +0.25 | -1.32 | 750 | 32% | 100% |
| eg_entry150 | entry | +0.03 | -0.42 to +0.52 | -0.42 | 923 | 25% | 100% |
| eg_entry175 | entry | +0.08 | -0.38 to +0.55 | -0.34 | 777 | 21% | 100% |
| eg_entry250 | entry | +0.10 | -0.38 to +0.54 | -0.22 | 459 | 10% | 100% |
| d_entry150 | entry | +0.22 | -0.33 to +0.72 | -0.42 | 816 | 48% | 100% |
| d_entry175 | entry | +0.22 | -0.34 to +0.72 | -0.37 | 739 | 44% | 100% |
| d_entry250 | entry | +0.11 | -0.47 to +0.60 | -0.36 | 522 | 31% | 100% |
| eg_minvol30 | minvol | -0.06 | -0.54 to +0.42 | -0.37 | 598 | 14% | 100% |
| eg_minvol45 | minvol | +0.12 | -0.33 to +0.56 | -0.15 | 550 | 12% | 100% |
| eg_minvol60 | minvol | +0.10 | -0.38 to +0.58 | -0.09 | 427 | 10% | 100% |
| d_minvol20 | minvol | +0.22 | -0.29 to +0.69 | -0.28 | 610 | 40% | 100% |
| d_minvol25 | minvol | +0.14 | -0.42 to +0.65 | -0.32 | 584 | 36% | 100% |
| d_minvol30 | minvol | -0.14 | -0.72 to +0.42 | -0.52 | 557 | 32% | 100% |

## Limits

- Exploratory: many questions on one data set. Treat single numbers as hypotheses.
- Trade returns are gross on the pair's own capital; a round trip costs twice the one-way rate.
- 'Converged' is the exit rule firing (the spread back at its formation mean); a trade still open when the period ends is closed at the next re-selection and counts as not converged.
- The drawdown sources are whole trades that overlapped the fall, so they are a guide, not an attribution.
- The market crisis days are classified with hindsight from the whole sample; they describe, they do not trade.
