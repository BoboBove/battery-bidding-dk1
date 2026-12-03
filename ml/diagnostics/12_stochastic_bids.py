"""
Diagnostic 12: what the risk-neutral stochastic bids look like (report Part 2),
plus the big-M values that the MILP was built with (report Part 3a).

Reads the saved day files in ml/output/optimization_days/ and
ml/output/scenarios_test.npz. Nothing is solved again. The acceptance of
every bid in every scenario is recomputed with the clearing rule of
battery_models.clear: a purchase clears when price <= bid price, a sale when
price >= bid price.

Output: ml/output/diagnostics/part2_*.csv, part3_big_m.csv, parts/part2.md and parts/part3a.md
"""

import numpy as np
import pandas as pd

from diag_common import DIAG_DIR, SEASONS, TOL, load_scenarios, md_table, read_part, season_masks, write_part
# diag_common puts ml/ on the import path, so config is imported after it
from config import DELTA, OPT_DAYS_DIR

dates, actual, forecast, scenarios = load_scenarios()
date_strings = [d.strftime("%Y-%m-%d") for d in dates]
n_days, n_scen, n_hours = scenarios.shape
masks = season_masks(dates)

rn = read_part("rn")
profit = rn.pivot(index="date", columns="strategy", values="profit").loc[date_strings]
s_rows = rn[rn["strategy"] == "S"].set_index("date").loc[date_strings]

# Per day and hour: classify the purchase bid and the sale bid, and compare the bids with x^EV
classes = []          # one row per day, hour and side
day_rows = []         # one row per day
net_position = {"D": np.zeros((n_days, n_hours)), "EV": np.zeros((n_days, n_hours)),
                "S": np.zeros((n_days, n_hours))}
for i, date in enumerate(date_strings):
    with np.load(OPT_DAYS_DIR / f"{date}_rn_arrays.npz") as f:
        a = {k: f[k] for k in f.files}
    scen = scenarios[i]
    accepted = {"buy": scen <= a["S_RN_pb"][None, :], "sell": scen >= a["S_RN_ps"][None, :]}
    quantity = {"buy": a["S_RN_qb"], "sell": a["S_RN_qs"]}
    cleared = {"buy": a["S_RN_c_hat"], "sell": a["S_RN_d_hat"]}
    dependent_hours = np.zeros(n_hours, dtype=bool)
    for side in ["buy", "sell"]:
        n_accepted = accepted[side].sum(axis=0)
        for t in range(n_hours):
            if quantity[side][t] <= TOL:
                kind = "no bid (never cleared)"
            elif n_accepted[t] == n_scen:
                kind = "always cleared"
            elif n_accepted[t] == 0:
                kind = "never cleared, with quantity"
            else:
                kind = "price-dependent"
                dependent_hours[t] = True
            classes.append({"date": date, "hour": t, "side": side, "kind": kind,
                            "quantity": quantity[side][t], "share_accepted": n_accepted[t] / n_scen,
                            "cleared_on_actual": cleared[side][t] > TOL})
    # The saved flags from battery_models.canonical_bids must agree with the recomputation
    saved = a["S_RN_price_dependent_b"] | a["S_RN_price_dependent_s"]
    assert (saved == dependent_hours).all(), f"price-dependent flags differ on {date}"

    same_bids = (not dependent_hours.any()
                 and np.allclose(a["S_RN_qb"], a["EV_c"], atol=TOL) and np.allclose(a["S_RN_qs"], a["EV_d"], atol=TOL))
    same_cleared = np.allclose(a["S_RN_c_hat"], a["EV_c"], atol=TOL) and np.allclose(a["S_RN_d_hat"], a["EV_d"], atol=TOL)
    same_net = np.allclose(a["S_RN_d_hat"] - a["S_RN_c_hat"], a["EV_d"] - a["EV_c"], atol=TOL)
    day_rows.append({"date": date, "price_dependent_hours": int(dependent_hours.sum()),
                     "same_bids_as_EV": same_bids, "same_cleared_as_EV": same_cleared,
                     "same_net_position_as_EV": same_net,
                     "EV_equals_D_schedule": bool(np.allclose(a["EV_d"] - a["EV_c"], a["D_d"] - a["D_c"], atol=TOL))})
    net_position["D"][i] = a["D_d"] - a["D_c"]
    net_position["EV"][i] = a["EV_d"] - a["EV_c"]
    net_position["S"][i] = a["S_RN_d"] - a["S_RN_c"]

classes = pd.DataFrame(classes)
days = pd.DataFrame(day_rows).set_index("date")
days["profit_S"], days["profit_EV"], days["profit_D"] = profit["S"], profit["EV"], profit["D"]
days["S_minus_EV"] = days["profit_S"] - days["profit_EV"]
days["same_profit"] = days["S_minus_EV"].abs() < TOL
for col in ["repair_needed", "imbalance_result", "deviation_volume", "milp_status", "milp_gap", "vss"]:
    days[col] = s_rows[col]
days.to_csv(DIAG_DIR / "part2_days.csv")
classes.to_csv(DIAG_DIR / "part2_bid_classes.csv", index=False)

# Part 2a
class_counts = classes.pivot_table(index="kind", columns="side", values="hour", aggfunc="count", fill_value=0)
class_counts["both sides"] = class_counts.sum(axis=1)
dependent = classes[classes["kind"] == "price-dependent"]
dependent_day_hours = dependent.groupby(["date", "hour"]).ngroups
days_with_dependent = int((days["price_dependent_hours"] > 0).sum())
by_season = pd.DataFrame({
    season: {"days": int(masks[season].sum()),
             "days with a price-dependent bid": int((days["price_dependent_hours"].to_numpy()[masks[season]] > 0).sum()),
             "price-dependent day-hours": int(days["price_dependent_hours"].to_numpy()[masks[season]].sum())}
    for season in SEASONS}).T
by_season.index.name = "season"
dependent_stats = dependent.groupby("side").agg(
    bids=("hour", "size"), mean_quantity=("quantity", "mean"),
    median_share_of_scenarios_accepting=("share_accepted", "median"),
    cleared_on_actual_price=("cleared_on_actual", "sum"))

# Part 2b, the days where S and EV earn the same
same = days[days["same_profit"]]
categories = pd.Series({
    "bids identical to x^EV (quantity-only, same quantities every hour)":
        int(same["same_bids_as_EV"].sum()),
    "quantity-only bids, but other quantities than x^EV":
        int(((same["price_dependent_hours"] == 0) & ~same["same_bids_as_EV"]).sum()),
    "has price-dependent bids, cleared position on the actual day equals x^EV":
        int(((same["price_dependent_hours"] > 0) & same["same_cleared_as_EV"]).sum()),
    "has price-dependent bids, cleared position differs from x^EV, profit still equal":
        int(((same["price_dependent_hours"] > 0) & ~same["same_cleared_as_EV"]).sum()),
}, name="days")
categories.index.name = f"the {len(same)} days with equal profit"
same_with_dependent = same[same["price_dependent_hours"] > 0]
quantity_other = same[(same["price_dependent_hours"] == 0) & ~same["same_bids_as_EV"]]

# Part 2c, the days where they differ
differ = days[~days["same_profit"]].copy()
differ["dependent_cleared_on_actual"] = (dependent[dependent["cleared_on_actual"]]
                                         .groupby("date").size().reindex(differ.index).fillna(0).astype(int))
table_2c = differ[["profit_S", "profit_EV", "S_minus_EV", "price_dependent_hours", "dependent_cleared_on_actual",
                   "repair_needed", "imbalance_result", "milp_status", "milp_gap"]].rename(columns={
                       "profit_S": "profit S", "profit_EV": "profit EV", "S_minus_EV": "S - EV",
                       "price_dependent_hours": "price-dependent bids",
                       "dependent_cleared_on_actual": "of which cleared on actual price",
                       "repair_needed": "repair S", "imbalance_result": "imbalance S",
                       "milp_status": "MILP status", "milp_gap": "MILP gap"})
table_2c["MILP gap"] = (table_2c["MILP gap"] * 100).round(2).astype(str) + "%"

# Part 2d, repair and imbalance per strategy. Only stochastic bids can need
# repair; PF, D and EV are feasible schedules bid quantity-only.
repair_rows = [{"strategy": "S risk-neutral", "days": n_days,
                "days repaired": int(s_rows["repair_needed"].sum()),
                "deviation volume MWh": s_rows["deviation_volume"].sum(),
                "imbalance result DKK": s_rows["imbalance_result"].sum()}]
cvar = read_part("cvar")
cvar_s = cvar[cvar["strategy"] == "S"]
for (alpha, kappa), g in cvar_s.groupby(["alpha", "kappa"]):
    repaired = g[g["repair_needed"].astype(bool)]
    repair_rows.append({"strategy": f"S CVaR a={alpha:.2f} k={kappa:.2f}", "days": len(g),
                        "days repaired": len(repaired),
                        "deviation volume MWh": g["deviation_volume"].sum(),
                        "imbalance result DKK": g["imbalance_result"].sum(),
                        "repaired dates": ", ".join(repaired["date"])})
table_2d = pd.DataFrame(repair_rows).set_index("strategy").fillna({"repaired dates": ""})

# Extra: where the EV schedule loses against the deterministic schedule.
# The profit difference is sum over hours of actual price times the
# difference in net sales, so it splits exactly by hour.
net_diff = net_position["EV"] - net_position["D"]
hourly_gain = actual * net_diff
by_hour = pd.DataFrame({
    "mean net sale D (MW)": net_position["D"].mean(axis=0),
    "mean net sale EV (MW)": net_position["EV"].mean(axis=0),
    "EV - D profit, all (DKK)": hourly_gain.sum(axis=0),
    "EV - D profit, Nov-Feb": hourly_gain[masks["Nov-Feb"]].sum(axis=0),
    "EV - D profit, Mar-Oct": hourly_gain[masks["Mar-Oct"]].sum(axis=0),
}, index=pd.Index(range(n_hours), name="hour"))
by_hour.to_csv(DIAG_DIR / "part2_ev_vs_d_by_hour.csv")
ev_minus_d = (profit["EV"] - profit["D"]).to_numpy()
ev_same_schedule = days["EV_equals_D_schedule"].to_numpy()
season_profit = pd.DataFrame({
    season: {"days": int(m.sum()),
             "profit D": profit["D"].to_numpy()[m].sum(), "profit EV": profit["EV"].to_numpy()[m].sum(),
             "profit S": profit["S"].to_numpy()[m].sum(), "EV - D": ev_minus_d[m].sum(),
             "EV / D": profit["EV"].to_numpy()[m].sum() / profit["D"].to_numpy()[m].sum(),
             "days EV schedule = D schedule": int(ev_same_schedule[m].sum()),
             "days EV > D": int((ev_minus_d[m] > TOL).sum()), "days EV < D": int((ev_minus_d[m] < -TOL).sum())}
    for season, m in masks.items()}).T
season_profit.index.name = "season"
for col in ["days", "days EV schedule = D schedule", "days EV > D", "days EV < D"]:
    season_profit[col] = season_profit[col].astype(int)
# How concentrated the loss is: the share that comes from the worst days for EV
ordered_loss = np.sort(ev_minus_d)
worst10, worst30 = ordered_loss[:10].sum(), ordered_loss[:30].sum()
cycles = rn.pivot(index="date", columns="strategy", values="full_cycles").loc[date_strings]
season_profit["full cycles per day D"] = [cycles["D"].to_numpy()[m].mean() for m in masks.values()]
season_profit["full cycles per day EV"] = [cycles["EV"].to_numpy()[m].mean() for m in masks.values()]
worst_days = pd.DataFrame({"profit D": profit["D"], "profit EV": profit["EV"], "EV - D": profit["EV"] - profit["D"],
                           "full cycles D": cycles["D"], "full cycles EV": cycles["EV"]}).nsmallest(10, "EV - D")
# Of the 13 differing days, those where the difference is only rounding in the solver's quantities
tiny = int((differ["S_minus_EV"].abs() < 0.01).sum())

text2 = f"""
## Part 2: what the risk-neutral stochastic bids look like

Each hour has one purchase bid and one sale bid. Acceptance is recomputed for all {n_scen} scenarios
with the clearing rule in `battery_models.clear`, and matches the price-dependent flags saved by the
run on every day. A bid that no scenario accepts is set to quantity 0 by `canonical_bids`, so
"never cleared" and "no bid" are the same thing in the saved files.

### 2a classification ({n_days} days x 24 hours x 2 sides = {len(classes):,} bids)

{md_table(class_counts)}

- Price-dependent bids: **{len(dependent)}**, in **{dependent_day_hours} of {n_days * n_hours:,} day-hours**
  ({dependent_day_hours / (n_days * n_hours):.1%}).
- Days with at least one price-dependent bid: **{days_with_dependent} of {n_days}**
  ({n_days - days_with_dependent} days are purely quantity-only).

{md_table(by_season)}

The price-dependent bids themselves:

{md_table(dependent_stats)}

### 2b the {len(same)} days where S and EV earn exactly the same

{md_table(categories.to_frame())}

So on {int(same["same_bids_as_EV"].sum())} days the submitted bids are literally x^EV, and on
{len(same_with_dependent)} days the stochastic strategy did submit price-dependent bids
({int(same_with_dependent["price_dependent_hours"].sum())} of them) but on the actual prices they cleared
into exactly the EV position. In-sample VSS on these {len(same_with_dependent)} days sums to
{same_with_dependent["vss"].sum():,.0f} DKK, against {days["vss"].sum():,.0f} DKK over all days.

### 2c the {len(differ)} days where they differ

Repair and imbalance settlement exist only for the stochastic bids. EV (like D and PF) is a feasible
schedule bid quantity-only, always clears in full, and is never repaired, so that column is "not
applicable" for EV rather than "no".

{md_table(table_2c)}

Sum of S - EV over these days: {differ["S_minus_EV"].sum():,.1f} DKK. On {tiny} of the {len(differ)} days the
difference is below 0.01 DKK, which is rounding in the solver's quantities and not a different bid.

### 2d imbalance and repair per strategy

PF, D and EV: 0 days, 0 DKK by construction (see 2c). The CVaR rows cover the 121 CVaR days only.

{md_table(table_2d)}

### Extra: where the EV schedule loses against the deterministic schedule

Not asked for, but it answers the first question directly. EV and D solve the same LP
(`solve_dispatch`) on two price vectors, the scenario mean and the point forecast, so the profit
difference is `sum_t actual_t * (net sale EV_t - net sale D_t)` and splits exactly by hour.

{md_table(season_profit)}

The 10 worst days for EV account for {worst10:,.0f} DKK and the 30 worst for {worst30:,.0f} DKK of the
total {ev_minus_d.sum():,.0f} DKK. The 10 worst days:

{md_table(worst_days)}

By hour. Net sale is `d - c` in MW, so negative means buying. The DKK columns are cash-flow
differences: an hour where EV buys more is negative even if that purchase pays off later, so
only the column totals are a profit difference.

{md_table(by_hour)}
"""
write_part("part2.md", text2)

# Part 3a: the big-M values the MILPs were built with, M_t = lambda_max_t - lambda_min_t + DELTA
big_m = scenarios.max(axis=1) - scenarios.min(axis=1) + DELTA
q = [0, 0.25, 0.5, 0.75, 0.95, 1]
m_table = pd.DataFrame({season: np.quantile(big_m[m], q) for season, m in masks.items()},
                       index=["min", "25%", "median", "75%", "95%", "max"]).T
m_table.insert(0, "mean", [big_m[m].mean() for m in masks.values()])
m_table.index.name = "season"
tl = s_rows["time_limit_hit"].to_numpy().astype(bool)
price_level = np.abs(scenarios).mean(axis=(1, 2))
m_vs_solve = pd.DataFrame({
    "days": [int((~tl).sum()), int(tl.sum())],
    "mean big-M": [big_m[~tl].mean(), big_m[tl].mean()],
    "mean abs scenario price": [price_level[~tl].mean(), price_level[tl].mean()],
    "mean RP (objective)": [s_rows["rp"].to_numpy()[~tl].mean(), s_rows["rp"].to_numpy()[tl].mean()],
    "mean distinct scenarios": [np.mean([len(np.unique(scenarios[i], axis=0)) for i in np.where(~tl)[0]]),
                                np.mean([len(np.unique(scenarios[i], axis=0)) for i in np.where(tl)[0]])],
}, index=pd.Index(["optimal", "time limit"], name="risk-neutral MILP"))
pd.DataFrame(big_m, index=date_strings).to_csv(DIAG_DIR / "part3_big_m.csv")
sizes = s_rows[["milp_vars", "milp_binaries", "milp_constraints"]].agg(["min", "max"])

text3 = f"""
### 3a big-M on the acceptance binaries

Derived from the scenario price range, per day and hour, in `battery_models.solve_bidding`:

```
lam_min, lam_max = scen.min(axis=0), scen.max(axis=0)
M = lam_max - lam_min + DELTA        # DELTA = {DELTA} DKK/MWh, from config.py
```

The same `M[t]` is used in all four acceptance constraints of hour t (purchase and sale, both
directions). The bid prices are bounded to `[lam_min - DELTA, lam_max + DELTA]`, which is what makes
this M valid. The quantity linearization `y = u * q` uses `P_BAR = 1.0` MW as its big-M (fixed).

Actual values over the {n_days} test days x 24 hours (DKK/MWh):

{md_table(m_table, digits=0)}

The values are dominated by the library's extreme days: one drawn outlier residual sets the range
for that hour. The risk-neutral days by solver outcome:

{md_table(m_vs_solve, digits=1)}

Model size per day: {int(sizes.loc["min", "milp_vars"]):,} variables, of which
{int(sizes.loc["min", "milp_binaries"]):,} binaries, and {int(sizes.loc["min", "milp_constraints"]):,}-{int(sizes.loc["max", "milp_constraints"]):,}
constraints (the count varies with the number of tied scenario prices).
"""
write_part("part3a.md", text3)

print(class_counts.to_string(), "\n")
print("dependent day-hours", dependent_day_hours, "days with dependent", days_with_dependent)
print(by_season.to_string(), "\n")
print(dependent_stats.to_string(), "\n")
print(categories.to_string(), "\n")
print("quantity-only but other quantities:", list(quantity_other.index))
print("same net position among equal-profit days:", int(same["same_net_position_as_EV"].sum()))
print(table_2c.to_string(), "\n")
print(table_2d.to_string(), "\n")
print(season_profit.to_string(), "\n")
print("worst10", worst10, "worst30", worst30, "total", ev_minus_d.sum())
print(by_hour.round(2).to_string(), "\n")
print(worst_days.round(1).to_string(), "\n")
print(season_profit[["full cycles per day D", "full cycles per day EV"]].round(3).to_string())
print(m_table.round(0).to_string(), "\n")
print(m_vs_solve.round(1).to_string())
print(sizes.to_string())
