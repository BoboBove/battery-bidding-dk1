"""
Final run, step 6: price scenarios for the days of one period, with the
scenario design of the run configuration (thesis: "From point forecasts to
scenarios"). It replaces steps 05 and 06 of v1, which are the special case
library = fixed, centring = none.

    scenario_s = point forecast + residual vector of a random library day,
                 then shifted per day and hour according to config.CENTRING

  config.LIBRARY_START  first delivery day whose residual can be in the library
  config.LIBRARY_MODE   fixed:   library = residuals up to the day before the period starts
                        rolling: library of delivery day d = residuals up to d-1. The residual of d-1 is
                                 known at 12:00 on d-1, when the bids for d close: its forecast was made
                                 before 12:00 on d-2 and its prices were published about 12:45 on d-2.
  config.CENTRING       none / mean / median (scenario_tools.centre)

  --period val    before the final run; no row of the test period is loaded
  --period test   in the final run (needs --final-run)

Usage (from the project folder): python ml/final/f06_scenarios.py --period val

Input:  <out>/daily_forecasts.parquet
Output: <out>/scenarios_<period>.npz with
          scenarios (days, N_SCENARIOS, 24), forecast (days, 24), actual (days, 24), dates (days,)
          library_days (days,)  how many residual vectors the library of each day holds
          and the run stamp (commit, configuration)
"""

import argparse

import common
import numpy as np
import pandas as pd

from config import (CENTRING, DAILY_FORECASTS_PATH, LIBRARY_MODE, LIBRARY_START, N_SCENARIOS, OUT_DIR, SEED,
                    TARGET)
from scenario_tools import centre, daily_matrix, draw_scenarios_by_day

parser = argparse.ArgumentParser(description="Price scenarios for one period with the configured scenario design.")
common.add_period_argument(parser, choices=("val", "test"))
args = parser.parse_args()
common.check_period(args)
log = common.Log("f06_scenarios")

fc = pd.read_parquet(DAILY_FORECASTS_PATH)
if args.period != "test":
    fc = common.before_test(fc)
start, end = (pd.Timestamp(d) for d in common.PERIODS[args.period])
fc = fc[fc["date"] <= end]
fc["residual"] = fc[TARGET] - fc["forecast"]   # actual - predicted

residuals = daily_matrix(fc, "residual")        # every day up to the end of the period, in date order
target = fc[fc["date"] >= start]
forecast = daily_matrix(target, "forecast")
actual = daily_matrix(target, TARGET)
assert forecast.index.min() == start and forecast.shape[1] == 24

first = residuals.index.searchsorted(pd.Timestamp(LIBRARY_START))
if LIBRARY_MODE == "fixed":
    last = np.full(len(forecast), residuals.index.searchsorted(start))
else:
    # The position of day d itself, so the library of day d ends with d-1
    last = residuals.index.searchsorted(forecast.index)
first = np.full(len(forecast), first)
# No day may draw its own residual or a later one
assert (residuals.index[last - 1] < forecast.index).all(), "a library reaches the day it is used for"

scenarios = centre(draw_scenarios_by_day(forecast.to_numpy(), residuals.to_numpy(), first, last),
                   forecast.to_numpy(), CENTRING)
assert scenarios.shape == (len(forecast), N_SCENARIOS, 24) and np.isfinite(scenarios).all()

path = OUT_DIR / f"scenarios_{args.period}.npz"
common.save_atomically(path, lambda f: np.savez(f, **common.stamp_arrays({
    "scenarios": scenarios, "forecast": forecast.to_numpy(), "actual": actual.to_numpy(),
    "dates": forecast.index.strftime("%Y-%m-%d").to_numpy(dtype=str), "library_days": last - first})))
log.line(f"{args.period}: scenarios {scenarios.shape}, seed {SEED}, library {LIBRARY_MODE} from {LIBRARY_START} "
         f"({(last - first)[0]} to {(last - first)[-1]} days), centring {CENTRING}. Saved {path}")
