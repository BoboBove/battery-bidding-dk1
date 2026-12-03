"""
Diagnostic 17: does a tighter gap change the stochastic bids?

Picks 10 days of the ORIGINAL risk-neutral run that were solved to optimality
(0.1% gap) and where the stochastic bids are identical to x^EV, spread over
the test year and both seasons. Each day is solved again with the original
scenarios and the same MIP start (x^EV), but with MIPGap 1e-5 and
TimeLimit 1200 s, to see whether the solver then finds bids other than x^EV.

The model code is not changed. battery_models.solve_bidding reads the two
module-level names MIP_GAP and TIME_LIMIT when it builds a model, so this
script sets them in the running Python process only, before any solve.
config.py and battery_models.py on disk stay as they are.

Stopping and resuming works as in diagnostic 15: finished days are saved one
by one and skipped on the next start, and a day that raises an error is
logged, written to failed_days.csv and skipped.

Usage (from the folder that contains ml/):
  python ml/diagnostics/17_tight_gap_check.py
  python ml/diagnostics/17_tight_gap_check.py --dates 2025-06-03 --out ml/output/diagnostics/test_tight   # testing

Output: ml/output/diagnostics/tight_gap_check.md, and in ml/output/diagnostics/tight_gap_days/
        the day files, tight_gap_selection.csv, run_tight_gap.log and failed_days.csv
"""

import argparse
from pathlib import Path

import numpy as np
import pandas as pd

from diag_common import DIAG_DIR, WINTER_MONTHS, md_table, read_part
from run_tools import classify_bids, load_arrays, read_days, run_days, same_bids_as, same_cleared_as
# diag_common puts ml/ on the import path, so the pipeline modules are imported after it
import battery_models
from config import OPT_DAYS_DIR
from optimization_runs import load_inputs, run_rn_day

TIGHT_GAP = 1e-5
TIGHT_TIME_LIMIT = 1200
N_DAYS = 10

parser = argparse.ArgumentParser(description="Re-solve 10 optimal days that returned x^EV with a tighter gap.")
parser.add_argument("--dates", nargs="+", default=None, help="solve only these dates, for testing")
parser.add_argument("--hours", type=float, default=None, help="time budget; no new day is started after it")
parser.add_argument("--out", type=Path, default=DIAG_DIR / "tight_gap_days", help="folder for the day files")
parser.add_argument("--report", type=Path, default=None,
                    help="markdown file to write (default tight_gap_check.md next to the --out folder)")
parser.add_argument("--select-only", action="store_true", help="print the chosen days and exit without solving")
args = parser.parse_args()
out_dir = args.out.resolve()
report_path = args.report or out_dir.parent / "tight_gap_check.md"
out_dir.mkdir(parents=True, exist_ok=True)

original = read_part("rn")
original_s = original[original["strategy"] == "S"].set_index("date")
original_profit = original.pivot(index="date", columns="strategy", values="profit")


def select_days():
    """
    The 10 days to solve. Candidates are the original days with status
    optimal and bids identical to x^EV. The test year is cut into 10 equal
    slices and from each slice the candidate closest to its middle is taken,
    which spreads the days over the year and covers both seasons. The choice
    is saved, so a resumed run works on the same days.
    """
    selection_file = out_dir / "tight_gap_selection.csv"
    if selection_file.exists():
        return list(pd.read_csv(selection_file)["date"])
    candidates = [d for d in original_s.index[original_s["milp_status"] == "optimal"]
                  if same_bids_as(load_arrays(OPT_DAYS_DIR, d), "EV")]
    times = pd.to_datetime(candidates)
    first, last = pd.to_datetime(original_s.index.min()), pd.to_datetime(original_s.index.max())
    slice_length = (last - first) / N_DAYS
    chosen = []
    for k in range(N_DAYS):
        middle = first + slice_length * (k + 0.5)
        order = np.argsort(np.abs((times - middle).days))
        chosen.append(next(candidates[j] for j in order if candidates[j] not in chosen))
    pd.DataFrame({"date": sorted(chosen)}).to_csv(selection_file, index=False)
    print(f"{len(candidates)} candidate days (optimal, bids identical to x^EV); chose {', '.join(sorted(chosen))}")
    return sorted(chosen)


inputs = load_inputs()
index_of = {d: i for i, d in enumerate(inputs["dates"])}
if args.dates:
    unknown = [d for d in args.dates if d not in index_of]
    if unknown:
        raise SystemExit(f"Not test days: {', '.join(unknown)}")
    work = list(args.dates)
else:
    work = select_days()
if args.select_only:
    print(original_s.loc[work, ["milp_status", "milp_gap", "milp_runtime", "eev"]].round(4).to_string())
    raise SystemExit

# The tighter stopping rule, for this process only (see the note at the top)
battery_models.MIP_GAP = TIGHT_GAP
battery_models.TIME_LIMIT = TIGHT_TIME_LIMIT


def solve_day(date):
    table, rn_solution, arrays = run_rn_day(inputs, index_of[date])
    row = table[table["strategy"] == "S"].iloc[0]
    # A check that the tighter settings were really used: an optimal status
    # must come with a gap at or below the new target, and no solve may run
    # much past the new time limit.
    assert row["milp_status"] != "optimal" or row["milp_gap"] <= TIGHT_GAP + 1e-9, "the tight gap was not applied"
    assert row["milp_runtime"] <= TIGHT_TIME_LIMIT + 60, "the new time limit was not applied"
    return table, rn_solution, arrays


run_days(
    name="tight_gap",
    work=work,
    solve_day=solve_day,
    folder=out_dir,
    # Worst case until this session has its own timings: every MILP runs to the new time limit
    reference_seconds={d: float(TIGHT_TIME_LIMIT) for d in work},
    hours=args.hours,
)

# The report, from whatever days are saved
tight = read_days(out_dir)
if tight is None:
    raise SystemExit("No day finished yet, so no report was written.")
tight_s = tight[tight["strategy"] == "S"].set_index("date").sort_index()
tight_profit = tight.pivot(index="date", columns="strategy", values="profit")
rows = []
for date, row in tight_s.iterrows():
    a = load_arrays(out_dir, date)
    old = original_s.loc[date]
    rows.append({
        "date": date,
        "season": "Nov-Feb" if pd.Timestamp(date).month in WINTER_MONTHS else "Mar-Oct",
        "status": row["milp_status"],
        "final gap": f"{row['milp_gap']:.4%}",
        "solve time (s)": row["milp_runtime"],
        "original solve time (s)": old["milp_runtime"],
        "bids differ from x^EV": not same_bids_as(a, "EV"),
        "price-dependent bids": classify_bids(a)["price_dependent_bids"],
        "cleared position differs from x^EV": not same_cleared_as(a, "EV"),
        "EEV": row["eev"],
        "new objective RP": row["rp"],
        "RP - EEV (DKK)": row["rp"] - row["eev"],
        "RP - EEV (% of EEV)": 100 * (row["rp"] - row["eev"]) / abs(row["eev"]) if row["eev"] else np.nan,
        "bound - EEV (DKK)": row["rp_bound"] - row["eev"],
        "original RP - EEV (DKK)": old["rp"] - old["eev"],
        "realized profit, original": original_profit.loc[date, "S"],
        "realized profit, new": tight_profit.loc[date, "S"],
        "realized new - original": tight_profit.loc[date, "S"] - original_profit.loc[date, "S"],
    })
table = pd.DataFrame(rows).set_index("date")
solver_columns = ["season", "status", "final gap", "solve time (s)", "original solve time (s)"]
bid_columns = ["bids differ from x^EV", "price-dependent bids", "cleared position differs from x^EV"]
objective_columns = ["EEV", "new objective RP", "RP - EEV (DKK)", "RP - EEV (% of EEV)", "bound - EEV (DKK)",
                     "original RP - EEV (DKK)"]
profit_columns = ["realized profit, original", "realized profit, new", "realized new - original"]
missing = [d for d in work if d not in table.index]

text = f"""# Tight-gap check: do the bids stay at x^EV when the MILP is solved harder?

{len(work)} days of the original risk-neutral run that reached the 0.1% gap and returned bids identical to
x^EV, solved again with `MIPGap = {TIGHT_GAP:g}` and `TimeLimit = {TIGHT_TIME_LIMIT} s`. Original scenarios,
same MIP start (x^EV as quantity-only bids), all other Gurobi parameters at their defaults as before.

**{len(table)} of {len(work)} days finished.**{" Not finished yet: " + ", ".join(missing) + "." if missing else ""}
This file is rewritten every time `17_tight_gap_check.py` runs.

- Days where the bids now differ from x^EV: **{int(table["bids differ from x^EV"].sum())} of {len(table)}**
- Days where the cleared position on the actual prices differs from x^EV: {int(table["cleared position differs from x^EV"].sum())}
- Sum of the in-sample gain RP - EEV: {table["RP - EEV (DKK)"].sum():,.2f} DKK on a total EEV of {table["EEV"].sum():,.0f} DKK
  ({table["RP - EEV (DKK)"].sum() / table["EEV"].sum():.4%}); at most {table["bound - EEV (DKK)"].sum():,.2f} DKK by the MILP bounds
- Sum of realized profit, new minus original: {table["realized new - original"].sum():,.2f} DKK
- Days that reached the {TIGHT_GAP:g} gap: {int((table["status"] == "optimal").sum())}; days stopped at {TIGHT_TIME_LIMIT} s: {int((table["status"] == "time_limit").sum())}

## Solver

{md_table(table[solver_columns], digits=0)}

## Bids

{md_table(table[bid_columns])}

## In-sample objective against EEV

In the original run RP - EEV was 0 on these days, because the returned bids were x^EV itself.

{md_table(table[objective_columns])}

## Realized profit

{md_table(table[profit_columns])}
"""
report_path.write_text(text, encoding="utf-8")
print(text)
print(f"wrote {report_path}")
