"""
Shared pieces of the diagnostic runs that solve MILPs again (15 and 17) and
of their summaries (16).

The run loop here follows 09_optimize_days.py: one set of files per finished
day, written under a temporary name and renamed, and days already saved are
skipped on the next start. On top of that it logs every day to a file, and a
day that raises an error is recorded and skipped instead of stopping the run.

Nothing here writes outside the folder it is given.
"""

import atexit
import csv
import os
import platform
import subprocess
import time
import traceback
from datetime import datetime

import numpy as np
import pandas as pd
from scipy import stats

from diag_common import TOL

# A day is only saved if its MILP ended in one of these states. Anything else
# (for example Gurobi's "interrupted" after Ctrl+C) is not a finished day.
FINISHED_STATUSES = {"optimal", "time_limit"}


def keep_awake():
    """
    Keep the computer from going to sleep while the run is going, and let it
    sleep again when the script ends. Copied from 09_optimize_days.py.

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
        return "Sleep is blocked while the run is going (SetThreadExecutionState)."
    if system == "Darwin":
        subprocess.Popen(["caffeinate", "-i", "-w", str(os.getpid())])
        return "Sleep is blocked while the run is going (caffeinate)."
    return "Could not block sleep on this system; make sure it does not sleep."


def save_atomically(path, write):
    """
    Write a file so it is either complete or absent: write to a temporary
    name, flush to disk, then rename. Copied from 09_optimize_days.py.
    https://docs.python.org/3/library/os.html#os.replace
    """
    tmp = path.with_name(path.name + ".tmp")
    with open(tmp, "wb") as f:
        write(f)
        f.flush()
        os.fsync(f.fileno())
    os.replace(tmp, path)


def day_file(folder, date):
    """The file that marks a day as finished, named as in step 9."""
    return folder / f"{date}_rn.parquet"


def save_day(folder, date, table, rn_solution, arrays):
    """Save one finished day. The table is written last, because only it marks the day as done."""
    save_atomically(folder / f"{date}_rn_solution.npz", lambda f: np.savez(f, **rn_solution))
    save_atomically(folder / f"{date}_rn_arrays.npz", lambda f: np.savez(f, **arrays))
    save_atomically(day_file(folder, date), lambda f: table.to_parquet(f, index=False))


def read_days(folder):
    """All finished day tables in a folder stacked, or None if there are none."""
    files = sorted(folder.glob("*_rn.parquet"))
    return pd.concat([pd.read_parquet(f) for f in files], ignore_index=True) if files else None


def load_arrays(folder, date):
    """The hourly arrays saved for one day."""
    with np.load(folder / f"{date}_rn_arrays.npz") as f:
        return {k: f[k] for k in f.files}


def recentre(scenarios, forecast):
    """
    Shift each day's scenarios per hour so that their mean is the point
    forecast (variant A of the report). scenarios is (days, S, 24) and
    forecast is (days, 24). The spread around the mean is unchanged.
    """
    return scenarios - (scenarios.mean(axis=1) - forecast)[:, None, :]


def duration(seconds):
    """A duration as text, in seconds, minutes or hours."""
    if seconds < 90:
        return f"{seconds:.0f} s"
    if seconds < 5400:
        return f"{seconds / 60:.0f} min"
    return f"{seconds / 3600:.1f} h"


class RunLog:
    """Writes every line to the screen and to a log file, flushed at once so the file can be followed live."""

    def __init__(self, path):
        self.path = path
        self.file = open(path, "a", encoding="utf-8")

    def line(self, text=""):
        stamped = f"{datetime.now():%Y-%m-%d %H:%M:%S}  {text}"
        print(stamped, flush=True)
        self.file.write(stamped + "\n")
        self.file.flush()

    def close(self):
        self.file.close()


def record_failure(folder, date, error):
    """Append one failed day to failed_days.csv in the run folder."""
    path = folder / "failed_days.csv"
    is_new = not path.exists()
    with open(path, "a", newline="", encoding="utf-8") as f:
        writer = csv.writer(f)
        if is_new:
            writer.writerow(["time", "date", "error_type", "message"])
        writer.writerow([f"{datetime.now():%Y-%m-%d %H:%M:%S}", date, type(error).__name__, str(error)])


def run_days(name, work, solve_day, folder, reference_seconds, hours=None):
    """
    Solve the days in work that are not saved in folder yet, one at a time.

    name               title for the log
    work               list of dates (strings) that this run should cover
    solve_day          function date -> (table, rn_solution, arrays), as run_rn_day returns
    folder             where the day files, the log and failed_days.csv go
    reference_seconds  dict date -> expected seconds, used for the time estimate
                       until this session has its own timings
    hours              optional time budget; no new day is started after it

    Returns (number of days saved in this session, list of failed dates).
    """
    folder.mkdir(parents=True, exist_ok=True)
    # Temporary files are left behind if an earlier run was cut off in the middle of a write
    for leftover in folder.glob("*.tmp"):
        leftover.unlink()
    log = RunLog(folder / f"run_{name}.log")
    todo = [d for d in work if not day_file(folder, d).exists()]
    already = len(work) - len(todo)
    expected = sum(reference_seconds[d] for d in todo)
    log.line(f"START {name}: {len(work)} days in the work list, {already} already saved, {len(todo)} to run, "
             f"about {duration(expected)} expected" + (f", time budget {hours:g} h" if hours else ""))
    if not todo:
        log.line("Everything in the work list is already saved. Nothing to do.")
        log.close()
        return 0, []
    log.line(keep_awake())

    started = time.time()
    saved, failed = 0, []
    spent, spent_reference = 0.0, 0.0     # seconds used on saved days, and what the reference expected for them
    stop_reason = "all days in the work list were tried"
    for position, date in enumerate(todo):
        if hours is not None and time.time() - started >= hours * 3600:
            stop_reason = f"time budget of {hours:g} h used up"
            break
        try:
            table, rn_solution, arrays = solve_day(date)
            row = table[table["strategy"] == "S"].iloc[0]
            if row["milp_status"] not in FINISHED_STATUSES:
                # Gurobi stops the solve on Ctrl+C and returns with status "interrupted" (11)
                stop_reason = f"solver status {row['milp_status']} on {date} (interrupted), day not saved"
                break
            save_day(folder, date, table, rn_solution, arrays)
        except KeyboardInterrupt:
            stop_reason = f"stopped with Ctrl+C during {date}, day not saved"
            break
        except Exception as error:
            failed.append(date)
            record_failure(folder, date, error)
            log.line(f"{date}  FAILED  {type(error).__name__}: {error}  (written to failed_days.csv, continuing)")
            for tb_line in traceback.format_exc().rstrip().splitlines():
                log.line("    " + tb_line)
            continue

        saved += 1
        spent += row["day_seconds"]
        spent_reference += reference_seconds[date]
        # Scale the reference times of the remaining days by how this session compares with the reference so far
        scale = spent / spent_reference if spent_reference > 0 else 1.0
        left = sum(reference_seconds[d] for d in todo[position + 1:]) * scale
        log.line(f"{date}  {row['milp_status']:<10}  gap {row['milp_gap']:8.4%}  solve {row['milp_runtime']:5.0f} s  "
                 f"|  {already + saved}/{len(work)} done  |  about {duration(left)} left")

    remaining = len(work) - already - saved
    log.line(f"END {name}: {stop_reason}")
    log.line(f"SUMMARY  saved this session: {saved}  |  saved in total: {already + saved} of {len(work)}  |  "
             f"failed: {len(failed)}" + (f" ({', '.join(failed)})" if failed else "") +
             f"  |  not saved yet: {remaining}  |  session time: {duration(time.time() - started)}")
    if remaining:
        log.line("Run the same command again to continue with the days that are not saved.")
    log.close()
    return saved, failed


def classify_bids(arrays):
    """
    Classify the 24 purchase bids and 24 sale bids of the risk-neutral
    stochastic strategy from the saved arrays of one day.

    After battery_models.canonical_bids a bid with quantity is either
    unlimited (purchase price +inf, sale price -inf), which clears in every
    scenario, or has a finite price, which clears in some scenarios only.
    A bid no scenario accepts has quantity 0.
    """
    qb, qs, pb, ps = (arrays[f"S_RN_{k}"] for k in ["qb", "qs", "pb", "ps"])
    buy = np.where(qb <= TOL, "no bid", np.where(np.isposinf(pb), "always cleared", "price-dependent"))
    sell = np.where(qs <= TOL, "no bid", np.where(np.isneginf(ps), "always cleared", "price-dependent"))
    dependent = (buy == "price-dependent") | (sell == "price-dependent")
    # The flags saved by the run must say the same
    assert ((arrays["S_RN_price_dependent_b"] | arrays["S_RN_price_dependent_s"]) == dependent).all()
    return {"buy": buy, "sell": sell,
            "price_dependent_bids": int((buy == "price-dependent").sum() + (sell == "price-dependent").sum()),
            "price_dependent_hours": int(dependent.sum())}


def same_bids_as(arrays, schedule):
    """True if the stochastic bids are quantity-only and equal to the given schedule ("EV" or "D") in every hour."""
    kinds = classify_bids(arrays)
    return bool(kinds["price_dependent_bids"] == 0
                and np.allclose(arrays["S_RN_qb"], arrays[f"{schedule}_c"], atol=TOL)
                and np.allclose(arrays["S_RN_qs"], arrays[f"{schedule}_d"], atol=TOL))


def same_cleared_as(arrays, schedule):
    """True if what cleared on the actual prices equals the given schedule in every hour."""
    return bool(np.allclose(arrays["S_RN_c_hat"], arrays[f"{schedule}_c"], atol=TOL)
                and np.allclose(arrays["S_RN_d_hat"], arrays[f"{schedule}_d"], atol=TOL))


def original_dm(diff):
    """The Diebold-Mariano statistic of 10_summarize.py on daily profit differences, with its two-sided p-value."""
    diff = np.asarray(diff, dtype=float)
    if len(diff) < 3 or diff.std(ddof=1) == 0:
        return np.nan, np.nan
    dm = diff.mean() / diff.std(ddof=1) * np.sqrt(len(diff))
    return dm, 2 * (1 - stats.norm.cdf(abs(dm)))


def newey_west_dm(diff, lags):
    """
    Diebold-Mariano statistic with the Newey-West long-run variance (Bartlett
    weights), as in 13_dm_hac.py. With fewer days than lags + 2 the number of
    lags is reduced.
    """
    diff = np.asarray(diff, dtype=float)
    n = len(diff)
    if n < 3:
        return np.nan, np.nan
    lags = min(lags, n - 2)
    centred = diff - diff.mean()
    long_run = centred @ centred / n
    for k in range(1, lags + 1):
        long_run += 2 * (1 - k / (lags + 1)) * (centred[k:] @ centred[:-k] / n)
    if long_run <= 0:
        return np.nan, np.nan
    dm = diff.mean() / np.sqrt(long_run / n)
    return dm, 2 * (1 - stats.norm.cdf(abs(dm)))
