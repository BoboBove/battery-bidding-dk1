### 3a big-M on the acceptance binaries

Derived from the scenario price range, per day and hour, in `battery_models.solve_bidding`:

```
lam_min, lam_max = scen.min(axis=0), scen.max(axis=0)
M = lam_max - lam_min + DELTA        # DELTA = 1.0 DKK/MWh, from config.py
```

The same `M[t]` is used in all four acceptance constraints of hour t (purchase and sale, both
directions). The bid prices are bounded to `[lam_min - DELTA, lam_max + DELTA]`, which is what makes
this M valid. The quantity linearization `y = u * q` uses `P_BAR = 1.0` MW as its big-M (fixed).

Actual values over the 363 test days x 24 hours (DKK/MWh):

| season | mean | min | 25% | median | 75% | 95% | max |
|---|---|---|---|---|---|---|---|
| all | 1,268 | 400 | 933 | 1,166 | 1,441 | 2,200 | 4,149 |
| Nov-Feb | 1,267 | 400 | 926 | 1,161 | 1,439 | 2,197 | 4,149 |
| Mar-Oct | 1,269 | 422 | 938 | 1,168 | 1,442 | 2,205 | 4,149 |

The values are dominated by the library's extreme days: one drawn outlier residual sets the range
for that hour. The risk-neutral days by solver outcome:

| risk-neutral MILP | days | mean big-M | mean abs scenario price | mean RP (objective) | mean distinct scenarios |
|---|---|---|---|---|---|
| optimal | 291 | 1,268.9 | 605.7 | 1,281.8 | 92.7 |
| time limit | 72 | 1,265.9 | 604.8 | 540.2 | 92.6 |

Model size per day: 12,096 variables, of which
4,800 binaries, and 26,548-27,220
constraints (the count varies with the number of tied scenario prices).
