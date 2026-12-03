# Final run: plan and decisions

Written 2026-10-08. Prepares one final rerun of the pipeline. Everything here was decided on the validation
period (2024-01-01 to 2024-09-30) or earlier. The final run itself has not been started.

- Configuration the run reads: `ml/final_run_config.json`
- Commit of that configuration: `3cced073f2474fac27f79bbca960880c8cb59f93` (branch `final-run-prep`)
- SHA-256 of the file: `b9d19cc2521c57d55d381965a2b5a410708e00bef4b7a3a258c5b852bfbf5912`
- **Not ready to start:** `stage3_deadline` is still the placeholder `<DATE>` (Section 7.2). The pre-flight check
  refuses until it is filled in, in the configuration and in `validation/preregistration.md`, and committed.
  The commit and the hash above change with that edit.
- Start: `powershell -ExecutionPolicy Bypass -File run_final.ps1 -Hours 10`, once per night

## Summary

| Decision | v1 | Final run | Decided by |
|---|---|---|---|
| Consumption features | settlement data, d-2 and d-7 (not known at the deadline) | real-time load, d-2 and d-7 | your brief |
| Hyperparameters | tuned on v1 features, 2,562 trees | retuned, same Optuna setup, 2,013 trees | your brief |
| Scenario centring | none | none | pre-registered rule (validation CRPS), then Amendment 1 (validation profit of EV against D) |
| Residual library | fixed, from 2023-01-01 | rolling, from 2023-07-01 | pre-registered rule, validation CRPS |
| MILP formulation | big-M per hour | the same plus ordering constraints on the acceptance binaries | pre-registered rule, solver pilot |
| Time limit, risk-neutral MILP | 300 s | 300 s | pre-registered rule, solver pilot |
| Time limit, CVaR MILPs | 300 s | 900 s | pre-registered rule, solver pilot |
| CVaR part | 6 configurations on 121 days | stage 2: the same; stage 3: kappa 0.5 and 1 on the other 242 days, until a date you set | your instruction, Section 7.2 |
| A MILP whose bids fail the consistency check | the day stops with an error | solved again with Seed = 1, then the quantity-only bids of x^EV, flagged | your instruction, Section 7.3 |
| Scenarios, seed | 100, 42 | 100, 42 | unchanged |

**Updated 2026-10-08 (Section 7):** the centring was put to a second, pre-committed test and stays "none"; the
CVaR part runs in stages with an extension to all days; a failed bid check no longer costs a day. Where
Sections 1 to 6 say otherwise, Section 7 is the current state.

**What you still have to do before starting.**

1. **Fill in the stage 3 date.** Replace `<DATE>` by a date (YYYY-MM-DD) in two places, with the same date:
   `"stage3_deadline"` in `ml/final_run_config.json`, and the stopping rule in Amendment 2 of
   `ml/output/final_run/validation/preregistration.md`. Commit both. Section 7.2 has the estimate to set it by.
2. **The branch.** All work is on `final-run-prep`. The final run can be started from this branch as it is.
   Merge it into `main` first only if you want the run's commit on `main`.

**One thing to know about the centring.** The amended rule keeps the uncentred scenarios: on the 273 validation
days EV earns 3.3% more than D. But in January and February EV earns 26% less than D; the gain is all from March
to September (Section 7.1). The rule looks at the total, so I applied it as written. The test winter is where v1
lost.

## 0. What was done, and the rules of this phase

- **v1 is frozen.** `ml/output/` was copied to `ml/output_v1/` before anything else (2,494 files, 101 MB), every
  file compared with its source by SHA-256 (0 differences), the copy set read-only, and the hashes saved in
  `ml/output_v1_manifest.csv`. Commit `adeec0d`. Nothing in `ml/output/` outside the new folder
  `ml/output/final_run/` was written since.
- **v1 can still be reproduced.** New behaviour sits behind `ml/final_run_config.json`, which `config.py` reads
  only when the environment variable `ELPRIS_RUN_CONFIG` points to it. Without it every numbered script runs as
  before. Checked: step 01 with the v1 settings rebuilds `ml/output_v1/features.parquet` byte for byte, and the
  edited `battery_models.solve_bidding` returns the same objective and the same bids as the v1 code on two
  validation days.
- **No test-period run.** No forecast, scenario or MILP was made for a test day. The new scripts drop every row
  from 2024-10-01 on right after loading (`common.before_test`) and refuse `--period test` without
  `--final-run`.
- **What did touch test-period data, so you can judge it:**
  - `01_build_features.py` builds the features file for all periods, because the final run needs the test
    rows. The price column of the test rows is carried through; nothing is computed from it.
  - The real-time load was downloaded for the whole period, including the test year. One impossible value in
    it (a negative load on 2025-03-30) led to a cleaning rule (Section 1.1).
  - For the time estimate I read solver times and statuses of the v1 day files (no prices, no profits).
- **Rules written before the results.** `validation/preregistration.md` holds the selection rule for the
  scenario design, the pilot days, and the rules for the time limit and for a formulation change. It was
  committed in `e13bc78`, before the validation forecasts existed.

## 1. Decisions and evidence

### 1.1 Consumption from real-time data (Step 1)

**Decision:** the two consumption features are the hourly real-time load at d-2 and d-7, named `load_rt_d2` and
`load_rt_d7`.

**Data.**

| | |
|---|---|
| Dataset | `ElectricityProdex5MinRealtime`, Energi Data Service, price area DK1 |
| Fetched | 2026-10-07 by `data/fetch_realtime_load.py`; 508,126 five-minute rows, 2020-12-01 00:00 to 2025-09-30 23:55 Danish time |
| Files | `data/realtime_load_5min.parquet` (as downloaded), `data/realtime_load_hourly.parquet`, `data/realtime_load_meta.json` (the metadata as served that day). The three existing files in `data/` are untouched |
| Column | none; the dataset has no load column. Load = `ProductionLt100MW` + `ProductionGe100MW` + `OffshoreWindPower` + `OnshoreWindPower` + `SolarPower` + `ExchangeGreatBelt` + `ExchangeGermany` + `ExchangeNetherlands` + `ExchangeGreatBritain` + `ExchangeNorway` + `ExchangeSweden`, in MW. Imports are positive in every exchange column (stated per column in the metadata). `BornholmSE4` belongs to DK2 and is left out |
| Why this sum | the dataset's description: "The total load, including loses, is calculated as the sum of production from power plants, solar and wind power plus the exchange to Germany, Sweden, Norway, and The Netherlands." Great Britain and the Great Belt are not in that sentence but are exchange columns of DK1; without them the sum is not the load of the area |

**Aggregation to hours.**

- A five-minute row belongs to the UTC hour it starts in. The hourly value is the mean of the five-minute loads
  of that hour in MW, which is the energy of the hour in MWh.
- `HourDK` is the Danish local time of the same hour, checked against Energinet's own `Minutes5DK`. The file has
  the columns `HourUTC` and `HourDK` like the other series, and `01_build_features.py` sends it through the same
  `daily_matrix` and `same_hour` as the settlement consumption. So a 23-hour day has no hour 2 and the two 02:00
  hours of a 25-hour day are averaged, exactly as for prices.
- `ExchangeGreatBritain` is empty before 2023-12-18 (320,231 rows, the Viking Link) and counts as 0 there. No
  other part has a missing value in any row.

**Missing values.**

| Hours by number of five-minute values | Hours |
|---|---|
| 12 (complete) | 42,334 |
| 9 to 11, used | 10 |
| 3 or 5, set to missing (fewer than 6) | 3 |
| 0, missing | 12 |

- 15 hours are missing for lack of data: one in 2021 and one in 2022 (the first 02:00 hour of the 25-hour days
  2021-10-31 and 2022-10-30), and 13 in 2025 (2025-05-08 09:00 to 12:00 and 2025-09-22 15:00 to 23:00).
- One hour is set to missing by a rule: an hourly load of zero or less. It is 2025-03-30 03:00, the hour after
  the clocks went forward, with a load of -4,166 MW (the exchange columns are wrong there). The rule needs no
  hindsight, since the value is impossible when it is published, but it was written after seeing that value,
  which lies in the test year.
- In the features this gives 19 missing values per load feature in the used periods: 3 in training, 1 in
  validation, 15 in the test period (v1: 5 per consumption feature). They stay missing; LightGBM handles them.

**Can the archive differ from what was first published?** The metadata does not say that the archive is the
first-published value, and no record carries a publication time, so this cannot be proven. What it does say:

> **NOTE:** Data are based on upscaled real-time power measurements from the SCADA system. **Errors will occur,
> and will generally not be corrected.** For statistical purposes, see Production and Consumption - Settlement.

and, in `caution`, of two known errors in 2026: "The values will not be corrected." So Energinet's stated
practice is to leave the real-time values as they were. Two downloads four days apart (2026-10-03 and
2026-10-07) are identical in all 508,126 rows and 11 columns. The dataset was published on 2020-01-01, before
the first training day. This is weaker than a versioned archive and should be stated as such.

**The features file.** `ml/output/final_run/features.parquet`, built by `01_build_features.py` with
`consumption_source = realtime`.

| Check | Result |
|---|---|
| Shape | 50,136 rows x 120 columns in both files |
| Columns only in v1 | `consumption_d2`, `consumption_d7` |
| Columns only in the new file | `load_rt_d2`, `load_rt_d7`, at the same positions (108 and 109) |
| The other 118 columns | identical in values, missing values and types |
| `load_rt_d2`, `load_rt_d7` against the hourly load 2 and 7 days earlier at the same clock hour, 41,424 rows before the test period | equal in every row |
| Against the v1 consumption features, same rows | correlation 0.965; the real-time load is 77 MWh lower on average (mean absolute difference 96), as `consumption_timing.md` found |

### 1.2 Forecast (Step 2)

**Decision:** hyperparameters from `02_tune.py`, unchanged, on the new features
(`ml/output/final_run/params_tuned.json`). Daily recalibrated forecasts for 2021-07-01 to 2024-09-30
(1,182 days) are in `ml/output/final_run/daily_forecasts.parquet`.

### Point forecast, val period

Written by `ml/final/f04_forecast_eval.py`. 2024-01-01 to 2024-09-30,
273 days, all 24 hours with equal weight, DKK/MWh. "new" is the daily recalibrated forecast with the
real-time load features and the retuned hyperparameters; "v1" is the forecast in `ml/output_v1/`; "naive" is the
price 24 hours earlier.

| season | days | forecast | MAE | RMSE | mean error (actual - forecast) | MAE / MAE naive |
|---|---|---|---|---|---|---|
| all | 273 | new | 134.60 | 187.92 | -4.00 | 0.73 |
| all | 273 | v1 | 133.20 | 185.79 | -3.14 | 0.73 |
| all | 273 | naive | 183.43 | 259.72 | -0.36 | 1.00 |
| Nov-Feb | 60 | new | 94.36 | 124.92 | -9.83 | 0.84 |
| Nov-Feb | 60 | v1 | 93.89 | 123.31 | -6.28 | 0.84 |
| Nov-Feb | 60 | naive | 112.22 | 152.88 | 2.25 | 1.00 |
| Mar-Oct | 213 | new | 145.94 | 202.15 | -2.35 | 0.72 |
| Mar-Oct | 213 | v1 | 144.28 | 199.89 | -2.25 | 0.71 |
| Mar-Oct | 213 | naive | 203.49 | 282.62 | -1.09 | 1.00 |

The new forecast differs from the v1 forecast by 25.3 on average per hour (largest hour
139.7; largest daily mean 80.9 on 2024-04-20).

Diebold-Mariano on the daily sum of absolute errors, long-run variance with a uniform window of L lags
(`common.dm_uniform`, the estimator of the thesis). The differential is the loss of the second-named forecast
minus the loss of the first-named, so a positive DM means the first-named is more accurate. The one-sided p-value
is for H1 "the first-named forecast is more accurate".

| comparison | N | mean differential per day | L | DM | p one-sided | p two-sided | variance <= 0 |
|---|---|---|---|---|---|---|---|
| new against naive | 273 | 1,171.8860 | 0 | 9.5600 | 0.0000 | 0.0000 | no |
| new against naive | 273 | 1,171.8860 | 7 | 6.8630 | 0.0000 | 0.0000 | no |
| v1 against naive | 273 | 1,205.4744 | 0 | 9.7667 | 0.0000 | 0.0000 | no |
| v1 against naive | 273 | 1,205.4744 | 7 | 6.9214 | 0.0000 | 0.0000 | no |
| new against v1 | 273 | -33.5883 | 0 | -1.4432 | 0.9255 | 0.1490 | no |
| new against v1 | 273 | -33.5883 | 7 | -1.5580 | 0.9404 | 0.1192 | no |

Hyperparameters (`params_tuned.json`), from `02_tune.py` unchanged: Optuna TPE, 50 trials, seed 42, early
stopping after 100 trees, objective = validation MAE of a model fitted on the training period.

| hyperparameter | v1 | new |
|---|---|---|
| learning_rate | 0.0356307 | 0.0347345 |
| num_leaves | 122 | 109 |
| max_depth | 6 | 6 |
| min_data_in_leaf | 92 | 43 |
| feature_fraction | 0.894002 | 0.960174 |
| bagging_fraction | 0.904851 | 0.58882 |
| lambda_l1 | 7.81446e-07 | 0.00132311 |
| lambda_l2 | 1.45753e-08 | 0.568864 |
| number of trees (early stopping) | 2562 | 2013 |
| validation MAE of the tuning model | 138.35 | 138.545 |

- The new forecast is as accurate as v1 on validation: MAE 134.6 against 133.2, and the difference is not
  significant (two-sided p = 0.15 with L = 0, 0.12 with L = 7).
- The number of LightGBM threads does not change the forecast (0.0 difference with 1, 2, 3 and 6 threads on
  three days), so the refits were split over six processes.

### Sensitivity of the forecast to the LightGBM seed

Written by `ml/final/f04b_seed_check.py`. Every 9th validation day (30 days, 2024-01-05 to
2024-09-23) refitted with three other seeds; everything else as in the pipeline. DKK/MWh.

| seed | days | MAE | mean abs difference from seed 42 | largest daily mean abs difference |
|---|---|---|---|---|
| 42 (the pipeline) | 30 | 142.50 | 0.00 | 0.00 |
| 1 | 30 | 139.48 | 22.91 | 36.38 |
| 2 | 30 | 141.72 | 23.67 | 42.20 |
| 3 | 30 | 144.27 | 24.78 | 47.26 |

The MAE on these days lies between 139.5 and 144.3 over the four seeds, so the accuracy
does not depend on the seed. A single hourly forecast moves by about
24 DKK/MWh when the seed changes.

The seed moves a forecast as much as the change of the consumption features does (25 DKK/MWh against v1). The
pipeline keeps seed 42.

### 1.3 Scenario design (Step 3)

**Decision by the rule:** no centring, rolling library, start 2023-07-01.

The rule, from `validation/preregistration.md`: lowest validation CRPS; variants within 1% are tied; among the
tied the simplest, in the order centring (none, mean, median), then library (fixed, rolling), then lowest CRPS.
The start date is not a matter of simplicity.

Timing rule of the rolling library: the library for delivery day d holds the residuals of the delivery days
from 2023-07-01 to d-1. The residual of d-1 is known at 12:00 on d-1, when the bids for d close: its forecast
was made before 12:00 on d-2 and its prices were published about 12:45 on d-2. The library only grows.

### Scenario design on the validation period

Written by `ml/final/f05_scenario_design.py`. Validation period 2024-01-01 to 2024-09-30, 273 days,
new forecasts. 100 scenarios, seed 42. Prices and widths in DKK/MWh; bias is scenario mean minus actual price.

Check of the script: on the v1 forecasts the four uncentred, fixed variants reproduce the table step 04b saved
(`ml/output_v1/library_selection_val.csv`); largest difference in CRPS, coverage, bias and library size 1.1e-16.

#### All 24 variants, ranked by CRPS

| rank | centring | library | start | CRPS, seed 42 | above lowest | tied (within 1%) | CRPS, mean of seeds 1-20 | sd over seeds | lowest | highest | picked by the rule (of 20 seeds) |
|---|---|---|---|---|---|---|---|---|---|---|---|
| 1 | none | rolling | 2023-07-01 | 98.992 | +0.00% | yes | 99.982 | 0.433 | 99.000 | 100.646 | 5 |
| 2 | median | rolling | 2023-07-01 | 99.069 | +0.08% | yes | 99.436 | 0.193 | 99.183 | 99.804 | 0 |
| 3 | median | rolling | 2023-01-01 | 99.478 | +0.49% | yes | 99.504 | 0.182 | 99.175 | 99.895 | 0 |
| 4 | none | rolling | 2023-01-01 | 99.910 | +0.93% | yes | 99.685 | 0.364 | 99.001 | 100.351 | 10 |
| 5 | median | fixed | 2023-01-01 | 100.171 | +1.19% | no | 100.209 | 0.144 | 99.937 | 100.481 | 0 |
| 6 | mean | rolling | 2023-07-01 | 100.443 | +1.47% | no | 100.673 | 0.250 | 100.188 | 101.091 | 0 |
| 7 | mean | rolling | 2023-01-01 | 100.510 | +1.53% | no | 100.321 | 0.181 | 100.088 | 100.655 | 0 |
| 8 | none | fixed | 2023-01-01 | 100.566 | +1.59% | no | 100.723 | 0.380 | 99.941 | 101.242 | 5 |
| 9 | median | fixed | 2023-07-01 | 100.591 | +1.62% | no | 100.606 | 0.186 | 100.201 | 100.898 | 0 |
| 10 | mean | fixed | 2023-01-01 | 100.617 | +1.64% | no | 100.895 | 0.162 | 100.637 | 101.140 | 0 |
| 11 | mean | fixed | 2023-07-01 | 102.233 | +3.27% | no | 101.783 | 0.199 | 101.447 | 102.277 | 0 |
| 12 | none | fixed | 2023-07-01 | 102.279 | +3.32% | no | 102.377 | 0.428 | 101.677 | 103.241 | 0 |
| 13 | none | rolling | 2022-07-01 | 104.179 | +5.24% | no | 104.218 | 0.431 | 103.171 | 104.876 | 0 |
| 14 | median | rolling | 2022-07-01 | 104.546 | +5.61% | no | 104.223 | 0.213 | 103.754 | 104.484 | 0 |
| 15 | mean | rolling | 2022-07-01 | 106.260 | +7.34% | no | 105.830 | 0.284 | 105.348 | 106.451 | 0 |
| 16 | median | rolling | 2021-07-01 | 106.302 | +7.38% | no | 106.386 | 0.201 | 106.018 | 106.756 | 0 |
| 17 | none | rolling | 2021-07-01 | 106.594 | +7.68% | no | 106.585 | 0.481 | 105.717 | 107.515 | 0 |
| 18 | median | fixed | 2022-07-01 | 107.387 | +8.48% | no | 106.965 | 0.207 | 106.557 | 107.212 | 0 |
| 19 | none | fixed | 2022-07-01 | 107.933 | +9.03% | no | 106.973 | 0.335 | 106.302 | 107.579 | 0 |
| 20 | mean | rolling | 2021-07-01 | 108.031 | +9.13% | no | 107.968 | 0.390 | 107.058 | 108.631 | 0 |
| 21 | mean | fixed | 2022-07-01 | 108.515 | +9.62% | no | 108.558 | 0.321 | 107.899 | 109.062 | 0 |
| 22 | median | fixed | 2021-07-01 | 108.900 | +10.01% | no | 108.430 | 0.302 | 107.940 | 108.917 | 0 |
| 23 | none | fixed | 2021-07-01 | 109.409 | +10.52% | no | 108.585 | 0.514 | 107.614 | 109.275 | 0 |
| 24 | mean | fixed | 2021-07-01 | 110.017 | +11.14% | no | 109.872 | 0.315 | 109.264 | 110.690 | 0 |

#### Full scores, all 273 days

| centring | library | start | library days, first day | library days, last day | CRPS | 50% cov. | 80% cov. | 90% cov. | bias | 50% width | 80% width | 90% width |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| none | fixed | 2021-07-01 | 909 | 909 | 109.41 | 69.2% | 94.5% | 98.2% | 10.31 | 335.91 | 808.60 | 1,182.82 |
| none | fixed | 2022-07-01 | 546 | 546 | 107.93 | 66.2% | 93.8% | 98.2% | -2.10 | 317.19 | 757.17 | 1,142.34 |
| none | fixed | 2023-01-01 | 363 | 363 | 100.57 | 54.8% | 83.8% | 91.8% | -31.19 | 243.77 | 500.71 | 681.22 |
| none | fixed | 2023-07-01 | 183 | 183 | 102.28 | 53.0% | 82.1% | 91.6% | -43.93 | 241.16 | 509.34 | 707.78 |
| none | rolling | 2021-07-01 | 909 | 1,181 | 106.59 | 65.3% | 93.2% | 97.9% | 7.66 | 307.72 | 746.40 | 1,109.60 |
| none | rolling | 2022-07-01 | 546 | 818 | 104.18 | 62.1% | 91.5% | 97.3% | -1.53 | 283.51 | 671.39 | 1,028.36 |
| none | rolling | 2023-01-01 | 363 | 635 | 99.91 | 52.6% | 81.5% | 90.5% | -24.12 | 223.43 | 467.57 | 634.49 |
| none | rolling | 2023-07-01 | 183 | 455 | 98.99 | 50.0% | 79.9% | 89.8% | -27.28 | 210.70 | 456.39 | 629.77 |
| mean | fixed | 2021-07-01 | 909 | 909 | 110.02 | 69.9% | 94.9% | 98.6% | 4.00 | 335.91 | 808.60 | 1,182.82 |
| mean | fixed | 2022-07-01 | 546 | 546 | 108.51 | 67.0% | 94.3% | 98.4% | 4.00 | 317.19 | 757.17 | 1,142.34 |
| mean | fixed | 2023-01-01 | 363 | 363 | 100.62 | 56.8% | 84.3% | 92.1% | 4.00 | 243.77 | 500.71 | 681.22 |
| mean | fixed | 2023-07-01 | 183 | 183 | 102.23 | 55.4% | 83.5% | 92.4% | 4.00 | 241.16 | 509.34 | 707.78 |
| mean | rolling | 2021-07-01 | 909 | 1,181 | 108.03 | 66.0% | 93.8% | 98.2% | 4.00 | 307.72 | 746.40 | 1,109.60 |
| mean | rolling | 2022-07-01 | 546 | 818 | 106.26 | 62.6% | 91.5% | 97.5% | 4.00 | 283.51 | 671.39 | 1,028.36 |
| mean | rolling | 2023-01-01 | 363 | 635 | 100.51 | 53.4% | 82.6% | 90.7% | 4.00 | 223.43 | 467.57 | 634.49 |
| mean | rolling | 2023-07-01 | 183 | 455 | 100.44 | 50.4% | 81.1% | 90.7% | 4.00 | 210.70 | 456.39 | 629.77 |
| median | fixed | 2021-07-01 | 909 | 909 | 108.90 | 70.2% | 94.4% | 98.4% | 7.44 | 335.91 | 808.60 | 1,182.82 |
| median | fixed | 2022-07-01 | 546 | 546 | 107.39 | 66.8% | 94.0% | 98.2% | 6.07 | 317.19 | 757.17 | 1,142.34 |
| median | fixed | 2023-01-01 | 363 | 363 | 100.17 | 55.8% | 83.7% | 92.1% | -12.66 | 243.77 | 500.71 | 681.22 |
| median | fixed | 2023-07-01 | 183 | 183 | 100.59 | 54.9% | 83.3% | 92.1% | -16.13 | 241.16 | 509.34 | 707.78 |
| median | rolling | 2021-07-01 | 909 | 1,181 | 106.30 | 65.8% | 93.6% | 98.0% | 6.95 | 307.72 | 746.40 | 1,109.60 |
| median | rolling | 2022-07-01 | 546 | 818 | 104.55 | 62.5% | 91.5% | 97.2% | 5.55 | 283.51 | 671.39 | 1,028.36 |
| median | rolling | 2023-01-01 | 363 | 635 | 99.48 | 52.9% | 82.2% | 90.8% | -10.78 | 223.43 | 467.57 | 634.49 |
| median | rolling | 2023-07-01 | 183 | 455 | 99.07 | 50.2% | 80.2% | 90.3% | -11.85 | 210.70 | 456.39 | 629.77 |

#### Full scores, January-February (60 days)

| centring | library | start | library days, first day | library days, last day | CRPS | 50% cov. | 80% cov. | 90% cov. | bias | 50% width | 80% width | 90% width |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| none | fixed | 2021-07-01 | 909 | 909 | 88.66 | 80.7% | 99.0% | 99.8% | 12.56 | 337.64 | 815.58 | 1,189.77 |
| none | fixed | 2022-07-01 | 546 | 546 | 86.98 | 77.9% | 98.3% | 99.9% | 8.65 | 318.74 | 763.73 | 1,147.84 |
| none | fixed | 2023-01-01 | 363 | 363 | 75.66 | 66.9% | 91.6% | 97.1% | -24.55 | 241.37 | 500.24 | 680.96 |
| none | fixed | 2023-07-01 | 183 | 183 | 78.48 | 65.1% | 89.2% | 96.0% | -37.45 | 241.81 | 508.02 | 706.95 |
| none | rolling | 2021-07-01 | 909 | 1,181 | 88.49 | 79.2% | 98.2% | 100.0% | 19.86 | 330.24 | 798.71 | 1,172.23 |
| none | rolling | 2022-07-01 | 546 | 818 | 83.31 | 76.2% | 98.4% | 99.9% | 5.13 | 298.77 | 715.17 | 1,094.57 |
| none | rolling | 2023-01-01 | 363 | 635 | 75.27 | 66.2% | 91.0% | 96.2% | -23.87 | 233.23 | 485.29 | 660.96 |
| none | rolling | 2023-07-01 | 183 | 455 | 75.90 | 63.6% | 88.7% | 96.5% | -34.38 | 225.90 | 485.32 | 671.57 |
| mean | fixed | 2021-07-01 | 909 | 909 | 88.69 | 81.7% | 98.8% | 99.9% | 9.83 | 337.64 | 815.58 | 1,189.77 |
| mean | fixed | 2022-07-01 | 546 | 546 | 86.17 | 79.3% | 98.2% | 99.9% | 9.83 | 318.74 | 763.73 | 1,147.84 |
| mean | fixed | 2023-01-01 | 363 | 363 | 74.74 | 68.6% | 92.9% | 97.3% | 9.83 | 241.37 | 500.24 | 680.96 |
| mean | fixed | 2023-07-01 | 183 | 183 | 76.57 | 66.3% | 92.8% | 97.8% | 9.83 | 241.81 | 508.02 | 706.95 |
| mean | rolling | 2021-07-01 | 909 | 1,181 | 87.42 | 80.8% | 99.0% | 100.0% | 9.83 | 330.24 | 798.71 | 1,172.23 |
| mean | rolling | 2022-07-01 | 546 | 818 | 83.87 | 77.0% | 97.8% | 99.9% | 9.83 | 298.77 | 715.17 | 1,094.57 |
| mean | rolling | 2023-01-01 | 363 | 635 | 74.32 | 67.2% | 92.4% | 96.8% | 9.83 | 233.23 | 485.29 | 660.96 |
| mean | rolling | 2023-07-01 | 183 | 455 | 74.95 | 64.6% | 91.0% | 97.8% | 9.83 | 225.90 | 485.32 | 671.57 |
| median | fixed | 2021-07-01 | 909 | 909 | 87.43 | 82.3% | 99.0% | 99.9% | 14.90 | 337.64 | 815.58 | 1,189.77 |
| median | fixed | 2022-07-01 | 546 | 546 | 85.65 | 79.6% | 98.1% | 99.9% | 14.62 | 318.74 | 763.73 | 1,147.84 |
| median | fixed | 2023-01-01 | 363 | 363 | 74.60 | 68.4% | 92.4% | 97.0% | -6.15 | 241.37 | 500.24 | 680.96 |
| median | fixed | 2023-07-01 | 183 | 183 | 75.27 | 67.2% | 91.7% | 97.4% | -9.80 | 241.81 | 508.02 | 706.95 |
| median | rolling | 2021-07-01 | 909 | 1,181 | 86.93 | 80.8% | 98.4% | 100.0% | 15.43 | 330.24 | 798.71 | 1,172.23 |
| median | rolling | 2022-07-01 | 546 | 818 | 82.76 | 77.2% | 97.9% | 99.9% | 13.86 | 298.77 | 715.17 | 1,094.57 |
| median | rolling | 2023-01-01 | 363 | 635 | 73.60 | 67.6% | 91.5% | 96.9% | -6.82 | 233.23 | 485.29 | 660.96 |
| median | rolling | 2023-07-01 | 183 | 455 | 73.18 | 65.4% | 91.0% | 97.6% | -8.72 | 225.90 | 485.32 | 671.57 |

#### Full scores, March-September (213 days)

| centring | library | start | library days, first day | library days, last day | CRPS | 50% cov. | 80% cov. | 90% cov. | bias | 50% width | 80% width | 90% width |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| none | fixed | 2021-07-01 | 909 | 909 | 115.26 | 66.0% | 93.3% | 97.7% | 9.68 | 335.43 | 806.63 | 1,180.87 |
| none | fixed | 2022-07-01 | 546 | 546 | 113.83 | 62.9% | 92.5% | 97.7% | -5.13 | 316.76 | 755.33 | 1,140.79 |
| none | fixed | 2023-01-01 | 363 | 363 | 107.58 | 51.4% | 81.6% | 90.3% | -33.06 | 244.44 | 500.84 | 681.30 |
| none | fixed | 2023-07-01 | 183 | 183 | 108.98 | 49.6% | 80.1% | 90.3% | -45.76 | 240.98 | 509.71 | 708.02 |
| none | rolling | 2021-07-01 | 909 | 1,181 | 111.69 | 61.4% | 91.8% | 97.3% | 4.22 | 301.37 | 731.66 | 1,091.96 |
| none | rolling | 2022-07-01 | 546 | 818 | 110.06 | 58.1% | 89.6% | 96.5% | -3.41 | 279.21 | 659.05 | 1,009.71 |
| none | rolling | 2023-01-01 | 363 | 635 | 106.85 | 48.7% | 78.8% | 88.9% | -24.20 | 220.67 | 462.58 | 627.04 |
| none | rolling | 2023-07-01 | 183 | 455 | 105.50 | 46.1% | 77.4% | 87.9% | -25.28 | 206.42 | 448.24 | 618.00 |
| mean | fixed | 2021-07-01 | 909 | 909 | 116.02 | 66.6% | 93.8% | 98.2% | 2.35 | 335.43 | 806.63 | 1,180.87 |
| mean | fixed | 2022-07-01 | 546 | 546 | 114.81 | 63.5% | 93.2% | 97.9% | 2.35 | 316.76 | 755.33 | 1,140.79 |
| mean | fixed | 2023-01-01 | 363 | 363 | 107.91 | 53.5% | 81.9% | 90.6% | 2.35 | 244.44 | 500.84 | 681.30 |
| mean | fixed | 2023-07-01 | 183 | 183 | 109.46 | 52.4% | 80.9% | 90.9% | 2.35 | 240.98 | 509.71 | 708.02 |
| mean | rolling | 2021-07-01 | 909 | 1,181 | 113.84 | 61.8% | 92.3% | 97.7% | 2.35 | 301.37 | 731.66 | 1,091.96 |
| mean | rolling | 2022-07-01 | 546 | 818 | 112.57 | 58.5% | 89.7% | 96.8% | 2.35 | 279.21 | 659.05 | 1,009.71 |
| mean | rolling | 2023-01-01 | 363 | 635 | 107.89 | 49.6% | 79.8% | 89.0% | 2.35 | 220.67 | 462.58 | 627.04 |
| mean | rolling | 2023-07-01 | 183 | 455 | 107.63 | 46.4% | 78.3% | 88.7% | 2.35 | 206.42 | 448.24 | 618.00 |
| median | fixed | 2021-07-01 | 909 | 909 | 114.95 | 66.7% | 93.2% | 98.0% | 5.33 | 335.43 | 806.63 | 1,180.87 |
| median | fixed | 2022-07-01 | 546 | 546 | 113.51 | 63.1% | 92.9% | 97.7% | 3.66 | 316.76 | 755.33 | 1,140.79 |
| median | fixed | 2023-01-01 | 363 | 363 | 107.37 | 52.3% | 81.3% | 90.7% | -14.49 | 244.44 | 500.84 | 681.30 |
| median | fixed | 2023-07-01 | 183 | 183 | 107.72 | 51.4% | 80.9% | 90.6% | -17.91 | 240.98 | 509.71 | 708.02 |
| median | rolling | 2021-07-01 | 909 | 1,181 | 111.76 | 61.6% | 92.2% | 97.5% | 4.56 | 301.37 | 731.66 | 1,091.96 |
| median | rolling | 2022-07-01 | 546 | 818 | 110.68 | 58.3% | 89.7% | 96.5% | 3.21 | 279.21 | 659.05 | 1,009.71 |
| median | rolling | 2023-01-01 | 363 | 635 | 106.77 | 48.7% | 79.6% | 89.1% | -11.89 | 220.67 | 462.58 | 627.04 |
| median | rolling | 2023-07-01 | 183 | 455 | 106.36 | 46.0% | 77.1% | 88.2% | -12.73 | 206.42 | 448.24 | 618.00 |

#### The rule applied

- Lowest CRPS: **none / rolling / 2023-07-01**, 98.992.
- Tied with it (CRPS at most 99.982): 4 of 24 variants.
- Simplest of the tied (centring, then library, then CRPS): **none / rolling /
  2023-07-01**, CRPS 98.992 (+0.00% against the lowest).

What to take from the table:

- **The rolling library and the later start are what help.** The v1 design (none / fixed / 2023-01-01) scores
  100.57, which is 1.6% above the chosen one and outside the tie.
- **Centring makes little difference to CRPS.** Mean centring costs 1.5% for the same library, median centring
  0.1%. CRPS does not reward removing the bias, because the uncentred scenarios are a little narrower in
  coverage terms and the bias is small next to the spread.
- **The choice is within the sampling noise.** The standard deviation of the CRPS over seeds is 0.2 to 0.5,
  and the four tied variants lie within 0.9 of each other. Across seeds 1 to 20 the rule picks the chosen
  variant 5 times, none / rolling / 2023-01-01 10 times and the v1 design 5 times. It never picks a centred
  variant, so "no centring" is stable under the rule; the start date is not.
- **The bias is still there.** The scenario mean is 27 DKK/MWh below the actual price on validation (v1 design:
  31). In v1 this bias is what made EV and S lose against D on the test year. The rule does not look at bias.

### 1.4 Solver settings (Step 4)

**Decisions:** ordering constraints on; 300 s for the risk-neutral MILP; 900 s for the CVaR MILPs; gap 0.1%
and Gurobi defaults otherwise.

### Solver pilot on validation days

Written by `ml/final/f09_solver_pilot.py`. 12 of 12 pilot days: 2024-01-12, 2024-02-04, 2024-02-26, 2024-03-20, 2024-04-13, 2024-05-06, 2024-05-28, 2024-06-20, 2024-07-13, 2024-08-05, 2024-08-27, 2024-09-19.
Scenarios: `scenarios_val.npz`. Gap target 0.1%. Objectives in DKK, times in seconds on this PC. A
status `optimal` means the 0.1% gap was reached. No bid was cleared against actual prices.

#### Risk-neutral MILP at 300, 900 and 1800 s

| date | status 300 | gap 300 | time 300 | objective 300 | status 900 | gap 900 | time 900 | objective 900 | status 1800 | gap 1800 | time 1800 | objective 1800 | bids changed 300 to 900 | bids changed 900 to 1800 |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 2024-01-12 | time_limit | 15.822% | 300 | 325.30 | optimal | 0.097% | 783 | 325.30 | optimal | 0.097% | 783 | 325.30 | 0 | 0 |
| 2024-02-04 | time_limit | 5.121% | 300 | 477.67 | time_limit | 2.374% | 900 | 477.75 | optimal | 0.094% | 1395 | 477.75 | 4 | 0 |
| 2024-02-26 | time_limit | 10.790% | 300 | 370.02 | time_limit | 0.217% | 900 | 370.02 | optimal | 0.051% | 913 | 370.02 | 0 | 0 |
| 2024-03-20 | optimal | 0.088% | 163 | 495.53 | optimal | 0.088% | 163 | 495.53 | optimal | 0.088% | 163 | 495.53 | 0 | 0 |
| 2024-04-13 | time_limit | 4.403% | 300 | 380.47 | time_limit | 3.313% | 900 | 380.47 | time_limit | 3.313% | 1800 | 380.47 | 0 | 0 |
| 2024-05-06 | optimal | 0.082% | 65 | 805.77 | optimal | 0.082% | 65 | 805.77 | optimal | 0.082% | 65 | 805.77 | 0 | 0 |
| 2024-05-28 | optimal | 0.099% | 23 | 921.92 | optimal | 0.099% | 23 | 921.92 | optimal | 0.099% | 23 | 921.92 | 0 | 0 |
| 2024-06-20 | time_limit | 2.430% | 300 | 816.93 | time_limit | 0.925% | 900 | 816.93 | optimal | 0.090% | 1653 | 816.93 | 0 | 0 |
| 2024-07-13 | optimal | 0.096% | 124 | 774.89 | optimal | 0.096% | 124 | 774.89 | optimal | 0.096% | 124 | 774.89 | 0 | 0 |
| 2024-08-05 | optimal | 0.081% | 51 | 1,161.03 | optimal | 0.081% | 51 | 1,161.03 | optimal | 0.081% | 51 | 1,161.03 | 0 | 0 |
| 2024-08-27 | optimal | 0.079% | 28 | 1,180.88 | optimal | 0.079% | 28 | 1,180.88 | optimal | 0.079% | 28 | 1,180.88 | 0 | 0 |
| 2024-09-19 | optimal | 0.098% | 12 | 1,424.61 | optimal | 0.098% | 12 | 1,424.61 | optimal | 0.098% | 12 | 1,424.61 | 0 | 0 |

| limit (s) | days at the gap | days at the limit | median gap | largest gap | total solve time (s) | mean solve time (s) | sum of in-sample objectives | against 1800 s | sum of bounds | days with changed bids from the previous limit | changed hourly bids (of 48 per day) |
|---|---|---|---|---|---|---|---|---|---|---|---|
| 300 | 7 | 5 | 0.099% | 15.822% | 1,965.73 | 163.81 | 9,135.02 | -0.001% | 9,293.52 | 0 | 0 |
| 900 | 8 | 4 | 0.098% | 3.313% | 4,848.62 | 404.05 | 9,135.10 | -0.000% | 9,173.76 | 1 | 4 |
| 1,800 | 11 | 1 | 0.092% | 3.313% | 7,008.77 | 584.06 | 9,135.10 | 0.000% | 9,155.43 | 0 | 0 |

Rule (pre-registered): the smallest limit whose summed in-sample objective is within 0.1% of the 1800 s value. **Risk-neutral: 300 s.**

#### CVaR part, alpha = 0.1, kappa = 1 (12 days)

CVaR^max (objective: the CVaR):

| date | status 300 | gap 300 | time 300 | objective 300 | status 900 | gap 900 | time 900 | objective 900 | status 1800 | gap 1800 | time 1800 | objective 1800 |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 2024-01-12 | time_limit | inf | 300 | 0.00 | optimal | 0.000% | 304 | 0.00 | optimal | 0.000% | 304 | 0.00 |
| 2024-02-04 | time_limit | inf | 300 | 0.00 | time_limit | inf | 900 | 0.00 | time_limit | 374949.654% | 1800 | 0.00 |
| 2024-02-26 | time_limit | inf | 300 | 0.00 | time_limit | 5637449.933% | 900 | 0.00 | time_limit | 1878894.669% | 1800 | 0.00 |
| 2024-03-20 | time_limit | inf | 300 | 0.00 | time_limit | 2299232.721% | 900 | 0.00 | time_limit | 1183092.631% | 1800 | 0.00 |
| 2024-04-13 | time_limit | inf | 300 | 0.00 | time_limit | 56922306.991% | 900 | 0.00 | time_limit | 43168157.958% | 1800 | 0.00 |
| 2024-05-06 | time_limit | 0.960% | 300 | 366.12 | optimal | 0.070% | 429 | 367.42 | optimal | 0.070% | 429 | 367.42 |
| 2024-05-28 | optimal | 0.089% | 182 | 382.46 | optimal | 0.089% | 182 | 382.46 | optimal | 0.089% | 182 | 382.46 |
| 2024-06-20 | time_limit | 52.359% | 300 | 146.67 | time_limit | 3.331% | 900 | 156.37 | time_limit | 2.160% | 1800 | 158.16 |
| 2024-07-13 | time_limit | 34.859% | 300 | 78.66 | time_limit | 23.243% | 900 | 79.07 | time_limit | 19.451% | 1800 | 79.07 |
| 2024-08-05 | time_limit | 8.449% | 300 | 550.91 | optimal | 0.078% | 819 | 551.08 | optimal | 0.078% | 819 | 551.08 |
| 2024-08-27 | optimal | 0.093% | 59 | 525.98 | optimal | 0.093% | 59 | 525.98 | optimal | 0.093% | 59 | 525.98 |
| 2024-09-19 | optimal | 0.097% | 224 | 579.79 | optimal | 0.097% | 224 | 579.79 | optimal | 0.097% | 224 | 579.79 |

| limit (s) | days at the gap | days at the limit | median gap | largest gap | total solve time (s) | mean solve time (s) | sum of objectives | against 1800 s |
|---|---|---|---|---|---|---|---|---|
| 300 | 3 | 9 | 43.609% | inf | 3,165.80 | 263.82 | 2,630.60 | -0.506% |
| 900 | 6 | 6 | 1.714% | inf | 7,417.88 | 618.16 | 2,642.18 | -0.068% |
| 1,800 | 6 | 6 | 1.129% | 43168157.958% | 12,817.80 | 1,068.15 | 2,643.97 | 0.000% |

CVaR-constrained MILP (objective: expected profit):

| date | status 900 | gap 900 | time 900 | objective 900 | threshold 900 | status 1800 | gap 1800 | time 1800 | objective 1800 | threshold 1800 |
|---|---|---|---|---|---|---|---|---|---|---|
| 2024-01-12 | optimal | 0.000% | 621 | 58.79 | 0.00 | optimal | 0.000% | 621 | 58.79 | 0.00 |
| 2024-02-04 | time_limit | 472.072% | 900 | 58.51 | 0.00 | time_limit | 342.843% | 1800 | 57.48 | 0.00 |
| 2024-02-26 | time_limit | 421.485% | 900 | 15.21 | 0.00 | time_limit | 96.373% | 1800 | 15.22 | -0.00 |
| 2024-03-20 | time_limit | 332.430% | 900 | 44.67 | -0.00 | optimal | 0.035% | 1198 | 44.67 | -0.00 |
| 2024-04-13 | time_limit | 596.328% | 900 | 57.99 | 0.00 | time_limit | 197.814% | 1800 | 57.99 | 0.00 |
| 2024-05-06 | optimal | 0.061% | 639 | 706.79 | 367.42 | optimal | 0.061% | 639 | 706.79 | 367.42 |
| 2024-05-28 | optimal | 0.005% | 622 | 834.84 | 382.46 | optimal | 0.005% | 622 | 834.84 | 382.46 |
| 2024-06-20 | time_limit | 36.128% | 900 | 570.02 | 156.37 | optimal | 0.082% | 1373 | 545.11 | 158.16 |
| 2024-07-13 | time_limit | 15.993% | 900 | 527.13 | 79.07 | time_limit | 8.285% | 1800 | 527.16 | 79.07 |
| 2024-08-05 | optimal | 0.000% | 771 | 983.52 | 551.08 | optimal | 0.000% | 771 | 983.52 | 551.08 |
| 2024-08-27 | optimal | 0.000% | 140 | 1,045.69 | 525.98 | optimal | 0.000% | 140 | 1,045.69 | 525.98 |
| 2024-09-19 | optimal | 0.088% | 732 | 1,238.28 | 579.79 | optimal | 0.088% | 732 | 1,238.28 | 579.79 |

| limit (s) | days at the gap | days at the limit | median gap | largest gap | total solve time (s) | mean solve time (s) | sum of objectives | against 1800 s |
|---|---|---|---|---|---|---|---|---|
| 900 | 6 | 6 | 8.041% | 596.328% | 8,926.70 | 743.89 | 6,141.45 | 0.424% |
| 1,800 | 8 | 4 | 0.072% | 342.843% | 13,297.62 | 1,108.13 | 6,115.53 | 0.000% |

Rule applied to the CVaR^max objective: **900 s.** The objective of the constrained problem is not comparable across limits when its threshold moves with CVaR^max.

| limit (s) | CVaR^max, mean time (s) | constrained, mean time (s) | both, mean time per day (s) |
|---|---|---|---|
| 900 | 618.16 | 743.89 | 1,362.05 |
| 1,800 | 1,068.15 | 1,108.13 | 2,176.28 |

#### Formulation changes, risk-neutral MILP at 300 s

| model | days | days at the gap | total solve time (s) | time against unchanged | sum of objectives | sum of bounds | median gap | largest gap | rule 1 | rule 2 | rule 3 | proposed |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| unchanged (v1 formulation, Gurobi defaults) | 12 | 7 | 1,965.73 |  | 9,135.02 | 9,293.52 | 0.099% | 15.822% |  |  |  |  |
| big-M per hour and scenario | 12 | 7 | 1,877.56 | -4.5% | 9,135.02 | 9,284.09 | 0.100% | 12.284% | yes | yes | no | no |
| ordering constraints | 12 | 12 | 1,076.87 | -45.2% | 9,134.51 | 9,140.96 | 0.076% | 0.100% | yes | yes | yes | yes |
| big-M and ordering | 12 | 12 | 1,106.80 | -43.7% | 9,134.60 | 9,141.59 | 0.086% | 0.100% | yes | yes | yes | yes |
| MIPFocus 1 | 12 | 6 | 2,327.46 | +18.4% | 9,135.16 | 9,440.87 | 0.760% | 35.996% | yes | yes | no | no |
| MIPFocus 2 | 12 | 10 | 1,583.18 | -19.5% | 9,134.63 | 9,156.28 | 0.091% | 3.914% | yes | yes | yes | yes |
| MIPFocus 3 | 12 | 10 | 1,611.70 | -18.0% | 9,134.95 | 9,143.30 | 0.094% | 0.257% | yes | yes | yes | yes |

Rule 1: where both models reach the gap, the objectives differ by at most 0.1%. Rule 2: on no day is the objective more than 0.1% below the unchanged model. Rule 3: total solve time at least 10% lower.

Per day: status, solve time, objective, and how many of the 48 hourly bids differ from the unchanged model.

| date | unchanged | big-M per hour and scenario | ordering constraints | big-M and ordering | MIPFocus 1 | MIPFocus 2 | MIPFocus 3 |
|---|---|---|---|---|---|---|---|
| 2024-01-12 | time_li 300 s 325.30 | time_li 300 s 325.30 (0 bids differ) | optimal 134 s 325.30 (0 bids differ) | optimal 144 s 325.30 (0 bids differ) | time_li 300 s 325.30 (0 bids differ) | time_li 300 s 325.30 (0 bids differ) | time_li 300 s 325.30 (0 bids differ) |
| 2024-02-04 | time_li 300 s 477.67 | time_li 300 s 477.67 (0 bids differ) | optimal 186 s 477.67 (0 bids differ) | optimal 183 s 477.63 (1 bids differ) | time_li 300 s 477.75 (4 bids differ) | optimal 218 s 477.63 (1 bids differ) | optimal 218 s 477.59 (1 bids differ) |
| 2024-02-26 | time_li 300 s 370.02 | time_li 300 s 370.02 (0 bids differ) | optimal 160 s 370.02 (1 bids differ) | optimal 148 s 370.02 (0 bids differ) | time_li 300 s 370.02 (0 bids differ) | time_li 300 s 370.02 (0 bids differ) | time_li 300 s 370.02 (0 bids differ) |
| 2024-03-20 | optimal 163 s 495.53 | optimal 148 s 495.53 (0 bids differ) | optimal 75 s 495.53 (0 bids differ) | optimal 77 s 495.53 (0 bids differ) | time_li 300 s 495.53 (0 bids differ) | optimal 105 s 495.53 (0 bids differ) | optimal 119 s 495.53 (0 bids differ) |
| 2024-04-13 | time_li 300 s 380.47 | time_li 300 s 380.47 (0 bids differ) | optimal 226 s 380.47 (0 bids differ) | optimal 243 s 380.47 (0 bids differ) | time_li 300 s 380.47 (0 bids differ) | optimal 254 s 380.47 (0 bids differ) | optimal 294 s 380.47 (0 bids differ) |
| 2024-05-06 | optimal 65 s 805.77 | optimal 44 s 805.77 (0 bids differ) | optimal 31 s 805.66 (3 bids differ) | optimal 34 s 805.74 (2 bids differ) | optimal 112 s 805.77 (0 bids differ) | optimal 39 s 805.74 (2 bids differ) | optimal 65 s 805.74 (2 bids differ) |
| 2024-05-28 | optimal 23 s 921.92 | optimal 22 s 921.92 (0 bids differ) | optimal 17 s 921.92 (0 bids differ) | optimal 16 s 921.92 (0 bids differ) | optimal 25 s 921.92 (0 bids differ) | optimal 21 s 921.92 (0 bids differ) | optimal 22 s 921.92 (0 bids differ) |
| 2024-06-20 | time_li 300 s 816.93 | time_li 300 s 816.93 (0 bids differ) | optimal 151 s 816.90 (2 bids differ) | optimal 160 s 816.93 (0 bids differ) | time_li 300 s 816.93 (0 bids differ) | optimal 199 s 816.93 (0 bids differ) | optimal 150 s 816.93 (0 bids differ) |
| 2024-07-13 | optimal 124 s 774.89 | optimal 72 s 774.89 (0 bids differ) | optimal 37 s 774.89 (0 bids differ) | optimal 42 s 774.89 (0 bids differ) | optimal 280 s 774.89 (0 bids differ) | optimal 61 s 774.54 (1 bids differ) | optimal 54 s 774.89 (0 bids differ) |
| 2024-08-05 | optimal 51 s 1,161.03 | optimal 55 s 1,161.03 (0 bids differ) | optimal 37 s 1,160.65 (3 bids differ) | optimal 32 s 1,160.67 (2 bids differ) | optimal 65 s 1,161.08 (1 bids differ) | optimal 47 s 1,161.04 (2 bids differ) | optimal 42 s 1,161.06 (1 bids differ) |
| 2024-08-27 | optimal 28 s 1,180.88 | optimal 24 s 1,180.88 (0 bids differ) | optimal 15 s 1,180.88 (0 bids differ) | optimal 17 s 1,180.88 (0 bids differ) | optimal 32 s 1,180.88 (0 bids differ) | optimal 27 s 1,180.88 (0 bids differ) | optimal 30 s 1,180.88 (0 bids differ) |
| 2024-09-19 | optimal 12 s 1,424.61 | optimal 11 s 1,424.61 (0 bids differ) | optimal 8 s 1,424.61 (0 bids differ) | optimal 9 s 1,424.61 (0 bids differ) | optimal 13 s 1,424.61 (0 bids differ) | optimal 14 s 1,424.61 (0 bids differ) | optimal 18 s 1,424.61 (0 bids differ) |

#### Supplementary: the CVaR part with the ordering constraints (12 days)

Not in the pre-registration; run after the variants showed what the ordering constraints do for the risk-neutral MILP. Same days, alpha and kappa, at 300 and 900 s, next to the unchanged model.

| problem | model | limit (s) | days | days at the gap | median gap | largest gap | mean solve time (s) | sum of objectives |
|---|---|---|---|---|---|---|---|---|
| CVaRmax | unchanged | 300 | 12 | 3 | 43.609% | inf | 263.82 | 2,630.60 |
| CVaRmax | unchanged | 900 | 12 | 6 | 1.714% | inf | 618.16 | 2,642.18 |
| CVaRmax | unchanged | 1,800 | 12 | 6 | 1.129% | 43168157.958% | 1,068.15 | 2,643.97 |
| CVaRmax | ordering constraints | 300 | 12 | 7 | 0.094% | inf | 220.97 | 2,634.06 |
| CVaRmax | ordering constraints | 900 | 12 | 12 | 0.009% | 0.100% | 320.02 | 2,643.57 |
| CVaR | unchanged | 900 | 12 | 6 | 8.041% | 596.328% | 743.89 | 6,141.45 |
| CVaR | unchanged | 1,800 | 12 | 8 | 0.072% | 342.843% | 1,108.13 | 6,115.53 |
| CVaR | ordering constraints | 300 | 12 | 5 | 0.472% | 37632051.907% | 250.61 | 6,169.46 |
| CVaR | ordering constraints | 900 | 12 | 10 | 0.085% | 37632051.907% | 420.04 | 6,086.77 |

Per day with the ordering constraints: status, solve time, objective, gap.

| date | CVaRmax 300 | CVaRmax 900 | CVaR 300 | CVaR 900 |
|---|---|---|---|---|
| 2024-01-12 | optimal 91 s 0.00 gap 0.000% | optimal 91 s 0.00 gap 0.000% | optimal 133 s 58.79 gap 0.000% | optimal 133 s 58.79 gap 0.000% |
| 2024-02-04 | time_li 300 s 0.00 gap inf | optimal 452 s 0.00 gap 0.000% | time_li 300 s 43.31 gap 452.311% | optimal 349 s 58.51 gap 0.000% |
| 2024-02-26 | time_li 300 s 0.00 gap inf | optimal 409 s 0.00 gap 0.000% | time_li 300 s 15.21 gap 125.379% | optimal 673 s 15.21 gap 0.051% |
| 2024-03-20 | time_li 300 s 0.00 gap 44122.155% | optimal 466 s 0.00 gap 0.000% | time_li 300 s 0.00 gap 37632051.907% | time_li 900 s 0.00 gap 37632051.907% |
| 2024-04-13 | time_li 300 s 0.00 gap inf | optimal 504 s 0.00 gap 0.000% | time_li 300 s 50.37 gap 310.286% | time_li 900 s 57.99 gap 1.909% |
| 2024-05-06 | optimal 239 s 367.32 gap 0.033% | optimal 239 s 367.32 gap 0.033% | optimal 117 s 707.26 gap 0.075% | optimal 117 s 707.26 gap 0.075% |
| 2024-05-28 | optimal 225 s 382.46 gap 0.099% | optimal 225 s 382.46 gap 0.099% | time_li 300 s 834.84 gap 0.243% | optimal 306 s 834.84 gap 0.083% |
| 2024-06-20 | optimal 246 s 158.16 gap 0.000% | optimal 246 s 158.16 gap 0.000% | optimal 242 s 545.11 gap 0.100% | optimal 242 s 545.11 gap 0.100% |
| 2024-07-13 | time_li 300 s 69.56 gap 83.940% | optimal 858 s 79.07 gap 0.100% | optimal 224 s 632.63 gap 0.022% | optimal 255 s 527.13 gap 0.000% |
| 2024-08-05 | optimal 192 s 550.91 gap 0.088% | optimal 192 s 550.91 gap 0.088% | time_li 300 s 993.39 gap 4.094% | optimal 664 s 993.39 gap 0.100% |
| 2024-08-27 | optimal 86 s 525.98 gap 0.018% | optimal 86 s 525.98 gap 0.018% | time_li 300 s 1,045.69 gap 0.702% | optimal 310 s 1,045.69 gap 0.089% |
| 2024-09-19 | optimal 73 s 579.66 gap 0.072% | optimal 73 s 579.66 gap 0.072% | optimal 191 s 1,242.86 gap 0.086% | optimal 191 s 1,242.86 gap 0.086% |

**Reading the pilot.**

- **Risk-neutral time limit: 300 s, by the rule.** With the v1 model, 5 of 12 days stop at 300 s with gaps of
  2 to 16%, but the bids are already the final ones: the summed objective at 300 s is within 0.001% of the
  1,800 s value, and bids change on one day only (4 of 48 hourly bids). The extra time proves the bound. With
  the ordering constraints the question disappears: all 12 days reach the gap within 243 s.
- **Ordering constraints: proposed, by the rule.** For two scenarios with prices a < b in an hour, a purchase
  accepted at b is accepted at a, and a sale accepted at a is accepted at b. The big-M constraints already
  imply this for binary values, so no set of bids is excluded; it only tightens the LP relaxation. Result: all
  12 days at the gap within 300 s (7 of 12 without), 45% less solve time, objectives within 0.1% on every day.
  On 4 days between 1 and 3 of the 48 hourly bids differ from the v1 model's, inside the 0.1% tolerance. So
  "the same solutions" holds in the sense of the stopping rule, not bit for bit.
- **Big-M per hour and scenario: not proposed.** 4.5% faster, below the 10% the rule asks for, and it adds
  nothing on top of the ordering constraints.
- **MIPFocus 2 and 3 pass the rule but are weaker** (10 of 12 days solved, 18 to 20% faster). MIPFocus 1 is
  slower. Combining a parameter with the ordering constraints was not tested, so none is proposed.
- **Better MIP start: nothing to test.** Any quantity-only start has expected profit R(x, scenario mean), and
  x^EV maximizes exactly that, so no other quantity-only start can beat the one already used. A better start
  would have to be price-dependent, which is the search Gurobi does after the start.
- **CVaR time limit: 900 s, by the rule.** With the v1 model the CVaR^max objective at 300 s is 0.5% below its
  1,800 s value and at 900 s 0.07% below. With the ordering constraints (supplementary run) CVaR^max is solved
  on 7 of 12 days at 300 s and on all 12 at 900 s; the constrained problem on 5 and 10. Two days stay unsolved
  at 900 s (2024-03-20 and 2024-04-13).

**Limits of the pilot, stated plainly.**

- A solve stopped at 300 s and continued to 900 s is not bit-identical to a fresh 900 s run. In a check with
  short checkpoints one of two days ended on a different solution within the gap, and the continued runs took
  about 35% longer to reach the gap. The 300 s results are exact. The 900 s and 1,800 s results are valid
  outcomes at those limits and their times are somewhat pessimistic. The preregistration says otherwise; it was
  written before the check.
- The pilot was stopped once at your request (after 8 risk-neutral days) and resumed. It also stopped itself
  once, see the next point.
- **One solve failed a consistency check.** On 2024-03-20 the constrained CVaR problem (v1 model, stopped at
  900 s) returned a solution for which `canonical_bids` found in-sample profits more than 0.01 DKK away from
  the solver's. The check did not print the size. The same day went through on the retry and no other pilot solve failed. See item 6 in Section 4.
- The supplementary CVaR run with the ordering constraints was not pre-registered. It was added because the
  pre-registered CVaR pilot used the v1 model, whose timings do not describe the model now proposed.
- 12 days is a small sample. 5 of them were hard for the v1 model (42%), against 20 to 30% of the test days in
  v1, so the pilot is not obviously too easy, but the test winter may be harder than anything in validation.

## 2. The configuration of the final run

`ml/final_run_config.json`, commit `3cced073f2474fac27f79bbca960880c8cb59f93`:

```json
{
  "name": "final",
  "out_dir": "output/final_run",
  "seed": 42,
  "n_scenarios": 100,
  "consumption_source": "realtime",
  "library_start": "2023-07-01",
  "library_mode": "rolling",
  "centring": "none",
  "mip_gap": 0.001,
  "time_limit": 300,
  "time_limit_cvar": 900,
  "milp_options": {"big_m": "hour", "order_constraints": true, "gurobi_params": {}},
  "alphas": [0.1, 0.2],
  "kappas": [0.25, 0.5, 1.0],
  "cvar_day_step": 3,
  "fallback_on_bid_check": true,
  "stage3_kappas": [0.5, 1.0],
  "stage3_deadline": "<DATE>"
}
```

(The file also has a `comment` key.) Everything not in the file is as in v1: battery constants, split dates,
feature lags, four-year window, `delta` = 1, `epsilon` = 1e-4, MIP starts.

**How the run works.**

| Step | Script | Output in `ml/output/final_run/` |
|---|---|---|
| 1 | `f03_forecasts.py --period test` | `daily_forecasts.parquet`, test days added |
| 2 | `f04_forecast_eval.py --period test` | `results/forecast_eval_test.md` |
| 3 | `f06_scenarios.py --period test` | `scenarios_test.npz` |
| 4 | `f08_imbalance.py --period test` | `imbalance_prices_test.parquet` (the v1 file, hash-checked) |
| 5 | `f09_optimize.py --period test` | `optimization_days/`, one set of files per day and part |
| 6 | `f10_results.py --period test` | `results_test/results.md`, tables as csv, three figures |

- **Resumable.** Forecast days and optimization days already saved are skipped. A day is written under a
  temporary name and renamed when complete. A failed bid check falls back to the bids of x^EV (Section 7.3);
  any other error on a day goes to `failed_days.csv` and the day is tried again on the next start, and a later
  stage does not begin while a day of an earlier stage is missing. `run_final.ps1` writes the results after
  every night from what is saved.
- **Commit and configuration in every output.** Each day table has the columns `git_commit`, `git_dirty` and
  `config_sha256`; each arrays file holds the commit and the whole configuration; csv, md and copied files get
  a `.stamp.json` next to them. `f10_results.py` lists the commits and hashes found in the day files and says
  so if there is more than one.
- **The test period is locked.** A script refuses `--period test` without `--final-run`, and refuses it if
  tracked files have uncommitted changes. So do not edit anything between the nights; if the configuration
  changes after the run has started, the scenarios check in `f09_optimize.py` stops the run.
- **Tested.** Steps 3 to 6 were run end to end on validation days with a trial configuration (20 s limits,
  `ml/final_run_trial_config.json`), including the three figures, and `run_final.ps1 -CheckOnly` passes
  (clean tree, inputs present, Gurobi license valid to 2027-01-27 and large enough) as of commit `58a328a`;
  since the stage 3 date became a requirement it refuses until the date is filled in (Section 7.4). Steps 1 and 2
  ran for the pre-test days and the validation period.
- **Keep the PC free during the run.** A MILP that stops at the time limit returns what the solver reached in
  that time, so other load changes results.

## 3. Time estimate (Step 5)

### Time estimate from the pilot

Written by `ml/final/f11_time_estimate.py`. "pilot" is the mean time per pilot day times the number of days;
"worst case" is every MILP at its time limit. A night is 10 hours.

| part | model | limit (s) | pilot: s per day | pilot (h) | worst case (h) | pilot (nights) | worst case (nights) |
|---|---|---|---|---|---|---|---|
| risk-neutral, 363 days | unchanged model | 300 | 163.8 | 16.5 | 30.2 | 1.7 | 3.0 |
| risk-neutral, 363 days | unchanged model | 900 | 404.1 | 40.7 | 90.8 | 4.1 | 9.1 |
| risk-neutral, 363 days | unchanged model | 1,800 | 584.1 | 58.9 | 181.5 | 5.9 | 18.1 |
| risk-neutral, 363 days | ordering constraints | 300 | 89.7 | 9.0 | 30.2 | 0.9 | 3.0 |
| CVaR stage 2: 6 configurations on 121 days | unchanged model | 900 | 4,487.5 | 150.8 | 242.0 | 15.1 | 24.2 |
| CVaR stage 3: kappa 0.5 and 1, both alpha, on the other 242 days | unchanged model | 900 | 3,628.8 | 243.9 | 363.0 | 24.4 | 36.3 |
| CVaR a) 6 configurations on 121 days | unchanged model | 900 | 4,487.5 | 150.8 | 242.0 | 15.1 | 24.2 |
| CVaR b) 6 configurations on 363 days | unchanged model | 900 | 4,487.5 | 452.5 | 726.0 | 45.2 | 72.6 |
| CVaR c) kappa 0.5 and 1, both alpha, on 363 days | unchanged model | 900 | 3,628.8 | 365.9 | 544.5 | 36.6 | 54.5 |
| CVaR stage 2: 6 configurations on 121 days | unchanged model | 1,800 | 6,967.0 | 234.2 | 484.0 | 23.4 | 48.4 |
| CVaR stage 3: kappa 0.5 and 1, both alpha, on the other 242 days | unchanged model | 1,800 | 5,687.8 | 382.3 | 726.0 | 38.2 | 72.6 |
| CVaR a) 6 configurations on 121 days | unchanged model | 1,800 | 6,967.0 | 234.2 | 484.0 | 23.4 | 48.4 |
| CVaR b) 6 configurations on 363 days | unchanged model | 1,800 | 6,967.0 | 702.5 | 1,452.0 | 70.3 | 145.2 |
| CVaR c) kappa 0.5 and 1, both alpha, on 363 days | unchanged model | 1,800 | 5,687.8 | 573.5 | 1,089.0 | 57.4 | 108.9 |
| CVaR stage 2: 6 configurations on 121 days | ordering constraints | 300 | 1,536.2 | 51.6 | 80.7 | 5.2 | 8.1 |
| CVaR stage 3: kappa 0.5 and 1, both alpha, on the other 242 days | ordering constraints | 300 | 1,246.9 | 83.8 | 121.0 | 8.4 | 12.1 |
| CVaR a) 6 configurations on 121 days | ordering constraints | 300 | 1,536.2 | 51.6 | 80.7 | 5.2 | 8.1 |
| CVaR b) 6 configurations on 363 days | ordering constraints | 300 | 1,536.2 | 154.9 | 242.0 | 15.5 | 24.2 |
| CVaR c) kappa 0.5 and 1, both alpha, on 363 days | ordering constraints | 300 | 1,246.9 | 125.7 | 181.5 | 12.6 | 18.1 |
| CVaR stage 2: 6 configurations on 121 days | ordering constraints | 900 | 2,478.3 | 83.3 | 242.0 | 8.3 | 24.2 |
| CVaR stage 3: kappa 0.5 and 1, both alpha, on the other 242 days | ordering constraints | 900 | 1,993.4 | 134.0 | 363.0 | 13.4 | 36.3 |
| CVaR a) 6 configurations on 121 days | ordering constraints | 900 | 2,478.3 | 83.3 | 242.0 | 8.3 | 24.2 |
| CVaR b) 6 configurations on 363 days | ordering constraints | 900 | 2,478.3 | 249.9 | 726.0 | 25.0 | 72.6 |
| CVaR c) kappa 0.5 and 1, both alpha, on 363 days | ordering constraints | 900 | 1,993.4 | 201.0 | 544.5 | 20.1 | 54.5 |

Weights of the CVaR configurations relative to the one the pilot ran (v1 mean solve times, 121 days, 300 s limit):

| configuration | weight |
|---|---|
| CVaR^max, alpha 0.10 | 1.00 |
| CVaR^max, alpha 0.20 | 0.92 |
| constrained, alpha 0.10, kappa 0.25 | 0.60 |
| constrained, alpha 0.10, kappa 0.5 | 0.69 |
| constrained, alpha 0.10, kappa 1 | 1.00 |
| constrained, alpha 0.20, kappa 0.25 | 0.55 |
| constrained, alpha 0.20, kappa 0.5 | 0.66 |
| constrained, alpha 0.20, kappa 1 | 0.93 |

Mean solve time in the pilot of the configuration it ran (alpha 0.10, kappa 1), seconds:

| model | limit (s) | CVaR^max | constrained | CVaR^max solved | constrained solved | days |
|---|---|---|---|---|---|---|
| unchanged model | 900 | 618 | 744 | 6 | 6 | 12 |
| unchanged model | 1,800 | 1,068 | 1,108 | 6 | 8 | 12 |
| ordering constraints | 300 | 221 | 251 | 7 | 5 | 12 |
| ordering constraints | 900 | 320 | 420 | 12 | 10 | 12 |

**The final run with the configuration as it stands** (ordering constraints, 300 s and 900 s):

| Part | Estimate from the pilot | If every MILP runs to its limit |
|---|---|---|
| Forecasts for the test period, 363 refits | 0.8 h (7.6 s per refit measured for the largest window) | the same |
| Forecast evaluation, scenarios, imbalance prices | minutes | minutes |
| PF, D, EV and risk-neutral S on 363 days | 9.0 h | 30.3 h |
| Results: all tables, numbers and figures | about a minute | the same |

| CVaR option | CVaR part | Whole run | Nights of 10 h | Nights if every MILP runs to its limit |
|---|---|---|---|---|
| a) 6 configurations on 121 days | 83 h | 93 h | **10** | 28 |
| b) 6 configurations on 363 days | 250 h | 260 h | **26** | 76 |
| c) alpha 0.10 and 0.20 with kappa 0.5 and 1, on 363 days | 201 h | 211 h | **22** | 58 |

With the CVaR limit at 300 s instead (one key, `time_limit_cvar`): a) 7 nights, b) 17, c) 14. At 300 s the
pilot solved CVaR^max on 7 of 12 days and the constrained problem on 5 of 12, so about half of the CVaR
results would again come from unsolved problems, as in v1.

How far to trust these numbers:

- The risk-neutral estimate rests on 12 measured days with the final model. The CVaR estimates rest on one
  measured configuration (alpha 0.10, kappa 1) on 12 days; the other five are scaled with v1 weights that were
  measured at a 300 s limit, where the hard days were cut off. Read the CVaR column as a rough size, not a
  forecast.
- The honest range is between the two right-hand columns. If the test winter is harder than validation, the
  run moves towards the worst case.
- `f09_optimize.py` prints its own estimate at every start, from the days already finished. After the first
  CVaR night that number is better than anything here.

**Superseded by the three stages of Section 7.2.** What I recommended before: **option a.** It is the only option that fits in about two weeks of nights, it keeps the
CVaR part comparable with v1 in design, and the risk-neutral results, which carry the main conclusion, are on
all 363 days in every option. Option c drops kappa 0.25, the mildest setting, to buy three times the days at
twice the cost of a. If the CVaR conclusions matter more to the thesis than I assume, c is the better use of
22 nights than b is of 26.

**Diagnostics and figures the thesis uses**, all produced by `f10_results.py` in about a minute:

| Thesis item | Was produced by | Final run |
|---|---|---|
| Table `tab:tuning` | `params_tuned.json` | `results/forecast_eval_test.md` |
| Table `tab:forecast`, forecast DM test, bias | `04`, `19_mac_checks.py` | `f04_forecast_eval.py` and `results.md` |
| Table `tab:coverage`, CRPS, interval width, library facts | `07`, `18`, `19` | `results.md`; the validation row from `validation/scenario_design.md` |
| Table `tab:profit`, cumulative differences | `10`, `16`, `18` | `results.md` |
| Profit DM tests (L = 0, 5, 7), autocorrelations | `18` | `results.md`, plus a sign test |
| Table `tab:battery-use` | `18` | `results.md` |
| Table `tab:vss`, gaps, time-limit days | `10`, `16`, `18` | `results.md` |
| Price-dependent bids, day classification | `12`, `16`, `18` | `results.md` |
| CVaR tables, repair and imbalance per configuration | `18` | `results.md` |
| Figures `cumulative_profit`, `daily_profit_by_strategy`, `risk_return_frontier` | `20_thesis_figures.py` | `results_test/figures/` |
| Figures 1 and 2 (bagging/boosting, tree growth), data-exploration figures | not from the pipeline | unchanged |

Not carried over: diagnostic 11 (hourly bias figure, not in the thesis), 15 and 16 (the recentred run, which
has no counterpart in a run with one scenario design), 17 (the tight-gap check; with the ordering constraints
every pilot day reaches the gap, so its question is mostly gone, and it was not tested under the new
configuration), 21 to 23 (reports on v1). The label placement in `risk_return_frontier` is simple; if labels
overlap on the final data, re-rendering a figure from the saved day files changes no result.

## 4. What else could be wrong (Step 6)

| # | Item | Verdict | Reason |
|---|---|---|---|
| 1 | Terminal rule: every day starts at e_init and must end at or above it, in every scenario | Leave, limitation | The thesis states it and why an exact end state would kill price-dependent bids. Days are independent, which the whole evaluation relies on. No carry-over means profits are understated for every strategy alike |
| 2 | Energy above e_init at the end of the day is worth zero | Leave, limitation, now measured | `f10_results.py` reports per strategy the days that end above e_init, the MWh left, and that energy at the day's mean price as a share of profit, so the thesis can give the size |
| 3 | Simultaneous charging and discharging | Leave, limitation | Allowed in all models, only pays at negative prices, counted and reported (at most 247 of 8,712 hours in v1). Forbidding it needs 2,400 more binaries in the MILP. It favours all strategies in the same hours |
| 4 | Repair and imbalance settlement | Not a problem | Code matches the thesis (audit Part 3). The imbalance file is the v1 file, hash-checked, so nothing changes through a new download. v1 had 0 repaired risk-neutral days and 4 CVaR day-configurations |
| 5 | Always-accepted bids get an unlimited price | Not a problem, keep | A choice the thesis describes. It matters on days where the actual price falls outside the scenario range, where a range-edge price would reject the bid |
| 6 | `canonical_bids` check failed once in the pilot | Fixed (Section 7.3) | One pilot solve, on a problem stopped at the limit far from solved, and not on the retry. In the final run such a day is logged in `failed_days.csv` and retried on the next start, and the message now prints the size. If a day fails every time it is missing from the results and must be reported. I did not loosen the 0.01 DKK tolerance without knowing the size |
| 7 | Clock-change days | Not a problem | Dropped as delivery days (2 in the test year), their prices still feed the following days, naive forecast defined in UTC. All stated in the thesis |
| 8 | Missing hour-2 values after a 23-hour day | Not a problem | 480 price-feature values, left missing for LightGBM. The load features add 19 each (Section 1.1); the thesis table of missing values needs the new counts |
| 9 | 100 scenarios | Leave, limitation | With alpha 0.10 the in-sample CVaR rests on 10 scenarios. The seed table (Section 1.3) shows the sampling noise in CRPS is 0.2 to 0.5 DKK/MWh, enough to change which design the rule picks. More scenarios mean 48 binaries each and slower MILPs |
| 10 | One seed (42) for Optuna, LightGBM and the scenario draws | Leave, limitation, now measured | Another LightGBM seed moves an hourly forecast by 24 DKK/MWh at the same MAE (Section 1.2). Single days depend on the seed; the totals over 363 days are what the thesis should lean on |
| 11 | EV strategy | Decided: centring stays none (Section 7.1) | With no centring (the rule's choice) EV differs from D, as in v1, and stays a strategy of its own: the thesis text on EV as a mean correction of the median forecast stands. With mean centring EV is D on every day; the EV row, the sentence at lines 913-921 and the paragraph at 1192-1202 would go, and VSS would be measured against D's schedule |
| 12 | Library includes validation residuals | Leave, limitation | Hyperparameters were chosen on validation, so those residuals are slightly small. Stated in the thesis. With the rolling library the test residuals enter too, which are honest out-of-sample errors |
| 13 | Validation was used several times | State in the thesis | Tuning, library start, centring and the solver settings were all chosen on the same 273 days. The test year is still untouched by every choice |
| 14 | Rolling library changes a thesis sentence | Fix in the text | Lines 973-976 say the library holds only residuals from before the test period. With the rolling library it holds every residual up to d-1 |
| 15 | Results at the time limit depend on the machine | Leave, limitation | A MILP stopped at the limit is not reproducible to the last bid. The day files are the record. With the ordering constraints far fewer risk-neutral days should stop at the limit |
| 16 | Archived real-time load may differ from first publication | Leave, limitation | Section 1.1. Same status as the archived wind and solar forecasts (audit item 1d) |
| 17 | The d-1 morning load is not used | Leave | Real-time load up to about 11:00 on d-1 exists at the deadline and could help. Your brief fixed d-2 and d-7, and using part of a day needs a new feature design |
| 18 | DM test when most daily differences are zero | Addressed | `f10_results.py` adds a sign test on the days that differ, next to the DM statistics |
| 19 | `README.md`, `check_setup.py`, `make_package.py`, `collect_results.py` | Not a problem | The README has a section on the final run. The other three belong to the Mac-to-Windows workflow of v1 and are not used; `check_setup.py` solves a test day with v1 inputs and should not be run now |
| 20 | Step 01's availability check passed the settlement data | Fixed | The real-time features have their own rule. The v1 rule is kept for reproducing v1 and marked as too optimistic |

**Code against thesis text, still to change in the text** (none of it needs code):

- 300 s for all MILPs (lines 1433-1435, 1802): now 300 s and 900 s.
- The formulation section does not have the ordering constraints.
- Consumption paragraph (lines 871-891) and the data table: the look-ahead is gone; the 60-day comparison
  becomes the motivation for the change or is dropped.
- The 19 corrections listed at the end of `thesis_audit.md` (rounding slips, the Sioshansi 85%, missing
  discussion section, title page and others) are independent of the rerun and still open, apart from the ones
  already fixed in `main.tex` since the audit.

## 5. What changes in the thesis

**Changes** (every number that depends on the forecast, the scenarios or a MILP):

- Abstract and resume: every result figure.
- Data: table of sources (consumption row), table of features (names of the two features), missing-value
  counts (5 becomes 19 for the load features).
- Methodology: the consumption paragraph, the tuning table (all eight values, 2,013 trees, validation MAE
  138.5), the scenario section (rolling library, start 2023-07-01, the selection table and its numbers,
  centring as a compared option), the MILP section (ordering constraints, time limits), and the CVaR-days
  paragraph if you pick option b or c.
- Section 5: `tab:forecast` (validation row: MAE 134.6, RMSE 187.9), the DM statistics, the bias, `tab:coverage`
  (validation row from the chosen variant: 50.0%, 79.9%, 89.8%, CRPS 99.0) and all test rows.
- Section 6: `tab:profit`, `tab:battery-use`, `tab:vss`, every DM statistic, all three figures, the CVaR
  paragraphs, the summary.
- **Structure of Section 6.** v1 reports "original" and "recentred" side by side. The final run has one
  design. With the rule's choice (uncentred) the subsection "Why the original scenarios lose" may be needed
  again in some form, if the bias hurts as it did in v1; that is a result, not something to decide now. The
  recentred rows and columns of the three tables and two figures have no counterpart in the final run. If you
  keep any v1 number, label it as v1 (other forecast inputs).

**Stays as it is:**

- Sections 1 and 2, and all of the methodology that describes models (boosting, LightGBM, the battery model,
  the bidding MILP apart from the added constraints, CVaR, repair, VSS and EVPI, the tests).
- Periods and day counts (1,089 / 273 / 363, the nine dropped days), the price statistics table, the price
  and wind/solar features, the naive forecast and its numbers (183.4 and 259.7 on validation; 243.0 and 376.9
  on test).
- Perfect foresight (it depends on actual prices only). Its profit, cycles and simultaneous hours stay. The
  deterministic strategy changes, so every ratio "relative to D" changes, including perfect foresight's.
- The imbalance prices and their description.
- Figures 1 and 2.

## 6. Commits

| Commit | What |
|---|---|
| `adeec0d` | v1 frozen as `ml/output_v1/` |
| `e13bc78` | real-time load, run configuration switch, pre-registered rules |
| `fc609f4` | retuned hyperparameters, MILP options with v1 defaults |
| `2a7de77` | final-run scripts |
| `dea0262` | validation results: forecast, scenario design, seed check |
| `58a328a` | solver pilot, time estimate, the configuration before the three changes |
| `2664f2c`, `281b22a` | this plan, first version |
| `365bc60` | preregistration: Amendments 1 to 3, before the centring check was run |
| `3cced073f2474fac27f79bbca960880c8cb59f93` | **the configuration of the final run**; centring check, three stages, fallback |

This file is committed in the commit after `3cced07`. If you change the configuration (centring, CVaR option,
CVaR time limit), commit the change before starting; the run records whatever commit and configuration hash it
was started from.

## 7. Three changes before the run (2026-10-08)

Made at your instruction after the first version of this plan. Nothing was run on the test period. The three
rules are Amendments 1 to 3 of `validation/preregistration.md`, committed in `365bc60` before the centring check
was computed.

### 7.1 Centring, decided by validation profit

The amendment, as you worded it: the CRPS rule chose the design by CRPS alone, the bids depend mainly on the
scenario mean, and the uncentred mean is 27 DKK/MWh below the actual price on validation against 4 for the point
forecast; the v1 test results showed this bias cost profit, and the amendment is made with that knowledge. Rule:
run D and EV with the chosen design on all 273 validation days; if EV's total realized profit is below D's, set
centring = mean with the same library; otherwise keep none.

One disclosure on the order of things: the trial runs of the pipeline had solved four validation days before the
amendment, and their profits were printed in a trial table. They played no part; the amendment states this.

### Centring decided by the validation profit of EV against D

Written by `ml/final/f05b_centring_check.py`, after Amendment 1 of `preregistration.md` was committed. Validation
period, 273 days. Scenarios: no centring, rolling library from 2023-07-01, 100 scenarios, seed 42. D is
the dispatch LP on the point forecast, EV on the scenario mean; both settled on the actual prices. DKK.

| season | days | total D | total EV | EV / D | sum EV - D | days EV > D | days EV < D | days EV = D | PF / D |
|---|---|---|---|---|---|---|---|---|---|
| all | 273 | 248,450.4749 | 256,586.3259 | 1.0327 | 8,135.8511 | 151 | 115 | 7 | 1.2546 |
| January-February | 60 | 15,050.3984 | 11,089.0645 | 0.7368 | -3,961.3339 | 18 | 42 | 0 | 1.5881 |
| March-September | 213 | 233,400.0764 | 245,497.2614 | 1.0518 | 12,097.1849 | 133 | 73 | 7 | 1.2331 |

EV and D have the same schedule on 7 of 273 days.

Diebold-Mariano on the daily difference EV - D (uniform window; negative means EV earns less):

| season | N | mean EV - D per day | L | DM | p two-sided | variance <= 0 |
|---|---|---|---|---|---|---|
| all | 273 | 29.8017 | 0 | 3.2867 | 0.0010 | no |
| all | 273 | 29.8017 | 7 | 1.9165 | 0.0553 | no |
| January-February | 60 | -66.0222 | 0 | -3.7421 | 0.0002 | no |
| January-February | 60 | -66.0222 | 7 | -3.9158 | 0.0001 | no |
| March-September | 213 | 56.7943 | 0 | 5.8333 | 0.0000 | no |
| March-September | 213 | 56.7943 | 7 | 4.5247 | 0.0000 | no |

The scenario mean next to the point forecast, DKK/MWh:

| season | centre | MAE | RMSE | bias (centre - actual) |
|---|---|---|---|---|
| all | point forecast | 134.60 | 187.92 | 4.00 |
| all | scenario mean | 136.79 | 187.16 | -27.28 |
| January-February | point forecast | 94.36 | 124.92 | 9.83 |
| January-February | scenario mean | 103.31 | 133.98 | -34.38 |
| March-September | point forecast | 145.94 | 202.15 | 2.35 |
| March-September | scenario mean | 146.22 | 199.60 | -25.28 |

**Rule:** EV's total profit (256,586.33) is not below D's
(248,450.47), so **centring = none**.

Validation scores of the two centrings with this library (from `scenario_design.csv`; widths and CRPS in DKK/MWh,
bias is scenario mean minus actual price):

| centring | season | days | crps | cov_50 | cov_80 | cov_90 | bias | width_50 | width_80 | width_90 |
|---|---|---|---|---|---|---|---|---|---|---|
| none | all | 273 | 98.99 | 50.0% | 79.9% | 89.8% | -27.28 | 210.70 | 456.39 | 629.77 |
| none | Nov-Feb | 60 | 75.90 | 63.6% | 88.7% | 96.5% | -34.38 | 225.90 | 485.32 | 671.57 |
| none | Mar-Oct | 213 | 105.50 | 46.1% | 77.4% | 87.9% | -25.28 | 206.42 | 448.24 | 618.00 |
| mean | all | 273 | 100.44 | 50.4% | 81.1% | 90.7% | 4.00 | 210.70 | 456.39 | 629.77 |
| mean | Nov-Feb | 60 | 74.95 | 64.6% | 91.0% | 97.8% | 9.83 | 225.90 | 485.32 | 671.57 |
| mean | Mar-Oct | 213 | 107.63 | 46.4% | 78.3% | 88.7% | 2.35 | 206.42 | 448.24 | 618.00 |

**Result: centring = none.** `"centring"` in the configuration is unchanged. Since the rule did not pick mean
centring, the scores of that variant are not needed for the thesis; they are in the last table above for
reference.

What the table says beyond the rule:

- **EV beats D on the validation total, by 3.3%**, and on 151 days against 115. The bias of -27 DKK/MWh did not
  cost profit there; from March to September it helped (+5.2%).
- **In January and February it is the other way round: EV earns 26% less than D**, on 42 of 60 days, and the
  difference is significant (p < 0.001). This is the season in which v1 lost on the test year.
- The validation total is carried by the other seven months because that is where the money is (233,400 of
  248,450 DKK for D). The test year has four winter months with a third of the days.
- So the validation evidence does not say the uncentred design is safe in winter. It says the rule you set is
  met. If S and EV lose to D in the test winter again, the thesis has this table to show that validation pointed
  both ways by season.
- EV stays a strategy of its own in the thesis (it has the same schedule as D on only 7 of 273 validation days).

### 7.2 Three stages, and when stage 3 stops

| Stage | What | Days | MILPs per day |
|---|---|---|---|
| 1 | PF, D, EV and risk-neutral S | all 363 | 1 |
| 2 | all six CVaR configurations (alpha 0.10 and 0.20, kappa 0.25, 0.5 and 1) | every third day, 121 | 8 |
| 3 | kappa 0.5 and 1 for both alphas | the other 242 | 6 |

- Each stage is finished before the next starts: `f09_optimize.py` does not begin a stage while a day of an
  earlier stage is missing. The stages are behind the configuration keys `stage3_kappas` and `stage3_deadline`;
  without them the script runs stages 1 and 2 only, as before.
- **Reporting.** `f10_results.py` reports stage 2 on its own (six configurations, 121 days; it says so in the
  heading if stage 2 is not complete). If every day of the period has its CVaR day file, it adds a second set of
  tables: kappa 0.5 and 1 on all 363 days, with files named `*_all_days*`. If stage 3 is not complete it prints
  "Not run to completion, so not reported" with the count of days saved, and no number from those days. The
  figures use stage 2.
- **Stopping rule**, in Amendment 2: "Stage 3 runs until it is complete or until <DATE>, whichever comes first;
  if not complete by then, it is not reported." The date is the last calendar day on which a stage 3 day is
  started. **It is still the placeholder.**
- Stage 3 has two CVaR^max problems and four constrained problems per day. Kappa 0.25 is not run on those days.

**Time estimate per stage** (pilot-based, and if every MILP runs to its limit; nights of 10 hours):

| Stage | Hours | Nights | Hours, every MILP at its limit | Nights, every MILP at its limit |
|---|---|---|---|---|
| Forecasts for the test period, scenarios | 0.8 | | 0.8 | |
| 1: risk-neutral, 363 days | 9.0 | 1 | 30.3 | 3 |
| 2: six configurations, 121 days | 83.3 | 8 to 9 | 242.0 | 24 |
| 3: kappa 0.5 and 1, 242 days | 134.0 | 13 to 14 | 363.0 | 36 |
| All three | 227 | **23** | 636 | 64 |

- Stages 1 and 2 together are about 10 nights; they are the results the thesis needs in any case.
- Stage 3 adds about 13 to 14 nights. The same caution as in Section 3 applies: the CVaR numbers rest on one
  measured configuration and v1 weights, so set the date with room, or by what you can afford and accept that
  stage 3 may then not be reported.
- After the first CVaR night, `f09_optimize.py` prints its own estimate from the finished days at every start.
  But the date has to be fixed before the run starts, so it cannot wait for that.

### 7.3 A day whose bids fail the consistency check

Amendment 3. With `"fallback_on_bid_check": true` every MILP goes through `battery_models.solve_bidding_safe`:

1. If `canonical_bids` rejects the solution, the size of the mismatch is logged.
2. The MILP is solved once more with Gurobi `Seed = 1` (a full solve, up to the time limit).
3. If the check fails again, the quantity-only bids of x^EV are used for that MILP. Its status in the day file is
   `fallback`, with the columns `fallback`, `check_failures` and `check_mismatch`.

- No day is left out, and a fallback day is saved like any other.
- **For a CVaR configuration the fallback bids need not satisfy the CVaR constraint.** x^EV is the risk-neutral
  quantity-only schedule. A fallback of CVaR^max sets the threshold from the CVaR that x^EV reaches. This is what
  you asked for; it means a fallback day under a CVaR configuration is a risk-neutral day in disguise, which is
  why the results list them.
- `f10_results.py` has a section "Fallback days": per strategy and configuration the number of MILPs, how many
  failed the check at least once, the largest mismatch, the number of fallback days and their dates.
- **Test** (`f09b_fallback_test.py`, validation day 2024-08-27, trial configuration): the check was forced to fail
  for every solver solution. All 9 MILPs of the day (risk-neutral, two CVaR^max, six constrained) were solved
  twice and then fell back. The script asserts that the risk-neutral fallback bids are x^EV with unlimited
  prices, that S and every CVaR configuration then earn exactly the EV profit (3,115.53 DKK), and that both day
  tables are complete. It passed.
- The check itself and its 0.01 DKK tolerance are unchanged. Other errors on a day (not this check) are still
  written to `failed_days.csv` and the day is tried again on the next start.

### 7.4 State of the code

- Trial of the three stages on four validation days with 20 s limits (two stage 2 days, two stage 3 days): all
  eight day files saved, no failure. `f10_results.py` on that trial printed "not reported" for stage 3 when counted
  against the whole period, and both sets of CVaR tables when the four days were declared the period (a trial
  switch that the script refuses for the test period).
- **Pre-flight check** (`run_final.ps1 -CheckOnly`, commit `3cced07`): **refuses to start**, as intended, with
  "stage3_deadline in ml\final_run_config.json is '<DATE>', not a date (YYYY-MM-DD)". It also checks that
  `preregistration.md` states the same date. The success path of that check was tested on example values, not by
  a full run of the script, because the script stops at uncommitted changes first.
- v1 behaviour: the three new keys default to off in `config.py`, and `BidCheckError` is an `AssertionError`, so
  the numbered scripts behave as before.

## 8. Unattended run (2026-10-08)

- **Stage 3 date: 2026-11-06**, in the configuration and in Amendment 2 of the preregistration (commit `9bfaa45`).
  The configuration file now has SHA-256 `0ecae1189bcc6f9723b99c35f5033ec271c619a76d7f12a9a6fbfb96a5103165`.
- **The run is started from commit `2d8b492b5e3133abb9d7a8799fbb3506d7a19181` or the commit that adds this
  section**; the day files record which. `run_final.ps1 -CheckOnly` passes on `2d8b492`.
- `run_final.ps1` without `-Hours` runs until stage 3 is complete or 2026-11-06 has passed, writes the results
  and stops. It blocks sleep for as long as it runs, logs everything the window shows to
  `logs/console_<start>.log`, and tries a day that raised an error up to three times.
- **Stopping is safe, by test** (`f09c_interrupt_test.py`, validation trial): Ctrl+C in the middle of a day and a
  killed process in the middle of a CVaR day each lost only the day being solved. The finished day files were
  unchanged byte for byte, no temporary file was left, and the next start continued with the interrupted day.
- On the Desktop: `START elpris-kørsel.bat`, `STATUS elpris-kørsel.bat` and `SÅDAN PASSER DU KØRSLEN.txt`
  (copies in `desktop_files/`). `status_final.ps1` is read-only.
- **Windows Update is not paused.** It needs the Settings app or administrator rights; see the hand-over message.
