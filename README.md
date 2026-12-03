# Stochastic Day-Ahead Bidding for a Battery in DK1

A two-stage stochastic MILP that chooses hourly price-quantity bids for a 1 MW / 2 MWh battery in the Danish DK1 day-ahead market. The bids are chosen against price scenarios built around a machine learning forecast, with and without a CVaR constraint. The strategy is compared with a deterministic predict-then-optimize strategy and with perfect foresight.

Project work in Mathematics-Economics, Aarhus University (Autumn 2026). The thesis is [`thesis/thesis.pdf`](thesis/thesis.pdf), and its LaTeX source is in [`thesis/`](thesis/).

## The Problem

Day-ahead prices in DK1 swing a lot within a day, and a battery earns money by buying in cheap hours and selling in expensive ones. The bids close at noon the day before delivery, so the battery has to commit before it knows the prices. A deterministic strategy schedules the battery on a point forecast as if it were certain. A stochastic strategy submits bids with a price attached, so that a bid is only accepted if the price turns out right. The question is whether that flexibility pays off on real data, and what it costs to protect against bad days.

## The Approach

- **Point forecast:** LightGBM, recalibrated every day on up to four years of data, with features that are all known at the bid deadline (lagged prices, Energinet's wind and solar forecasts, real-time load, calendar). Hyperparameters tuned with Optuna.
- **Scenarios:** 100 scenarios per day from a rolling bootstrap of the forecast's past daily error vectors, which keeps the correlation between hours.
- **Bidding:** a two-stage stochastic MILP in Gurobi with binary acceptance variables per hour and scenario, an optional CVaR constraint (alpha = 0.10 and 0.20, three levels of tightness), and imbalance settlement when the cleared bids are infeasible on the actual prices.
- **Evaluation:** 363 test days from October 2024 to September 2025, realized profit against actual prices, VSS and EVPI, and Diebold-Mariano tests on daily profit.
- **Pre-registered design:** the scenario design, the centring rule and the solver settings were chosen on a validation period (January to September 2024) by rules committed to git before the results they apply to were computed.

## Results

From the final run (`ml/output/final_run/results_test/results.md`):

| Strategy | Profit relative to deterministic | Nov-Feb | Mar-Oct |
|---|---|---|---|
| Perfect foresight | 1.201 | 1.514 | 1.123 |
| Deterministic (D) | 1.000 | 1.000 | 1.000 |
| Expected value (EV) | 0.992 | 1.002 | 0.990 |
| Stochastic (S) | 0.992 | 1.003 | 0.990 |

- The forecast has a 28% lower MAE than a naive forecast (175.8 against 243.0 DKK/MWh).
- The stochastic strategy earns 0.8% less than the deterministic one, and the difference is not significant (DM = -0.97, p = 0.33).
- In-sample the price-dependent bids are worth 0.26% of the deterministic profit, but on the actual prices only 21 of 376 of them cleared. S and EV earn the same on 350 of 363 days.
- A CVaR constraint with kappa = 0.5 removes the extra downside of the stochastic strategy at a cost of about 1% of profit. The tightest setting costs 7 to 13%.

## Key Takeaway

Perfect foresight earns 20% more than the deterministic strategy, while the stochastic bidding model changes profit by less than 1%. For this battery and this market, the value lies in better forecasts, not in a more elaborate bidding model.

## Repository Structure

```
battery-bidding-dk1/
├── data/                       # Download scripts for Energi Data Service (data files not included)
├── ml/
│   ├── 00_explore_data.py ...  # First run: numbered pipeline, steps 00-10
│   ├── 10_summarize.py
│   ├── battery_models.py       # Deterministic LP, stochastic MILP, CVaR, repair problem
│   ├── config.py               # All settings; reads final_run_config.json for the final run
│   ├── scenario_tools.py       # Residual library, scenarios and scoring
│   ├── final/                  # Final run: f03 forecasts ... f10 results, f13 tail figure
│   ├── final_run_config.json   # The configuration of the final run
│   ├── diagnostics/            # Checks and analyses of the first run
│   ├── figures/                # Generated figures
│   ├── output/final_run/       # Final-run results, validation reports, plan_and_decisions.md
│   ├── output_v1/              # First run, frozen (summary files only)
│   ├── requirements.txt
│   └── README.md               # Detailed run order, inputs and outputs of every step
├── thesis/
│   ├── thesis.pdf              # The thesis
│   ├── main.tex, preamble.tex, references.bib
│   └── figures/                # The three result figures
├── run_final.ps1               # Runs the final test-period pipeline (Windows, resumable)
├── status_final.ps1            # Shows how far the final run has come
├── run_overnight.ps1           # Overnight run of the first run's diagnostics 15 and 16
└── README.md
```

## How to Run

```bash
python -m pip install -r ml/requirements.txt
```

Requires Python 3.11 and a Gurobi license (free academic license at [gurobi.com](https://www.gurobi.com/academia/academic-program-and-licenses/)). The data comes from [Energi Data Service](https://www.energidataservice.dk/), which needs no API key.

1. Download the data: `data/Data Fetching.py`, `data/fetch_forecasts.py` and `data/fetch_realtime_load.py`.
2. Build the features and tune the model with the final-run configuration: set `ELPRIS_RUN_CONFIG=ml/final_run_config.json` and run `ml/01_build_features.py` and `ml/02_tune.py`.
3. Validation period: the scripts in `ml/final/` with `--period val` (forecasts, scenario design, centring check, solver pilot).
4. Test period: `powershell -ExecutionPolicy Bypass -File run_final.ps1`, or the scripts in `ml/final/` with `--period test --final-run`. The MILPs took about 190 hours of solver time on one PC; finished days are skipped when the run is restarted. Then `python ml/final/f13_cvar_figure_all_days.py` draws the figure of the lower tail of daily profit.
5. Thesis: `cd thesis` and `latexmk -pdf main`.

`ml/README.md` lists every step with its inputs, outputs and running time. Results depend on the data returned by the API and on the solver's time limits, so a rerun can differ slightly from the saved results.

## Tools

Python, Gurobi, LightGBM, Optuna, Pandas, NumPy, SciPy, Matplotlib, LaTeX
