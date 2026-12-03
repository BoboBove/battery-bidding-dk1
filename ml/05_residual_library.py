"""
Step 5: Build the residual library for the test scenarios
(thesis: "From point forecasts to scenarios").

The scenarios need realistic forecast errors, so the errors must be
out-of-sample and made the same way as the test forecasts. Every residual
comes from a daily recalibrated forecast (step 3): a model refit on the data
up to the day before, exactly as in the test period.

The library runs from LIBRARY_START, chosen on the validation period by
04b_select_library_start.py (see config.py), up to the day before the test
period starts.

Input:  ml/output/daily_forecasts.parquet
Output: ml/output/residual_library.parquet
"""

import pandas as pd

from config import DAILY_FORECASTS_PATH, LIBRARY_START, RESIDUALS_PATH, TARGET, TEST

assert LIBRARY_START is not None, "run 04b_select_library_start.py and set LIBRARY_START in config.py first"

fc = pd.read_parquet(DAILY_FORECASTS_PATH)
fc["residual"] = fc[TARGET] - fc["forecast"]   # actual - predicted
test_start = pd.Timestamp(TEST[0])
library = fc[(fc["date"] >= LIBRARY_START) & (fc["date"] < test_start)][["date", "hour", "residual"]]

# The scenarios for the test period may only be built from errors observed
# before it starts. Otherwise the scenarios would contain information from the
# period they are evaluated on.
assert library["date"].max() < test_start, "residual library overlaps the test period"

library.to_parquet(RESIDUALS_PATH, index=False)
print(f"Library: {library['date'].nunique()} daily residual vectors "
      f"({library['date'].min():%Y-%m-%d} to {library['date'].max():%Y-%m-%d}), "
      f"MAE {library['residual'].abs().mean():.1f}, mean {library['residual'].mean():.1f} DKK/MWh. "
      f"Saved {RESIDUALS_PATH}")
