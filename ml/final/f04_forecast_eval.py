"""
Final run, step 4: accuracy of the daily recalibrated point forecast, next to
the v1 forecast and the naive forecast (thesis: "Validation and evaluation").

  - MAE and RMSE, all days and by season
  - multivariate Diebold-Mariano test on the daily sum of absolute errors, with
    the long-run variance of Diebold and Mariano (1995), L = 0 and L = 7, as in
    the thesis (common.dm_uniform): new forecast against naive, and against v1

  --period val    before the final run; no row of the test period is loaded
  --period test   in the final run (needs --final-run)

Usage (from the project folder): python ml/final/f04_forecast_eval.py --period val

Input:  <out>/daily_forecasts.parquet, <out>/features.parquet (naive forecast),
        ml/output_v1/daily_forecasts.parquet (the v1 forecast)
Output: <out>/validation/forecast_eval_val.md and .csv, or <out>/results/forecast_eval_test.md and .csv
"""

import argparse
import json

import common
import numpy as np
import pandas as pd

from config import DAILY_FORECASTS_PATH, FEATURES_PATH, ML_DIR, OUT_DIR, PARAMS_PATH, TARGET

parser = argparse.ArgumentParser(description="Accuracy of the point forecast against v1 and the naive forecast.")
common.add_period_argument(parser, choices=("val", "test"))
args = parser.parse_args()
common.check_period(args)
out_dir = OUT_DIR / ("validation" if args.period == "val" else "results")
out_dir.mkdir(exist_ok=True)


def read(path, columns=None):
    table = pd.read_parquet(path, columns=columns)
    return common.period_days(table if args.period == "test" else common.before_test(table), args.period)


new = read(DAILY_FORECASTS_PATH)[["date", "hour", TARGET, "forecast"]]
v1 = read(ML_DIR / "output_v1" / "daily_forecasts.parquet")[["date", "hour", TARGET, "forecast"]]
naive = read(FEATURES_PATH, ["date", "hour", "naive"])   # defined in step 01: the price 24 hours earlier
both = new.merge(v1, on=["date", "hour"], suffixes=("", "_v1")).merge(naive, on=["date", "hour"])
assert len(both) == len(new) == len(v1) and (both[TARGET] == both[f"{TARGET}_v1"]).all()
assert both["naive"].notna().all()


def matrix(column):
    return both.pivot(index="date", columns="hour", values=column)


actual = matrix(TARGET)
forecasts = {"new": matrix("forecast").to_numpy(), "v1": matrix("forecast_v1").to_numpy(),
             "naive": matrix("naive").to_numpy()}
dates, actual = actual.index, actual.to_numpy()
masks = common.season_masks(dates)

rows = []
for season, mask in masks.items():
    if not mask.any():
        continue
    for name, fc in forecasts.items():
        error = actual[mask] - fc[mask]
        rows.append({"season": season, "days": int(mask.sum()), "forecast": name,
                     "MAE": np.abs(error).mean(), "RMSE": np.sqrt((error ** 2).mean()),
                     "mean error (actual - forecast)": error.mean()})
accuracy = pd.DataFrame(rows)
naive_mae = accuracy[accuracy["forecast"] == "naive"].set_index("season")["MAE"]
accuracy["MAE / MAE naive"] = accuracy["MAE"] / accuracy["season"].map(naive_mae).to_numpy()
accuracy.to_csv(out_dir / f"forecast_eval_{args.period}.csv", index=False)
common.write_stamp(out_dir / f"forecast_eval_{args.period}.csv")

# Daily loss: the sum of the 24 absolute errors. The differential is the loss of
# the reference minus the loss of the new forecast, so positive means the new
# forecast is more accurate.
loss = {name: np.abs(actual - fc).sum(axis=1) for name, fc in forecasts.items()}
dm_rows = []
for better, reference in [("new", "naive"), ("v1", "naive"), ("new", "v1")]:
    diff = loss[reference] - loss[better]
    for lag in (0, 7):
        dm, long_run = common.dm_uniform(diff, lag)
        dm_rows.append({"comparison": f"{better} against {reference}", "N": len(diff),
                        "mean differential per day": diff.mean(), "L": lag, "DM": dm,
                        "p one-sided": common.p_one_sided(dm), "p two-sided": common.p_two_sided(dm),
                        "variance <= 0": long_run <= 0})
dm = pd.DataFrame(dm_rows)
dm.to_csv(out_dir / f"forecast_dm_{args.period}.csv", index=False)
common.write_stamp(out_dir / f"forecast_dm_{args.period}.csv")

tuned = json.loads(PARAMS_PATH.read_text())
tuned_v1 = json.loads((ML_DIR / "output_v1" / "params_tuned.json").read_text())
param_rows = [{"hyperparameter": k, "v1": tuned_v1["params"][k], "new": tuned["params"][k]}
              for k in ["learning_rate", "num_leaves", "max_depth", "min_data_in_leaf", "feature_fraction",
                        "bagging_fraction", "lambda_l1", "lambda_l2"]]
param_rows.append({"hyperparameter": "number of trees (early stopping)", "v1": tuned_v1["best_iteration"],
                   "new": tuned["best_iteration"]})
param_rows.append({"hyperparameter": "validation MAE of the tuning model", "v1": tuned_v1["val_mae"],
                   "new": tuned["val_mae"]})
params = pd.DataFrame(param_rows)
params["v1"] = params["v1"].map(lambda x: f"{x:.6g}")
params["new"] = params["new"].map(lambda x: f"{x:.6g}")

largest = np.abs(forecasts["new"] - forecasts["v1"])
text = f"""### Point forecast, {args.period} period

Written by `ml/final/f04_forecast_eval.py`. {common.PERIODS[args.period][0]} to {common.PERIODS[args.period][1]},
{len(dates)} days, all 24 hours with equal weight, DKK/MWh. "new" is the daily recalibrated forecast with the
real-time load features and the retuned hyperparameters; "v1" is the forecast in `ml/output_v1/`; "naive" is the
price 24 hours earlier.

{common.md_table(accuracy, digits=2)}

The new forecast differs from the v1 forecast by {largest.mean():.1f} on average per hour (largest hour
{largest.max():.1f}; largest daily mean {largest.mean(axis=1).max():.1f} on {dates[largest.mean(axis=1).argmax()]:%Y-%m-%d}).

Diebold-Mariano on the daily sum of absolute errors, long-run variance with a uniform window of L lags
(`common.dm_uniform`, the estimator of the thesis). The differential is the loss of the second-named forecast
minus the loss of the first-named, so a positive DM means the first-named is more accurate. The one-sided p-value
is for H1 "the first-named forecast is more accurate".

{common.md_table(dm, digits=4)}

Hyperparameters (`params_tuned.json`), from `02_tune.py` unchanged: Optuna TPE, 50 trials, seed 42, early
stopping after 100 trees, objective = validation MAE of a model fitted on the training period.

{common.md_table(params)}
"""
(out_dir / f"forecast_eval_{args.period}.md").write_text(text, encoding="utf-8")
common.write_stamp(out_dir / f"forecast_eval_{args.period}.md")
print(text)
