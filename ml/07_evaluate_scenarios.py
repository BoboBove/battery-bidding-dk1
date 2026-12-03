"""
Step 7: Check that the scenarios are calibrated (thesis: "From point forecasts to scenarios").

  - Empirical coverage: does the central 80% scenario interval contain the
    actual price about 80% of the time? More = too wide, less = too narrow.
  - CRPS: distance between the scenario distribution and the actual price, in
    DKK/MWh. For a single point forecast it equals MAE, so CRPS < point MAE
    means the scenarios add information.

Input:  ml/output/scenarios_test.npz
Output: ml/figures/scenario_calibration.png, ml/figures/scenario_fan.png
"""

import matplotlib.pyplot as plt
import numpy as np

from config import FIG_DIR, SCENARIOS_PATH
from scenario_tools import coverage as coverage_at, crps as crps_score

data = np.load(SCENARIOS_PATH)
scen = data["scenarios"]     # (days, S, 24)
actual = data["actual"]      # (days, 24)
forecast = data["forecast"]  # (days, 24)

# Empirical coverage for central intervals from 10% to 90%.
nominal = np.arange(0.1, 1.0, 0.1)
coverage = [coverage_at(scen, actual, level) for level in nominal]

print("Nominal  Empirical coverage")
for n, c in zip(nominal, coverage):
    print(f"  {n:4.0%}    {c:6.1%}")

# CRPS (formula and source in scenario_tools.crps) next to the point MAE.
# CRPS below MAE means the scenarios add information beyond the point forecast.
crps = crps_score(scen, actual)
mae = np.abs(actual - forecast).mean()
# Mean over days and hours of (scenario mean - realized price), the same bias
# measure used when choosing the library start. Positive means too high.
bias = (scen.mean(axis=1) - actual).mean()
print(f"\nCRPS:           {crps:6.1f} DKK/MWh")
print(f"Point MAE:      {mae:6.1f} DKK/MWh")
print(f"Bias:           {bias:6.1f} DKK/MWh")

# The calibration figure plots empirical against nominal coverage; the diagonal is perfect calibration.
fig, ax = plt.subplots(figsize=(5, 5))
ax.plot(nominal, coverage, marker="o", label="Scenarios")
ax.plot([0, 1], [0, 1], "--", color="gray", label="Perfect calibration")
ax.set_xlabel("Nominal coverage")
ax.set_ylabel("Empirical coverage")
ax.legend()
ax.grid(alpha=0.3)
fig.tight_layout()
fig.savefig(FIG_DIR / "scenario_calibration.png", dpi=150)

# The fan chart shows the scenario spread for the first three test days.
n_days = 3
s = scen[:n_days].transpose(1, 0, 2).reshape(scen.shape[1], -1)  # (S, 72 hours)
hours = np.arange(s.shape[1])
fig, ax = plt.subplots(figsize=(12, 4))
ax.fill_between(hours, *np.quantile(s, [0.05, 0.95], axis=0), alpha=0.2, label="5-95%")
ax.fill_between(hours, *np.quantile(s, [0.25, 0.75], axis=0), alpha=0.3, label="25-75%")
ax.plot(hours, forecast[:n_days].ravel(), "--", label="Point forecast")
ax.plot(hours, actual[:n_days].ravel(), color="black", label="Actual")
ax.set_xlabel(f"Hour (from {data['dates'][0]})")
ax.set_ylabel("DKK/MWh")
ax.legend()
ax.grid(alpha=0.3)
fig.tight_layout()
fig.savefig(FIG_DIR / "scenario_fan.png", dpi=150)
print(f"Saved figures in {FIG_DIR}")
