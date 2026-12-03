"""
Final run, preparation: choose the scenario design on the validation period.

Compares 3 centrings x 2 library modes x 4 library starts (24 variants) with
the scoring functions of scenario_tools, and applies the selection rule of
ml/output/final_run/validation/preregistration.md, which was committed before
this script was first run. No row of the test period is loaded.

  centring  none / mean / median      scenario_tools.centre
  library   fixed    residuals from the start date to the day before validation starts
            rolling  for delivery day d: residuals from the start date to d-1
  start     config.LIBRARY_CANDIDATES

With --check-v1 the script first runs the uncentred, fixed variants on the v1
forecasts and compares them with the table step 04b saved, to show that it
computes what 04b computed.

Usage (from the project folder): python ml/final/f05_scenario_design.py --check-v1

Input:  <out>/daily_forecasts.parquet (pre-test days)
Output: <out>/validation/scenario_design.csv        one row per variant and season
        <out>/validation/scenario_design_seeds.csv  CRPS per variant for seeds 1-20
        <out>/validation/scenario_design.md         the tables and the choice
        <out>/validation/scenario_design_choice.json
"""

import argparse
import json

import common
import numpy as np
import pandas as pd

import scenario_tools
from config import DAILY_FORECASTS_PATH, LIBRARY_CANDIDATES, ML_DIR, OUT_DIR, SEED, TARGET, VAL
from scenario_tools import centre, coverage, crps, daily_matrix, draw_scenarios_by_day, interval_width

VAL_DIR = OUT_DIR / "validation"
VAL_DIR.mkdir(exist_ok=True)
CENTRINGS = ["none", "mean", "median"]       # in order of simplicity (pre-registered)
LIBRARIES = ["fixed", "rolling"]             # in order of simplicity (pre-registered)
LEVELS = [0.5, 0.8, 0.9]
TIE = 0.01                                   # variants within 1% of the lowest CRPS count as tied
OTHER_SEEDS = range(1, 21)


def load(path):
    """Forecasts before the test period, with the residual, and the validation matrices."""
    fc = common.before_test(pd.read_parquet(path))
    fc["residual"] = fc[TARGET] - fc["forecast"]   # actual - predicted
    residuals = daily_matrix(fc, "residual")       # every day that can be in a library, in date order
    val = common.period_days(fc, "val")
    return residuals, daily_matrix(val, "forecast"), daily_matrix(val, TARGET)


def library_bounds(residual_dates, val_dates, library, start):
    """Positions [first, last) in the residual matrix that form the library of each validation day."""
    first = residual_dates.searchsorted(pd.Timestamp(start))
    if library == "fixed":
        last = np.full(len(val_dates), residual_dates.searchsorted(pd.Timestamp(VAL[0])))
    else:
        # searchsorted gives the position of day d itself, so the library ends with d-1
        last = residual_dates.searchsorted(val_dates)
    return np.full(len(val_dates), first), last


def scenarios_for(residuals, forecast, centring, library, start):
    first, last = library_bounds(residuals.index, forecast.index, library, start)
    drawn = draw_scenarios_by_day(forecast.to_numpy(), residuals.to_numpy(), first, last)
    return centre(drawn, forecast.to_numpy(), centring), last - first


def score(scen, actual):
    out = {"crps": crps(scen, actual), "bias": (scen.mean(axis=1) - actual).mean()}
    for level in LEVELS:
        out[f"cov_{level * 100:.0f}"] = coverage(scen, actual, level)
    for level in LEVELS:
        out[f"width_{level * 100:.0f}"] = interval_width(scen, level)
    return out


def choose(table):
    """
    The pre-registered rule on a table with one row per variant (columns
    centring, library, start, crps): lowest CRPS; variants within 1% are tied;
    among the tied the simplest centring, then the simplest library, then the
    lowest CRPS.
    """
    best = table["crps"].min()
    tied = table[table["crps"] <= (1 + TIE) * best].copy()
    tied["c_rank"] = tied["centring"].map(CENTRINGS.index)
    tied["l_rank"] = tied["library"].map(LIBRARIES.index)
    return tied.sort_values(["c_rank", "l_rank", "crps"]).iloc[0], tied


def compare(residuals, forecast, actual, with_seasons=True):
    masks = common.season_masks(forecast.index) if with_seasons else {"all": np.ones(len(forecast), dtype=bool)}
    rows = []
    for centring in CENTRINGS:
        for library in LIBRARIES:
            for start in LIBRARY_CANDIDATES:
                scen, sizes = scenarios_for(residuals, forecast, centring, library, start)
                for season, mask in masks.items():
                    rows.append({"centring": centring, "library": library, "start": start, "season": season,
                                 "days": int(mask.sum()), "library_days_first": int(sizes[0]),
                                 "library_days_last": int(sizes[-1]),
                                 **score(scen[mask], actual.to_numpy()[mask])})
    return pd.DataFrame(rows)


parser = argparse.ArgumentParser(description="Choose the scenario design on the validation period.")
parser.add_argument("--check-v1", action="store_true", help="first reproduce the v1 table of step 04b")
args = parser.parse_args()
log = common.Log("f05_scenario_design")
assert scenario_tools.SEED == SEED == 42 and scenario_tools.N_SCENARIOS == 100

v1_check = None
if args.check_v1:
    res_v1, fc_v1, act_v1 = load(ML_DIR / "output_v1" / "daily_forecasts.parquet")
    saved = pd.read_csv(ML_DIR / "output_v1" / "library_selection_val.csv").set_index("start")
    diffs = []
    for start in LIBRARY_CANDIDATES:
        scen, sizes = scenarios_for(res_v1, fc_v1, "none", "fixed", start)
        s = score(scen, act_v1.to_numpy())
        diffs += [abs(s[c] - saved.loc[start, c]) for c in ["crps", "cov_50", "cov_80", "cov_90", "bias"]]
        diffs.append(abs(sizes[0] - saved.loc[start, "library_days"]))
    v1_check = float(max(diffs))
    log.line(f"v1 forecasts, uncentred, fixed library: largest difference from library_selection_val.csv {v1_check:.2e}")
    assert v1_check < 1e-9, "this script does not reproduce step 04b"

residuals, forecast, actual = load(DAILY_FORECASTS_PATH)
assert forecast.index.min() == pd.Timestamp(VAL[0]) and forecast.index.max() == pd.Timestamp(VAL[1])
table = compare(residuals, forecast, actual)
table.to_csv(VAL_DIR / "scenario_design.csv", index=False)
common.write_stamp(VAL_DIR / "scenario_design.csv")
overall = table[table["season"] == "all"].reset_index(drop=True)
chosen, tied = choose(overall)
best = overall.loc[overall["crps"].idxmin()]

# Sensitivity to the seed: reported, not used
seed_rows = []
for seed in OTHER_SEEDS:
    scenario_tools.SEED = seed
    t = compare(residuals, forecast, actual, with_seasons=False)
    pick, _ = choose(t)
    seed_rows.append(t[["centring", "library", "start", "crps"]].assign(
        seed=seed, picked=(t["centring"] == pick["centring"]) & (t["library"] == pick["library"])
        & (t["start"] == pick["start"])))
scenario_tools.SEED = SEED
seeds = pd.concat(seed_rows, ignore_index=True)
seeds.to_csv(VAL_DIR / "scenario_design_seeds.csv", index=False)
common.write_stamp(VAL_DIR / "scenario_design_seeds.csv")
by_seed = seeds.groupby(["centring", "library", "start"], sort=False).agg(
    crps_mean=("crps", "mean"), crps_sd=("crps", "std"), crps_min=("crps", "min"), crps_max=("crps", "max"),
    times_picked=("picked", "sum")).reset_index()

choice = {"centring": chosen["centring"], "library": chosen["library"], "start": chosen["start"],
          "crps": float(chosen["crps"]), "lowest_crps": float(best["crps"]),
          "lowest_crps_variant": [best["centring"], best["library"], best["start"]],
          "tied_variants": int(len(tied)), "v1_check_largest_difference": v1_check}
(VAL_DIR / "scenario_design_choice.json").write_text(json.dumps(choice, indent=1), encoding="utf-8")

# ---------------------------------------------------------------- the report fragment


def variant_table(rows):
    out = rows[["centring", "library", "start", "library_days_first", "library_days_last", "crps", "cov_50",
                "cov_80", "cov_90", "bias", "width_50", "width_80", "width_90"]].copy()
    for c in ["cov_50", "cov_80", "cov_90"]:
        out[c] = (100 * out[c]).map("{:.1f}%".format)
    return common.md_table(out.rename(columns={
        "library_days_first": "library days, first day", "library_days_last": "library days, last day",
        "crps": "CRPS", "cov_50": "50% cov.", "cov_80": "80% cov.", "cov_90": "90% cov.", "bias": "bias",
        "width_50": "50% width", "width_80": "80% width", "width_90": "90% width"}), digits=2)


overall_sorted = overall.sort_values("crps").reset_index(drop=True)
overall_sorted.insert(0, "rank", range(1, len(overall_sorted) + 1))
overall_sorted["above lowest"] = (100 * (overall_sorted["crps"] / best["crps"] - 1)).map("{:+.2f}%".format)
overall_sorted["tied (within 1%)"] = overall_sorted["crps"] <= (1 + TIE) * best["crps"]
ranked = overall_sorted[["rank", "centring", "library", "start", "crps", "above lowest", "tied (within 1%)"]]
ranked = ranked.merge(by_seed, on=["centring", "library", "start"]).rename(columns={
    "crps": "CRPS, seed 42", "crps_mean": "CRPS, mean of seeds 1-20", "crps_sd": "sd over seeds",
    "crps_min": "lowest", "crps_max": "highest", "times_picked": "picked by the rule (of 20 seeds)"})

text = f"""### Scenario design on the validation period

Written by `ml/final/f05_scenario_design.py`. Validation period {VAL[0]} to {VAL[1]}, {len(forecast)} days,
new forecasts. 100 scenarios, seed 42. Prices and widths in DKK/MWh; bias is scenario mean minus actual price.
"""
if v1_check is not None:
    text += f"""
Check of the script: on the v1 forecasts the four uncentred, fixed variants reproduce the table step 04b saved
(`ml/output_v1/library_selection_val.csv`); largest difference in CRPS, coverage, bias and library size {v1_check:.1e}.
"""
text += f"""
#### All 24 variants, ranked by CRPS

{common.md_table(ranked, digits=3)}

#### Full scores, all {len(forecast)} days

{variant_table(overall)}
"""
for season in ["Nov-Feb", "Mar-Oct"]:
    part = table[table["season"] == season]
    label = {"Nov-Feb": "January-February", "Mar-Oct": "March-September"}[season]
    text += f"\n#### Full scores, {label} ({int(part['days'].iloc[0])} days)\n\n{variant_table(part)}\n"
text += f"""
#### The rule applied

- Lowest CRPS: **{best['centring']} / {best['library']} / {best['start']}**, {best['crps']:.3f}.
- Tied with it (CRPS at most {(1 + TIE) * best['crps']:.3f}): {len(tied)} of 24 variants.
- Simplest of the tied (centring, then library, then CRPS): **{chosen['centring']} / {chosen['library']} /
  {chosen['start']}**, CRPS {chosen['crps']:.3f} ({100 * (chosen['crps'] / best['crps'] - 1):+.2f}% against the lowest).
"""
(VAL_DIR / "scenario_design.md").write_text(text, encoding="utf-8")
common.write_stamp(VAL_DIR / "scenario_design.md")
print(text)
log.line(f"chosen: {choice}")
