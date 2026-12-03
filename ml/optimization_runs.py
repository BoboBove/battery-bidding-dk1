"""
The two parts of the optimization for one test day (thesis Sec. 3.5).

  risk-neutral part (every test day):
    perfect foresight, deterministic, expected value, wait-and-see, the
    risk-neutral stochastic MILP, and clearing with repair
  CVaR part (every CVAR_DAY_STEP-th test day):
    for each alpha: CVaR^RN, CVaR^max, and the CVaR-constrained MILP per kappa

Each part returns a table (one row per strategy or MILP, the numbers the
results section reports) and a dict of hourly arrays (schedules, bids,
scenario profits, clearing and repair), so figures and later checks can be
made from the saved files without rerunning anything.

09_optimize_days.py (first run), final/f09_optimize.py (final run) and
check_setup.py all call these functions, so the runs and the setup check
compute exactly the same things. Days are
independent, because every day starts at e_init.
"""

import time

import numpy as np
import pandas as pd

from battery_models import (cvar, final_soc, full_cycles, profit, quantity_only_start, realize_stochastic,
                            simultaneous_hours, soc_path, solve_bidding, solve_bidding_safe, solve_dispatch)
from config import ALPHAS, FALLBACK_ON_BID_CHECK, IMBALANCE_PATH, KAPPAS, SCENARIOS_PATH


def solve_milp(scen, x_ev, **kwargs):
    # solve_bidding as in the first run, or, if config.FALLBACK_ON_BID_CHECK is set, the
    # version that retries and then falls back to the quantity-only bids of
    # x_ev = (c, d) when the bids fail the consistency check.
    if FALLBACK_ON_BID_CHECK:
        return solve_bidding_safe(scen, x_ev, **kwargs)
    return solve_bidding(scen, **kwargs)


def load_inputs():
    # Everything the optimization reads, for all test days:
    # actual prices, point forecast, scenarios (from scenarios_test.npz) and
    # imbalance prices, in the same day order.
    data = np.load(SCENARIOS_PATH)
    # Imbalance prices as a table with one row per day and one column per hour
    imbalance = (pd.read_parquet(IMBALANCE_PATH)
                 .pivot(index="date", columns="hour", values="imbalance_price"))
    imbalance.index = imbalance.index.strftime("%Y-%m-%d")
    dates = [str(d) for d in data["dates"]]
    assert list(imbalance.index) == dates, "imbalance prices and scenarios cover different days"
    return {"dates": dates, "actual": data["actual"], "forecast": data["forecast"],
            "scenarios": data["scenarios"], "imbalance": imbalance.to_numpy()}


def report(name, sol):
    # Print one line per MILP, so a long run shows where it is.
    print(f"  {name:<24} {sol['status']:<10} gap {sol['gap']:8.4%}  {sol['runtime']:5.0f} s", flush=True)


def milp_columns(sol):
    # Solver statistics recorded for every MILP.
    return {
        "milp_status": sol["status"],
        "milp_gap": sol["gap"],
        "milp_runtime": sol["runtime"],
        "milp_obj": sol["obj"],
        "milp_bound": sol["bound"],
        "time_limit_hit": sol["status"] == "time_limit",
        "milp_vars": sol["size"]["vars"],
        "milp_binaries": sol["size"]["binaries"],
        "milp_constraints": sol["size"]["constraints"],
        "price_dependent_bids": sol["bids"]["price_dependent"],
        "scenarios_above_init": sol["scenarios_above_init"],
        "simultaneous_scenario_hours": sol["simultaneous_scenario_hours"],
        # Only present with config.FALLBACK_ON_BID_CHECK (final run)
        **({"fallback": sol["fallback"], "check_failures": sol["check_failures"],
            "check_mismatch": sol["check_mismatch"]} if "fallback" in sol else {}),
    }


def schedule_row(name, c, d, actual):
    # Row and arrays for a quantity-only schedule, which always clears in full and needs no repair.
    row = {"strategy": name, "profit": profit(c, d, actual), "da_profit": profit(c, d, actual),
           "simultaneous_hours": simultaneous_hours(c, d), "end_soc": final_soc(c, d),
           "full_cycles": full_cycles(d)}
    arrays = {f"{name}_c": c, f"{name}_d": d, f"{name}_e": soc_path(c, d)}
    return row, arrays


def milp_arrays(prefix, sol, realized_arrays=None):
    # Arrays saved for one stochastic MILP: the submitted bids per hour (after
    # post-processing), which of them are price-dependent, the 100 scenario
    # profits R_s and, for a strategy that is cleared, the clearing and repair
    # paths on the actual prices.
    b = sol["bids"]
    out = {f"{prefix}_{k}": b[k] for k in ["qb", "pb", "qs", "ps", "price_dependent_b",
                                          "price_dependent_s", "scenario_profits"]}
    for k, v in (realized_arrays or {}).items():
        out[f"{prefix}_{k}"] = v
    return out


def run_rn_day(inputs, i):
    # The risk-neutral part for test day i. Returns (rows, rn_solution, arrays):
    # a table with one row per strategy, the risk-neutral solution that the
    # CVaR part needs later (its MIP start and its scenario profits), and the
    # hourly arrays of every strategy.
    started = time.time()
    # The data of day i: actual prices, point forecast, scenarios (S x 24) and imbalance prices
    actual, forecast = inputs["actual"][i], inputs["forecast"][i]
    scen, imb = inputs["scenarios"][i], inputs["imbalance"][i]
    lam_bar = scen.mean(axis=0)                     # scenario mean per hour
    rows = []
    # The prices this day was solved with, so figures can be drawn from the saved file alone
    arrays = {"prices_actual": actual, "prices_forecast": forecast,
              "prices_scenario_mean": lam_bar, "prices_imbalance": imb}

    # Perfect foresight: Pi^PF = z^PF (eq:pf)
    c, d, z_pf = solve_dispatch(actual)
    row, arr = schedule_row("PF", c, d, actual)
    assert np.isclose(row["profit"], z_pf, atol=1e-6)
    rows.append(row); arrays.update(arr)

    # Deterministic on the point forecast: Pi^D = R(x^D, lambda) (eq:det). The
    # schedule is bid quantity-only and always clears in full, so no repair.
    c, d, _ = solve_dispatch(forecast)
    row, arr = schedule_row("D", c, d, actual)
    rows.append(row); arrays.update(arr)

    # Expected value: the same LP on the scenario mean gives x^EV. Its optimal
    # value is EEV = R(x^EV, lambda_bar), Birge & Louveaux (2011, Sec. 4.2).
    c_ev, d_ev, eev = solve_dispatch(lam_bar)
    # x^EV clears in every scenario and profit is linear in prices, so EEV must
    # equal the average profit of x^EV over the scenarios (thesis, VSS subsection).
    assert np.isclose(eev, np.mean([profit(c_ev, d_ev, scen[s]) for s in range(len(scen))]), atol=1e-6)
    row, arr = schedule_row("EV", c_ev, d_ev, actual)
    rows.append(row); arrays.update(arr)

    # Wait-and-see: perfect foresight in each scenario, averaged (Birge & Louveaux 2011, Sec. 4.1)
    ws = np.mean([solve_dispatch(scen[s])[2] for s in range(len(scen))])

    # Risk-neutral stochastic MILP. Its incumbent value is RP (thesis, VSS subsection).
    # x^EV, written as quantity-only bids, is the MIP start. It is feasible in
    # the MILP, so the incumbent can never be worse than EEV and the reported
    # in-sample VSS = RP - EEV is never negative, even if the solver stops early.
    rn = solve_milp(scen, (c_ev, d_ev), objective="expected", start=[quantity_only_start(c_ev, d_ev, scen)])
    report("risk-neutral", rn)
    # Clear the bids at the actual prices, repair if needed, settle at the imbalance price
    realized = realize_stochastic(rn, actual, imb)
    arrays.update(milp_arrays("S_RN", rn, realized.pop("arrays")))
    rows.append({"strategy": "S", "kappa": 0.0, **realized,
                 **milp_columns(rn), "in_sample_expected": rn["expected_profit"],
                 "rp": rn["obj"], "rp_bound": rn["bound"], "ws": ws, "eev": eev,
                 "vss": rn["obj"] - eev, "evpi": ws - rn["obj"]})

    # Collect the rows in one table, with the date and the time the day took
    table = pd.DataFrame(rows)
    table.insert(0, "date", inputs["dates"][i])
    table["day_seconds"] = time.time() - started
    # What the CVaR part needs from this solve: the bids as a MIP start and their scenario profits
    rn_solution = {**{f"start_{k}": v for k, v in rn["start"].items()},
                   "scenario_profits": rn["bids"]["scenario_profits"]}
    return table, rn_solution, arrays


def run_cvar_day(inputs, i, rn_solution):
    # The CVaR part for test day i, given the saved risk-neutral solution of
    # the same day. Returns (rows, arrays): a table with one row per MILP and
    # the hourly arrays of every MILP.
    started = time.time()
    actual, scen, imb = inputs["actual"][i], inputs["scenarios"][i], inputs["imbalance"][i]
    # Unpack the saved risk-neutral solution ("start_qb" -> "qb", ...)
    rn_start = {k[len("start_"):]: v for k, v in rn_solution.items() if k.startswith("start_")}
    rn_profits = rn_solution["scenario_profits"]
    rows, arrays = [], {}
    # The fallback bids of solve_milp: the expected value schedule, as in the risk-neutral part
    c_ev, d_ev, _ = solve_dispatch(scen.mean(axis=0))

    for alpha in ALPHAS:
        # CVaR^RN is the CVaR of the risk-neutral incumbent's scenario profits.
        cvar_rn = cvar(rn_profits, alpha)
        # CVaR^max maximizes the CVaR expression over the same constraints. It
        # is taken as the CVaR its incumbent reaches (thesis, "Solving the
        # mixed-integer programs"), computed from the scenario profits of
        # exactly the bids that become the MIP start below. The risk-neutral
        # bids are the MIP start of this problem.
        mx = solve_milp(scen, (c_ev, d_ev), objective="cvar", alpha=alpha, start=[rn_start])
        report(f"CVaR^max a={alpha}", mx)
        cvar_max = cvar(mx["bids"]["scenario_profits"], alpha)
        # CVaR^max is a reference, not a strategy, so its bids are saved but not cleared
        arrays.update(milp_arrays(f"CVaRmax_a{alpha:.2f}", mx))
        rows.append({"strategy": "CVaRmax", "alpha": alpha, **milp_columns(mx),
                     "cvar_rn": cvar_rn, "cvar_max": cvar_max,
                     "in_sample_expected": mx["expected_profit"]})

        for kappa in KAPPAS:
            theta = cvar_rn + kappa * (cvar_max - cvar_rn)             # (eq:eta)
            # Two MIP starts: the risk-neutral bids (good expected profit, but
            # they break the CVaR constraint when theta > CVaR^RN) and the
            # CVaR^max bids, which satisfy it for every kappa because their
            # CVaR is CVaR^max >= theta. The second makes the problem feasible
            # from the start, as the thesis requires.
            sol = solve_milp(scen, (c_ev, d_ev), objective="expected", alpha=alpha, theta=theta,
                             start=[rn_start, mx["start"]])
            report(f"CVaR a={alpha} k={kappa}", sol)
            # Clear, repair and settle exactly as for the risk-neutral bids
            realized = realize_stochastic(sol, actual, imb)
            arrays.update(milp_arrays(f"S_a{alpha:.2f}_k{kappa:.2f}", sol, realized.pop("arrays")))
            rows.append({"strategy": "S", "alpha": alpha, "kappa": kappa, "theta": theta,
                         **realized, **milp_columns(sol),
                         "in_sample_expected": sol["expected_profit"],
                         "in_sample_cvar": cvar(sol["bids"]["scenario_profits"], alpha)})

    # Collect the rows in one table, with the date and the time the day took
    table = pd.DataFrame(rows)
    table.insert(0, "date", inputs["dates"][i])
    table["day_seconds"] = time.time() - started
    return table, arrays
