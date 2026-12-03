"""
Step 4b: Choose the start date of the residual library on the validation period.

A library that reaches far back contains the 2022 crisis errors, which are
large, while a short one has little regime diversity. The start date is
therefore chosen by data, and only on the validation period. The test period
must not influence the choice, or the test results would be tuned on the
test set.

For each candidate start date (config.LIBRARY_CANDIDATES):
  1. take the residuals of the daily recalibrated forecasts (step 3) from that
     date up to the day before validation starts, so nothing from the
     validation period is in the library
  2. build 100 scenarios per validation day exactly as step 6 does, around
     the daily recalibrated forecast of that day
  3. score them against the realized validation prices

The residuals are not centered or rescaled. Only the start date changes.

Input:  ml/output/daily_forecasts.parquet
Output: ml/output/library_selection_val.csv (the table printed below)
"""

import pandas as pd

from config import DAILY_FORECASTS_PATH, LIBRARY_CANDIDATES, OUT_DIR, TARGET, VAL
from scenario_tools import coverage, crps, daily_matrix, draw_scenarios

fc = pd.read_parquet(DAILY_FORECASTS_PATH)
fc["residual"] = fc[TARGET] - fc["forecast"]   # actual - predicted

# The validation days get the same kind of forecast as the test days: from a
# model refit the day before.
val = fc[fc["split"] == "val"]
forecast = daily_matrix(val, "forecast").to_numpy()
actual = daily_matrix(val, TARGET).to_numpy()

val_start = pd.Timestamp(VAL[0])
before_val = fc[fc["date"] < val_start]
assert before_val["date"].max() < val_start, "library overlaps the validation period"

rows = []
for start in LIBRARY_CANDIDATES:
    library = before_val[before_val["date"] >= start]
    residuals = daily_matrix(library, "residual").to_numpy()
    scenarios = draw_scenarios(forecast, residuals)
    rows.append({
        "start": start,
        "library_days": len(residuals),
        "crps": crps(scenarios, actual),
        "cov_50": coverage(scenarios, actual, 0.5),
        "cov_80": coverage(scenarios, actual, 0.8),
        "cov_90": coverage(scenarios, actual, 0.9),
        # Mean over days and hours of (scenario mean - realized price).
        # Positive means the scenarios sit too high on average.
        "bias": (scenarios.mean(axis=1) - actual).mean(),
    })

table = pd.DataFrame(rows).set_index("start")
table.to_csv(OUT_DIR / "library_selection_val.csv")
print(f"\nValidation period: {len(actual)} days")
print(table.round(3).to_string())

# The winner is the candidate with the lowest validation CRPS. CRPS is a
# proper scoring rule: it is minimized in expectation only by the true
# distribution, so it rewards calibration and sharpness together and cannot
# be gamed by making scenarios wider or narrower (Nowotarski & Weron 2018,
# "Recent advances in electricity price forecasting: A review of probabilistic
# forecasting", Renewable and Sustainable Energy Reviews 81; Lago et al. 2021,
# Applied Energy 293, Sec. 5.5.1 lists CRPS among the scores for probabilistic
# forecasts). Coverage and bias are printed as diagnostics only.
best = table["crps"].idxmin()
print(f"\nLowest validation CRPS: {best}. Set LIBRARY_START = \"{best}\" in config.py.")
