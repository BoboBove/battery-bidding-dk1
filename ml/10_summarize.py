"""
Step 10: Summarize the saved optimization results
(thesis: "Value of the stochastic solution and of perfect information" and "Evaluation").

Reads the day files in ml/output/optimization_days/ and can be run at any
point, also while the optimization is only partly done. It uses whatever days
are finished and prints how many that is.

Risk-neutral part (all finished days):
  - realized profit of perfect foresight, deterministic, expected value and
    the risk-neutral stochastic strategy
  - in-sample VSS and EVPI (Birge & Louveaux 2011, Sec. 4.1-4.2)
  - the realized differences (eq:realized_gaps)
  - repair share, deviation volume and net imbalance result
  - simultaneous charging hours and full charge cycles per strategy
  - the distribution of final MIP gaps
  - Diebold-Mariano tests and the autocorrelation of the daily differences
CVaR part (finished CVaR days, a subsample of the test days):
  - realized profit per (alpha, kappa), with the risk-neutral strategy and the
    deterministic strategy on the same days as reference
  - repair, imbalance and gaps per configuration
  - Diebold-Mariano against the deterministic strategy, descriptive only

All sums are divided by the total deterministic profit over the same days,
because daily ratios blow up on days where the deterministic profit is close
to zero (thesis).

Output: printed tables, ml/output/summary_rn.csv and ml/output/summary_cvar.csv
"""

import numpy as np
import pandas as pd
from scipy import stats

from config import OPT_DAYS_DIR, OUT_DIR


def diebold_mariano(profit_a, profit_b):
    """
    Two-sided Diebold-Mariano test of equal expected daily profit.

    The loss on a day is minus the realized profit, so the loss differential
    of strategies A and B is Pi^B_d - Pi^A_d (thesis, "Evaluation"). The
    statistic follows Lago et al. (2021), Applied Energy 293, eq. (11):
    the sample mean of the differentials divided by their sample standard
    deviation, times sqrt(N), compared with the standard normal distribution.
    There is no correction for serial correlation. The autocorrelations
    printed below show whether that is defensible.
    """
    diff = np.asarray(profit_b) - np.asarray(profit_a)
    dm = diff.mean() / diff.std(ddof=1) * np.sqrt(len(diff))
    p_value = 2 * (1 - stats.norm.cdf(abs(dm)))
    return dm, p_value


def read_part(part):
    files = sorted(OPT_DAYS_DIR.glob(f"*_{part}.parquet"))
    return pd.concat([pd.read_parquet(f) for f in files], ignore_index=True) if files else None


def label(row):
    """A short name per configuration, e.g. "S a=0.10 k=0.25"; the risk-neutral one is "S RN"."""
    if row["strategy"] != "S":
        return row["strategy"]
    return "S RN" if row["kappa"] == 0 else f"S a={row['alpha']:.2f} k={row['kappa']:.2f}"


def strategy_stats(rows):
    """
    Operation statistics for every strategy: hours with simultaneous charging
    and discharging (summed over days, on the physical dispatch) and full
    charge cycles per day (energy taken out of storage / capacity, see
    battery_models.full_cycles).
    """
    return rows.groupby("config").agg(
        simultaneous_hours=("simultaneous_hours", "sum"),
        full_cycles_per_day=("full_cycles", "mean"),
    )


def stochastic_stats(rows):
    """Repair, imbalance and solver statistics per stochastic configuration."""
    return rows[rows["strategy"] == "S"].groupby("config").agg(
        repair_share=("repair_needed", "mean"),
        deviation_volume=("deviation_volume", "sum"),
        net_imbalance=("imbalance_result", "sum"),
        price_dependent_bids=("price_dependent_bids", "mean"),
        simultaneous_scenario_hours=("simultaneous_scenario_hours", "sum"),
        time_limit_share=("time_limit_hit", "mean"),
        median_gap=("milp_gap", "median"),
        max_gap=("milp_gap", "max"),
    )


rn_rows = read_part("rn")
if rn_rows is None:
    raise SystemExit(f"No finished days in {OPT_DAYS_DIR} yet.")
rn_rows["config"] = rn_rows.apply(label, axis=1)
daily = rn_rows.pivot(index="date", columns="config", values="profit").sort_index()
total_d = daily["D"].sum()   # the normalizing constant for the risk-neutral part
n = len(daily)

print(f"RISK-NEUTRAL PART: {n} finished test days. Total deterministic profit {total_d:,.0f} DKK\n")
summary = pd.DataFrame({"total_profit": daily.sum(), "relative_to_D": daily.sum() / total_d})
summary = summary.join(strategy_stats(rn_rows)).join(stochastic_stats(rn_rows))
summary.to_csv(OUT_DIR / "summary_rn.csv")
print(summary.round(4).to_string(), "\n")

# In-sample VSS and EVPI, risk-neutral only (thesis). If a MILP stopped
# early, RP is its incumbent, so VSS is a lower bound and EVPI an upper bound,
# both off by at most z^B - z^I.
s_rn = rn_rows[rn_rows["config"] == "S RN"]
print("In-sample, relative to total deterministic profit:")
print(f"  VSS  = sum(RP - EEV) / sum(Pi^D) = {s_rn['vss'].sum() / total_d:.4f}")
print(f"  EVPI = sum(WS - RP)  / sum(Pi^D) = {s_rn['evpi'].sum() / total_d:.4f}")
print(f"  at most off by sum(z^B - z^I) / sum(Pi^D) = "
      f"{(s_rn['rp_bound'] - s_rn['rp']).sum() / total_d:.4f}\n")

print("Realized differences (eq:realized_gaps), relative to total deterministic profit:")
print(f"  sum(Pi^S - Pi^D)  = {(daily['S RN'] - daily['D']).sum() / total_d:.4f}")
print(f"  sum(Pi^S - Pi^EV) = {(daily['S RN'] - daily['EV']).sum() / total_d:.4f}")
print(f"  sum(Pi^PF - Pi^S) = {(daily['PF'] - daily['S RN']).sum() / total_d:.4f}\n")

# The primary test is risk-neutral stochastic vs deterministic, the second
# vs expected value (thesis, "Evaluation").
print("Diebold-Mariano, two-sided, H0: equal expected daily profit")
for a, b, role in [("D", "S RN", "primary"), ("EV", "S RN", "second")]:
    dm, p = diebold_mariano(daily[a], daily[b])
    print(f"  {b} vs {a:<3} DM = {dm:6.2f}  p = {p:.4f}  ({role})")

# The test above assumes no serial correlation in the daily differences.
# Under that assumption a sample autocorrelation lies within +-1.96/sqrt(N)
# about 95% of the time (Bartlett's approximation).
print("\nAutocorrelation of the daily profit differences, lags 1-7:")
for a, b in [("D", "S RN"), ("EV", "S RN")]:
    diff = daily[b] - daily[a]
    print(f"  {b} - {a}: " + "  ".join(f"{lag}: {diff.autocorr(lag):+.3f}" for lag in range(1, 8)))
print(f"  95% band under no autocorrelation: +-{1.96 / np.sqrt(n):.3f}\n")

# Distribution of final MIP gaps over the test period (thesis, "Solving the
# mixed-integer programs")
print("Final MIP gaps of the risk-neutral MILPs:")
print(s_rn["milp_gap"].describe(percentiles=[0.5, 0.9]).round(4).to_string(), "\n")

cvar_rows = read_part("cvar")
if cvar_rows is None:
    raise SystemExit("CVAR PART: no finished days yet.")
cvar_rows["config"] = cvar_rows.apply(label, axis=1)
results = cvar_rows[cvar_rows["strategy"] == "S"]
cvar_daily = results.pivot(index="date", columns="config", values="profit").sort_index()
# Reference strategies on exactly the same days
cvar_daily = daily.loc[cvar_daily.index, ["PF", "D", "EV", "S RN"]].join(cvar_daily)
total_d_cvar = cvar_daily["D"].sum()

print(f"CVAR PART: {len(cvar_daily)} finished days. "
      f"Deterministic profit on these days {total_d_cvar:,.0f} DKK\n")
cvar_summary = pd.DataFrame({"total_profit": cvar_daily.sum(),
                             "relative_to_D": cvar_daily.sum() / total_d_cvar})
cvar_summary = cvar_summary.join(strategy_stats(pd.concat([rn_rows[rn_rows["date"].isin(cvar_daily.index)],
                                                           results])))
cvar_summary = cvar_summary.join(stochastic_stats(results))
cvar_summary["mean_in_sample_cvar"] = results.groupby("config")["in_sample_cvar"].mean()
cvar_summary.to_csv(OUT_DIR / "summary_cvar.csv")
print(cvar_summary.round(4).to_string(), "\n")

gaps = cvar_rows["milp_gap"]
print("Final MIP gaps of the CVaR MILPs (CVaR^max and constrained):")
print(gaps.describe(percentiles=[0.5, 0.9]).round(4).to_string(), "\n")

# Descriptive only: many tests raise the chance of a false positive
# (thesis, citing Hastie et al. 2009, Sec. 18.7).
print("Diebold-Mariano against the deterministic strategy, descriptive only")
for config in [c for c in cvar_daily.columns if c.startswith("S a=")]:
    dm, p = diebold_mariano(cvar_daily["D"], cvar_daily[config])
    print(f"  {config:>18} vs D   DM = {dm:6.2f}  p = {p:.4f}")
