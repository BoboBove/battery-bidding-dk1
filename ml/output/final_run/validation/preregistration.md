# Rules fixed before the validation results

Written and committed on 2026-10-07, before `ml/final/f05_scenario_design.py` and
`ml/final/f09_solver_pilot.py` were run for the first time and before the new validation forecasts
existed (the retuning was still running). The commit that adds this file is the evidence of the order.
Everything below uses the validation period (2024-01-01 to 2024-09-30, 273 days) or earlier. Nothing
from the test period (2024-10-01 to 2025-09-30) is read.

What was already known when this was written, and is not used by any rule:

- the v1 validation table of step 04b (`ml/output_v1/library_selection_val.csv`): uncentred scenarios,
  fixed library, v1 forecasts; CRPS 99.98 for the start 2023-01-01, 102.06 for 2023-07-01;
- the v1 test results, including the recentred run (diagnostics 15 and 16). They show what mean
  centring did on the test period. The rule below cannot see them: it takes validation CRPS only.

## Step 3: scenario design

**Variants.** 3 x 2 x 4 = 24:

- centring: `none`, `mean`, `median` (`scenario_tools.centre`). The 100 scenarios of a day are first
  drawn as point forecast + residual vector. `mean` then shifts them, per day and hour, by one number
  so that the scenario mean equals the point forecast (as `run_tools.recentre` in the recentred run);
  `median` does the same for the scenario median.
- library: `fixed` or `rolling`, timing rule below.
- library start: 2021-07-01, 2022-07-01, 2023-01-01, 2023-07-01 (`config.LIBRARY_CANDIDATES`, as in 04b).

**Timing rule of the library.** A residual is actual price minus the daily recalibrated forecast of
the same delivery day. For delivery day d the bids close at 12:00 on d-1.

- `fixed`: the library holds the residuals of the delivery days from the start date to 2023-12-31, the
  day before validation starts, for every validation day (as in v1).
- `rolling`: the library for delivery day d holds the residuals of the delivery days from the start
  date to d-1. The residual of day d-1 is known at 12:00 on d-1: its forecast was made before 12:00
  on d-2 and its prices were published about 12:45 on d-2. This is the information set of the
  forecasting model itself, whose training rows for day d end with d-1 (`03_daily_forecasts.py`).
  The library grows by one day per day (expanding window); nothing is dropped from its start.
  Clock-change days have no forecast and no residual.

**Drawing.** 100 scenarios, seed 42, whole days drawn uniformly with replacement
(`scenario_tools.draw_scenarios_by_day`). The generator is restarted from the seed for every variant
and draws the days in order, so with a fixed library the draws are exactly those of
`scenario_tools.draw_scenarios` (v1). The forecasts are the new daily recalibrated ones
(real-time load features, retuned hyperparameters).

**Scores.** `scenario_tools.crps`, `scenario_tools.coverage` at 50, 80 and 90%, the mean of scenario
mean minus actual price (bias), and the mean width of the 50, 80 and 90% intervals. Overall and for
January-February and March-September of the validation period.

**Selection rule.**

1. Take the variant with the lowest CRPS over all 273 days and 24 hours.
2. Every variant with a CRPS at most 1% above that value counts as tied with it.
3. Among the tied variants choose the simplest. The order is lexicographic:
   1. centring: `none` before `mean` before `median`;
   2. library: `fixed` before `rolling`;
   3. the start date is not a matter of simplicity (a longer library is more data, not a simpler
      method). If several tied variants have the same centring and library, the one with the lowest
      CRPS is taken.
   Centring ranks before the library because centring changes what a scenario is (it is no longer
   the forecast plus an observed error) and, with `mean`, makes the expected value strategy identical
   to the deterministic one, whereas a rolling library only changes which observed errors can be
   drawn.
4. Coverage, bias, width, the seasonal scores and the sensitivity to the seed are reported and not
   used. The sensitivity: the same table for seeds 1 to 20, with the standard deviation of the CRPS
   over seeds and how often the rule would pick each variant.

## Step 4: solver pilot

**Days.** The 273 validation days in date order are cut into 12 equal slices and the day at the
middle of each slice is taken: position `floor((k + 0.5) * 273 / 12)` for k = 0..11 (first day =
position 0). The rule uses the calendar only. Three of the twelve fall in January-February 2024.

**What is recorded.** Per day and time limit: status, final gap, solve time, in-sample objective,
bound, and the submitted bids (after `battery_models.canonical_bids`). No bid is cleared against the
actual prices and no realized profit is computed in the pilot.

**How the limits are run.** One model per day, optimized to 300 s, then continued to 900 s and to
1800 s (Gurobi resumes the search when `optimize` is called again), so the 900 s result is what a run
with `TimeLimit = 900` gives. A model that reaches the 0.1% gap stops and keeps that result for the
longer limits.

**Rule for the time limit.** Solver statistics only. Take the smallest of 300, 900 and 1800 s at
which the in-sample objective, summed over the 12 days, is within 0.1% of its value at 1800 s. The
0.1% is the MIP gap of the stopping rule: an improvement smaller than that is one the stopping rule
already treats as not worth solving for. For the CVaR part the same test is applied to the CVaR^max
objective (the constrained objective is not comparable across limits, because its threshold moves with
CVaR^max). If the rule gives a limit whose full run is longer than the nights available, that is
stated with the cost, and the choice is left to the author; the rule is not bent.

**Rule for a formulation change.** A change (big-M per hour and scenario, ordering constraints on the
acceptance binaries, further MIP starts, Gurobi parameters) is tested on the same 12 days at the
300 s limit against the unchanged model. It is proposed only if all three hold:

1. on every day where both models reach the 0.1% gap, the two in-sample objectives differ by at most
   0.1% (the same solution up to the stopping tolerance; whether the bids are identical is reported);
2. on no day is its objective at the limit more than 0.1% below that of the unchanged model;
3. its total solve time over the 12 days is at least 10% lower.

Otherwise the v1 formulation and Gurobi defaults stay.

## Amendment 1, 2026-10-08: centring decided by validation profit of EV against D

Written and committed before `ml/final/f05b_centring_check.py` was run and before D or EV was solved on
any validation day with the chosen design. (Four validation days were solved in the trial runs of the
pipeline with 20 s limits; their profits were printed in a results table of the trial and were not used
for anything.)

Reason: "The pre-registered rule chose the scenario design by CRPS alone. The bids depend mainly
on the scenario mean, and on validation the uncentred scenario mean is 27 DKK/MWh below the
actual price against 4 for the point forecast. The v1 test results showed this bias cost profit;
this amendment is made with that knowledge."

Rule: "Run D and EV with the chosen design (none / rolling / 2023-07-01) on all 273 validation days. If
EV's total realized profit is below D's, set centring = mean with the same library (rolling,
2023-07-01). Otherwise keep centring = none."

D is the dispatch LP on the point forecast and EV the same LP on the scenario mean
(`battery_models.solve_dispatch`), both settled on the actual validation prices. No MILP is solved. The
split by season, the Diebold-Mariano test (uniform window, L = 0 and 7) and the accuracy of the scenario
mean next to the point forecast are reported and not used by the rule.

## Amendment 2, 2026-10-08: three stages, and when stage 3 stops

The optimization of the final run goes in three stages, each finished before the next starts:

1. perfect foresight, D, EV and the risk-neutral stochastic strategy on all 363 test days;
2. all six CVaR configurations on every third test day (121 days);
3. kappa 0.5 and 1 for both alphas on the remaining 242 days.

Stage 2 is reported on its own (six configurations, 121 days). Stage 3 is reported only if it is complete,
and then as kappa 0.5 and 1 on all 363 days; it is never reported on a part of its days.

Stopping rule: "Stage 3 runs until it is complete or until 2026-11-06, whichever comes first; if not complete
by then, it is not reported."

## Amendment 3, 2026-10-08: a day whose bids fail the consistency check

If `battery_models.canonical_bids` finds that the post-processed bids do not reproduce the solver's
in-sample profits (tolerance 0.01 DKK), the size of the mismatch is logged and the MILP is solved once
more with Gurobi `Seed = 1`. If the check fails again, the quantity-only bids of the expected value
schedule x^EV are submitted for that MILP, the day is marked "fallback" in its day file, and the run
continues. No day is left out. The results count and list the fallback days per strategy and
configuration. For a CVaR configuration the fallback bids need not satisfy the CVaR constraint.

The date in the stopping rule of Amendment 2 was filled in on 2026-10-08, before the final run was started: 2026-11-06, the last calendar day on which a stage 3 day is started.
