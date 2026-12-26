# Research: do cointegrated S&P 500 pairs still pay after multiple-testing correction and costs? (2010-2025)

Data 2010-01-01 to 2025-12-31; trading 2013-01-04 to 2025-12-31 (the first 3 years are the first formation window). Point-in-time S&P 500, pairs inside one GICS sub-industry, re-selected every 63 trading days from the previous 756 days. Settings are the paper bot's own; costs 10 bps per unit traded. Four variants, fixed in advance.

| variant | Sharpe gross | Sharpe net | net Sharpe 95% interval | CAGR | max drawdown | beta to SPY | turnover/yr |
|:--|--:|--:|:--|--:|--:|--:|--:|
| raw | 0.23 | 0.04 | -0.43 to 0.51 | 0.1% | -7.8% | 0.04 | 4.91 |
| raw_monitor | 0.14 | -0.08 | -0.57 to 0.42 | -0.1% | -6.1% | 0.02 | 3.85 |
| bh | 0.23 | 0.16 | -0.20 to 0.48 | 0.1% | -0.9% | -0.00 | 0.34 |
| bh_monitor | 0.05 | -0.03 | -0.45 to 0.34 | -0.0% | -0.9% | -0.00 | 0.26 |
| SPY buy & hold | - | 0.89 | - | 14.6% | -33.7% | 1.00 | - |

## Pairs per quarter, before and after correction

- Tested: 817.3 pairs per quarter. By luck alone p < 0.05 lets through about 40.9.
- Passing raw p < 0.05: 77.9. After Benjamini-Hochberg: 1.3. After Bonferroni: 0.6.
- Pairs actually traded per quarter: 20.0 raw, 1.2 corrected (26 of 52 quarters had no corrected pair at all).
- Of the pairs the raw rule trades, 94.1% would not survive the correction.

## Verdict (rule fixed in advance, variant `bh_monitor`): `no_evidence`

## Limits

- Sectors come from today's GICS table, so index members that were later removed cannot be grouped. On average 74.7% of the index members at each re-selection were tradable (worst quarter 58.8%); the rest is residual survivorship bias.
- Pairs share stocks, so the tests are not independent and false positives arrive in clusters.
- Fills at the close, a flat cost, no borrow fee and no market impact: real results would be lower.
- One sample path of 13 years; the Sharpe interval says how much of it could be noise.
