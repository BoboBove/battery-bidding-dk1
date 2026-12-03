"""
Diagnostic 18: checks for the thesis text (Part A), numbers the results
section uses (Part B) and forecast and scenario scores on the test period
(Part C).

Reads the saved inputs, the day files of the original run
(ml/output/optimization_days/), the day files of the recentred run
(ml/output/diagnostics/optimization_days_demeaned/) and the earlier diagnostic
outputs. Nothing is solved and no existing file is changed. battery_models.py
is not imported, because importing it opens a Gurobi environment; the two
small formulas needed from it (cvar and the recentring of run_tools) are
repeated here and checked against the saved columns.

Usage (from the folder that contains ml/):
  python ml/diagnostics/18_thesis_checks.py

Output: ml/output/diagnostics/thesis_checks.md
        ml/output/diagnostics/risk_return_frontier.pdf and .png
"""

import re

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from scipy import stats

from diag_common import DIAG_DIR, TOL, load_scenarios, read_part, season_masks
from run_tools import read_days, recentre
# diag_common puts ml/ on the import path, so config is imported after it
from config import (ALPHAS, CVAR_DAY_STEP, DELTA, E_BAR, E_INIT, EPSILON, ETA_C, ETA_D, IMBALANCE_PATH, KAPPAS,
                    OPT_DAYS_DIR, OUT_DIR, P_BAR)

DEMEANED_DIR = DIAG_DIR / "optimization_days_demeaned"
SEASONS = ["all", "Nov-Feb", "Mar-Oct"]
LAGS = [0, 5, 7]        # truncation lags of the uniform-window long-run variance
ACF_LAGS = range(1, 8)


# ---------------------------------------------------------------- helpers

def dkk(x):
    return "n/a" if x is None or (isinstance(x, float) and np.isnan(x)) else f"{x:,.2f}"


def r4(x):
    return "n/a" if x is None or (isinstance(x, float) and np.isnan(x)) else f"{x:.4f}"


def table(header, rows):
    """A markdown table from a header and rows of already formatted cells."""
    lines = ["| " + " | ".join(header) + " |", "|" + "|".join("---" for _ in header) + "|"]
    lines += ["| " + " | ".join(str(c) for c in row) + " |" for row in rows]
    return "\n".join(lines)


def cvar(profits, alpha):
    """battery_models.cvar: the Rockafellar-Uryasev value, exact for equally likely outcomes."""
    r = np.asarray(profits, dtype=float)
    return max(z - np.mean(np.maximum(z - r, 0.0)) / alpha for z in r)


def worst_mean(profits, k):
    """Mean of the k lowest values."""
    return float(np.sort(np.asarray(profits, dtype=float))[:k].mean())


def load_arrays(path):
    with np.load(path) as f:
        return {k: f[k] for k in f.files}


def autocovariances(diff, max_lag):
    """Sample autocovariances gamma_hat(0..max_lag): demeaned with the sample mean, divided by N."""
    centred = diff - diff.mean()
    n = len(diff)
    return np.array([centred @ centred / n] + [centred[k:] @ centred[:-k] / n for k in range(1, max_lag + 1)])


def dm_uniform(diff, lag):
    """
    Diebold and Mariano (1995): DM = mean / sqrt(V / N) with
    V = sum_{tau=-L..L} gamma_hat(tau) = gamma_0 + 2 * sum_{k=1..L} gamma_k
    (uniform window, every lag weight 1). Returns (DM, two-sided p, V).
    DM and p are nan when V <= 0.
    """
    gamma = autocovariances(diff, lag)
    long_run = gamma[0] + 2 * gamma[1:].sum()
    if long_run <= 0:
        return np.nan, np.nan, long_run
    dm = diff.mean() / np.sqrt(long_run / len(diff))
    return dm, 2 * (1 - stats.norm.cdf(abs(dm))), long_run


def step10_dm(diff):
    """10_summarize.diebold_mariano on the daily differences (sample standard deviation with N - 1)."""
    return diff.mean() / diff.std(ddof=1) * np.sqrt(len(diff))


def dm_rows(name, diff):
    """The Part B 7 items for one comparison: a summary row and an autocorrelation row."""
    diff = np.asarray(diff, dtype=float)
    gamma = autocovariances(diff, max(ACF_LAGS))
    acf = gamma[1:] / gamma[0]
    row, flags = [name, len(diff), dkk(diff.mean())], []
    for lag in LAGS:
        dm, p, long_run = dm_uniform(diff, lag)
        row += [r4(dm), r4(p)]
        if long_run <= 0:
            flags.append(f"L={lag}: variance {long_run:,.2f} <= 0")
    row.append("; ".join(flags) if flags else "no")
    return row, [name] + [r4(a) for a in acf]


# ---------------------------------------------------------------- data

dates, actual, forecast, scenarios = load_scenarios()
date_strings = [d.strftime("%Y-%m-%d") for d in dates]
n_days, n_scen, n_hours = scenarios.shape
masks = season_masks(dates)
scenarios_recentred = recentre(scenarios, forecast)

rn = read_part("rn")
cv = read_part("cvar")
rd = read_days(DEMEANED_DIR)
assert sorted(rn["date"].unique()) == date_strings and sorted(rd["date"].unique()) == date_strings

profit = rn.pivot(index="date", columns="strategy", values="profit").loc[date_strings]
profit_rec = rd.pivot(index="date", columns="strategy", values="profit").loc[date_strings]
s_orig = rn[rn["strategy"] == "S"].set_index("date").loc[date_strings]
s_rec = rd[rd["strategy"] == "S"].set_index("date").loc[date_strings]
assert np.allclose(profit["D"], profit_rec["D"], atol=1e-6) and np.allclose(profit["PF"], profit_rec["PF"], atol=1e-6)

cv_s = cv[cv["strategy"] == "S"].copy()
cv_s["config"] = [f"S a={a:.2f} k={k:.2f}" for a, k in zip(cv_s["alpha"], cv_s["kappa"])]
cv_max = cv[cv["strategy"] == "CVaRmax"]
cvar_dates = sorted(cv_s["date"].unique())
cvar_profit = cv_s.pivot(index="date", columns="config", values="profit").loc[cvar_dates]
on_cvar_days = np.array([d in set(cvar_dates) for d in date_strings])
masks_cvar = {season: m[on_cvar_days] for season, m in masks.items()}
n_cvar = len(cvar_dates)
configs = {alpha: [f"S a={alpha:.2f} k={kappa:.2f}" for kappa in KAPPAS] for alpha in ALPHAS}

arrays = {d: load_arrays(OPT_DAYS_DIR / f"{d}_rn_arrays.npz") for d in date_strings}
arrays_rec = {d: load_arrays(DEMEANED_DIR / f"{d}_rn_arrays.npz") for d in date_strings}
arrays_cvar = {d: load_arrays(OPT_DAYS_DIR / f"{d}_cvar_arrays.npz") for d in cvar_dates}

out = []   # the markdown file, piece by piece


# ---------------------------------------------------------------- Part A: data checks behind the answers

# A1: which days are missing, and two indirect checks of the hour positions
all_days = pd.date_range(dates[0], dates[-1])
missing_days = [d.strftime("%Y-%m-%d") for d in all_days.difference(dates)]
summer = np.isin(dates.month, [5, 6, 7, 8])
winter = masks["Nov-Feb"]
low_summer = int(actual[summer].mean(axis=0).argmin())
low_winter = 9 + int(actual[winter].mean(axis=0)[9:17].argmin())      # the midday dip between the two peaks
imbalance_long = pd.read_parquet(IMBALANCE_PATH).sort_values(["date", "hour"]).reset_index(drop=True)
imbalance = imbalance_long.pivot(index="date", columns="hour", values="imbalance_price").to_numpy()
shift_corr = {}
for shift in [-2, -1, 0, 1, 2]:
    a = actual[:, max(0, shift):n_hours + min(0, shift)]
    b = imbalance[:, max(0, -shift):n_hours + min(0, -shift)]
    shift_corr[shift] = np.corrcoef(a.ravel(), b.ravel())[0, 1]

# A2: every saved schedule obeys the battery limits and ends at e_init or above
lowest_end, soc_low, soc_high, power_high = np.inf, np.inf, -np.inf, -np.inf
schedules = [(arrays[d], k) for d in date_strings for k in ["PF", "D", "EV", "S_RN"]]
schedules += [(arrays_rec[d], "S_RN") for d in date_strings]
schedules += [(arrays_cvar[d], c.replace("S a=", "S_a").replace(" k=", "_k")) for d in cvar_dates
              for alpha in ALPHAS for c in configs[alpha]]
for a, key in schedules:
    e = E_INIT + np.cumsum(ETA_C * a[f"{key}_c"] - a[f"{key}_d"] / ETA_D)
    assert np.allclose(e, a[f"{key}_e"], atol=1e-9)
    lowest_end, soc_low, soc_high = min(lowest_end, e[-1]), min(soc_low, e.min()), max(soc_high, e.max())
    power_high = max(power_high, a[f"{key}_c"].max(), a[f"{key}_d"].max())

# A4: what the submitted bids look like in the saved files (original run)
always_b = always_s = never_b = never_s = finite_b = finite_s = finite_q_b = finite_q_s = never_with_q = 0
midpoint_ok = True
for i, d in enumerate(date_strings):
    a, scen = arrays[d], scenarios[i]
    qb, qs, pb, ps = a["S_RN_qb"], a["S_RN_qs"], a["S_RN_pb"], a["S_RN_ps"]
    always_b += int(((qb > TOL) & np.isposinf(pb)).sum()); always_s += int(((qs > TOL) & np.isneginf(ps)).sum())
    never_b += int(np.isneginf(pb).sum()); never_s += int(np.isposinf(ps).sum())
    never_with_q += int(((qb != 0) & np.isneginf(pb)).sum() + ((qs != 0) & np.isposinf(ps)).sum())
    finite_q_b += int(((qb > TOL) & np.isfinite(pb)).sum()); finite_q_s += int(((qs > TOL) & np.isfinite(ps)).sum())
    for t in np.where(np.isfinite(pb))[0]:
        finite_b += 1
        acc = scen[:, t] <= pb[t]
        midpoint_ok &= bool(np.isclose(pb[t], (scen[acc, t].max() + scen[~acc, t].min()) / 2, atol=1e-9))
    for t in np.where(np.isfinite(ps))[0]:
        finite_s += 1
        acc = scen[:, t] >= ps[t]
        midpoint_ok &= bool(np.isclose(ps[t], (scen[acc, t].min() + scen[~acc, t].max()) / 2, atol=1e-9))

# A6: where the imbalance price file changes character. Before the change the
# values carry single-precision noise around a 2-decimal number; after it they
# are exact 2-decimal numbers or averages of four of them.
values = imbalance_long["imbalance_price"].to_numpy()
residue = np.abs(values - np.round(values, 2))
noisy = (residue > 1e-9) & (residue < 1e-4)
last_noisy = imbalance_long.iloc[np.where(noisy)[0][-1]]
first_clean = imbalance_long.iloc[np.where(noisy)[0][-1] + 1]
noisy_share_before = noisy[:np.where(noisy)[0][-1] + 1].mean()
switch_rows = imbalance_long[(imbalance_long["date"] == "2025-03-04") & imbalance_long["hour"].between(8, 13)]

# A7: theta in the saved rows, and the CVaR day sample
ref = cv_max.set_index(["date", "alpha"])
theta_formula = np.array([ref.loc[(d, a), "cvar_rn"] + k * (ref.loc[(d, a), "cvar_max"] - ref.loc[(d, a), "cvar_rn"])
                          for d, a, k in zip(cv_s["date"], cv_s["alpha"], cv_s["kappa"])])
theta_diff = np.abs(theta_formula - cv_s["theta"].to_numpy()).max()
cvar_positions = [date_strings.index(d) for d in cvar_dates]
assert cvar_positions == list(range(0, n_days, CVAR_DAY_STEP))
calendar_gaps = np.diff(pd.to_datetime(cvar_dates)).astype("timedelta64[D]").astype(int)
long_gaps = [f"{cvar_dates[i]} to {cvar_dates[i + 1]}" for i in np.where(calendar_gaps != 3)[0]]

# A8 and A9: the saved columns against the saved hourly arrays
cycle_diff, simultaneous_diff, repaired_checks = 0.0, 0, []
for d in date_strings:
    for key, row in [("PF", "PF"), ("D", "D"), ("EV", "EV"), ("S_RN", "S")]:
        a = arrays[d]
        saved = rn[(rn["date"] == d) & (rn["strategy"] == row)].iloc[0]
        cycle_diff = max(cycle_diff, abs(a[f"{key}_d"].sum() / ETA_D / E_BAR - saved["full_cycles"]))
        simultaneous_diff += abs(int(((a[f"{key}_c"] > TOL) & (a[f"{key}_d"] > TOL)).sum()) - int(saved["simultaneous_hours"]))
for row in cv_s.itertuples():
    key = row.config.replace("S a=", "S_a").replace(" k=", "_k")
    a = arrays_cvar[row.date]
    cycle_diff = max(cycle_diff, abs(a[f"{key}_d"].sum() / ETA_D / E_BAR - row.full_cycles))
    simultaneous_diff += abs(int(((a[f"{key}_c"] > TOL) & (a[f"{key}_d"] > TOL)).sum()) - int(row.simultaneous_hours))
    if row.repair_needed:
        repaired_checks.append([row.config, row.date, r4(a[f"{key}_d_hat"].sum() / ETA_D / E_BAR),
                                r4(a[f"{key}_d"].sum() / ETA_D / E_BAR), r4(row.full_cycles)])
cleared_vs_physical = (int(s_orig["simultaneous_hours_cleared"].sum()), int(s_orig["simultaneous_hours"].sum()))

# A10: total ratio against the mean of daily ratios
summary_rn = pd.read_csv(OUT_DIR / "summary_rn.csv", index_col=0)
summary_cvar = pd.read_csv(OUT_DIR / "summary_cvar.csv", index_col=0)
ratio_of_totals = profit["S"].sum() / profit["D"].sum()
mean_of_ratios = (profit["S"] / profit["D"]).mean()

out.append(f"""# Thesis checks

Test period {date_strings[0]} to {date_strings[-1]}, {n_days} days. Written by `ml/diagnostics/18_thesis_checks.py`
from saved files only: `ml/output/scenarios_test.npz`, `ml/output/imbalance_prices_test.parquet`, the day files
in `ml/output/optimization_days/` (original run, {n_days} risk-neutral days and {n_cvar} CVaR days) and in
`ml/output/diagnostics/optimization_days_demeaned/` (recentred run, {n_days} days). Nothing was solved and no
existing file was changed. All amounts are DKK. Seasons as in the earlier diagnostics: Nov-Feb
({int(masks["Nov-Feb"].sum())} days) and Mar-Oct ({int(masks["Mar-Oct"].sum())} days, which is October 2024 plus
March to September 2025).

**Not on this PC:** steps 0-8 of the pipeline (`00_explore_data.py` to `08_imbalance_prices.py`,
`scenario_tools.py`) and their inputs and outputs other than the two files above (`data/`, `features.parquet`,
`daily_forecasts.parquet`, `residual_library.parquet`). Where an answer needs them, it says so.

## Part A: claims against the code

| # | Claim | Verdict |
|---|---|---|
| 1 | Position 0 is 00:00-01:00, time zone, DST days, 363 days | hour and time zone: can't check here; DST days and 363: matches |
| 2 | Battery constants and terminal constraint for all strategies | matches |
| 3 | Bid price bounds, big-M, acceptance at equality, tied prices | matches |
| 4 | Post-processing in `canonical_bids` | differs in one detail (always-accepted bids get an unlimited price) |
| 5 | Repair objective, eps = 1e-4 | matches; t starts at 1 |
| 6 | Imbalance price sources and switch hour | can't check here (step 8 is not on this PC); the saved file changes at 10:00, not 12:00 |
| 7 | theta, alpha, kappa, two MIP starts, every third day | matches |
| 8 | Full cycles formula | matches; stochastic strategy uses the repaired schedule |
| 9 | `simultaneous_hours`, `simultaneous_scenario_hours` | answered below |
| 10 | Totals normalized by total deterministic profit | matches |
| 11 | Diebold-Mariano in 10, 14, 16 | answered below; `14_*.py` computes no statistic |

### A1 hour index, time zone, DST days

- **Hour index and time zone: can't check here.** `scenarios_test.npz` holds `dates` ({n_days} strings), `actual`
  and `forecast` ({n_days} x 24) and `scenarios` ({n_days} x {n_scen} x 24) with no hour labels, and the scripts
  that build it (`01_build_features.py`, `06_scenarios.py`) are not on this PC. The optimization code never uses a
  clock time, only positions 0-23. Files needed: `01_build_features.py` and `06_scenarios.py`.
- What is here points to Danish local time (CET/CEST) with position 0 = 00:00-01:00, without proving it:
  `config.py` says "All dates are Danish delivery dates"; `README.md` says days with 23 or 25 hours are dropped,
  and a day only has 23 or 25 hours in local time; `imbalance_prices_test.parquet` has an explicit `hour` column
  0-23 that `optimization_runs.load_inputs` lines up with the array positions. Two checks on the data:
  the midday low of the mean actual price is at position {low_summer} in May-Aug and position {low_winter} in
  Nov-Feb (`actual` in `scenarios_test.npz`), which fits local clock time; and the correlation between the day-ahead price at position t+k and
  the imbalance price at `hour` t is highest at k = 0 ({r4(shift_corr[0])}, against {r4(shift_corr[-1])} at
  k = -1 and {r4(shift_corr[1])} at k = +1), so the two files use the same hour numbering.
- **DST days: matches.** The days between {date_strings[0]} and {date_strings[-1]} that are missing from
  `dates` in `scenarios_test.npz` are exactly {" and ".join(missing_days)}, the two clock-change days
  (25 and 23 hours). `README.md`: "Daylight-saving days (23 or 25 hours) are dropped, so every day has 24 hours.
  In the test period this removes 2024-10-27 and 2025-03-30." So 365 - 2 = {n_days}. The code that drops them
  (step 1) is not on this PC.

### A2 battery

**Matches.** `config.py`: `ETA_C = {ETA_C}`, `ETA_D = {ETA_D}`, `P_BAR = {P_BAR}`, `E_BAR = {E_BAR}`,
`E_INIT = {E_INIT}`. `battery_models.add_battery` sets `e[t] == previous + ETA_C * c[t] - d[t] / ETA_D` with
`e_0 = E_INIT`, bounds `0 <= e <= E_BAR`, and `e[T - 1] >= E_INIT`. It is called by `solve_dispatch` (PF, D, EV
and each wait-and-see LP), by `solve_bidding` once per scenario (risk-neutral, CVaR^max and CVaR-constrained
MILPs) and by `repair`.

- In the MILPs the terminal constraint holds in each of the 100 scenarios. The position cleared on the actual
  prices is checked afterwards by `is_feasible` (same limits, tolerance 1e-6) and repaired if it fails.
- Check on the saved schedules (`*_rn_arrays.npz`, `*_cvar_arrays.npz`, {len(schedules):,} day schedules of PF, D,
  EV, S original, S recentred and the six CVaR configs): lowest end state {lowest_end:.6f} MWh, state of charge
  between {soc_low:.6f} and {soc_high:.6f} MWh, largest hourly quantity {power_high:.6f} MW.

### A3 bid prices, big-M, acceptance, ties

**Matches.** `battery_models.solve_bidding`:

- `pb`, `ps` have `lb = lam_min - DELTA`, `ub = lam_max + DELTA`, with `DELTA = {DELTA}` (`config.py`) and
  `lam_min`, `lam_max` per hour over the day's scenarios.
- `M = lam_max - lam_min + DELTA`, per hour, used in all four acceptance constraints.
- Acceptance at equality: `clear` uses `prices <= bids["pb"]` for a purchase and `prices >= bids["ps"]` for a
  sale, and `canonical_bids` checks the scenarios with the same rule. Inside the MILP the big-M constraints allow
  either value of the binary when the scenario price equals the bid price; the post-processing then moves the
  bid price off the scenario prices (A4), so the rule and the binaries agree on every saved day (asserted in
  `canonical_bids`).
- Ties: for each hour, scenarios with exactly the same price (compared as floating point numbers) get
  `u[t, s] == u[t, s0]` and `v[t, s] == v[t, s0]`.

### A4 post-processing

**Differs in one detail.** `battery_models.canonical_bids`:

- Never accepted: quantity 0. Matches. The price is also set, to -inf for a purchase and +inf for a sale.
- Always accepted: the code sets an **unlimited price**, +inf for a purchase and -inf for a sale, not the edge of
  the allowed range. The edges `lam_max + DELTA` / `lam_min - DELTA` are only used when the bids are written as a
  MIP start (`start_values` clips the prices to the range).
- Otherwise: purchase at `(lam[accepted].max() + lam[~accepted].min()) / 2`, sale at
  `(lam[accepted].min() + lam[~accepted].max()) / 2`. Matches.
- Saved bids of the original run (`S_RN_*` in `*_rn_arrays.npz`, {n_days * 48:,} bids): {always_b:,} purchases at
  +inf and {always_s:,} sales at -inf with a quantity (always accepted); {never_b:,} purchases at -inf and
  {never_s:,} sales at +inf (never accepted), of which {never_with_q} have a quantity other than 0;
  {finite_b:,} purchases and {finite_s:,} sales at a finite price, every one of them at the midpoint
  ({"checked" if midpoint_ok else "CHECK FAILED"}). Only {finite_q_b} of those purchases and {finite_q_s} of those
  sales have a quantity; these are the price-dependent bids. The rest are bids where the solver set the quantity
  to 0 itself, so their price does not matter.

### A5 repair objective

**Matches; t starts at 1.** `battery_models.repair`:
`gp.quicksum((1 + EPSILON * (t + 1)) * (g_plus[t] + g_minus[t]) for t in range(T))` with `EPSILON = {EPSILON}`
(`config.py`). The loop index runs 0-23, so the weight is `1 + eps * t` for t = 1..24.

### A6 imbalance prices

**Can't check here.** `08_imbalance_prices.py` is not on this PC, so the switch hour in the code cannot be given.
File needed: `08_imbalance_prices.py`. What is here:

- `README.md`: "`RegulatingBalancePowerdata` (hourly) up to and including 2025-03-04 12:00 Danish time, then
  `ImbalancePrice` (15-minute), averaged to hourly."
- `imbalance_prices_test.parquet` changes character at a different hour. Up to and including
  {last_noisy["date"]:%Y-%m-%d} hour {int(last_noisy["hour"])}, {noisy_share_before:.1%} of the values sit within
  0.0001 of a 2-decimal number without being one, the pattern of a single-precision number (the rest happen to
  be exact). From {first_clean["date"]:%Y-%m-%d} hour {int(first_clean["hour"])} on, no value does: they are exact
  2-decimal numbers or averages of four of them. So in the saved file the first hour from the second source looks like
  **hour {int(first_clean["hour"])} ({int(first_clean["hour"])}:00-{int(first_clean["hour"]) + 1}:00) on
  {first_clean["date"]:%Y-%m-%d}**, two hours before the 12:00 in the README. This is read from the stored
  numbers, not from the code.

{table(["date", "hour", "imbalance_price as stored"],
       [[f"{r.date:%Y-%m-%d}", r.hour, repr(float(r.imbalance_price))] for r in switch_rows.itertuples()])}

### A7 CVaR

**Matches.**

- `optimization_runs.run_cvar_day`: `theta = cvar_rn + kappa * (cvar_max - cvar_rn)`. The saved `theta` column
  equals this from the saved `cvar_rn` and `cvar_max` on all {len(cv_s)} rows (largest difference
  {theta_diff:.1e}). `cvar_rn` is the CVaR of the risk-neutral incumbent's scenario profits and `cvar_max` is the
  CVaR reached by the CVaR^max incumbent (not its bound).
- `config.py`: `ALPHAS = {ALPHAS}`, `KAPPAS = {KAPPAS}`.
- Two MIP starts for the constrained problem: `start=[rn_start, mx["start"]]`, the risk-neutral bids and the
  CVaR^max bids. CVaR^max itself gets one start, the risk-neutral bids.
- Every third day: `09_optimize_days.py` uses `range(0, len(dates), CVAR_DAY_STEP)` with `CVAR_DAY_STEP = 3`, so
  positions 0, 3, 6, ... in the list of {n_days} test days. First day {cvar_dates[0]}, offset 0, last day
  {cvar_dates[-1]}, {n_cvar} days. The step counts test days, not calendar days, so across the two dropped DST
  days the calendar gap is 4 days ({"; ".join(long_gaps)}).

### A8 full cycles

**Matches.** `battery_models.full_cycles`: `np.sum(d) / ETA_D / E_BAR`. Step 10 (`strategy_stats`) reports the
mean of the saved `full_cycles` column over days. For the stochastic strategy `realize_stochastic` calls
`full_cycles(d)` with `d` the physical dispatch **after repair**, which equals the cleared schedule on days
without repair. The saved column equals `sum(d) / 0.9 / 2` from the saved hourly arrays on every day and
configuration (largest difference {cycle_diff:.1e}). The risk-neutral bids were never repaired, so there the two
schedules are the same. The four repaired CVaR days:

{table(["config", "date", "cycles of the cleared schedule", "cycles of the repaired schedule", "saved full_cycles"],
       repaired_checks)}

### A9 simultaneous hours

- `simultaneous_hours` (per day, `battery_models.simultaneous_hours`): the number of hours with `c_t > 1e-6` and
  `d_t > 1e-6`. For PF, D and EV it is counted on the LP schedule. For the stochastic strategies it is counted on
  the **physical dispatch after repair** (`realize_stochastic`). The day files also hold
  `simultaneous_hours_cleared`, the same count on the cleared position, but step 10 does not use it. The summary
  CSVs give the **sum over days** (`strategy_stats`). The saved column equals the count from the saved arrays on
  every day and configuration (total difference {simultaneous_diff}). For S risk-neutral cleared and physical are
  the same: {cleared_vs_physical[0]} and {cleared_vs_physical[1]} hours over {n_days} days.
- `simultaneous_scenario_hours` (per MILP, `solve_bidding`): the number of (hour, scenario) pairs, out of
  24 x 100, where the solver's in-sample accepted quantities satisfy `yb > 1e-6` and `ys > 1e-6`. It is counted on
  the solver's solution before post-processing and has nothing to do with the actual prices. The summary CSVs
  give the sum over days (`stochastic_stats`). In `summary_cvar.csv` the S RN row is empty for this column,
  because `stochastic_stats` is only applied to the CVaR rows there.

### A10 normalization

**Matches.** `10_summarize.py`: `relative_to_D = daily.sum() / total_d` with `total_d = daily["D"].sum()`; the
CVaR part divides by `cvar_daily["D"].sum()` over the {n_cvar} CVaR days. VSS, EVPI and the realized differences
are sums divided by the same total. For S risk-neutral: ratio of totals {r4(ratio_of_totals)}
(`summary_rn.csv`: {r4(summary_rn.loc["S RN", "relative_to_D"])}); the mean of the daily ratios would be
{r4(mean_of_ratios)} (day files).

### A11 Diebold-Mariano in the existing scripts

- **`10_summarize.py`, `diebold_mariano(profit_a, profit_b)`:** `diff = profit_b - profit_a`;
  `dm = diff.mean() / diff.std(ddof=1) * sqrt(N)`; `p = 2 * (1 - norm.cdf(abs(dm)))`. Sign: called as
  `diebold_mariano(daily[a], daily[b])` for "b vs a", so the difference is S minus D (or S minus EV, CVaR config
  minus D) and a negative DM means the first-named strategy earns less. Variance: the sample variance with
  divisor N - 1, no autocorrelation term. p-value: two-sided, standard normal. It runs S RN vs D, S RN vs EV and
  each CVaR config vs D. The autocorrelations it prints use `pandas.Series.autocorr`.
- **`14_build_report.py`** only joins the report fragments and computes no statistic. The numbers in Part 4 of
  `report.md` come from **`13_dm_hac.py`**: `original_dm` is the step 10 formula; `newey_west_dm` uses
  `V = gamma_0 + 2 * sum_{{k=1..L}} (1 - k / (L + 1)) * gamma_k` with `gamma_k` demeaned with the sample mean and
  divided by N, `DM = mean / sqrt(V / N)`, two-sided normal p-value. L is
  `floor(4 * (N / 100)^(2/9))` = 5, and 7 as a second value. Same sign convention.
- **`16_demeaned_summary.py`** uses `run_tools.original_dm` (step 10 formula; returns n/a for fewer than 3 days or
  zero variance) and `run_tools.newey_west_dm` (as in 13, with L = 5; L is cut to N - 2 if needed; returns n/a if
  V <= 0). Difference is S minus D, two-sided normal p-value.
- None of the three uses the uniform window of Diebold and Mariano (1995). The existing "original" statistic
  divides by N - 1 where the autocovariance at lag 0 divides by N (see B7).
""")


# ---------------------------------------------------------------- Part B1 and B2: risk aversion on the CVaR days

reference = profit.loc[cvar_dates]
all_cvar = pd.concat([reference[["D", "EV"]], reference["S"].rename("S RN"), cvar_profit], axis=1)
total_d_cvar, total_s_cvar = all_cvar["D"].sum(), all_cvar["S RN"].sum()
s_orig_cvar = s_orig.loc[cvar_dates]
k10 = int(np.floor(0.10 * n_cvar))     # whole days in the worst 10%

# In-sample numbers per day: expected profit and CVaR over the 100 scenarios
in_sample = {alpha: {} for alpha in ALPHAS}     # alpha -> name -> (mean expected, mean CVaR)
schedule_profits = {name: np.array([scenarios[date_strings.index(d)] @ (arrays[d][f"{name}_d"] - arrays[d][f"{name}_c"])
                                    for d in cvar_dates]) for name in ["D", "EV"]}
rn_scenario_profits = np.array([arrays[d]["S_RN_scenario_profits"] for d in cvar_dates])
for alpha in ALPHAS:
    for name in ["D", "EV"]:
        in_sample[alpha][name] = (schedule_profits[name].mean(), np.mean([cvar(p, alpha) for p in schedule_profits[name]]))
    saved_cvar_rn = cv_max[cv_max["alpha"] == alpha].set_index("date").loc[cvar_dates, "cvar_rn"]
    assert np.allclose([cvar(p, alpha) for p in rn_scenario_profits], saved_cvar_rn, atol=1e-6)
    in_sample[alpha]["S RN"] = (s_orig_cvar["in_sample_expected"].mean(), saved_cvar_rn.mean())
    for config in configs[alpha]:
        rows = cv_s[cv_s["config"] == config]
        in_sample[alpha][config] = (rows["in_sample_expected"].mean(), rows["in_sample_cvar"].mean())

b1 = []
for alpha in ALPHAS:
    profit_rows, solver_rows = [], []
    for name in ["D", "EV", "S RN"] + configs[alpha]:
        p = all_cvar[name].to_numpy()
        profit_rows.append([name, dkk(p.sum()), r4(p.sum() / total_d_cvar), r4(p.sum() / total_s_cvar), dkk(p.mean()),
                            dkk(cvar(p, alpha)), dkk(worst_mean(p, k10)), int((p < 0).sum()),
                            dkk(in_sample[alpha][name][1])])
        if name in ["D", "EV"]:
            continue
        rows = s_orig_cvar if name == "S RN" else cv_s[cv_s["config"] == name]
        solver_rows.append([name, r4(rows["time_limit_hit"].astype(bool).mean()), r4(rows["milp_gap"].median()),
                            r4(rows["milp_gap"].max()), int(rows["repair_needed"].astype(bool).sum()),
                            r4(rows["deviation_volume"].sum()), dkk(rows["imbalance_result"].sum())])
    b1.append(f"""#### alpha = {alpha:.2f}

{table(["strategy", "total realized profit", "ratio to D", "ratio to S RN", "mean daily profit",
        f"realized CVaR at {alpha:.2f}", f"mean of the worst 10% of days ({k10} days)", "days with negative profit",
        f"mean in-sample CVaR at {alpha:.2f}"], profit_rows)}

{table(["strategy", "time-limit share", "median gap", "max gap", "days repaired", "deviation volume (MWh)",
        "net imbalance result"], solver_rows)}""")

# The thesis sentences
claim_rows = []
for name in ["D", "EV", "S RN"] + configs[0.10] + configs[0.20]:
    p = all_cvar[name].to_numpy()
    claim_rows.append([name, dkk(worst_mean(p, k10)), dkk(worst_mean(p, k10 + 1)), dkk(cvar(p, 0.10)),
                       dkk(cvar(p, 0.20)), dkk(p.min()), int((p < 0).sum())])

out.append(f"""## Part B: numbers for the results section

### B1 risk aversion on the {n_cvar} CVaR days

Sources: realized profit from the `profit` column of `*_rn.parquet` (D, EV, S RN) and `*_cvar.parquet` (CVaR
configs) on the {n_cvar} CVaR days. Solver, repair and imbalance columns from the same files (`time_limit_hit`,
`milp_gap`, `repair_needed`, `deviation_volume`, `imbalance_result`); they reproduce `summary_cvar.csv`. D and EV
are LPs without repair, so they have no row in the second table. Total deterministic profit on these days:
{dkk(total_d_cvar)}.

- **Realized CVaR at alpha** is the Rockafellar-Uryasev value of the {n_cvar} daily profits with equal weights,
  the same formula as `battery_models.cvar` uses in-sample. alpha x {n_cvar} is not a whole number
  ({0.10 * n_cvar:.1f} and {0.20 * n_cvar:.1f} days). The formula handles this by giving the day at the boundary
  a fractional weight: for alpha = 0.10 it is (sum of the 12 worst days + 0.1 x the 13th worst) / 12.1, and for
  alpha = 0.20 it is (sum of the 24 worst + 0.2 x the 25th worst) / 24.2.
- **Mean of the worst 10% of days** is the plain mean of the {k10} worst days ({n_cvar} x 0.10 rounded down).
- **Mean in-sample CVaR** is the mean over the {n_cvar} days of the CVaR over that day's 100 scenario profits.
  CVaR configs: `in_sample_cvar` in `*_cvar.parquet`. S RN: `cvar_rn` in the CVaR^max rows of `*_cvar.parquet`.
  D and EV: computed here from the saved schedules (`D_c`, `D_d`, `EV_c`, `EV_d` in `*_rn_arrays.npz`) on the
  scenarios in `scenarios_test.npz`. It measures the spread within a day, so it is not the same quantity as the
  realized CVaR across days.
- Gaps are ratios (0.0010 = 0.1%). `battery_models.solve_bidding` saves Gurobi's `MIPGap`,
  `|bound - incumbent| / |incumbent|`, which becomes very large when the incumbent is close to zero. That is
  where the maximum gaps above 1 come from.

{chr(10).join(x + chr(10) for x in b1)}
#### The two sentences in the thesis

{table(["strategy", f"mean of the {k10} worst days", f"mean of the {k10 + 1} worst days", "realized CVaR at 0.10",
        "realized CVaR at 0.20", "worst day", "days with negative profit"], claim_rows)}

Source: daily `profit` in the day files, {n_cvar} CVaR days.

**"With kappa = 0.5, the mean of the worst 10% of days rises from -23 to +2 DKK and the number of days with
negative profit falls from 6 to 3."** The numbers are found, with these definitions:

- Baseline: **S risk-neutral** on the {n_cvar} CVaR days: {dkk(worst_mean(all_cvar["S RN"], k10))} and
  {int((all_cvar["S RN"] < 0).sum())} days. EV gives the same two numbers. D does not
  ({dkk(worst_mean(all_cvar["D"], k10))}, {int((all_cvar["D"] < 0).sum())} days).
- Config: **both kappa = 0.5 configs** fit. alpha = 0.10: {dkk(worst_mean(all_cvar["S a=0.10 k=0.50"], k10))} and
  {int((all_cvar["S a=0.10 k=0.50"] < 0).sum())} days. alpha = 0.20: {dkk(worst_mean(all_cvar["S a=0.20 k=0.50"], k10))}
  and {int((all_cvar["S a=0.20 k=0.50"] < 0).sum())} days.
- "Worst 10%" has to mean the {k10} worst days. With {k10 + 1} days or with the Rockafellar-Uryasev value the
  numbers are different (table above), for example {dkk(cvar(all_cvar["S RN"], 0.10))} to
  {dkk(cvar(all_cvar["S a=0.10 k=0.50"], 0.10))} for alpha = 0.10.
- The sentence should name the baseline and alpha. Against D the same configs lower the mean of the {k10} worst
  days (from {dkk(worst_mean(all_cvar["D"], k10))}).

**"kappa = 1 gives no clear gain in the realized tail."** Supported, with one exception to mention:

- alpha = 0.10, kappa = 1: mean of the {k10} worst days {dkk(worst_mean(all_cvar["S a=0.10 k=1.00"], k10))}
  against {dkk(worst_mean(all_cvar["S RN"], k10))} for S RN (worse); {int((all_cvar["S a=0.10 k=1.00"] < 0).sum())}
  negative days against {int((all_cvar["S RN"] < 0).sum())} (same).
- alpha = 0.20, kappa = 1: realized CVaR at 0.20 {dkk(cvar(all_cvar["S a=0.20 k=1.00"], 0.20))} against
  {dkk(cvar(all_cvar["S RN"], 0.20))} (worse); mean of the {k10} worst days
  {dkk(worst_mean(all_cvar["S a=0.20 k=1.00"], k10))} against {dkk(worst_mean(all_cvar["S RN"], k10))} (better);
  {int((all_cvar["S a=0.20 k=1.00"] < 0).sum())} negative days against {int((all_cvar["S RN"] < 0).sum())}.
- The single worst day is better with kappa = 1 in both cases ({dkk(all_cvar["S a=0.10 k=1.00"].min())} and
  {dkk(all_cvar["S a=0.20 k=1.00"].min())} against {dkk(all_cvar["S RN"].min())}).
- Both kappa = 1 configs give up mean profit ({dkk(all_cvar["S a=0.10 k=1.00"].mean())} and
  {dkk(all_cvar["S a=0.20 k=1.00"].mean())} per day against {dkk(all_cvar["S RN"].mean())}), are the only configs
  with repaired days, and stop at the time limit on most days (tables above).
""")

# B2: the frontier figure. Blue and orange are the first two slots of a
# colourblind-checked palette; realized and in-sample also differ by filled
# against open markers, and D and EV by marker shape.
REALIZED, IN_SAMPLE, INK, MUTED, GRID = "#2a78d6", "#eb6834", "#0b0b0b", "#52514e", "#e1e0d9"


def label_points(ax, xs, ys, labels, side):
    """
    Label a set of points on one side (-1 left, +1 right) with thin leader
    lines. Points that are close together get their labels moved apart
    vertically so that no two labels overlap.
    """
    to_points = 72 / ax.figure.dpi
    heights = np.array([ax.transData.transform((x, y))[1] for x, y in zip(xs, ys)]) * to_points
    order = np.argsort(heights)
    placed = heights.copy()
    for a, b in zip(order[:-1], order[1:]):
        placed[b] = max(placed[b], placed[a] + 11)                   # at least 11 points between labels
    placed -= (placed - heights).mean()                              # keep the group centred on its points
    for x, y, label, shift in zip(xs, ys, labels, placed - heights):
        ax.annotate(label, (x, y), xytext=(side * 22, shift), textcoords="offset points",
                    ha="right" if side < 0 else "left", va="center", fontsize=8, color=MUTED,
                    arrowprops={"arrowstyle": "-", "color": "#c3c2b7", "linewidth": 0.6, "shrinkB": 5})


fig, axes = plt.subplots(1, 2, figsize=(9.5, 4.3), sharey=True)
frontier_rows, to_label = [], []
for ax, alpha in zip(axes, ALPHAS):
    path = ["S RN"] + configs[alpha]
    kappa_labels = ["κ = 0"] + [f"κ = {k:g}" for k in KAPPAS]
    x_real = [cvar(all_cvar[c], alpha) for c in path]
    y_real = [all_cvar[c].mean() for c in path]
    x_in = [in_sample[alpha][c][1] for c in path]
    y_in = [in_sample[alpha][c][0] for c in path]
    ax.plot(x_real, y_real, color=REALIZED, linewidth=1.5, marker="o", markersize=7, zorder=3,
            label="Stochastic, realized")
    ax.plot(x_in, y_in, color=IN_SAMPLE, linewidth=1.5, linestyle="--", marker="o", markersize=7,
            markerfacecolor="white", markeredgewidth=1.5, zorder=3, label="Stochastic, in-sample")
    # EV sits under the kappa = 0 point, so it is drawn larger and behind it
    for name, marker, size, z in [("D", "s", 8, 4), ("EV", "^", 12, 2)]:
        ax.plot(cvar(all_cvar[name], alpha), all_cvar[name].mean(), linestyle="none", marker=marker, markersize=size,
                color=REALIZED, zorder=z, label=f"{name}, realized")
        ax.plot(in_sample[alpha][name][1], in_sample[alpha][name][0], linestyle="none", marker=marker, markersize=size,
                markerfacecolor="white", markeredgecolor=IN_SAMPLE, markeredgewidth=1.5, zorder=z,
                label=f"{name}, in-sample")
        frontier_rows.append([f"{alpha:.2f}", name, dkk(cvar(all_cvar[name], alpha)), dkk(all_cvar[name].mean()),
                              dkk(in_sample[alpha][name][1]), dkk(in_sample[alpha][name][0])])
    to_label += [(ax, x_real, y_real, kappa_labels, -1), (ax, x_in, y_in, kappa_labels, 1)]
    for label, c in zip(kappa_labels, path):
        frontier_rows.append([f"{alpha:.2f}", f"S, {label.replace('κ', 'kappa')}", dkk(cvar(all_cvar[c], alpha)),
                              dkk(all_cvar[c].mean()), dkk(in_sample[alpha][c][1]), dkk(in_sample[alpha][c][0])])
    ax.set_xlabel(f"CVaR at α = {alpha:.2f} (DKK per day)", color=INK)
    ax.grid(color=GRID, linewidth=0.8)
    ax.set_axisbelow(True)
    ax.margins(x=0.32, y=0.12)             # room for the labels on both sides
    ax.tick_params(colors=MUTED)
    for side in ["top", "right"]:
        ax.spines[side].set_visible(False)
    for side in ["left", "bottom"]:
        ax.spines[side].set_color("#c3c2b7")
axes[0].set_ylabel("Mean daily profit (DKK per day)", color=INK)
handles, labels = axes[0].get_legend_handles_labels()
fig.legend(handles, labels, loc="lower center", ncol=3, frameon=False, fontsize=8.5)
fig.tight_layout(rect=(0, 0.11, 1, 1))
fig.canvas.draw()                      # the labels are placed from the final positions of the points
for item in to_label:
    label_points(*item)
fig.savefig(DIAG_DIR / "risk_return_frontier.pdf")
fig.savefig(DIAG_DIR / "risk_return_frontier.png", dpi=200)
plt.close(fig)

out.append(f"""### B2 risk-return frontier

Figures: `ml/output/diagnostics/risk_return_frontier.pdf` and `risk_return_frontier.png`. One panel per alpha.

- Filled markers (realized): x is the realized CVaR at that alpha over the {n_cvar} days, y is the mean realized
  daily profit, both as in B1. The line joins kappa = 0 (S risk-neutral), 0.25, 0.5 and 1. D is a square and EV a
  triangle. S RN and EV lie almost on top of each other.
- Open markers (in-sample): x is the mean in-sample CVaR of B1, y is the mean in-sample expected profit over the
  {n_cvar} days (`in_sample_expected` in the day files; for D and EV the mean scenario profit of the saved
  schedule). The y value of the in-sample set is my choice, since the brief only fixes its x value. The in-sample
  CVaR is a within-day quantity and the realized CVaR an across-day quantity, so the two sets share the axes but
  not the definition.

The plotted values:

{table(["alpha", "point", "realized CVaR", "mean realized daily profit", "mean in-sample CVaR",
        "mean in-sample expected profit"], frontier_rows)}
""")


# ---------------------------------------------------------------- Part B3: price-dependent bids, both runs

def dependent_bids(day_arrays, scen_all):
    """Per side: count, mean quantity, median share of scenarios accepting, and how many cleared on the actual price."""
    found = {"buy": [], "sell": []}
    for i, d in enumerate(date_strings):
        a, scen = day_arrays[d], scen_all[i]
        sides = {"buy": (a["S_RN_qb"], scen <= a["S_RN_pb"][None, :], a["S_RN_c_hat"], a["S_RN_price_dependent_b"]),
                 "sell": (a["S_RN_qs"], scen >= a["S_RN_ps"][None, :], a["S_RN_d_hat"], a["S_RN_price_dependent_s"])}
        for side, (quantity, accepted, cleared, flag) in sides.items():
            n_accepted = accepted.sum(axis=0)
            dependent = (quantity > TOL) & (n_accepted > 0) & (n_accepted < n_scen)
            assert (dependent == flag).all(), f"price-dependent flags differ on {d}"
            for t in np.where(dependent)[0]:
                found[side].append((quantity[t], n_accepted[t] / n_scen, cleared[t] > TOL))
    return found


bid_rows = []
for run, day_arrays, scen_all in [("original", arrays, scenarios), ("recentred", arrays_rec, scenarios_recentred)]:
    found = dependent_bids(day_arrays, scen_all)
    for side in ["buy", "sell"]:
        q, share, cleared = (np.array(x) for x in zip(*found[side]))
        bid_rows.append([run, side, len(q), r4(q.mean()), r4(np.median(share)), int(cleared.sum())])
    both = found["buy"] + found["sell"]
    bid_rows.append([run, "both", len(both), r4(np.mean([b[0] for b in both])), r4(np.median([b[1] for b in both])),
                     int(sum(b[2] for b in both))])

out.append(f"""### B3 price-dependent bids, original and recentred run

A bid is price-dependent if it has a quantity and is accepted in some but not all of the 100 scenarios, as in
`battery_models.canonical_bids`. Acceptance is recomputed with the rule of `battery_models.clear` on the
scenarios each run was solved with: `scenarios_test.npz` for the original run, and the same scenarios shifted by
`run_tools.recentre` for the recentred run. The result matches the price-dependent flags saved in every day file.
"Cleared on the actual price" means the saved cleared quantity (`S_RN_c_hat`, `S_RN_d_hat`) is above 1e-6.
Quantities in MW. {n_days} days x 24 hours x 2 sides = {n_days * 48:,} bids per run.

{table(["run", "side", "price-dependent bids", "mean quantity (MW)", "median share of scenarios accepting",
        "cleared on the actual price"], bid_rows)}

Sources: `S_RN_*` in `optimization_days/*_rn_arrays.npz` (original) and
`diagnostics/optimization_days_demeaned/*_rn_arrays.npz` (recentred). The original rows reproduce Part 2a of
`report.md` (367 and 27 bids, 3 and 18 cleared) and the recentred totals reproduce `demeaned_summary.md` (438 and
37 bids, 28 cleared).
""")


# ---------------------------------------------------------------- Part B4: recentred S vs D by season and status

diff_rec = (profit_rec["S"] - profit_rec["D"]).to_numpy()
optimal_rec = (s_rec["milp_status"] == "optimal").to_numpy()
optimal_orig = (s_orig["milp_status"] == "optimal").to_numpy()
groups = {
    f"all {n_days} days": np.ones(n_days, dtype=bool),
    "either MILP at the time limit": ~(optimal_rec & optimal_orig),
    "recentred MILP at the time limit": ~optimal_rec,
    "both MILPs optimal": optimal_rec & optimal_orig,
}
b4_rows = []
for group, g in groups.items():
    for season in SEASONS:
        m = g & masks[season]
        d_total = profit_rec["D"].to_numpy()[m].sum()
        b4_rows.append([group, season, int(m.sum()), dkk(diff_rec[m].sum()), dkk(diff_rec[m].mean()),
                        dkk(d_total), r4(profit_rec["S"].to_numpy()[m].sum() / d_total),
                        int((diff_rec[m] > 1e-6).sum()), int((diff_rec[m] < -1e-6).sum())])

out.append(f"""### B4 recentred S vs D by season and MILP status

Difference is profit S recentred minus profit D per day. "Either MILP at the time limit" is the group of
`demeaned_summary.md`: the recentred or the original risk-neutral MILP did not reach the 0.1% gap.

{table(["group", "season", "days", "sum S - D", "mean S - D per day", "sum D", "S / D", "days S > D", "days S < D"],
       b4_rows)}

Sources: `profit` and `milp_status` in `diagnostics/optimization_days_demeaned/*_rn.parquet`, `milp_status` in
`optimization_days/*_rn.parquet`. The "all" rows of the first three groups reproduce `demeaned_summary.md`
(-1,101.07 on 363 days, -1,004.08 on 111 days; 109 recentred time-limit days). The 111-day and 109-day groups
have the same sums because S equals D on the 2 days where only the original MILP hit the time limit.
""")


# ---------------------------------------------------------------- Part B5: cycles and simultaneous hours

def operation_rows(name, rows, index, season_masks_, days_label):
    """Full cycles per day and simultaneous hours for one strategy, overall and by season."""
    rows = rows.set_index("date").loc[index]
    cells = [name, days_label]
    for season in SEASONS:
        cells.append(r4(rows["full_cycles"].to_numpy()[season_masks_[season]].mean()))
    for season in SEASONS:
        cells.append(int(rows["simultaneous_hours"].to_numpy()[season_masks_[season]].sum()))
    return cells


b5_header = (["strategy", "days"] + [f"full cycles per day, {s}" for s in SEASONS]
             + [f"simultaneous hours, {s}" for s in SEASONS])
b5_full = [operation_rows(name, rn[rn["strategy"] == key], date_strings, masks, n_days)
           for name, key in [("PF", "PF"), ("D", "D"), ("EV original", "EV"), ("S original", "S")]]
b5_full.append(operation_rows("S recentred", rd[rd["strategy"] == "S"], date_strings, masks, n_days))
b5_cvar = [operation_rows(name, rn[rn["strategy"] == key], cvar_dates, masks_cvar, n_cvar)
           for name, key in [("PF", "PF"), ("D", "D"), ("EV original", "EV"), ("S original", "S")]]
b5_cvar.append(operation_rows("S recentred", rd[rd["strategy"] == "S"], cvar_dates, masks_cvar, n_cvar))
for alpha in ALPHAS:
    for config in configs[alpha]:
        b5_cvar.append(operation_rows(config, cv_s[cv_s["config"] == config], cvar_dates, masks_cvar, n_cvar))

out.append(f"""### B5 full cycles per day and simultaneous charge/discharge hours

Full cycles per day is the mean over days of `sum_t d_t / eta_d / E_BAR`. Simultaneous hours is the sum over days
of the hours with `c_t > 1e-6` and `d_t > 1e-6`. Both are on the physical dispatch, after repair for the
stochastic strategies (A8, A9). Season sizes: {int(masks["Nov-Feb"].sum())} and {int(masks["Mar-Oct"].sum())} days
in the full year, {int(masks_cvar["Nov-Feb"].sum())} and {int(masks_cvar["Mar-Oct"].sum())} on the CVaR days.

All {n_days} days:

{table(b5_header, b5_full)}

The {n_cvar} CVaR days (the first five rows are the same strategies on these days, for comparison):

{table(b5_header, b5_cvar)}

Sources: `full_cycles` and `simultaneous_hours` in `optimization_days/*_rn.parquet`, `*_cvar.parquet` and
`diagnostics/optimization_days_demeaned/*_rn.parquet`. The "all" columns reproduce `summary_rn.csv` and
`summary_cvar.csv`. The EV of the recentred run is the D schedule on all {n_days} days (`demeaned_summary.md`), so
it has no row of its own.
""")


# ---------------------------------------------------------------- Part B6: distance to perfect foresight

pf, det = profit["PF"].to_numpy(), profit["D"].to_numpy()
b6_rows = []
for season in SEASONS:
    m = masks[season]
    b6_rows.append([season, int(m.sum()), dkk(pf[m].sum()), dkk(det[m].sum()), r4(pf[m].sum() / det[m].sum()),
                    r4((pf[m] - det[m]).sum() / det[m].sum()),
                    r4((pf[m] - profit["S"].to_numpy()[m]).sum() / det[m].sum()),
                    r4((pf[m] - profit_rec["S"].to_numpy()[m]).sum() / det[m].sum())])

out.append(f"""### B6 realized distance to perfect foresight

Each ratio is a sum over the days of the row divided by the sum of D over the same days.

{table(["season", "days", "sum PF", "sum D", "PF / D", "sum(PF - D) / sum(D)", "sum(PF - S original) / sum(D)",
        "sum(PF - S recentred) / sum(D)"], b6_rows)}

Sources: `profit` in `optimization_days/*_rn.parquet` (PF, D, S original) and in
`diagnostics/optimization_days_demeaned/*_rn.parquet` (S recentred).
""")


# ---------------------------------------------------------------- Part B7: Diebold-Mariano, uniform window

d_orig = {"S vs D": profit["S"] - profit["D"], "EV vs D": profit["EV"] - profit["D"],
          "S vs EV": profit["S"] - profit["EV"]}
comparisons = [(f"original, {n_days} days: {name}", diff.to_numpy()) for name, diff in d_orig.items()]
comparisons.append((f"original, {int(optimal_orig.sum())} optimally solved days: S vs D",
                    d_orig["S vs D"].to_numpy()[optimal_orig]))
both_optimal = optimal_rec & optimal_orig
comparisons.append((f"recentred, {n_days} days: S vs D", diff_rec))
comparisons.append((f"recentred, {int(both_optimal.sum())} days both MILPs optimal: S vs D", diff_rec[both_optimal]))
comparisons.append((f"recentred, {int((~both_optimal).sum())} days either MILP at the time limit: S vs D",
                    diff_rec[~both_optimal]))
for alpha in ALPHAS:
    for config in configs[alpha]:
        comparisons.append((f"{n_cvar} CVaR days: {config} vs D", (all_cvar[config] - all_cvar["D"]).to_numpy()))
        comparisons.append((f"{n_cvar} CVaR days: {config} vs S RN", (all_cvar[config] - all_cvar["S RN"]).to_numpy()))

dm_table, acf_table = zip(*[dm_rows(name, diff) for name, diff in comparisons])
flagged = [row[0] for row in dm_table if row[-1] != "no"]

# L = 0 against the "DM original" numbers already in the reports
part4 = pd.read_csv(DIAG_DIR / "part4_dm.csv", index_col=0)


def from_summary(row_label):
    """The "DM original" cell of one table row in demeaned_summary.md."""
    lines = (DIAG_DIR / "demeaned_summary.md").read_text(encoding="utf-8").splitlines()
    for i, line in enumerate(lines):
        if line.startswith(f"| {row_label} |"):
            header = next(h for h in reversed(lines[:i]) if "DM original" in h)
            cells = [c.strip() for c in line.strip("|").split("|")]
            names = [c.strip() for c in header.strip("|").split("|")]
            return float(cells[names.index("DM original")])
    raise ValueError(row_label)


existing = [
    (comparisons[0], "report.md Part 4, S vs D", part4.loc["S vs D", "DM original"]),
    (comparisons[1], "report.md Part 4, EV vs D", part4.loc["EV vs D", "DM original"]),
    (comparisons[2], "report.md Part 4, S vs EV", part4.loc["S vs EV", "DM original"]),
    (comparisons[3], "report.md Part 4, S vs D, optimally solved days", part4.loc["S vs D, optimally solved days", "DM original"]),
    (comparisons[4], "demeaned_summary.md, S recentred vs D", from_summary("S recentred vs D")),
    (comparisons[5], "demeaned_summary.md, S recentred vs D: both MILPs optimal",
     from_summary("S recentred vs D: both MILPs optimal")),
    (comparisons[6], "demeaned_summary.md, S recentred vs D: either MILP at the time limit",
     from_summary("S recentred vs D: either MILP at the time limit")),
]
check_rows = []
for (name, diff), where, reported in existing:
    n = len(diff)
    l0 = dm_uniform(diff, 0)[0]
    check_rows.append([where, n, r4(reported), r4(step10_dm(diff)), r4(l0), r4(l0 - reported), r4(np.sqrt(n / (n - 1))),
                       r4(l0 / np.sqrt(n / (n - 1)))])

out.append(f"""### B7 Diebold-Mariano with the Diebold and Mariano (1995) long-run variance

Daily difference is `profit B - profit A` for "B vs A", so a negative statistic means B earns less.
`DM = mean / sqrt(V / N)` with `V = gamma_0 + 2 * sum_{{k=1..L}} gamma_k` (uniform window, every lag weight 1),
`gamma_k = (1/N) * sum_t (d_t - mean)(d_(t-k) - mean)`. p-values are two-sided from the standard normal.
Computed by `dm_uniform` in `18_thesis_checks.py` from the `profit` column of the day files.

a), c), d), e): N, mean difference, statistic and p-value for L = 0, 5 and 7, and the variance flag.

{table(["comparison", "N", "mean difference per day", "DM L=0", "p L=0", "DM L=5", "p L=5", "DM L=7", "p L=7",
        "variance zero or negative"], dm_table)}

b) Autocorrelation of the daily differences, `rho_k = gamma_k / gamma_0` with the same `gamma_k` as above. Under
no autocorrelation a value lies within +-1.96 / sqrt(N) about 95% of the time: {r4(1.96 / np.sqrt(n_days))} for
N = {n_days}, {r4(1.96 / np.sqrt(n_cvar))} for N = {n_cvar}.

{table(["comparison"] + [f"lag {k}" for k in ACF_LAGS], acf_table)}

e) Variance flags: {("the estimate is zero or negative for " + "; ".join(flagged) + ". DM and p are n/a there.") if flagged
                    else "the variance estimate is positive in every case, for L = 0, 5 and 7."}
The uniform window does not guarantee a positive estimate, which is why the check is needed.

**Does L = 0 reproduce the existing "DM original" numbers? Not exactly.** The existing statistic
(`10_summarize.diebold_mariano`, `13_dm_hac.original_dm`, `run_tools.original_dm`) uses the sample standard
deviation with divisor N - 1. `gamma_0` divides by N. So `DM(L=0) = DM original x sqrt(N / (N - 1))`, a
difference in the third decimal. The step 10 formula recomputed here reproduces the existing numbers to 4
decimals, and L = 0 divided by the factor gives them back:

{table(["existing number", "N", "DM original as reported", "step 10 formula recomputed", "DM L=0", "L=0 minus reported",
        "sqrt(N / (N - 1))", "DM L=0 / factor"], check_rows)}

Sources: `ml/output/diagnostics/part4_dm.csv` (the table behind Part 4 of `report.md`) and the tables in
`demeaned_summary.md`.

Lags in filtered sequences:

- The {int(optimal_orig.sum())}, {int(both_optimal.sum())} and {int((~both_optimal).sum())}-day sets are not
  consecutive days. Their lags are lags in the filtered sequence, not calendar days, so the autocorrelations and
  the L = 5 and L = 7 statistics of those rows are indicative only.
- The {n_cvar} CVaR days are every third test day, so lag k there is 3k calendar days (4 days across the two
  dropped DST days), and L = 5 and 7 reach back 15 and 21 days.
- Even the full sequence of {n_days} days skips the two DST days.
- S vs EV (original) is zero on 350 of {n_days} days and S vs D (recentred) on 336, so the normal approximation is
  weak for those rows.
""")


# ---------------------------------------------------------------- Part C: forecast and scenario scores

error = actual - forecast
c1_rows = [[season, int(m.sum()), dkk(np.abs(error[m]).mean()), dkk(np.sqrt((error[m] ** 2).mean()))]
           for season, m in masks.items()]

# Naive forecast: the actual price of the same hour on the previous calendar
# day. It needs that day in the file.
position = {d: i for i, d in enumerate(date_strings)}
previous = [(d - pd.Timedelta(days=1)).strftime("%Y-%m-%d") for d in dates]
has_previous = np.array([p in position for p in previous])
no_previous = [d for d, ok in zip(date_strings, has_previous) if not ok]
naive = np.full_like(actual, np.nan)
naive[has_previous] = actual[[position[p] for p, ok in zip(previous, has_previous) if ok]]
naive_error = actual - naive
c2_rows = []
for season, m in masks.items():
    m = m & has_previous
    c2_rows.append([season, int(m.sum()), dkk(np.abs(naive_error[m]).mean()), dkk(np.sqrt((naive_error[m] ** 2).mean())),
                    dkk(np.abs(error[m]).mean()), dkk(np.sqrt((error[m] ** 2).mean())),
                    r4(np.abs(error[m]).mean() / np.abs(naive_error[m]).mean())])

# Multivariate DM: one loss differential per day, naive minus LightGBM, so positive means LightGBM is more accurate
loss_diff = (np.abs(naive_error).sum(axis=1) - np.abs(error).sum(axis=1))[has_previous]
gamma = autocovariances(loss_diff, max(ACF_LAGS))
c3_acf = [[r4(a) for a in gamma[1:] / gamma[0]]]
c3_rows = []
for lag in LAGS:
    dm, _, long_run = dm_uniform(loss_diff, lag)
    c3_rows.append([lag, dkk(long_run), r4(dm), "n/a" if np.isnan(dm) else r4(1 - stats.norm.cdf(dm)),
                    "yes" if long_run <= 0 else "no"])


def scenario_scores(scen_all):
    """Per day and hour: inside the 10th-90th percentile interval, and CRPS in the energy form."""
    low, high = np.percentile(scen_all, [10, 90], axis=1)
    inside = (actual >= low) & (actual <= high)
    ordered = np.sort(scen_all, axis=1)
    weights = 2 * np.arange(n_scen) - n_scen + 1                    # sum_{i<j} |x_i - x_j| = sum_i w_i x_(i)
    pair_sum = 2 * np.tensordot(weights, ordered, axes=(0, 1))      # sum over all ordered pairs (s, s')
    crps = np.abs(scen_all - actual[:, None, :]).mean(axis=1) - pair_sum / (2 * n_scen ** 2)
    return inside, crps, high - low


# The sorted formula for the pair term against the direct double sum, on one day
direct = np.abs(scenarios[0][:, None, :] - scenarios[0][None, :, :]).sum(axis=(0, 1)) / (2 * n_scen ** 2)
assert np.allclose(np.abs(scenarios[0] - actual[0]).mean(axis=0) - direct, scenario_scores(scenarios)[1][0])
c4_rows = []
for run, scen_all in [("original", scenarios), ("recentred", scenarios_recentred)]:
    inside, crps, width = scenario_scores(scen_all)
    for season, m in masks.items():
        c4_rows.append([run, season, int(m.sum()), r4(inside[m].mean()), dkk(crps[m].mean()), dkk(width[m].mean())])

out.append(f"""## Part C: forecast and scenario results on the test period

What is here: `scenarios_test.npz` holds the actual prices, the point forecast and the 100 scenarios for the
{n_days} test days. That is enough for C1, C4 and most of C2 and C3. The scripts that produced the thesis numbers
(`04_evaluate_forecast.py`, `07_evaluate_scenarios.py`, `scenario_tools.py`) are not on this PC, so the numbers
below are computed here with the formulas stated and cannot be compared with how those scripts compute them.
Prices are DKK/MWh. All {n_days} x 24 hours get equal weight.

### C1 point forecast

{table(["season", "days", "MAE", "RMSE"], c1_rows)}

Source: `actual` and `forecast` in `scenarios_test.npz`. Same numbers as Part 1 of `report.md` (177.2 and 293.1
overall). That the forecast is the daily recalibrated LightGBM model is taken from the brief and `README.md`; the
model code is not on this PC.

### C2 seasonal naive forecast (price 24 hours earlier)

The naive forecast for a day is the actual price of the same hour on the previous calendar day, taken from
`actual` in `scenarios_test.npz`. **It cannot be computed here for {len(no_previous)} of the {n_days} days**
({", ".join(no_previous)}): the day before the first test day (2024-09-30) and the two dropped DST days
(2024-10-27, 2025-03-30) are not in the file. File needed: the hourly DK1 day-ahead prices
(`data/` Elspotprices parquet or `features.parquet`), and for the two days after a DST day a decision on how
"24 hours earlier" is defined against a 25- or 23-hour day. The table covers the other {int(has_previous.sum())}
days, with the point forecast on the same days next to it.

{table(["season", "days", "MAE naive", "RMSE naive", "MAE point forecast", "RMSE point forecast",
        "MAE point forecast / MAE naive"], c2_rows)}

### C3 multivariate Diebold-Mariano, point forecast vs naive

One loss differential per day: `sum_h |error naive| - sum_h |error point forecast|` over the 24 hours, so a
positive value means the point forecast is more accurate that day. H0: the point forecast is not more accurate
(mean differential <= 0). One-sided p-value `1 - Phi(DM)`. Statistic and long-run variance as in B7.
N = {len(loss_diff)} days (the {len(no_previous)} days of C2 are missing, so the sequence has three gaps and the
lags are lags in that sequence). Mean differential {dkk(loss_diff.mean())} DKK/MWh summed over the day, which is
{dkk(loss_diff.mean() / 24)} per hour.

{table(["L", "long-run variance V", "DM", "one-sided p", "variance zero or negative"], c3_rows)}

Autocorrelation of the daily loss differential (95% band under no autocorrelation: +-{r4(1.96 / np.sqrt(len(loss_diff)))}):

{table([f"lag {k}" for k in ACF_LAGS], c3_acf)}

### C4 coverage of the 80% scenario interval and CRPS

- Interval: 10th to 90th percentile of the 100 scenarios per day and hour, `numpy.percentile` with its default
  linear interpolation. Coverage is the share of the day-hours with the actual price inside, ends included.
- CRPS per day and hour in the energy form:
  `(1/S) * sum_s |x_s - y| - (1 / (2 S^2)) * sum_s sum_s' |x_s - x_s'|`, with S = 100. So the first term uses
  1/S and the spread term uses 1/(2 S^2), over all S^2 ordered pairs including s = s'. The table gives the mean
  over day-hours.
- **How the thesis numbers were computed can't be checked here.** The scoring functions are in
  `scenario_tools.py`, used by `07_evaluate_scenarios.py` and `04b_select_library_start.py`, and none of them is
  on this PC. If they use the other common spread weight, 1 / (2 S (S - 1)), or another percentile rule, the
  numbers will differ slightly from the ones below. Files needed: `scenario_tools.py` and
  `07_evaluate_scenarios.py`.
- Recentred scenarios: `run_tools.recentre`, the shift used by the recentred run. It moves all scenarios of an
  hour by the same amount, so the interval width and the spread term are unchanged.

{table(["scenarios", "season", "days", "coverage of the 80% interval", "CRPS", "mean interval width"], c4_rows)}

Source: `scenarios`, `actual` and `forecast` in `scenarios_test.npz`.
""")


# ---------------------------------------------------------------- closing list

out.append(f"""## Part A: where the code differs from the thesis claims

1. **A4, always-accepted bids.** They get an unlimited price (+inf for a purchase, -inf for a sale), not the
   extreme price of the allowed range. The range edges are only used when a solution is passed as a MIP start.
   Never-accepted bids also get a price (-inf / +inf) besides quantity 0.
2. **A6, imbalance price switch.** The code is not on this PC. The README says 12:00 on 2025-03-04, but in the
   saved file the values change character from hour {int(first_clean["hour"])} on that day (last value of the
   first kind: hour {int(last_noisy["hour"])}). Check `08_imbalance_prices.py` for the exact hour and time zone.
3. **A11 / B7, Diebold-Mariano.** No existing script uses the Diebold and Mariano (1995) variance. Step 10 uses
   the sample standard deviation with divisor N - 1 and no autocorrelation term; 13 and 16 add a Newey-West
   (Bartlett) variance. `14_build_report.py` computes nothing. L = 0 of the 1995 estimator is the step 10 number
   times sqrt(N / (N - 1)), not the same number.
4. **A7, every third day.** Every third test day by position, not every third calendar day: the gap is 4 calendar
   days across each dropped DST day.
5. **A8 / A9.** Full cycles and simultaneous hours of the stochastic strategies are on the repaired schedule, not
   the cleared one. They only differ on the 4 repaired CVaR days. `simultaneous_scenario_hours` counts in-sample
   (hour, scenario) pairs of the solver's solution and is a different quantity from `simultaneous_hours`.
6. **B1, the kappa = 0.5 sentence.** The numbers hold for the mean of the {k10} worst of the {n_cvar} days,
   against S risk-neutral, and for both alpha values. The thesis sentence names neither the baseline nor alpha.

Matches without remarks: A2, A3, A5, A10. Not checkable on this PC: the hour index and time zone in A1 and the
switch hour in A6.
""")

path = DIAG_DIR / "thesis_checks.md"
path.write_text("\n".join(out), encoding="utf-8")
print(f"wrote {path} ({len(path.read_text(encoding='utf-8').splitlines())} lines)")
