"""
Final run, preparation: solver pilot on 12 validation days.

What a longer time limit buys, and whether the MILP can be tightened cheaply.
Rules for the days, for the time limit and for accepting a formulation change:
ml/output/final_run/validation/preregistration.md. Only solver statistics and
bids are recorded. No bid is cleared against actual prices and no realized
profit is computed. No test day is touched.

Parts (run in this order; each skips the days it has already saved):

  rn        the risk-neutral MILP, one model per day, optimized to 300 s and
            then continued to 900 s and 1800 s (battery_models.solve_bidding
            with checkpoints). MIP start x^EV, 0.1% gap, as in the full run.
  cvar      the hardest CVaR configuration, alpha = 0.10 and kappa = 1:
            CVaR^max at 300, 900 and 1800 s and the CVaR-constrained MILP at
            900 and 1800 s. A problem at limit L gets the starts and the
            threshold of limit L, as in a full run with that limit. Models
            whose inputs are the same at two limits are continued instead of
            solved again.
  variants  the risk-neutral MILP at 300 s with one change at a time:
            big-M per hour and scenario, ordering constraints, both, and
            MIPFocus 1, 2 and 3.
  report    solver_pilot.md from whatever is saved.

Usage (from the project folder):
  python ml/final/f09_solver_pilot.py                 # all parts
  python ml/final/f09_solver_pilot.py --part report

Input:  <out>/scenarios_val.npz
Output: <out>/validation/solver_pilot/  day files, pilot_days.csv
        <out>/validation/solver_pilot.md
"""

import argparse
import time

import common
import numpy as np
import pandas as pd

import battery_models
from battery_models import TOL, cvar, quantity_only_start, solve_bidding, solve_dispatch
from config import MIP_GAP, OUT_DIR

PILOT_DIR = OUT_DIR / "validation" / "solver_pilot"
PILOT_DIR.mkdir(parents=True, exist_ok=True)
N_DAYS = 12
LIMITS = [300, 900, 1800]
CVAR_LIMITS = [900, 1800]        # the constrained problem; CVaR^max is also read at 300 s
ALPHA, KAPPA = 0.10, 1.0
VARIANT_LIMIT = 300
VARIANTS = {
    "big-M per hour and scenario": {"big_m": "hour_scenario"},
    "ordering constraints": {"order_constraints": True},
    "big-M and ordering": {"big_m": "hour_scenario", "order_constraints": True},
    "MIPFocus 1": {"gurobi_params": {"MIPFocus": 1}},
    "MIPFocus 2": {"gurobi_params": {"MIPFocus": 2}},
    "MIPFocus 3": {"gurobi_params": {"MIPFocus": 3}},
}
BID_KEYS = ["qb", "pb", "qs", "ps"]

parser = argparse.ArgumentParser(description="Solver pilot on 12 validation days.")
parser.add_argument("--part", choices=["all", "rn", "cvar", "variants", "cvar_order", "report"], default="all")
parser.add_argument("--variants", nargs="+", default=None, help="only these variants (names as in the script)")
parser.add_argument("--days", type=int, default=None, help="only the first so many pilot days, for testing")
args = parser.parse_args()
log = common.Log("f09_solver_pilot")

data = np.load(OUT_DIR / "scenarios_val.npz")
dates = [str(d) for d in data["dates"]]
scenarios = data["scenarios"]
# The pre-registered days: the middle of each of 12 equal slices of the validation days
positions = [int((k + 0.5) * len(dates) / N_DAYS) for k in range(N_DAYS)]
pilot = [(dates[i], i) for i in positions][:args.days]
pd.DataFrame({"date": [d for d, _ in pilot], "position": [i for _, i in pilot]}).to_csv(
    PILOT_DIR / "pilot_days.csv", index=False)


# ---------------------------------------------------------------- helpers

def effective_bids(bids):
    """Quantity and price per hour and side; a bid without quantity has no price that matters."""
    out = {}
    for q, p in (("qb", "pb"), ("qs", "ps")):
        quantity = np.where(bids[q] > TOL, bids[q], 0.0)
        out[q], out[p] = quantity, np.where(quantity > 0, bids[p], np.nan)
    return out


def changed_bids(a, b):
    """Number of the 48 hourly bids (24 purchases, 24 sales) that differ in quantity or price."""
    a, b = effective_bids(a), effective_bids(b)
    changed = 0
    for q, p in (("qb", "pb"), ("qs", "ps")):
        same = np.isclose(a[q], b[q], rtol=0, atol=1e-6) & np.isclose(a[p], b[p], rtol=0, atol=1e-6, equal_nan=True)
        changed += int((~same).sum())
    return changed


def row_of(date, problem, limit, sol, **extra):
    return {"date": date, "problem": problem, "limit": limit, "status": sol["status"], "gap": sol["gap"],
            "runtime": sol["runtime"], "obj": sol["obj"], "bound": sol["bound"],
            "price_dependent_bids": sol["bids"]["price_dependent"], "constraints": sol["size"]["constraints"],
            **extra}


def arrays_of(prefix, sol):
    out = {f"{prefix}_{k}": sol["bids"][k] for k in BID_KEYS}
    out[f"{prefix}_scenario_profits"] = sol["bids"]["scenario_profits"]
    for k, v in sol["start"].items():
        out[f"{prefix}_start_{k}"] = v
    return out


def saved_bids(arrays, prefix):
    return {k: arrays[f"{prefix}_{k}"] for k in BID_KEYS}


def saved_start(arrays, prefix):
    start = f"{prefix}_start_"
    return {k[len(start):]: v for k, v in arrays.items() if k.startswith(start)}


def save(name, table, arrays):
    common.save_atomically(PILOT_DIR / f"{name}.npz", lambda f: np.savez(f, **common.stamp_arrays(arrays)))
    common.save_atomically(PILOT_DIR / f"{name}.parquet",
                           lambda f: common.stamp_table(table).to_parquet(f, index=False))


def load(name):
    with np.load(PILOT_DIR / f"{name}.npz") as f:
        arrays = {k: f[k] for k in f.files}
    return pd.read_parquet(PILOT_DIR / f"{name}.parquet"), arrays


def groups(limits, key):
    """Consecutive limits whose inputs are the same are solved with one continued model."""
    out = [[limits[0]]]
    for limit in limits[1:]:
        (out[-1].append(limit) if key(limit) == key(out[-1][-1]) else out.append([limit]))
    return out


def report_line(date, what, sols, limits):
    log.line(f"{date}  {what:<34} " + "  ".join(
        f"{limit}s: {s['status'][:7]:<7} gap {s['gap']:8.4%} {s['runtime']:5.0f}s" for limit, s in zip(limits, sols)))


# ---------------------------------------------------------------- part rn

def run_rn():
    for date, i in pilot:
        if (PILOT_DIR / f"{date}_rn.parquet").exists():
            continue
        scen = scenarios[i]
        c_ev, d_ev, eev = solve_dispatch(scen.mean(axis=0))
        sols = solve_bidding(scen, objective="expected", start=[quantity_only_start(c_ev, d_ev, scen)],
                             checkpoints=LIMITS)
        report_line(date, "risk-neutral", sols, LIMITS)
        rows, arrays = [], {}
        for limit, sol in zip(LIMITS, sols):
            rows.append(row_of(date, "RN", limit, sol, eev=eev,
                               changed_bids_from_previous_limit=changed_bids(sols[LIMITS.index(limit) - 1]["bids"],
                                                                             sol["bids"]) if limit != LIMITS[0] else 0))
            arrays.update(arrays_of(f"RN_{limit}", sol))
        save(f"{date}_rn", pd.DataFrame(rows), arrays)


# ---------------------------------------------------------------- part cvar

def run_cvar():
    for date, i in pilot:
        if (PILOT_DIR / f"{date}_cvar.parquet").exists() or not (PILOT_DIR / f"{date}_rn.parquet").exists():
            continue
        scen = scenarios[i]
        _, rn = load(f"{date}_rn")
        rn_key = {limit: np.concatenate([rn[f"RN_{limit}_{k}"] for k in BID_KEYS]).tobytes() for limit in LIMITS}
        rows, arrays = [], {}

        # CVaR^max at every limit, started from the risk-neutral bids of the same limit
        mx = {}
        for group in groups(LIMITS, lambda limit: rn_key[limit]):
            sols = solve_bidding(scen, objective="cvar", alpha=ALPHA, start=[saved_start(rn, f"RN_{group[0]}")],
                                 checkpoints=group)
            report_line(date, f"CVaR^max a={ALPHA}", sols, group)
            mx.update(zip(group, sols))
        for limit in LIMITS:
            cvar_rn = cvar(rn[f"RN_{limit}_scenario_profits"], ALPHA)
            cvar_max = cvar(mx[limit]["bids"]["scenario_profits"], ALPHA)
            rows.append(row_of(date, "CVaRmax", limit, mx[limit], cvar_rn=cvar_rn, cvar_max=cvar_max))
            arrays.update(arrays_of(f"CVaRmax_{limit}", mx[limit]))

        # The constrained problem at 900 and 1800 s, with the threshold and the two starts of that limit
        mx_key = {limit: np.concatenate([mx[limit]["bids"][k] for k in BID_KEYS]).tobytes() for limit in LIMITS}
        for group in groups(CVAR_LIMITS, lambda limit: (rn_key[limit], mx_key[limit])):
            first = group[0]
            cvar_rn = cvar(rn[f"RN_{first}_scenario_profits"], ALPHA)
            cvar_max = cvar(mx[first]["bids"]["scenario_profits"], ALPHA)
            theta = cvar_rn + KAPPA * (cvar_max - cvar_rn)
            sols = solve_bidding(scen, objective="expected", alpha=ALPHA, theta=theta,
                                 start=[saved_start(rn, f"RN_{first}"), mx[first]["start"]], checkpoints=group)
            report_line(date, f"CVaR a={ALPHA} k={KAPPA}", sols, group)
            for limit, sol in zip(group, sols):
                rows.append(row_of(date, "CVaR", limit, sol, theta=theta, cvar_rn=cvar_rn, cvar_max=cvar_max,
                                   in_sample_cvar=cvar(sol["bids"]["scenario_profits"], ALPHA),
                                   continued=limit != first))
                arrays.update(arrays_of(f"CVaR_{limit}", sol))
        save(f"{date}_cvar", pd.DataFrame(rows), arrays)


# ---------------------------------------------------------------- part variants

def slug(name):
    return name.lower().replace(" ", "_").replace("-", "")


def run_variants():
    for name, options in VARIANTS.items():
        if args.variants and name not in args.variants:
            continue
        for date, i in pilot:
            file = f"{date}_variant_{slug(name)}"
            if (PILOT_DIR / f"{file}.parquet").exists() or not (PILOT_DIR / f"{date}_rn.parquet").exists():
                continue
            scen = scenarios[i]
            _, rn = load(f"{date}_rn")
            c_ev, d_ev, eev = solve_dispatch(scen.mean(axis=0))
            sol = solve_bidding(scen, objective="expected", start=[quantity_only_start(c_ev, d_ev, scen)],
                                time_limit=VARIANT_LIMIT, options=options)
            report_line(date, name, [sol], [VARIANT_LIMIT])
            row = row_of(date, "RN", VARIANT_LIMIT, sol, variant=name, eev=eev,
                         changed_bids_from_unchanged_model=changed_bids(saved_bids(rn, f"RN_{VARIANT_LIMIT}"),
                                                                        sol["bids"]))
            save(file, pd.DataFrame([row]), arrays_of("variant", sol))


# ---------------------------------------------------------------- part cvar_order (supplementary)

ORDER = {"order_constraints": True}
ORDER_LIMITS = [300, 900]


def run_cvar_order():
    """
    Supplementary, added after the variants were in: the CVaR part again with
    the ordering constraints, at 300 and 900 s. The risk-neutral start is the
    300 s solution of the "ordering constraints" variant, which reached the gap
    on every pilot day, so it is the same at both limits.
    """
    for date, i in pilot:
        variant = f"{date}_variant_{slug('ordering constraints')}"
        if (PILOT_DIR / f"{date}_cvar_order.parquet").exists() or not (PILOT_DIR / f"{variant}.parquet").exists():
            continue
        scen = scenarios[i]
        table, rn = load(variant)
        assert table["status"].iloc[0] == "optimal"
        rn_start, rn_profits = saved_start(rn, "variant"), rn["variant_scenario_profits"]
        rows, arrays = [], {}
        sols = solve_bidding(scen, objective="cvar", alpha=ALPHA, start=[rn_start], checkpoints=ORDER_LIMITS,
                             options=ORDER)
        report_line(date, f"CVaR^max a={ALPHA}, ordering", sols, ORDER_LIMITS)
        mx = dict(zip(ORDER_LIMITS, sols))
        cvar_rn = cvar(rn_profits, ALPHA)
        for limit in ORDER_LIMITS:
            rows.append(row_of(date, "CVaRmax", limit, mx[limit], cvar_rn=cvar_rn,
                               cvar_max=cvar(mx[limit]["bids"]["scenario_profits"], ALPHA)))
        mx_key = {limit: np.concatenate([mx[limit]["bids"][k] for k in BID_KEYS]).tobytes() for limit in ORDER_LIMITS}
        for group in groups(ORDER_LIMITS, lambda limit: mx_key[limit]):
            first = group[0]
            cvar_max = cvar(mx[first]["bids"]["scenario_profits"], ALPHA)
            theta = cvar_rn + KAPPA * (cvar_max - cvar_rn)
            sols = solve_bidding(scen, objective="expected", alpha=ALPHA, theta=theta,
                                 start=[rn_start, mx[first]["start"]], checkpoints=group, options=ORDER)
            report_line(date, f"CVaR a={ALPHA} k={KAPPA}, ordering", sols, group)
            for limit, sol in zip(group, sols):
                rows.append(row_of(date, "CVaR", limit, sol, theta=theta, cvar_rn=cvar_rn, cvar_max=cvar_max))
                arrays.update(arrays_of(f"CVaR_{limit}", sol))
        save(f"{date}_cvar_order", pd.DataFrame(rows), arrays)


# ---------------------------------------------------------------- part report

def pct(x):
    return "inf" if not np.isfinite(x) else f"{100 * x:.3f}%"


def report():
    rn_files = sorted(PILOT_DIR.glob("*_rn.parquet"))
    if not rn_files:
        raise SystemExit("No pilot day saved yet.")
    rn = pd.concat([pd.read_parquet(f) for f in rn_files], ignore_index=True)
    n = rn["date"].nunique()
    scen_stamp = str(data["config_json"]) if "config_json" in data.files else ""
    text = f"""### Solver pilot on validation days

Written by `ml/final/f09_solver_pilot.py`. {n} of {N_DAYS} pilot days: {", ".join(sorted(rn["date"].unique()))}.
Scenarios: `scenarios_val.npz`. Gap target {MIP_GAP:.1%}. Objectives in DKK, times in seconds on this PC. A
status `optimal` means the {MIP_GAP:.1%} gap was reached. No bid was cleared against actual prices.

#### Risk-neutral MILP at 300, 900 and 1800 s

"""
    per_day = rn.pivot(index="date", columns="limit")
    rows = []
    for date in per_day.index:
        r = {"date": date}
        for limit in LIMITS:
            r[f"status {limit}"] = per_day.loc[date, ("status", limit)]
            r[f"gap {limit}"] = pct(per_day.loc[date, ("gap", limit)])
            r[f"time {limit}"] = f"{per_day.loc[date, ('runtime', limit)]:.0f}"
            r[f"objective {limit}"] = f"{per_day.loc[date, ('obj', limit)]:,.2f}"
        r["bids changed 300 to 900"] = int(per_day.loc[date, ("changed_bids_from_previous_limit", 900)])
        r["bids changed 900 to 1800"] = int(per_day.loc[date, ("changed_bids_from_previous_limit", 1800)])
        rows.append(r)
    text += common.md_table(pd.DataFrame(rows)) + "\n\n"

    summary = []
    for limit in LIMITS:
        part = rn[rn["limit"] == limit]
        summary.append({
            "limit (s)": limit, "days at the gap": int((part["status"] == "optimal").sum()),
            "days at the limit": int((part["status"] == "time_limit").sum()),
            "median gap": pct(part["gap"].median()), "largest gap": pct(part["gap"].max()),
            "total solve time (s)": part["runtime"].sum(), "mean solve time (s)": part["runtime"].mean(),
            "sum of in-sample objectives": part["obj"].sum(),
            "against 1800 s": pct(part["obj"].sum() / rn[rn["limit"] == LIMITS[-1]]["obj"].sum() - 1),
            "sum of bounds": part["bound"].sum(),
            "days with changed bids from the previous limit": int((part["changed_bids_from_previous_limit"] > 0).sum()),
            "changed hourly bids (of 48 per day)": int(part["changed_bids_from_previous_limit"].sum()),
        })
    summary = pd.DataFrame(summary)
    text += common.md_table(summary) + "\n\n"
    total_1800 = rn[rn["limit"] == LIMITS[-1]]["obj"].sum()
    passing = [limit for limit in LIMITS
               if abs(rn[rn["limit"] == limit]["obj"].sum() / total_1800 - 1) <= MIP_GAP]
    text += (f"Rule (pre-registered): the smallest limit whose summed in-sample objective is within {MIP_GAP:.1%} "
             f"of the 1800 s value. **Risk-neutral: {passing[0]} s.**\n\n")

    cvar_files = sorted(PILOT_DIR.glob("*_cvar.parquet"))
    if cvar_files:
        cv = pd.concat([pd.read_parquet(f) for f in cvar_files], ignore_index=True)
        text += f"#### CVaR part, alpha = {ALPHA}, kappa = {KAPPA:g} ({cv['date'].nunique()} days)\n\n"
        for problem, limits, label in [("CVaRmax", LIMITS, "CVaR^max (objective: the CVaR)"),
                                       ("CVaR", CVAR_LIMITS, "CVaR-constrained MILP (objective: expected profit)")]:
            part = cv[cv["problem"] == problem]
            wide = part.pivot(index="date", columns="limit")
            rows = []
            for date in wide.index:
                r = {"date": date}
                for limit in limits:
                    r[f"status {limit}"] = wide.loc[date, ("status", limit)]
                    r[f"gap {limit}"] = pct(wide.loc[date, ("gap", limit)])
                    r[f"time {limit}"] = f"{wide.loc[date, ('runtime', limit)]:.0f}"
                    r[f"objective {limit}"] = f"{wide.loc[date, ('obj', limit)]:,.2f}"
                    if problem == "CVaR":
                        r[f"threshold {limit}"] = f"{wide.loc[date, ('theta', limit)]:,.2f}"
                rows.append(r)
            text += f"{label}:\n\n" + common.md_table(pd.DataFrame(rows)) + "\n\n"
            rows = []
            for limit in limits:
                p = part[part["limit"] == limit]
                rows.append({"limit (s)": limit, "days at the gap": int((p["status"] == "optimal").sum()),
                             "days at the limit": int((p["status"] == "time_limit").sum()),
                             "median gap": pct(p["gap"].median()), "largest gap": pct(p["gap"].max()),
                             "total solve time (s)": p["runtime"].sum(), "mean solve time (s)": p["runtime"].mean(),
                             "sum of objectives": p["obj"].sum(),
                             "against 1800 s": pct(p["obj"].sum() / part[part["limit"] == limits[-1]]["obj"].sum() - 1)})
            text += common.md_table(pd.DataFrame(rows)) + "\n\n"
        mx = cv[cv["problem"] == "CVaRmax"]
        total = mx[mx["limit"] == LIMITS[-1]]["obj"].sum()
        passing_cvar = [limit for limit in LIMITS if abs(mx[mx["limit"] == limit]["obj"].sum() / total - 1) <= MIP_GAP]
        text += (f"Rule applied to the CVaR^max objective: **{passing_cvar[0]} s.** The objective of the constrained "
                 "problem is not comparable across limits when its threshold moves with CVaR^max.\n\n")
        # Solve time of a whole CVaR day for this configuration: CVaR^max plus the constrained problem
        rows = []
        for limit in CVAR_LIMITS:
            t_mx = mx[mx["limit"] == limit].set_index("date")["runtime"]
            t_con = cv[(cv["problem"] == "CVaR") & (cv["limit"] == limit)].set_index("date")["runtime"]
            # A continued model reports the time since its own start, which is the time a fresh run would take
            rows.append({"limit (s)": limit, "CVaR^max, mean time (s)": t_mx.mean(),
                         "constrained, mean time (s)": t_con.mean(),
                         "both, mean time per day (s)": (t_mx + t_con).mean()})
        text += common.md_table(pd.DataFrame(rows)) + "\n\n"

    variant_files = sorted(PILOT_DIR.glob("*_variant_*.parquet"))
    if variant_files:
        var = pd.concat([pd.read_parquet(f) for f in variant_files], ignore_index=True)
        base = rn[rn["limit"] == VARIANT_LIMIT].set_index("date")
        text += f"#### Formulation changes, risk-neutral MILP at {VARIANT_LIMIT} s\n\n"
        rows = [{"model": "unchanged (v1 formulation, Gurobi defaults)", "days": len(base),
                 "days at the gap": int((base["status"] == "optimal").sum()),
                 "total solve time (s)": base["runtime"].sum(), "time against unchanged": "",
                 "sum of objectives": base["obj"].sum(), "sum of bounds": base["bound"].sum(),
                 "median gap": pct(base["gap"].median()), "largest gap": pct(base["gap"].max()),
                 "rule 1": "", "rule 2": "", "rule 3": "", "proposed": ""}]
        for name in VARIANTS:
            v = var[var["variant"] == name].set_index("date")
            if v.empty:
                continue
            b = base.loc[v.index]
            both_optimal = (v["status"] == "optimal") & (b["status"] == "optimal")
            relative = (v["obj"] - b["obj"]) / b["obj"].abs()
            rule1 = bool((relative[both_optimal].abs() <= MIP_GAP).all())
            rule2 = bool((relative >= -MIP_GAP).all())
            speed = v["runtime"].sum() / b["runtime"].sum() - 1
            rule3 = bool(speed <= -0.10)
            rows.append({"model": name, "days": len(v), "days at the gap": int((v["status"] == "optimal").sum()),
                         "total solve time (s)": v["runtime"].sum(), "time against unchanged": f"{100 * speed:+.1f}%",
                         "sum of objectives": v["obj"].sum(), "sum of bounds": v["bound"].sum(),
                         "median gap": pct(v["gap"].median()), "largest gap": pct(v["gap"].max()),
                         "rule 1": rule1, "rule 2": rule2, "rule 3": rule3,
                         "proposed": rule1 and rule2 and rule3 and len(v) == len(base)})
        text += common.md_table(pd.DataFrame(rows)) + "\n\n"
        text += ("Rule 1: where both models reach the gap, the objectives differ by at most 0.1%. Rule 2: on no day is "
                 "the objective more than 0.1% below the unchanged model. Rule 3: total solve time at least 10% lower.\n\n")
        detail = var.pivot(index="date", columns="variant")
        rows = []
        for date in base.index:
            r = {"date": date, "unchanged": f"{base.loc[date, 'status'][:7]} {base.loc[date, 'runtime']:.0f} s "
                                            f"{base.loc[date, 'obj']:,.2f}"}
            for name in VARIANTS:
                if ("status", name) in detail.columns and date in detail.index and \
                        isinstance(detail.loc[date, ("status", name)], str):
                    r[name] = (f"{detail.loc[date, ('status', name)][:7]} {detail.loc[date, ('runtime', name)]:.0f} s "
                               f"{detail.loc[date, ('obj', name)]:,.2f} "
                               f"({int(detail.loc[date, ('changed_bids_from_unchanged_model', name)])} bids differ)")
            rows.append(r)
        text += "Per day: status, solve time, objective, and how many of the 48 hourly bids differ from the unchanged model.\n\n"
        text += common.md_table(pd.DataFrame(rows).fillna("")) + "\n"

    order_files = sorted(PILOT_DIR.glob("*_cvar_order.parquet"))
    if order_files and cvar_files:
        co = pd.concat([pd.read_parquet(f) for f in order_files], ignore_index=True)
        text += (f"\n#### Supplementary: the CVaR part with the ordering constraints ({co['date'].nunique()} days)\n\n"
                 "Not in the pre-registration; run after the variants showed what the ordering constraints do for the "
                 "risk-neutral MILP. Same days, alpha and kappa, at 300 and 900 s, next to the unchanged model.\n\n")
        rows = []
        for problem in ["CVaRmax", "CVaR"]:
            for label, table_, limits in [("unchanged", cv, LIMITS if problem == "CVaRmax" else CVAR_LIMITS),
                                          ("ordering constraints", co, ORDER_LIMITS)]:
                for limit in limits:
                    p = table_[(table_["problem"] == problem) & (table_["limit"] == limit)]
                    rows.append({"problem": problem, "model": label, "limit (s)": limit, "days": len(p),
                                 "days at the gap": int((p["status"] == "optimal").sum()),
                                 "median gap": pct(p["gap"].median()), "largest gap": pct(p["gap"].max()),
                                 "mean solve time (s)": p["runtime"].mean(), "sum of objectives": p["obj"].sum()})
        text += common.md_table(pd.DataFrame(rows)) + "\n\n"
        wide = co.pivot(index="date", columns=["problem", "limit"])
        rows = []
        for date in wide.index:
            r = {"date": date}
            for problem in ["CVaRmax", "CVaR"]:
                for limit in ORDER_LIMITS:
                    r[f"{problem} {limit}"] = (f"{wide.loc[date, ('status', problem, limit)][:7]} "
                                               f"{wide.loc[date, ('runtime', problem, limit)]:.0f} s "
                                               f"{wide.loc[date, ('obj', problem, limit)]:,.2f} "
                                               f"gap {pct(wide.loc[date, ('gap', problem, limit)])}")
            rows.append(r)
        text += "Per day with the ordering constraints: status, solve time, objective, gap.\n\n"
        text += common.md_table(pd.DataFrame(rows)) + "\n"

    path = OUT_DIR / "validation" / "solver_pilot.md"
    path.write_text(text, encoding="utf-8")
    common.write_stamp(path, scenarios_config=scen_stamp)
    print(text)


def one_day_at_a_time(run):
    """
    Run a part day by day. A day that raises an error is logged, marked with a
    .failed file and skipped from then on, so one day cannot stop the pilot.
    """
    global pilot
    all_days = pilot
    for date, i in all_days:
        marker = PILOT_DIR / f"{date}_{run.__name__}.failed"
        if marker.exists():
            continue
        pilot = [(date, i)]
        try:
            run()
        except Exception as error:
            marker.write_text(f"{type(error).__name__}: {error}\n", encoding="utf-8")
            log.line(f"{date}  {run.__name__} FAILED  {type(error).__name__}: {error}")
    pilot = all_days


common.keep_awake()
started = time.time()
assert battery_models.MIP_GAP == MIP_GAP
if args.part in ("all", "rn"):
    one_day_at_a_time(run_rn)
if args.part in ("all", "cvar"):
    one_day_at_a_time(run_cvar)
if args.part in ("all", "variants"):
    one_day_at_a_time(run_variants)
if args.part == "cvar_order":
    one_day_at_a_time(run_cvar_order)
report()
log.line(f"done in {common.duration(time.time() - started)}")
