# Thesis checks

Test period 2024-10-01 to 2025-09-30, 363 days. Written by `ml/diagnostics/18_thesis_checks.py`
from saved files only: `ml/output/scenarios_test.npz`, `ml/output/imbalance_prices_test.parquet`, the day files
in `ml/output/optimization_days/` (original run, 363 risk-neutral days and 121 CVaR days) and in
`ml/output/diagnostics/optimization_days_demeaned/` (recentred run, 363 days). Nothing was solved and no
existing file was changed. All amounts are DKK. Seasons as in the earlier diagnostics: Nov-Feb
(120 days) and Mar-Oct (243 days, which is October 2024 plus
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

- **Hour index and time zone: can't check here.** `scenarios_test.npz` holds `dates` (363 strings), `actual`
  and `forecast` (363 x 24) and `scenarios` (363 x 100 x 24) with no hour labels, and the scripts
  that build it (`01_build_features.py`, `06_scenarios.py`) are not on this PC. The optimization code never uses a
  clock time, only positions 0-23. Files needed: `01_build_features.py` and `06_scenarios.py`.
- What is here points to Danish local time (CET/CEST) with position 0 = 00:00-01:00, without proving it:
  `config.py` says "All dates are Danish delivery dates"; `README.md` says days with 23 or 25 hours are dropped,
  and a day only has 23 or 25 hours in local time; `imbalance_prices_test.parquet` has an explicit `hour` column
  0-23 that `optimization_runs.load_inputs` lines up with the array positions. Two checks on the data:
  the midday low of the mean actual price is at position 14 in May-Aug and position 13 in
  Nov-Feb (`actual` in `scenarios_test.npz`), which fits local clock time; and the correlation between the day-ahead price at position t+k and
  the imbalance price at `hour` t is highest at k = 0 (0.3367, against 0.3087 at
  k = -1 and 0.3170 at k = +1), so the two files use the same hour numbering.
- **DST days: matches.** The days between 2024-10-01 and 2025-09-30 that are missing from
  `dates` in `scenarios_test.npz` are exactly 2024-10-27 and 2025-03-30, the two clock-change days
  (25 and 23 hours). `README.md`: "Daylight-saving days (23 or 25 hours) are dropped, so every day has 24 hours.
  In the test period this removes 2024-10-27 and 2025-03-30." So 365 - 2 = 363. The code that drops them
  (step 1) is not on this PC.

### A2 battery

**Matches.** `config.py`: `ETA_C = 0.9`, `ETA_D = 0.9`, `P_BAR = 1.0`, `E_BAR = 2.0`,
`E_INIT = 1.0`. `battery_models.add_battery` sets `e[t] == previous + ETA_C * c[t] - d[t] / ETA_D` with
`e_0 = E_INIT`, bounds `0 <= e <= E_BAR`, and `e[T - 1] >= E_INIT`. It is called by `solve_dispatch` (PF, D, EV
and each wait-and-see LP), by `solve_bidding` once per scenario (risk-neutral, CVaR^max and CVaR-constrained
MILPs) and by `repair`.

- In the MILPs the terminal constraint holds in each of the 100 scenarios. The position cleared on the actual
  prices is checked afterwards by `is_feasible` (same limits, tolerance 1e-6) and repaired if it fails.
- Check on the saved schedules (`*_rn_arrays.npz`, `*_cvar_arrays.npz`, 2,541 day schedules of PF, D,
  EV, S original, S recentred and the six CVaR configs): lowest end state 0.999999 MWh, state of charge
  between -0.000001 and 2.000001 MWh, largest hourly quantity 1.000000 MW.

### A3 bid prices, big-M, acceptance, ties

**Matches.** `battery_models.solve_bidding`:

- `pb`, `ps` have `lb = lam_min - DELTA`, `ub = lam_max + DELTA`, with `DELTA = 1.0` (`config.py`) and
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
- Saved bids of the original run (`S_RN_*` in `*_rn_arrays.npz`, 17,424 bids): 2,334 purchases at
  +inf and 1,538 sales at -inf with a quantity (always accepted); 432 purchases at -inf and
  496 sales at +inf (never accepted), of which 0 have a quantity other than 0;
  3,116 purchases and 3,536 sales at a finite price, every one of them at the midpoint
  (checked). Only 367 of those purchases and 27 of those
  sales have a quantity; these are the price-dependent bids. The rest are bids where the solver set the quantity
  to 0 itself, so their price does not matter.

### A5 repair objective

**Matches; t starts at 1.** `battery_models.repair`:
`gp.quicksum((1 + EPSILON * (t + 1)) * (g_plus[t] + g_minus[t]) for t in range(T))` with `EPSILON = 0.0001`
(`config.py`). The loop index runs 0-23, so the weight is `1 + eps * t` for t = 1..24.

### A6 imbalance prices

**Can't check here.** `08_imbalance_prices.py` is not on this PC, so the switch hour in the code cannot be given.
File needed: `08_imbalance_prices.py`. What is here:

- `README.md`: "`RegulatingBalancePowerdata` (hourly) up to and including 2025-03-04 12:00 Danish time, then
  `ImbalancePrice` (15-minute), averaged to hourly."
- `imbalance_prices_test.parquet` changes character at a different hour. Up to and including
  2025-03-04 hour 9, 90.2% of the values sit within
  0.0001 of a 2-decimal number without being one, the pattern of a single-precision number (the rest happen to
  be exact). From 2025-03-04 hour 10 on, no value does: they are exact
  2-decimal numbers or averages of four of them. So in the saved file the first hour from the second source looks like
  **hour 10 (10:00-11:00) on
  2025-03-04**, two hours before the 12:00 in the README. This is read from the stored
  numbers, not from the code.

| date | hour | imbalance_price as stored |
|---|---|---|
| 2025-03-04 | 8 | 3000.76001 |
| 2025-03-04 | 9 | 456.709991 |
| 2025-03-04 | 10 | -8.43 |
| 2025-03-04 | 11 | -10.07 |
| 2025-03-04 | 12 | -49.98 |
| 2025-03-04 | 13 | -34.53 |

### A7 CVaR

**Matches.**

- `optimization_runs.run_cvar_day`: `theta = cvar_rn + kappa * (cvar_max - cvar_rn)`. The saved `theta` column
  equals this from the saved `cvar_rn` and `cvar_max` on all 726 rows (largest difference
  0.0e+00). `cvar_rn` is the CVaR of the risk-neutral incumbent's scenario profits and `cvar_max` is the
  CVaR reached by the CVaR^max incumbent (not its bound).
- `config.py`: `ALPHAS = [0.1, 0.2]`, `KAPPAS = [0.25, 0.5, 1.0]`.
- Two MIP starts for the constrained problem: `start=[rn_start, mx["start"]]`, the risk-neutral bids and the
  CVaR^max bids. CVaR^max itself gets one start, the risk-neutral bids.
- Every third day: `09_optimize_days.py` uses `range(0, len(dates), CVAR_DAY_STEP)` with `CVAR_DAY_STEP = 3`, so
  positions 0, 3, 6, ... in the list of 363 test days. First day 2024-10-01, offset 0, last day
  2025-09-28, 121 days. The step counts test days, not calendar days, so across the two dropped DST
  days the calendar gap is 4 days (2024-10-25 to 2024-10-29; 2025-03-28 to 2025-04-01).

### A8 full cycles

**Matches.** `battery_models.full_cycles`: `np.sum(d) / ETA_D / E_BAR`. Step 10 (`strategy_stats`) reports the
mean of the saved `full_cycles` column over days. For the stochastic strategy `realize_stochastic` calls
`full_cycles(d)` with `d` the physical dispatch **after repair**, which equals the cleared schedule on days
without repair. The saved column equals `sum(d) / 0.9 / 2` from the saved hourly arrays on every day and
configuration (largest difference 0.0e+00). The risk-neutral bids were never repaired, so there the two
schedules are the same. The four repaired CVaR days:

| config | date | cycles of the cleared schedule | cycles of the repaired schedule | saved full_cycles |
|---|---|---|---|---|
| S a=0.10 k=1.00 | 2024-10-25 | 0.0000 | 0.0000 | 0.0000 |
| S a=0.10 k=1.00 | 2024-12-04 | 1.3487 | 1.2546 | 1.2546 |
| S a=0.20 k=1.00 | 2024-12-04 | 1.3543 | 1.3043 | 1.3043 |
| S a=0.20 k=1.00 | 2025-01-15 | 0.0000 | 0.0000 | 0.0000 |

### A9 simultaneous hours

- `simultaneous_hours` (per day, `battery_models.simultaneous_hours`): the number of hours with `c_t > 1e-6` and
  `d_t > 1e-6`. For PF, D and EV it is counted on the LP schedule. For the stochastic strategies it is counted on
  the **physical dispatch after repair** (`realize_stochastic`). The day files also hold
  `simultaneous_hours_cleared`, the same count on the cleared position, but step 10 does not use it. The summary
  CSVs give the **sum over days** (`strategy_stats`). The saved column equals the count from the saved arrays on
  every day and configuration (total difference 0). For S risk-neutral cleared and physical are
  the same: 200 and 200 hours over 363 days.
- `simultaneous_scenario_hours` (per MILP, `solve_bidding`): the number of (hour, scenario) pairs, out of
  24 x 100, where the solver's in-sample accepted quantities satisfy `yb > 1e-6` and `ys > 1e-6`. It is counted on
  the solver's solution before post-processing and has nothing to do with the actual prices. The summary CSVs
  give the sum over days (`stochastic_stats`). In `summary_cvar.csv` the S RN row is empty for this column,
  because `stochastic_stats` is only applied to the CVaR rows there.

### A10 normalization

**Matches.** `10_summarize.py`: `relative_to_D = daily.sum() / total_d` with `total_d = daily["D"].sum()`; the
CVaR part divides by `cvar_daily["D"].sum()` over the 121 CVaR days. VSS, EVPI and the realized differences
are sums divided by the same total. For S risk-neutral: ratio of totals 0.9721
(`summary_rn.csv`: 0.9721); the mean of the daily ratios would be
0.9413 (day files).

### A11 Diebold-Mariano in the existing scripts

- **`10_summarize.py`, `diebold_mariano(profit_a, profit_b)`:** `diff = profit_b - profit_a`;
  `dm = diff.mean() / diff.std(ddof=1) * sqrt(N)`; `p = 2 * (1 - norm.cdf(abs(dm)))`. Sign: called as
  `diebold_mariano(daily[a], daily[b])` for "b vs a", so the difference is S minus D (or S minus EV, CVaR config
  minus D) and a negative DM means the first-named strategy earns less. Variance: the sample variance with
  divisor N - 1, no autocorrelation term. p-value: two-sided, standard normal. It runs S RN vs D, S RN vs EV and
  each CVaR config vs D. The autocorrelations it prints use `pandas.Series.autocorr`.
- **`14_build_report.py`** only joins the report fragments and computes no statistic. The numbers in Part 4 of
  `report.md` come from **`13_dm_hac.py`**: `original_dm` is the step 10 formula; `newey_west_dm` uses
  `V = gamma_0 + 2 * sum_{k=1..L} (1 - k / (L + 1)) * gamma_k` with `gamma_k` demeaned with the sample mean and
  divided by N, `DM = mean / sqrt(V / N)`, two-sided normal p-value. L is
  `floor(4 * (N / 100)^(2/9))` = 5, and 7 as a second value. Same sign convention.
- **`16_demeaned_summary.py`** uses `run_tools.original_dm` (step 10 formula; returns n/a for fewer than 3 days or
  zero variance) and `run_tools.newey_west_dm` (as in 13, with L = 5; L is cut to N - 2 if needed; returns n/a if
  V <= 0). Difference is S minus D, two-sided normal p-value.
- None of the three uses the uniform window of Diebold and Mariano (1995). The existing "original" statistic
  divides by N - 1 where the autocovariance at lag 0 divides by N (see B7).

## Part B: numbers for the results section

### B1 risk aversion on the 121 CVaR days

Sources: realized profit from the `profit` column of `*_rn.parquet` (D, EV, S RN) and `*_cvar.parquet` (CVaR
configs) on the 121 CVaR days. Solver, repair and imbalance columns from the same files (`time_limit_hit`,
`milp_gap`, `repair_needed`, `deviation_volume`, `imbalance_result`); they reproduce `summary_cvar.csv`. D and EV
are LPs without repair, so they have no row in the second table. Total deterministic profit on these days:
143,542.02.

- **Realized CVaR at alpha** is the Rockafellar-Uryasev value of the 121 daily profits with equal weights,
  the same formula as `battery_models.cvar` uses in-sample. alpha x 121 is not a whole number
  (12.1 and 24.2 days). The formula handles this by giving the day at the boundary
  a fractional weight: for alpha = 0.10 it is (sum of the 12 worst days + 0.1 x the 13th worst) / 12.1, and for
  alpha = 0.20 it is (sum of the 24 worst + 0.2 x the 25th worst) / 24.2.
- **Mean of the worst 10% of days** is the plain mean of the 12 worst days (121 x 0.10 rounded down).
- **Mean in-sample CVaR** is the mean over the 121 days of the CVaR over that day's 100 scenario profits.
  CVaR configs: `in_sample_cvar` in `*_cvar.parquet`. S RN: `cvar_rn` in the CVaR^max rows of `*_cvar.parquet`.
  D and EV: computed here from the saved schedules (`D_c`, `D_d`, `EV_c`, `EV_d` in `*_rn_arrays.npz`) on the
  scenarios in `scenarios_test.npz`. It measures the spread within a day, so it is not the same quantity as the
  realized CVaR across days.
- Gaps are ratios (0.0010 = 0.1%). `battery_models.solve_bidding` saves Gurobi's `MIPGap`,
  `|bound - incumbent| / |incumbent|`, which becomes very large when the incumbent is close to zero. That is
  where the maximum gaps above 1 come from.

#### alpha = 0.10

| strategy | total realized profit | ratio to D | ratio to S RN | mean daily profit | realized CVaR at 0.10 | mean of the worst 10% of days (12 days) | days with negative profit | mean in-sample CVaR at 0.10 |
|---|---|---|---|---|---|---|---|---|
| D | 143,542.02 | 1.0000 | 1.0198 | 1,186.30 | 16.07 | 14.43 | 4 | 389.56 |
| EV | 140,776.86 | 0.9807 | 1.0001 | 1,163.45 | -21.42 | -23.38 | 6 | 347.19 |
| S RN | 140,760.00 | 0.9806 | 1.0000 | 1,163.31 | -21.42 | -23.38 | 6 | 355.27 |
| S a=0.10 k=0.25 | 140,940.12 | 0.9819 | 1.0013 | 1,164.79 | -5.20 | -6.85 | 5 | 385.18 |
| S a=0.10 k=0.50 | 139,085.68 | 0.9690 | 0.9881 | 1,149.47 | 3.30 | 2.31 | 3 | 414.52 |
| S a=0.10 k=1.00 | 127,462.34 | 0.8880 | 0.9055 | 1,053.41 | -42.01 | -42.51 | 6 | 472.13 |

| strategy | time-limit share | median gap | max gap | days repaired | deviation volume (MWh) | net imbalance result |
|---|---|---|---|---|---|---|
| S RN | 0.2231 | 0.0009 | 0.1999 | 0 | 0.0000 | 0.00 |
| S a=0.10 k=0.25 | 0.3554 | 0.0010 | 0.2938 | 0 | 0.0000 | 0.00 |
| S a=0.10 k=0.50 | 0.4793 | 0.0010 | 0.4310 | 0 | 0.0000 | 0.00 |
| S a=0.10 k=1.00 | 0.8182 | 0.0381 | 1001.9841 | 2 | 0.1694 | -339.58 |

#### alpha = 0.20

| strategy | total realized profit | ratio to D | ratio to S RN | mean daily profit | realized CVaR at 0.20 | mean of the worst 10% of days (12 days) | days with negative profit | mean in-sample CVaR at 0.20 |
|---|---|---|---|---|---|---|---|---|
| D | 143,542.02 | 1.0000 | 1.0198 | 1,186.30 | 139.02 | 14.43 | 4 | 518.68 |
| EV | 140,776.86 | 0.9807 | 1.0001 | 1,163.45 | 130.43 | -23.38 | 6 | 483.60 |
| S RN | 140,760.00 | 0.9806 | 1.0000 | 1,163.31 | 130.41 | -23.38 | 6 | 489.10 |
| S a=0.20 k=0.25 | 140,373.35 | 0.9779 | 0.9973 | 1,160.11 | 114.35 | -36.05 | 6 | 510.55 |
| S a=0.20 k=0.50 | 140,407.78 | 0.9782 | 0.9975 | 1,160.39 | 141.46 | 2.19 | 3 | 527.95 |
| S a=0.20 k=1.00 | 133,473.32 | 0.9299 | 0.9482 | 1,103.09 | 103.03 | -4.09 | 5 | 564.30 |

| strategy | time-limit share | median gap | max gap | days repaired | deviation volume (MWh) | net imbalance result |
|---|---|---|---|---|---|---|
| S RN | 0.2231 | 0.0009 | 0.1999 | 0 | 0.0000 | 0.00 |
| S a=0.20 k=0.25 | 0.3719 | 0.0010 | 0.2999 | 0 | 0.0000 | 0.00 |
| S a=0.20 k=0.50 | 0.4380 | 0.0010 | 0.4072 | 0 | 0.0000 | 0.00 |
| S a=0.20 k=1.00 | 0.7438 | 0.0246 | 37.0197 | 2 | 0.0900 | -136.78 |

#### The two sentences in the thesis

| strategy | mean of the 12 worst days | mean of the 13 worst days | realized CVaR at 0.10 | realized CVaR at 0.20 | worst day | days with negative profit |
|---|---|---|---|---|---|---|
| D | 14.43 | 29.73 | 16.07 | 139.02 | -378.68 | 4 |
| EV | -23.38 | -5.11 | -21.42 | 130.43 | -331.37 | 6 |
| S RN | -23.38 | -5.13 | -21.42 | 130.41 | -331.37 | 6 |
| S a=0.10 k=0.25 | -6.85 | 8.53 | -5.20 | 140.40 | -321.23 | 5 |
| S a=0.10 k=0.50 | 2.31 | 11.54 | 3.30 | 134.05 | -310.61 | 3 |
| S a=0.10 k=1.00 | -42.51 | -37.88 | -42.01 | 48.78 | -241.51 | 6 |
| S a=0.20 k=0.25 | -36.05 | -22.28 | -34.57 | 114.35 | -323.41 | 6 |
| S a=0.20 k=0.50 | 2.19 | 13.22 | 3.37 | 141.46 | -313.29 | 3 |
| S a=0.20 k=1.00 | -4.09 | 6.06 | -3.00 | 103.03 | -248.04 | 5 |

Source: daily `profit` in the day files, 121 CVaR days.

**"With kappa = 0.5, the mean of the worst 10% of days rises from -23 to +2 DKK and the number of days with
negative profit falls from 6 to 3."** The numbers are found, with these definitions:

- Baseline: **S risk-neutral** on the 121 CVaR days: -23.38 and
  6 days. EV gives the same two numbers. D does not
  (14.43, 4 days).
- Config: **both kappa = 0.5 configs** fit. alpha = 0.10: 2.31 and
  3 days. alpha = 0.20: 2.19
  and 3 days.
- "Worst 10%" has to mean the 12 worst days. With 13 days or with the Rockafellar-Uryasev value the
  numbers are different (table above), for example -21.42 to
  3.30 for alpha = 0.10.
- The sentence should name the baseline and alpha. Against D the same configs lower the mean of the 12 worst
  days (from 14.43).

**"kappa = 1 gives no clear gain in the realized tail."** Supported, with one exception to mention:

- alpha = 0.10, kappa = 1: mean of the 12 worst days -42.51
  against -23.38 for S RN (worse); 6
  negative days against 6 (same).
- alpha = 0.20, kappa = 1: realized CVaR at 0.20 103.03 against
  130.41 (worse); mean of the 12 worst days
  -4.09 against -23.38 (better);
  5 negative days against 6.
- The single worst day is better with kappa = 1 in both cases (-241.51 and
  -248.04 against -331.37).
- Both kappa = 1 configs give up mean profit (1,053.41 and
  1,103.09 per day against 1,163.31), are the only configs
  with repaired days, and stop at the time limit on most days (tables above).

### B2 risk-return frontier

Figures: `ml/output/diagnostics/risk_return_frontier.pdf` and `risk_return_frontier.png`. One panel per alpha.

- Filled markers (realized): x is the realized CVaR at that alpha over the 121 days, y is the mean realized
  daily profit, both as in B1. The line joins kappa = 0 (S risk-neutral), 0.25, 0.5 and 1. D is a square and EV a
  triangle. S RN and EV lie almost on top of each other.
- Open markers (in-sample): x is the mean in-sample CVaR of B1, y is the mean in-sample expected profit over the
  121 days (`in_sample_expected` in the day files; for D and EV the mean scenario profit of the saved
  schedule). The y value of the in-sample set is my choice, since the brief only fixes its x value. The in-sample
  CVaR is a within-day quantity and the realized CVaR an across-day quantity, so the two sets share the axes but
  not the definition.

The plotted values:

| alpha | point | realized CVaR | mean realized daily profit | mean in-sample CVaR | mean in-sample expected profit |
|---|---|---|---|---|---|
| 0.10 | D | 16.07 | 1,186.30 | 389.56 | 1,081.27 |
| 0.10 | EV | -21.42 | 1,163.45 | 347.19 | 1,109.18 |
| 0.10 | S, kappa = 0 | -21.42 | 1,163.31 | 355.27 | 1,112.69 |
| 0.10 | S, kappa = 0.25 | -5.20 | 1,164.79 | 385.18 | 1,104.45 |
| 0.10 | S, kappa = 0.5 | 3.30 | 1,149.47 | 414.52 | 1,091.99 |
| 0.10 | S, kappa = 1 | -42.01 | 1,053.41 | 472.13 | 992.50 |
| 0.20 | D | 139.02 | 1,186.30 | 518.68 | 1,081.27 |
| 0.20 | EV | 130.43 | 1,163.45 | 483.60 | 1,109.18 |
| 0.20 | S, kappa = 0 | 130.41 | 1,163.31 | 489.10 | 1,112.69 |
| 0.20 | S, kappa = 0.25 | 114.35 | 1,160.11 | 510.55 | 1,106.59 |
| 0.20 | S, kappa = 0.5 | 141.46 | 1,160.39 | 527.95 | 1,098.40 |
| 0.20 | S, kappa = 1 | 103.03 | 1,103.09 | 564.30 | 1,039.20 |

### B3 price-dependent bids, original and recentred run

A bid is price-dependent if it has a quantity and is accepted in some but not all of the 100 scenarios, as in
`battery_models.canonical_bids`. Acceptance is recomputed with the rule of `battery_models.clear` on the
scenarios each run was solved with: `scenarios_test.npz` for the original run, and the same scenarios shifted by
`run_tools.recentre` for the recentred run. The result matches the price-dependent flags saved in every day file.
"Cleared on the actual price" means the saved cleared quantity (`S_RN_c_hat`, `S_RN_d_hat`) is above 1e-6.
Quantities in MW. 363 days x 24 hours x 2 sides = 17,424 bids per run.

| run | side | price-dependent bids | mean quantity (MW) | median share of scenarios accepting | cleared on the actual price |
|---|---|---|---|---|---|
| original | buy | 367 | 0.6413 | 0.0200 | 3 |
| original | sell | 27 | 0.6911 | 0.9900 | 18 |
| original | both | 394 | 0.6447 | 0.0200 | 21 |
| recentred | buy | 438 | 0.6303 | 0.0200 | 8 |
| recentred | sell | 37 | 0.7214 | 0.9600 | 20 |
| recentred | both | 475 | 0.6374 | 0.0200 | 28 |

Sources: `S_RN_*` in `optimization_days/*_rn_arrays.npz` (original) and
`diagnostics/optimization_days_demeaned/*_rn_arrays.npz` (recentred). The original rows reproduce Part 2a of
`report.md` (367 and 27 bids, 3 and 18 cleared) and the recentred totals reproduce `demeaned_summary.md` (438 and
37 bids, 28 cleared).

### B4 recentred S vs D by season and MILP status

Difference is profit S recentred minus profit D per day. "Either MILP at the time limit" is the group of
`demeaned_summary.md`: the recentred or the original risk-neutral MILP did not reach the 0.1% gap.

| group | season | days | sum S - D | mean S - D per day | sum D | S / D | days S > D | days S < D |
|---|---|---|---|---|---|---|---|---|
| all 363 days | all | 363 | -1,101.07 | -3.03 | 443,517.82 | 0.9975 | 7 | 20 |
| all 363 days | Nov-Feb | 120 | -862.66 | -7.19 | 86,346.93 | 0.9900 | 3 | 12 |
| all 363 days | Mar-Oct | 243 | -238.41 | -0.98 | 357,170.89 | 0.9993 | 4 | 8 |
| either MILP at the time limit | all | 111 | -1,004.08 | -9.05 | 70,575.91 | 0.9858 | 4 | 14 |
| either MILP at the time limit | Nov-Feb | 94 | -833.56 | -8.87 | 53,105.60 | 0.9843 | 3 | 11 |
| either MILP at the time limit | Mar-Oct | 17 | -170.52 | -10.03 | 17,470.31 | 0.9902 | 1 | 3 |
| recentred MILP at the time limit | all | 109 | -1,004.08 | -9.21 | 70,317.05 | 0.9857 | 4 | 14 |
| recentred MILP at the time limit | Nov-Feb | 92 | -833.56 | -9.06 | 52,846.74 | 0.9842 | 3 | 11 |
| recentred MILP at the time limit | Mar-Oct | 17 | -170.52 | -10.03 | 17,470.31 | 0.9902 | 1 | 3 |
| both MILPs optimal | all | 252 | -96.99 | -0.38 | 372,941.91 | 0.9997 | 3 | 6 |
| both MILPs optimal | Nov-Feb | 26 | -29.10 | -1.12 | 33,241.33 | 0.9991 | 0 | 1 |
| both MILPs optimal | Mar-Oct | 226 | -67.89 | -0.30 | 339,700.58 | 0.9998 | 3 | 5 |

Sources: `profit` and `milp_status` in `diagnostics/optimization_days_demeaned/*_rn.parquet`, `milp_status` in
`optimization_days/*_rn.parquet`. The "all" rows of the first three groups reproduce `demeaned_summary.md`
(-1,101.07 on 363 days, -1,004.08 on 111 days; 109 recentred time-limit days). The 111-day and 109-day groups
have the same sums because S equals D on the 2 days where only the original MILP hit the time limit.

### B5 full cycles per day and simultaneous charge/discharge hours

Full cycles per day is the mean over days of `sum_t d_t / eta_d / E_BAR`. Simultaneous hours is the sum over days
of the hours with `c_t > 1e-6` and `d_t > 1e-6`. Both are on the physical dispatch, after repair for the
stochastic strategies (A8, A9). Season sizes: 120 and 243 days
in the full year, 40 and 81 on the CVaR days.

All 363 days:

| strategy | days | full cycles per day, all | full cycles per day, Nov-Feb | full cycles per day, Mar-Oct | simultaneous hours, all | simultaneous hours, Nov-Feb | simultaneous hours, Mar-Oct |
|---|---|---|---|---|---|---|---|
| PF | 363 | 2.0038 | 1.5793 | 2.2135 | 247 | 5 | 242 |
| D | 363 | 1.7693 | 1.4818 | 1.9113 | 124 | 11 | 113 |
| EV original | 363 | 2.0813 | 1.9417 | 2.1502 | 200 | 16 | 184 |
| S original | 363 | 2.0772 | 1.9296 | 2.1500 | 200 | 16 | 184 |
| S recentred | 363 | 1.7629 | 1.4697 | 1.9077 | 123 | 11 | 112 |

The 121 CVaR days (the first five rows are the same strategies on these days, for comparison):

| strategy | days | full cycles per day, all | full cycles per day, Nov-Feb | full cycles per day, Mar-Oct | simultaneous hours, all | simultaneous hours, Nov-Feb | simultaneous hours, Mar-Oct |
|---|---|---|---|---|---|---|---|
| PF | 121 | 2.0584 | 1.6635 | 2.2534 | 90 | 5 | 85 |
| D | 121 | 1.7785 | 1.5224 | 1.9049 | 43 | 7 | 36 |
| EV original | 121 | 2.1043 | 1.9647 | 2.1733 | 74 | 9 | 65 |
| S original | 121 | 2.1039 | 1.9647 | 2.1726 | 74 | 9 | 65 |
| S recentred | 121 | 1.7730 | 1.5136 | 1.9010 | 43 | 7 | 36 |
| S a=0.10 k=0.25 | 121 | 1.9718 | 1.8120 | 2.0507 | 63 | 9 | 54 |
| S a=0.10 k=0.50 | 121 | 1.8646 | 1.6406 | 1.9752 | 49 | 6 | 43 |
| S a=0.10 k=1.00 | 121 | 1.4251 | 1.0767 | 1.5972 | 14 | 8 | 6 |
| S a=0.20 k=0.25 | 121 | 1.9993 | 1.8248 | 2.0855 | 65 | 9 | 56 |
| S a=0.20 k=0.50 | 121 | 1.9078 | 1.7078 | 2.0066 | 58 | 9 | 49 |
| S a=0.20 k=1.00 | 121 | 1.5414 | 1.2579 | 1.6814 | 17 | 7 | 10 |

Sources: `full_cycles` and `simultaneous_hours` in `optimization_days/*_rn.parquet`, `*_cvar.parquet` and
`diagnostics/optimization_days_demeaned/*_rn.parquet`. The "all" columns reproduce `summary_rn.csv` and
`summary_cvar.csv`. The EV of the recentred run is the D schedule on all 363 days (`demeaned_summary.md`), so
it has no row of its own.

### B6 realized distance to perfect foresight

Each ratio is a sum over the days of the row divided by the sum of D over the same days.

| season | days | sum PF | sum D | PF / D | sum(PF - D) / sum(D) | sum(PF - S original) / sum(D) | sum(PF - S recentred) / sum(D) |
|---|---|---|---|---|---|---|---|
| all | 363 | 533,890.67 | 443,517.82 | 1.2038 | 0.2038 | 0.2316 | 0.2062 |
| Nov-Feb | 120 | 134,084.85 | 86,346.93 | 1.5529 | 0.5529 | 0.6608 | 0.5629 |
| Mar-Oct | 243 | 399,805.82 | 357,170.89 | 1.1194 | 0.1194 | 0.1279 | 0.1200 |

Sources: `profit` in `optimization_days/*_rn.parquet` (PF, D, S original) and in
`diagnostics/optimization_days_demeaned/*_rn.parquet` (S recentred).

### B7 Diebold-Mariano with the Diebold and Mariano (1995) long-run variance

Daily difference is `profit B - profit A` for "B vs A", so a negative statistic means B earns less.
`DM = mean / sqrt(V / N)` with `V = gamma_0 + 2 * sum_{k=1..L} gamma_k` (uniform window, every lag weight 1),
`gamma_k = (1/N) * sum_t (d_t - mean)(d_(t-k) - mean)`. p-values are two-sided from the standard normal.
Computed by `dm_uniform` in `18_thesis_checks.py` from the `profit` column of the day files.

a), c), d), e): N, mean difference, statistic and p-value for L = 0, 5 and 7, and the variance flag.

| comparison | N | mean difference per day | DM L=0 | p L=0 | DM L=5 | p L=5 | DM L=7 | p L=7 | variance zero or negative |
|---|---|---|---|---|---|---|---|---|---|
| original, 363 days: S vs D | 363 | -34.07 | -3.3735 | 0.0007 | -2.4011 | 0.0163 | -2.2046 | 0.0275 | no |
| original, 363 days: EV vs D | 363 | -32.74 | -3.2533 | 0.0011 | -2.3610 | 0.0182 | -2.1765 | 0.0295 | no |
| original, 363 days: S vs EV | 363 | -1.33 | -1.4730 | 0.1408 | -1.0924 | 0.2747 | -1.0998 | 0.2714 | no |
| original, 291 optimally solved days: S vs D | 291 | -27.57 | -2.7514 | 0.0059 | -2.0995 | 0.0358 | -2.0212 | 0.0433 | no |
| recentred, 363 days: S vs D | 363 | -3.03 | -2.5254 | 0.0116 | -2.6843 | 0.0073 | -2.6426 | 0.0082 | no |
| recentred, 252 days both MILPs optimal: S vs D | 252 | -0.38 | -1.3816 | 0.1671 | -1.4373 | 0.1506 | -1.4621 | 0.1437 | no |
| recentred, 111 days either MILP at the time limit: S vs D | 111 | -9.05 | -2.3707 | 0.0178 | -3.0531 | 0.0023 | -3.5086 | 0.0005 | no |
| 121 CVaR days: S a=0.10 k=0.25 vs D | 121 | -21.50 | -1.6793 | 0.0931 | -1.3719 | 0.1701 | -1.6180 | 0.1057 | no |
| 121 CVaR days: S a=0.10 k=0.25 vs S RN | 121 | 1.49 | 0.1346 | 0.8929 | 1.1696 | 0.2422 | n/a | n/a | L=7: variance -4,043.27 <= 0 |
| 121 CVaR days: S a=0.10 k=0.50 vs D | 121 | -36.83 | -2.7682 | 0.0056 | -2.4207 | 0.0155 | -2.8952 | 0.0038 | no |
| 121 CVaR days: S a=0.10 k=0.50 vs S RN | 121 | -13.84 | -1.0671 | 0.2859 | -3.0557 | 0.0022 | n/a | n/a | L=7: variance -3,085.38 <= 0 |
| 121 CVaR days: S a=0.10 k=1.00 vs D | 121 | -132.89 | -5.2713 | 0.0000 | -3.4731 | 0.0005 | -3.4628 | 0.0005 | no |
| 121 CVaR days: S a=0.10 k=1.00 vs S RN | 121 | -109.90 | -5.1449 | 0.0000 | -3.8301 | 0.0001 | -3.7433 | 0.0002 | no |
| 121 CVaR days: S a=0.20 k=0.25 vs D | 121 | -26.19 | -1.4604 | 0.1442 | -1.9227 | 0.0545 | -2.4600 | 0.0139 | no |
| 121 CVaR days: S a=0.20 k=0.25 vs S RN | 121 | -3.20 | -0.4691 | 0.6390 | -0.6015 | 0.5475 | -0.5812 | 0.5611 | no |
| 121 CVaR days: S a=0.20 k=0.50 vs D | 121 | -25.90 | -2.0900 | 0.0366 | -2.2904 | 0.0220 | -2.6675 | 0.0076 | no |
| 121 CVaR days: S a=0.20 k=0.50 vs S RN | 121 | -2.91 | -0.2688 | 0.7881 | -0.5856 | 0.5582 | n/a | n/a | L=7: variance -1,619.53 <= 0 |
| 121 CVaR days: S a=0.20 k=1.00 vs D | 121 | -83.21 | -4.1831 | 0.0000 | -3.7613 | 0.0002 | -3.6600 | 0.0003 | no |
| 121 CVaR days: S a=0.20 k=1.00 vs S RN | 121 | -60.22 | -3.2905 | 0.0010 | -3.6977 | 0.0002 | -3.3312 | 0.0009 | no |

b) Autocorrelation of the daily differences, `rho_k = gamma_k / gamma_0` with the same `gamma_k` as above. Under
no autocorrelation a value lies within +-1.96 / sqrt(N) about 95% of the time: 0.1029 for
N = 363, 0.1782 for N = 121.

| comparison | lag 1 | lag 2 | lag 3 | lag 4 | lag 5 | lag 6 | lag 7 |
|---|---|---|---|---|---|---|---|
| original, 363 days: S vs D | 0.0644 | 0.1182 | 0.1103 | 0.0004 | 0.1937 | 0.0912 | 0.0925 |
| original, 363 days: EV vs D | 0.0669 | 0.1050 | 0.1028 | -0.0159 | 0.1906 | 0.0779 | 0.0899 |
| original, 363 days: S vs EV | -0.0060 | -0.0060 | -0.0060 | 0.4332 | -0.0061 | -0.0061 | -0.0061 |
| original, 291 optimally solved days: S vs D | 0.0356 | 0.1115 | 0.0892 | 0.0711 | 0.0514 | -0.0416 | 0.1095 |
| recentred, 363 days: S vs D | -0.0147 | -0.0183 | -0.0171 | 0.0081 | -0.0155 | 0.0314 | -0.0173 |
| recentred, 252 days both MILPs optimal: S vs D | -0.0076 | -0.0073 | -0.0077 | -0.0077 | -0.0077 | -0.0078 | -0.0078 |
| recentred, 111 days either MILP at the time limit: S vs D | -0.0467 | -0.0067 | -0.0444 | -0.0550 | -0.0457 | -0.0402 | -0.0330 |
| 121 CVaR days: S a=0.10 k=0.25 vs D | 0.1279 | 0.2093 | -0.0079 | -0.0317 | -0.0484 | -0.1746 | -0.0360 |
| 121 CVaR days: S a=0.10 k=0.25 vs S RN | 0.0612 | -0.0087 | -0.0926 | -0.1424 | -0.3109 | -0.0401 | -0.1031 |
| 121 CVaR days: S a=0.10 k=0.50 vs D | 0.1099 | 0.0864 | 0.0370 | 0.0059 | -0.0853 | -0.1657 | -0.0311 |
| 121 CVaR days: S a=0.10 k=0.50 vs S RN | 0.0163 | -0.0127 | -0.1449 | -0.1413 | -0.1563 | -0.0672 | -0.0696 |
| 121 CVaR days: S a=0.10 k=1.00 vs D | 0.1454 | 0.0926 | 0.2099 | 0.1357 | 0.0682 | -0.0045 | 0.0114 |
| 121 CVaR days: S a=0.10 k=1.00 vs S RN | 0.0167 | 0.0283 | 0.2151 | 0.0908 | 0.0512 | -0.0158 | 0.0582 |
| 121 CVaR days: S a=0.20 k=0.25 vs D | 0.0401 | 0.1709 | -0.1254 | -0.1743 | -0.1228 | -0.1472 | 0.0349 |
| 121 CVaR days: S a=0.20 k=0.25 vs S RN | 0.0671 | 0.0451 | -0.0579 | -0.2159 | -0.0342 | 0.0158 | 0.0059 |
| 121 CVaR days: S a=0.20 k=0.50 vs D | 0.0217 | 0.1456 | -0.0500 | -0.1556 | -0.0454 | -0.1789 | 0.0695 |
| 121 CVaR days: S a=0.20 k=0.50 vs S RN | 0.1012 | 0.0510 | -0.1187 | -0.1552 | -0.2729 | -0.0188 | -0.1436 |
| 121 CVaR days: S a=0.20 k=1.00 vs D | -0.0204 | -0.0082 | 0.1091 | -0.0038 | 0.0416 | -0.0828 | 0.1175 |
| 121 CVaR days: S a=0.20 k=1.00 vs S RN | -0.1362 | -0.0066 | 0.0949 | -0.0399 | -0.0162 | -0.0446 | 0.1366 |

e) Variance flags: the estimate is zero or negative for 121 CVaR days: S a=0.10 k=0.25 vs S RN; 121 CVaR days: S a=0.10 k=0.50 vs S RN; 121 CVaR days: S a=0.20 k=0.50 vs S RN. DM and p are n/a there.
The uniform window does not guarantee a positive estimate, which is why the check is needed.

**Does L = 0 reproduce the existing "DM original" numbers? Not exactly.** The existing statistic
(`10_summarize.diebold_mariano`, `13_dm_hac.original_dm`, `run_tools.original_dm`) uses the sample standard
deviation with divisor N - 1. `gamma_0` divides by N. So `DM(L=0) = DM original x sqrt(N / (N - 1))`, a
difference in the third decimal. The step 10 formula recomputed here reproduces the existing numbers to 4
decimals, and L = 0 divided by the factor gives them back:

| existing number | N | DM original as reported | step 10 formula recomputed | DM L=0 | L=0 minus reported | sqrt(N / (N - 1)) | DM L=0 / factor |
|---|---|---|---|---|---|---|---|
| report.md Part 4, S vs D | 363 | -3.3688 | -3.3688 | -3.3735 | -0.0046 | 1.0014 | -3.3688 |
| report.md Part 4, EV vs D | 363 | -3.2488 | -3.2488 | -3.2533 | -0.0045 | 1.0014 | -3.2488 |
| report.md Part 4, S vs EV | 363 | -1.4709 | -1.4709 | -1.4730 | -0.0020 | 1.0014 | -1.4709 |
| report.md Part 4, S vs D, optimally solved days | 291 | -2.7467 | -2.7467 | -2.7514 | -0.0047 | 1.0017 | -2.7467 |
| demeaned_summary.md, S recentred vs D | 363 | -2.5219 | -2.5219 | -2.5254 | -0.0035 | 1.0014 | -2.5219 |
| demeaned_summary.md, S recentred vs D: both MILPs optimal | 252 | -1.3789 | -1.3789 | -1.3816 | -0.0027 | 1.0020 | -1.3789 |
| demeaned_summary.md, S recentred vs D: either MILP at the time limit | 111 | -2.3600 | -2.3600 | -2.3707 | -0.0107 | 1.0045 | -2.3600 |

Sources: `ml/output/diagnostics/part4_dm.csv` (the table behind Part 4 of `report.md`) and the tables in
`demeaned_summary.md`.

Lags in filtered sequences:

- The 291, 252 and 111-day sets are not
  consecutive days. Their lags are lags in the filtered sequence, not calendar days, so the autocorrelations and
  the L = 5 and L = 7 statistics of those rows are indicative only.
- The 121 CVaR days are every third test day, so lag k there is 3k calendar days (4 days across the two
  dropped DST days), and L = 5 and 7 reach back 15 and 21 days.
- Even the full sequence of 363 days skips the two DST days.
- S vs EV (original) is zero on 350 of 363 days and S vs D (recentred) on 336, so the normal approximation is
  weak for those rows.

## Part C: forecast and scenario results on the test period

What is here: `scenarios_test.npz` holds the actual prices, the point forecast and the 100 scenarios for the
363 test days. That is enough for C1, C4 and most of C2 and C3. The scripts that produced the thesis numbers
(`04_evaluate_forecast.py`, `07_evaluate_scenarios.py`, `scenario_tools.py`) are not on this PC, so the numbers
below are computed here with the formulas stated and cannot be compared with how those scripts compute them.
Prices are DKK/MWh. All 363 x 24 hours get equal weight.

### C1 point forecast

| season | days | MAE | RMSE |
|---|---|---|---|
| all | 363 | 177.24 | 293.10 |
| Nov-Feb | 120 | 232.59 | 402.02 |
| Mar-Oct | 243 | 149.90 | 220.26 |

Source: `actual` and `forecast` in `scenarios_test.npz`. Same numbers as Part 1 of `report.md` (177.2 and 293.1
overall). That the forecast is the daily recalibrated LightGBM model is taken from the brief and `README.md`; the
model code is not on this PC.

### C2 seasonal naive forecast (price 24 hours earlier)

The naive forecast for a day is the actual price of the same hour on the previous calendar day, taken from
`actual` in `scenarios_test.npz`. **It cannot be computed here for 3 of the 363 days**
(2024-10-01, 2024-10-28, 2025-03-31): the day before the first test day (2024-09-30) and the two dropped DST days
(2024-10-27, 2025-03-30) are not in the file. File needed: the hourly DK1 day-ahead prices
(`data/` Elspotprices parquet or `features.parquet`), and for the two days after a DST day a decision on how
"24 hours earlier" is defined against a 25- or 23-hour day. The table covers the other 360
days, with the point forecast on the same days next to it.

| season | days | MAE naive | RMSE naive | MAE point forecast | RMSE point forecast | MAE point forecast / MAE naive |
|---|---|---|---|---|---|---|
| all | 360 | 242.30 | 376.27 | 177.44 | 293.76 | 0.7323 |
| Nov-Feb | 120 | 315.71 | 489.73 | 232.59 | 402.02 | 0.7367 |
| Mar-Oct | 240 | 205.60 | 304.05 | 149.86 | 220.53 | 0.7289 |

### C3 multivariate Diebold-Mariano, point forecast vs naive

One loss differential per day: `sum_h |error naive| - sum_h |error point forecast|` over the 24 hours, so a
positive value means the point forecast is more accurate that day. H0: the point forecast is not more accurate
(mean differential <= 0). One-sided p-value `1 - Phi(DM)`. Statistic and long-run variance as in B7.
N = 360 days (the 3 days of C2 are missing, so the sequence has three gaps and the
lags are lags in that sequence). Mean differential 1,556.78 DKK/MWh summed over the day, which is
64.87 per hour.

| L | long-run variance V | DM | one-sided p | variance zero or negative |
|---|---|---|---|---|
| 0 | 12,415,756.08 | 8.3829 | 0.0000 | no |
| 5 | 11,889,748.83 | 8.5663 | 0.0000 | no |
| 7 | 11,914,738.84 | 8.5573 | 0.0000 | no |

Autocorrelation of the daily loss differential (95% band under no autocorrelation: +-0.1033):

| lag 1 | lag 2 | lag 3 | lag 4 | lag 5 | lag 6 | lag 7 |
|---|---|---|---|---|---|---|
| -0.0069 | -0.0387 | 0.0651 | 0.0220 | -0.0627 | -0.0467 | 0.0477 |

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

| scenarios | season | days | coverage of the 80% interval | CRPS | mean interval width |
|---|---|---|---|---|---|
| original | all | 363 | 0.7433 | 134.63 | 465.13 |
| original | Nov-Feb | 120 | 0.6642 | 182.46 | 467.61 |
| original | Mar-Oct | 243 | 0.7824 | 111.01 | 463.91 |
| recentred | all | 363 | 0.7522 | 133.77 | 465.13 |
| recentred | Nov-Feb | 120 | 0.6750 | 179.51 | 467.61 |
| recentred | Mar-Oct | 243 | 0.7903 | 111.19 | 463.91 |

Source: `scenarios`, `actual` and `forecast` in `scenarios_test.npz`.

## Part A: where the code differs from the thesis claims

1. **A4, always-accepted bids.** They get an unlimited price (+inf for a purchase, -inf for a sale), not the
   extreme price of the allowed range. The range edges are only used when a solution is passed as a MIP start.
   Never-accepted bids also get a price (-inf / +inf) besides quantity 0.
2. **A6, imbalance price switch.** The code is not on this PC. The README says 12:00 on 2025-03-04, but in the
   saved file the values change character from hour 10 on that day (last value of the
   first kind: hour 9). Check `08_imbalance_prices.py` for the exact hour and time zone.
3. **A11 / B7, Diebold-Mariano.** No existing script uses the Diebold and Mariano (1995) variance. Step 10 uses
   the sample standard deviation with divisor N - 1 and no autocorrelation term; 13 and 16 add a Newey-West
   (Bartlett) variance. `14_build_report.py` computes nothing. L = 0 of the 1995 estimator is the step 10 number
   times sqrt(N / (N - 1)), not the same number.
4. **A7, every third day.** Every third test day by position, not every third calendar day: the gap is 4 calendar
   days across each dropped DST day.
5. **A8 / A9.** Full cycles and simultaneous hours of the stochastic strategies are on the repaired schedule, not
   the cleared one. They only differ on the 4 repaired CVaR days. `simultaneous_scenario_hours` counts in-sample
   (hour, scenario) pairs of the solver's solution and is a different quantity from `simultaneous_hours`.
6. **B1, the kappa = 0.5 sentence.** The numbers hold for the mean of the 12 worst of the 121 days,
   against S risk-neutral, and for both alpha values. The thesis sentence names neither the baseline nor alpha.

Matches without remarks: A2, A3, A5, A10. Not checkable on this PC: the hour index and time zone in A1 and the
switch hour in A6.
