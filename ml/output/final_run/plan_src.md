# Final run: plan and decisions

Written 2026-10-08. Prepares one final rerun of the pipeline. Everything here was decided on the validation
period (2024-01-01 to 2024-09-30) or earlier. The final run itself has not been started.

- Configuration the run reads: `ml/final_run_config.json`
- Commit of that configuration: `3cced073f2474fac27f79bbca960880c8cb59f93` (branch `final-run-prep`)
- SHA-256 of the file: `b9d19cc2521c57d55d381965a2b5a410708e00bef4b7a3a258c5b852bfbf5912`
- **Not ready to start:** `stage3_deadline` is still the placeholder `<DATE>` (Section 7.2). The pre-flight check
  refuses until it is filled in, in the configuration and in `validation/preregistration.md`, and committed.
  The commit and the hash above change with that edit.
- Start: `powershell -ExecutionPolicy Bypass -File run_final.ps1 -Hours 10`, once per night

## Summary

| Decision | v1 | Final run | Decided by |
|---|---|---|---|
| Consumption features | settlement data, d-2 and d-7 (not known at the deadline) | real-time load, d-2 and d-7 | your brief |
| Hyperparameters | tuned on v1 features, 2,562 trees | retuned, same Optuna setup, 2,013 trees | your brief |
| Scenario centring | none | none | pre-registered rule (validation CRPS), then Amendment 1 (validation profit of EV against D) |
| Residual library | fixed, from 2023-01-01 | rolling, from 2023-07-01 | pre-registered rule, validation CRPS |
| MILP formulation | big-M per hour | the same plus ordering constraints on the acceptance binaries | pre-registered rule, solver pilot |
| Time limit, risk-neutral MILP | 300 s | 300 s | pre-registered rule, solver pilot |
| Time limit, CVaR MILPs | 300 s | 900 s | pre-registered rule, solver pilot |
| CVaR part | 6 configurations on 121 days | stage 2: the same; stage 3: kappa 0.5 and 1 on the other 242 days, until a date you set | your instruction, Section 7.2 |
| A MILP whose bids fail the consistency check | the day stops with an error | solved again with Seed = 1, then the quantity-only bids of x^EV, flagged | your instruction, Section 7.3 |
| Scenarios, seed | 100, 42 | 100, 42 | unchanged |

**Updated 2026-10-08 (Section 7):** the centring was put to a second, pre-committed test and stays "none"; the
CVaR part runs in stages with an extension to all days; a failed bid check no longer costs a day. Where
Sections 1 to 6 say otherwise, Section 7 is the current state.

**What you still have to do before starting.**

1. **Fill in the stage 3 date.** Replace `<DATE>` by a date (YYYY-MM-DD) in two places, with the same date:
   `"stage3_deadline"` in `ml/final_run_config.json`, and the stopping rule in Amendment 2 of
   `ml/output/final_run/validation/preregistration.md`. Commit both. Section 7.2 has the estimate to set it by.
2. **The branch.** All work is on `final-run-prep`. The final run can be started from this branch as it is.
   Merge it into `main` first only if you want the run's commit on `main`.

**One thing to know about the centring.** The amended rule keeps the uncentred scenarios: on the 273 validation
days EV earns 3.3% more than D. But in January and February EV earns 26% less than D; the gain is all from March
to September (Section 7.1). The rule looks at the total, so I applied it as written. The test winter is where v1
lost.

## 0. What was done, and the rules of this phase

- **v1 is frozen.** `ml/output/` was copied to `ml/output_v1/` before anything else (2,494 files, 101 MB), every
  file compared with its source by SHA-256 (0 differences), the copy set read-only, and the hashes saved in
  `ml/output_v1_manifest.csv`. Commit `adeec0d`. Nothing in `ml/output/` outside the new folder
  `ml/output/final_run/` was written since.
- **v1 can still be reproduced.** New behaviour sits behind `ml/final_run_config.json`, which `config.py` reads
  only when the environment variable `ELPRIS_RUN_CONFIG` points to it. Without it every numbered script runs as
  before. Checked: step 01 with the v1 settings rebuilds `ml/output_v1/features.parquet` byte for byte, and the
  edited `battery_models.solve_bidding` returns the same objective and the same bids as the v1 code on two
  validation days.
- **No test-period run.** No forecast, scenario or MILP was made for a test day. The new scripts drop every row
  from 2024-10-01 on right after loading (`common.before_test`) and refuse `--period test` without
  `--final-run`.
- **What did touch test-period data, so you can judge it:**
  - `01_build_features.py` builds the features file for all periods, because the final run needs the test
    rows. The price column of the test rows is carried through; nothing is computed from it.
  - The real-time load was downloaded for the whole period, including the test year. One impossible value in
    it (a negative load on 2025-03-30) led to a cleaning rule (Section 1.1).
  - For the time estimate I read solver times and statuses of the v1 day files (no prices, no profits).
- **Rules written before the results.** `validation/preregistration.md` holds the selection rule for the
  scenario design, the pilot days, and the rules for the time limit and for a formulation change. It was
  committed in `e13bc78`, before the validation forecasts existed.

## 1. Decisions and evidence

### 1.1 Consumption from real-time data (Step 1)

**Decision:** the two consumption features are the hourly real-time load at d-2 and d-7, named `load_rt_d2` and
`load_rt_d7`.

**Data.**

| | |
|---|---|
| Dataset | `ElectricityProdex5MinRealtime`, Energi Data Service, price area DK1 |
| Fetched | 2026-10-07 by `data/fetch_realtime_load.py`; 508,126 five-minute rows, 2020-12-01 00:00 to 2025-09-30 23:55 Danish time |
| Files | `data/realtime_load_5min.parquet` (as downloaded), `data/realtime_load_hourly.parquet`, `data/realtime_load_meta.json` (the metadata as served that day). The three existing files in `data/` are untouched |
| Column | none; the dataset has no load column. Load = `ProductionLt100MW` + `ProductionGe100MW` + `OffshoreWindPower` + `OnshoreWindPower` + `SolarPower` + `ExchangeGreatBelt` + `ExchangeGermany` + `ExchangeNetherlands` + `ExchangeGreatBritain` + `ExchangeNorway` + `ExchangeSweden`, in MW. Imports are positive in every exchange column (stated per column in the metadata). `BornholmSE4` belongs to DK2 and is left out |
| Why this sum | the dataset's description: "The total load, including loses, is calculated as the sum of production from power plants, solar and wind power plus the exchange to Germany, Sweden, Norway, and The Netherlands." Great Britain and the Great Belt are not in that sentence but are exchange columns of DK1; without them the sum is not the load of the area |

**Aggregation to hours.**

- A five-minute row belongs to the UTC hour it starts in. The hourly value is the mean of the five-minute loads
  of that hour in MW, which is the energy of the hour in MWh.
- `HourDK` is the Danish local time of the same hour, checked against Energinet's own `Minutes5DK`. The file has
  the columns `HourUTC` and `HourDK` like the other series, and `01_build_features.py` sends it through the same
  `daily_matrix` and `same_hour` as the settlement consumption. So a 23-hour day has no hour 2 and the two 02:00
  hours of a 25-hour day are averaged, exactly as for prices.
- `ExchangeGreatBritain` is empty before 2023-12-18 (320,231 rows, the Viking Link) and counts as 0 there. No
  other part has a missing value in any row.

**Missing values.**

| Hours by number of five-minute values | Hours |
|---|---|
| 12 (complete) | 42,334 |
| 9 to 11, used | 10 |
| 3 or 5, set to missing (fewer than 6) | 3 |
| 0, missing | 12 |

- 15 hours are missing for lack of data: one in 2021 and one in 2022 (the first 02:00 hour of the 25-hour days
  2021-10-31 and 2022-10-30), and 13 in 2025 (2025-05-08 09:00 to 12:00 and 2025-09-22 15:00 to 23:00).
- One hour is set to missing by a rule: an hourly load of zero or less. It is 2025-03-30 03:00, the hour after
  the clocks went forward, with a load of -4,166 MW (the exchange columns are wrong there). The rule needs no
  hindsight, since the value is impossible when it is published, but it was written after seeing that value,
  which lies in the test year.
- In the features this gives 19 missing values per load feature in the used periods: 3 in training, 1 in
  validation, 15 in the test period (v1: 5 per consumption feature). They stay missing; LightGBM handles them.

**Can the archive differ from what was first published?** The metadata does not say that the archive is the
first-published value, and no record carries a publication time, so this cannot be proven. What it does say:

> **NOTE:** Data are based on upscaled real-time power measurements from the SCADA system. **Errors will occur,
> and will generally not be corrected.** For statistical purposes, see Production and Consumption - Settlement.

and, in `caution`, of two known errors in 2026: "The values will not be corrected." So Energinet's stated
practice is to leave the real-time values as they were. Two downloads four days apart (2026-10-03 and
2026-10-07) are identical in all 508,126 rows and 11 columns. The dataset was published on 2020-01-01, before
the first training day. This is weaker than a versioned archive and should be stated as such.

**The features file.** `ml/output/final_run/features.parquet`, built by `01_build_features.py` with
`consumption_source = realtime`.

| Check | Result |
|---|---|
| Shape | 50,136 rows x 120 columns in both files |
| Columns only in v1 | `consumption_d2`, `consumption_d7` |
| Columns only in the new file | `load_rt_d2`, `load_rt_d7`, at the same positions (108 and 109) |
| The other 118 columns | identical in values, missing values and types |
| `load_rt_d2`, `load_rt_d7` against the hourly load 2 and 7 days earlier at the same clock hour, 41,424 rows before the test period | equal in every row |
| Against the v1 consumption features, same rows | correlation 0.965; the real-time load is 77 MWh lower on average (mean absolute difference 96), as `consumption_timing.md` found |

### 1.2 Forecast (Step 2)

**Decision:** hyperparameters from `02_tune.py`, unchanged, on the new features
(`ml/output/final_run/params_tuned.json`). Daily recalibrated forecasts for 2021-07-01 to 2024-09-30
(1,182 days) are in `ml/output/final_run/daily_forecasts.parquet`.

<<include: validation/forecast_eval_val.md>>

- The new forecast is as accurate as v1 on validation: MAE 134.6 against 133.2, and the difference is not
  significant (two-sided p = 0.15 with L = 0, 0.12 with L = 7).
- The number of LightGBM threads does not change the forecast (0.0 difference with 1, 2, 3 and 6 threads on
  three days), so the refits were split over six processes.

<<include: validation/seed_check.md>>

The seed moves a forecast as much as the change of the consumption features does (25 DKK/MWh against v1). The
pipeline keeps seed 42.

### 1.3 Scenario design (Step 3)

**Decision by the rule:** no centring, rolling library, start 2023-07-01.

The rule, from `validation/preregistration.md`: lowest validation CRPS; variants within 1% are tied; among the
tied the simplest, in the order centring (none, mean, median), then library (fixed, rolling), then lowest CRPS.
The start date is not a matter of simplicity.

Timing rule of the rolling library: the library for delivery day d holds the residuals of the delivery days
from 2023-07-01 to d-1. The residual of d-1 is known at 12:00 on d-1, when the bids for d close: its forecast
was made before 12:00 on d-2 and its prices were published about 12:45 on d-2. The library only grows.

<<include: validation/scenario_design.md>>

What to take from the table:

- **The rolling library and the later start are what help.** The v1 design (none / fixed / 2023-01-01) scores
  100.57, which is 1.6% above the chosen one and outside the tie.
- **Centring makes little difference to CRPS.** Mean centring costs 1.5% for the same library, median centring
  0.1%. CRPS does not reward removing the bias, because the uncentred scenarios are a little narrower in
  coverage terms and the bias is small next to the spread.
- **The choice is within the sampling noise.** The standard deviation of the CRPS over seeds is 0.2 to 0.5,
  and the four tied variants lie within 0.9 of each other. Across seeds 1 to 20 the rule picks the chosen
  variant 5 times, none / rolling / 2023-01-01 10 times and the v1 design 5 times. It never picks a centred
  variant, so "no centring" is stable under the rule; the start date is not.
- **The bias is still there.** The scenario mean is 27 DKK/MWh below the actual price on validation (v1 design:
  31). In v1 this bias is what made EV and S lose against D on the test year. The rule does not look at bias.

### 1.4 Solver settings (Step 4)

**Decisions:** ordering constraints on; 300 s for the risk-neutral MILP; 900 s for the CVaR MILPs; gap 0.1%
and Gurobi defaults otherwise.

<<include: validation/solver_pilot.md>>

**Reading the pilot.**

- **Risk-neutral time limit: 300 s, by the rule.** With the v1 model, 5 of 12 days stop at 300 s with gaps of
  2 to 16%, but the bids are already the final ones: the summed objective at 300 s is within 0.001% of the
  1,800 s value, and bids change on one day only (4 of 48 hourly bids). The extra time proves the bound. With
  the ordering constraints the question disappears: all 12 days reach the gap within 243 s.
- **Ordering constraints: proposed, by the rule.** For two scenarios with prices a < b in an hour, a purchase
  accepted at b is accepted at a, and a sale accepted at a is accepted at b. The big-M constraints already
  imply this for binary values, so no set of bids is excluded; it only tightens the LP relaxation. Result: all
  12 days at the gap within 300 s (7 of 12 without), 45% less solve time, objectives within 0.1% on every day.
  On 4 days between 1 and 3 of the 48 hourly bids differ from the v1 model's, inside the 0.1% tolerance. So
  "the same solutions" holds in the sense of the stopping rule, not bit for bit.
- **Big-M per hour and scenario: not proposed.** 4.5% faster, below the 10% the rule asks for, and it adds
  nothing on top of the ordering constraints.
- **MIPFocus 2 and 3 pass the rule but are weaker** (10 of 12 days solved, 18 to 20% faster). MIPFocus 1 is
  slower. Combining a parameter with the ordering constraints was not tested, so none is proposed.
- **Better MIP start: nothing to test.** Any quantity-only start has expected profit R(x, scenario mean), and
  x^EV maximizes exactly that, so no other quantity-only start can beat the one already used. A better start
  would have to be price-dependent, which is the search Gurobi does after the start.
- **CVaR time limit: 900 s, by the rule.** With the v1 model the CVaR^max objective at 300 s is 0.5% below its
  1,800 s value and at 900 s 0.07% below. With the ordering constraints (supplementary run) CVaR^max is solved
  on 7 of 12 days at 300 s and on all 12 at 900 s; the constrained problem on 5 and 10. Two days stay unsolved
  at 900 s (2024-03-20 and 2024-04-13).

**Limits of the pilot, stated plainly.**

- A solve stopped at 300 s and continued to 900 s is not bit-identical to a fresh 900 s run. In a check with
  short checkpoints one of two days ended on a different solution within the gap, and the continued runs took
  about 35% longer to reach the gap. The 300 s results are exact. The 900 s and 1,800 s results are valid
  outcomes at those limits and their times are somewhat pessimistic. The preregistration says otherwise; it was
  written before the check.
- The pilot was stopped once at your request (after 8 risk-neutral days) and resumed. It also stopped itself
  once, see the next point.
- **One solve failed a consistency check.** On 2024-03-20 the constrained CVaR problem (v1 model, stopped at
  900 s) returned a solution for which `canonical_bids` found in-sample profits more than 0.01 DKK away from
  the solver's. The check did not print the size. The same day went through on the retry and no other pilot solve failed. See item 6 in Section 4.
- The supplementary CVaR run with the ordering constraints was not pre-registered. It was added because the
  pre-registered CVaR pilot used the v1 model, whose timings do not describe the model now proposed.
- 12 days is a small sample. 5 of them were hard for the v1 model (42%), against 20 to 30% of the test days in
  v1, so the pilot is not obviously too easy, but the test winter may be harder than anything in validation.

## 2. The configuration of the final run

`ml/final_run_config.json`, commit `3cced073f2474fac27f79bbca960880c8cb59f93`:

```json
{
  "name": "final",
  "out_dir": "output/final_run",
  "seed": 42,
  "n_scenarios": 100,
  "consumption_source": "realtime",
  "library_start": "2023-07-01",
  "library_mode": "rolling",
  "centring": "none",
  "mip_gap": 0.001,
  "time_limit": 300,
  "time_limit_cvar": 900,
  "milp_options": {"big_m": "hour", "order_constraints": true, "gurobi_params": {}},
  "alphas": [0.1, 0.2],
  "kappas": [0.25, 0.5, 1.0],
  "cvar_day_step": 3,
  "fallback_on_bid_check": true,
  "stage3_kappas": [0.5, 1.0],
  "stage3_deadline": "<DATE>"
}
```

(The file also has a `comment` key.) Everything not in the file is as in v1: battery constants, split dates,
feature lags, four-year window, `delta` = 1, `epsilon` = 1e-4, MIP starts.

**How the run works.**

| Step | Script | Output in `ml/output/final_run/` |
|---|---|---|
| 1 | `f03_forecasts.py --period test` | `daily_forecasts.parquet`, test days added |
| 2 | `f04_forecast_eval.py --period test` | `results/forecast_eval_test.md` |
| 3 | `f06_scenarios.py --period test` | `scenarios_test.npz` |
| 4 | `f08_imbalance.py --period test` | `imbalance_prices_test.parquet` (the v1 file, hash-checked) |
| 5 | `f09_optimize.py --period test` | `optimization_days/`, one set of files per day and part |
| 6 | `f10_results.py --period test` | `results_test/results.md`, tables as csv, three figures |

- **Resumable.** Forecast days and optimization days already saved are skipped. A day is written under a
  temporary name and renamed when complete. A failed bid check falls back to the bids of x^EV (Section 7.3);
  any other error on a day goes to `failed_days.csv` and the day is tried again on the next start, and a later
  stage does not begin while a day of an earlier stage is missing. `run_final.ps1` writes the results after
  every night from what is saved.
- **Commit and configuration in every output.** Each day table has the columns `git_commit`, `git_dirty` and
  `config_sha256`; each arrays file holds the commit and the whole configuration; csv, md and copied files get
  a `.stamp.json` next to them. `f10_results.py` lists the commits and hashes found in the day files and says
  so if there is more than one.
- **The test period is locked.** A script refuses `--period test` without `--final-run`, and refuses it if
  tracked files have uncommitted changes. So do not edit anything between the nights; if the configuration
  changes after the run has started, the scenarios check in `f09_optimize.py` stops the run.
- **Tested.** Steps 3 to 6 were run end to end on validation days with a trial configuration (20 s limits,
  `ml/final_run_trial_config.json`), including the three figures, and `run_final.ps1 -CheckOnly` passes
  (clean tree, inputs present, Gurobi license valid to 2027-01-27 and large enough) as of commit `58a328a`;
  since the stage 3 date became a requirement it refuses until the date is filled in (Section 7.4). Steps 1 and 2
  ran for the pre-test days and the validation period.
- **Keep the PC free during the run.** A MILP that stops at the time limit returns what the solver reached in
  that time, so other load changes results.

## 3. Time estimate (Step 5)

<<include: validation/time_estimate.md>>

**The final run with the configuration as it stands** (ordering constraints, 300 s and 900 s):

| Part | Estimate from the pilot | If every MILP runs to its limit |
|---|---|---|
| Forecasts for the test period, 363 refits | 0.8 h (7.6 s per refit measured for the largest window) | the same |
| Forecast evaluation, scenarios, imbalance prices | minutes | minutes |
| PF, D, EV and risk-neutral S on 363 days | 9.0 h | 30.3 h |
| Results: all tables, numbers and figures | about a minute | the same |

| CVaR option | CVaR part | Whole run | Nights of 10 h | Nights if every MILP runs to its limit |
|---|---|---|---|---|
| a) 6 configurations on 121 days | 83 h | 93 h | **10** | 28 |
| b) 6 configurations on 363 days | 250 h | 260 h | **26** | 76 |
| c) alpha 0.10 and 0.20 with kappa 0.5 and 1, on 363 days | 201 h | 211 h | **22** | 58 |

With the CVaR limit at 300 s instead (one key, `time_limit_cvar`): a) 7 nights, b) 17, c) 14. At 300 s the
pilot solved CVaR^max on 7 of 12 days and the constrained problem on 5 of 12, so about half of the CVaR
results would again come from unsolved problems, as in v1.

How far to trust these numbers:

- The risk-neutral estimate rests on 12 measured days with the final model. The CVaR estimates rest on one
  measured configuration (alpha 0.10, kappa 1) on 12 days; the other five are scaled with v1 weights that were
  measured at a 300 s limit, where the hard days were cut off. Read the CVaR column as a rough size, not a
  forecast.
- The honest range is between the two right-hand columns. If the test winter is harder than validation, the
  run moves towards the worst case.
- `f09_optimize.py` prints its own estimate at every start, from the days already finished. After the first
  CVaR night that number is better than anything here.

**Superseded by the three stages of Section 7.2.** What I recommended before: **option a.** It is the only option that fits in about two weeks of nights, it keeps the
CVaR part comparable with v1 in design, and the risk-neutral results, which carry the main conclusion, are on
all 363 days in every option. Option c drops kappa 0.25, the mildest setting, to buy three times the days at
twice the cost of a. If the CVaR conclusions matter more to the thesis than I assume, c is the better use of
22 nights than b is of 26.

**Diagnostics and figures the thesis uses**, all produced by `f10_results.py` in about a minute:

| Thesis item | Was produced by | Final run |
|---|---|---|
| Table `tab:tuning` | `params_tuned.json` | `results/forecast_eval_test.md` |
| Table `tab:forecast`, forecast DM test, bias | `04`, `19_mac_checks.py` | `f04_forecast_eval.py` and `results.md` |
| Table `tab:coverage`, CRPS, interval width, library facts | `07`, `18`, `19` | `results.md`; the validation row from `validation/scenario_design.md` |
| Table `tab:profit`, cumulative differences | `10`, `16`, `18` | `results.md` |
| Profit DM tests (L = 0, 5, 7), autocorrelations | `18` | `results.md`, plus a sign test |
| Table `tab:battery-use` | `18` | `results.md` |
| Table `tab:vss`, gaps, time-limit days | `10`, `16`, `18` | `results.md` |
| Price-dependent bids, day classification | `12`, `16`, `18` | `results.md` |
| CVaR tables, repair and imbalance per configuration | `18` | `results.md` |
| Figures `cumulative_profit`, `daily_profit_by_strategy`, `risk_return_frontier` | `20_thesis_figures.py` | `results_test/figures/` |
| Figures 1 and 2 (bagging/boosting, tree growth), data-exploration figures | not from the pipeline | unchanged |

Not carried over: diagnostic 11 (hourly bias figure, not in the thesis), 15 and 16 (the recentred run, which
has no counterpart in a run with one scenario design), 17 (the tight-gap check; with the ordering constraints
every pilot day reaches the gap, so its question is mostly gone, and it was not tested under the new
configuration), 21 to 23 (reports on v1). The label placement in `risk_return_frontier` is simple; if labels
overlap on the final data, re-rendering a figure from the saved day files changes no result.

## 4. What else could be wrong (Step 6)

| # | Item | Verdict | Reason |
|---|---|---|---|
| 1 | Terminal rule: every day starts at e_init and must end at or above it, in every scenario | Leave, limitation | The thesis states it and why an exact end state would kill price-dependent bids. Days are independent, which the whole evaluation relies on. No carry-over means profits are understated for every strategy alike |
| 2 | Energy above e_init at the end of the day is worth zero | Leave, limitation, now measured | `f10_results.py` reports per strategy the days that end above e_init, the MWh left, and that energy at the day's mean price as a share of profit, so the thesis can give the size |
| 3 | Simultaneous charging and discharging | Leave, limitation | Allowed in all models, only pays at negative prices, counted and reported (at most 247 of 8,712 hours in v1). Forbidding it needs 2,400 more binaries in the MILP. It favours all strategies in the same hours |
| 4 | Repair and imbalance settlement | Not a problem | Code matches the thesis (audit Part 3). The imbalance file is the v1 file, hash-checked, so nothing changes through a new download. v1 had 0 repaired risk-neutral days and 4 CVaR day-configurations |
| 5 | Always-accepted bids get an unlimited price | Not a problem, keep | A choice the thesis describes. It matters on days where the actual price falls outside the scenario range, where a range-edge price would reject the bid |
| 6 | `canonical_bids` check failed once in the pilot | Fixed (Section 7.3) | One pilot solve, on a problem stopped at the limit far from solved, and not on the retry. In the final run such a day is logged in `failed_days.csv` and retried on the next start, and the message now prints the size. If a day fails every time it is missing from the results and must be reported. I did not loosen the 0.01 DKK tolerance without knowing the size |
| 7 | Clock-change days | Not a problem | Dropped as delivery days (2 in the test year), their prices still feed the following days, naive forecast defined in UTC. All stated in the thesis |
| 8 | Missing hour-2 values after a 23-hour day | Not a problem | 480 price-feature values, left missing for LightGBM. The load features add 19 each (Section 1.1); the thesis table of missing values needs the new counts |
| 9 | 100 scenarios | Leave, limitation | With alpha 0.10 the in-sample CVaR rests on 10 scenarios. The seed table (Section 1.3) shows the sampling noise in CRPS is 0.2 to 0.5 DKK/MWh, enough to change which design the rule picks. More scenarios mean 48 binaries each and slower MILPs |
| 10 | One seed (42) for Optuna, LightGBM and the scenario draws | Leave, limitation, now measured | Another LightGBM seed moves an hourly forecast by 24 DKK/MWh at the same MAE (Section 1.2). Single days depend on the seed; the totals over 363 days are what the thesis should lean on |
| 11 | EV strategy | Decided: centring stays none (Section 7.1) | With no centring (the rule's choice) EV differs from D, as in v1, and stays a strategy of its own: the thesis text on EV as a mean correction of the median forecast stands. With mean centring EV is D on every day; the EV row, the sentence at lines 913-921 and the paragraph at 1192-1202 would go, and VSS would be measured against D's schedule |
| 12 | Library includes validation residuals | Leave, limitation | Hyperparameters were chosen on validation, so those residuals are slightly small. Stated in the thesis. With the rolling library the test residuals enter too, which are honest out-of-sample errors |
| 13 | Validation was used several times | State in the thesis | Tuning, library start, centring and the solver settings were all chosen on the same 273 days. The test year is still untouched by every choice |
| 14 | Rolling library changes a thesis sentence | Fix in the text | Lines 973-976 say the library holds only residuals from before the test period. With the rolling library it holds every residual up to d-1 |
| 15 | Results at the time limit depend on the machine | Leave, limitation | A MILP stopped at the limit is not reproducible to the last bid. The day files are the record. With the ordering constraints far fewer risk-neutral days should stop at the limit |
| 16 | Archived real-time load may differ from first publication | Leave, limitation | Section 1.1. Same status as the archived wind and solar forecasts (audit item 1d) |
| 17 | The d-1 morning load is not used | Leave | Real-time load up to about 11:00 on d-1 exists at the deadline and could help. Your brief fixed d-2 and d-7, and using part of a day needs a new feature design |
| 18 | DM test when most daily differences are zero | Addressed | `f10_results.py` adds a sign test on the days that differ, next to the DM statistics |
| 19 | `README.md`, `check_setup.py`, `make_package.py`, `collect_results.py` | Not a problem | The README has a section on the final run. The other three belong to the Mac-to-Windows workflow of v1 and are not used; `check_setup.py` solves a test day with v1 inputs and should not be run now |
| 20 | Step 01's availability check passed the settlement data | Fixed | The real-time features have their own rule. The v1 rule is kept for reproducing v1 and marked as too optimistic |

**Code against thesis text, still to change in the text** (none of it needs code):

- 300 s for all MILPs (lines 1433-1435, 1802): now 300 s and 900 s.
- The formulation section does not have the ordering constraints.
- Consumption paragraph (lines 871-891) and the data table: the look-ahead is gone; the 60-day comparison
  becomes the motivation for the change or is dropped.
- The 19 corrections listed at the end of `thesis_audit.md` (rounding slips, the Sioshansi 85%, missing
  discussion section, title page and others) are independent of the rerun and still open, apart from the ones
  already fixed in `main.tex` since the audit.

## 5. What changes in the thesis

**Changes** (every number that depends on the forecast, the scenarios or a MILP):

- Abstract and resume: every result figure.
- Data: table of sources (consumption row), table of features (names of the two features), missing-value
  counts (5 becomes 19 for the load features).
- Methodology: the consumption paragraph, the tuning table (all eight values, 2,013 trees, validation MAE
  138.5), the scenario section (rolling library, start 2023-07-01, the selection table and its numbers,
  centring as a compared option), the MILP section (ordering constraints, time limits), and the CVaR-days
  paragraph if you pick option b or c.
- Section 5: `tab:forecast` (validation row: MAE 134.6, RMSE 187.9), the DM statistics, the bias, `tab:coverage`
  (validation row from the chosen variant: 50.0%, 79.9%, 89.8%, CRPS 99.0) and all test rows.
- Section 6: `tab:profit`, `tab:battery-use`, `tab:vss`, every DM statistic, all three figures, the CVaR
  paragraphs, the summary.
- **Structure of Section 6.** v1 reports "original" and "recentred" side by side. The final run has one
  design. With the rule's choice (uncentred) the subsection "Why the original scenarios lose" may be needed
  again in some form, if the bias hurts as it did in v1; that is a result, not something to decide now. The
  recentred rows and columns of the three tables and two figures have no counterpart in the final run. If you
  keep any v1 number, label it as v1 (other forecast inputs).

**Stays as it is:**

- Sections 1 and 2, and all of the methodology that describes models (boosting, LightGBM, the battery model,
  the bidding MILP apart from the added constraints, CVaR, repair, VSS and EVPI, the tests).
- Periods and day counts (1,089 / 273 / 363, the nine dropped days), the price statistics table, the price
  and wind/solar features, the naive forecast and its numbers (183.4 and 259.7 on validation; 243.0 and 376.9
  on test).
- Perfect foresight (it depends on actual prices only). Its profit, cycles and simultaneous hours stay. The
  deterministic strategy changes, so every ratio "relative to D" changes, including perfect foresight's.
- The imbalance prices and their description.
- Figures 1 and 2.

## 6. Commits

| Commit | What |
|---|---|
| `adeec0d` | v1 frozen as `ml/output_v1/` |
| `e13bc78` | real-time load, run configuration switch, pre-registered rules |
| `fc609f4` | retuned hyperparameters, MILP options with v1 defaults |
| `2a7de77` | final-run scripts |
| `dea0262` | validation results: forecast, scenario design, seed check |
| `58a328a` | solver pilot, time estimate, the configuration before the three changes |
| `2664f2c`, `281b22a` | this plan, first version |
| `365bc60` | preregistration: Amendments 1 to 3, before the centring check was run |
| `3cced073f2474fac27f79bbca960880c8cb59f93` | **the configuration of the final run**; centring check, three stages, fallback |

This file is committed in the commit after `3cced07`. If you change the configuration (centring, CVaR option,
CVaR time limit), commit the change before starting; the run records whatever commit and configuration hash it
was started from.

## 7. Three changes before the run (2026-10-08)

Made at your instruction after the first version of this plan. Nothing was run on the test period. The three
rules are Amendments 1 to 3 of `validation/preregistration.md`, committed in `365bc60` before the centring check
was computed.

### 7.1 Centring, decided by validation profit

The amendment, as you worded it: the CRPS rule chose the design by CRPS alone, the bids depend mainly on the
scenario mean, and the uncentred mean is 27 DKK/MWh below the actual price on validation against 4 for the point
forecast; the v1 test results showed this bias cost profit, and the amendment is made with that knowledge. Rule:
run D and EV with the chosen design on all 273 validation days; if EV's total realized profit is below D's, set
centring = mean with the same library; otherwise keep none.

One disclosure on the order of things: the trial runs of the pipeline had solved four validation days before the
amendment, and their profits were printed in a trial table. They played no part; the amendment states this.

<<include: validation/centring_check.md>>

**Result: centring = none.** `"centring"` in the configuration is unchanged. Since the rule did not pick mean
centring, the scores of that variant are not needed for the thesis; they are in the last table above for
reference.

What the table says beyond the rule:

- **EV beats D on the validation total, by 3.3%**, and on 151 days against 115. The bias of -27 DKK/MWh did not
  cost profit there; from March to September it helped (+5.2%).
- **In January and February it is the other way round: EV earns 26% less than D**, on 42 of 60 days, and the
  difference is significant (p < 0.001). This is the season in which v1 lost on the test year.
- The validation total is carried by the other seven months because that is where the money is (233,400 of
  248,450 DKK for D). The test year has four winter months with a third of the days.
- So the validation evidence does not say the uncentred design is safe in winter. It says the rule you set is
  met. If S and EV lose to D in the test winter again, the thesis has this table to show that validation pointed
  both ways by season.
- EV stays a strategy of its own in the thesis (it has the same schedule as D on only 7 of 273 validation days).

### 7.2 Three stages, and when stage 3 stops

| Stage | What | Days | MILPs per day |
|---|---|---|---|
| 1 | PF, D, EV and risk-neutral S | all 363 | 1 |
| 2 | all six CVaR configurations (alpha 0.10 and 0.20, kappa 0.25, 0.5 and 1) | every third day, 121 | 8 |
| 3 | kappa 0.5 and 1 for both alphas | the other 242 | 6 |

- Each stage is finished before the next starts: `f09_optimize.py` does not begin a stage while a day of an
  earlier stage is missing. The stages are behind the configuration keys `stage3_kappas` and `stage3_deadline`;
  without them the script runs stages 1 and 2 only, as before.
- **Reporting.** `f10_results.py` reports stage 2 on its own (six configurations, 121 days; it says so in the
  heading if stage 2 is not complete). If every day of the period has its CVaR day file, it adds a second set of
  tables: kappa 0.5 and 1 on all 363 days, with files named `*_all_days*`. If stage 3 is not complete it prints
  "Not run to completion, so not reported" with the count of days saved, and no number from those days. The
  figures use stage 2.
- **Stopping rule**, in Amendment 2: "Stage 3 runs until it is complete or until <DATE>, whichever comes first;
  if not complete by then, it is not reported." The date is the last calendar day on which a stage 3 day is
  started. **It is still the placeholder.**
- Stage 3 has two CVaR^max problems and four constrained problems per day. Kappa 0.25 is not run on those days.

**Time estimate per stage** (pilot-based, and if every MILP runs to its limit; nights of 10 hours):

| Stage | Hours | Nights | Hours, every MILP at its limit | Nights, every MILP at its limit |
|---|---|---|---|---|
| Forecasts for the test period, scenarios | 0.8 | | 0.8 | |
| 1: risk-neutral, 363 days | 9.0 | 1 | 30.3 | 3 |
| 2: six configurations, 121 days | 83.3 | 8 to 9 | 242.0 | 24 |
| 3: kappa 0.5 and 1, 242 days | 134.0 | 13 to 14 | 363.0 | 36 |
| All three | 227 | **23** | 636 | 64 |

- Stages 1 and 2 together are about 10 nights; they are the results the thesis needs in any case.
- Stage 3 adds about 13 to 14 nights. The same caution as in Section 3 applies: the CVaR numbers rest on one
  measured configuration and v1 weights, so set the date with room, or by what you can afford and accept that
  stage 3 may then not be reported.
- After the first CVaR night, `f09_optimize.py` prints its own estimate from the finished days at every start.
  But the date has to be fixed before the run starts, so it cannot wait for that.

### 7.3 A day whose bids fail the consistency check

Amendment 3. With `"fallback_on_bid_check": true` every MILP goes through `battery_models.solve_bidding_safe`:

1. If `canonical_bids` rejects the solution, the size of the mismatch is logged.
2. The MILP is solved once more with Gurobi `Seed = 1` (a full solve, up to the time limit).
3. If the check fails again, the quantity-only bids of x^EV are used for that MILP. Its status in the day file is
   `fallback`, with the columns `fallback`, `check_failures` and `check_mismatch`.

- No day is left out, and a fallback day is saved like any other.
- **For a CVaR configuration the fallback bids need not satisfy the CVaR constraint.** x^EV is the risk-neutral
  quantity-only schedule. A fallback of CVaR^max sets the threshold from the CVaR that x^EV reaches. This is what
  you asked for; it means a fallback day under a CVaR configuration is a risk-neutral day in disguise, which is
  why the results list them.
- `f10_results.py` has a section "Fallback days": per strategy and configuration the number of MILPs, how many
  failed the check at least once, the largest mismatch, the number of fallback days and their dates.
- **Test** (`f09b_fallback_test.py`, validation day 2024-08-27, trial configuration): the check was forced to fail
  for every solver solution. All 9 MILPs of the day (risk-neutral, two CVaR^max, six constrained) were solved
  twice and then fell back. The script asserts that the risk-neutral fallback bids are x^EV with unlimited
  prices, that S and every CVaR configuration then earn exactly the EV profit (3,115.53 DKK), and that both day
  tables are complete. It passed.
- The check itself and its 0.01 DKK tolerance are unchanged. Other errors on a day (not this check) are still
  written to `failed_days.csv` and the day is tried again on the next start.

### 7.4 State of the code

- Trial of the three stages on four validation days with 20 s limits (two stage 2 days, two stage 3 days): all
  eight day files saved, no failure. `f10_results.py` on that trial printed "not reported" for stage 3 when counted
  against the whole period, and both sets of CVaR tables when the four days were declared the period (a trial
  switch that the script refuses for the test period).
- **Pre-flight check** (`run_final.ps1 -CheckOnly`, commit `3cced07`): **refuses to start**, as intended, with
  "stage3_deadline in ml\final_run_config.json is '<DATE>', not a date (YYYY-MM-DD)". It also checks that
  `preregistration.md` states the same date. The success path of that check was tested on example values, not by
  a full run of the script, because the script stops at uncommitted changes first.
- v1 behaviour: the three new keys default to off in `config.py`, and `BidCheckError` is an `AssertionError`, so
  the numbered scripts behave as before.

## 8. Unattended run (2026-10-08)

- **Stage 3 date: 2026-11-06**, in the configuration and in Amendment 2 of the preregistration (commit `9bfaa45`).
  The configuration file now has SHA-256 `0ecae1189bcc6f9723b99c35f5033ec271c619a76d7f12a9a6fbfb96a5103165`.
- **The run is started from commit `2d8b492b5e3133abb9d7a8799fbb3506d7a19181` or the commit that adds this
  section**; the day files record which. `run_final.ps1 -CheckOnly` passes on `2d8b492`.
- `run_final.ps1` without `-Hours` runs until stage 3 is complete or 2026-11-06 has passed, writes the results
  and stops. It blocks sleep for as long as it runs, logs everything the window shows to
  `logs/console_<start>.log`, and tries a day that raised an error up to three times.
- **Stopping is safe, by test** (`f09c_interrupt_test.py`, validation trial): Ctrl+C in the middle of a day and a
  killed process in the middle of a CVaR day each lost only the day being solved. The finished day files were
  unchanged byte for byte, no temporary file was left, and the next start continued with the interrupted day.
- On the Desktop: `START elpris-kørsel.bat`, `STATUS elpris-kørsel.bat` and `SÅDAN PASSER DU KØRSLEN.txt`
  (copies in `desktop_files/`). `status_final.ps1` is read-only.
- **Windows Update is not paused.** It needs the Settings app or administrator rights; see the hand-over message.
