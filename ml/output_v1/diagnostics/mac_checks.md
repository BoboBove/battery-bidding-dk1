# Checks that needed steps 00-08

Written by `ml/diagnostics/19_mac_checks.py` on 2026-10-03. Follows up on `thesis_checks.md`, which
could not answer some items because steps 00-08 were not on this PC. Nothing was fitted, tuned or solved, and no
existing script, data file or output was changed. Prices are DKK/MWh. Seasons: Nov-Feb and Mar-Oct by delivery
date.

## What steps 04, 04b and 07 saved

| Step | Saved to disk | Printed only (not saved) |
|---|---|---|
| `02_tune.py` | `ml/output/params_tuned.json`: tuned parameters, number of trees, validation MAE | |
| `04_evaluate_forecast.py` | `ml/figures/forecast_test_week.png` | MAE of LightGBM and naive on validation and test, the improvement in percent, the DM statistic and p-value on test |
| `04b_select_library_start.py` | `ml/output/library_selection_val.csv`: per candidate start the library days, CRPS, 50/80/90% coverage and bias on validation | the same table |
| `07_evaluate_scenarios.py` | `ml/figures/scenario_calibration.png`, `ml/figures/scenario_fan.png` | coverage at 10% to 90%, CRPS, point MAE and bias on test |

So the only saved numbers are `library_selection_val.csv` and `params_tuned.json`. They are used as they are
below. Everything else is computed here from the saved data with the pipeline's own functions
(`scenario_tools.crps`, `scenario_tools.coverage`) or formulas. To have the pipeline's own figures next to
them, steps 04, 04b and 07 were each run once, unchanged, with their output folder pointed at a temporary
folder; what they printed is quoted where it is used. The rerun of step 04b reproduces the saved
`library_selection_val.csv` (largest difference 0.0e+00).

## Part A: the two items `thesis_checks.md` could not check

### A1 hour index and time zone

**Danish local time, and position 0 is the delivery hour 00:00-01:00 Danish time.** This is now read from the
code and confirmed on the data.

- Step 01 takes the delivery day and the hour from `HourDK`, the Danish local time stamp of Energi Data Service:

`01_build_features.py`, lines 95-96:

```python
df["date"] = df["HourDK"].dt.normalize()   # delivery day
df["hour"] = df["HourDK"].dt.hour
```

- UTC is used for two things only: to sort the rows and check there is no gap (`HourUTC`), and for the naive
  forecast (24 rows back in UTC, see C1). Lagged features are taken per Danish calendar day.
- Step 03 carries `date` and `hour` into `daily_forecasts.parquet`. Step 06 turns them into the arrays with
  `scenario_tools.daily_matrix`, which is `df.pivot(index="date", columns="hour", values=column)`. A pivot sorts
  its columns, so array position h is hour h, and hour h is the hour starting at h:00 Danish time.
- Check on the data: `actual[i, h]` in `scenarios_test.npz` equals `SpotPriceDKK` of DK1 in
  `data/spotprices.parquet` at `HourDK = date_i + h hours` in all 8,712 cases (largest difference
  0.0e+00). Read with `HourUTC = date_i + h hours` instead, only 23 of 8,712
  match. `imbalance_prices_test.parquet` has `hour` 0-23 on every day
  (checked), built in step 08 from the hour in `Europe/Copenhagen`.

The code that drops the 23- and 25-hour days:

`01_build_features.py`, lines 149-150:

```python
hours_in_day = df.groupby("date")["price"].transform("size")
df = df[hours_in_day == 24]
```

It counts the rows per Danish date and keeps the dates with exactly 24. The comment above it in the script:
"Daylight-saving days have 23 or 25 hours. The battery model works on 24-hour days, so those two days per year
are not forecast. Their prices are still used as features for the following days." Step 08 drops the same days
by keeping only the test dates that are in `features.parquet`. The days in the raw data that do not have 24
hours (`data/spotprices.parquet`, DK1):

| date | hours | period |
|---|---|---|
| 2020-03-29 | 23 | not used |
| 2020-10-25 | 25 | not used |
| 2021-03-28 | 23 | train |
| 2021-10-31 | 25 | train |
| 2022-03-27 | 23 | train |
| 2022-10-30 | 25 | train |
| 2023-03-26 | 23 | train |
| 2023-10-29 | 25 | train |
| 2024-03-31 | 23 | val |
| 2024-10-27 | 25 | test |
| 2025-03-30 | 23 | test |

### A2 imbalance price switch

**The README is right: the switch is after the hour 12:00-13:00 Danish time on 2025-03-04. My reading in
`thesis_checks.md` (A6, "from hour 10") was wrong.**

What the code does:

`08_imbalance_prices.py`, line 38:

```python
LAST_HOURLY_HOUR_DK = pd.Timestamp("2025-03-04 12:00")
```

`08_imbalance_prices.py`, lines 73-74:

```python
hourly = fetch("RegulatingBalancePowerdata", "HourDK")
hourly = hourly[hourly["dk"] <= LAST_HOURLY_HOUR_DK]
```

`08_imbalance_prices.py`, lines 79-80:

```python
quarter["utc"] = quarter["utc"].dt.floor("h")
quarter = quarter[quarter["utc"] > hourly["utc"].max()]
```

- **Last hour from `RegulatingBalancePowerdata`:** the row stamped `HourDK` 2025-03-04 12:00, the hour
  12:00-13:00 Danish time (CET, 11:00-12:00 UTC). The cut-off is compared with `HourDK`, so it is in Danish time.
- **First hour from `ImbalancePrice`:** 13:00-14:00 Danish time (12:00-13:00 UTC). The quarter-hours are
  assigned to their UTC hour and only hours after the last hourly one are kept. `ImbalancePrice` starts at 12:15
  Danish time, so its first three quarters (12:15, 12:30, 12:45) fall in the hour that the hourly dataset already
  covers and are not used. The test for "after" is done in UTC, the time stamps of the result are converted to
  `Europe/Copenhagen` for the `date` and `hour` columns.
- **Averaging:** a plain mean. `quarter.groupby("utc", as_index=False)["ImbalancePriceDKK"].mean()`, after an
  assertion that every hour has exactly four quarter-hour prices
  (`assert (quarter_counts == 4).all()`). No weights.

Why the saved file looks different from hour 10: Downloaded on 2026-10-03 from the Energi Data Service API, the day 2025-03-04 for DK1, with the same
request as step 08. `RegulatingBalancePowerdata` has 13 hourly rows that day, the last at
`HourDK` 2025-03-04 12:00. `ImbalancePrice` has 47 quarter-hour rows, the first at `TimeDK`
2025-03-04 12:15. Hours 8 to 15 Danish time, next to the saved file:

| hour (Danish time) | saved in `imbalance_prices_test.parquet` | `RegulatingBalancePowerdata` | `ImbalancePrice` | saved value comes from |
|---|---|---|---|---|
| 8:00-9:00 | 3000.76001 | 3000.76001 | no row | RegulatingBalancePowerdata |
| 9:00-10:00 | 456.709991 | 456.709991 | no row | RegulatingBalancePowerdata |
| 10:00-11:00 | -8.43 | -8.43 | no row | RegulatingBalancePowerdata |
| 11:00-12:00 | -10.07 | -10.07 | no row | RegulatingBalancePowerdata |
| 12:00-13:00 | -49.98 | -49.98 | -49.97 (mean of 3 quarters) | RegulatingBalancePowerdata |
| 13:00-14:00 | -34.53 | no row | -34.53 (mean of 4 quarters) | ImbalancePrice |
| 14:00-15:00 | 75.41 | no row | 75.41 (mean of 4 quarters) | ImbalancePrice |
| 15:00-16:00 | 224.29 | no row | 224.29 (mean of 4 quarters) | ImbalancePrice |

So hours 10, 11 and 12 come from the hourly dataset, as the code says. The change of character at hour 10 that
`thesis_checks.md` reported is inside `RegulatingBalancePowerdata` itself: up to the hour 9:00 its prices carry
single-precision noise (for example 456.709991), and from 10:00 they are exact two-decimal numbers. The last
value of the first kind in the saved file is 2025-03-04 hour 9. That
observation was correct, but the conclusion drawn from it, that the second source starts there, was not. The
saved value for 12:00-13:00 is -49.98, the hourly dataset's value; the three quarter-hour
prices of that hour (12:15, 12:30, 12:45) are -49.97.

## Part B: scenario evaluation, as the thesis does it

### B1 the CRPS and coverage functions

`scenario_tools.py`, lines 63-66:

```python
    term1 = np.abs(scenarios - actual[:, None, :]).mean(axis=1)                 # (days, 24)
    term2 = np.array([np.abs(s[:, None, :] - s[None, :, :]).mean(axis=(0, 1))  # loop over days
                      for s in scenarios])                                     # to save memory
    return (term1 - 0.5 * term2).mean()
```

`scenario_tools.py`, lines 47-49:

```python
    lower = np.quantile(scenarios, (1 - level) / 2, axis=1)   # (days, 24)
    upper = np.quantile(scenarios, (1 + level) / 2, axis=1)
    return np.mean((actual >= lower) & (actual <= upper))
```

- **CRPS spread term: 1/(2 S^2).** `term2` is the mean of `|x_s - x_s'|` over all S x S ordered pairs, the pairs
  with s = s' included (they contribute 0), and it is multiplied by 0.5. With S = 100 that is
  `(1 / (2 S^2)) * sum_s sum_s' |x_s - x_s'|`. It is not the 1/(2 S (S - 1)) version. The first term is
  `(1/S) * sum_s |x_s - y|`. The docstring cites Gneiting and Raftery (2007).
- **Percentile rule:** `numpy.quantile` with its default method, linear interpolation between order statistics.
  For the 80% interval the bounds are the 0.10 and 0.90 quantiles of the 100 scenarios of that day and
  hour.
- **Interval ends are included:** `actual >= lower` and `actual <= upper`.
- **Averaging:** both are computed per day and hour and then averaged with equal weight over all days and hours
  (`.mean()` over the (days, 24) array). A season value is therefore the same function applied to that season's
  days.

### B2 test period, 363 days

Computed with `scenario_tools.crps` and `scenario_tools.coverage` (level 0.8) on `scenarios_test.npz`. The
recentred scenarios are `run_tools.recentre(scenarios, forecast)`. The interval width is not a pipeline function;
it is the mean of the 0.90 minus the 0.10 quantile with the same `numpy.quantile` rule. MAE is the mean of
`|actual - forecast|` in the same file. Bias is the mean of scenario mean minus actual, as steps 04b and 07
define it.

| scenarios | season | days | coverage of the 80% interval | mean interval width | CRPS | MAE point forecast | CRPS / MAE | bias (scenario mean - actual) |
|---|---|---|---|---|---|---|---|---|
| original | all | 363 | 0.7433 | 465.13 | 134.63 | 177.24 | 0.7596 | -30.24 |
| original | Nov-Feb | 120 | 0.6642 | 467.61 | 182.46 | 232.59 | 0.7845 | -51.18 |
| original | Mar-Oct | 243 | 0.7824 | 463.91 | 111.01 | 149.90 | 0.7405 | -19.90 |
| recentred | all | 363 | 0.7522 | 465.13 | 133.77 | 177.24 | 0.7548 | -7.35 |
| recentred | Nov-Feb | 120 | 0.6750 | 467.61 | 179.51 | 232.59 | 0.7718 | -27.85 |
| recentred | Mar-Oct | 243 | 0.7903 | 463.91 | 111.19 | 149.90 | 0.7417 | 2.78 |

Step 07 itself, run unchanged with its figures sent to a temporary folder, prints for the original scenarios:

```
Nominal  Empirical coverage
   10%      9.1%
   20%     17.9%
   30%     27.4%
   40%     36.4%
   50%     45.3%
   60%     55.3%
   70%     64.6%
   80%     74.3%
   90%     84.4%

CRPS:            134.6 DKK/MWh
Point MAE:       177.2 DKK/MWh
Bias:            -30.2 DKK/MWh
Saved figures in C:\Users\Alex\AppData\Local\Temp\elpris_19_7vg8x53q
```

Against Part C4 of `thesis_checks.md`:

| scenarios | season | coverage, thesis_checks | coverage, here | CRPS, thesis_checks | CRPS, here | width, thesis_checks | width, here |
|---|---|---|---|---|---|---|---|
| original | all | 0.7433 | 0.7433 | 134.63 | 134.63 | 465.13 | 465.13 |
| original | Nov-Feb | 0.6642 | 0.6642 | 182.46 | 182.46 | 467.61 | 467.61 |
| original | Mar-Oct | 0.7824 | 0.7824 | 111.01 | 111.01 | 463.91 | 463.91 |
| recentred | all | 0.7522 | 0.7522 | 133.77 | 133.77 | 465.13 | 465.13 |
| recentred | Nov-Feb | 0.6750 | 0.6750 | 179.51 | 179.51 | 467.61 | 467.61 |
| recentred | Mar-Oct | 0.7903 | 0.7903 | 111.19 | 111.19 | 463.91 | 463.91 |

**No difference** (largest gap at the reported precision: 0.0000). Script 18 used the same estimator
without knowing it: spread weight 1/(2 S^2), linear-interpolation percentiles, ends included, equal weights. So
the numbers in C4 are the thesis's numbers. Recentring leaves the width unchanged and moves coverage and CRPS
only a little.

### B3 validation numbers from step 04b

Saved in `ml/output/library_selection_val.csv` (written by `04b_select_library_start.py`; a rerun into a
temporary folder gives the same table). Validation period 2024-01-01 to 2024-09-30, 273 days.

| library start | library days | CRPS | 50% coverage | 80% coverage | 90% coverage | bias (scenario mean - actual) |  |
|---|---|---|---|---|---|---|---|
| 2021-07-01 | 909 | 108.47 | 0.6905 | 0.9490 | 0.9841 | 8.45 |  |
| 2022-07-01 | 546 | 106.98 | 0.6584 | 0.9371 | 0.9818 | -2.20 |  |
| 2023-01-01 | 363 | 99.98 | 0.5493 | 0.8339 | 0.9225 | -33.46 | chosen |
| 2023-07-01 | 183 | 102.06 | 0.5345 | 0.8220 | 0.9209 | -47.40 |  |

| Thesis | Saved | Agrees |
|---|---|---|
| CRPS 100.0 for the library from 1 January 2023 | 99.98 | yes, rounded |
| CRPS 108.5 for July 2021 | 108.47 | yes, rounded |
| CRPS 102.1 for July 2023 | 102.06 | yes, rounded |
| the 1 July 2022 value | 106.98 | (not quoted in the thesis list) |
| 80% coverage 83.4% | 0.8339 | yes |
| 80% coverage 94.9% | 0.9490 (library from July 2021) | yes |
| mean bias -33.5 | -33.46 | yes, rounded |
| mean bias +8.5 | 8.45 (library from July 2021) | yes, rounded |

**Are validation and test computed the same way? The scores yes, the library no.**

- Same: both use `scenario_tools.draw_scenarios` (seed 42, 100 scenarios, whole days drawn with
  replacement, residuals not centred), `scenario_tools.crps`, `scenario_tools.coverage`, and the same bias
  definition. Both sets of point forecasts are daily recalibrated forecasts from step 03.
- Different: the library. For validation each candidate library ends the day before validation starts
  (2023-12-31), so the chosen candidate has 363 days there. For the test period the library
  runs on to 2024-09-30 and has 636 days (B4). So the validation and test scores can be
  compared as scores of the same method, but not as scores of the same library.
- Side by side for the chosen start: validation CRPS 99.98, 80% coverage
  0.8339, bias -33.46; test CRPS
  134.63, 80% coverage 0.7433, bias
  -30.24.

### B4 the library used for the test period

From `ml/output/residual_library.parquet` (written by `05_residual_library.py`; residual is actual minus
forecast).

| | |
|---|---|
| Daily vectors | 636 (thesis: 636) |
| Date range | 2023-01-01 to 2024-09-30 |
| Calendar days in that range | 639; missing: 2023-03-26, 2023-10-29, 2024-03-31 (the clock-change days) |
| Hourly mean residual, lowest | -69.95 at hour 14 |
| Hourly mean residual, highest | 39.75 at hour 19 |
| Mean residual, all hours | -22.34 |
| Mean absolute residual | 151.31 |
| Largest absolute residual | 3,332.43 (residual -3,332.43) on 2023-07-02, hour 14 |

These agree with the library that diagnostic 11 reconstructed from the scenarios (636 vectors, hourly means from
-69.9 to +39.7, largest absolute residual 3,332; Part 1 of `report.md`), which now also has its dates.

## Part C: point forecast against the naive forecast

### C1 the naive baseline

Step 01 defines it and step 04 reads it from `features.parquet`:

`01_build_features.py`, line 104:

```python
df["naive"] = df["price"].shift(24)
```

`04_evaluate_forecast.py`, lines 47-49:

```python
naive = pd.read_parquet(FEATURES_PATH, columns=["date", "hour", "naive"])
fc = fc.merge(naive, on=["date", "hour"], how="left")
assert fc["naive"].notna().all(), "naive forecast missing"
```

The rows are consecutive UTC hours (asserted in step 01 just above the first line), so 24 rows back is the price
24 real hours earlier. The shift is done before the clock-change days are dropped, so their prices are still
available as naive values for the following day.

- **2024-10-01:** the raw prices run from 2020-01-01, so the day before the test period is there. The naive
  forecast is the price of the same hour on 2024-09-30.
- **The day after a clock change** (2024-10-28 and 2025-03-31): 24 real hours back is not the same clock hour on
  the day before for the first hours of the day, because the day before had 25 or 23 hours. From the hour after
  the change on, it is the same clock hour again.
- There is no missing naive value in the validation or test period (0 missing).

Where the naive value comes from, checked against `data/spotprices.parquet`:

| delivery day | hour | naive is the price at (Danish time) | that price | `naive` in features.parquet | equal |
|---|---|---|---|---|---|
| 2024-10-01 | 0 | 2024-09-30 00:00 | 141.67 | 141.67 | yes |
| 2024-10-01 | 1 | 2024-09-30 01:00 | 85.37 | 85.37 | yes |
| 2024-10-01 | 2 | 2024-09-30 02:00 | 62.63 | 62.63 | yes |
| 2024-10-01 | 3 | 2024-09-30 03:00 | 41.23 | 41.23 | yes |
| 2024-10-01 | 23 | 2024-09-30 23:00 | 73.37 | 73.37 | yes |
| 2024-10-28 | 0 | 2024-10-27 01:00 | 626.78 | 626.78 | yes |
| 2024-10-28 | 1 | 2024-10-27 02:00 | 613.57 | 613.57 | yes |
| 2024-10-28 | 2 | 2024-10-27 02:00 | 600.14 | 600.14 | yes |
| 2024-10-28 | 3 | 2024-10-27 03:00 | 592.53 | 592.53 | yes |
| 2024-10-28 | 23 | 2024-10-27 23:00 | 651.11 | 651.11 | yes |
| 2025-03-31 | 0 | 2025-03-29 23:00 | 322.79 | 322.79 | yes |
| 2025-03-31 | 1 | 2025-03-30 00:00 | 22.01 | 22.01 | yes |
| 2025-03-31 | 2 | 2025-03-30 01:00 | 17.46 | 17.46 | yes |
| 2025-03-31 | 3 | 2025-03-30 03:00 | 17.24 | 17.24 | yes |
| 2025-03-31 | 23 | 2025-03-30 23:00 | 421.13 | 421.13 | yes |

So all 363 test days have a naive forecast, including the three days `thesis_checks.md` (C2) had to leave
out.

### C2 MAE and RMSE on the test period

Step 04 saves no numbers. It prints the two MAE values (quoted below); RMSE and the seasons are computed here from
`daily_forecasts.parquet` (`price`, `forecast`) and `features.parquet` (`naive`), merged as step 04 does.

| season | days | MAE point forecast | RMSE point forecast | MAE naive | RMSE naive | MAE point forecast / MAE naive |
|---|---|---|---|---|---|---|
| all | 363 | 177.24 | 293.10 | 243.02 | 376.94 | 0.7293 |
| Nov-Feb | 120 | 232.59 | 402.02 | 315.71 | 489.73 | 0.7367 |
| Mar-Oct | 243 | 149.90 | 220.26 | 207.12 | 306.28 | 0.7237 |

Step 04 itself, run unchanged with its figure sent to a temporary folder, prints:

```
val: 273 days
  MAE LightGBM:   133.2 DKK/MWh
  MAE naive:      183.4 DKK/MWh
  Improvement:     27.4 %
test: 363 days
  MAE LightGBM:   177.2 DKK/MWh
  MAE naive:      243.0 DKK/MWh
  Improvement:     27.1 %
Diebold-Mariano on test (naive vs LightGBM): DM = 8.50, p = 0.0000
Saved C:\Users\Alex\AppData\Local\Temp\elpris_19_v18as1n4\forecast_test_week.png
```

### C3 multivariate Diebold-Mariano on the test period

Daily loss differential: sum over the 24 hours of `|error naive| - |error LightGBM|`, so positive means LightGBM
is more accurate. H0: LightGBM is not more accurate. `p = 1 - Phi(DM)`. `DM = mean / sqrt(V / N)` with
`V = gamma_0 + 2 * sum_{k=1..L} gamma_k`, `gamma_k` demeaned with the sample mean and divided by N.
N = 363 days, mean differential 1,578.79 per day (65.78 per hour).

| L | V | DM | one-sided p | V <= 0 |
|---|---|---|---|---|
| 0 | 12,533,710.58 | 8.4965 | 0.0000 | no |
| 7 | 12,235,029.05 | 8.5996 | 0.0000 | no |

Autocorrelation of the daily loss differential, `gamma_k / gamma_0` (95% band under no autocorrelation:
+-0.1029):

| lag 1 | lag 2 | lag 3 | lag 4 | lag 5 | lag 6 | lag 7 |
|---|---|---|---|---|---|---|
| -0.0073 | -0.0401 | 0.0602 | 0.0031 | -0.0556 | -0.0275 | 0.0552 |

**Step 04 already computes this test, and it matches L = 0 exactly.**

`04_evaluate_forecast.py`, lines 37-41:

```python
    loss_1 = np.abs(actual - forecast_1).sum(axis=1)   # daily absolute error
    loss_2 = np.abs(actual - forecast_2).sum(axis=1)
    d = loss_1 - loss_2                                 # > 0 when forecast_2 is better
    dm_stat = d.mean() / np.sqrt(d.var() / len(d))
    p_value = 1 - stats.norm.cdf(dm_stat)
```

It is called with `forecast_1` = naive and `forecast_2` = LightGBM. `d.var()` on a numpy array divides by N
(not N - 1), so it is `gamma_0`, and the statistic is the L = 0 row: 8.4965 with this line,
printed by step 04 as "DM = 8.50". It has no autocorrelation term,
so it does not match L = 7. The 360-day figures in `thesis_checks.md` (C2 and C3) used the previous calendar
day as the naive forecast and left out three days; the tables above replace them.

### C4 validation period

Same computations on the validation period (2024-01-01 to 2024-09-30, 273 days; January and February
are the only Nov-Feb months in it). The forecasts are the daily recalibrated ones of step 03.

| season | days | MAE point forecast | RMSE point forecast | MAE naive | RMSE naive | MAE point forecast / MAE naive |
|---|---|---|---|---|---|---|
| all | 273 | 133.20 | 185.79 | 183.43 | 259.72 | 0.7262 |
| Nov-Feb | 60 | 93.89 | 123.31 | 112.22 | 152.88 | 0.8367 |
| Mar-Oct | 213 | 144.28 | 199.89 | 203.49 | 282.62 | 0.7090 |

Mean daily loss differential 1,205.47 (50.23 per hour).

| L | V | DM | one-sided p | V <= 0 |
|---|---|---|---|---|
| 0 | 4,158,936.33 | 9.7667 | 0.0000 | no |
| 7 | 8,281,124.34 | 6.9214 | 0.0000 | no |

| lag 1 | lag 2 | lag 3 | lag 4 | lag 5 | lag 6 | lag 7 |
|---|---|---|---|---|---|---|
| 0.0715 | 0.1065 | 0.0233 | -0.0687 | 0.1222 | 0.0359 | 0.2048 |

95% band for the autocorrelations: +-0.1186. Step 04 prints no DM test for the
validation period.

**The validation MAE the tuning reached: 138.35** (`val_mae` in `params_tuned.json`, with
2,562 trees). That is one model fitted on the whole training period and scored on
validation, the best of the Optuna trials. It is not the same quantity as the 133.20 above,
which comes from the daily recalibrated models. Both are optimistic for the same reason: the hyperparameters and
the number of trees were chosen on the validation period (step 04 says so in its docstring).

## Part D: facts for the Data section

### D1 sources

All from Energi Data Service (`https://api.energidataservice.dk/dataset/<name>`). The price area is `DK1`
(`config.AREA`) for everything the model uses.

| Series | Dataset | Column used | Price area | Unit as the code names it | Date range downloaded | Fetched by | Saved as |
|---|---|---|---|---|---|---|---|
| Day-ahead price (target and price features) | `Elspotprices` | `SpotPriceDKK` | DK1 and DK2 downloaded, DK1 used | DKK/MWh | 2020-01-01 00:00 to 2025-09-30 23:00 Danish time (request: 2020-01-01 to 2025-10-01, end exclusive) | `data/Data Fetching.py` | `data/spotprices.parquet` |
| Wind and solar forecast | `Forecasts_Hour` | `ForecastDayAhead`, for `ForecastType` Onshore Wind, Offshore Wind and Solar | DK1 | not stated in the code | 2020-12-01 00:00 to 2025-09-30 23:00 Danish time (request: 2020-12-01 to 2025-10-01) | `data/fetch_forecasts.py` | `data/wind_solar_forecasts.parquet` |
| Consumption | `ProductionConsumptionSettlement` | `GrossConsumptionMWh` | DK1 and DK2 downloaded, DK1 used | MWh per hour (from the column name) | 2020-01-01 00:00 to 2025-09-30 23:00 Danish time | `data/Data Fetching.py` | `data/production_consumption.parquet` |
| Imbalance price, hourly | `RegulatingBalancePowerdata` | `ImbalancePriceDKK` | DK1 | DKK/MWh | request 2024-09-30 to 2025-10-02; used up to 2025-03-04 12:00 Danish time | `ml/08_imbalance_prices.py` | `ml/output/imbalance_prices_test.parquet` (test days only) |
| Imbalance price, 15-minute | `ImbalancePrice` | `ImbalancePriceDKK` | DK1 | DKK/MWh | same request; used from 2025-03-04 13:00 Danish time | `ml/08_imbalance_prices.py` | same file |

- **Currency: nothing is converted in the code.** Every price column used is the dataset's own DKK column.
  `Elspotprices` also delivers `SpotPriceEUR` (it is in `data/spotprices.parquet` and is not used). The ratio
  `SpotPriceDKK / SpotPriceEUR` in that file has median 7.4500 (middle half 7.4387 to
  7.4593), so Energinet converts at about the daily rate, but which rate source Energinet
  uses is not in the code or the data. It has to come from the dataset documentation.
- The unit of `ForecastDayAhead` is not stated in the code either. `data/fetch_forecasts.py` points to the
  dataset metadata (`https://api.energidataservice.dk/meta/dataset/Forecasts_Hour`) for it.
- `data/production_consumption.parquet` holds all 28 columns of the dataset; only
  `GrossConsumptionMWh` is used.
- The fetch of the wind and solar forecasts starts in December 2020 so that the forecast from 7 days earlier
  exists for the first days of 2021 (docstring of `data/fetch_forecasts.py`).

### D2 periods

From `config.py` (`TRAIN`, `VAL`, `TEST`; both ends included) and the `split` column of `features.parquet`.

| period | first date | last date | calendar days | days in the data | dropped |
|---|---|---|---|---|---|
| train | 2021-01-01 | 2023-12-31 | 1,095 | 1,089 | 6 |
| val | 2024-01-01 | 2024-09-30 | 274 | 273 | 1 |
| test | 2024-10-01 | 2025-09-30 | 365 | 363 | 2 |

Dropped days, with the number of hours they have in `data/spotprices.parquet`:

| period | date | hours | reason |
|---|---|---|---|
| train | 2021-03-28 | 23 | clock change |
| train | 2021-10-31 | 25 | clock change |
| train | 2022-03-27 | 23 | clock change |
| train | 2022-10-30 | 25 | clock change |
| train | 2023-03-26 | 23 | clock change |
| train | 2023-10-29 | 25 | clock change |
| val | 2024-03-31 | 23 | clock change |
| test | 2024-10-27 | 25 | clock change |
| test | 2025-03-30 | 23 | clock change |

- All dropped days are clock-change days. No day is dropped for missing data.
- 2020 (and nothing else) is labelled "unused": 364 days, 2020-01-01 to
  2020-12-31. `config.py`: "2020 is left out because COVID lockdowns distorted demand." Its
  prices are still the lagged price features of the first days of 2021.
- The daily forecasts of step 03 start on 2021-07-01 (the earliest library candidate) and
  cover 1,545 days.

### D3 features

`config.FEATURES`, 114 features. Day d is the delivery day; "d-k" is the Danish calendar day k days
earlier. One row per delivery hour.

| Group | Features | Number and names | Refers to |
|---|---|---|---|
| Prices | all 24 hourly prices of days d-1, d-2, d-3 and d-7 (`PRICE_LAG_DAYS`) | 96: `price_d1_h00` ... `price_d7_h23` | the same 96 values for every hour of day d |
| Wind and solar | day-ahead forecast at the same hour on d-1 and d-7 (`FORECAST_LAG_DAYS`), for onshore wind, offshore wind and solar | 6: `wind_onshore_da_d1`, `wind_offshore_da_d1`, `solar_da_d1`, `wind_onshore_da_d7`, `wind_offshore_da_d7`, `solar_da_d7` | the same hour h on the lag day |
| Consumption | realized gross consumption at the same hour on d-2 and d-7 (`CONSUMPTION_LAG_DAYS`) | 2: `consumption_d2`, `consumption_d7` | the same hour h on the lag day |
| Calendar | hour of day (0-23), month (1-12), holiday dummy | 3: `hour`, `month`, `is_holiday` | the delivery hour, Danish time |
| Weekday dummies | seven 0/1 columns, `dow_0` = Monday | 7: `dow_0` ... `dow_6` | the delivery day |

- **Dummies:** the seven weekday dummies and `is_holiday`. `hour` and `month` are integers, not dummies.
  `is_holiday` is 1 on New Year's Day, Maundy Thursday, Good Friday, Easter Sunday, Easter Monday, Ascension
  Day, Whit Sunday, Whit Monday, Constitution Day (5 June), 24, 25, 26 and 31 December, and Great Prayer Day
  before 2024 (`danish_holidays` in `01_build_features.py`).
- **Crisis flag: there is none.** No feature and no column marks the 2022 crisis
  (no column with 'crisis' or 'regime' in its name). The crisis is
  handled by the choice of loss (MAE) and of the library start, not by a feature.
- The forecast for day d itself (wind, solar) is not a feature, because it is published at 18:00 on d-1, after
  the bid deadline. Step 01 asserts for every feature that it is known before noon on d-1.
- **`features.parquet`: 50,136 rows and 120 columns**: the 114 features plus `HourUTC`, `HourDK`,
  `date`, `split`, `price` (the target) and `naive`. Rows per period: train
  26,136, validation 6,552, test
  8,712, unused (2020) 8,736.

### D4 missing values

Counted in `features.parquet` on the rows from 2021-01-01 on (41,400 rows). The target `price` has
0 missing values.

| feature | missing | in train | in validation | in test |
|---|---|---|---|---|
| `price_d1_h02` | 120 | 72 | 24 | 24 |
| `price_d2_h02` | 120 | 72 | 24 | 24 |
| `price_d3_h02` | 120 | 72 | 24 | 24 |
| `price_d7_h02` | 120 | 72 | 24 | 24 |
| `wind_onshore_da_d1` | 389 | 147 | 97 | 145 |
| `wind_offshore_da_d1` | 323 | 129 | 73 | 121 |
| `solar_da_d1` | 221 | 99 | 73 | 49 |
| `wind_onshore_da_d7` | 365 | 147 | 97 | 121 |
| `wind_offshore_da_d7` | 299 | 129 | 73 | 97 |
| `solar_da_d7` | 221 | 99 | 73 | 49 |
| `consumption_d2` | 5 | 3 | 1 | 1 |
| `consumption_d7` | 5 | 3 | 1 | 1 |

Where they come from:

- **Price features, hour 2 (480 values in all).** A 23-hour clock-change day has no hour 2, so
  `price_d{k}_h02` is missing on the day that has that day as lag d-k. `daily_matrix` in step 01: "A 23-hour
  daylight-saving day has no hour 2, which stays missing. A 25-hour day has two hour-2 values, which are
  averaged."
- **Wind and solar features.** Gaps in `Forecasts_Hour`, DK1, in `data/wind_solar_forecasts.parquet`
  (2020-12-01 to 2025-09-30 Danish time):

| forecast type | hours in the range | rows | hours with no row | rows with an empty forecast |
|---|---|---|---|---|
| Offshore Wind | 42,359 | 42,274 | 85 | 233 |
| Onshore Wind | 42,359 | 42,256 | 103 | 281 |
| Solar | 42,359 | 42,283 | 76 | 140 |

- **Consumption features.** `GrossConsumptionMWh` for DK1 has 0 missing
  values in `data/production_consumption.parquet`; the missing feature values are again hour 2 after a 23-hour
  day.
- **Handling: nothing is imputed.** The values stay missing and LightGBM handles them itself (step 01: "Missing
  forecasts stay missing: LightGBM handles missing values natively by sending them to whichever side of each
  split reduces the loss most, so nothing is imputed").

### D5 tuning

From `02_tune.py` and `ml/output/params_tuned.json`.

| Hyperparameter | Search range | Scale | Final value |
|---|---|---|---|
| `learning_rate` | 0.01 to 0.2 | log | 0.035631 |
| `num_leaves` | 15 to 255 | integer | 122 |
| `max_depth` | 3 to 12 | integer | 6 |
| `min_data_in_leaf` | 20 to 500 | integer | 92 |
| `feature_fraction` | 0.5 to 1.0 | linear | 0.894002 |
| `bagging_fraction` | 0.5 to 1.0 | linear | 0.904851 |
| `lambda_l1` | 1e-8 to 10 | log | 7.814e-07 |
| `lambda_l2` | 1e-8 to 10 | log | 1.458e-08 |
| `objective` | fixed | | `l1` (MAE loss) |
| `bagging_freq` | fixed | | 1 |
| `seed` | fixed | | 42 |
| number of trees | at most 3,000 (`MAX_ROUNDS`) | early stopping | 2,562 |

`02_tune.py`, lines 78-80:

```python
study = optuna.create_study(direction="minimize",
                            sampler=optuna.samplers.TPESampler(seed=SEED))
study.optimize(objective, n_trials=N_TRIALS, show_progress_bar=True)
```

- **Trials:** 50 (`N_TRIALS`). **Sampler:** Optuna's TPE sampler. **Seed:** 42 (`config.SEED`), for both the
  sampler and LightGBM.
- **Objective of the search:** validation MAE (`model.best_score["valid_0"]["l1"]`) of a model fitted on the
  training period. Best value 138.35.
- **Number of trees: early stopping, not a tuned parameter.** Every trial trains up to 3,000 trees and stops
  when the validation MAE has not improved for 100 trees (`EARLY_STOPPING_ROUNDS`). The best trial's
  `best_iteration` (2,562) is saved and then kept fixed in the daily refits of step 03, which
  use no early stopping.
- Tuning is done once. Step 03 reads the parameters and the tree count from `params_tuned.json` for every refit.

### D6 price statistics per period

`price` in `features.parquet` (DK1 `SpotPriceDKK`), on the 24-hour days of each period.

| period | hours | mean | median | std | min | max | negative hours |
|---|---|---|---|---|---|---|---|
| train | 26,136 | 979.41 | 734.68 | 852.15 | -3,277.39 | 6,478.24 | 394 |
| val | 6,552 | 483.40 | 482.47 | 292.91 | -448.02 | 2,535.96 | 352 |
| test | 8,712 | 613.21 | 648.01 | 430.54 | -284.65 | 6,982.42 | 425 |

Standard deviation with divisor N - 1 (pandas default). Negative means strictly below zero.

## What differs from the thesis statements

| Thesis statement | Finding |
|---|---|
| Imbalance switch on 2025-03-04 at 12:00 | **Agrees**, with one precision: 12:00 is the *last hourly* hour. `RegulatingBalancePowerdata` is used up to and including the hour 12:00-13:00 Danish time, `ImbalancePrice` from 13:00. If the thesis says the 15-minute data start at 12:00, it should say 13:00 (the dataset starts at 12:15; its first three quarters are not used). The "hour 10" in `thesis_checks.md` was my misreading and should be disregarded. |
| Library of 636 daily vectors, 1 January 2023 to 30 September 2024 | **Agrees.** 636 vectors, 2023-01-01 to 2024-09-30; the range has 639 calendar days and the 3 clock-change days are not in it. |
| Validation CRPS 100.0 (chosen), 108.5 (July 2021), 102.1 (July 2023) | **Agrees** after rounding: 99.98, 108.47, 102.06. July 2022: 106.98. |
| Validation 80% coverage 83.4% (chosen) and 94.9% (July 2021) | **Agrees:** 0.8339 and 0.9490. |
| Library bias: scenarios 33.5 below actual (chosen), 8.5 above (July 2021) | **Agrees:** -33.46 and 8.45. These are validation numbers from libraries that end on 2023-12-31 (363 days for the chosen start), not the 636-day test library. On the test period the bias is -30.24. |
| Forecast inputs: prices of d-1, d-2, d-3, d-7; wind and solar forecasts for d-1 and d-7; realized consumption d-2 and d-7; weekday dummies | **Agrees, but the list is not complete.** The model also gets hour of day, month and a holiday dummy. Wind is two series (onshore and offshore). The prices are all 24 hours of each lag day (96 features); wind, solar and consumption are the same hour only. 114 features in all. |
| Daily recalibration on a four-year window up to d-1; window grows from the 2021 data start | **Agrees.** Step 03: `window_start = max(data_start, day - pd.DateOffset(years=4))`, training rows with `date < day`. The window is shorter than four years until 2025-01-01, so it is still growing during the first three months of the test period. |
| Hyperparameters tuned once with validation MAE; training loss MAE | **Agrees.** One Optuna study, objective validation MAE, LightGBM objective `l1`. The number of trees comes from early stopping in that study and is then fixed. |
| A four-year training window holds about 35,000 hourly rows | **Agrees:** 32,688 to 34,896 rows on the test days (4,320 on the first forecast day, 2021-07-01). A full four-year window is 1,461 calendar days minus the 7 or 8 clock-change days in it, which gives 34,872 or 34,896 rows. |

Not in the list above, but worth knowing:

- **No crisis flag exists** in the feature set (D3). If the thesis mentions one, it is not in the code.
- **The naive forecast is the price 24 real hours earlier**, which differs from "the same hour yesterday" in the
  first hours of the day after a clock change (C1).
- **Validation and test scenario scores use different libraries** (B3): same method, 363 against 636 days.
- **`thesis_checks.md` is superseded on four points:** A1 (hour index: now confirmed), A6 (switch hour: 12:00 is
  right), C2 and C3 (naive forecast and DM test: now on all 363 days with the thesis's naive definition).
  Its C4 numbers stand unchanged.
