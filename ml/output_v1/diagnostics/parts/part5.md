## Part 5: de-meaned scenario experiment (plan only, nothing has been run)

### What would be de-meaned

Two ways to do it, and only the first makes the scenario mean equal the point forecast exactly:

- **A. Per day and hour, on the drawn scenarios (recommended).** For each test day subtract the mean
  of that day's 100 drawn residuals in each hour:
  `scen_new[s, t] = scen[s, t] - (scen.mean(axis=0)[t] - forecast[t])`.
  The scenario mean is then the point forecast exactly, and the shape and spread of the scenarios
  around it are untouched. It needs only `scenarios_test.npz`, so it can run on this PC, and it uses
  no information from the test day.
- **B. Per hour, on the library, then redraw.** Subtract the library's hourly mean residual in step 5
  and rerun step 6. This is the cleaner method for the thesis text, but the mean of 100 draws would
  still differ from the point forecast by sampling noise, and it needs the Mac (steps 5-6 are not
  here).

### What changes in the results by construction

- **EV becomes deterministic.** Both solve the same LP, and under A they get the same price vector,
  so x^EV = x^D and EV's realized profit equals D's (443,518 DKK) up to LP ties. EV does not need a
  rerun to know this; the run would recompute it anyway as a check.
- **Only the risk-neutral MILP is informative.** It starts from x^EV = x^D, so the question becomes
  whether the price-dependent bids add realized profit on top of D.
- **Big-M values do not change**, because shifting all scenarios of an hour by the same amount keeps
  `lam_max - lam_min`. The tied-price constraints are also unchanged. Solve times should therefore be
  similar, but this is not guaranteed.

### What would need to change in the code

Nothing in the existing files. `optimization_runs.run_rn_day(inputs, i)` takes the scenarios from the
`inputs` dict, so a new script can swap them:

1. New `ml/diagnostics/15_demeaned_run.py`:
   - `inputs = load_inputs()`, then replace `inputs["scenarios"]` with the de-meaned array (variant A)
     and assert that its mean equals `inputs["forecast"]`.
   - Loop over the days, call `run_rn_day(inputs, i)`, and save the table and arrays per day to
     `ml/output/diagnostics/optimization_days_demeaned/` with the same write-then-rename pattern as
     step 9, so it can be stopped and resumed. `save_atomically` and `keep_awake` would be copied into
     the new script, because `09_optimize_days.py` runs on import and cannot be imported.
   - `--hours` and `--step` arguments (time budget; every n-th day).
2. New `ml/diagnostics/16_demeaned_summary.py`: the step 10 risk-neutral tables on the new folder,
   next to the original numbers on the same days, with the Part 2 bid classification and the Part 4
   test.

The CVaR part is left out. The existing day files and summaries are not touched.

### Runtime estimate

From the existing risk-neutral run (the MILP is 99% of the time; the roughly 100 LPs take under a
second per day):

| Scope | Days | Estimated time |
|---|---|---|
| All test days | 363 | about 9.7 hours (existing total; mean 96 s, median 32 s per day) |
| of which Nov-Feb | 120 | about 6.9 hours (mean 206 s per day) |
| of which Mar-Oct | 243 | about 2.8 hours (mean 41 s per day) |
| Every 3rd day (the CVaR subsample) | 121 | about 3.4 hours |
| Worst case, every MILP at the 300 s limit | 363 | about 30 hours |

Suggested order: run the 121-day subsample first (one evening), look at whether S differs from D at
all, then decide on the remaining 242 days.

### Decisions for you

1. Variant A or B (or A now and B later on the Mac).
2. All 363 days, or the 121-day subsample first.
3. Whether to keep the 300 s limit and 0.1% gap unchanged, which keeps the comparison with the
   existing run like for like.

Waiting for your go-ahead before running any of this.
