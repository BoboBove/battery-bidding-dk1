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
