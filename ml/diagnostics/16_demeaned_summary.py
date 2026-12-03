"""
Diagnostic 16: summary of the recentred run of diagnostic 15.

Uses whatever days are finished, so it can be run while 15 is still going.
Every comparison is on the same days: the finished days of the recentred run
against the original run's files for those dates.

Usage (from the folder that contains ml/):
  python ml/diagnostics/16_demeaned_summary.py
  python ml/diagnostics/16_demeaned_summary.py --run <folder of a 15 run> --out <markdown file>

Output: ml/output/diagnostics/demeaned_summary.md
"""

import argparse
from pathlib import Path

import numpy as np
import pandas as pd

from diag_common import DIAG_DIR, SEASONS, TOL, md_table, season_masks
from run_tools import (classify_bids, load_arrays, newey_west_dm, original_dm, read_days, same_bids_as,
                       same_cleared_as)
from config import OPT_DAYS_DIR

NW_LAGS = 5   # as in Part 4 of the report

parser = argparse.ArgumentParser(description="Summary of the recentred risk-neutral run.")
parser.add_argument("--run", type=Path, default=DIAG_DIR / "optimization_days_demeaned",
                    help="folder with the day files of diagnostic 15")
parser.add_argument("--out", type=Path, default=DIAG_DIR / "demeaned_summary.md", help="markdown file to write")
args = parser.parse_args()
run_dir = args.run.resolve()

new = read_days(run_dir) if run_dir.exists() else None
if new is None:
    raise SystemExit(f"No finished days in {run_dir} yet.")
dates = sorted(new["date"].unique())
original = pd.concat([pd.read_parquet(OPT_DAYS_DIR / f"{d}_rn.parquet") for d in dates], ignore_index=True)

profit_new = new.pivot(index="date", columns="strategy", values="profit").loc[dates]
profit_old = original.pivot(index="date", columns="strategy", values="profit").loc[dates]
s_new = new[new["strategy"] == "S"].set_index("date").loc[dates]
s_old = original[original["strategy"] == "S"].set_index("date").loc[dates]
masks = season_masks(pd.to_datetime(dates))
n = len(dates)

# Realized profit on the same days. D does not depend on the scenarios, so it
# must be the same number in both runs.
assert np.allclose(profit_new["D"], profit_old["D"], atol=1e-6), "deterministic profit differs between the runs"
total_d = profit_new["D"].sum()
profits = pd.DataFrame({
    "D": profit_new["D"], "EV recentred": profit_new["EV"], "S recentred": profit_new["S"],
    "EV original": profit_old["EV"], "S original": profit_old["S"], "PF": profit_new["PF"]})
profit_table = pd.DataFrame({"total profit DKK": profits.sum(), "relative to D": profits.sum() / total_d,
                             "mean per day": profits.mean(), "negative days": (profits < 0).sum()})
profit_table.index.name = "strategy"
season_table = pd.DataFrame({
    season: {"days": int(m.sum()),
             "D": profits["D"].to_numpy()[m].sum(),
             "S recentred / D": profits["S recentred"].to_numpy()[m].sum() / profits["D"].to_numpy()[m].sum(),
             "S original / D": profits["S original"].to_numpy()[m].sum() / profits["D"].to_numpy()[m].sum()}
    for season, m in masks.items() if m.sum() > 0}).T
season_table.index.name = "season"
season_table["days"] = season_table["days"].astype(int)

# Per day: the bids of the new run, and whether EV and S are the deterministic schedule
day_rows, kind_counts = [], {"buy": {}, "sell": {}}
for date in dates:
    a = load_arrays(run_dir, date)
    kinds = classify_bids(a)
    for side in ["buy", "sell"]:
        for kind, count in zip(*np.unique(kinds[side], return_counts=True)):
            kind_counts[side][kind] = kind_counts[side].get(kind, 0) + int(count)
    dependent_cleared = int(((kinds["buy"] == "price-dependent") & (a["S_RN_c_hat"] > TOL)).sum()
                            + ((kinds["sell"] == "price-dependent") & (a["S_RN_d_hat"] > TOL)).sum())
    day_rows.append({
        "date": date,
        "price_dependent_bids": kinds["price_dependent_bids"],
        "price_dependent_hours": kinds["price_dependent_hours"],
        "dependent_cleared_on_actual": dependent_cleared,
        "EV_schedule_equals_D": bool(np.allclose(a["EV_c"], a["D_c"], atol=TOL) and np.allclose(a["EV_d"], a["D_d"], atol=TOL)),
        "S_bids_equal_D": same_bids_as(a, "D"),
        "S_cleared_equals_D": same_cleared_as(a, "D"),
    })
days = pd.DataFrame(day_rows).set_index("date")
days["EV_minus_D"] = profit_new["EV"] - profit_new["D"]
days["S_minus_D"] = profit_new["S"] - profit_new["D"]

# EV recentred against D
ev_differs = days[days["EV_minus_D"].abs() > 1e-6]
ev_schedule_differs = days[~days["EV_schedule_equals_D"]]
if len(ev_differs):
    ev_text = (f"EV(recentred) differs from D in realized profit on **{len(ev_differs)} of {n} days**:\n\n"
               + md_table(ev_differs[["EV_minus_D", "EV_schedule_equals_D"]].rename(columns={
                   "EV_minus_D": "EV - D (DKK)", "EV_schedule_equals_D": "same schedule"})))
else:
    ev_text = f"EV(recentred) equals D in realized profit on **all {n} days** (largest difference " \
              f"{days['EV_minus_D'].abs().max():.2e} DKK)."
if len(ev_schedule_differs):
    ev_text += (f"\n\nThe EV schedule differs from the D schedule in some hour on {len(ev_schedule_differs)} days "
                f"({', '.join(ev_schedule_differs.index[:20])}{' ...' if len(ev_schedule_differs) > 20 else ''}). "
                "With equal profit this is an LP tie: two schedules that are equally good on the forecast.")
else:
    ev_text += f" The EV schedule equals the D schedule hour by hour on all {n} days."

# S recentred against D
def comparison_row(profit_s, profit_d):
    """S against D on one set of days: ratio, differences, day counts and both DM tests."""
    profit_s, profit_d = np.asarray(profit_s, dtype=float), np.asarray(profit_d, dtype=float)
    difference = profit_s - profit_d
    if len(difference) == 0:
        return pd.Series({"days": 0}, dtype=object)
    dm_plain, p_plain = original_dm(difference)
    dm_nw, p_nw = newey_west_dm(difference, NW_LAGS)
    # An object row keeps the day counts as whole numbers next to the DKK amounts
    return pd.Series({
        "days": len(difference), "S / D": profit_s.sum() / profit_d.sum(),
        "sum S - D (DKK)": difference.sum(), "mean S - D (DKK/day)": difference.mean(),
        "days S > D": int((difference > 1e-6).sum()), "days S < D": int((difference < -1e-6).sum()),
        "days S = D": int((np.abs(difference) <= 1e-6).sum()),
        "DM original": dm_plain, "p original": p_plain,
        f"DM Newey-West lag {NW_LAGS}": dm_nw, f"p Newey-West lag {NW_LAGS}": p_nw,
    }, dtype=object)


diff = days["S_minus_D"].to_numpy()
test_table = pd.DataFrame({
    "S recentred vs D": comparison_row(profits["S recentred"], profits["D"]),
    "S original vs D (same days)": comparison_row(profits["S original"], profits["D"]),
}).T
test_table.index.name = "comparison"

# The same comparison split by how the MILPs ended. A day counts as solved
# only if both the recentred and the original MILP reached the 0.1% gap, so
# both strategies are compared on days where neither result depends on the
# time limit.
both_optimal = ((s_new["milp_status"] == "optimal") & (s_old["milp_status"] == "optimal")).to_numpy()
status_groups = {"both MILPs optimal": both_optimal, "either MILP at the time limit": ~both_optimal}
status_table = pd.DataFrame({
    f"{label}: {name}": comparison_row(profits[column].to_numpy()[mask], profits["D"].to_numpy()[mask])
    for name, mask in status_groups.items()
    for label, column in [("S recentred vs D", "S recentred"), ("S original vs D", "S original")]
}).T
status_table.index.name = "MILP status: comparison"
status_counts = pd.Series({
    "both optimal": int(both_optimal.sum()),
    "only the recentred MILP at the time limit": int(((s_new["milp_status"] != "optimal") & (s_old["milp_status"] == "optimal")).sum()),
    "only the original MILP at the time limit": int(((s_new["milp_status"] == "optimal") & (s_old["milp_status"] != "optimal")).sum()),
    "both at the time limit": int(((s_new["milp_status"] != "optimal") & (s_old["milp_status"] != "optimal")).sum()),
}, name="days")
status_counts.index.name = "MILP status"

# The recentred run next to the original full-year numbers of step 10. The
# original row always uses all saved days of the original run; the recentred
# row uses the finished days, which is the full year once all days are saved.
original_all = pd.concat([pd.read_parquet(f) for f in sorted(OPT_DAYS_DIR.glob("*_rn.parquet"))], ignore_index=True)
original_all = original_all.pivot(index="date", columns="strategy", values="profit").sort_index()
n_all = len(original_all)
coverage = "full year" if n == n_all else f"partial, {n} of {n_all} days"
year_table = pd.DataFrame({
    f"S recentred vs D ({coverage})": comparison_row(profits["S recentred"], profits["D"]),
    f"S original vs D, step 10 (full year, {n_all} days)": comparison_row(original_all["S"], original_all["D"]),
}).T[["days", "S / D", "mean S - D (DKK/day)", "DM original", "p original",
      f"DM Newey-West lag {NW_LAGS}", f"p Newey-West lag {NW_LAGS}"]]
year_table.index.name = "comparison"

# Time-limit days and the largest gap by season, for both runs
gap_rows = {}
for season, m in masks.items():
    if m.sum() == 0:
        continue
    gap_rows[season] = pd.Series({
        "days": int(m.sum()),
        "time-limit days, recentred": int(s_new["time_limit_hit"].to_numpy()[m].sum()),
        "time-limit days, original": int(s_old["time_limit_hit"].to_numpy()[m].sum()),
        "max gap, recentred": f"{s_new['milp_gap'].to_numpy()[m].max():.2%}",
        "max gap, original": f"{s_old['milp_gap'].to_numpy()[m].max():.2%}",
        "median gap, recentred": f"{np.median(s_new['milp_gap'].to_numpy()[m]):.2%}",
        "median gap, original": f"{np.median(s_old['milp_gap'].to_numpy()[m]):.2%}",
        "mean solve time (s), recentred": s_new["milp_runtime"].to_numpy()[m].mean(),
        "mean solve time (s), original": s_old["milp_runtime"].to_numpy()[m].mean(),
    }, dtype=object)
gap_table = pd.DataFrame(gap_rows).T
gap_table.index.name = "season"

largest =days.reindex(days["S_minus_D"].abs().sort_values(ascending=False).index).head(10)
largest = largest[largest["S_minus_D"].abs() > 1e-6]
largest_table = largest[["S_minus_D", "price_dependent_bids", "dependent_cleared_on_actual"]].rename(columns={
    "S_minus_D": "S - D (DKK)", "price_dependent_bids": "price-dependent bids",
    "dependent_cleared_on_actual": "of which cleared on actual price"})
largest_table["repair"] = s_new.loc[largest.index, "repair_needed"].astype(bool)
largest_table["MILP status"] = s_new.loc[largest.index, "milp_status"]

# Bid classification
kinds_all = sorted(set(kind_counts["buy"]) | set(kind_counts["sell"]))
class_table = pd.DataFrame({side: [kind_counts[side].get(k, 0) for k in kinds_all] for side in ["buy", "sell"]},
                           index=pd.Index(kinds_all, name="kind"))
class_table["both sides"] = class_table.sum(axis=1)
identity = pd.Series({
    "bids identical to x^D (quantity-only, same quantities every hour)": int(days["S_bids_equal_D"].sum()),
    "quantity-only bids, but other quantities than x^D":
        int(((days["price_dependent_bids"] == 0) & ~days["S_bids_equal_D"]).sum()),
    "has price-dependent bids, cleared position on the actual day equals x^D":
        int(((days["price_dependent_bids"] > 0) & days["S_cleared_equals_D"]).sum()),
    "has price-dependent bids, cleared position differs from x^D":
        int(((days["price_dependent_bids"] > 0) & ~days["S_cleared_equals_D"]).sum()),
}, name="days")
identity.index.name = f"the {n} finished days"

# In-sample VSS. If a MILP stopped early, RP is its incumbent, so VSS is a
# lower bound and the MILP bound gives the upper bound.
def solver_column(s):
    """VSS, its upper bound and the solver statistics of one run on the finished days."""
    # An object column keeps the day counts as whole numbers next to the DKK amounts
    return pd.Series({
        "sum VSS = RP - EEV (DKK)": s["vss"].sum(),
        "VSS / sum D": s["vss"].sum() / total_d,
        "upper bound, sum (bound - EEV) (DKK)": (s["rp_bound"] - s["eev"]).sum(),
        "upper bound / sum D": (s["rp_bound"] - s["eev"]).sum() / total_d,
        "days with VSS = 0": int((s["vss"] < 1e-6).sum()),
        "EVPI / sum D": s["evpi"].sum() / total_d,
        "days at the time limit": int(s["time_limit_hit"].sum()),
        "median gap": s["milp_gap"].median(),
        "max gap": s["milp_gap"].max(),
        "mean solve time (s)": s["milp_runtime"].mean(),
        "days repaired": int(s["repair_needed"].sum()),
        "imbalance result (DKK)": s["imbalance_result"].sum(),
    }, dtype=object)


vss_table = pd.DataFrame({"recentred": solver_column(s_new), "original, same days": solver_column(s_old)})
vss_table.index.name = "risk-neutral MILP"

failed_file = run_dir / "failed_days.csv"
failed_text = ""
if failed_file.exists():
    failures = pd.read_csv(failed_file)
    still_missing = sorted(set(failures["date"]) - set(dates))
    failed_text = (f"\n`failed_days.csv` has {len(failures)} entries. Days that failed and are still not saved: "
                   f"{', '.join(still_missing) if still_missing else 'none'}.\n")

text = f"""# Recentred scenarios: summary of the finished days

Scenarios shifted per day and hour so that the scenario mean equals the point forecast (variant A).
Same model, time limit (300 s), gap (0.1%) and MIP start as the original run.

**{n} finished days**, {dates[0]} to {dates[-1]}, read from `{run_dir}`. All comparisons below are on
these days only. This file is rewritten every time `16_demeaned_summary.py` runs.
{failed_text}
## Realized profit

{md_table(profit_table, digits=4)}

{md_table(season_table, digits=4)}

## Does EV(recentred) equal D?

{ev_text}

## S(recentred) against D

Daily difference is `profit S - profit D`. DM as in Part 4 of the report: "original" is the step 10
formula, Newey-West uses a Bartlett kernel with {NW_LAGS} lags. With few finished days the test means little.

{md_table(test_table, digits=4)}

The days with the largest |S - D| in the recentred run:

{md_table(largest_table) if len(largest_table) else "S equals D on every finished day."}

### Split by MILP status

A day is in the first group only if both the recentred and the original MILP reached the 0.1% gap.
The days of a group are not consecutive, so the Newey-West lags are lags in the filtered sequence
and those rows are indicative.

{md_table(status_counts.to_frame())}

{md_table(status_table, digits=4)}

### Recentred run next to the original full-year result

The original row is the step 10 comparison on all {n_all} days of the original run. The two rows
cover the same days only when the recentred run is complete.

{md_table(year_table, digits=4)}

## Time-limit days and gaps by season

{md_table(gap_table, digits=1)}

## Bid classification of the recentred run

{n} days x 24 hours x 2 sides = {n * 48:,} bids.

{md_table(class_table)}

- Price-dependent bids: {int(days["price_dependent_bids"].sum())}, in {int(days["price_dependent_hours"].sum())} of {n * 24:,} day-hours.
- Days with at least one price-dependent bid: {int((days["price_dependent_bids"] > 0).sum())} of {n}.
- Price-dependent bids that cleared on the actual price: {int(days["dependent_cleared_on_actual"].sum())}.

How often S is the deterministic schedule:

{md_table(identity.to_frame())}

## In-sample VSS and solver statistics

VSS is `RP - EEV` with RP the MILP incumbent, so it is a lower bound when a MILP stopped at the time
limit. The upper bound replaces RP by the MILP's best bound.

{md_table(vss_table, digits=4)}
"""
args.out.parent.mkdir(parents=True, exist_ok=True)
args.out.write_text(text, encoding="utf-8")
print(text)
print(f"wrote {args.out}")
