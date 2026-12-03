"""
Step 3: Daily recalibrated point forecasts (Lago et al. 2021, Sec. 5.6 and the
checklist in Sec. 7).

For every delivery day d, from the earliest residual-library candidate through
the end of the test period:
  1. refit LightGBM on the last TRAIN_WINDOW_YEARS (4) years of data ending on
     day d-1. The data start on 2021-01-01, so early windows are shorter.
  2. forecast the 24 hours of day d with that model.

Every forecast is therefore made by a model that has seen exactly the data
available before the bid deadline, the same way in the residual library as in
the test period. The hyperparameters and the number of trees come from step 2
and stay fixed. There is no early stopping in the refits, since that would
need a validation set inside every window.

Input:  ml/output/features.parquet, ml/output/params_tuned.json
Output: ml/output/daily_forecasts.parquet (date, hour, split, price, forecast)
"""

import json
import time

import lightgbm as lgb
import pandas as pd

from config import (DAILY_FORECASTS_PATH, FEATURES, FEATURES_PATH, LIBRARY_CANDIDATES, PARAMS_PATH,
                    TARGET, TEST, TRAIN, TRAIN_WINDOW_YEARS)

df = pd.read_parquet(FEATURES_PATH)
tuned = json.loads(PARAMS_PATH.read_text())
data_start = pd.Timestamp(TRAIN[0])   # 2020 is left out because of COVID (config.py)

first_day = pd.Timestamp(min(LIBRARY_CANDIDATES))
days = sorted(d for d in df["date"].unique() if first_day <= d <= pd.Timestamp(TEST[1]))
print(f"{len(days)} days to forecast, {tuned['best_iteration']} trees per model")

started = time.time()
forecasts = []
for n, day in enumerate(days, 1):
    window_start = max(data_start, day - pd.DateOffset(years=TRAIN_WINDOW_YEARS))
    train = df[(df["date"] >= window_start) & (df["date"] < day)]   # up to and including d-1
    model = lgb.train(tuned["params"], lgb.Dataset(train[FEATURES], train[TARGET]),
                      num_boost_round=tuned["best_iteration"])
    target = df[df["date"] == day]
    forecasts.append(target[["date", "hour", "split", "price"]]
                     .assign(forecast=model.predict(target[FEATURES])))
    if n % 100 == 0 or n == len(days):
        print(f"  {n}/{len(days)} days, {day:%Y-%m-%d}, window {window_start:%Y-%m-%d} to "
              f"{day - pd.Timedelta(days=1):%Y-%m-%d}, {time.time() - started:.0f} s", flush=True)

out = pd.concat(forecasts, ignore_index=True)
out.to_parquet(DAILY_FORECASTS_PATH, index=False)
print(f"Saved {DAILY_FORECASTS_PATH}: {out['date'].nunique()} days")
