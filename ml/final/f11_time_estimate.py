"""
Final run, preparation: wall-clock estimate of the final run on this PC.

From the solver pilot (12 validation days, solve times on this PC) and, for the
CVaR configurations the pilot did not run, the v1 solve times as relative
weights. Only solver statistics are read from v1 (status and time per MILP);
no price and no profit.

Two numbers per item:
  pilot      the mean time per day in the pilot times the number of days
  worst case every MILP runs to its time limit

The pilot ran one CVaR configuration, alpha = 0.10 and kappa = 1, the hardest.
For the others the "pilot" column scales its time by how long each
configuration took relative to that one in v1 (mean solve time at the 300 s
limit of v1, so the weights are compressed towards 1 and err on the slow side).

Usage (from the project folder): python ml/final/f11_time_estimate.py

Output: <out>/validation/time_estimate.md and .csv
"""

import common
import numpy as np
import pandas as pd

from config import ML_DIR, OUT_DIR

PILOT = OUT_DIR / "validation" / "solver_pilot"
N_DAYS, N_THIRD = 363, 121
NIGHT = 10.0   # hours


def read(pattern):
    return pd.concat([pd.read_parquet(f) for f in sorted(PILOT.glob(pattern))], ignore_index=True)


rn = read("*_rn.parquet")
variants = read("*_variant_*.parquet")
order_rn = variants[variants["variant"] == "ordering constraints"]
cv = read("*_cvar.parquet")
co = read("*_cvar_order.parquet")

# v1 solve times per CVaR configuration, as weights relative to alpha = 0.10, kappa = 1
v1 = pd.concat([pd.read_parquet(f, columns=["strategy", "alpha", "kappa", "milp_runtime"])
                for f in sorted((ML_DIR / "output_v1" / "optimization_days").glob("*_cvar.parquet"))])
v1_mean = v1.groupby(["strategy", "alpha", "kappa"], dropna=False)["milp_runtime"].mean()
w_max = {a: v1_mean[("CVaRmax", a)].iloc[0] / v1_mean[("CVaRmax", 0.1)].iloc[0] for a in (0.1, 0.2)}
w_con = {(a, k): v1_mean[("S", a, k)] / v1_mean[("S", 0.1, 1.0)] for a in (0.1, 0.2) for k in (0.25, 0.5, 1.0)}

OPTIONS = {
    "stage 2: 6 configurations on 121 days": (N_THIRD, [0.1, 0.2], [0.25, 0.5, 1.0]),
    "stage 3: kappa 0.5 and 1, both alpha, on the other 242 days": (N_DAYS - N_THIRD, [0.1, 0.2], [0.5, 1.0]),
    "a) 6 configurations on 121 days": (N_THIRD, [0.1, 0.2], [0.25, 0.5, 1.0]),
    "b) 6 configurations on 363 days": (N_DAYS, [0.1, 0.2], [0.25, 0.5, 1.0]),
    "c) kappa 0.5 and 1, both alpha, on 363 days": (N_DAYS, [0.1, 0.2], [0.5, 1.0]),
}


def mean_time(table, problem, limit):
    return table[(table["problem"] == problem) & (table["limit"] == limit)]["runtime"].mean()


rows = []
# Risk-neutral part: one MILP per day, plus about 100 small LPs (under a second in v1)
for label, table, limit in [("unchanged model", rn[rn["limit"] == 300], 300), ("unchanged model", rn[rn["limit"] == 900], 900),
                            ("unchanged model", rn[rn["limit"] == 1800], 1800), ("ordering constraints", order_rn, 300)]:
    rows.append({"part": "risk-neutral, 363 days", "model": label, "limit (s)": limit,
                 "pilot: s per day": table["runtime"].mean(),
                 "pilot (h)": table["runtime"].mean() * N_DAYS / 3600, "worst case (h)": limit * N_DAYS / 3600})
for label, table, limits in [("unchanged model", cv, [900, 1800]), ("ordering constraints", co, [300, 900])]:
    for limit in limits:
        t_max, t_con = mean_time(table, "CVaRmax", limit), mean_time(table, "CVaR", limit)
        for option, (days, alphas, kappas) in OPTIONS.items():
            per_day = sum(w_max[a] for a in alphas) * t_max + sum(w_con[(a, k)] for a in alphas for k in kappas) * t_con
            n_milps = len(alphas) * (1 + len(kappas))
            rows.append({"part": f"CVaR {option}", "model": label, "limit (s)": limit, "pilot: s per day": per_day,
                         "pilot (h)": per_day * days / 3600, "worst case (h)": n_milps * limit * days / 3600})
table = pd.DataFrame(rows)
table["pilot (nights)"] = table["pilot (h)"] / NIGHT
table["worst case (nights)"] = table["worst case (h)"] / NIGHT
table.to_csv(OUT_DIR / "validation" / "time_estimate.csv", index=False)

weights = pd.DataFrame([{"configuration": f"CVaR^max, alpha {a:.2f}", "weight": w_max[a]} for a in (0.1, 0.2)]
                       + [{"configuration": f"constrained, alpha {a:.2f}, kappa {k:g}", "weight": w_con[(a, k)]}
                          for a in (0.1, 0.2) for k in (0.25, 0.5, 1.0)])
text = f"""### Time estimate from the pilot

Written by `ml/final/f11_time_estimate.py`. "pilot" is the mean time per pilot day times the number of days;
"worst case" is every MILP at its time limit. A night is {NIGHT:g} hours.

{common.md_table(table, digits=1)}

Weights of the CVaR configurations relative to the one the pilot ran (v1 mean solve times, 121 days, 300 s limit):

{common.md_table(weights, digits=2)}

Mean solve time in the pilot of the configuration it ran (alpha 0.10, kappa 1), seconds:

{common.md_table(pd.DataFrame([{"model": label, "limit (s)": limit, "CVaR^max": mean_time(t, "CVaRmax", limit),
                                "constrained": mean_time(t, "CVaR", limit),
                                "CVaR^max solved": int((t[(t["problem"] == "CVaRmax") & (t["limit"] == limit)]["status"] == "optimal").sum()),
                                "constrained solved": int((t[(t["problem"] == "CVaR") & (t["limit"] == limit)]["status"] == "optimal").sum()),
                                "days": int(t[(t["problem"] == "CVaR") & (t["limit"] == limit)]["date"].nunique())}
                               for label, t, limits in [("unchanged model", cv, [900, 1800]), ("ordering constraints", co, [300, 900])]
                               for limit in limits]), digits=0)}
"""
(OUT_DIR / "validation" / "time_estimate.md").write_text(text, encoding="utf-8")
common.write_stamp(OUT_DIR / "validation" / "time_estimate.md")
print(text)
_ = np
