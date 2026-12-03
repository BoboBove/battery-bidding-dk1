"""
Final run, preparation: test of the fallback path on one validation day.

battery_models.FORCE_CHECK_FAILURE makes the consistency check of
canonical_bids reject every solver solution. The day is then run through the
same functions as the final run (optimization_runs.run_rn_day and
run_cvar_day with config.FALLBACK_ON_BID_CHECK). Expected, and asserted here:

  - every MILP is solved twice (the second time with Seed = 1) and then
    replaced by the quantity-only bids of x^EV, with status "fallback"
  - the risk-neutral fallback bids are x^EV, so S earns exactly what EV earns
  - every CVaR configuration gets the same bids and the same profit
  - no day is left out: both day tables come back complete

Run it with the trial configuration (short time limits). Nothing is saved.

Usage (from the project folder):
  $env:ELPRIS_RUN_CONFIG = "ml\\final_run_trial_config.json"; python ml/final/f09b_fallback_test.py
"""

import common
import numpy as np
import pandas as pd

import battery_models
from config import ALPHAS, FALLBACK_ON_BID_CHECK, KAPPAS, OUT_DIR, TIME_LIMIT
from optimization_runs import run_cvar_day, run_rn_day

DATE = "2024-08-27"   # a pilot day that solves quickly
assert FALLBACK_ON_BID_CHECK, "the run configuration must set fallback_on_bid_check"
assert TIME_LIMIT <= 60, "use the trial configuration; this test solves 18 MILPs to their time limit"

data = np.load(OUT_DIR / "scenarios_val.npz")
dates = [str(d) for d in data["dates"]]
imbalance = (pd.read_parquet(OUT_DIR / "imbalance_prices_val.parquet")
             .pivot(index="date", columns="hour", values="imbalance_price"))
inputs = {"dates": dates, "actual": data["actual"], "forecast": data["forecast"], "scenarios": data["scenarios"],
          "imbalance": imbalance.to_numpy()}
i = dates.index(DATE)

battery_models.FORCE_CHECK_FAILURE = True
table, rn_solution, arrays = run_rn_day(inputs, i)
cvar_table, cvar_arrays = run_cvar_day(inputs, i, rn_solution)
battery_models.FORCE_CHECK_FAILURE = False

s = table[table["strategy"] == "S"].iloc[0]
ev = table[table["strategy"] == "EV"].iloc[0]
assert s["milp_status"] == "fallback" and bool(s["fallback"]) and s["check_failures"] == 2
assert np.allclose(arrays["S_RN_qb"], arrays["EV_c"]) and np.allclose(arrays["S_RN_qs"], arrays["EV_d"])
assert np.isposinf(arrays["S_RN_pb"][arrays["S_RN_qb"] > 0]).all() and np.isneginf(arrays["S_RN_ps"][arrays["S_RN_qs"] > 0]).all()
assert np.isclose(s["profit"], ev["profit"]) and not s["repair_needed"] and np.isclose(s["vss"], 0)
assert len(cvar_table) == len(ALPHAS) * (1 + len(KAPPAS))
assert (cvar_table["milp_status"] == "fallback").all() and cvar_table["fallback"].all()
configs = cvar_table[cvar_table["strategy"] == "S"]
assert np.allclose(configs["profit"], ev["profit"])

print(f"\n{DATE}: fallback path works.")
print(pd.concat([table[["strategy", "profit", "milp_status", "fallback", "check_failures", "check_mismatch"]],
                 cvar_table[["strategy", "alpha", "kappa", "profit", "milp_status", "fallback", "check_failures",
                             "check_mismatch"]]]).to_string(index=False))
common.Log("f09b_fallback_test").line(f"{DATE}: {1 + len(cvar_table)} MILPs forced to fail the check twice, all fell "
                                      "back to the quantity-only bids of x^EV; S and every CVaR configuration earn the EV profit")
