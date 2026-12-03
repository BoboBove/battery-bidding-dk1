"""
Final run, step 3: daily recalibrated point forecasts, resumable.

The fit for one day is the loop body of 03_daily_forecasts.py, unchanged:
refit LightGBM on the last TRAIN_WINDOW_YEARS years ending on d-1 with the
tuned parameters and number of trees, forecast day d. What is new is that the
days of one period are done at a time and the file is saved as the run goes:

  --period pretest   2021-07-01 (earliest library candidate) to the last
                     validation day. Done once, before the final run. No row of
                     the test period is loaded.
  --period test      the test period, in the final run (needs --final-run)

Days already in the output file are skipped, so the script can be stopped and
started again. With --workers N the days are split over N processes with
cores/N threads each; the forecasts are the same as with one process
(checked in plan_and_decisions.md), it is only faster.

Usage (from the project folder):
  python ml/final/f03_forecasts.py --period pretest --workers 3
  python ml/final/f03_forecasts.py --period test --final-run

Input:  <out>/features.parquet, <out>/params_tuned.json
Output: <out>/daily_forecasts.parquet (date, hour, split, price, forecast and the run stamp)
"""

import argparse
import json
import os
import time
from concurrent.futures import ProcessPoolExecutor, as_completed

import common
import lightgbm as lgb
import pandas as pd

from config import DAILY_FORECASTS_PATH, FEATURES, FEATURES_PATH, PARAMS_PATH, TARGET, TRAIN, TRAIN_WINDOW_YEARS

SAVE_EVERY = 30   # days between two saves of the output file


def load_features(period):
    df = pd.read_parquet(FEATURES_PATH)
    if period != "test":
        df = common.before_test(df)   # nothing of the test period is in memory
    return df


def forecast_days(period, days, threads):
    """Fit and forecast the given days. Runs in a worker process, which loads the features itself."""
    df = load_features(period)
    tuned = json.loads(PARAMS_PATH.read_text())
    params = dict(tuned["params"])
    if threads:
        params["num_threads"] = threads
    data_start = pd.Timestamp(TRAIN[0])   # 2020 is left out because of COVID (config.py)
    out = []
    for day in days:
        window_start = max(data_start, day - pd.DateOffset(years=TRAIN_WINDOW_YEARS))
        train = df[(df["date"] >= window_start) & (df["date"] < day)]   # up to and including d-1
        model = lgb.train(params, lgb.Dataset(train[FEATURES], train[TARGET]),
                          num_boost_round=tuned["best_iteration"])
        target = df[df["date"] == day]
        out.append(target[["date", "hour", "split", "price"]].assign(forecast=model.predict(target[FEATURES])))
    return pd.concat(out, ignore_index=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Daily recalibrated forecasts for one period, resumable.")
    common.add_period_argument(parser, choices=("pretest", "test"))
    parser.add_argument("--workers", type=int, default=1, help="processes to split the days over (default 1)")
    parser.add_argument("--hours", type=float, default=None, help="stop starting new batches after this many hours")
    args = parser.parse_args()
    common.check_period(args)
    log = common.Log("f03_forecasts")

    df = load_features(args.period)
    start, end = common.PERIODS[args.period]
    days = sorted(d for d in df["date"].unique() if pd.Timestamp(start) <= d <= pd.Timestamp(end))
    done = pd.read_parquet(DAILY_FORECASTS_PATH) if DAILY_FORECASTS_PATH.exists() else None
    if args.period == "test":
        assert done is not None, "run --period pretest first"
    todo = [d for d in days if done is None or d not in set(done["date"])]
    tuned = json.loads(PARAMS_PATH.read_text())
    log.line(f"{args.period}: {len(days)} days, {len(days) - len(todo)} already saved, {len(todo)} to forecast, "
             f"{tuned['best_iteration']} trees per model, {args.workers} worker(s)")
    if not todo:
        raise SystemExit
    common.keep_awake()

    threads = max(1, os.cpu_count() // args.workers) if args.workers > 1 else None
    batches = [todo[i:i + SAVE_EVERY] for i in range(0, len(todo), SAVE_EVERY)]
    started = time.time()
    for n, batch in enumerate(batches, 1):
        if args.hours is not None and time.time() - started >= args.hours * 3600:
            log.line(f"Time budget of {args.hours:g} hours used up. Start the script again to resume.")
            break
        if args.workers == 1:
            parts = [forecast_days(args.period, batch, None)]
        else:
            chunks = [batch[i::args.workers] for i in range(args.workers)]
            with ProcessPoolExecutor(args.workers) as pool:
                futures = [pool.submit(forecast_days, args.period, chunk, threads) for chunk in chunks if chunk]
                parts = [f.result() for f in as_completed(futures)]
        new = common.stamp_table(pd.concat(parts, ignore_index=True))
        done = new if done is None else pd.concat([done, new], ignore_index=True)
        done = done.sort_values(["date", "hour"]).reset_index(drop=True)
        common.save_atomically(DAILY_FORECASTS_PATH, lambda f: done.to_parquet(f, index=False))
        spent = time.time() - started
        left = spent / n * (len(batches) - n)
        log.line(f"  saved through batch {n}/{len(batches)} ({batch[-1]:%Y-%m-%d}), {done['date'].nunique()} days in the "
                 f"file, {spent / sum(len(b) for b in batches[:n]):.1f} s per day, about {common.duration(left)} left")
    log.line(f"Saved {DAILY_FORECASTS_PATH}: {done['date'].nunique()} days, "
             f"{done['date'].min():%Y-%m-%d} to {done['date'].max():%Y-%m-%d}")
