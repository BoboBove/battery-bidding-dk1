### Point forecast, test period

Written by `ml/final/f04_forecast_eval.py`. 2024-10-01 to 2025-09-30,
363 days, all 24 hours with equal weight, DKK/MWh. "new" is the daily recalibrated forecast with the
real-time load features and the retuned hyperparameters; "v1" is the forecast in `ml/output_v1/`; "naive" is the
price 24 hours earlier.

| season | days | forecast | MAE | RMSE | mean error (actual - forecast) | MAE / MAE naive |
|---|---|---|---|---|---|---|
| all | 363 | new | 175.81 | 291.43 | 5.73 | 0.72 |
| all | 363 | v1 | 177.24 | 293.10 | 7.35 | 0.73 |
| all | 363 | naive | 243.02 | 376.94 | 3.90 | 1.00 |
| Nov-Feb | 120 | new | 227.16 | 397.74 | 22.34 | 0.72 |
| Nov-Feb | 120 | v1 | 232.59 | 402.02 | 27.85 | 0.74 |
| Nov-Feb | 120 | naive | 315.71 | 489.73 | 4.90 | 1.00 |
| Mar-Oct | 243 | new | 150.45 | 220.80 | -2.47 | 0.73 |
| Mar-Oct | 243 | v1 | 149.90 | 220.26 | -2.78 | 0.72 |
| Mar-Oct | 243 | naive | 207.12 | 306.28 | 3.40 | 1.00 |

The new forecast differs from the v1 forecast by 33.0 on average per hour (largest hour
340.4; largest daily mean 270.2 on 2024-12-13).

Diebold-Mariano on the daily sum of absolute errors, long-run variance with a uniform window of L lags
(`common.dm_uniform`, the estimator of the thesis). The differential is the loss of the second-named forecast
minus the loss of the first-named, so a positive DM means the first-named is more accurate. The one-sided p-value
is for H1 "the first-named forecast is more accurate".

| comparison | N | mean differential per day | L | DM | p one-sided | p two-sided | variance <= 0 |
|---|---|---|---|---|---|---|---|
| new against naive | 363 | 1,613.0688 | 0 | 8.8581 | 0.0000 | 0.0000 | no |
| new against naive | 363 | 1,613.0688 | 7 | 8.6952 | 0.0000 | 0.0000 | no |
| v1 against naive | 363 | 1,578.7944 | 0 | 8.4965 | 0.0000 | 0.0000 | no |
| v1 against naive | 363 | 1,578.7944 | 7 | 8.5996 | 0.0000 | 0.0000 | no |
| new against v1 | 363 | 34.2744 | 0 | 1.2310 | 0.1092 | 0.2183 | no |
| new against v1 | 363 | 34.2744 | 7 | 1.4351 | 0.0756 | 0.1513 | no |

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
