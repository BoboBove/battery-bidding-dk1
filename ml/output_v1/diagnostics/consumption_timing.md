# Consumption timing

Is realized consumption of day d-2 known when the bids for day d close at 12:00 on day d-1?

Written by `ml/diagnostics/21_consumption_timing.py` (Part 1: documentation, API queries, real-time history) and
`ml/diagnostics/22_consumption_effect.py` (Part 2: refits, and this file). No existing script, data file or
output was changed. No MILP was solved and nothing was tuned. Downloads and refits are in the temp folder
`C:\Users\Alex\AppData\Local\Temp\elpris_consumption_timing`. Prices and errors are DKK/MWh.

**What the pipeline does now.** `config.py`: `CONSUMPTION_LAG_DAYS = [2, 7]`.
`01_build_features.py` takes `GrossConsumptionMWh` of `data/production_consumption.parquet`
(`ProductionConsumptionSettlement`, fetched by `data/Data Fetching.py`) at the same hour on days d-2 and d-7.
Its availability check, `hours_before_delivery`, assumes "realized consumption of day d-k is known when that day
ends" and therefore passes d-2. That assumption is what this report tests.

## Part 1: when is the data published?

### 1.1 What Energi Data Service says

**The dataset's own metadata today** (https://api.energidataservice.dk/meta/dataset/ProductionConsumptionSettlement, field `comment`, read
2026-10-03; `updateFrequency` is `P1D`,
`lastMetadataUpdate` 2026-09-21). The first two paragraphs and the last one:

> Data is updated with a 9-15 day delay.
> 
> Measurement data may be updated up to 2 years after the specific date, however data is normally 99% correct after 15 days, and will gradually be improved with the last update after 3 months. After 3 months, data will normally be 99,9% correct.

> **API Request Frequency** \
> To get the most up-to-date data, calling the API with a dynamic timestamp such as [start=now-P15D](https://api.energidataservice.dk/dataset/ProductionConsumptionSettlement?start=now-P15D) is a good approach. Making a request once daily after 8:30 CET is sufficient to ensure getting the latest data.\
> Since data may be updated up to 6 months retrospectively, it is recommended to request a larger volume of data once each month to ensure accurate results.

So the documentation says: a day appears 9 to 15 days later, and the values are revised afterwards (99% correct
after 15 days, last regular update after 3 months, corrections possible for up to 2 years). The two sentences on
revisions disagree on the horizon ("up to 2 years" and "up to 6 months"); both are quoted as they stand.

**The same metadata, field `caution`**, on the present state of the dataset:

> The dataset will change as part of the [transition to DataHub 3.0](https://www.energidataservice.dk/news#154).\
> The URL/endpoint will remain unchanged. However, the values will be calculated using a different method. Values in the "Commercial power self-consumption" column will be unavailable for an extended period of time.  **Expected implementation date: September 28.** The dataset will not be updated from 17 September until the implementation date. Any resulting data gap will be backfilled after the implementation has been completed.

**Energinet's data catalogues from the period the thesis data covers.** These were read by hand from the PDFs on
2026-10-03; the scripts do not download them.

- Datakatalog, PDF created 2022-02-07, https://energinet.dk/media/gz0lvxq3/datakatalog-220207.pdf, page 10, on
  `productionconsumptionsettlement`: "Data baseret på datahub udsendes første gang efter 8 dage. Som regel kun
  små senere opdateringer" (data based on DataHub is released for the first time after 8 days; usually only
  small later updates). Page 8, on all DataHub settlement data: "Tidligst tilgængelige efter 8 dage, og opdateres
  gradvist. Ca 99 % korrect efter 1 mdr, i EDS opdateres normalt sidste gang efter 3 mdr." (available after 8
  days at the earliest, and updated gradually; about 99% correct after 1 month, in EDS normally updated for the
  last time after 3 months).
- Data catalog EN, PDF created 2023-05-09, https://www.energidataservice.dk/Data_catalog_EN.pdf, page 6, on the
  same dataset: "Data based on datahub is transmitted for the first time after 8 days. Usually only small later
  updates." and "Rarely used on websites due to slow updating, but should always be used for statistics."

**Not established:** the wording of the dataset page during the test year itself (2024-10 to 2025-09). The
Wayback Machine has a copy of the page from 2025-01-24, but the page is built by JavaScript and the copy holds no
dataset text, and it has no copy of the metadata endpoint. The 2022 and 2023 catalogues and today's metadata
bracket the test year and say the same thing (8 days at the earliest then, 9-15 days now).

### 1.2 What the API shows

**No publication time per record.** A `ProductionConsumptionSettlement` record has these fields and no others:
`CentralPowerMWh`, `CommercialPowerMWh`, `ExchangeGB_MWh`, `ExchangeGE_MWh`, `ExchangeGreatBelt_MWh`, `ExchangeNL_MWh`, `ExchangeNO_MWh`, `ExchangeSE_MWh`, `GridLossDistributionMWh`, `GridLossInterconnectorsMWh`, `GridLossTransmissionMWh`, `GrossConsumptionMWh`, `HourDK`, `HourUTC`, `HydroPowerMWh`, `LocalPowerMWh`, `LocalPowerSelfConMWh`, `OffshoreWindGe100MW_MWh`, `OffshoreWindLt100MW_MWh`, `OnshoreWindGe50kW_MWh`, `OnshoreWindLt50kW_MWh`, `PowerToHeatMWh`, `PriceArea`, `SolarPowerGe10Lt40kW_MWh`, `SolarPowerGe40kW_MWh`, `SolarPowerLt10kW_MWh`, `SolarPowerSelfConMWh`, `UnknownProdMWh`. None of them is a publication or update time,
so the lag of a past day cannot be read from the data. `GenerationProdTypeExchange` has a `Version` field
(Initial, Preliminary, Final) but no time of publication either.

**The newest records, against the clock.** One row per dataset and query (`observations.jsonl` in the temp
folder; one line is added every time script 21 runs). "Days behind" counts from the Danish calendar day of the
query back to the newest complete day in the dataset, so 2 would mean that the day before yesterday is there.

| queried (Danish time) | dataset | newest DK1 record (Danish time) | newest complete day | days behind |
|---|---|---|---|---|
| 2026-10-03 19:41:18 | `ProductionConsumptionSettlement` | 2026-09-08 08:00 | 2026-09-07 | 26 |
| 2026-10-03 19:41:18 | `GenerationProdTypeExchange, Preliminary` | 2026-09-08 23:00 | 2026-09-08 | 25 |
| 2026-10-03 19:41:18 | `ConsumptionGridAreaHour` | 2026-09-23 23:00 | 2026-09-23 | 10 |
| 2026-10-03 19:41:18 | `GenerationProdTypeExchange` | 2026-10-03 18:00 | 2026-10-02 | 1 |
| 2026-10-03 19:41:18 | `ElectricityProdex5MinRealtime` | 2026-10-03 19:35 | 2026-10-02 | 1 |
| 2026-10-03 19:41:18 | `ElectricityBalanceNonv` | 2026-01-06 13:15 | 2026-01-05 | 271 |
| 2026-10-03 20:27:06 | `ProductionConsumptionSettlement` | 2026-09-08 08:00 | 2026-09-07 | 26 |
| 2026-10-03 20:27:06 | `GenerationProdTypeExchange, Preliminary` | 2026-09-08 23:00 | 2026-09-08 | 25 |
| 2026-10-03 20:27:06 | `ConsumptionGridAreaHour` | 2026-09-23 23:00 | 2026-09-23 | 10 |
| 2026-10-03 20:27:06 | `GenerationProdTypeExchange` | 2026-10-03 19:00 | 2026-10-02 | 1 |
| 2026-10-03 20:27:06 | `ElectricityProdex5MinRealtime` | 2026-10-03 20:25 | 2026-10-02 | 1 |
| 2026-10-03 20:27:06 | `ElectricityBalanceNonv` | 2026-01-06 13:15 | 2026-01-05 | 271 |

- `ProductionConsumptionSettlement` is not a clean measurement today: its `caution` says it is "not updated
  from 17 September until the implementation date" and it has in fact not moved past
  2026-09-08 08:00. What it does show: when the updates
  stopped (17 September according to the caution), the newest data was from 8 September, so the dataset was
  about 9 days behind then. The exact time of the last update is not known.
- `GenerationProdTypeExchange` shows the same edge from the other side: its newest "Preliminary" record (the
  settlement-based version, "8-10 days delay" in its metadata, https://api.energidataservice.dk/meta/dataset/GenerationProdTypeExchange) is
  2026-09-08 23:00; everything newer is "Initial"
  (real-time).
- `ConsumptionGridAreaHour` is the live measurement. It is the other hourly consumption dataset from DataHub, its
  description states the same delay ("Data is updated with a 9-15 day delay."), and its `caution` says it "is now
  updating again" since 28 September. It was 10 days behind
  when queried.
- `ElectricityProdex5MinRealtime` was 2 minutes behind.

### 1.3 Conclusion

**Consumption of day d-2 at 12:00 on day d-1: no.** At the deadline, day d-2 ended 12 hours ago. The dataset's
metadata gives a delay of 9-15 days, the 2022 and 2023 catalogues give 8 days at the earliest, the dataset stood
about 9 days behind when its updates were paused, and the comparable DataHub dataset is
10 days behind today. No source points to a delay shorter
than 8 days at any time.

**Consumption of day d-7 at 12:00 on day d-1: no.** Day d-7 ended 5.5 days before the deadline, which is still
inside the 8 days. Both consumption features use values that were not published when the bid had to be made.

Two further points follow from the documentation:

- The values in `data/production_consumption.parquet` are the revised ones (fetched after the test period), not
  the first release. Even at a lag that was published in time, the value available then could differ a little
  from the one in the file ("99% correct after 15 days").
- `hours_before_delivery` in `01_build_features.py` passes any consumption lag of 2 days or more, so its check
  does not catch this.

### 1.4 What was available in time

| dataset | column | resolution | history | publication lag | in time for d-2? |
|---|---|---|---|---|---|
| `ElectricityProdex5MinRealtime` | sum of `ProductionLt100MW`, `ProductionGe100MW`, `OffshoreWindPower`, `OnshoreWindPower`, `SolarPower` and the six `Exchange...` columns (MW) | 5 minutes (PT5M) | `dataFrom` 2015-01-01; DK1 rows from 2020-12-01 00:00 downloaded | minutes: newest record 2 minutes old when queried | yes: d-2, and d-1 up to the morning |
| `ElectricityBalanceNonv` | `TotalLoad` (MWh/h) | 1 hour; 15 minutes since 2025-04-23 | `dataFrom` 2017-01-01; discontinued, newest row 2026-01-06 13:15 | not stated in the metadata and no longer measurable | unclear |
| `GenerationProdTypeExchange` | `GrossCon` | 1 hour (PT1H) | `dataFrom` 2015-01-01, but `published` 2025-11-17 | "Initial" version shortly after the hour | no: published after the test period, and its history holds settlement values |
| `PowerSystemRightNow` | production and exchange columns, DK1 and DK2 together for production | 1 minute (PT1M) | `dataFrom` 2018-10-31 | minutes | no: production is not split by price area |
| `ProductionConsumptionSettlement`, older lag | `GrossConsumptionMWh` | 1 hour | 2005 | 9-15 days (documented) | d-16 and older under the documented worst case |
| `ConsumptionGridAreaHour` | `ConsumptionkWh` per grid area | 1 hour | `dataFrom` 2021-01-01 | 9-15 days (documented) | no better than the settlement dataset |

Sources: `dataFrom`, `published`, `resolution`, `comment` and `caution` of each dataset's metadata
(`https://api.energidataservice.dk/meta/dataset/<name>`, saved as `meta_<name>.json` in the temp folder), and
the newest-record queries above.

**Settlement data at an older lag.** With "9-15 days", day d-k was published by noon on d-1 if k - 1 days are
enough. The documented worst case (15 days) gives d-16; the documented best case (9 days, with the
daily update "after 8:30 CET") gives d-10; today's live measurement gives d-11. Which lag held on a typical day of 2021-2025 cannot be
established from the API, so d-16 is the only lag the documentation supports for every day. Part 2
uses d-16 and d-21 (d-21 is the same weekday as d).

**`ElectricityProdex5MinRealtime` is the candidate that works.** Its metadata: "The electricity production and
exchange in MW in 5 minutes intervals and updated every 5 minutes." and "The total load, including loses, is
calculated as the sum of production from power plants, solar and wind power plus the exchange to Germany,
Sweden, Norway, and The Netherlands." It was published on 2020-01-01,
before the first training day, and its history is the real-time data itself ("Errors will occur, and will
generally not be corrected"). Script 21 downloaded DK1 from 2020-12-01 to 2025-09-30
(508,126 rows), took the hourly mean of the sum of the production and exchange columns, and
compared it with `GrossConsumptionMWh` of the same hour from 2020-12-11 on (the first day any
variant in Part 2 uses):

| hourly load from | hours | hours missing | correlation with settlement | mean settlement (MWh) | mean difference | mean absolute difference | mean absolute % difference |
|---|---|---|---|---|---|---|---|
| `ElectricityProdex5MinRealtime` | 42,119 | 12 | 0.9640 | 2,664.5 | -72.1 | 94.3 | 3.49% |
| `ElectricityBalanceNonv` | 42,119 | 17 | 0.9333 | 2,664.5 | -148.5 | 164.3 | 5.79% |

- Hours missing per year, `ElectricityProdex5MinRealtime`: 1 in 2021, 1 in 2022, 10 in 2025;
  `ElectricityBalanceNonv`: 1 in 2021, 1 in 2022, 1 in 2023, 14 in 2025. A missing value stays missing in the
  feature, as for the wind and solar forecasts in `01_build_features.py`.
- The metadata does not state the sign of the exchange columns for this dataset. Imports are taken as positive,
  as `ElectricityBalanceNonv` states for its own columns; the correlation above is the check that this is right.
- The real-time load is lower than the settlement consumption on average. The settlement column description
  gives one reason: `GrossConsumptionMWh` "Includes \"Commercial power self-consumption\"", and it includes
  solar and local self-consumption, which a grid measurement does not see.
- `ElectricityBalanceNonv` has an hourly `TotalLoad` and existed during the test year, but it is discontinued
  (2026-01-06), changed to 15-minute rows on 2025-04-23 with gaps around the change (its `caution`), and its
  publication lag is not documented. It is listed for completeness and not used in Part 2.

## Part 2: how much does it matter?

Part 1 says no for both lags, so Part 2 was run. The brief's variant b ("replace d-2, keep d-7") no longer fits,
because d-7 has the same problem. Three alternatives are compared with the current features instead. In each,
both consumption features are replaced or removed, at the same position in the feature list:

- **a)** current: settlement consumption of d-2 and d-7 (not available in time)
- **b)** real-time load of d-2 and d-7 from `ElectricityProdex5MinRealtime` (available in time)
- **c)** settlement consumption of d-16 and d-21 (available in time under the documented worst case)
- **d)** no consumption feature

Every fit is `03_daily_forecasts.py` for one day: the window of the last 4 years ending on
d-1, the parameters and the 2,562 trees of `ml/output/params_tuned.json`, no early stopping.
The hyperparameters were tuned with the current features and were not tuned again. Variant a reproduces the
saved forecasts in `ml/output/daily_forecasts.parquet` on all 60 days (largest difference
0.0e+00).

### 2.1 Importance of the consumption features

Gain importance (`feature_importance("gain")`, as a share of the model's total gain) in the current model,
variant a, for 10 test days: 2024-10-04, 2024-11-10, 2024-12-16, 2025-01-21, 2025-02-26, 2025-04-04, 2025-05-10, 2025-06-15, 2025-07-21, 2025-08-26. The table
has the 10 features with the highest mean share.
There are 114 features; the 96 price features together hold
68.9% of the gain on average.

| feature | rank by mean share | mean share of gain | lowest | highest | rank over the 10 days |
|---|---|---|---|---|---|
| `price_d1_h23` | 1 | 20.96% | 19.26% | 22.38% | 1 to 1 |
| `hour` | 2 | 8.94% | 8.10% | 9.76% | 2 to 2 |
| `solar_da_d1` | 3 | 3.83% | 3.62% | 4.21% | 3 to 3 |
| `price_d1_h22` | 4 | 2.95% | 2.06% | 3.68% | 4 to 6 |
| `consumption_d7` | 5 | 2.90% | 2.73% | 3.06% | 4 to 6 |
| `solar_da_d7` | 6 | 2.87% | 2.71% | 2.99% | 4 to 6 |
| `consumption_d2` | 7 | 1.89% | 1.76% | 1.99% | 7 to 7 |
| `wind_onshore_da_d7` | 8 | 1.80% | 1.71% | 1.87% | 8 to 10 |
| `wind_onshore_da_d1` | 9 | 1.79% | 1.71% | 1.87% | 8 to 11 |
| `wind_offshore_da_d1` | 10 | 1.77% | 1.63% | 1.90% | 8 to 11 |

### 2.2 Effect on accuracy

60 test days: every 6th test day starting with the 4th (2024-10-04,
2024-10-10, ..., 2025-09-25); 20 in Nov-Feb and
40 in Mar-Oct. All 24 hours of each day, equal weight. For scale: the MAE of the saved
forecast over all 363 test days is 177.2.

| season | days | forecast | MAE | RMSE | MAE minus current | standard error of that difference |
|---|---|---|---|---|---|---|
| all | 60 | naive (price 24 hours earlier) | 252.4 | 373.6 |  |  |
| all | 60 | a) current: settlement consumption d-2 and d-7 | 172.1 | 264.6 |  |  |
| all | 60 | b) real-time load d-2 and d-7 | 171.0 | 264.2 | -1.1 | 3.2 |
| all | 60 | c) settlement consumption d-16 and d-21 | 174.8 | 266.9 | +2.7 | 3.0 |
| all | 60 | d) no consumption feature | 176.5 | 274.9 | +4.4 | 3.3 |
| Nov-Feb | 20 | naive (price 24 hours earlier) | 319.5 | 477.3 |  |  |
| Nov-Feb | 20 | a) current: settlement consumption d-2 and d-7 | 200.3 | 335.3 |  |  |
| Nov-Feb | 20 | b) real-time load d-2 and d-7 | 191.1 | 326.2 | -9.1 | 7.3 |
| Nov-Feb | 20 | c) settlement consumption d-16 and d-21 | 204.9 | 336.7 | +4.6 | 7.5 |
| Nov-Feb | 20 | d) no consumption feature | 208.8 | 350.8 | +8.5 | 7.5 |
| Mar-Oct | 40 | naive (price 24 hours earlier) | 218.8 | 309.0 |  |  |
| Mar-Oct | 40 | a) current: settlement consumption d-2 and d-7 | 158.0 | 221.0 |  |  |
| Mar-Oct | 40 | b) real-time load d-2 and d-7 | 160.9 | 226.9 | +2.9 | 2.9 |
| Mar-Oct | 40 | c) settlement consumption d-16 and d-21 | 159.7 | 223.9 | +1.7 | 2.5 |
| Mar-Oct | 40 | d) no consumption feature | 160.4 | 227.7 | +2.4 | 3.3 |

The standard error is that of the mean over days of the daily MAE difference (standard deviation over days /
sqrt(days)). A difference smaller than about twice its standard error cannot be told from zero on this sample.

How far each alternative forecast is from the current one. Per day the absolute difference is averaged over the
24 hours; the table gives the mean and the maximum of that over the days, and the largest single hour.

| season | forecast | mean absolute difference per day | largest day | date of the largest day | largest single hour |
|---|---|---|---|---|---|
| all | b) real-time load d-2 and d-7 | 30.8 | 76.0 | 2025-02-14 | 154.7 |
| all | c) settlement consumption d-16 and d-21 | 34.9 | 90.7 | 2024-12-16 | 202.2 |
| all | d) no consumption feature | 35.6 | 92.9 | 2025-02-26 | 177.3 |
| Nov-Feb | b) real-time load d-2 and d-7 | 34.9 | 76.0 | 2025-02-14 | 154.7 |
| Nov-Feb | c) settlement consumption d-16 and d-21 | 43.4 | 90.7 | 2024-12-16 | 166.8 |
| Nov-Feb | d) no consumption feature | 42.2 | 92.9 | 2025-02-26 | 177.3 |
| Mar-Oct | b) real-time load d-2 and d-7 | 28.7 | 62.4 | 2025-06-09 | 152.7 |
| Mar-Oct | c) settlement consumption d-16 and d-21 | 30.7 | 59.2 | 2025-06-21 | 202.2 |
| Mar-Oct | d) no consumption feature | 32.2 | 62.4 | 2025-09-19 | 152.8 |

### 2.3 What a full fix would take

Nothing below was run. Times marked "not measured" are my estimate from what the step does. The refit time is
the mean of the 60 variant-a refits of this script on this PC. The solver hours are the sum of
`day_seconds` in the saved day files; they are what those runs took on the machine that made them, and the MILPs
that stop at the 300 s limit take the same time again on any machine.

| step | why | rerun? | time |
|---|---|---|---|
| new fetch script | download the replacement consumption series | yes, new | about 5 minutes (the real-time download in diagnostic 21 took about that; measured once) |
| `01_build_features.py` | new consumption columns, corrected availability rule | yes | under a minute (not measured) |
| `02_tune.py` | the hyperparameters and the number of trees were tuned with the current features | your call | not measured; 50 Optuna trials |
| `03_daily_forecasts.py` | 1,545 daily refits | yes | about 4.1 hours (9.6 s per refit here x 1,545 days) |
| `04_evaluate_forecast.py` | MAE, Diebold-Mariano, figure | yes | seconds (not measured) |
| `04b_select_library_start.py` | the library start may change | yes | seconds to a minute (not measured) |
| `05_residual_library.py`, `06_scenarios.py` | new residuals, new scenarios | yes | seconds (not measured) |
| `07_evaluate_scenarios.py` | coverage, CRPS, figures | yes | seconds to a minute (not measured) |
| `08_imbalance_prices.py` | does not use the forecast | no |  |
| `09_optimize_days.py`, risk-neutral | 363 days | yes | about 9.7 hours (`day_seconds` of the saved day files) |
| `09_optimize_days.py`, CVaR | 121 days | yes | about 55.6 hours (`day_seconds` of the saved day files) |
| `10_summarize.py` | summary tables | yes | seconds (not measured) |
| diagnostics 11, 12, 13, 14 | read the scenarios and day files | yes | minutes (not measured) |
| diagnostic 15 (recentred run) | 363 MILP days | yes | about 13.0 hours (`day_seconds` of its day files) |
| diagnostic 16 | summary of 15 | yes | seconds (not measured) |
| diagnostic 17 (tight gap) | 10 MILP days | yes | about 0.1 hours (`day_seconds` of its day files) |
| diagnostics 18, 19, 20 | thesis checks and figures; every number in the thesis changes | yes | minutes (not measured) |

- Forecasts and scenarios (steps 01 to 07): about 4.1 hours, nearly all of it step 03.
- Optimization (step 09): about 65 hours of solver time, of which the CVaR part is
  56. With diagnostics 15 and 17: about 78 hours. In 10-hour night sessions that
  is 8 nights.
- Every number, table and figure in the results chapter would change, so the text has to be gone through again.

## Summary

**Part 1.3 in one sentence.** No: `ProductionConsumptionSettlement` is published 8 days after the delivery day at
the earliest (9-15 days according to its metadata today), so neither the d-2 nor the d-7 consumption value was
available at 12:00 on day d-1, and the claim that every input is known before the bids close does not hold for
these two features.

**Size of the effect on forecast MAE.** Small, and not distinguishable from zero on the 60 days.
Current features: MAE 172.1. With the real-time load, which was available in time: 171.0
(-1.1, standard error 3.2). With settlement data at d-16 and d-21:
174.8 (+2.7, standard error 3.0). With no consumption feature at all:
176.5 (+4.4, standard error 3.3). The largest change is
2.6% of the MAE. The two features hold
4.8% of the model's gain. The individual forecasts do move: the hourly
forecast changes by 30.8 on average with the real-time load (35.6 with no consumption
feature), so single days in the optimization would come out differently even though the accuracy is the same.
What that does to the profit comparison was not tested, because it needs the MILPs.

**Recommendation: leave the results as they are and correct the claim in the thesis.** The reasons:

- The look-ahead is real, but it buys no accuracy. Replacing the two features with data that was available in
  time gives the same MAE within the noise, in both seasons, and even removing them costs at most
  2.6%.
- A rerun costs about 4 hours of refits and about 78 solver hours
  (8 nights), and replaces every number, table and figure in the results chapter,
  for a forecast that is as accurate as the current one.
- The comparison between the strategies uses the same forecast and the same scenarios for all of them, so a
  forecast of the same accuracy is not expected to change which strategy comes out ahead. This last point is an
  argument, not a result.

What the thesis should then say: that the consumption features are settlement values from
`ProductionConsumptionSettlement`, which are published 9-15 days after the delivery day and so were not known at
the deadline; that a near-real-time measurement of the same quantity (`ElectricityProdex5MinRealtime`) was; and
that refitting on 60 test days with that measurement, or without any consumption feature, changes the
MAE by -1.1 and +4.4 DKK/MWh (this file, section 2.2). The sentence that every input is
known before the bids close has to be changed either way.

If a clean pipeline matters more than the time, the rerun to choose is variant b (real-time load at d-2 and
d-7): it keeps the model as it is and only changes the source of two columns. A cheaper middle way is to rerun
only steps 01 to 07 with variant b into a separate folder (about 4 hours), which gives the
forecast accuracy for all 363 days without touching the optimization.

Not established in this report: the publication lag on each single day of 2021-2025 (the API has no publication
time), the wording of the dataset page during the test year, and the effect on realized profits.
