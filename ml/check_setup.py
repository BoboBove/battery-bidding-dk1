"""
Check that a machine is ready for the optimization run. Run this first on a
new machine, from the folder that contains ml/:

    python ml/check_setup.py

It checks, in order:
  1. the Python version
  2. that every package imports, and whether its version matches requirements.txt
  3. that the Gurobi license works, by solving a tiny model
  4. that every input file the optimization reads is present and loads
  5. the risk-neutral part of the first test day, compared with the values
     computed on the Mac (reference_day1_mac.json)

On the Mac, "python ml/check_setup.py --make-reference" computes step 5 and
saves the reference values instead of comparing.
"""

import argparse
import importlib
import json
import platform
import sys
from pathlib import Path

ML_DIR = Path(__file__).resolve().parent
parser = argparse.ArgumentParser()
parser.add_argument("--make-reference", action="store_true",
                    help="save the day-1 results as the reference (done once, on the Mac)")
args = parser.parse_args()
problems = []


def check(ok, message):
    print(f"  [{'OK' if ok else 'FAIL'}] {message}")
    if not ok:
        problems.append(message)
    return ok


print("1. Python")
# The code was developed and tested with Python 3.13. Older 3.10+ versions
# should work, but the package versions in requirements.txt are for 3.13.
version = sys.version_info
check(version >= (3, 10), f"Python {platform.python_version()} (3.10 or newer needed, 3.13 tested)")

print("2. Packages")
pinned = {}
for line in (ML_DIR / "requirements.txt").read_text().splitlines():
    if "==" in line and not line.startswith("#"):
        name, wanted = line.strip().split("==")
        pinned[name] = wanted
import_names = {"numpy": "numpy", "pandas": "pandas", "pyarrow": "pyarrow",
                "scipy": "scipy", "gurobipy": "gurobipy"}
for package, module in import_names.items():
    try:
        mod = importlib.import_module(module)
        found = getattr(mod, "__version__", None)
        if module == "gurobipy":
            found = ".".join(str(x) for x in mod.gurobi.version())
        same = found == pinned.get(package)
        check(True, f"{package} {found}" + ("" if same else f" (requirements.txt pins {pinned.get(package)})"))
    except ImportError as e:
        check(False, f"{package} does not import: {e}")
if problems:
    sys.exit("\nFix the problems above first (pip install -r ml/requirements.txt).")

print("3. Gurobi license")
import gurobipy as gp
try:
    # A tiny MILP. With a size-limited or missing license, Gurobi raises an
    # error here or when the real models (about 12,000 variables) are built.
    with gp.Env(params={"OutputFlag": 0}) as env, gp.Model(env=env) as m:
        x = m.addVars(3000, vtype=gp.GRB.BINARY)   # above the 2000-variable limit of the pip license
        m.setObjective(x.sum(), gp.GRB.MAXIMIZE)
        m.optimize()
        check(m.Status == gp.GRB.OPTIMAL, "a 3000-variable test model solves, so a full license is active")
except gp.GurobiError as e:
    check(False, f"Gurobi license problem: {e}")
if problems:
    sys.exit("\nGet the academic license with grbgetkey first (see README, 'Running on Windows').")

print("4. Input files")
sys.path.insert(0, str(ML_DIR))
from config import IMBALANCE_PATH, REFERENCE_PATH, SCENARIOS_PATH
for path in [SCENARIOS_PATH, IMBALANCE_PATH]:
    check(path.exists(), f"{path.relative_to(ML_DIR.parent)}")
if problems:
    sys.exit("\nInput files are missing. Unpack the whole package, keeping its folders.")
from optimization_runs import load_inputs, run_rn_day
inputs = load_inputs()
check(len(inputs["dates"]) == 363, f"{len(inputs['dates'])} test days loaded (363 expected)")

print("5. Risk-neutral part of the first test day (takes up to about 5 minutes)")
table, _, _ = run_rn_day(inputs, 0)
profits = table.set_index("strategy")["profit"]
s_row = table[table["strategy"] == "S"].iloc[0]
values = {"PF": profits["PF"], "D": profits["D"], "EV": profits["EV"], "S_RN": profits["S"],
          "RP": s_row["rp"], "RP_bound": s_row["rp_bound"], "EEV": s_row["eev"], "WS": s_row["ws"]}
values = {k: float(v) for k, v in values.items()}

if args.make_reference:
    import gurobipy
    reference = {"date": inputs["dates"][0], **values,
                 "made_on": f"{platform.system()} {platform.machine()}, Python {platform.python_version()}, "
                            f"Gurobi {'.'.join(str(x) for x in gurobipy.gurobi.version())}"}
    REFERENCE_PATH.write_text(json.dumps(reference, indent=2))
    print(f"  Reference saved to {REFERENCE_PATH.name}:")
    print(json.dumps(reference, indent=2))
    sys.exit(0)

reference = json.loads(REFERENCE_PATH.read_text())
check(reference["date"] == inputs["dates"][0], f"first test day is {reference['date']}")
# The linear programs are solved to optimality, so their values must agree up
# to rounding (0.01 DKK).
for key in ["PF", "D", "EV", "EEV", "WS"]:
    check(abs(values[key] - reference[key]) <= 0.01,
          f"{key:<4} {values[key]:10.2f} vs Mac {reference[key]:10.2f}")
# The MILP stops at a 0.1% gap or at the time limit, so another machine may
# return a different incumbent. The true optimum lies between each machine's
# incumbent and its bound, so neither incumbent may exceed the other machine's
# bound (up to 0.01 DKK). This holds whichever stopping criterion was hit.
check(values["RP"] <= reference["RP_bound"] + 0.01 and reference["RP"] <= values["RP_bound"] + 0.01,
      f"RP   {values['RP']:10.2f} vs Mac {reference['RP']:10.2f} "
      f"(consistent with the bounds {values['RP_bound']:.2f} and Mac {reference['RP_bound']:.2f})")
# The realized profit of the stochastic bids depends on which incumbent was
# returned, so a difference here is reported but does not fail the check if RP agrees.
same = abs(values["S_RN"] - reference["S_RN"]) <= 0.01
print(f"  [{'OK' if same else 'NOTE'}] S_RN {values['S_RN']:10.2f} vs Mac {reference['S_RN']:10.2f}"
      + ("" if same else " (another incumbent; fine if the RP check passes)"))

if problems:
    sys.exit(f"\n{len(problems)} problem(s) found, see FAIL lines above.")
print("\nAll checks passed. Start the run with: python ml/09_optimize_days.py --hours 10")
