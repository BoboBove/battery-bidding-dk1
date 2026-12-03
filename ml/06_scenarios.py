"""
Step 6: Generate price scenarios for every test day (thesis: "From point forecasts to scenarios").

For each test day:
    scenario_s = point forecast (24 values) + residual vector of a random past day (24 values)

Whole days are drawn, not single hours, so each scenario keeps the realistic
hour-to-hour pattern of forecast errors (if the model tends to miss the
morning and evening peak together, the scenarios do too).

Input:  ml/output/daily_forecasts.parquet, ml/output/residual_library.parquet
Output: ml/output/scenarios_test.npz with
          scenarios (days, N_SCENARIOS, 24)  price paths for the stochastic LP
          forecast  (days, 24)               point forecast for the deterministic LP
          actual    (days, 24)               realized prices for perfect foresight and profit evaluation
          dates     (days,)
"""

import numpy as np
import pandas as pd

from config import DAILY_FORECASTS_PATH, RESIDUALS_PATH, SCENARIOS_PATH, TARGET
from scenario_tools import daily_matrix, draw_scenarios

# The point forecast of each test day comes from the model refit the day before (step 3)
fc = pd.read_parquet(DAILY_FORECASTS_PATH)
test = fc[fc["split"] == "test"]

# (days, 24) matrices: one row per delivery day
forecast = daily_matrix(test, "forecast")
actual = daily_matrix(test, TARGET)

# Residual library as (library days, 24)
library = pd.read_parquet(RESIDUALS_PATH)
residuals = daily_matrix(library, "residual").to_numpy()

# The same drawing procedure as in the validation-based choice of library start
# (uniform draws with replacement, see scenario_tools.draw_scenarios).
scenarios = draw_scenarios(forecast.to_numpy(), residuals)

np.savez(SCENARIOS_PATH,
         scenarios=scenarios,
         forecast=forecast.to_numpy(),
         actual=actual.to_numpy(),
         dates=forecast.index.strftime("%Y-%m-%d").to_numpy(dtype=str))

print(f"Scenarios: {scenarios.shape} (days, scenarios, hours)")
print(f"Mean residual in library: {residuals.mean():.1f} DKK/MWh "
      "(non-zero = the model is biased on average, and the scenarios inherit this)")
print(f"Saved {SCENARIOS_PATH}")
