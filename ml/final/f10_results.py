"""
Final run, step 10: every table, number and figure of the results chapters,
from the saved files of one period. Nothing is solved here.

It replaces, for the final run, 10_summarize.py and the diagnostics the thesis
took its numbers from (11, 12, 13, 16, 18, 19, 20). Those were written around
two runs, "original" and "recentred"; the final run has one scenario design.
The definitions are the ones the thesis states and thesis_checks.md documents:

  - totals are divided by the total deterministic profit over the same days
  - Diebold-Mariano with the long-run variance of Diebold and Mariano (1995),
    uniform window, L = 0, 5 and 7 (common.dm_uniform); two-sided for profits
  - realized CVaR over days: the Rockafellar-Uryasev value (battery_models.cvar);
    "worst 10% of days": the plain mean of the floor(0.10 N) worst days
  - full cycles and simultaneous hours on the physical dispatch after repair
  - seasons: November-February and March-October

  --period test   the final run (reads <out>/optimization_days/)
  --period val    the trial run on validation days (<out>/optimization_days_val/)

Usage (from the project folder): python ml/final/f10_results.py --period test --final-run

Input:  the day files, <out>/scenarios_<period>.npz, <out>/daily_forecasts.parquet
Output: <out>/results_<period>/results.md, the tables as csv,
        figures/daily_profit_by_strategy, cumulative_profit, risk_return_frontier (pdf and png)
"""

import argparse

import common
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from matplotlib.lines import Line2D
from matplotlib.path import Path as LinePath
from scipy import stats

from battery_models import TOL, clear, cvar
from config import (ALPHAS, CENTRING, CVAR_DAY_STEP, DAILY_FORECASTS_PATH, E_INIT, KAPPAS, STAGE3_DEADLINE,
                    STAGE3_KAPPAS, LIBRARY_MODE, LIBRARY_START, MIP_GAP,
                    OPT_DAYS_DIR, OUT_DIR, TIME_LIMIT, TIME_LIMIT_CVAR)
from scenario_tools import coverage, crps, interval_width

parser = argparse.ArgumentParser(description="Tables, numbers and figures of the results chapters.")
common.add_period_argument(parser, choices=("test", "val"))
parser.add_argument("--saved-days-are-the-period", action="store_true",
                    help="trial runs only: count the stages against the days that are saved, not the whole period")
args = parser.parse_args()
common.check_period(args)
assert not (args.saved_days_are_the_period and args.period == "test"), "not for the final run"

folder = OPT_DAYS_DIR if args.period == "test" else OUT_DIR / f"optimization_days_{args.period}"
out = OUT_DIR / f"results_{args.period}"
fig_dir = out / "figures"
fig_dir.mkdir(parents=True, exist_ok=True)
SEASONS = ["all", "Nov-Feb", "Mar-Oct"]
LAGS = [0, 5, 7]
text = []


def section(title):
    text.append(f"\n## {title}\n")


def add(paragraph):
    text.append(paragraph.strip("\n") + "\n")


def add_table(name, table, digits=2):
    table.to_csv(out / f"{name}.csv", index=False)
    text.append(common.md_table(table, digits=digits) + "\n")


def read(part):
    files = sorted(folder.glob(f"*_{part}.parquet"))
    return pd.concat([pd.read_parquet(f) for f in files], ignore_index=True) if files else None


def load_arrays(date, part):
    with np.load(folder / f"{date}_{part}_arrays.npz") as f:
        return {k: f[k] for k in f.files}


def dm_row(name, diff):
    """N, mean, and DM with its two-sided p-value for L = 0, 5, 7; lags are lags in the sequence given."""
    diff = np.asarray(diff, dtype=float)
    row = {"comparison": name, "N": len(diff), "mean difference per day": diff.mean(),
           "days > 0": int((diff > TOL).sum()), "days < 0": int((diff < -TOL).sum()),
           "days = 0": int((np.abs(diff) <= TOL).sum())}
    for lag in LAGS:
        if len(diff) > lag + 2 and diff.std() > 0:
            dm, long_run = common.dm_uniform(diff, lag)
            row[f"DM L={lag}"] = dm
            row[f"p L={lag}"] = common.p_two_sided(dm) if long_run > 0 else np.nan
        else:
            row[f"DM L={lag}"] = row[f"p L={lag}"] = np.nan
    # Sign test on the days that differ: under H0 a difference is as often positive as negative.
    # It does not lean on the normal approximation, which is weak when most days are zero.
    nonzero = row["days > 0"] + row["days < 0"]
    row["sign test p"] = stats.binomtest(row["days > 0"], nonzero, 0.5).pvalue if nonzero else np.nan
    return row


def worst_mean(values, k):
    return float(np.sort(np.asarray(values, dtype=float))[:k].mean()) if k > 0 else np.nan


# ---------------------------------------------------------------- data

rn = read("rn")
if rn is None:
    raise SystemExit(f"No finished day in {folder}.")
cv = read("cvar")
data = np.load(OUT_DIR / f"scenarios_{args.period}.npz")
all_dates = [str(d) for d in data["dates"]]
profit = rn.pivot(index="date", columns="strategy", values="profit").sort_index()
days = list(profit.index)
pos = [all_dates.index(d) for d in days]
actual, forecast, scenarios = data["actual"][pos], data["forecast"][pos], data["scenarios"][pos]
dates = pd.to_datetime(days)
masks = common.season_masks(dates)
masks = {s: m for s, m in masks.items() if m.any()}
s_rn = rn[rn["strategy"] == "S"].set_index("date").loc[days]
arrays = {d: load_arrays(d, "rn") for d in days}
total_d = profit["D"].sum()
n = len(days)

commits = sorted(set(rn["git_commit"]) | (set(cv["git_commit"]) if cv is not None else set()))
configs = sorted(set(rn["config_sha256"]) | (set(cv["config_sha256"]) if cv is not None else set()))
dirty = bool(rn["git_dirty"].any() or (cv is not None and cv["git_dirty"].any()))

text.append(f"# Results, {args.period} period\n")
add(f"""
Written by `ml/final/f10_results.py` from the day files in `{folder.relative_to(OUT_DIR.parent.parent).as_posix()}/`.
{n} of {len(all_dates)} days have a risk-neutral day file ({days[0]} to {days[-1]}){"" if n == len(all_dates) else " **(the run is not complete)**"}.
All amounts are DKK, prices DKK/MWh. Seasons: Nov-Feb and Mar-Oct by delivery date.

- Commit of the code in the day files: {", ".join(f"`{c}`" for c in commits)}{" **(more than one)**" if len(commits) > 1 else ""}
- Hash of the run configuration in the day files: {", ".join(f"`{c[:16]}`" for c in configs)}{" **(more than one)**" if len(configs) > 1 else ""}
- Uncommitted changes when a day was solved: {"**yes**" if dirty else "no"}
- This file: commit `{common.STAMP['git_commit']}`, configuration `{common.STAMP['config_sha256'][:16]}`
- Configuration: `{common.STAMP['config']}`
""")

# ---------------------------------------------------------------- scenarios

section("Point forecast and scenarios on these days")
rows = []
for season, mask in masks.items():
    scen, act, fc = scenarios[mask], actual[mask], forecast[mask]
    mae = np.abs(act - fc).mean()
    row = {"season": season, "days": int(mask.sum()), "MAE": mae, "RMSE": np.sqrt(((act - fc) ** 2).mean()),
           "mean of actual - forecast": (act - fc).mean()}
    for level in (0.5, 0.8, 0.9):
        row[f"coverage {level:.0%}"] = f"{100 * coverage(scen, act, level):.1f}%"
    row.update({"CRPS": crps(scen, act), "CRPS / MAE": crps(scen, act) / mae,
                "bias (scenario mean - actual)": (scen.mean(axis=1) - act).mean(),
                "width of the 80% interval": interval_width(scen, 0.8)})
    rows.append(row)
add_table("scenarios", pd.DataFrame(rows))
nominal = np.arange(0.1, 1.0, 0.1)
add("Empirical coverage of the central intervals: " + ", ".join(
    f"{level:.0%}: {100 * coverage(scenarios, actual, level):.1f}%" for level in nominal) + ".")
lib = data["library_days"][pos]
add(f"Library ({LIBRARY_MODE}, from {LIBRARY_START}, centring {CENTRING}): {int(lib.min())} residual vectors on the "
    f"first of these days, {int(lib.max())} on the last. Distinct scenarios per day: "
    f"{min(len(np.unique(s, axis=0)) for s in scenarios)} to {max(len(np.unique(s, axis=0)) for s in scenarios)}.")
# The residuals that could be drawn on the last of these days
fc = pd.read_parquet(DAILY_FORECASTS_PATH)
fc = fc[(fc["date"] >= LIBRARY_START) & (fc["date"] < (dates[-1] if LIBRARY_MODE == "rolling" else dates[0]))]
residual = (fc["price"] - fc["forecast"]).groupby(fc["hour"]).mean()
add(f"Residuals (actual - forecast) in the library of the last day: mean {(fc['price'] - fc['forecast']).mean():.2f}, "
    f"mean absolute value {(fc['price'] - fc['forecast']).abs().mean():.2f}; hourly mean from {residual.min():.2f} "
    f"(hour {int(residual.idxmin())}) to {residual.max():.2f} (hour {int(residual.idxmax())}).")

# ---------------------------------------------------------------- fallback days

section("Fallback days")
add("A MILP whose bids failed the consistency check twice (the second time with Gurobi Seed = 1) was replaced "
    "by the quantity-only bids of x^EV (preregistration, Amendment 3). A fallback under a CVaR configuration "
    "need not satisfy the CVaR constraint. `check failures` also counts MILPs that passed on the second attempt.")
fallback_rows = []
for part_name, table_ in [("risk-neutral", rn), ("CVaR", cv)]:
    if table_ is None or "fallback" not in table_:
        continue
    milps = table_[table_["milp_status"].notna()].copy()
    if part_name == "risk-neutral":
        milps["what"] = "S risk-neutral"
    else:
        milps["what"] = [f"CVaR^max a={a:.2f}" if st == "CVaRmax" else f"S a={a:.2f} k={k:.2f}"
                         for st, a, k in zip(milps["strategy"], milps["alpha"], milps["kappa"])]
    for what, g in milps.groupby("what", sort=False):
        fb = g[g["fallback"].astype(bool)]
        fallback_rows.append({"strategy / configuration": what, "MILPs": len(g),
                              "check failures (MILPs)": int((g["check_failures"] > 0).sum()),
                              "largest mismatch (DKK)": g["check_mismatch"].max(),
                              "fallback days": len(fb), "dates": ", ".join(sorted(fb["date"])) or "-"})
if fallback_rows:
    add_table("fallback_days", pd.DataFrame(fallback_rows), digits=4)
    add(f"Fallback MILPs in total: {sum(r['fallback days'] for r in fallback_rows)}.")
else:
    add("The day files have no fallback column (run without `fallback_on_bid_check`).")

# ---------------------------------------------------------------- realized profit

section("Realized profit, risk-neutral part")
rows = []
for name in ["PF", "D", "EV", "S"]:
    row = {"strategy": name}
    for season, mask in masks.items():
        row[f"total, {season}"] = profit[name][mask].sum()
        row[f"relative to D, {season}"] = profit[name][mask].sum() / profit["D"][mask].sum()
    row["mean per day"] = profit[name].mean()
    row["days with negative profit"] = int((profit[name] < 0).sum())
    rows.append(row)
add_table("profit", pd.DataFrame(rows), digits=4)
add(f"Total deterministic profit: {total_d:,.2f} on {n} days.")

rows = [{"quantity": "sum(S - D) / sum(D)", "value": (profit["S"] - profit["D"]).sum() / total_d},
        {"quantity": "sum(S - EV) / sum(D)", "value": (profit["S"] - profit["EV"]).sum() / total_d},
        {"quantity": "sum(PF - S) / sum(D)", "value": (profit["PF"] - profit["S"]).sum() / total_d},
        {"quantity": "sum(PF - D) / sum(D)", "value": (profit["PF"] - profit["D"]).sum() / total_d},
        {"quantity": "sum(S - D), DKK", "value": (profit["S"] - profit["D"]).sum()},
        {"quantity": "sum(EV - D), DKK", "value": (profit["EV"] - profit["D"]).sum()}]
for season, mask in masks.items():
    if season != "all":
        rows.append({"quantity": f"sum(S - D), DKK, {season}", "value": (profit["S"] - profit["D"])[mask].sum()})
        rows.append({"quantity": f"sum(PF - D) / sum(D), {season}",
                     "value": (profit["PF"] - profit["D"])[mask].sum() / profit["D"][mask].sum()})
add_table("realized_gaps", pd.DataFrame(rows), digits=4)

ev_equals_d = int((np.abs(profit["EV"] - profit["D"]) <= TOL).sum())
ev_schedule_equals_d = sum(np.allclose(arrays[d]["EV_c"], arrays[d]["D_c"], atol=TOL)
                           and np.allclose(arrays[d]["EV_d"], arrays[d]["D_d"], atol=TOL) for d in days)
add(f"EV and D: the same realized profit on {ev_equals_d} of {n} days; the same schedule hour by hour on "
    f"{ev_schedule_equals_d} of {n} days. Largest |scenario mean - point forecast| over all days and hours: "
    f"{np.abs(scenarios.mean(axis=1) - forecast).max():.2e}.")

section("Diebold-Mariano tests on daily profit")
add("Difference = profit of the first-named minus the second-named, so a negative statistic means the first "
    "earns less. Two-sided p-values from the standard normal. `n/a` where the variance estimate is not positive.")
optimal = (s_rn["milp_status"] == "optimal").to_numpy()
dm_rows = [dm_row("S vs D", profit["S"] - profit["D"]), dm_row("EV vs D", profit["EV"] - profit["D"]),
           dm_row("S vs EV", profit["S"] - profit["EV"]),
           dm_row("S vs D, days where the MILP reached the gap", (profit["S"] - profit["D"])[optimal]),
           dm_row("S vs D, days where the MILP stopped at the time limit", (profit["S"] - profit["D"])[~optimal])]
for season, mask in masks.items():
    if season != "all":
        dm_rows.append(dm_row(f"S vs D, {season}", (profit["S"] - profit["D"])[mask]))
add_table("dm_profit", pd.DataFrame(dm_rows), digits=4)
diff = (profit["S"] - profit["D"]).to_numpy()
if len(diff) > 9:
    centred = diff - diff.mean()
    gamma0 = centred @ centred / len(diff)
    acf = [centred[k:] @ centred[:-k] / len(diff) / gamma0 if gamma0 > 0 else np.nan for k in range(1, 8)]
    add("Autocorrelation of the daily S - D, lags 1-7: " + ", ".join(f"{a:+.3f}" for a in acf)
        + f" (95% band under no autocorrelation: +-{1.96 / np.sqrt(len(diff)):.3f}).")

# ---------------------------------------------------------------- in-sample values and the solver

section("In-sample values and solver statistics, risk-neutral MILP")
rows = []
for season, mask in masks.items():
    s = s_rn[mask]
    d_total = profit["D"][mask].sum()
    rows.append({
        "season": season, "days": int(mask.sum()),
        "VSS = sum(RP - EEV) / sum(D)": s["vss"].sum() / d_total,
        "upper bound, sum(bound - EEV) / sum(D)": (s["rp_bound"] - s["eev"]).sum() / d_total,
        "EVPI = sum(WS - RP) / sum(D)": s["evpi"].sum() / d_total,
        "sum VSS (DKK)": s["vss"].sum(), "days with VSS = 0": int((s["vss"].abs() <= 1e-6).sum()),
        "days at the time limit": int((s["milp_status"] == "time_limit").sum()),
        "median gap": s["milp_gap"].median(), "90th percentile gap": s["milp_gap"].quantile(0.9),
        "largest gap": s["milp_gap"].max(), "mean solve time (s)": s["milp_runtime"].mean(),
        "total solve time (h)": s["milp_runtime"].sum() / 3600})
add_table("vss_solver", pd.DataFrame(rows), digits=4)
add(f"Stopping rule: {MIP_GAP:.1%} gap or {TIME_LIMIT} s (risk-neutral) and {TIME_LIMIT_CVAR} s (CVaR MILPs). "
    f"MILP size: {int(s_rn['milp_binaries'].iloc[0]):,} binaries, {int(s_rn['milp_vars'].iloc[0]):,} variables, "
    f"{int(s_rn['milp_constraints'].min()):,} to {int(s_rn['milp_constraints'].max()):,} constraints. "
    f"Repaired days: {int(s_rn['repair_needed'].sum())}; deviation volume {s_rn['deviation_volume'].sum():.4f} MWh; "
    f"net imbalance result {s_rn['imbalance_result'].sum():,.2f}.")

# ---------------------------------------------------------------- bids

section("Bids of the risk-neutral stochastic strategy")
bid_rows, day_kinds = [], {"bids identical to x^D (quantity-only)": 0, "quantity-only, other quantities than x^D": 0,
                           "price-dependent bids, cleared position equals x^D": 0,
                           "price-dependent bids, cleared position differs from x^D": 0}
counts = {"buy": [0, 0, [], []], "sell": [0, 0, [], []]}   # bids, cleared on the actual price, quantities, shares accepting
classes = {"always cleared": [0, 0], "price-dependent": [0, 0], "no bid": [0, 0]}
for i, d in enumerate(days):
    a = arrays[d]
    scen = scenarios[i]
    dep_b, dep_s = a["S_RN_price_dependent_b"], a["S_RN_price_dependent_s"]
    for side, dep, q, p, hat, accept in [("buy", dep_b, a["S_RN_qb"], a["S_RN_pb"], a["S_RN_c_hat"], scen.T <= a["S_RN_pb"][:, None]),
                                         ("sell", dep_s, a["S_RN_qs"], a["S_RN_ps"], a["S_RN_d_hat"], scen.T >= a["S_RN_ps"][:, None])]:
        counts[side][0] += int(dep.sum())
        counts[side][1] += int((dep & (hat > TOL)).sum())
        counts[side][2] += list(q[dep])
        counts[side][3] += list(accept[dep].mean(axis=1))
        column = 0 if side == "buy" else 1
        classes["price-dependent"][column] += int(dep.sum())
        classes["no bid"][column] += int((q <= TOL).sum())
        classes["always cleared"][column] += int(((q > TOL) & ~dep).sum())
    quantity_only = not (dep_b.any() or dep_s.any())
    same_bids = np.allclose(a["S_RN_qb"], a["D_c"], atol=TOL) and np.allclose(a["S_RN_qs"], a["D_d"], atol=TOL)
    same_cleared = np.allclose(a["S_RN_c_hat"], a["D_c"], atol=TOL) and np.allclose(a["S_RN_d_hat"], a["D_d"], atol=TOL)
    key = ("bids identical to x^D (quantity-only)" if quantity_only and same_bids else
           "quantity-only, other quantities than x^D" if quantity_only else
           "price-dependent bids, cleared position equals x^D" if same_cleared else
           "price-dependent bids, cleared position differs from x^D")
    day_kinds[key] += 1
add_table("bid_classes", pd.DataFrame([{"kind": k, "buy": v[0], "sell": v[1], "both sides": v[0] + v[1]}
                                       for k, v in classes.items()]))
rows = []
for side in ["buy", "sell"]:
    c = counts[side]
    rows.append({"side": side, "price-dependent bids": c[0],
                 "mean quantity (MW)": float(np.mean(c[2])) if c[2] else np.nan,
                 "median share of scenarios accepting": float(np.median(c[3])) if c[3] else np.nan,
                 "cleared on the actual price": c[1]})
both = counts["buy"][2] + counts["sell"][2], counts["buy"][3] + counts["sell"][3]
rows.append({"side": "both", "price-dependent bids": counts["buy"][0] + counts["sell"][0],
             "mean quantity (MW)": float(np.mean(both[0])) if both[0] else np.nan,
             "median share of scenarios accepting": float(np.median(both[1])) if both[1] else np.nan,
             "cleared on the actual price": counts["buy"][1] + counts["sell"][1]})
add_table("price_dependent_bids", pd.DataFrame(rows), digits=4)
add_table("day_kinds", pd.DataFrame([{"the days": k, "days": v} for k, v in day_kinds.items()]))
add(f"{n} days x 24 hours x 2 sides = {n * 48:,} bids. Days with at least one price-dependent bid: "
    f"{int((s_rn['price_dependent_bids'] > 0).sum())}. A bid is price-dependent if it has a quantity and is "
    "accepted in some but not all scenarios (`battery_models.canonical_bids`).")

# ---------------------------------------------------------------- battery use

section("Battery use")


def use_rows(table, name, index_dates):
    season_masks_ = common.season_masks(pd.to_datetime(index_dates))
    row = {"strategy": name, "days": len(table)}
    for season, mask in season_masks_.items():
        if mask.any():
            row[f"full cycles per day, {season}"] = table["full_cycles"].to_numpy()[mask].mean()
    for season, mask in season_masks_.items():
        if mask.any():
            row[f"simultaneous hours, {season}"] = int(table["simultaneous_hours"].to_numpy()[mask].sum())
    return row


rows = [use_rows(rn[rn["strategy"] == name].set_index("date").loc[days], name, days) for name in ["PF", "D", "EV", "S"]]
add_table("battery_use", pd.DataFrame(rows), digits=4)
add(f"Hours in total: {n * 24:,}. Simultaneous hours: charging and discharging both above 1e-6 MW in the same hour.")

# Energy left above e_init at the end of the day earns nothing (eq:terminal). How much is it?
rows = []
for name in ["PF", "D", "EV", "S"]:
    end = np.array([arrays[d][f"{'S_RN' if name == 'S' else name}_e"][-1] for d in days]) - E_INIT
    rows.append({"strategy": name, "days ending above e_init": int((end > TOL).sum()),
                 "energy left above e_init, sum over days (MWh)": float(end[end > TOL].sum()),
                 "the same valued at the day's mean actual price (DKK)":
                     float((end * actual.mean(axis=1))[end > TOL].sum()),
                 "as a share of the strategy's profit": float((end * actual.mean(axis=1))[end > TOL].sum()
                                                              / profit[name].sum())})
add_table("end_of_day_energy", pd.DataFrame(rows), digits=4)
add("The value in the last two columns is an indication only: it prices the stored energy at the mean price of "
    "the day it was left on, not at what it could have earned the next day.")

# ---------------------------------------------------------------- CVaR part

def cvar_report(title, cvar_days, kappas, tag, lag_note):
    """
    The CVaR tables for one set of days and kappas. Called for stage 2 (all
    configurations on every CVAR_DAY_STEP-th day) and, only if stage 3 is
    complete, for the stage 3 kappas on all days. tag goes into the csv names.
    """
    section(title)
    frontier = {}
    cv_s = cv[(cv["strategy"] == "S") & cv["date"].isin(cvar_days) & cv["kappa"].isin(kappas)].copy()
    cv_s["config"] = [f"S a={a:.2f} k={k:.2f}" for a, k in zip(cv_s["alpha"], cv_s["kappa"])]
    cvar_profit = cv_s.pivot(index="date", columns="config", values="profit").loc[cvar_days]
    base = profit.loc[cvar_days]
    n_cvar = len(cvar_days)
    k10 = int(np.floor(0.10 * n_cvar))
    d_total = base["D"].sum()
    cvar_pos = [all_dates.index(d) for d in cvar_days]
    add(f"{n_cvar} days, kappa in {list(kappas)}. Deterministic profit on these days: {d_total:,.2f}. "
        f"\"Worst 10%\" is the mean of the {k10} worst days.")
    cv_max = cv[(cv["strategy"] == "CVaRmax") & cv["date"].isin(cvar_days)]
    # Scenario profits of the D and EV schedules, for their in-sample CVaR
    schedule_profits = {name: np.array([data["scenarios"][p] @ (arrays[d][f"{name}_d"] - arrays[d][f"{name}_c"])
                                        for d, p in zip(cvar_days, cvar_pos)]) for name in ["D", "EV"]}
    s_expected = s_rn.loc[cvar_days, "in_sample_expected"]
    use, dm_cvar = [use_rows(rn[rn["strategy"] == name].set_index("date").loc[cvar_days], name, cvar_days)
                    for name in ["PF", "D", "EV", "S"]], []
    for alpha in ALPHAS:
        configs_alpha = [f"S a={alpha:.2f} k={kappa:.2f}" for kappa in kappas]
        cvar_rn = cv_max[cv_max["alpha"] == alpha].set_index("date").loc[cvar_days, "cvar_rn"]
        rows, solver = [], []
        series = {"D": base["D"], "EV": base["EV"], "S risk-neutral": base["S"],
                  **{c: cvar_profit[c] for c in configs_alpha}}
        in_sample = {"D": (np.mean([cvar(p, alpha) for p in schedule_profits["D"]]), schedule_profits["D"].mean()),
                     "EV": (np.mean([cvar(p, alpha) for p in schedule_profits["EV"]]), schedule_profits["EV"].mean()),
                     "S risk-neutral": (cvar_rn.mean(), s_expected.mean())}
        for c in configs_alpha:
            r = cv_s[cv_s["config"] == c].set_index("date").loc[cvar_days]
            in_sample[c] = (r["in_sample_cvar"].mean(), r["in_sample_expected"].mean())
            solver.append({"strategy": c, "time-limit share": r["time_limit_hit"].mean(),
                           "median gap": r["milp_gap"].median(), "largest gap": r["milp_gap"].max(),
                           "mean solve time (s)": r["milp_runtime"].mean(),
                           "days repaired": int(r["repair_needed"].sum()),
                           "deviation volume (MWh)": r["deviation_volume"].sum(),
                           "net imbalance result": r["imbalance_result"].sum(),
                           "price-dependent bids per day": r["price_dependent_bids"].mean(),
                           "fallback days": int(r["fallback"].sum()) if "fallback" in r else 0})
            use.append(use_rows(r, c, cvar_days))
            dm_cvar.append(dm_row(f"{c} vs D", cvar_profit[c] - base["D"]))
            dm_cvar.append(dm_row(f"{c} vs S risk-neutral", cvar_profit[c] - base["S"]))
        for name, p in series.items():
            p = p.to_numpy(dtype=float)
            rows.append({"strategy": name, "total realized profit": p.sum(), "ratio to D": p.sum() / d_total,
                         "ratio to S risk-neutral": p.sum() / base["S"].sum(), "mean daily profit": p.mean(),
                         f"realized CVaR at {alpha:.2f}": cvar(p, alpha),
                         f"mean of the {k10} worst days": worst_mean(p, k10), "worst day": p.min(),
                         "days with negative profit": int((p < 0).sum()),
                         f"mean in-sample CVaR at {alpha:.2f}": in_sample[name][0],
                         "mean in-sample expected profit": in_sample[name][1]})
        add(f"### alpha = {alpha:.2f}")
        add_table(f"cvar{tag}_a{alpha:.2f}", pd.DataFrame(rows), digits=4)
        mx = cv_max[cv_max["alpha"] == alpha].set_index("date").loc[cvar_days]
        solver.insert(0, {"strategy": "CVaR^max (reference, not cleared)", "time-limit share": mx["time_limit_hit"].mean(),
                          "median gap": mx["milp_gap"].median(), "largest gap": mx["milp_gap"].max(),
                          "mean solve time (s)": mx["milp_runtime"].mean(),
                          "fallback days": int(mx["fallback"].sum()) if "fallback" in mx else 0})
        add_table(f"cvar{tag}_solver_a{alpha:.2f}", pd.DataFrame(solver), digits=4)
        frontier[alpha] = {
            "in-sample": {"S": [in_sample["S risk-neutral"]] + [in_sample[c] for c in configs_alpha], "D": in_sample["D"]},
            "realized": {"S": [(cvar(series[c].to_numpy(dtype=float), alpha), series[c].mean())
                               for c in ["S risk-neutral"] + configs_alpha],
                         "D": (cvar(base["D"].to_numpy(dtype=float), alpha), base["D"].mean())}}
    add("### Battery use on these days")
    add_table(f"battery_use_cvar{tag}", pd.DataFrame(use), digits=4)
    add("### Diebold-Mariano on these days")
    add(f"{lag_note} Descriptive only (many tests).")
    add_table(f"dm_cvar{tag}", pd.DataFrame(dm_cvar), digits=4)
    used = cv[cv["date"].isin(cvar_days) & ((cv["strategy"] == "CVaRmax") | cv["kappa"].isin(kappas))]
    add(f"CVaR MILPs behind these tables: {len(used)}; at the time limit: {int(used['time_limit_hit'].sum())}; "
        f"solve time {used['milp_runtime'].sum() / 3600:.1f} h.")
    return frontier, base, cvar_profit, n_cvar, k10


# Stage 2 is reported on its own. Stage 3 is reported only if every day of the period has a CVaR day
# file, and then as its kappas on all days; never on a part of its days (preregistration, Amendment 2).
cvar_out = None
# The days the stages are counted against: the whole period, or with --saved-days-are-the-period (trial
# runs only) the days that have a risk-neutral day file.
period_dates = days if args.saved_days_are_the_period else all_dates
stage2_days = period_dates[::CVAR_DAY_STEP]
if cv is not None:
    have = set(cv["date"]) & set(days)
    saved2 = [d for d in stage2_days if d in have]
    if saved2:
        cvar_out = cvar_report(
            f"CVaR part, stage 2: every {CVAR_DAY_STEP}. day, all configurations"
            + ("" if len(saved2) == len(stage2_days) else f" (NOT COMPLETE: {len(saved2)} of {len(stage2_days)} days)"),
            saved2, KAPPAS, "", f"Lag k in this sequence is {CVAR_DAY_STEP}k calendar days.")
        frontier, base, cvar_profit, n_cvar, k10 = cvar_out
    if STAGE3_KAPPAS is not None:
        stage3_days = [d for d in period_dates if d not in set(stage2_days)]
        saved3 = [d for d in stage3_days if d in have]
        if len(saved2) == len(stage2_days) and len(saved3) == len(stage3_days):
            cvar_report(f"CVaR part, stages 2 and 3: all {len(period_dates)} days, kappa in {list(STAGE3_KAPPAS)}",
                        period_dates, STAGE3_KAPPAS, "_all_days", "Lag k in this sequence is k days.")
        else:
            section("CVaR part, stage 3")
            add(f"**Not run to completion, so not reported.** {len(saved3)} of {len(stage3_days)} stage 3 days are "
                f"saved (stopping rule: complete, or {STAGE3_DEADLINE}, whichever comes first).")

# ---------------------------------------------------------------- figures (style of 20_thesis_figures.py)

WIDTH, SMALL = 6.3, 8
BLACK, GREY, BLUE, DARK_RED = "black", "#555555", "#1f5aa6", "#8b0000"
ORANGES = ["#f4a261", "#e76f51", "#9c2f16", "#5c1a0b"]
plt.rcParams.update({"font.family": "serif", "mathtext.fontset": "cm", "font.size": 9, "axes.titlesize": 9,
                     "axes.labelsize": 9, "xtick.labelsize": 9, "ytick.labelsize": 9, "legend.fontsize": SMALL,
                     "axes.spines.top": False, "axes.spines.right": False, "axes.grid": True, "grid.alpha": 0.25,
                     "axes.axisbelow": True, "pdf.fonttype": 42})
money = matplotlib.ticker.StrMethodFormatter("{x:,.0f}")


def save(fig, name):
    fig.savefig(fig_dir / f"{name}.pdf", metadata={"CreationDate": None})
    fig.savefig(fig_dir / f"{name}.png", dpi=200)
    plt.close(fig)


# Offsets (right, up, in points) tried in this order for a point label; the far ones get a leader line
LABEL_CANDIDATES = [(4, 4), (-4, 4), (4, -4), (-4, -4), (6, 0), (-6, 0), (0, 6), (0, -6),
                    (12, 12), (-12, 12), (12, -12), (-12, -12), (16, 0), (-16, 0), (0, 16), (0, -16)]


def label_problem(ax, box, markers, segments, placed):
    """
    What is wrong with a label at box (display coordinates), or None: it leaves
    the panel, comes within one point of a marker, crosses the line or overlaps
    a label already placed.
    """
    pixels = ax.figure.dpi / 72                # pixels per point
    panel = ax.get_window_extent()
    if box.x0 < panel.x0 or box.x1 > panel.x1 or box.y0 < panel.y0 or box.y1 > panel.y1:
        return "leaves the panel"
    if any(box.padded(3.5 * pixels).contains(x, y) for x, y in markers):
        return "touches a marker"
    if any(s.intersects_bbox(box.padded(pixels), filled=False) for s in segments):
        return "crosses the line"
    if any(box.padded(pixels).overlaps(other) for other in placed):
        return "overlaps another label"
    return None


def place_labels(ax, points, path, labels, colours):
    """
    Write each label next to its point at the first offset of LABEL_CANDIDATES
    where it stays in the panel and clears the markers (radius 2.5 points), the
    line through path and the labels written before it. Call after tight_layout,
    since the check is done in display coordinates. Returns the labels for which
    no offset is free, as sentences.
    """
    renderer = ax.figure.canvas.get_renderer()
    markers = ax.transData.transform(points)
    segments = [LinePath(ax.transData.transform([a, b])) for a, b in zip(path[:-1], path[1:])]
    placed, problems = [], []
    for (x, y), label, colour in zip(points, labels, colours):
        for dx, dy in LABEL_CANDIDATES:
            far = max(abs(dx), abs(dy)) > 6
            text = ax.annotate(label, (x, y), xytext=(dx, dy), textcoords="offset points", fontsize=SMALL,
                               color=colour, ha="left" if dx > 0 else "right" if dx < 0 else "center",
                               va="bottom" if dy > 0 else "top" if dy < 0 else "center",
                               arrowprops={"arrowstyle": "-", "color": colour, "linewidth": 0.5, "shrinkA": 1,
                                           "shrinkB": 3} if far else None)
            text.update_positions(renderer)
            box = matplotlib.text.Text.get_window_extent(text, renderer)      # the text alone, not the leader line
            if label_problem(ax, box, markers, segments, placed) is None:
                break
            text.remove()
        else:
            text = ax.annotate(label, (x, y), xytext=LABEL_CANDIDATES[0], textcoords="offset points",
                               fontsize=SMALL, color=colour)
            box = matplotlib.text.Text.get_window_extent(text, renderer)
            problems.append(f"{ax.get_xlabel()!r}: label {label} has no free place")
        placed.append(box)
    return problems


section("Figures")

# Cumulative profit: PF, D, S in the upper panel and the cumulative S - D below
cumulative = {name: profit[name].to_numpy(dtype=float).cumsum() for name in ["PF", "D", "S"]}
fig, (top, bottom) = plt.subplots(2, 1, figsize=(WIDTH, 4.2), sharex=True, height_ratios=[3, 1])
for name, label, colour, width in [("PF", "Perfect foresight", BLACK, 1.2), ("S", "S", BLUE, 2.4), ("D", "D", GREY, 0.9)]:
    top.plot(dates, cumulative[name] / 1000, color=colour, linewidth=width, label=label)
bottom.plot(dates, cumulative["S"] - cumulative["D"], color=BLUE, linewidth=1.2)
bottom.axhline(0, color="black", linewidth=0.5, zorder=1)
winter = common.season_masks(dates)["Nov-Feb"]
for ax in (top, bottom):
    ax.yaxis.set_major_formatter(money)
    edges = np.flatnonzero(np.diff(np.concatenate([[0], winter.astype(int), [0]])))
    for a, b in zip(edges[::2], edges[1::2]):
        ax.axvspan(dates[a], dates[b - 1], color="grey", alpha=0.1, linewidth=0)
top.set_ylim(bottom=0)
top.set_ylabel("Cumulative realized profit\n(thousand DKK)")
top.legend(loc="upper left", frameon=False)
bottom.set_ylabel("Cumulative\nS − D (DKK)")
bottom.set_xlabel("Delivery date (Nov–Feb shaded)")
fig.autofmt_xdate(rotation=0, ha="center")
fig.align_ylabels()
fig.tight_layout(h_pad=0.6)
save(fig, "cumulative_profit")
rows = []
for name in ["PF", "D", "S"]:
    row = {"line": name}
    for season, mask in masks.items():
        row[f"earned, {season}"] = profit[name][mask].sum()
    rows.append(row)
row = {"line": "S - D"}
for season, mask in masks.items():
    row[f"earned, {season}"] = (profit["S"] - profit["D"])[mask].sum()
rows.append(row)
add("`figures/cumulative_profit`: cumulative realized profit, and cumulative S - D below.")
add_table("figure_cumulative", pd.DataFrame(rows))

if cvar_out is not None and n_cvar >= 3:
    # Box plot of realized daily profit on the CVaR days
    boxes = [("Perfect foresight", "Perfect\nforesight", BLACK, base["PF"]), ("D", "D", GREY, base["D"]),
             ("S risk-neutral", "S", BLUE, base["S"])]
    for alpha in ALPHAS:
        for kappa, colour in zip(KAPPAS, ORANGES[-len(KAPPAS):] if len(KAPPAS) <= 4 else ORANGES):
            boxes.append((f"CVaR, alpha = {alpha:.2f}, kappa = {kappa:g}", f"κ={kappa:g}", colour,
                          cvar_profit[f"S a={alpha:.2f} k={kappa:.2f}"]))
    stats, rows = [], []
    for name, _, _, values in boxes:
        p = values.to_numpy(dtype=float)
        q05, q25, q50, q75, q95 = np.percentile(p, [5, 25, 50, 75, 95])
        stats.append({"med": q50, "q1": q25, "q3": q75, "whislo": q05, "whishi": q95, "mean": p.mean(),
                      "worst": worst_mean(p, k10)})
        rows.append({"strategy": name, "N": len(p), "mean": p.mean(), "median": q50, "5th pct": q05, "25th pct": q25,
                     "75th pct": q75, "95th pct": q95, f"mean of the {k10} worst days": worst_mean(p, k10),
                     "worst day": p.min(), "days below 0": int((p < 0).sum())})
    positions = np.arange(len(boxes), dtype=float)
    fig, ax = plt.subplots(figsize=(WIDTH, 3.6))
    drawn = ax.bxp(stats, positions=positions, widths=0.6, showfliers=False, patch_artist=True,
                   boxprops={"linewidth": 0.6, "edgecolor": "black"}, whiskerprops={"linewidth": 0.8, "color": "black"},
                   capprops={"linewidth": 0.8, "color": "black"}, medianprops={"linewidth": 1.2})
    for patch, median, (_, _, colour, _) in zip(drawn["boxes"], drawn["medians"], boxes):
        patch.set_facecolor(colour)
        median.set_color("white" if colour in (BLACK, GREY, BLUE, ORANGES[2], ORANGES[3]) else "black")
    ax.plot(positions, [s["mean"] for s in stats], linestyle="none", marker="D", markersize=4.5,
            markerfacecolor="white", markeredgecolor="black", markeredgewidth=0.7, zorder=4)
    ax.plot(positions, [s["worst"] for s in stats], linestyle="none", marker="x", markersize=4.5, color=DARK_RED,
            markeredgewidth=1.2, zorder=4)
    ax.axhline(0, color="black", linewidth=0.5, zorder=1)
    ax.grid(axis="x", visible=False)
    under = ax.get_xaxis_transform()
    for i, alpha in enumerate(ALPHAS):
        group = positions[3 + i * len(KAPPAS):][:len(KAPPAS)]
        ax.axvline(group[0] - 0.5, ymax=0.84, color="black", linewidth=0.5, alpha=0.5)
        ax.plot([group[0] - 0.3, group[-1] + 0.3], [-0.105, -0.105], color="black", linewidth=0.6, transform=under,
                clip_on=False)
        ax.text(group.mean(), -0.125, f"CVaR, α = {alpha:.2f}", transform=under, ha="center", va="top")
    ax.set_xticks(positions, [label for _, label, _, _ in boxes])
    ax.tick_params(axis="x", length=0, labelsize=SMALL)
    ax.set_ylim(top=1.2 * max(s["whishi"] for s in stats))
    ax.set_xlim(positions[0] - 0.6, positions[-1] + 0.6)
    ax.set_ylabel("Realized daily profit (DKK)")
    ax.yaxis.set_major_formatter(money)
    ax.legend(handles=[
        Line2D([], [], linestyle="none", marker="D", markersize=4.5, markerfacecolor="white", markeredgecolor="black",
               markeredgewidth=0.7, label="Mean"),
        Line2D([], [], linestyle="none", marker="x", markersize=4.5, color=DARK_RED, markeredgewidth=1.2,
               label=f"Mean of the {k10} worst days (worst 10%)")],
        loc="upper right", frameon=False, fontsize=SMALL, handletextpad=0.3, borderaxespad=0.1)
    fig.tight_layout()
    save(fig, "daily_profit_by_strategy")
    add(f"`figures/daily_profit_by_strategy`: realized daily profit on the {n_cvar} CVaR days. Box from the 25th to "
        "the 75th percentile, line at the median, whiskers at the 5th and 95th percentile, no outlier dots.")
    add_table("figure_daily_profit", pd.DataFrame(rows))

    # Risk-return frontier: in-sample on top, realized below, one column per alpha
    fig, axes = plt.subplots(2, len(ALPHAS), figsize=(WIDTH, 5.2), sharey="row", squeeze=False)
    rows = []
    labels = ["κ=0"] + [f"κ={kappa:g}" for kappa in KAPPAS] + ["D"]
    colours = [BLUE] * (1 + len(KAPPAS)) + [GREY]
    # Horizontal margin per panel, as a share of the data range. The realized alpha = 0.20 panel has three
    # points close together at its right edge, and the labels of kappa = 0.25 and 0.5 need the room to the right.
    X_MARGIN = {("realized", 0.20): 0.35}
    labelled = []
    for column, alpha in enumerate(ALPHAS):
        for row_index, kind in enumerate(["in-sample", "realized"]):
            ax = axes[row_index, column]
            points = frontier[alpha][kind]
            xs, ys = zip(*points["S"])
            ax.plot(xs, ys, color=BLUE, linewidth=1.0, marker="o", markersize=5)
            ax.plot(*points["D"], linestyle="none", marker="s", markersize=5, color=GREY)
            ax.margins(x=X_MARGIN.get((kind, alpha), 0.22), y=0.18)      # room for the labels around the outer points
            ax.xaxis.set_major_formatter(money)
            ax.yaxis.set_major_formatter(money)
            what = "mean CVaR within a day" if kind == "in-sample" else f"CVaR over the {n_cvar} days"
            ax.set_xlabel(f"{kind.capitalize()}: {what},\nα = {alpha:.2f} (DKK)")
            if column == 0:
                # Two lines: on one line the label is taller than the panel and is cut off
                ax.set_ylabel("Mean in-sample expected\nprofit (DKK)" if kind == "in-sample"
                              else "Mean realized daily\nprofit (DKK)")
            labelled.append((ax, list(points["S"]) + [points["D"]], list(points["S"])))
            for (x, y), label in zip(list(points["S"]) + [points["D"]], [f"S, kappa = {k:g}" for k in [0] + list(KAPPAS)] + ["D"]):
                rows.append({"alpha": alpha, "row": kind, "point": label, "CVaR": x, "mean profit": y})
    fig.align_ylabels()
    fig.tight_layout()
    fig.canvas.draw()
    problems = [p for ax, all_points, path in labelled for p in place_labels(ax, all_points, path, labels, colours)]
    save(fig, "risk_return_frontier")          # saved first, so a failing check can be looked at in the PNG
    assert not problems, "\n".join(problems)
    add("`figures/risk_return_frontier`: mean daily profit against CVaR, in-sample (mean over days of the CVaR over "
        "the day's scenario profits) and realized (Rockafellar-Uryasev CVaR over the days).")
    add_table("figure_frontier", pd.DataFrame(rows))

path = out / "results.md"
path.write_text("\n".join(text), encoding="utf-8")
common.write_stamp(path)
print("\n".join(text))
print(f"\nwrote {path}")
_ = clear   # battery_models.clear defines the acceptance rule used for the scenario shares above
