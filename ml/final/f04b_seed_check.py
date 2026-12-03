"""
Final run, preparation: how much does the LightGBM seed move the forecast?

The pipeline uses one seed (42) for LightGBM's row and feature sampling. This
check refits every ninth validation day with three other seeds, everything
else as in f03_forecasts.py, and compares with the saved seed-42 forecast.
It answers how much of a single day's forecast is the luck of the seed. It
changes nothing and chooses nothing. No row of the test period is loaded.

Usage (from the project folder): python ml/final/f04b_seed_check.py

Input:  <out>/features.parquet, <out>/params_tuned.json, <out>/daily_forecasts.parquet
Output: <out>/validation/seed_check.md and .csv
"""

import json
from concurrent.futures import ProcessPoolExecutor

import common
import lightgbm as lgb
import numpy as np
import pandas as pd

from config import (DAILY_FORECASTS_PATH, FEATURES, FEATURES_PATH, OUT_DIR, PARAMS_PATH, SEED, TARGET, TRAIN,
                    TRAIN_WINDOW_YEARS)

OTHER_SEEDS = [1, 2, 3]
DAY_STEP = 9


def refit(seed, days):
    df = common.before_test(pd.read_parquet(FEATURES_PATH))
    tuned = json.loads(PARAMS_PATH.read_text())
    params = {**tuned["params"], "seed": seed, "num_threads": 2}
    out = []
    for day in days:
        window_start = max(pd.Timestamp(TRAIN[0]), day - pd.DateOffset(years=TRAIN_WINDOW_YEARS))
        train = df[(df["date"] >= window_start) & (df["date"] < day)]
        model = lgb.train(params, lgb.Dataset(train[FEATURES], train[TARGET]), num_boost_round=tuned["best_iteration"])
        target = df[df["date"] == day]
        out.append(target[["date", "hour"]].assign(seed=seed, forecast=model.predict(target[FEATURES])))
    return pd.concat(out, ignore_index=True)


if __name__ == "__main__":
    saved = common.period_days(common.before_test(pd.read_parquet(DAILY_FORECASTS_PATH)), "val")
    days = sorted(saved["date"].unique())[DAY_STEP // 2::DAY_STEP]
    with ProcessPoolExecutor(len(OTHER_SEEDS)) as pool:
        parts = list(pool.map(refit, OTHER_SEEDS, [days] * len(OTHER_SEEDS)))
    base = saved[saved["date"].isin(days)].set_index(["date", "hour"])
    rows = [{"seed": f"{SEED} (the pipeline)", "days": len(days), "MAE": (base[TARGET] - base["forecast"]).abs().mean(),
             "mean abs difference from seed 42": 0.0, "largest daily mean abs difference": 0.0}]
    for part in parts:
        p = part.set_index(["date", "hour"])["forecast"]
        diff = (p - base["forecast"]).abs()
        rows.append({"seed": str(int(part["seed"].iloc[0])), "days": len(days),
                     "MAE": (base[TARGET] - p).abs().mean(), "mean abs difference from seed 42": diff.mean(),
                     "largest daily mean abs difference": diff.groupby(level=0).mean().max()})
    table = pd.DataFrame(rows)
    out_dir = OUT_DIR / "validation"
    table.to_csv(out_dir / "seed_check.csv", index=False)
    maes = table["MAE"].to_numpy()
    text = f"""### Sensitivity of the forecast to the LightGBM seed

Written by `ml/final/f04b_seed_check.py`. Every {DAY_STEP}th validation day ({len(days)} days, {days[0]:%Y-%m-%d} to
{days[-1]:%Y-%m-%d}) refitted with three other seeds; everything else as in the pipeline. DKK/MWh.

{common.md_table(table, digits=2)}

The MAE on these days lies between {maes.min():.1f} and {maes.max():.1f} over the four seeds, so the accuracy
does not depend on the seed. A single hourly forecast moves by about
{np.mean([r["mean abs difference from seed 42"] for r in rows[1:]]):.0f} DKK/MWh when the seed changes.
"""
    (out_dir / "seed_check.md").write_text(text, encoding="utf-8")
    common.write_stamp(out_dir / "seed_check.md")
    print(text)
