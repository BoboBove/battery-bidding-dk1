# Diagnostic report: why EV loses against deterministic, and why stochastic equals EV

Test period 2024-10-01 to 2025-09-30, 363 days. Risk-neutral run complete (363 days), CVaR run
complete (121 days). Nothing was re-solved and no existing script, output or result was changed.
Produced by `ml/diagnostics/11_*.py` to `14_*.py`; all outputs are in `ml/output/diagnostics/`.

## Summary

1. The scenario mean is not the point forecast. Scenarios are the point forecast plus whole-day
   residual vectors drawn from one fixed library of 636 days (2023-01-01 to 2024-09-30), and the
   residuals are not de-meaned: the library's mean residual runs from -70 DKK/MWh at hour 14 to
   +40 at hour 19 (-22 on average). EV therefore optimizes on "point forecast plus a fixed hourly
   tilt".
2. Over the whole test year that tilt points the right way (correlation 0.74 across hours with the
   realized mean error), but the fit is seasonal. In Mar-Oct the midday tilt matches the realized
   error almost exactly (hours 12-14: about -64 in both), while in Nov-Feb the realized error at those
   hours is positive (+17 to +40) and the tilt is -66 to -73. Overall the scenario mean is slightly
   less accurate than the point forecast (MAE 180.8 vs 177.2).
3. The tilt widens the forecast spread, so EV trades more: 2.08 full cycles per day against 1.77 for
   deterministic (1.94 vs 1.48 in Nov-Feb), with more buying at midday and at night. Those extra and
   re-timed trades lose money. 75% of the 11,885 DKK loss falls in Nov-Feb, where EV earns 0.896 of
   deterministic against 0.992 in Mar-Oct, and the 10 worst days alone account for 8,142 DKK.
4. Stochastic equals EV because its bids are EV's bids. On 153 of the 350 equal-profit days the
   submitted bids are literally x^EV. On the other 197 it adds price-dependent bids that never change
   what clears: 367 of the 394 price-dependent bids are purchases accepted in a median of 2% of
   scenarios ("buy only if the price collapses"), and only 3 of them cleared on actual prices.
5. Those tail bids exist because the library has a few extreme days (residuals up to 3,332 DKK/MWh in
   absolute value), which also set the big-M values (median 1,166, maximum 4,149 DKK/MWh).
6. Repair and imbalance settlement are not part of the explanation: the risk-neutral bids were never
   repaired on any of the 363 days and their imbalance result is 0 DKK.
7. The significance of the loss survives the autocorrelation correction: stochastic vs deterministic
   has DM = -2.81, p = 0.005 with a Newey-West variance (lag 5), against -3.37, p = 0.0008 originally.
8. Taken together the numbers suggest the 2.7% is a scenario-centring effect and not an optimization
   effect. With residuals de-meaned so that the scenario mean equals the point forecast, EV becomes
   identical to deterministic by construction, and the open question is only whether the stochastic
   bids then add anything (Part 5, not run).

## Where things live, and where the brief does not match the code

| What | Where | On this PC? |
|---|---|---|
| Point forecast | `02_tune.py`, `03_daily_forecasts.py` -> `daily_forecasts.parquet` | No. Only the test-period forecasts, as `forecast` in `scenarios_test.npz` |
| Residual library | `05_residual_library.py` -> `residual_library.parquet`; start date `LIBRARY_START` in `config.py`, chosen by `04b_select_library_start.py` | No |
| Scenario generation | `06_scenarios.py` with `scenario_tools.py` -> `scenarios_test.npz`; `N_SCENARIOS = 100`, `SEED = 42` in `config.py` | Output only |
| Deterministic and EV | `battery_models.solve_dispatch`, called in `optimization_runs.run_rn_day` on the point forecast and on the scenario mean | Yes |
| Stochastic and CVaR MILPs | `battery_models.solve_bidding`, called in `run_rn_day` and `run_cvar_day`; driver `09_optimize_days.py` | Yes |
| Realized profit | `battery_models.profit` for schedules; `battery_models.realize_stochastic` (clear, feasibility check, repair, imbalance) for bids; totals and tests in `10_summarize.py` | Yes |

Points where the brief differs from how the code works:

- **Deterministic and EV are LPs, not MILPs.** Both are the same linear program on two different
  price vectors. Only the stochastic and CVaR problems are MILPs.
- **Steps 0-8 and the residual library file are not on this PC** (it only has the optimization
  package). The library in Part 1 is reconstructed from the scenarios, which recovers its values
  exactly but not its dates, so the library cannot be split by season. Whether residuals are
  de-meaned is answered from the data, not by reading steps 5-6.
- **Repair and imbalance apply only to the stochastic bids.** Deterministic, EV and perfect foresight
  are feasible schedules bid quantity-only, so "was repair triggered for EV" is not applicable.
- **"Never cleared in any scenario" is the same as "no bid"** in the saved files, because the
  post-processing sets such a bid's quantity to 0.
- **13 differing days:** 2 of them differ by less than 0.0001 DKK (solver rounding), so 11 days
  differ in substance.
- **Mar-Oct** in the test year means October 2024 plus March to September 2025.
- **Step 10 only runs two of the four DM comparisons** (S vs D and S vs EV). The other two "original"
  values in Part 4 use the same formula.

## Part 1: scenario mean vs point forecast

All prices are DKK/MWh. Errors and residuals are `actual - point forecast`, so a negative
number means the forecast was too high. Hour is the array position 0-23 in `scenarios_test.npz`.

**Residual library.** `residual_library.parquet` and steps 5-6 are not on this PC, so the library is
reconstructed from the scenarios: every `scenario - point forecast` is one drawn residual vector.
Over the 36,300 draws there are exactly **636 distinct 24-hour vectors**, which matches
the number of 24-hour days from `LIBRARY_START` 2023-01-01 to 2024-09-30. Each vector was drawn
23-84 times (median 57). So the scenarios are
`point forecast + one whole-day residual vector`, drawn with replacement from one fixed library
that is the same for every test day. **100 scenarios are drawn per day**, of which
85-99 are distinct.

**De-meaning.** The library's hourly means are far from zero (table below, down to
-69.9 at hour 14), and the scenario mean differs from the point
forecast by exactly the mean of the drawn residuals. So the residuals are **not de-meaned** per hour
before they are added. Whether step 5 or 6 does any other centring cannot be read here because the
scripts are not on this PC, but nothing in the saved scenarios suggests it.

The library has a few extreme days: the largest absolute residual is 3,332
DKK/MWh (the lowest scenario price in the test set is -3,547). Without the 5 most
extreme days the mean residual over all hours is -22.2 instead of -22.3.

### 1a-1c by hour, all 363 test days

| hour | library mean residual | library median residual | test mean error (actual - forecast) | test median error | mean (scenario mean - forecast) | MAE forecast | MAE scenario mean | RMSE forecast | RMSE scenario mean |
|---|---|---|---|---|---|---|---|---|---|
| 0 | 0.1 | 9.0 | 1.5 | 4.8 | -0.5 | 75.8 | 77.4 | 111.0 | 112.2 |
| 1 | -8.8 | 1.5 | 1.3 | 5.5 | -9.2 | 74.9 | 77.9 | 111.3 | 113.0 |
| 2 | -15.6 | -0.6 | -0.6 | 6.0 | -15.8 | 79.4 | 83.7 | 119.3 | 121.5 |
| 3 | -23.9 | 0.5 | -7.9 | 1.8 | -24.3 | 83.5 | 89.3 | 124.7 | 126.8 |
| 4 | -25.4 | -3.5 | -12.3 | -3.1 | -25.8 | 90.5 | 94.6 | 132.4 | 133.9 |
| 5 | -17.1 | 2.3 | -3.1 | 10.4 | -18.2 | 102.6 | 107.9 | 148.3 | 151.0 |
| 6 | -21.9 | -13.5 | -6.5 | 3.9 | -22.3 | 130.3 | 134.0 | 176.3 | 179.1 |
| 7 | -3.1 | -0.2 | 40.0 | 28.2 | -4.4 | 186.2 | 188.7 | 287.8 | 290.6 |
| 8 | -6.1 | -0.0 | 56.1 | 29.5 | -6.9 | 201.4 | 204.0 | 333.0 | 336.0 |
| 9 | -26.4 | -19.3 | 14.2 | 3.4 | -26.3 | 188.0 | 190.5 | 311.7 | 316.6 |
| 10 | -37.8 | -32.6 | -6.3 | -4.9 | -37.6 | 189.9 | 191.5 | 291.2 | 294.8 |
| 11 | -56.4 | -41.3 | -28.4 | -36.8 | -56.2 | 192.6 | 193.0 | 281.7 | 283.8 |
| 12 | -65.0 | -42.0 | -37.2 | -39.9 | -64.8 | 188.6 | 188.5 | 270.3 | 271.6 |
| 13 | -67.5 | -47.0 | -34.4 | -36.1 | -67.8 | 187.1 | 188.9 | 272.1 | 274.6 |
| 14 | -69.9 | -46.2 | -27.1 | -38.3 | -70.3 | 190.8 | 192.9 | 284.0 | 288.8 |
| 15 | -53.7 | -34.3 | 3.5 | -14.7 | -54.1 | 208.6 | 214.3 | 328.9 | 336.9 |
| 16 | -26.2 | -8.4 | 31.3 | 10.7 | -26.5 | 237.6 | 242.5 | 405.2 | 410.9 |
| 17 | -11.3 | 1.2 | 60.7 | 34.2 | -11.9 | 272.9 | 276.8 | 520.8 | 524.3 |
| 18 | 7.7 | 17.1 | 74.6 | 45.5 | 6.8 | 276.3 | 278.1 | 441.9 | 443.6 |
| 19 | 39.7 | 30.5 | 76.5 | 43.4 | 38.6 | 289.4 | 289.4 | 435.8 | 433.0 |
| 20 | 33.8 | 21.2 | 18.3 | 35.2 | 32.4 | 255.0 | 257.8 | 358.6 | 363.4 |
| 21 | -6.6 | 4.5 | -5.3 | 17.8 | -7.8 | 204.7 | 207.6 | 291.2 | 295.1 |
| 22 | -34.8 | -11.4 | -18.1 | 19.2 | -35.7 | 180.7 | 189.6 | 247.6 | 251.0 |
| 23 | -39.9 | -8.4 | -14.4 | 32.5 | -40.8 | 166.9 | 179.3 | 224.4 | 228.5 |

Correlation across the 24 hours between the library's mean residual and the test year's mean
error: 0.74.

### 1c and average bias, overall and by season

| season | days | mean error forecast | mean error scenario mean | mean (scenario mean - forecast) | MAE forecast | MAE scenario mean | RMSE forecast | RMSE scenario mean |
|---|---|---|---|---|---|---|---|---|
| all | 363 | 7.3 | 30.2 | -22.9 | 177.2 | 180.8 | 293.1 | 296.0 |
| Nov-Feb | 120 | 27.9 | 51.2 | -23.3 | 232.6 | 237.5 | 402.0 | 408.0 |
| Mar-Oct | 243 | -2.8 | 19.9 | -22.7 | 149.9 | 152.8 | 220.3 | 220.6 |

### 1d daily spread error

Spread error is `forecast spread - actual spread`; a negative signed error means the forecast
is flatter than the actual day.

| season | measure | mean actual spread | mean forecast spread | MAE forecast | signed error forecast | mean scenario mean spread | MAE scenario mean | signed error scenario mean |
|---|---|---|---|---|---|---|---|---|
| all | max - min | 916.5 | 620.6 | 373.3 | -295.9 | 698.5 | 343.5 | -217.9 |
| all | top 4 - bottom 4 | 745.4 | 548.0 | 278.2 | -197.4 | 608.2 | 257.6 | -137.2 |
| Nov-Feb | max - min | 801.5 | 453.7 | 429.3 | -347.7 | 495.1 | 408.6 | -306.3 |
| Nov-Feb | top 4 - bottom 4 | 647.5 | 403.1 | 337.1 | -244.4 | 438.5 | 325.2 | -209.0 |
| Mar-Oct | max - min | 973.2 | 703.0 | 345.7 | -270.3 | 799.0 | 311.4 | -174.3 |
| Mar-Oct | top 4 - bottom 4 | 793.8 | 619.6 | 249.1 | -174.2 | 692.0 | 224.3 | -101.8 |

### 1e by season

The overall and spread tables above already have one row per season. The hourly tables by season
follow. The library columns are left out because the reconstructed library has no dates.

#### Nov-Feb (120 days)

| hour | test mean error (actual - forecast) | test median error | mean (scenario mean - forecast) | MAE forecast | MAE scenario mean | RMSE forecast | RMSE scenario mean |
|---|---|---|---|---|---|---|---|
| 0 | 10.4 | 4.6 | -0.5 | 95.6 | 98.4 | 133.9 | 136.0 |
| 1 | 13.0 | 9.8 | -9.4 | 95.3 | 100.8 | 136.7 | 140.5 |
| 2 | 12.1 | 12.0 | -15.7 | 96.0 | 101.9 | 140.4 | 144.6 |
| 3 | 1.3 | 0.8 | -24.1 | 97.2 | 104.4 | 143.6 | 148.3 |
| 4 | -10.6 | -15.3 | -25.5 | 103.9 | 108.5 | 149.5 | 152.7 |
| 5 | -1.9 | -2.5 | -17.9 | 113.0 | 118.1 | 161.5 | 165.0 |
| 6 | -31.6 | -43.3 | -21.5 | 141.5 | 141.2 | 193.3 | 194.4 |
| 7 | 22.0 | -33.0 | -4.1 | 226.3 | 228.9 | 385.7 | 388.1 |
| 8 | 88.3 | 40.2 | -7.3 | 281.0 | 282.5 | 491.7 | 495.0 |
| 9 | 68.6 | 23.9 | -27.0 | 259.3 | 263.6 | 461.7 | 470.8 |
| 10 | 47.2 | 12.1 | -38.2 | 242.5 | 246.4 | 413.1 | 423.5 |
| 11 | 20.0 | -22.3 | -57.4 | 235.4 | 238.0 | 380.9 | 392.0 |
| 12 | 16.6 | -26.4 | -66.3 | 227.6 | 231.4 | 357.4 | 370.6 |
| 13 | 25.1 | -18.1 | -69.4 | 228.2 | 235.6 | 361.1 | 376.2 |
| 14 | 40.3 | 22.6 | -72.8 | 245.7 | 260.1 | 395.9 | 412.8 |
| 15 | 58.9 | 24.2 | -56.6 | 297.2 | 307.0 | 491.2 | 504.4 |
| 16 | 102.0 | 29.2 | -27.6 | 360.4 | 368.1 | 631.3 | 640.0 |
| 17 | 196.0 | 54.3 | -11.9 | 461.2 | 465.8 | 841.2 | 846.3 |
| 18 | 134.9 | 60.9 | 7.6 | 411.7 | 412.9 | 635.8 | 636.6 |
| 19 | 43.8 | 55.4 | 38.8 | 353.1 | 356.1 | 491.8 | 492.7 |
| 20 | -53.0 | -33.0 | 31.2 | 285.8 | 293.1 | 352.6 | 365.1 |
| 21 | -50.2 | 4.7 | -7.7 | 249.0 | 250.7 | 306.6 | 308.2 |
| 22 | -45.1 | 6.2 | -35.5 | 244.9 | 249.2 | 299.3 | 297.8 |
| 23 | -39.6 | 12.5 | -41.1 | 230.3 | 237.1 | 283.5 | 283.1 |

#### Mar-Oct (243 days)

| hour | test mean error (actual - forecast) | test median error | mean (scenario mean - forecast) | MAE forecast | MAE scenario mean | RMSE forecast | RMSE scenario mean |
|---|---|---|---|---|---|---|---|
| 0 | -2.8 | 5.5 | -0.5 | 66.0 | 67.0 | 97.7 | 98.4 |
| 1 | -4.5 | 2.7 | -9.1 | 64.8 | 66.6 | 96.2 | 96.6 |
| 2 | -6.9 | 2.6 | -15.9 | 71.3 | 74.7 | 107.3 | 108.2 |
| 3 | -12.4 | 1.8 | -24.3 | 76.8 | 81.9 | 114.2 | 114.7 |
| 4 | -13.1 | 3.4 | -26.0 | 83.8 | 87.7 | 123.0 | 123.6 |
| 5 | -3.7 | 14.2 | -18.3 | 97.4 | 102.9 | 141.3 | 143.6 |
| 6 | 5.8 | 26.5 | -22.7 | 124.8 | 130.4 | 167.3 | 171.0 |
| 7 | 49.0 | 52.3 | -4.6 | 166.4 | 168.8 | 224.2 | 227.6 |
| 8 | 40.3 | 29.5 | -6.7 | 162.1 | 165.2 | 215.1 | 218.2 |
| 9 | -12.7 | -4.8 | -26.0 | 152.8 | 154.4 | 199.8 | 200.6 |
| 10 | -32.7 | -9.1 | -37.3 | 163.9 | 164.4 | 205.9 | 203.1 |
| 11 | -52.3 | -41.6 | -55.6 | 171.4 | 170.8 | 216.6 | 210.8 |
| 12 | -63.7 | -41.9 | -64.1 | 169.3 | 167.4 | 214.6 | 205.9 |
| 13 | -63.8 | -39.7 | -67.0 | 166.8 | 165.9 | 215.1 | 206.8 |
| 14 | -60.3 | -55.8 | -69.1 | 163.6 | 159.8 | 207.5 | 201.1 |
| 15 | -23.8 | -22.6 | -52.9 | 164.8 | 168.5 | 206.0 | 209.4 |
| 16 | -3.6 | 4.6 | -25.9 | 176.9 | 180.5 | 220.0 | 223.5 |
| 17 | -6.2 | 29.9 | -11.8 | 179.8 | 183.5 | 236.0 | 238.6 |
| 18 | 44.8 | 41.0 | 6.4 | 209.4 | 211.6 | 303.5 | 306.3 |
| 19 | 92.6 | 43.4 | 38.5 | 258.0 | 256.4 | 405.3 | 400.2 |
| 20 | 53.5 | 44.3 | 33.0 | 239.8 | 240.4 | 361.5 | 362.6 |
| 21 | 16.8 | 24.4 | -7.9 | 182.9 | 186.3 | 283.3 | 288.5 |
| 22 | -4.8 | 26.2 | -35.9 | 149.1 | 160.2 | 217.5 | 224.4 |
| 23 | -1.9 | 35.3 | -40.6 | 135.6 | 150.8 | 188.5 | 196.0 |

### 1f plot

`ml/output/diagnostics/hourly_bias.png`

## Part 2: what the risk-neutral stochastic bids look like

Each hour has one purchase bid and one sale bid. Acceptance is recomputed for all 100 scenarios
with the clearing rule in `battery_models.clear`, and matches the price-dependent flags saved by the
run on every day. A bid that no scenario accepts is set to quantity 0 by `canonical_bids`, so
"never cleared" and "no bid" are the same thing in the saved files.

### 2a classification (363 days x 24 hours x 2 sides = 17,424 bids)

| kind | buy | sell | both sides |
|---|---|---|---|
| always cleared | 2,334 | 1,538 | 3,872 |
| no bid (never cleared) | 6,011 | 7,147 | 13,158 |
| price-dependent | 367 | 27 | 394 |

- Price-dependent bids: **394**, in **391 of 8,712 day-hours**
  (4.5%).
- Days with at least one price-dependent bid: **209 of 363**
  (154 days are purely quantity-only).

| season | days | days with a price-dependent bid | price-dependent day-hours |
|---|---|---|---|
| all | 363 | 209 | 391 |
| Nov-Feb | 120 | 74 | 161 |
| Mar-Oct | 243 | 135 | 230 |

The price-dependent bids themselves:

| side | bids | mean_quantity | median_share_of_scenarios_accepting | cleared_on_actual_price |
|---|---|---|---|---|
| buy | 367 | 0.64 | 0.02 | 3 |
| sell | 27 | 0.69 | 0.99 | 18 |

### 2b the 350 days where S and EV earn exactly the same

| the 350 days with equal profit | days |
|---|---|
| bids identical to x^EV (quantity-only, same quantities every hour) | 153 |
| quantity-only bids, but other quantities than x^EV | 0 |
| has price-dependent bids, cleared position on the actual day equals x^EV | 197 |
| has price-dependent bids, cleared position differs from x^EV, profit still equal | 0 |

So on 153 days the submitted bids are literally x^EV, and on
197 days the stochastic strategy did submit price-dependent bids
(358 of them) but on the actual prices they cleared
into exactly the EV position. In-sample VSS on these 197 days sums to
1,036 DKK, against 1,154 DKK over all days.

### 2c the 13 days where they differ

Repair and imbalance settlement exist only for the stochastic bids. EV (like D and PF) is a feasible
schedule bid quantity-only, always clears in full, and is never repaired, so that column is "not
applicable" for EV rather than "no".

| date | profit S | profit EV | S - EV | price-dependent bids | of which cleared on actual price | repair S | imbalance S | MILP status | MILP gap |
|---|---|---|---|---|---|---|---|---|---|
| 2024-10-31 | 345.92 | 454.78 | -108.86 | 1 | 1 | no | 0.00 | optimal | 0.03% |
| 2024-11-22 | 552.05 | 552.05 | 0.00 | 0 | 0 | no | 0.00 | time_limit | 2.06% |
| 2024-12-02 | 788.86 | 724.00 | 64.87 | 3 | 1 | no | 0.00 | time_limit | 5.54% |
| 2024-12-14 | -857.88 | -648.41 | -209.46 | 3 | 0 | no | 0.00 | optimal | 0.09% |
| 2024-12-18 | -8.90 | 206.06 | -214.96 | 4 | 0 | no | 0.00 | time_limit | 5.67% |
| 2024-12-22 | 398.53 | 407.84 | -9.31 | 4 | 2 | no | 0.00 | time_limit | 19.99% |
| 2025-01-07 | 70.46 | 52.25 | 18.22 | 2 | 0 | no | 0.00 | time_limit | 23.05% |
| 2025-01-17 | 599.94 | 628.72 | -28.79 | 3 | 1 | no | 0.00 | time_limit | 3.63% |
| 2025-02-10 | 465.13 | 465.13 | 0.00 | 2 | 0 | no | 0.00 | optimal | 0.1% |
| 2025-04-16 | 1,618.20 | 1,625.44 | -7.24 | 3 | 0 | no | 0.00 | optimal | 0.1% |
| 2025-05-12 | 2,344.69 | 2,328.47 | 16.22 | 3 | 1 | no | 0.00 | optimal | 0.1% |
| 2025-06-11 | 2,294.06 | 2,296.40 | -2.35 | 3 | 0 | no | 0.00 | optimal | 0.1% |
| 2025-08-05 | 213.82 | 214.14 | -0.32 | 2 | 0 | no | 0.00 | optimal | 0.08% |

Sum of S - EV over these days: -482.0 DKK. On 2 of the 13 days the
difference is below 0.01 DKK, which is rounding in the solver's quantities and not a different bid.

### 2d imbalance and repair per strategy

PF, D and EV: 0 days, 0 DKK by construction (see 2c). The CVaR rows cover the 121 CVaR days only.

| strategy | days | days repaired | deviation volume MWh | imbalance result DKK | repaired dates |
|---|---|---|---|---|---|
| S risk-neutral | 363 | 0 | 0.00 | 0.00 |  |
| S CVaR a=0.10 k=0.25 | 121 | 0 | 0.00 | 0.00 |  |
| S CVaR a=0.10 k=0.50 | 121 | 0 | 0.00 | 0.00 |  |
| S CVaR a=0.10 k=1.00 | 121 | 2 | 0.17 | -339.58 | 2024-10-25, 2024-12-04 |
| S CVaR a=0.20 k=0.25 | 121 | 0 | 0.00 | 0.00 |  |
| S CVaR a=0.20 k=0.50 | 121 | 0 | 0.00 | 0.00 |  |
| S CVaR a=0.20 k=1.00 | 121 | 2 | 0.09 | -136.78 | 2024-12-04, 2025-01-15 |

### Extra: where the EV schedule loses against the deterministic schedule

Not asked for, but it answers the first question directly. EV and D solve the same LP
(`solve_dispatch`) on two price vectors, the scenario mean and the point forecast, so the profit
difference is `sum_t actual_t * (net sale EV_t - net sale D_t)` and splits exactly by hour.

| season | days | profit D | profit EV | profit S | EV - D | EV / D | days EV schedule = D schedule | days EV > D | days EV < D | full cycles per day D | full cycles per day EV |
|---|---|---|---|---|---|---|---|---|---|---|---|
| all | 363 | 443,517.82 | 431,632.64 | 431,150.66 | -11,885.18 | 0.97 | 48 | 140 | 175 | 1.77 | 2.08 |
| Nov-Feb | 120 | 86,346.93 | 77,402.29 | 77,022.86 | -8,944.64 | 0.90 | 7 | 47 | 66 | 1.48 | 1.94 |
| Mar-Oct | 243 | 357,170.89 | 354,230.35 | 354,127.81 | -2,940.54 | 0.99 | 41 | 93 | 109 | 1.91 | 2.15 |

The 10 worst days for EV account for -8,142 DKK and the 30 worst for -14,259 DKK of the
total -11,885 DKK. The 10 worst days:

| date | profit D | profit EV | EV - D | full cycles D | full cycles EV |
|---|---|---|---|---|---|
| 2025-01-20 | 6,730.63 | 5,053.96 | -1,676.67 | 1.95 | 2.00 |
| 2025-01-15 | 1,446.48 | -155.03 | -1,601.51 | 0.50 | 1.95 |
| 2024-11-05 | 4,485.60 | 3,548.35 | -937.24 | 1.00 | 2.00 |
| 2024-11-04 | 2,130.11 | 1,372.86 | -757.25 | 2.00 | 2.00 |
| 2024-11-07 | 3,091.17 | 2,475.84 | -615.33 | 1.90 | 2.00 |
| 2025-08-06 | 984.11 | 402.72 | -581.39 | 1.56 | 2.35 |
| 2025-07-01 | 4,357.84 | 3,830.57 | -527.27 | 1.45 | 1.45 |
| 2024-11-14 | 737.41 | 214.20 | -523.21 | 1.00 | 2.40 |
| 2025-01-22 | 1,101.87 | 632.51 | -469.36 | 1.45 | 1.90 |
| 2024-10-29 | 1,819.65 | 1,366.70 | -452.95 | 2.00 | 2.00 |

By hour. Net sale is `d - c` in MW, so negative means buying. The DKK columns are cash-flow
differences: an hour where EV buys more is negative even if that purchase pays off later, so
only the column totals are a profit difference.

| hour | mean net sale D (MW) | mean net sale EV (MW) | EV - D profit, all (DKK) | EV - D profit, Nov-Feb | EV - D profit, Mar-Oct |
|---|---|---|---|---|---|
| 0 | 0.15 | 0.26 | 11,715.79 | 6,188.27 | 5,527.52 |
| 1 | -0.06 | -0.01 | 4,760.40 | 1,768.63 | 2,991.78 |
| 2 | -0.13 | -0.07 | 12,382.66 | 4,591.30 | 7,791.36 |
| 3 | -0.29 | -0.41 | -11,984.99 | -5,928.25 | -6,056.74 |
| 4 | -0.27 | -0.42 | -23,019.94 | -9,702.44 | -13,317.50 |
| 5 | -0.08 | -0.06 | 4,640.41 | 5,186.07 | -545.66 |
| 6 | 0.17 | 0.15 | -6,337.83 | -305.32 | -6,032.51 |
| 7 | 0.51 | 0.57 | 14,064.84 | 9,759.30 | 4,305.54 |
| 8 | 0.45 | 0.53 | 21,635.35 | 16,079.18 | 5,556.16 |
| 9 | 0.07 | 0.09 | 4,002.29 | 4,001.58 | 0.71 |
| 10 | -0.02 | -0.02 | -263.92 | -272.06 | 8.14 |
| 11 | -0.06 | -0.06 | -938.22 | -1,370.29 | 432.07 |
| 12 | -0.29 | -0.39 | -12,909.00 | -14,308.81 | 1,399.81 |
| 13 | -0.77 | -0.87 | -19,800.51 | -19,351.74 | -448.76 |
| 14 | -0.61 | -0.70 | -19,668.07 | -15,058.04 | -4,610.03 |
| 15 | -0.16 | -0.13 | 1,884.41 | -1,495.41 | 3,379.81 |
| 16 | 0.03 | 0.01 | -7,708.15 | -7,925.82 | 217.67 |
| 17 | 0.20 | 0.12 | -35,147.19 | -30,769.29 | -4,377.90 |
| 18 | 0.35 | 0.32 | -2,253.06 | 8,215.61 | -10,468.67 |
| 19 | 0.33 | 0.57 | 76,168.15 | 45,619.68 | 30,548.47 |
| 20 | 0.42 | 0.51 | 24,562.31 | 6,829.07 | 17,733.24 |
| 21 | 0.18 | 0.16 | -6,730.04 | 271.84 | -7,001.88 |
| 22 | -0.06 | -0.08 | -4,909.53 | -1,945.55 | -2,963.98 |
| 23 | -0.82 | -0.98 | -36,031.33 | -9,022.15 | -27,009.18 |

## Part 3: solver setup (read from the code, nothing rerun)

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

### 3b warm starts

Every MILP gets at least one MIP start, passed through Gurobi's `NumStart` / `StartNumber` with
`Start` values on all variables (bids, binaries and accepted quantities), so each start is a complete
feasible incumbent.

| MILP | MIP start(s) | Where |
|---|---|---|
| Risk-neutral stochastic | x^EV written as quantity-only bids (purchase priced at `lam_max + DELTA`, sale at `lam_min - DELTA`, all binaries 1) | `quantity_only_start`, `run_rn_day` |
| CVaR^max (per alpha) | the saved risk-neutral solution of the same day (`<date>_rn_solution.npz`) | `run_cvar_day` |
| CVaR-constrained (per alpha, kappa) | two starts: the risk-neutral solution and the CVaR^max solution; the second is feasible for every kappa | `run_cvar_day` |

Consequence for the "stochastic equals EV" question: the risk-neutral MILP starts at x^EV, so its
incumbent can never be worse than EEV in-sample, and when the solver finds nothing better within the
gap it returns x^EV itself.

### 3c Gurobi parameters

Set explicitly:

| Parameter | Value | Where |
|---|---|---|
| `OutputFlag` | 0 | `battery_models.ENV`, shared by all models |
| `MIPGap` | 0.001 | `config.MIP_GAP`, set in `solve_bidding` |
| `TimeLimit` | 300 s | `config.TIME_LIMIT`, set in `solve_bidding` |
| `NumStart`, `StartNumber` | 1 or 2 starts | `solve_bidding`, see 3b |

Nothing else is set, so everything else is at Gurobi's default: `Threads` 0 (automatic, this PC has
6 logical processors), `MIPFocus` 0, `Presolve` -1, `Cuts` -1, `Heuristics` 0.05, `Seed` 0,
`IntFeasTol` 1e-5, `FeasibilityTol` 1e-6, `NoRelHeurTime` 0. The LPs (perfect foresight, deterministic,
EV, wait-and-see, repair) use defaults and are solved to optimality. Gurobi version on this PC: 13.0.1,
the version pinned in `requirements.txt`.

With `IntFeasTol` 1e-5 and M up to 4,149, a binary that is off by the tolerance can move an
acceptance constraint by about 0.04 DKK/MWh. The post-processing in `canonical_bids` checks that the
submitted bids reproduce every scenario acceptance and the in-sample profits, and those checks
passed on every saved day, so this did not cause wrong bids.

## Part 4: Diebold-Mariano with Newey-West variance

Daily difference is `profit B - profit A` for "B vs A", so a negative DM means B earns less.
Two-sided p-values from the standard normal, as in step 10. "Original" is the step 10 formula
(sample standard deviation, no autocorrelation correction). Step 10 itself only prints S vs D and
S vs EV; the other two original values are the same formula applied to those differences.

**Lag choice:** Bartlett kernel with `L = floor(4 * (N/100)^(2/9))`, which gives L = 5 for both
N = 363 and N = 291. L = 7 (one week) is shown as a sensitivity check.

| comparison | N | mean difference DKK/day | DM original | p original | NW lag | DM Newey-West | p Newey-West | DM NW lag 7 | p NW lag 7 |
|---|---|---|---|---|---|---|---|---|---|
| S vs D | 363 | -34.0693 | -3.3688 | 0.0008 | 5 | -2.8112 | 0.0049 | -2.6324 | 0.0085 |
| EV vs D | 363 | -32.7415 | -3.2488 | 0.0012 | 5 | -2.7424 | 0.0061 | -2.5788 | 0.0099 |
| S vs EV | 363 | -1.3278 | -1.4709 | 0.1413 | 5 | -1.3108 | 0.1899 | -1.2462 | 0.2127 |
| S vs D, optimally solved days | 291 | -27.5745 | -2.7467 | 0.0060 | 5 | -2.3579 | 0.0184 | -2.2793 | 0.0227 |

Notes:
- The 291 optimally solved days are not consecutive (the 72 time-limit days are removed, mostly
  from November to February), so the lags in that row are lags in the filtered sequence, not
  calendar days. Treat that row as indicative.
- S vs EV is zero on 350 of 363 days, so its variance comes from a handful of days and the normal
  approximation is weak for that row with either variance.

## Part 5: de-meaned scenario experiment (plan only, nothing has been run)

### What would be de-meaned

Two ways to do it, and only the first makes the scenario mean equal the point forecast exactly:

- **A. Per day and hour, on the drawn scenarios (recommended).** For each test day subtract the mean
  of that day's 100 drawn residuals in each hour:
  `scen_new[s, t] = scen[s, t] - (scen.mean(axis=0)[t] - forecast[t])`.
  The scenario mean is then the point forecast exactly, and the shape and spread of the scenarios
  around it are untouched. It needs only `scenarios_test.npz`, so it can run on this PC, and it uses
  no information from the test day.
- **B. Per hour, on the library, then redraw.** Subtract the library's hourly mean residual in step 5
  and rerun step 6. This is the cleaner method for the thesis text, but the mean of 100 draws would
  still differ from the point forecast by sampling noise, and it needs the Mac (steps 5-6 are not
  here).

### What changes in the results by construction

- **EV becomes deterministic.** Both solve the same LP, and under A they get the same price vector,
  so x^EV = x^D and EV's realized profit equals D's (443,518 DKK) up to LP ties. EV does not need a
  rerun to know this; the run would recompute it anyway as a check.
- **Only the risk-neutral MILP is informative.** It starts from x^EV = x^D, so the question becomes
  whether the price-dependent bids add realized profit on top of D.
- **Big-M values do not change**, because shifting all scenarios of an hour by the same amount keeps
  `lam_max - lam_min`. The tied-price constraints are also unchanged. Solve times should therefore be
  similar, but this is not guaranteed.

### What would need to change in the code

Nothing in the existing files. `optimization_runs.run_rn_day(inputs, i)` takes the scenarios from the
`inputs` dict, so a new script can swap them:

1. New `ml/diagnostics/15_demeaned_run.py`:
   - `inputs = load_inputs()`, then replace `inputs["scenarios"]` with the de-meaned array (variant A)
     and assert that its mean equals `inputs["forecast"]`.
   - Loop over the days, call `run_rn_day(inputs, i)`, and save the table and arrays per day to
     `ml/output/diagnostics/optimization_days_demeaned/` with the same write-then-rename pattern as
     step 9, so it can be stopped and resumed. `save_atomically` and `keep_awake` would be copied into
     the new script, because `09_optimize_days.py` runs on import and cannot be imported.
   - `--hours` and `--step` arguments (time budget; every n-th day).
2. New `ml/diagnostics/16_demeaned_summary.py`: the step 10 risk-neutral tables on the new folder,
   next to the original numbers on the same days, with the Part 2 bid classification and the Part 4
   test.

The CVaR part is left out. The existing day files and summaries are not touched.

### Runtime estimate

From the existing risk-neutral run (the MILP is 99% of the time; the roughly 100 LPs take under a
second per day):

| Scope | Days | Estimated time |
|---|---|---|
| All test days | 363 | about 9.7 hours (existing total; mean 96 s, median 32 s per day) |
| of which Nov-Feb | 120 | about 6.9 hours (mean 206 s per day) |
| of which Mar-Oct | 243 | about 2.8 hours (mean 41 s per day) |
| Every 3rd day (the CVaR subsample) | 121 | about 3.4 hours |
| Worst case, every MILP at the 300 s limit | 363 | about 30 hours |

Suggested order: run the 121-day subsample first (one evening), look at whether S differs from D at
all, then decide on the remaining 242 days.

### Decisions for you

1. Variant A or B (or A now and B later on the Mac).
2. All 363 days, or the 121-day subsample first.
3. Whether to keep the 300 s limit and 0.1% gap unchanged, which keeps the comparison with the
   existing run like for like.

Waiting for your go-ahead before running any of this.
