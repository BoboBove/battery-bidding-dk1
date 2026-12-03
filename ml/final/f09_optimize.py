"""
Final run, step 9: the optimization over the days of one period, resumable.

The work for one day is optimization_runs.run_rn_day and run_cvar_day, the
same functions as in v1 (09_optimize_days.py). What this script adds:

  - the period is an argument: the test period in the final run, validation
    days for the trial run of the pipeline
  - the time limits come from the run configuration: config.TIME_LIMIT for the
    risk-neutral MILP and config.TIME_LIMIT_CVAR for the CVaR MILPs
  - every day file carries the commit of the code and the hash of the
    configuration, and the arrays file the configuration itself
  - with config.FALLBACK_ON_BID_CHECK a MILP whose bids fail the consistency
    check is solved again and, if it fails again, replaced by the quantity-only
    bids of x^EV and flagged "fallback" (battery_models.solve_bidding_safe), so
    no day is left out. Any other error on a day is written to failed_days.csv
    and the day is tried again on the next start. A day whose solve was
    interrupted is not saved.

Three stages, each finished before the next starts
(validation/preregistration.md, Amendment 2):

  1  the risk-neutral part on every day: perfect foresight, deterministic,
     expected value, wait-and-see, risk-neutral MILP, clearing and repair
  2  the CVaR part on every CVAR_DAY_STEP-th day, for ALPHAS x KAPPAS (as v1)
  3  if config.STAGE3_KAPPAS is set: the CVaR part on the remaining days, for
     ALPHAS x STAGE3_KAPPAS. No stage 3 day is started after
     config.STAGE3_DEADLINE. Without STAGE3_KAPPAS there is no stage 3, as in v1.

One file per finished day and part; finished days are skipped, so the same
command resumes the run. A stage 3 day has the same file names as a stage 2
day; the two are told apart by the date.

Usage (from the project folder):
  python ml/final/f09_optimize.py --period test --final-run --hours 10
  python ml/final/f09_optimize.py --period val --dates 2024-01-12 2024-05-17     # trial run, stages 1 and 2
  python ml/final/f09_optimize.py --period val --dates 2024-01-12 --stage3-dates 2024-05-17

Input:  <out>/scenarios_<period>.npz, <out>/imbalance_prices_<period>.parquet
Output: <out>/optimization_days/ (test) or <out>/optimization_days_<period>/:
          <date>_rn.parquet, <date>_rn_arrays.npz, <date>_rn_solution.npz
          <date>_cvar.parquet, <date>_cvar_arrays.npz
          failed_days.csv
"""

import argparse
import csv
import json
import time
import traceback
from datetime import date as calendar_date, datetime

import common
import numpy as np
import pandas as pd

import battery_models
import optimization_runs
from config import (ALPHAS, CENTRING, CVAR_DAY_STEP, FALLBACK_ON_BID_CHECK, KAPPAS, LIBRARY_MODE, LIBRARY_START,
                    N_SCENARIOS, OPT_DAYS_DIR, OUT_DIR, SEED, STAGE3_DEADLINE, STAGE3_KAPPAS, TIME_LIMIT,
                    TIME_LIMIT_CVAR)
from optimization_runs import run_cvar_day, run_rn_day

# Anything else (Ctrl+C gives "11") is not a finished solve
FINISHED_STATUSES = {"optimal", "time_limit", "fallback"}
STAGE_NAME = {1: "stage 1 (risk-neutral)", 2: "stage 2 (CVaR, every "f"{CVAR_DAY_STEP}. day)",
              3: "stage 3 (CVaR, remaining days)"}

parser = argparse.ArgumentParser(description="Resumable optimization run over the days of one period.")
common.add_period_argument(parser, choices=("val", "test"))
parser.add_argument("--hours", type=float, default=None, help="time budget; no new day is started after it")
parser.add_argument("--dates", nargs="+", default=None, help="only these dates, stages 1 and 2 (trial runs)")
parser.add_argument("--stage3-dates", nargs="+", default=[], help="with --dates: these dates as stage 3 days (trial runs)")
args = parser.parse_args()
common.check_period(args)
log = common.Log(f"f09_optimize_{args.period}")

deadline = None
if STAGE3_KAPPAS is not None:
    assert set(STAGE3_KAPPAS) <= set(KAPPAS), "stage 3 can only run kappas that stage 2 runs"
    try:
        deadline = calendar_date.fromisoformat(str(STAGE3_DEADLINE))
    except ValueError:
        if args.period == "test":
            raise SystemExit(f"stage3_deadline in the run configuration is {STAGE3_DEADLINE!r}, not a date "
                             "(YYYY-MM-DD). Fill it in and commit before the final run.")

folder = OPT_DAYS_DIR if args.period == "test" else OUT_DIR / f"optimization_days_{args.period}"
folder.mkdir(parents=True, exist_ok=True)
for leftover in folder.glob("*.tmp"):   # from a run that was cut off in the middle of a write
    leftover.unlink()

# Inputs, in the same day order. The scenarios must have been made with the configuration of this run.
data = np.load(OUT_DIR / f"scenarios_{args.period}.npz")
made_with = json.loads(str(data["config_json"]))
now = common.STAMP["config"]
for key in ["seed", "n_scenarios", "consumption_source", "library_start", "library_mode", "centring"]:
    assert made_with.get(key) == now.get(key), f"the scenarios were made with another {key}; run f06_scenarios.py again"
imbalance = (pd.read_parquet(OUT_DIR / f"imbalance_prices_{args.period}.parquet")
             .pivot(index="date", columns="hour", values="imbalance_price"))
imbalance.index = imbalance.index.strftime("%Y-%m-%d")
dates = [str(d) for d in data["dates"]]
assert list(imbalance.index) == dates, "imbalance prices and scenarios cover different days"
inputs = {"dates": dates, "actual": data["actual"], "forecast": data["forecast"], "scenarios": data["scenarios"],
          "imbalance": imbalance.to_numpy()}
assert data["scenarios"].shape[1] == N_SCENARIOS


def day_file(date, part):
    return folder / f"{date}_{part}.parquet"


def save(date, part, table, arrays, rn_solution=None):
    """The day file is written last, because only it marks the day as done."""
    if rn_solution is not None:
        common.save_atomically(folder / f"{date}_rn_solution.npz", lambda f: np.savez(f, **rn_solution))
    common.save_atomically(folder / f"{date}_{part}_arrays.npz",
                           lambda f: np.savez(f, **common.stamp_arrays(arrays)))
    common.save_atomically(day_file(date, part), lambda f: common.stamp_table(table).to_parquet(f, index=False))


def record_failure(date, part, error):
    path = folder / "failed_days.csv"
    is_new = not path.exists()
    with open(path, "a", newline="", encoding="utf-8") as f:
        writer = csv.writer(f)
        if is_new:
            writer.writerow(["time", "date", "part", "error_type", "message"])
        writer.writerow([f"{datetime.now():%Y-%m-%d %H:%M:%S}", date, part, type(error).__name__, str(error)])


# The work list: (stage, part, date). A stage 3 day is a CVaR day with fewer kappas.
index_of = {d: i for i, d in enumerate(dates)}
if args.dates:
    unknown = [d for d in args.dates + args.stage3_dates if d not in index_of]
    if unknown:
        raise SystemExit(f"Not days of the {args.period} period: {', '.join(unknown)}")
    stage_days = {1: list(args.dates) + list(args.stage3_dates), 2: list(args.dates), 3: list(args.stage3_dates)}
else:
    every = set(dates[::CVAR_DAY_STEP])
    stage_days = {1: dates, 2: dates[::CVAR_DAY_STEP], 3: [d for d in dates if d not in every]}
if STAGE3_KAPPAS is None:
    stage_days[3] = []
work = [(stage, "rn" if stage == 1 else "cvar", d) for stage in (1, 2, 3) for d in stage_days[stage]]
todo = [(stage, part, d) for stage, part, d in work if not day_file(d, part).exists()]

# Worst case per day until a day of that stage has finished: every MILP runs to its time limit
kappas_of = {2: KAPPAS, 3: STAGE3_KAPPAS or []}
worst = {1: TIME_LIMIT + 60, 2: len(ALPHAS) * (1 + len(KAPPAS)) * TIME_LIMIT_CVAR,
         3: len(ALPHAS) * (1 + len(STAGE3_KAPPAS or [])) * TIME_LIMIT_CVAR}


def seconds_per_day(stage):
    done = [day_file(d, p) for s, p, d in work if s == stage and day_file(d, p).exists()]
    if not done:
        return worst[stage], "worst case"
    return float(np.mean([pd.read_parquet(f, columns=["day_seconds"])["day_seconds"].iloc[0] for f in done])), \
        f"average of {len(done)} finished days"


def seconds_left(position):
    per_day = {stage: seconds_per_day(stage)[0] for stage in (1, 2, 3)}
    return sum(per_day[stage] for stage, _, _ in todo[position:])


log.line(f"{args.period}: scenarios library {LIBRARY_MODE} from {LIBRARY_START}, centring {CENTRING}, seed {SEED}; "
         f"time limit {TIME_LIMIT} s (risk-neutral) and {TIME_LIMIT_CVAR} s (CVaR); alphas {ALPHAS}, kappas {KAPPAS}, "
         f"stage 3 kappas {STAGE3_KAPPAS} until {STAGE3_DEADLINE}; fallback on a failed bid check: "
         f"{FALLBACK_ON_BID_CHECK}; MILP options {battery_models.MILP_OPTIONS}")
for stage in (1, 2, 3):
    total = sum(1 for s, _, _ in work if s == stage)
    if not total:
        continue
    left = sum(1 for s, _, _ in todo if s == stage)
    seconds, basis = seconds_per_day(stage)
    log.line(f"{STAGE_NAME[stage]}: {total - left} of {total} days done, {left} left, "
             f"about {seconds / 60:.1f} min per day ({basis})")
log.line(f"Estimated time left: {common.duration(seconds_left(0))}" + (f", time budget {args.hours:g} h" if args.hours else ""))
if not todo:
    log.line("Everything in the work list is saved.")
    raise SystemExit

common.keep_awake()
started = time.time()
saved, failed, stop_reason = 0, [], "all days in the work list were tried"
for position, (stage, part, date) in enumerate(todo):
    if args.hours is not None and time.time() - started >= args.hours * 3600:
        stop_reason = f"time budget of {args.hours:g} h used up"
        break
    # A stage starts only when every day of the stages before it is saved
    unfinished = [(s, d) for s, p, d in work if s < stage and not day_file(d, p).exists()]
    if unfinished:
        stop_reason = (f"{STAGE_NAME[stage]} not started: {len(unfinished)} day(s) of an earlier stage are not saved "
                       f"(first: {unfinished[0][1]}, see failed_days.csv)")
        break
    if stage == 3 and deadline is not None and calendar_date.today() > deadline:
        stop_reason = f"stage 3 deadline {deadline} has passed; no further stage 3 day is started"
        break
    i = index_of[date]
    try:
        if part == "rn":
            battery_models.TIME_LIMIT = TIME_LIMIT
            table, rn_solution, arrays = run_rn_day(inputs, i)
        else:
            battery_models.TIME_LIMIT = TIME_LIMIT_CVAR
            optimization_runs.KAPPAS = kappas_of[stage]   # run_cvar_day reads the kappas from its module
            with np.load(folder / f"{date}_rn_solution.npz") as f:
                rn_solution_saved = {k: f[k] for k in f.files}
            table, arrays = run_cvar_day(inputs, i, rn_solution_saved)
            rn_solution = None
        statuses = set(table["milp_status"].dropna())
        if not statuses <= FINISHED_STATUSES:
            stop_reason = f"solver status {sorted(statuses - FINISHED_STATUSES)} on {date} (interrupted), day not saved"
            break
        table["time_limit_s"] = TIME_LIMIT if part == "rn" else TIME_LIMIT_CVAR
        table["stage"] = stage
        save(date, part, table, arrays, rn_solution)
    except KeyboardInterrupt:
        stop_reason = f"stopped with Ctrl+C during {date}, day not saved"
        break
    except Exception as error:
        failed.append(f"{date} ({part})")
        record_failure(date, part, error)
        log.line(f"{date} {part}  FAILED  {type(error).__name__}: {error}  (written to failed_days.csv, continuing)")
        for tb_line in traceback.format_exc().rstrip().splitlines():
            log.line("    " + tb_line)
        continue
    saved += 1
    milps = table[table["milp_status"].notna()]
    fallbacks = int(milps["fallback"].sum()) if "fallback" in milps else 0
    log.line(f"{date} stage {stage} {table['day_seconds'].iloc[0]:6.0f} s  "
             f"{int((milps['milp_status'] == 'time_limit').sum())} of {len(milps)} MILPs at the time limit, "
             f"largest gap {milps['milp_gap'].max():.4%}" + (f", {fallbacks} FALLBACK" if fallbacks else "")
             + f"  |  {position + 1}/{len(todo)} of this session's list  |  "
             f"about {common.duration(seconds_left(position + 1))} left")

log.line(f"END: {stop_reason}. Saved this session: {saved}; failed: {len(failed)}"
         + (f" ({', '.join(failed)})" if failed else "")
         + f"; session time {common.duration(time.time() - started)}.")
for stage in (1, 2, 3):
    total = [(p, d) for s, p, d in work if s == stage]
    if total:
        log.line(f"{STAGE_NAME[stage]}: {sum(day_file(d, p).exists() for p, d in total)} of {len(total)} days saved.")
# Exit code for run_final.ps1: 130 after Ctrl+C, 3 if a day raised an error (it is tried again on the next
# start), 0 otherwise (everything done, or the hour budget or the stage 3 date was reached).
if "Ctrl+C" in stop_reason or "interrupted" in stop_reason:
    raise SystemExit(130)
if failed or "not started" in stop_reason:
    raise SystemExit(3)
