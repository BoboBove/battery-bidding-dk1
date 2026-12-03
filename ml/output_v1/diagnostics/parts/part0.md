# Diagnostic report: why EV loses against deterministic, and why stochastic equals EV

Test period 2024-10-01 to 2025-09-30, 363 days. Risk-neutral run complete (363 days), CVaR run
complete (121 days). Nothing was re-solved and no existing script, output or result was changed.
Produced by `ml/diagnostics/11_*.py` to `14_*.py`; all outputs are in `ml/output/diagnostics/`.

## Summary

1. The scenario mean is not the point forecast. Scenarios are the point forecast plus whole-day
   residual vectors drawn from one fixed library of 636 days (2023-01-01 to 2024-09-30), and the
   residuals are not de-meaned: the library's mean residual runs from -70 DKK/MWh at hour 14 to
   +40 at hour 19 (-22 on average). EV therefore optimizes on "point forecast plus a fixed hourly
   tilt".
2. Over the whole test year that tilt points the right way (correlation 0.74 across hours with the
   realized mean error), but the fit is seasonal. In Mar-Oct the midday tilt matches the realized
   error almost exactly (hours 12-14: about -64 in both), while in Nov-Feb the realized error at those
   hours is positive (+17 to +40) and the tilt is -66 to -73. Overall the scenario mean is slightly
   less accurate than the point forecast (MAE 180.8 vs 177.2).
3. The tilt widens the forecast spread, so EV trades more: 2.08 full cycles per day against 1.77 for
   deterministic (1.94 vs 1.48 in Nov-Feb), with more buying at midday and at night. Those extra and
   re-timed trades lose money. 75% of the 11,885 DKK loss falls in Nov-Feb, where EV earns 0.896 of
   deterministic against 0.992 in Mar-Oct, and the 10 worst days alone account for 8,142 DKK.
4. Stochastic equals EV because its bids are EV's bids. On 153 of the 350 equal-profit days the
   submitted bids are literally x^EV. On the other 197 it adds price-dependent bids that never change
   what clears: 367 of the 394 price-dependent bids are purchases accepted in a median of 2% of
   scenarios ("buy only if the price collapses"), and only 3 of them cleared on actual prices.
5. Those tail bids exist because the library has a few extreme days (residuals up to 3,332 DKK/MWh in
   absolute value), which also set the big-M values (median 1,166, maximum 4,149 DKK/MWh).
6. Repair and imbalance settlement are not part of the explanation: the risk-neutral bids were never
   repaired on any of the 363 days and their imbalance result is 0 DKK.
7. The significance of the loss survives the autocorrelation correction: stochastic vs deterministic
   has DM = -2.81, p = 0.005 with a Newey-West variance (lag 5), against -3.37, p = 0.0008 originally.
8. Taken together the numbers suggest the 2.7% is a scenario-centring effect and not an optimization
   effect. With residuals de-meaned so that the scenario mean equals the point forecast, EV becomes
   identical to deterministic by construction, and the open question is only whether the stochastic
   bids then add anything (Part 5, not run).

## Where things live, and where the brief does not match the code

| What | Where | On this PC? |
|---|---|---|
| Point forecast | `02_tune.py`, `03_daily_forecasts.py` -> `daily_forecasts.parquet` | No. Only the test-period forecasts, as `forecast` in `scenarios_test.npz` |
| Residual library | `05_residual_library.py` -> `residual_library.parquet`; start date `LIBRARY_START` in `config.py`, chosen by `04b_select_library_start.py` | No |
| Scenario generation | `06_scenarios.py` with `scenario_tools.py` -> `scenarios_test.npz`; `N_SCENARIOS = 100`, `SEED = 42` in `config.py` | Output only |
| Deterministic and EV | `battery_models.solve_dispatch`, called in `optimization_runs.run_rn_day` on the point forecast and on the scenario mean | Yes |
| Stochastic and CVaR MILPs | `battery_models.solve_bidding`, called in `run_rn_day` and `run_cvar_day`; driver `09_optimize_days.py` | Yes |
| Realized profit | `battery_models.profit` for schedules; `battery_models.realize_stochastic` (clear, feasibility check, repair, imbalance) for bids; totals and tests in `10_summarize.py` | Yes |

Points where the brief differs from how the code works:

- **Deterministic and EV are LPs, not MILPs.** Both are the same linear program on two different
  price vectors. Only the stochastic and CVaR problems are MILPs.
- **Steps 0-8 and the residual library file are not on this PC** (it only has the optimization
  package). The library in Part 1 is reconstructed from the scenarios, which recovers its values
  exactly but not its dates, so the library cannot be split by season. Whether residuals are
  de-meaned is answered from the data, not by reading steps 5-6.
- **Repair and imbalance apply only to the stochastic bids.** Deterministic, EV and perfect foresight
  are feasible schedules bid quantity-only, so "was repair triggered for EV" is not applicable.
- **"Never cleared in any scenario" is the same as "no bid"** in the saved files, because the
  post-processing sets such a bid's quantity to 0.
- **13 differing days:** 2 of them differ by less than 0.0001 DKK (solver rounding), so 11 days
  differ in substance.
- **Mar-Oct** in the test year means October 2024 plus March to September 2025.
- **Step 10 only runs two of the four DM comparisons** (S vs D and S vs EV). The other two "original"
  values in Part 4 use the same formula.
