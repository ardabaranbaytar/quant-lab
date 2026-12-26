# Research, what each pair did (exploratory)

Common window 2013-01-04 to 2025-12-31. Every pair of every period sorted by what it did; gross of costs.

| variant | pair-periods | no trade | no convergence | one trip | several trips | trip, days | no-convergence share, points a year (95%) |
|:--|--:|--:|--:|--:|--:|--:|:--|
| eg_raw_monitor | 1040 | 54% | 39% | 6% | 0% | 23.4 | -0.0 (-1.0 to +0.9) |
| eg_raw | 1040 | 42% | 49% | 9% | 0% | 23.8 | +0.5 (-0.2 to +1.2) |
| d_gatev | 520 | 9% | 51% | 33% | 7% | 38.4 | -0.9 (-2.0 to +0.3) |

## Limits

- Exploratory: three variants of the same data. Treat single numbers as hypotheses.
- Convergence means the exit rule fired: the spread came back to its formation mean. A trade still open when the pair is dropped at the next re-selection counts as not converged.
- The pair return ignores costs and drift; compare `check` in the JSON with the engine's own gross return.
