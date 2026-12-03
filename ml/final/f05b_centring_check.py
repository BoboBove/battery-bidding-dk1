"""
Final run, preparation: decide the centring by the validation profit of EV
against D (Amendment 1 of validation/preregistration.md, committed before this
script was run).

D is the dispatch LP on the point forecast, EV the same LP on the scenario
mean, both settled on the actual validation prices. The scenarios are the
design the CRPS rule chose, whatever the run configuration says now:
no centring, rolling library from 2023-07-01, 100 scenarios, seed 42.
No MILP is solved and no row of the test period is loaded.

Rule: if EV's total realized profit over the 273 validation days is below
D's, centring = mean (same library); otherwise centring = none.

Usage (from the project folder): python ml/final/f05b_centring_check.py

Input:  <out>/daily_forecasts.parquet, <out>/validation/scenario_design.csv
Output: <out>/validation/centring_check.md, .csv (daily profits) and centring_choice.json
"""

import json

import common
import numpy as np
import pandas as pd

import scenario_tools
from battery_models import profit, solve_dispatch
from config import DAILY_FORECASTS_PATH, OUT_DIR, TARGET
from scenario_tools import daily_matrix, draw_scenarios_by_day

START, LIBRARY, CENTRING = "2023-07-01", "rolling", "none"   # the design chosen by the CRPS rule
VAL_DIR = OUT_DIR / "validation"
assert scenario_tools.SEED == 42 and scenario_tools.N_SCENARIOS == 100

fc = common.before_test(pd.read_parquet(DAILY_FORECASTS_PATH))
fc["residual"] = fc[TARGET] - fc["forecast"]
residuals = daily_matrix(fc, "residual")
val = common.period_days(fc, "val")
forecast, actual = daily_matrix(val, "forecast"), daily_matrix(val, TARGET)
dates = forecast.index
first = np.full(len(dates), residuals.index.searchsorted(pd.Timestamp(START)))
last = residuals.index.searchsorted(dates)   # the library of day d ends with d-1
scenarios = draw_scenarios_by_day(forecast.to_numpy(), residuals.to_numpy(), first, last)
mean = scenarios.mean(axis=1)
forecast, actual = forecast.to_numpy(), actual.to_numpy()

rows = []
for i, date in enumerate(dates):
    c_d, d_d, _ = solve_dispatch(forecast[i])
    c_ev, d_ev, _ = solve_dispatch(mean[i])
    c_pf, d_pf, _ = solve_dispatch(actual[i])
    rows.append({"date": date, "D": profit(c_d, d_d, actual[i]), "EV": profit(c_ev, d_ev, actual[i]),
                 "PF": profit(c_pf, d_pf, actual[i]),
                 "same_schedule": bool(np.allclose(c_d, c_ev, atol=1e-6) and np.allclose(d_d, d_ev, atol=1e-6))})
daily = pd.DataFrame(rows)
daily.to_csv(VAL_DIR / "centring_check.csv", index=False)
common.write_stamp(VAL_DIR / "centring_check.csv")

masks = common.season_masks(dates)
profit_rows, dm_rows, accuracy_rows = [], [], []
for season, mask in masks.items():
    part = daily[mask]
    diff = (part["EV"] - part["D"]).to_numpy()
    profit_rows.append({"season": {"all": "all", "Nov-Feb": "January-February", "Mar-Oct": "March-September"}[season],
                        "days": len(part), "total D": part["D"].sum(), "total EV": part["EV"].sum(),
                        "EV / D": part["EV"].sum() / part["D"].sum(), "sum EV - D": diff.sum(),
                        "days EV > D": int((diff > 1e-6).sum()), "days EV < D": int((diff < -1e-6).sum()),
                        "days EV = D": int((np.abs(diff) <= 1e-6).sum()),
                        "PF / D": part["PF"].sum() / part["D"].sum()})
    for lag in (0, 7):
        dm, long_run = common.dm_uniform(diff, lag)
        dm_rows.append({"season": profit_rows[-1]["season"], "N": len(diff), "mean EV - D per day": diff.mean(),
                        "L": lag, "DM": dm, "p two-sided": common.p_two_sided(dm), "variance <= 0": long_run <= 0})
    for name, centre in [("point forecast", forecast), ("scenario mean", mean)]:
        error = centre[mask] - actual[mask]
        accuracy_rows.append({"season": profit_rows[-1]["season"], "centre": name, "MAE": np.abs(error).mean(),
                              "RMSE": np.sqrt((error ** 2).mean()), "bias (centre - actual)": error.mean()})

total_d, total_ev = daily["D"].sum(), daily["EV"].sum()
centring = "mean" if total_ev < total_d else "none"
(VAL_DIR / "centring_choice.json").write_text(json.dumps(
    {"total_D": total_d, "total_EV": total_ev, "EV_over_D": total_ev / total_d, "centring": centring}, indent=1),
    encoding="utf-8")

design = pd.read_csv(VAL_DIR / "scenario_design.csv")
variant = design[(design["library"] == LIBRARY) & (design["start"] == START) & design["centring"].isin(["none", "mean"])]
variant = variant[["centring", "season", "days", "crps", "cov_50", "cov_80", "cov_90", "bias", "width_50", "width_80",
                   "width_90"]].copy()
for c in ["cov_50", "cov_80", "cov_90"]:
    variant[c] = (100 * variant[c]).map("{:.1f}%".format)

text = f"""### Centring decided by the validation profit of EV against D

Written by `ml/final/f05b_centring_check.py`, after Amendment 1 of `preregistration.md` was committed. Validation
period, {len(daily)} days. Scenarios: no centring, rolling library from {START}, 100 scenarios, seed 42. D is
the dispatch LP on the point forecast, EV on the scenario mean; both settled on the actual prices. DKK.

{common.md_table(pd.DataFrame(profit_rows), digits=4)}

EV and D have the same schedule on {int(daily["same_schedule"].sum())} of {len(daily)} days.

Diebold-Mariano on the daily difference EV - D (uniform window; negative means EV earns less):

{common.md_table(pd.DataFrame(dm_rows), digits=4)}

The scenario mean next to the point forecast, DKK/MWh:

{common.md_table(pd.DataFrame(accuracy_rows), digits=2)}

**Rule:** EV's total profit ({total_ev:,.2f}) is {"below" if total_ev < total_d else "not below"} D's
({total_d:,.2f}), so **centring = {centring}**.

Validation scores of the two centrings with this library (from `scenario_design.csv`; widths and CRPS in DKK/MWh,
bias is scenario mean minus actual price):

{common.md_table(variant, digits=2)}
"""
(VAL_DIR / "centring_check.md").write_text(text, encoding="utf-8")
common.write_stamp(VAL_DIR / "centring_check.md")
print(text)
