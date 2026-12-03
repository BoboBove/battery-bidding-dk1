"""
Step 9: Run the optimization over the test period, resumably
(thesis Sec. 3.5, "Model formulation").

Two parts, run in this order:
  1. the risk-neutral part on every test day (perfect foresight,
     deterministic, expected value, wait-and-see, risk-neutral MILP, repair)
  2. the CVaR part on every CVAR_DAY_STEP-th test day, for ALPHAS x KAPPAS
The work for one day is in optimization_runs.py.

Each finished day and part is saved as its own file in
ml/output/optimization_days/. Days already saved are skipped, so the run can
be stopped at any time and resumed by starting the script again.

Usage (from the folder that contains ml/):
  python ml/09_optimize_days.py --hours 10    # stop starting new days after 10 hours
  python ml/09_optimize_days.py               # no time budget

Input:  ml/output/scenarios_test.npz, ml/output/imbalance_prices_test.parquet
Output: ml/output/optimization_days/<date>_rn.parquet      one row per strategy (the reported numbers)
        ml/output/optimization_days/<date>_rn_arrays.npz   hourly schedules, bids, clearing, repair, prices
        ml/output/optimization_days/<date>_rn_solution.npz the risk-neutral MIP start for the CVaR part
        ml/output/optimization_days/<date>_cvar.parquet and <date>_cvar_arrays.npz
"""

import argparse
import atexit
import math
import os
import platform
import subprocess
import time

import numpy as np
import pandas as pd

from config import ALPHAS, CVAR_DAY_STEP, KAPPAS, OPT_DAYS_DIR, TIME_LIMIT
from optimization_runs import load_inputs, run_cvar_day, run_rn_day

# Worst-case time per day, used for the estimate until a day of that part has
# finished: every MILP stops at the time limit. The risk-neutral part has one
# MILP plus about 100 small LPs; the CVaR part has 1 + len(KAPPAS) MILPs per alpha.
WORST_CASE_SECONDS = {"rn": TIME_LIMIT + 60,
                      "cvar": len(ALPHAS) * (1 + len(KAPPAS)) * TIME_LIMIT}


def keep_awake():
    """
    Keep the computer from going to sleep while the run is going, and let it
    sleep again when the script ends.

    Windows: SetThreadExecutionState with ES_CONTINUOUS | ES_SYSTEM_REQUIRED
    tells Windows the system is in use until the flag is cleared. We clear it
    when the script exits. Windows also clears it by itself if the process
    dies, because the state belongs to the thread that set it.
    https://learn.microsoft.com/en-us/windows/win32/api/winbase/nf-winbase-setthreadexecutionstate

    macOS: "caffeinate -i -w <pid>" prevents idle sleep until the process
    with that id (this script) exits. See "man caffeinate".
    """
    system = platform.system()
    if system == "Windows":
        import ctypes
        ES_CONTINUOUS, ES_SYSTEM_REQUIRED = 0x80000000, 0x00000001
        ctypes.windll.kernel32.SetThreadExecutionState(ES_CONTINUOUS | ES_SYSTEM_REQUIRED)
        atexit.register(ctypes.windll.kernel32.SetThreadExecutionState, ES_CONTINUOUS)
        print("Sleep is blocked while the run is going (SetThreadExecutionState).")
    elif system == "Darwin":
        subprocess.Popen(["caffeinate", "-i", "-w", str(os.getpid())])
        print("Sleep is blocked while the run is going (caffeinate).")
    else:
        print("Could not block sleep on this system; make sure it does not sleep.")


def save_atomically(path, write):
    """
    Write a file so it is either complete or absent. The data goes to a
    temporary name first, is flushed to disk, and is then renamed. A rename
    within one folder is atomic on both Windows and macOS, so a crash or power
    cut never leaves a half-written day file under the real name.
    https://docs.python.org/3/library/os.html#os.replace
    """
    tmp = path.with_name(path.name + ".tmp")
    with open(tmp, "wb") as f:
        write(f)
        f.flush()
        os.fsync(f.fileno())
    os.replace(tmp, path)


def day_file(date, part):
    return OPT_DAYS_DIR / f"{date}_{part}.parquet"


def rn_solution_file(date):
    return OPT_DAYS_DIR / f"{date}_rn_solution.npz"


def arrays_file(date, part):
    return OPT_DAYS_DIR / f"{date}_{part}_arrays.npz"


def average_seconds(dates, part):
    """Average time of the finished days of one part, or the worst case if none has finished."""
    done = [day_file(d, part) for d in dates if day_file(d, part).exists()]
    if not done:
        return WORST_CASE_SECONDS[part], "worst case, no day finished yet"
    seconds = [pd.read_parquet(f, columns=["day_seconds"])["day_seconds"].iloc[0] for f in done]
    return float(np.mean(seconds)), f"average of {len(done)} finished days"


parser = argparse.ArgumentParser(description="Resumable optimization run over the test days.")
parser.add_argument("--hours", type=float, default=None,
                    help="time budget; no new day is started after this many hours")
args = parser.parse_args()

OPT_DAYS_DIR.mkdir(parents=True, exist_ok=True)
for leftover in OPT_DAYS_DIR.glob("*.tmp"):   # from a run that was cut off mid-write
    leftover.unlink()

inputs = load_inputs()
dates = inputs["dates"]
# The work list, in order: the risk-neutral part for every day, then the CVaR
# part for every CVAR_DAY_STEP-th day starting with the first.
work = [("rn", i) for i in range(len(dates))]
work += [("cvar", i) for i in range(0, len(dates), CVAR_DAY_STEP)]
todo = [(part, i) for part, i in work if not day_file(dates[i], part).exists()]

# How much is left, and how many sessions that is
session_hours = args.hours or 10
remaining_seconds = 0.0
for part in ["rn", "cvar"]:
    n_left = sum(1 for p, _ in todo if p == part)
    n_total = sum(1 for p, _ in work if p == part)
    seconds, basis = average_seconds([dates[i] for p, i in work if p == part], part)
    remaining_seconds += n_left * seconds
    print(f"{part:>4} part: {n_total - n_left} of {n_total} days done, {n_left} left "
          f"(about {seconds / 60:.1f} min per day, {basis})")
remaining_hours = remaining_seconds / 3600
print(f"Estimated time left: {remaining_hours:.1f} hours, "
      f"about {math.ceil(remaining_hours / session_hours)} session(s) of {session_hours:g} hours\n")

if not todo:
    print("Everything is done.")
    raise SystemExit

keep_awake()
started = time.time()
for part, i in todo:
    # Stop starting new days once the budget is used up. The day in progress
    # always finishes and is saved first.
    if args.hours is not None and time.time() - started >= args.hours * 3600:
        print(f"\nTime budget of {args.hours:g} hours used up. Start the script again to resume.")
        break
    date = dates[i]
    print(f"{date} ({part} part)", flush=True)

    if part == "rn":
        table, rn_solution, arrays = run_rn_day(inputs, i)
        # The CVaR part reads the risk-neutral solution later
        save_atomically(rn_solution_file(date), lambda f: np.savez(f, **rn_solution))
    else:
        with np.load(rn_solution_file(date)) as saved:
            rn_solution = {k: saved[k] for k in saved.files}
        table, arrays = run_cvar_day(inputs, i, rn_solution)
    # The arrays are written before the day file, because only the day file
    # marks the day as done. A finished day therefore always has its arrays.
    save_atomically(arrays_file(date, part), lambda f: np.savez(f, **arrays))
    save_atomically(day_file(date, part), lambda f: table.to_parquet(f, index=False))
    print(f"  saved in {table['day_seconds'].iloc[0]:.0f} s "
          f"(session time {(time.time() - started) / 3600:.2f} h)", flush=True)
else:
    print("\nAll days in the work list are done.")
