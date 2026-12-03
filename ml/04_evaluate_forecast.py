"""
Step 4: Evaluate the daily recalibrated point forecast (thesis: "Validation and evaluation").

  - MAE of LightGBM vs. the seasonal naive forecast (price 24 hours earlier),
    on the validation and the test period
  - Diebold-Mariano test on the test period: is the improvement significant?
  - Figure: forecast vs. actual for the first test week

The validation MAE is a bit optimistic, because the hyperparameters and the
number of trees were tuned on the validation period.

Input:  ml/output/daily_forecasts.parquet, ml/output/features.parquet (for the naive forecast)
Output: ml/figures/forecast_test_week.png
"""

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from scipy import stats

from config import DAILY_FORECASTS_PATH, FEATURES_PATH, FIG_DIR, TARGET


def diebold_mariano(actual, forecast_1, forecast_2):
    """
    One-sided Diebold-Mariano test, "multivariate" version of Lago et al. (2021).
    H0: forecast_2 is not more accurate than forecast_1.
    H1: forecast_2 is more accurate. A small p-value means forecast_2 is better.

    Inputs have shape (days, 24). The 24 hourly errors of each day are summed
    into one number per day. Consecutive days are close to uncorrelated,
    while consecutive hours are not, so a plain z-test is valid on daily numbers.

    Mirrors the epftoolbox implementation by the paper's authors:
    https://github.com/jeslago/epftoolbox/blob/master/epftoolbox/evaluation/_dm.py
    """
    loss_1 = np.abs(actual - forecast_1).sum(axis=1)   # daily absolute error
    loss_2 = np.abs(actual - forecast_2).sum(axis=1)
    d = loss_1 - loss_2                                 # > 0 when forecast_2 is better
    dm_stat = d.mean() / np.sqrt(d.var() / len(d))
    p_value = 1 - stats.norm.cdf(dm_stat)
    return dm_stat, p_value


fc = pd.read_parquet(DAILY_FORECASTS_PATH).drop(columns="naive", errors="ignore")
# The naive forecast comes from step 1, where it is defined
naive = pd.read_parquet(FEATURES_PATH, columns=["date", "hour", "naive"])
fc = fc.merge(naive, on=["date", "hour"], how="left")
assert fc["naive"].notna().all(), "naive forecast missing"


def daily(split, col):
    """Reshape one column of one split to a (days, 24) matrix: one row per delivery day."""
    part = fc[fc["split"] == split]
    return part.pivot(index="date", columns="hour", values=col).to_numpy()


for split in ["val", "test"]:
    actual, lgbm, naive = daily(split, TARGET), daily(split, "forecast"), daily(split, "naive")
    mae_lgbm = np.abs(actual - lgbm).mean()
    mae_naive = np.abs(actual - naive).mean()
    print(f"{split}: {len(actual)} days")
    print(f"  MAE LightGBM: {mae_lgbm:7.1f} DKK/MWh")
    print(f"  MAE naive:    {mae_naive:7.1f} DKK/MWh")
    print(f"  Improvement:  {100 * (1 - mae_lgbm / mae_naive):7.1f} %")

dm_stat, p_value = diebold_mariano(daily("test", TARGET), daily("test", "naive"), daily("test", "forecast"))
print(f"Diebold-Mariano on test (naive vs LightGBM): DM = {dm_stat:.2f}, p = {p_value:.4f}")

# Plot the first test week so the reader can see what the errors look like in practice.
week = fc[fc["split"] == "test"].sort_values(["date", "hour"]).head(7 * 24)
time_axis = week["date"] + pd.to_timedelta(week["hour"], unit="h")
fig, ax = plt.subplots(figsize=(12, 4))
ax.plot(time_axis, week[TARGET], color="black", label="Actual")
ax.plot(time_axis, week["forecast"], linestyle="--", label="LightGBM (recalibrated daily)")
ax.plot(time_axis, week["naive"], alpha=0.5, label="Naive (t-24h)")
ax.set_ylabel("DKK/MWh")
ax.legend()
ax.grid(alpha=0.3)
fig.tight_layout()
fig.savefig(FIG_DIR / "forecast_test_week.png", dpi=150)
print(f"Saved {FIG_DIR / 'forecast_test_week.png'}")
