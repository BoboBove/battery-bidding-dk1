# Pipeline: point forecast, price scenarios and battery optimization

Run the scripts in order from the project folder. Each step reads the files
the previous step wrote to `ml/output/`.

| Step | Script | Thesis section | Output |
|---|---|---|---|
| 0 | `00_explore_data.py` | Background (data exploration) | figures 01-08 |
| 1 | `01_build_features.py` | Data | `features.parquet` |
| 2 | `02_tune.py` | Hyperparameter tuning | `params_tuned.json` |
| 3 | `03_daily_forecasts.py` | Daily recalibration | `daily_forecasts.parquet` |
| 4 | `04_evaluate_forecast.py` | Validation and evaluation | MAE, Diebold-Mariano, figure |
| 4b | `04b_select_library_start.py` | From point forecasts to scenarios | `library_selection_val.csv` |
| 5 | `05_residual_library.py` | From point forecasts to scenarios | `residual_library.parquet` |
| 6 | `06_scenarios.py` | From point forecasts to scenarios | `scenarios_test.npz` |
| 7 | `07_evaluate_scenarios.py` | From point forecasts to scenarios | coverage, CRPS, figures |
| 8 | `08_imbalance_prices.py` | Optimization (repair step) | `imbalance_prices_test.parquet` |
| 9 | `09_optimize_days.py` | Model formulation | `optimization_days/` (one file per day and part) |
| 10 | `10_summarize.py` | VSS/EVPI and Evaluation | summary tables, Diebold-Mariano |

```
python3 ml/00_explore_data.py   # and so on, up to 10 (04b runs between 04 and 05)
```

## Folder layout

Everything lives in one project folder. All paths are built from the location of `config.py`, so
the scripts can be started from any folder and the project folder can be moved or renamed.

```
elpris_run/
  .gitignore
  run_overnight.ps1         overnight run of diagnostics 15 and 16 (Windows)
  data/                     raw downloads from Energi Data Service and the two scripts that fetch them
    Data Fetching.py, fetch_forecasts.py
    spotprices.parquet, production_consumption.parquet, wind_solar_forecasts.parquet
  ml/
    README.md, requirements.txt
    config.py               all settings and paths
    scenario_tools.py       shared by steps 4b and 5-7
    battery_models.py, optimization_runs.py      shared by steps 9-10 and the diagnostics
    check_setup.py, collect_results.py, make_package.py, reference_day1_mac.json
    00_explore_data.py ... 10_summarize.py       the numbered pipeline
    diagnostics/            diag_common.py, run_tools.py, 11_*.py ... 18_*.py
    figures/                figures written by steps 0, 4 and 7
    output/                 everything the pipeline produces
      optimization_days/    one set of files per day and part (step 9)
      diagnostics/          reports, tables and day files of the diagnostics
```

Git tracks the code, the README, the summaries, reports and figures. The raw data, the parquet and
npz outputs and the day-file folders are left out (see `.gitignore`).

## Run order: what each step reads and writes

Paths are relative to the project folder. `output/` means `ml/output/`.

| Step | Script | Reads | Writes | Speed |
|---|---|---|---|---|
| data | `data/Data Fetching.py` | Energi Data Service API | `data/spotprices.parquet`, `data/production_consumption.parquet` | minutes (rate-limited download) |
| data | `data/fetch_forecasts.py` | Energi Data Service API | `data/wind_solar_forecasts.parquet` | about a minute |
| 0 | `00_explore_data.py` | `data/spotprices.parquet` | `ml/figures/01_*.png` to `08_*.png` | fast |
| 1 | `01_build_features.py` | the three files in `data/` | `output/features.parquet` | fast |
| 2 | `02_tune.py` | `features.parquet` | `output/params_tuned.json` | **slow**: 50 Optuna trials, up to 3,000 trees each |
| 3 | `03_daily_forecasts.py` | `features.parquet`, `params_tuned.json` | `output/daily_forecasts.parquet` | **slow**: 1,545 model fits of 2,562 trees |
| 4 | `04_evaluate_forecast.py` | `daily_forecasts.parquet`, `features.parquet` | `ml/figures/forecast_test_week.png` | fast |
| 4b | `04b_select_library_start.py` | `daily_forecasts.parquet` | `output/library_selection_val.csv` | fast; then set `LIBRARY_START` in `config.py` by hand |
| 5 | `05_residual_library.py` | `daily_forecasts.parquet` | `output/residual_library.parquet` | fast |
| 6 | `06_scenarios.py` | `daily_forecasts.parquet`, `residual_library.parquet` | `output/scenarios_test.npz` | fast |
| 7 | `07_evaluate_scenarios.py` | `scenarios_test.npz` | `ml/figures/scenario_calibration.png`, `scenario_fan.png` | fast |
| 8 | `08_imbalance_prices.py` | Energi Data Service API, `features.parquet` | `output/imbalance_prices_test.parquet` | about a minute (download) |
| 9 | `09_optimize_days.py` | `scenarios_test.npz`, `imbalance_prices_test.parquet` | `output/optimization_days/` | **very slow**: about 10 hours for the risk-neutral part, far longer for the CVaR part; resumable |
| 10 | `10_summarize.py` | `optimization_days/` | `output/summary_rn.csv`, `summary_cvar.csv` | fast |
| 11-14 | `diagnostics/11_*.py` to `14_*.py` | `scenarios_test.npz`, `optimization_days/` | `output/diagnostics/part*.csv`, `parts/`, `report.md`, `hourly_bias.png` | fast |
| 15 | `diagnostics/15_demeaned_run.py` | as step 9 | `output/diagnostics/optimization_days_demeaned/` | **very slow**: MILPs, about 13 hours; resumable |
| 16 | `diagnostics/16_demeaned_summary.py` | the two day-file folders | `output/diagnostics/demeaned_summary.md` | fast |
| 17 | `diagnostics/17_tight_gap_check.py` | as step 9 | `output/diagnostics/tight_gap_days/`, `tight_gap_check.md` | **slow**: 10 MILPs, up to 20 minutes each |
| 18 | `diagnostics/18_thesis_checks.py` | saved files only | `output/diagnostics/thesis_checks.md`, `risk_return_frontier.pdf` and `.png` | fast |

Things to know before rerunning a step:

- Every step overwrites its output. Steps 6 and 8 write the two inputs that every optimization
  result depends on. Step 6 is deterministic and reproduces the saved `scenarios_test.npz` exactly
  from the saved `daily_forecasts.parquet` and `residual_library.parquet`. Step 8 and the two data
  scripts download again, so their result depends on what the API returns that day.
- Steps 9, 15 and 17 skip days that are already saved.
- **Package versions.** `requirements.txt` pins numpy, pandas, pyarrow, scipy and gurobipy to the
  Mac's versions. The versions of lightgbm, optuna, matplotlib and requests used on the Mac were
  not recorded, so they are pinned to the versions installed on the Windows PC. A refit of steps 2
  or 3 here may therefore differ slightly from the forecasts made on the Mac.

All settings (split dates, library start, feature list, number of scenarios) live in `config.py`.
`scenario_tools.py` holds the scenario and scoring functions that steps 4b
and 5-7 share, so the validation choice and the test run compute exactly the
same things.

The forecasting model follows Lago et al. (2021, Applied Energy):
- Features (Sec. 4.1): all 24 prices of days d-1, d-2, d-3 and d-7;
  Energinet's day-ahead wind and solar forecasts for the same hour on d-1 and
  d-7; realized consumption at the same hour on d-2 and d-7; hour, month,
  holidays and seven weekday dummies. Step 1 checks that every feature is
  known before the bid deadline at noon on d-1.
- Hyperparameters, including the number of trees, are tuned once with Optuna
  (step 2).
- Daily recalibration (Sec. 5.6): the model is refit every day on the last 4
  years of data up to d-1 and forecasts day d (step 3). The residual library
  consists of these daily recalibrated forecast errors.

## Data notes

- Source: Energi Data Service (Energinet).
  - `Elspotprices`: hourly DK1 day-ahead prices in DKK/MWh (the target), fetched by `data/Data Fetching.py`.
  - `ProductionConsumptionSettlement`: hourly realized consumption (a feature), fetched by the same script.
  - `Forecasts_Hour`: Energinet's day-ahead wind and solar forecasts, fetched by
    `data/fetch_forecasts.py`. The forecast for a day is published at 18:00 the
    day before, after the bid deadline, so only the forecasts for d-1 and d-7
    are used. Missing values (a few days) are left missing.
- Period: 2020-01-01 to 2025-09-30. Day-ahead moved to 15-minute resolution
  on 1 Oct 2025, so we stop there to keep one resolution.
- Split (Danish delivery dates, both ends included, set in `config.py` only):
  - train: 2021-01-01 to 2023-12-31 (1,089 days)
  - validation: 2024-01-01 to 2024-09-30 (273 days)
  - test: 2024-10-01 to 2025-09-30 (363 days)

  2020 is left out because of COVID. The test period is one full year at the
  end of the data, following Lago et al. (2021, Applied Energy, Sec. 5.1 and 7).
- Daylight-saving days (23 or 25 hours) are dropped, so every day has 24 hours.
  In the test period this removes 2024-10-27 and 2025-03-30.
- The residual library (step 5) uses walk-forward half-year blocks up to
  the day before the test period (the last block, July to September 2024,
  is three months long). Only residuals from `LIBRARY_START` (2023-01-01)
  onward are kept. Step 4b chose that date as the candidate with the lowest
  CRPS on the validation period, using only residuals from before
  validation. The test period played no part in the choice.
- Imbalance prices (step 8): `RegulatingBalancePowerdata` (hourly) up to and
  including 2025-03-04 12:00 Danish time, then `ImbalancePrice` (15-minute),
  averaged to hourly. The average is exact for an hourly schedule.
- Limitation: the day-ahead wind and solar forecast for the delivery day
  itself comes too late to use, and Energi Data Service has no consumption
  forecast. Realized consumption is treated as known when the day ends; in
  practice settlement data is published with a delay.

## Optimization (steps 9 and 10)

- The models are in `battery_models.py`, and the work for one day is in
  `optimization_runs.py`. Battery constants, the solver stopping rule
  (0.1% MIP gap or 300 s) and the CVaR settings are in `config.py`.
- Step 9 runs two parts in this order: the risk-neutral part on all 363 test
  days, then the CVaR part on every 3rd test day (121 days) for
  alpha in {0.10, 0.20} and kappa in {0.25, 0.5, 1}. Changing `CVAR_DAY_STEP`
  to 2 or 1 later only runs the days that are missing.
- Every finished day and part is saved as its own file in
  `ml/output/optimization_days/`, written under a temporary name and renamed
  when complete. The run can be stopped at any time and resumed; finished
  days are never run again.
- Step 10 reads those files and can be run at any point.

## Running on Windows

The optimization is meant to run on a separate Windows PC in night sessions.
On the Mac, `python3 ml/make_package.py` builds `elpris_optimization_package.zip`
with everything the run needs.

1. **Install Python 3.13** from https://www.python.org/downloads/windows/.
   In the installer, tick "Add python.exe to PATH".
2. **Unpack the zip** to a folder outside OneDrive, for example
   `C:\elpris_run`. OneDrive syncing can interfere with the day files being
   written and renamed. Open a Command Prompt in that folder:
   ```
   cd C:\elpris_run
   ```
3. **Install the packages** (the optimization packages in the exact versions from the Mac):
   ```
   python -m pip install -r ml\requirements.txt
   ```
4. **Get the Gurobi academic license.** The pip package alone only solves
   small models, which is not enough here.
   - Register at https://www.gurobi.com/academia/academic-program-and-licenses/
     with your university email and request a Named-User Academic license.
     The license page shows a command like `grbgetkey xxxxxxxx-xxxx-...`.
   - `grbgetkey` comes with the full Gurobi Optimizer installer for Windows,
     available from the same site.
   - Run the `grbgetkey` command **while connected to the university
     network or VPN**, because Gurobi checks that the request comes from an
     academic domain. Accept the default location for the license file.
5. **Check the setup:**
   ```
   python ml\check_setup.py
   ```
   It checks Python, the packages, the license and the input files. It then
   solves the risk-neutral part of the first test day, which takes up to
   about 5 minutes, and compares it with the Mac. All lines must say OK. A
   NOTE on S_RN is fine if the RP check passes.
6. **Start a session:**
   ```
   python ml\09_optimize_days.py --hours 10
   ```
   It first prints how many days are left and about how many 10-hour
   sessions that is. It keeps the PC awake while it runs. After 10 hours it
   finishes the day it is on, saves it and exits.
   Before leaving it overnight, pause Windows Update in Settings, because an
   automatic restart would cut the session short.
7. **Resume** the next night with exactly the same command. Finished days are
   skipped. If the PC crashes or loses power, only the day in progress is
   lost. `Ctrl+C` stops a session the same way.
8. **Bring the results back:**
   ```
   python ml\collect_results.py
   ```
   This writes `optimization_results_<pc name>_<date>.zip` in the run folder.
   Copy it to the Mac, unpack it in the project folder (the one containing
   `ml/`), and run `python3 ml/10_summarize.py`. The zip can be collected
   after any session to look at partial results.

## Final run

The results in `ml/output_v1/` (v1) are frozen: a complete, read-only copy of `ml/output/` as it stood
before the final run was prepared, with a hash of every file in `ml/output_v1_manifest.csv`. The final
run writes to `ml/output/final_run/` and is described in `ml/output/final_run/plan_and_decisions.md`.

- **One configuration file decides the run:** `ml/final_run_config.json`. `config.py` reads it when the
  environment variable `ELPRIS_RUN_CONFIG` points to it (the scripts in `ml/final/` set this
  themselves), replaces the v1 settings with its values and sends every output to its folder.
  Without the variable, every numbered script behaves as it did for v1.
- **What differs from v1:** the two consumption features come from the real-time load
  (`data/fetch_realtime_load.py`, dataset `ElectricityProdex5MinRealtime`) instead of settlement data,
  the hyperparameters are retuned on those features, and the scenario design and solver settings are
  the ones chosen on the validation period (see the plan).
- **Scripts** (`ml/final/`): `f03_forecasts.py` (daily refits, resumable), `f04_forecast_eval.py`,
  `f04b_seed_check.py`, `f05_scenario_design.py` (validation comparison of the scenario designs),
  `f06_scenarios.py`, `f08_imbalance.py`, `f09_solver_pilot.py`, `f09_optimize.py` (resumable),
  `f10_results.py` (the tables, numbers and first two figures of the results chapters),
  `f13_cvar_figure_all_days.py` (the figure of the lower tail of daily profit, test period, read from
  the saved days). Each of f03 to f10 works on one period. The test period needs `--final-run` and a git tree without uncommitted changes, and every
  output carries the commit and the hash of the configuration.
- **Start the final run** from the project folder, one night at a time, with the same command:
  ```
  powershell -ExecutionPolicy Bypass -File run_final.ps1 -Hours 10
  ```
  Finished forecast days and optimization days are skipped. Close other programs first: a MILP that
  stops at the time limit returns whatever the solver reached in that time.
- **Reproduce v1:** run the numbered scripts without `ELPRIS_RUN_CONFIG`. They then write to
  `ml/output/` as before. (Step 01 with the v1 settings rebuilds `ml/output_v1/features.parquet` byte
  for byte.)

## Thesis figures

`python ml/diagnostics/20_thesis_figures.py` writes the three figures of the results section
(`daily_profit_by_strategy`, `cumulative_profit` and `risk_return_frontier`) as PDF and PNG to
`ml/figures/thesis/`, and the numbers behind them to `ml/output/diagnostics/thesis_figures.md`. It only reads
saved files. All three figures share one style, set in `thesis_style()` in that script.

The figures in the thesis itself come from the final run: `ml/final/f10_results.py` and
`ml/final/f13_cvar_figure_all_days.py` write them to `ml/output/final_run/results_test/figures/`, and
`thesis/figures/` holds copies of the PDFs, which `\graphicspath{{figures/}}` in `preamble.tex` finds.
