"""
Diagnostic 15: the risk-neutral part again with recentred scenarios
(report Part 5, variant A).

Each day's scenarios are shifted per hour so that the scenario mean equals
the point forecast exactly. Everything else is the original run: the same
optimization_runs.run_rn_day, the same 300 s limit and 0.1% gap, the same MIP
start (x^EV as quantity-only bids). No solver parameter is changed. With the
recentred scenarios the expected value schedule solves the same LP as the
deterministic one, so the run shows what the stochastic bids add on top of
the deterministic strategy.

The run can be stopped at any time. Finished days are saved one by one and
skipped on the next start, so running the same command again resumes. A day
that raises an error is logged, written to failed_days.csv and skipped.

Usage (from the folder that contains ml/):
  python ml/diagnostics/15_demeaned_run.py                 # every 3rd test day, the 121-day CVaR subsample
  python ml/diagnostics/15_demeaned_run.py --step 1        # all 363 test days (the days already saved are skipped)
  python ml/diagnostics/15_demeaned_run.py --hours 4       # stop starting new days after 4 hours
  python ml/diagnostics/15_demeaned_run.py --dates 2025-06-03 2025-01-15 --out ml/output/diagnostics/test_run

Output, in --out (default ml/output/diagnostics/optimization_days_demeaned/):
  <date>_rn.parquet, <date>_rn_arrays.npz, <date>_rn_solution.npz   as in step 9
  run_demeaned.log      one line per day
  failed_days.csv       days that raised an error, if any
"""

import argparse
from pathlib import Path

import numpy as np
import pandas as pd

from diag_common import DIAG_DIR
from run_tools import recentre, run_days
# diag_common puts ml/ on the import path, so the pipeline modules are imported after it
from config import OPT_DAYS_DIR, TIME_LIMIT
from optimization_runs import load_inputs, run_rn_day

parser = argparse.ArgumentParser(description="Risk-neutral part with scenarios recentred on the point forecast.")
parser.add_argument("--step", type=int, default=3,
                    help="run every step-th test day, starting with the first (default 3, the CVaR subsample)")
parser.add_argument("--hours", type=float, default=None,
                    help="time budget; no new day is started after this many hours")
parser.add_argument("--dates", nargs="+", default=None,
                    help="run only these dates (YYYY-MM-DD), for testing; overrides --step")
parser.add_argument("--out", type=Path, default=DIAG_DIR / "optimization_days_demeaned",
                    help="output folder")
args = parser.parse_args()

inputs = load_inputs()
dates = inputs["dates"]

# Recentre before anything is solved, and check that the scenario mean is the
# point forecast in every hour of every day.
inputs["scenarios"] = recentre(inputs["scenarios"], inputs["forecast"])
largest_difference = np.abs(inputs["scenarios"].mean(axis=1) - inputs["forecast"]).max()
assert largest_difference < 1e-9, f"scenario mean differs from the point forecast by {largest_difference}"
print(f"Scenarios recentred: largest |scenario mean - point forecast| = {largest_difference:.2e} DKK/MWh")

if args.dates:
    unknown = [d for d in args.dates if d not in dates]
    if unknown:
        raise SystemExit(f"Not test days: {', '.join(unknown)}")
    work = list(args.dates)
else:
    work = dates[::args.step]
index_of = {d: i for i, d in enumerate(dates)}


def original_seconds(date):
    """How long the day took in the original run, as the first guess for how long it takes now."""
    file = OPT_DAYS_DIR / f"{date}_rn.parquet"
    if not file.exists():
        return TIME_LIMIT + 60.0
    return float(pd.read_parquet(file, columns=["day_seconds"])["day_seconds"].iloc[0])


saved, failed = run_days(
    name="demeaned",
    work=work,
    solve_day=lambda date: run_rn_day(inputs, index_of[date]),
    folder=args.out.resolve(),
    reference_seconds={d: original_seconds(d) for d in work},
    hours=args.hours,
)
