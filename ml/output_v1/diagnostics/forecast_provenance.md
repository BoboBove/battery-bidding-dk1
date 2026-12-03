# Was `daily_forecasts.parquet` produced by the current steps 01 and 03?

**Yes. Same model and same features.** Refitting five test days with the current step 03 code on the current
`features.parquet` reproduces the saved forecasts exactly: the difference is 0.0 DKK/MWh in all 120 hours, not
just small. The current step 01 rebuilds `features.parquet` byte for byte from the raw data. The edits made to
steps 01 and 03 after the forecasts were saved concern only the seasonal naive forecast, which is a baseline
and not a model feature. The thesis description of the feature set matches the results.

Checked on 2026-10-03 on the Windows PC (Python 3.11.9, lightgbm 4.7.0, pandas 2.2.3, numpy 2.2.4). No output
of the pipeline was overwritten: step 01 wrote its rebuilt file to a temporary folder, and the refits were kept
in memory. All prices are DKK/MWh.

## a) What the files show

File dates (modified time as kept from the Mac):

| Time | File | What it means |
|---|---|---|
| 2026-07-31 23:51 | `data/spotprices.parquet`, `data/production_consumption.parquet` | raw data |
| 2026-09-26 19:42 | `data/wind_solar_forecasts.parquet` | raw data |
| 2026-09-26 19:43 | `ml/02_tune.py` | |
| 2026-09-26 19:57 | `ml/output/params_tuned.json` | tuning finished |
| 2026-09-27 00:06:04 | `ml/output/daily_forecasts.parquet` | forecasts finished |
| 2026-09-27 00:06:23 | `ml/output/library_selection_val.csv` | step 04b |
| 2026-09-27 00:06:48 | `ml/01_build_features.py`, `ml/03_daily_forecasts.py`, `ml/04_evaluate_forecast.py` | all three edited in the same second, after the forecasts |
| 2026-09-27 00:06:59 | `ml/output/features.parquet` | step 01 run again |
| 2026-09-27 00:07:06 | `ml/config.py` | last edit |
| 2026-09-27 00:07:10 to 00:07:16 | `forecast_test_week.png`, `residual_library.parquet`, `scenarios_test.npz`, `scenario_calibration.png`, `imbalance_prices_test.parquet` | steps 04 to 08 run again |

So the three scripts were edited 44 seconds after the forecasts were written, and step 03 was not run again
afterwards. That is what raised the question.

What the edit was:

- **Columns.** The saved file has `date, hour, split, price, naive, forecast`. The current step 03 writes
  `date, hour, split, price, forecast` (line 46: `target[["date", "hour", "split", "price"]]`). So the old step
  03 also copied `naive` from `features.parquet` into its output, and the current one does not. Apart from that
  column the file is what the current step 03 would write: the same 1,545 days (2021-07-01 to 2025-09-30, the
  earliest library candidate to the end of the test period; 909 train, 273 validation, 363 test days), in the
  same row order, 37,080 rows.
- **The current step 04 is written for exactly this change.** It drops a `naive` column from the forecasts if
  there is one (`.drop(columns="naive", errors="ignore")`) and takes `naive` from `features.parquet`, with the
  comment "The naive forecast comes from step 1, where it is defined".
- **The naive forecast was redefined in step 01.** The `naive` column saved in `daily_forecasts.parquet` equals
  the price at the same hour on the previous calendar day in Danish time on all 36,888 rows that have a
  previous 24-hour day. The `naive` column in the current `features.parquet` is the price 24 UTC hours earlier
  (`df["price"].shift(24)`, with a comment in step 01 explaining why: it "always exists, also on the day after
  the 23-hour daylight-saving day"). The two definitions differ on 20 of 37,080 rows, all in hours 0-2 of the
  8 days that follow a clock change (2021-11-01, 2022-03-28, 2022-10-31, 2023-03-27, 2023-10-30, 2024-04-01,
  2024-10-28, 2025-03-31), by up to 300.78. Five of those rows are in the test period.
- `naive` is not in `config.FEATURES` (114 features), so the model never saw it under either definition.

Other things that still show the old state:

- `params_tuned.json` (written before the edit): `seed` 42, 2,562 trees, validation MAE 138.34993136. The
  current step 03 reads the parameters and the tree count from this file. One model fitted here on the train
  split of the current `features.parquet` with these parameters and 2,562 trees has validation MAE
  138.34993137. So the features used for tuning are the current features too.
- The compiled `config` left in the Mac folder (`__pycache__/config.cpython-313.pyc`) was compiled from a
  `config.py` of 7,205 bytes modified 2026-09-27 00:07:07, which is the current file. No older compiled
  version of any module is left. Scripts that are run directly leave no compiled file, so there is no old copy
  of step 01 or 03 to read.
- `README.md` describes the feature set and the daily refit as the current code does them. It was last edited
  on the Mac at 00:33, after the edit, so it says nothing about the earlier state.
- All parquet files were written with the same library versions (pandas 2.2.3, pyarrow 25.0.0).

There is no older copy of step 01 or step 03 anywhere in the folder, the zip or the backup, so the old logic is
inferred from the `naive` column and from the results below, not read.

## b) `features.parquet` against the current step 01

The current `01_build_features.py` was run unchanged on the raw data in `data/` (1.5 seconds, no download),
with only its output file pointed at a temporary folder.

| Check | Result |
|---|---|
| Shape | 50,136 rows x 120 columns in both |
| Column names, order and types | equal |
| The 5,815,776 numeric values (price, naive, 114 features) | 0 differ; largest absolute difference 0.0; missing values in the same places |
| `HourUTC`, `HourDK`, `date`, `split` | equal |
| SHA-256 of the rebuilt file against the saved file | equal: the files are byte-identical |

The comparison covers every date. The handful asked for, value by value (24 rows x 116 values per date):

| Date | Split | Values | Missing in both | Differ | Largest difference |
|---|---|---|---|---|---|
| 2021-07-01 | train | 2,784 | 24 | 0 | 0.0 |
| 2023-01-01 | train | 2,784 | 0 | 0 | 0.0 |
| 2024-10-15 | test | 2,784 | 0 | 0 | 0.0 |
| 2024-10-28 | test | 2,784 | 0 | 0 | 0.0 |
| 2024-12-10 | test | 2,784 | 0 | 0 | 0.0 |
| 2025-02-05 | test | 2,784 | 0 | 0 | 0.0 |
| 2025-03-31 | test | 2,784 | 27 | 0 | 0.0 |
| 2025-05-20 | test | 2,784 | 0 | 0 | 0.0 |
| 2025-08-12 | test | 2,784 | 0 | 0 | 0.0 |

2024-10-28 and 2025-03-31 are the days after a clock change, where the features of day d-1 come from a 25- or
23-hour day; the 27 missing values on 2025-03-31 are hour 2 of 2025-03-30, which does not exist. 2024-03-31 was
also tried and is not in either file, because step 01 drops the clock-change days themselves.

This shows that the saved `features.parquet` is the output of the current step 01. On its own it does not show
that the forecasts were fitted on it, because the file was rewritten after the forecasts. Part c) settles that.

## c) Refit of five test days with the current step 03 code

For each day: the loop body of the current `03_daily_forecasts.py` (window of the last 4 years up to the day
before, starting no earlier than 2021-01-01; `lgb.train` with the parameters and 2,562 trees from
`params_tuned.json`, no early stopping; the 114 columns of `config.FEATURES`), on the current
`features.parquet`, compared hour by hour with `forecast` in the saved `daily_forecasts.parquet`.

| Day | Training window from | Training rows | Max abs difference | Mean abs difference | MAE of the saved forecast | MAE of the refit |
|---|---|---|---|---|---|---|
| 2024-10-15 | 2021-01-01 | 33,024 | 0.00 | 0.00 | 112.08 | 112.08 |
| 2024-12-10 | 2021-01-01 | 34,344 | 0.00 | 0.00 | 244.25 | 244.25 |
| 2025-02-05 | 2021-02-05 | 34,872 | 0.00 | 0.00 | 92.50 | 92.50 |
| 2025-05-20 | 2021-05-20 | 34,872 | 0.00 | 0.00 | 77.63 | 77.63 |
| 2025-08-12 | 2021-08-12 | 34,872 | 0.00 | 0.00 | 71.35 | 71.35 |

The differences are exactly 0.0 in all 120 hours, not rounded to zero. Each fit took about 11 seconds.

To show that the comparison can tell a different model apart, the same five days were also fitted two other
ways and compared with the saved forecast:

| Day | Other random seed (7 instead of 42): max / mean abs difference | Without the 6 wind and solar features: max / mean abs difference |
|---|---|---|
| 2024-10-15 | 68.14 / 30.55 | 137.11 / 40.81 |
| 2024-12-10 | 42.02 / 16.71 | 137.09 / 59.52 |
| 2025-02-05 | 60.34 / 24.30 | 76.27 / 35.11 |
| 2025-05-20 | 57.15 / 18.28 | 194.83 / 70.15 |
| 2025-08-12 | 53.14 / 16.64 | 124.09 / 37.60 |

Even a change of seed alone moves the forecast by 17 to 31 DKK/MWh on average. An exact match therefore means
the same features, the same parameters, the same seed, the same number of trees and the same training window.

## d) Conclusion

**Same model and same features.** Not "a different version only" and not "a different model":

- The forecasts in `daily_forecasts.parquet` are what the current `03_daily_forecasts.py` produces from the
  current `features.parquet` and `params_tuned.json`, on the five days tested to the last digit.
- The current `01_build_features.py` produces the saved `features.parquet` byte for byte.
- The only thing that changed in steps 01 and 03 after the forecasts were saved is the seasonal naive
  baseline: it is now the price 24 UTC hours earlier instead of the same hour on the previous Danish calendar
  day, and it is no longer copied into `daily_forecasts.parquet`. That changes 20 baseline values on the 8 days
  after a clock change and no feature.
- The lightgbm version on the Mac is still unknown, but it made no difference here: lightgbm 4.7.0 on Windows
  reproduces the Mac's forecasts exactly on these days.

Limits of the check:

- Five of the 1,545 forecast days were refitted. All five match exactly, and they are spread over the test year,
  so a different model on other days is very unlikely, but the other days were not refitted. A full rerun of
  step 03 would take roughly 4 to 5 hours here (1,545 fits at about 11 seconds).
- The stale `naive` column in `daily_forecasts.parquet` is harmless as the code stands: step 04 drops it and no
  other step reads it. If the thesis reports a naive MAE, the number from the current step 04 (243.0 on the
  test period, 24 UTC hours back) is the one that matches the current code.
