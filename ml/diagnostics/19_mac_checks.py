"""
Diagnostic 19: the checks that needed steps 00-08 (hour index, imbalance
price switch, scenario scores as the thesis computes them, point forecast
against the naive forecast, and the facts for the Data section).

Reads the raw data in data/, the saved outputs in ml/output/ and the source
of steps 01-08. Nothing is fitted, tuned or solved, and no existing file is
changed. Steps 04, 04b and 07 print most of their numbers without saving
them, so they are run once each in a child process with their output folder
pointed at a temporary folder, and what they print is quoted. The imbalance
price check downloads one day (2025-03-04) of the two source datasets from
Energi Data Service; without a connection that part says so.

Usage (from the folder that contains ml/):
  python ml/diagnostics/19_mac_checks.py

Output: ml/output/diagnostics/mac_checks.md
"""

import json
import os
import re
import subprocess
import sys
import tempfile
import time
from datetime import date
from pathlib import Path

import numpy as np
import pandas as pd
import requests
from scipy import stats

from diag_common import DIAG_DIR, load_scenarios, season_masks
from run_tools import recentre
# diag_common puts ml/ on the import path, so the pipeline modules are imported after it
from config import (AREA, DAILY_FORECASTS_PATH, DATA_DIR, FEATURES, FEATURES_PATH, IMBALANCE_PATH, LIBRARY_CANDIDATES,
                    LIBRARY_START, ML_DIR, N_SCENARIOS, OUT_DIR, PARAMS_PATH, RESIDUALS_PATH, SEED, TARGET, TEST, TRAIN,
                    TRAIN_WINDOW_YEARS, VAL)
from scenario_tools import coverage, crps

SEASONS = ["all", "Nov-Feb", "Mar-Oct"]
LAGS = [0, 7]
ACF_LAGS = range(1, 8)
SPLITS = {"train": TRAIN, "val": VAL, "test": TEST}


# ---------------------------------------------------------------- helpers

def dkk(x):
    return "n/a" if x is None or (isinstance(x, float) and np.isnan(x)) else f"{x:,.2f}"


def r4(x):
    return "n/a" if x is None or (isinstance(x, float) and np.isnan(x)) else f"{x:.4f}"


def table(header, rows):
    """A markdown table from a header and rows of already formatted cells."""
    lines = ["| " + " | ".join(header) + " |", "|" + "|".join("---" for _ in header) + "|"]
    lines += ["| " + " | ".join(str(c) for c in row) + " |" for row in rows]
    return "\n".join(lines)


def quote(path, snippet):
    """A code block with lines quoted from a source file. Fails if the file does not contain them."""
    source = Path(path).read_text(encoding="utf-8")
    assert snippet in source, f"{Path(path).name} does not contain the quoted lines"
    first = source[:source.index(snippet)].count("\n") + 1
    last = first + snippet.count("\n")
    where = f"line {first}" if last == first else f"lines {first}-{last}"
    return f"`{Path(path).name}`, {where}:\n\n```python\n{snippet}\n```"


def run_step(script):
    """
    Run one pipeline script unchanged in a child process, with only the
    folders it writes to (config.FIG_DIR and config.OUT_DIR) pointed at a
    temporary folder. Returns what it printed and the temporary folder.
    """
    folder = Path(tempfile.mkdtemp(prefix="elpris_19_"))
    runner = (f"import sys, runpy\nfrom pathlib import Path\nsys.path.insert(0, r'{ML_DIR}')\nimport config\n"
              f"config.FIG_DIR = Path(r'{folder}'); config.OUT_DIR = Path(r'{folder}')\n"
              f"runpy.run_path(r'{ML_DIR / script}', run_name='__main__')\n")
    env = dict(os.environ, PYTHONDONTWRITEBYTECODE="1", MPLBACKEND="Agg")
    result = subprocess.run([sys.executable, "-c", runner], capture_output=True, text=True, env=env, cwd=str(folder))
    assert result.returncode == 0, f"{script} failed: {result.stderr[-500:]}"
    return result.stdout.strip(), folder


def autocovariances(diff, max_lag):
    """Sample autocovariances gamma_hat(0..max_lag): demeaned with the sample mean, divided by N."""
    centred = diff - diff.mean()
    n = len(diff)
    return np.array([centred @ centred / n] + [centred[k:] @ centred[:-k] / n for k in range(1, max_lag + 1)])


def dm_one_sided(diff, lag):
    """DM = mean / sqrt(V / N) with V = gamma_0 + 2 * sum_{k=1..L} gamma_k, and p = 1 - Phi(DM). nan if V <= 0."""
    gamma = autocovariances(diff, lag)
    long_run = gamma[0] + 2 * gamma[1:].sum()
    if long_run <= 0:
        return np.nan, np.nan, long_run
    dm = diff.mean() / np.sqrt(long_run / len(diff))
    return dm, 1 - stats.norm.cdf(dm), long_run


def seasons_of(days):
    return season_masks(pd.DatetimeIndex(days))


# ---------------------------------------------------------------- data

dates, actual, forecast, scenarios = load_scenarios()
date_strings = [d.strftime("%Y-%m-%d") for d in dates]
n_days, n_scen, n_hours = scenarios.shape
masks = season_masks(dates)
scenarios_recentred = recentre(scenarios, forecast)

features = pd.read_parquet(FEATURES_PATH)
forecasts = pd.read_parquet(DAILY_FORECASTS_PATH)
library = pd.read_parquet(RESIDUALS_PATH)
imbalance = pd.read_parquet(IMBALANCE_PATH).sort_values(["date", "hour"]).reset_index(drop=True)
selection = pd.read_csv(OUT_DIR / "library_selection_val.csv", dtype={"start": str}).set_index("start")
tuned = json.loads(PARAMS_PATH.read_text())
spot = pd.read_parquet(DATA_DIR / "spotprices.parquet")
spot_area = spot[spot["PriceArea"] == AREA].sort_values("HourUTC").reset_index(drop=True)
production = pd.read_parquet(DATA_DIR / "production_consumption.parquet")
wind_solar = pd.read_parquet(DATA_DIR / "wind_solar_forecasts.parquet")

out = []


# ---------------------------------------------------------------- what steps 04, 04b and 07 saved

printed_04, folder_04 = run_step("04_evaluate_forecast.py")
printed_04b, folder_04b = run_step("04b_select_library_start.py")
printed_07, folder_07 = run_step("07_evaluate_scenarios.py")
rerun_selection = pd.read_csv(folder_04b / "library_selection_val.csv", dtype={"start": str}).set_index("start")
selection_reproduced = float((rerun_selection - selection).abs().max().max())

out.append(f"""# Checks that needed steps 00-08

Written by `ml/diagnostics/19_mac_checks.py` on {date.today():%Y-%m-%d}. Follows up on `thesis_checks.md`, which
could not answer some items because steps 00-08 were not on this PC. Nothing was fitted, tuned or solved, and no
existing script, data file or output was changed. Prices are DKK/MWh. Seasons: Nov-Feb and Mar-Oct by delivery
date.

## What steps 04, 04b and 07 saved

| Step | Saved to disk | Printed only (not saved) |
|---|---|---|
| `02_tune.py` | `ml/output/params_tuned.json`: tuned parameters, number of trees, validation MAE | |
| `04_evaluate_forecast.py` | `ml/figures/forecast_test_week.png` | MAE of LightGBM and naive on validation and test, the improvement in percent, the DM statistic and p-value on test |
| `04b_select_library_start.py` | `ml/output/library_selection_val.csv`: per candidate start the library days, CRPS, 50/80/90% coverage and bias on validation | the same table |
| `07_evaluate_scenarios.py` | `ml/figures/scenario_calibration.png`, `ml/figures/scenario_fan.png` | coverage at 10% to 90%, CRPS, point MAE and bias on test |

So the only saved numbers are `library_selection_val.csv` and `params_tuned.json`. They are used as they are
below. Everything else is computed here from the saved data with the pipeline's own functions
(`scenario_tools.crps`, `scenario_tools.coverage`) or formulas. To have the pipeline's own figures next to
them, steps 04, 04b and 07 were each run once, unchanged, with their output folder pointed at a temporary
folder; what they printed is quoted where it is used. The rerun of step 04b reproduces the saved
`library_selection_val.csv` (largest difference {selection_reproduced:.1e}).
""")


# ---------------------------------------------------------------- Part A1: hour index and time zone

# Position h of test day i against the raw DK1 price at Danish time date + h hours
raw_price = spot_area.set_index("HourDK")["SpotPriceDKK"]
raw_price = raw_price[~raw_price.index.duplicated(keep=False)]   # the repeated hour of a 25-hour day, not a test day
stamps = [d + pd.Timedelta(hours=h) for d in dates for h in range(n_hours)]
position_diff = float(np.abs(raw_price.reindex(stamps).to_numpy() - actual.ravel()).max())
utc_price = spot_area.set_index("HourUTC")["SpotPriceDKK"]
as_utc = utc_price.reindex(stamps).to_numpy()
utc_match = int(np.isclose(as_utc, actual.ravel(), atol=1e-9).sum())
imbalance_positions = bool((imbalance.groupby("date")["hour"].apply(list).apply(lambda h: h == list(range(24)))).all())

hours_per_day = spot_area.groupby(spot_area["HourDK"].dt.normalize()).size()
odd_days = hours_per_day[hours_per_day != 24]
odd_rows = [[f"{d:%Y-%m-%d}", int(n), next((name for name, (a, b) in SPLITS.items() if a <= f"{d:%Y-%m-%d}" <= b), "not used")]
            for d, n in odd_days.items()]

out.append(f"""## Part A: the two items `thesis_checks.md` could not check

### A1 hour index and time zone

**Danish local time, and position 0 is the delivery hour 00:00-01:00 Danish time.** This is now read from the
code and confirmed on the data.

- Step 01 takes the delivery day and the hour from `HourDK`, the Danish local time stamp of Energi Data Service:

{quote(ML_DIR / "01_build_features.py", 'df["date"] = df["HourDK"].dt.normalize()   # delivery day' + chr(10) + 'df["hour"] = df["HourDK"].dt.hour')}

- UTC is used for two things only: to sort the rows and check there is no gap (`HourUTC`), and for the naive
  forecast (24 rows back in UTC, see C1). Lagged features are taken per Danish calendar day.
- Step 03 carries `date` and `hour` into `daily_forecasts.parquet`. Step 06 turns them into the arrays with
  `scenario_tools.daily_matrix`, which is `df.pivot(index="date", columns="hour", values=column)`. A pivot sorts
  its columns, so array position h is hour h, and hour h is the hour starting at h:00 Danish time.
- Check on the data: `actual[i, h]` in `scenarios_test.npz` equals `SpotPriceDKK` of {AREA} in
  `data/spotprices.parquet` at `HourDK = date_i + h hours` in all {n_days * n_hours:,} cases (largest difference
  {position_diff:.1e}). Read with `HourUTC = date_i + h hours` instead, only {utc_match:,} of {n_days * n_hours:,}
  match. `imbalance_prices_test.parquet` has `hour` 0-23 on every day
  ({"checked" if imbalance_positions else "CHECK FAILED"}), built in step 08 from the hour in `Europe/Copenhagen`.

The code that drops the 23- and 25-hour days:

{quote(ML_DIR / "01_build_features.py", 'hours_in_day = df.groupby("date")["price"].transform("size")' + chr(10) + 'df = df[hours_in_day == 24]')}

It counts the rows per Danish date and keeps the dates with exactly 24. The comment above it in the script:
"Daylight-saving days have 23 or 25 hours. The battery model works on 24-hour days, so those two days per year
are not forecast. Their prices are still used as features for the following days." Step 08 drops the same days
by keeping only the test dates that are in `features.parquet`. The days in the raw data that do not have 24
hours (`data/spotprices.parquet`, {AREA}):

{table(["date", "hours", "period"], odd_rows)}
""")


# ---------------------------------------------------------------- Part A2: imbalance price switch

def fetch_switch_day():
    """The two source datasets for 2025-03-04, as step 08 requests them (DK1, sorted by Danish time)."""
    frames = {}
    for dataset, column in [("RegulatingBalancePowerdata", "HourDK"), ("ImbalancePrice", "TimeDK")]:
        for attempt in range(5):
            r = requests.get(f"https://api.energidataservice.dk/dataset/{dataset}",
                             params={"start": "2025-03-04", "end": "2025-03-05", "filter": f'{{"PriceArea":["{AREA}"]}}',
                                     "sort": f"{column} asc", "limit": 0}, timeout=120)
            if r.status_code != 429:   # 429 = rate limited: wait as long as the server asks, as step 08 does
                break
            time.sleep(int(r.headers.get("Retry-After", 60)))
        r.raise_for_status()
        frame = pd.DataFrame(r.json()["records"])
        frame["dk"] = pd.to_datetime(frame[column])
        frames[dataset] = frame
    return frames


saved_day = imbalance[imbalance["date"] == "2025-03-04"].set_index("hour")["imbalance_price"]
try:
    source = fetch_switch_day()
    hourly = source["RegulatingBalancePowerdata"].set_index("dk")["ImbalancePriceDKK"]
    quarter = source["ImbalancePrice"]
    quarter_mean = quarter.groupby(quarter["dk"].dt.floor("h"))["ImbalancePriceDKK"].agg(["mean", "count", "min", "max"])
    switch_rows = []
    for h in range(8, 16):
        stamp = pd.Timestamp("2025-03-04") + pd.Timedelta(hours=h)
        in_hourly = repr(float(hourly[stamp])) if stamp in hourly.index else "no row"
        if stamp in quarter_mean.index:
            q = quarter_mean.loc[stamp]
            in_quarter = f"{repr(float(q['mean']))} (mean of {int(q['count'])} quarters)"
        else:
            in_quarter = "no row"
        saved = float(saved_day[h])
        origin = ("RegulatingBalancePowerdata" if stamp in hourly.index and saved == float(hourly[stamp])
                  else "ImbalancePrice" if stamp in quarter_mean.index and np.isclose(saved, quarter_mean.loc[stamp, "mean"], atol=1e-9)
                  else "neither")
        switch_rows.append([f"{h}:00-{h + 1}:00", repr(saved), in_hourly, in_quarter, origin])
    last_hourly, first_quarter = hourly.index.max(), quarter["dk"].min()
    api_text = f"""Downloaded on {date.today():%Y-%m-%d} from the Energi Data Service API, the day 2025-03-04 for {AREA}, with the same
request as step 08. `RegulatingBalancePowerdata` has {len(hourly)} hourly rows that day, the last at
`HourDK` {last_hourly:%Y-%m-%d %H:%M}. `ImbalancePrice` has {len(quarter)} quarter-hour rows, the first at `TimeDK`
{first_quarter:%Y-%m-%d %H:%M}. Hours 8 to 15 Danish time, next to the saved file:

{table(["hour (Danish time)", "saved in `imbalance_prices_test.parquet`", "`RegulatingBalancePowerdata`", "`ImbalancePrice`", "saved value comes from"], switch_rows)}"""
    api_ok = True
except Exception as error:   # no connection, or the API changed
    api_ok = False
    api_text = (f"The two source datasets could not be downloaded ({type(error).__name__}), so the saved values could "
                "not be compared with them in this run.")

residue = np.abs(imbalance["imbalance_price"] - imbalance["imbalance_price"].round(2))
noisy = (residue > 1e-9) & (residue < 1e-4)
last_noisy = imbalance.iloc[np.where(noisy)[0][-1]]
if api_ok:
    switch_conclusion = f"""So hours 10, 11 and 12 come from the hourly dataset, as the code says. The change of character at hour 10 that
`thesis_checks.md` reported is inside `RegulatingBalancePowerdata` itself: up to the hour 9:00 its prices carry
single-precision noise (for example 456.709991), and from 10:00 they are exact two-decimal numbers. The last
value of the first kind in the saved file is {last_noisy["date"]:%Y-%m-%d} hour {int(last_noisy["hour"])}. That
observation was correct, but the conclusion drawn from it, that the second source starts there, was not. The
saved value for 12:00-13:00 is {repr(float(saved_day[12]))}, the hourly dataset's value; the three quarter-hour
prices of that hour (12:15, 12:30, 12:45) are {repr(float(quarter.loc[quarter["dk"].dt.floor("h") == pd.Timestamp("2025-03-04 12:00"), "ImbalancePriceDKK"].iloc[0]))}."""
else:
    switch_conclusion = """Without the source data the answer rests on the code: it takes the hourly dataset up to 12:00. The change of
character at hour 10 in the saved file is then a property of the hourly dataset, but that could not be confirmed
in this run. Run the script again with a connection to get the comparison."""

out.append(f"""### A2 imbalance price switch

**The README is right: the switch is after the hour 12:00-13:00 Danish time on 2025-03-04. My reading in
`thesis_checks.md` (A6, "from hour 10") was wrong.**

What the code does:

{quote(ML_DIR / "08_imbalance_prices.py", 'LAST_HOURLY_HOUR_DK = pd.Timestamp("2025-03-04 12:00")')}

{quote(ML_DIR / "08_imbalance_prices.py", 'hourly = fetch("RegulatingBalancePowerdata", "HourDK")' + chr(10) + 'hourly = hourly[hourly["dk"] <= LAST_HOURLY_HOUR_DK]')}

{quote(ML_DIR / "08_imbalance_prices.py", 'quarter["utc"] = quarter["utc"].dt.floor("h")' + chr(10) + 'quarter = quarter[quarter["utc"] > hourly["utc"].max()]')}

- **Last hour from `RegulatingBalancePowerdata`:** the row stamped `HourDK` 2025-03-04 12:00, the hour
  12:00-13:00 Danish time (CET, 11:00-12:00 UTC). The cut-off is compared with `HourDK`, so it is in Danish time.
- **First hour from `ImbalancePrice`:** 13:00-14:00 Danish time (12:00-13:00 UTC). The quarter-hours are
  assigned to their UTC hour and only hours after the last hourly one are kept. `ImbalancePrice` starts at 12:15
  Danish time, so its first three quarters (12:15, 12:30, 12:45) fall in the hour that the hourly dataset already
  covers and are not used. The test for "after" is done in UTC, the time stamps of the result are converted to
  `Europe/Copenhagen` for the `date` and `hour` columns.
- **Averaging:** a plain mean. `quarter.groupby("utc", as_index=False)["ImbalancePriceDKK"].mean()`, after an
  assertion that every hour has exactly four quarter-hour prices
  (`assert (quarter_counts == 4).all()`). No weights.

Why the saved file looks different from hour 10: {api_text}

{switch_conclusion}
""")


# ---------------------------------------------------------------- Part B: scenario evaluation

def scores(scen_all, mask):
    """Coverage of the 80% interval, mean width, CRPS and MAE for the days in mask, with the functions of scenario_tools."""
    s, a, f = scen_all[mask], actual[mask], forecast[mask]
    lower, upper = np.quantile(s, 0.1, axis=1), np.quantile(s, 0.9, axis=1)   # the rule inside scenario_tools.coverage
    mae = np.abs(a - f).mean()
    score = crps(s, a)
    return {"coverage": coverage(s, a, 0.8), "width": (upper - lower).mean(), "crps": score, "mae": mae,
            "ratio": score / mae, "bias": (s.mean(axis=1) - a).mean()}


b2 = {(run, season): scores(scen_all, masks[season])
      for run, scen_all in [("original", scenarios), ("recentred", scenarios_recentred)] for season in SEASONS}
b2_rows = [[run, season, int(masks[season].sum()), r4(v["coverage"]), dkk(v["width"]), dkk(v["crps"]), dkk(v["mae"]),
            r4(v["ratio"]), dkk(v["bias"])] for (run, season), v in b2.items()]

# Part C4 of thesis_checks.md, read from the file
earlier = {}
for line in (DIAG_DIR / "thesis_checks.md").read_text(encoding="utf-8").splitlines():
    cells = [c.strip() for c in line.strip("|").split("|")]
    if len(cells) == 6 and cells[0] in ["original", "recentred"] and cells[1] in SEASONS:
        earlier[(cells[0], cells[1])] = (float(cells[3]), float(cells[4].replace(",", "")), float(cells[5].replace(",", "")))
compare_rows = [[run, season, r4(earlier[(run, season)][0]), r4(v["coverage"]), dkk(earlier[(run, season)][1]), dkk(v["crps"]),
                 dkk(earlier[(run, season)][2]), dkk(v["width"])] for (run, season), v in b2.items()]
largest_gap = max(max(abs(earlier[k][0] - round(v["coverage"], 4)), abs(earlier[k][1] - round(v["crps"], 2)),
                      abs(earlier[k][2] - round(v["width"], 2))) for k, v in b2.items())

selection_rows = [[start, int(row["library_days"]), dkk(row["crps"]), r4(row["cov_50"]), r4(row["cov_80"]), r4(row["cov_90"]),
                   dkk(row["bias"]), "chosen" if start == LIBRARY_START else ""] for start, row in selection.iterrows()]

# The library
library_matrix = library.pivot(index="date", columns="hour", values="residual")
hourly_mean = library_matrix.mean(axis=0)
extreme = library.loc[library["residual"].abs().idxmax()]
calendar = pd.date_range(library["date"].min(), library["date"].max())
library_missing = [f"{d:%Y-%m-%d}" for d in calendar.difference(library_matrix.index)]

out.append(f"""## Part B: scenario evaluation, as the thesis does it

### B1 the CRPS and coverage functions

{quote(ML_DIR / "scenario_tools.py", '''    term1 = np.abs(scenarios - actual[:, None, :]).mean(axis=1)                 # (days, 24)
    term2 = np.array([np.abs(s[:, None, :] - s[None, :, :]).mean(axis=(0, 1))  # loop over days
                      for s in scenarios])                                     # to save memory
    return (term1 - 0.5 * term2).mean()''')}

{quote(ML_DIR / "scenario_tools.py", '''    lower = np.quantile(scenarios, (1 - level) / 2, axis=1)   # (days, 24)
    upper = np.quantile(scenarios, (1 + level) / 2, axis=1)
    return np.mean((actual >= lower) & (actual <= upper))''')}

- **CRPS spread term: 1/(2 S^2).** `term2` is the mean of `|x_s - x_s'|` over all S x S ordered pairs, the pairs
  with s = s' included (they contribute 0), and it is multiplied by 0.5. With S = {N_SCENARIOS} that is
  `(1 / (2 S^2)) * sum_s sum_s' |x_s - x_s'|`. It is not the 1/(2 S (S - 1)) version. The first term is
  `(1/S) * sum_s |x_s - y|`. The docstring cites Gneiting and Raftery (2007).
- **Percentile rule:** `numpy.quantile` with its default method, linear interpolation between order statistics.
  For the 80% interval the bounds are the 0.10 and 0.90 quantiles of the {N_SCENARIOS} scenarios of that day and
  hour.
- **Interval ends are included:** `actual >= lower` and `actual <= upper`.
- **Averaging:** both are computed per day and hour and then averaged with equal weight over all days and hours
  (`.mean()` over the (days, 24) array). A season value is therefore the same function applied to that season's
  days.

### B2 test period, {n_days} days

Computed with `scenario_tools.crps` and `scenario_tools.coverage` (level 0.8) on `scenarios_test.npz`. The
recentred scenarios are `run_tools.recentre(scenarios, forecast)`. The interval width is not a pipeline function;
it is the mean of the 0.90 minus the 0.10 quantile with the same `numpy.quantile` rule. MAE is the mean of
`|actual - forecast|` in the same file. Bias is the mean of scenario mean minus actual, as steps 04b and 07
define it.

{table(["scenarios", "season", "days", "coverage of the 80% interval", "mean interval width", "CRPS", "MAE point forecast",
        "CRPS / MAE", "bias (scenario mean - actual)"], b2_rows)}

Step 07 itself, run unchanged with its figures sent to a temporary folder, prints for the original scenarios:

```
{printed_07}
```

Against Part C4 of `thesis_checks.md`:

{table(["scenarios", "season", "coverage, thesis_checks", "coverage, here", "CRPS, thesis_checks", "CRPS, here",
        "width, thesis_checks", "width, here"], compare_rows)}

**No difference** (largest gap at the reported precision: {largest_gap:.4f}). Script 18 used the same estimator
without knowing it: spread weight 1/(2 S^2), linear-interpolation percentiles, ends included, equal weights. So
the numbers in C4 are the thesis's numbers. Recentring leaves the width unchanged and moves coverage and CRPS
only a little.

### B3 validation numbers from step 04b

Saved in `ml/output/library_selection_val.csv` (written by `04b_select_library_start.py`; a rerun into a
temporary folder gives the same table). Validation period {VAL[0]} to {VAL[1]}, {int(features.loc[features["split"] == "val", "date"].nunique())} days.

{table(["library start", "library days", "CRPS", "50% coverage", "80% coverage", "90% coverage", "bias (scenario mean - actual)", ""],
       selection_rows)}

| Thesis | Saved | Agrees |
|---|---|---|
| CRPS 100.0 for the library from 1 January 2023 | {dkk(selection.loc["2023-01-01", "crps"])} | yes, rounded |
| CRPS 108.5 for July 2021 | {dkk(selection.loc["2021-07-01", "crps"])} | yes, rounded |
| CRPS 102.1 for July 2023 | {dkk(selection.loc["2023-07-01", "crps"])} | yes, rounded |
| the 1 July 2022 value | {dkk(selection.loc["2022-07-01", "crps"])} | (not quoted in the thesis list) |
| 80% coverage 83.4% | {r4(selection.loc["2023-01-01", "cov_80"])} | yes |
| 80% coverage 94.9% | {r4(selection.loc["2021-07-01", "cov_80"])} (library from July 2021) | yes |
| mean bias -33.5 | {dkk(selection.loc["2023-01-01", "bias"])} | yes, rounded |
| mean bias +8.5 | {dkk(selection.loc["2021-07-01", "bias"])} (library from July 2021) | yes, rounded |

**Are validation and test computed the same way? The scores yes, the library no.**

- Same: both use `scenario_tools.draw_scenarios` (seed {SEED}, {N_SCENARIOS} scenarios, whole days drawn with
  replacement, residuals not centred), `scenario_tools.crps`, `scenario_tools.coverage`, and the same bias
  definition. Both sets of point forecasts are daily recalibrated forecasts from step 03.
- Different: the library. For validation each candidate library ends the day before validation starts
  (2023-12-31), so the chosen candidate has {int(selection.loc[LIBRARY_START, "library_days"])} days there. For the test period the library
  runs on to 2024-09-30 and has {library_matrix.shape[0]} days (B4). So the validation and test scores can be
  compared as scores of the same method, but not as scores of the same library.
- Side by side for the chosen start: validation CRPS {dkk(selection.loc[LIBRARY_START, "crps"])}, 80% coverage
  {r4(selection.loc[LIBRARY_START, "cov_80"])}, bias {dkk(selection.loc[LIBRARY_START, "bias"])}; test CRPS
  {dkk(b2[("original", "all")]["crps"])}, 80% coverage {r4(b2[("original", "all")]["coverage"])}, bias
  {dkk(b2[("original", "all")]["bias"])}.

### B4 the library used for the test period

From `ml/output/residual_library.parquet` (written by `05_residual_library.py`; residual is actual minus
forecast).

| | |
|---|---|
| Daily vectors | {library_matrix.shape[0]} (thesis: 636) |
| Date range | {library["date"].min():%Y-%m-%d} to {library["date"].max():%Y-%m-%d} |
| Calendar days in that range | {len(calendar)}; missing: {", ".join(library_missing)} (the clock-change days) |
| Hourly mean residual, lowest | {dkk(hourly_mean.min())} at hour {int(hourly_mean.idxmin())} |
| Hourly mean residual, highest | {dkk(hourly_mean.max())} at hour {int(hourly_mean.idxmax())} |
| Mean residual, all hours | {dkk(library["residual"].mean())} |
| Mean absolute residual | {dkk(library["residual"].abs().mean())} |
| Largest absolute residual | {dkk(abs(extreme["residual"]))} (residual {dkk(extreme["residual"])}) on {extreme["date"]:%Y-%m-%d}, hour {int(extreme["hour"])} |

These agree with the library that diagnostic 11 reconstructed from the scenarios (636 vectors, hourly means from
-69.9 to +39.7, largest absolute residual 3,332; Part 1 of `report.md`), which now also has its dates.
""")


# ---------------------------------------------------------------- Part C: point forecast against naive

# As step 04: the naive forecast is taken from features.parquet and merged onto the forecasts
fc = forecasts.drop(columns="naive", errors="ignore").merge(features[["date", "hour", "naive"]], on=["date", "hour"], how="left")
assert fc["naive"].notna().all()


def matrices(split):
    part = fc[fc["split"] == split]
    wide = {c: part.pivot(index="date", columns="hour", values=c) for c in [TARGET, "forecast", "naive"]}
    return wide[TARGET].index, wide[TARGET].to_numpy(), wide["forecast"].to_numpy(), wide["naive"].to_numpy()


def forecast_tables(split):
    days, y, lgbm, naive = matrices(split)
    split_masks = seasons_of(days)
    error_rows = []
    for season in SEASONS:
        m = split_masks[season]
        if m.sum() == 0:
            continue
        mae_l, mae_n = np.abs(y[m] - lgbm[m]).mean(), np.abs(y[m] - naive[m]).mean()
        error_rows.append([season, int(m.sum()), dkk(mae_l), dkk(np.sqrt(((y[m] - lgbm[m]) ** 2).mean())),
                           dkk(mae_n), dkk(np.sqrt(((y[m] - naive[m]) ** 2).mean())), r4(mae_l / mae_n)])
    differential = np.abs(y - naive).sum(axis=1) - np.abs(y - lgbm).sum(axis=1)
    dm_rows = []
    for lag in LAGS:
        dm, p, long_run = dm_one_sided(differential, lag)
        dm_rows.append([lag, dkk(long_run), r4(dm), r4(p), "yes" if long_run <= 0 else "no"])
    gamma = autocovariances(differential, max(ACF_LAGS))
    step04 = differential.mean() / np.sqrt(differential.var() / len(differential))     # the line in step 04
    return {"days": days, "errors": error_rows, "dm": dm_rows, "acf": [[r4(a) for a in gamma[1:] / gamma[0]]],
            "n": len(differential), "mean": differential.mean(), "step04": step04, "y": y, "naive": naive}


test_part, val_part = forecast_tables("test"), forecast_tables("val")
assert list(test_part["days"].strftime("%Y-%m-%d")) == date_strings

# Where the naive value of an hour comes from: the row 24 UTC hours earlier
by_utc = spot_area.set_index("HourUTC")
naive_rows = []
for day in ["2024-10-01", "2024-10-28", "2025-03-31"]:
    for h in [0, 1, 2, 3, 23]:
        now = spot_area[spot_area["HourDK"] == pd.Timestamp(day) + pd.Timedelta(hours=h)].iloc[0]
        earlier_row = by_utc.loc[now["HourUTC"] - pd.Timedelta(hours=24)]
        earlier_row = earlier_row.iloc[0] if isinstance(earlier_row, pd.DataFrame) else earlier_row
        saved = features[(features["date"] == day) & (features["hour"] == h)]["naive"].iloc[0]
        naive_rows.append([day, h, f"{earlier_row['HourDK']:%Y-%m-%d %H:%M}", dkk(float(earlier_row["SpotPriceDKK"])),
                           dkk(float(saved)), "yes" if np.isclose(saved, earlier_row["SpotPriceDKK"]) else "NO"])
all_naive_present = int(features.loc[features["split"].isin(["val", "test"]), "naive"].isna().sum())

out.append(f"""## Part C: point forecast against the naive forecast

### C1 the naive baseline

Step 01 defines it and step 04 reads it from `features.parquet`:

{quote(ML_DIR / "01_build_features.py", 'df["naive"] = df["price"].shift(24)')}

{quote(ML_DIR / "04_evaluate_forecast.py", 'naive = pd.read_parquet(FEATURES_PATH, columns=["date", "hour", "naive"])' + chr(10) + 'fc = fc.merge(naive, on=["date", "hour"], how="left")' + chr(10) + 'assert fc["naive"].notna().all(), "naive forecast missing"')}

The rows are consecutive UTC hours (asserted in step 01 just above the first line), so 24 rows back is the price
24 real hours earlier. The shift is done before the clock-change days are dropped, so their prices are still
available as naive values for the following day.

- **2024-10-01:** the raw prices run from 2020-01-01, so the day before the test period is there. The naive
  forecast is the price of the same hour on 2024-09-30.
- **The day after a clock change** (2024-10-28 and 2025-03-31): 24 real hours back is not the same clock hour on
  the day before for the first hours of the day, because the day before had 25 or 23 hours. From the hour after
  the change on, it is the same clock hour again.
- There is no missing naive value in the validation or test period ({all_naive_present} missing).

Where the naive value comes from, checked against `data/spotprices.parquet`:

{table(["delivery day", "hour", "naive is the price at (Danish time)", "that price", "`naive` in features.parquet", "equal"], naive_rows)}

So all {n_days} test days have a naive forecast, including the three days `thesis_checks.md` (C2) had to leave
out.

### C2 MAE and RMSE on the test period

Step 04 saves no numbers. It prints the two MAE values (quoted below); RMSE and the seasons are computed here from
`daily_forecasts.parquet` (`price`, `forecast`) and `features.parquet` (`naive`), merged as step 04 does.

{table(["season", "days", "MAE point forecast", "RMSE point forecast", "MAE naive", "RMSE naive", "MAE point forecast / MAE naive"],
       test_part["errors"])}

Step 04 itself, run unchanged with its figure sent to a temporary folder, prints:

```
{printed_04}
```

### C3 multivariate Diebold-Mariano on the test period

Daily loss differential: sum over the 24 hours of `|error naive| - |error LightGBM|`, so positive means LightGBM
is more accurate. H0: LightGBM is not more accurate. `p = 1 - Phi(DM)`. `DM = mean / sqrt(V / N)` with
`V = gamma_0 + 2 * sum_{{k=1..L}} gamma_k`, `gamma_k` demeaned with the sample mean and divided by N.
N = {test_part["n"]} days, mean differential {dkk(test_part["mean"])} per day ({dkk(test_part["mean"] / 24)} per hour).

{table(["L", "V", "DM", "one-sided p", "V <= 0"], test_part["dm"])}

Autocorrelation of the daily loss differential, `gamma_k / gamma_0` (95% band under no autocorrelation:
+-{r4(1.96 / np.sqrt(test_part["n"]))}):

{table([f"lag {k}" for k in ACF_LAGS], test_part["acf"])}

**Step 04 already computes this test, and it matches L = 0 exactly.**

{quote(ML_DIR / "04_evaluate_forecast.py", '''    loss_1 = np.abs(actual - forecast_1).sum(axis=1)   # daily absolute error
    loss_2 = np.abs(actual - forecast_2).sum(axis=1)
    d = loss_1 - loss_2                                 # > 0 when forecast_2 is better
    dm_stat = d.mean() / np.sqrt(d.var() / len(d))
    p_value = 1 - stats.norm.cdf(dm_stat)''')}

It is called with `forecast_1` = naive and `forecast_2` = LightGBM. `d.var()` on a numpy array divides by N
(not N - 1), so it is `gamma_0`, and the statistic is the L = 0 row: {r4(test_part["step04"])} with this line,
printed by step 04 as "DM = {re.search(r"DM = ([-0-9.]+)", printed_04).group(1)}". It has no autocorrelation term,
so it does not match L = 7. The 360-day figures in `thesis_checks.md` (C2 and C3) used the previous calendar
day as the naive forecast and left out three days; the tables above replace them.

### C4 validation period

Same computations on the validation period ({VAL[0]} to {VAL[1]}, {val_part["n"]} days; January and February
are the only Nov-Feb months in it). The forecasts are the daily recalibrated ones of step 03.

{table(["season", "days", "MAE point forecast", "RMSE point forecast", "MAE naive", "RMSE naive", "MAE point forecast / MAE naive"],
       val_part["errors"])}

Mean daily loss differential {dkk(val_part["mean"])} ({dkk(val_part["mean"] / 24)} per hour).

{table(["L", "V", "DM", "one-sided p", "V <= 0"], val_part["dm"])}

{table([f"lag {k}" for k in ACF_LAGS], val_part["acf"])}

95% band for the autocorrelations: +-{r4(1.96 / np.sqrt(val_part["n"]))}. Step 04 prints no DM test for the
validation period.

**The validation MAE the tuning reached: {dkk(tuned["val_mae"])}** (`val_mae` in `params_tuned.json`, with
{tuned["best_iteration"]:,} trees). That is one model fitted on the whole training period and scored on
validation, the best of the Optuna trials. It is not the same quantity as the {val_part["errors"][0][2]} above,
which comes from the daily recalibrated models. Both are optimistic for the same reason: the hyperparameters and
the number of trees were chosen on the validation period (step 04 says so in its docstring).
""")


# ---------------------------------------------------------------- Part D: facts for the Data section

# D2 periods
period_rows, dropped_rows = [], []
for name, (start, end) in SPLITS.items():
    days = pd.DatetimeIndex(sorted(features.loc[features["split"] == name, "date"].unique()))
    calendar_days = pd.date_range(start, end)
    dropped = calendar_days.difference(days)
    period_rows.append([name, start, end, f"{len(calendar_days):,}", f"{len(days):,}", len(dropped)])
    for d in dropped:
        dropped_rows.append([name, f"{d:%Y-%m-%d}", int(hours_per_day.get(d, 0)),
                             "clock change" if hours_per_day.get(d, 0) in (23, 25) else "other"])
unused = features[features["split"] == "unused"]

# D3 features
def group(names):
    return f"{len(names)}: `{names[0]}`" + (f" ... `{names[-1]}`" if len(names) > 1 else "")


price_features = [f for f in FEATURES if f.startswith("price_d")]
wind_solar_features = [f for f in FEATURES if "_da_d" in f]
consumption_features = [f for f in FEATURES if f.startswith("consumption_d")]
weekday_features = [f for f in FEATURES if f.startswith("dow_")]
other_features = [f for f in FEATURES if f in ["hour", "month", "is_holiday"]]
assert len(price_features + wind_solar_features + consumption_features + weekday_features + other_features) == len(FEATURES)
crisis_columns = [c for c in features.columns if "crisis" in c.lower() or "regime" in c.lower()]

# D4 missing values, in the rows the models can use (from the data start in config.TRAIN)
used = features[features["date"] >= TRAIN[0]]
missing = used[FEATURES].isna().sum()
missing = missing[missing > 0]
missing_rows = []
for name in missing.index:
    by_split = used.groupby("split")[name].apply(lambda s: int(s.isna().sum()))
    missing_rows.append([f"`{name}`", int(missing[name])] + [int(by_split.get(s, 0)) for s in ["train", "val", "test"]])
price_missing = int(missing[[n for n in missing.index if n.startswith("price_d")]].sum()) if len(missing) else 0
raw_wind_rows = []
expected_hours = len(pd.date_range(wind_solar["HourUTC"].min(), wind_solar["HourUTC"].max(), freq="h"))
for kind, g in wind_solar.groupby("ForecastType"):
    raw_wind_rows.append([kind, f"{expected_hours:,}", f"{len(g):,}", expected_hours - g["HourUTC"].nunique(),
                          int(g["ForecastDayAhead"].isna().sum())])
n_trials = int(re.search(r"^N_TRIALS = (\d+)", (ML_DIR / "02_tune.py").read_text(encoding="utf-8"), re.M).group(1))
consumption_raw = production[production["PriceArea"] == AREA]
target_missing = int(used[TARGET].isna().sum())

# D6 price statistics
stat_rows = []
for name in ["train", "val", "test"]:
    p = features.loc[features["split"] == name, "price"]
    stat_rows.append([name, f"{len(p):,}", dkk(p.mean()), dkk(p.median()), dkk(p.std()), dkk(p.min()), dkk(p.max()), int((p < 0).sum())])

# Rows in the training window of each forecast day (step 03: the last 4 years up to d-1, from the data start)
day_rows = features.groupby("date").size()
day_rows = day_rows[day_rows.index >= TRAIN[0]]
cumulative = day_rows.cumsum()
window = {}
for day in sorted(forecasts["date"].unique()):
    start = max(pd.Timestamp(TRAIN[0]), day - pd.DateOffset(years=TRAIN_WINDOW_YEARS))
    window[day] = int(day_rows[(day_rows.index >= start) & (day_rows.index < day)].sum())
window = pd.Series(window)
test_window = window[window.index >= TEST[0]]
first_full = min(d for d in window.index if d - pd.DateOffset(years=TRAIN_WINDOW_YEARS) >= pd.Timestamp(TRAIN[0]))
rate = (spot_area["SpotPriceDKK"] / spot_area["SpotPriceEUR"]).replace([np.inf, -np.inf], np.nan).dropna()

out.append(f"""## Part D: facts for the Data section

### D1 sources

All from Energi Data Service (`https://api.energidataservice.dk/dataset/<name>`). The price area is `{AREA}`
(`config.AREA`) for everything the model uses.

| Series | Dataset | Column used | Price area | Unit as the code names it | Date range downloaded | Fetched by | Saved as |
|---|---|---|---|---|---|---|---|
| Day-ahead price (target and price features) | `Elspotprices` | `SpotPriceDKK` | DK1 and DK2 downloaded, DK1 used | DKK/MWh | {spot["HourDK"].min():%Y-%m-%d %H:%M} to {spot["HourDK"].max():%Y-%m-%d %H:%M} Danish time (request: 2020-01-01 to 2025-10-01, end exclusive) | `data/Data Fetching.py` | `data/spotprices.parquet` |
| Wind and solar forecast | `Forecasts_Hour` | `ForecastDayAhead`, for `ForecastType` Onshore Wind, Offshore Wind and Solar | DK1 | not stated in the code | {wind_solar["HourDK"].min():%Y-%m-%d %H:%M} to {wind_solar["HourDK"].max():%Y-%m-%d %H:%M} Danish time (request: 2020-12-01 to 2025-10-01) | `data/fetch_forecasts.py` | `data/wind_solar_forecasts.parquet` |
| Consumption | `ProductionConsumptionSettlement` | `GrossConsumptionMWh` | DK1 and DK2 downloaded, DK1 used | MWh per hour (from the column name) | {production["HourDK"].min():%Y-%m-%d %H:%M} to {production["HourDK"].max():%Y-%m-%d %H:%M} Danish time | `data/Data Fetching.py` | `data/production_consumption.parquet` |
| Imbalance price, hourly | `RegulatingBalancePowerdata` | `ImbalancePriceDKK` | DK1 | DKK/MWh | request {pd.Timestamp(TEST[0]) - pd.Timedelta(days=1):%Y-%m-%d} to {pd.Timestamp(TEST[1]) + pd.Timedelta(days=2):%Y-%m-%d}; used up to 2025-03-04 12:00 Danish time | `ml/08_imbalance_prices.py` | `ml/output/imbalance_prices_test.parquet` (test days only) |
| Imbalance price, 15-minute | `ImbalancePrice` | `ImbalancePriceDKK` | DK1 | DKK/MWh | same request; used from 2025-03-04 13:00 Danish time | `ml/08_imbalance_prices.py` | same file |

- **Currency: nothing is converted in the code.** Every price column used is the dataset's own DKK column.
  `Elspotprices` also delivers `SpotPriceEUR` (it is in `data/spotprices.parquet` and is not used). The ratio
  `SpotPriceDKK / SpotPriceEUR` in that file has median {r4(float(rate.median()))} (middle half {r4(float(rate.quantile(0.25)))} to
  {r4(float(rate.quantile(0.75)))}), so Energinet converts at about the daily rate, but which rate source Energinet
  uses is not in the code or the data. It has to come from the dataset documentation.
- The unit of `ForecastDayAhead` is not stated in the code either. `data/fetch_forecasts.py` points to the
  dataset metadata (`https://api.energidataservice.dk/meta/dataset/Forecasts_Hour`) for it.
- `data/production_consumption.parquet` holds all {production.shape[1]} columns of the dataset; only
  `GrossConsumptionMWh` is used.
- The fetch of the wind and solar forecasts starts in December 2020 so that the forecast from 7 days earlier
  exists for the first days of 2021 (docstring of `data/fetch_forecasts.py`).

### D2 periods

From `config.py` (`TRAIN`, `VAL`, `TEST`; both ends included) and the `split` column of `features.parquet`.

{table(["period", "first date", "last date", "calendar days", "days in the data", "dropped"], period_rows)}

Dropped days, with the number of hours they have in `data/spotprices.parquet`:

{table(["period", "date", "hours", "reason"], dropped_rows)}

- All dropped days are clock-change days. No day is dropped for missing data.
- 2020 (and nothing else) is labelled "unused": {int(unused["date"].nunique())} days, {unused["date"].min():%Y-%m-%d} to
  {unused["date"].max():%Y-%m-%d}. `config.py`: "2020 is left out because COVID lockdowns distorted demand." Its
  prices are still the lagged price features of the first days of 2021.
- The daily forecasts of step 03 start on {forecasts["date"].min():%Y-%m-%d} (the earliest library candidate) and
  cover {int(forecasts["date"].nunique()):,} days.

### D3 features

`config.FEATURES`, {len(FEATURES)} features. Day d is the delivery day; "d-k" is the Danish calendar day k days
earlier. One row per delivery hour.

| Group | Features | Number and names | Refers to |
|---|---|---|---|
| Prices | all 24 hourly prices of days d-1, d-2, d-3 and d-7 (`PRICE_LAG_DAYS`) | {group(price_features)} | the same {len(price_features)} values for every hour of day d |
| Wind and solar | day-ahead forecast at the same hour on d-1 and d-7 (`FORECAST_LAG_DAYS`), for onshore wind, offshore wind and solar | {len(wind_solar_features)}: {", ".join(f"`{f}`" for f in wind_solar_features)} | the same hour h on the lag day |
| Consumption | realized gross consumption at the same hour on d-2 and d-7 (`CONSUMPTION_LAG_DAYS`) | {len(consumption_features)}: {", ".join(f"`{f}`" for f in consumption_features)} | the same hour h on the lag day |
| Calendar | hour of day (0-23), month (1-12), holiday dummy | {len(other_features)}: {", ".join(f"`{f}`" for f in other_features)} | the delivery hour, Danish time |
| Weekday dummies | seven 0/1 columns, `dow_0` = Monday | {len(weekday_features)}: `dow_0` ... `dow_6` | the delivery day |

- **Dummies:** the seven weekday dummies and `is_holiday`. `hour` and `month` are integers, not dummies.
  `is_holiday` is 1 on New Year's Day, Maundy Thursday, Good Friday, Easter Sunday, Easter Monday, Ascension
  Day, Whit Sunday, Whit Monday, Constitution Day (5 June), 24, 25, 26 and 31 December, and Great Prayer Day
  before 2024 (`danish_holidays` in `01_build_features.py`).
- **Crisis flag: there is none.** No feature and no column marks the 2022 crisis
  ({"no column with 'crisis' or 'regime' in its name" if not crisis_columns else crisis_columns}). The crisis is
  handled by the choice of loss (MAE) and of the library start, not by a feature.
- The forecast for day d itself (wind, solar) is not a feature, because it is published at 18:00 on d-1, after
  the bid deadline. Step 01 asserts for every feature that it is known before noon on d-1.
- **`features.parquet`: {features.shape[0]:,} rows and {features.shape[1]} columns**: the {len(FEATURES)} features plus `HourUTC`, `HourDK`,
  `date`, `split`, `price` (the target) and `naive`. Rows per period: train
  {int((features["split"] == "train").sum()):,}, validation {int((features["split"] == "val").sum()):,}, test
  {int((features["split"] == "test").sum()):,}, unused (2020) {int((features["split"] == "unused").sum()):,}.

### D4 missing values

Counted in `features.parquet` on the rows from {TRAIN[0]} on ({len(used):,} rows). The target `price` has
{target_missing} missing values.

{table(["feature", "missing", "in train", "in validation", "in test"], missing_rows) if missing_rows else "No feature has a missing value."}

Where they come from:

- **Price features, hour 2 ({price_missing} values in all).** A 23-hour clock-change day has no hour 2, so
  `price_d{{k}}_h02` is missing on the day that has that day as lag d-k. `daily_matrix` in step 01: "A 23-hour
  daylight-saving day has no hour 2, which stays missing. A 25-hour day has two hour-2 values, which are
  averaged."
- **Wind and solar features.** Gaps in `Forecasts_Hour`, {AREA}, in `data/wind_solar_forecasts.parquet`
  ({wind_solar["HourDK"].min():%Y-%m-%d} to {wind_solar["HourDK"].max():%Y-%m-%d} Danish time):

{table(["forecast type", "hours in the range", "rows", "hours with no row", "rows with an empty forecast"], raw_wind_rows)}

- **Consumption features.** `GrossConsumptionMWh` for {AREA} has {int(consumption_raw["GrossConsumptionMWh"].isna().sum())} missing
  values in `data/production_consumption.parquet`; the missing feature values are again hour 2 after a 23-hour
  day.
- **Handling: nothing is imputed.** The values stay missing and LightGBM handles them itself (step 01: "Missing
  forecasts stay missing: LightGBM handles missing values natively by sending them to whichever side of each
  split reduces the loss most, so nothing is imputed").

### D5 tuning

From `02_tune.py` and `ml/output/params_tuned.json`.

| Hyperparameter | Search range | Scale | Final value |
|---|---|---|---|
| `learning_rate` | 0.01 to 0.2 | log | {tuned["params"]["learning_rate"]:.6f} |
| `num_leaves` | 15 to 255 | integer | {tuned["params"]["num_leaves"]} |
| `max_depth` | 3 to 12 | integer | {tuned["params"]["max_depth"]} |
| `min_data_in_leaf` | 20 to 500 | integer | {tuned["params"]["min_data_in_leaf"]} |
| `feature_fraction` | 0.5 to 1.0 | linear | {tuned["params"]["feature_fraction"]:.6f} |
| `bagging_fraction` | 0.5 to 1.0 | linear | {tuned["params"]["bagging_fraction"]:.6f} |
| `lambda_l1` | 1e-8 to 10 | log | {tuned["params"]["lambda_l1"]:.3e} |
| `lambda_l2` | 1e-8 to 10 | log | {tuned["params"]["lambda_l2"]:.3e} |
| `objective` | fixed | | `{tuned["params"]["objective"]}` (MAE loss) |
| `bagging_freq` | fixed | | {tuned["params"]["bagging_freq"]} |
| `seed` | fixed | | {tuned["params"]["seed"]} |
| number of trees | at most 3,000 (`MAX_ROUNDS`) | early stopping | {tuned["best_iteration"]:,} |

{quote(ML_DIR / "02_tune.py", '''study = optuna.create_study(direction="minimize",
                            sampler=optuna.samplers.TPESampler(seed=SEED))
study.optimize(objective, n_trials=N_TRIALS, show_progress_bar=True)''')}

- **Trials:** {n_trials} (`N_TRIALS`). **Sampler:** Optuna's TPE sampler. **Seed:** {SEED} (`config.SEED`), for both the
  sampler and LightGBM.
- **Objective of the search:** validation MAE (`model.best_score["valid_0"]["l1"]`) of a model fitted on the
  training period. Best value {dkk(tuned["val_mae"])}.
- **Number of trees: early stopping, not a tuned parameter.** Every trial trains up to 3,000 trees and stops
  when the validation MAE has not improved for 100 trees (`EARLY_STOPPING_ROUNDS`). The best trial's
  `best_iteration` ({tuned["best_iteration"]:,}) is saved and then kept fixed in the daily refits of step 03, which
  use no early stopping.
- Tuning is done once. Step 03 reads the parameters and the tree count from `params_tuned.json` for every refit.

### D6 price statistics per period

`price` in `features.parquet` ({AREA} `SpotPriceDKK`), on the 24-hour days of each period.

{table(["period", "hours", "mean", "median", "std", "min", "max", "negative hours"], stat_rows)}

Standard deviation with divisor N - 1 (pandas default). Negative means strictly below zero.
""")


# ---------------------------------------------------------------- closing list

window_text = (f"{int(test_window.min()):,} to {int(test_window.max()):,} rows on the test days "
               f"({int(window.min()):,} on the first forecast day, {forecasts['date'].min():%Y-%m-%d})")
out.append(f"""## What differs from the thesis statements

| Thesis statement | Finding |
|---|---|
| Imbalance switch on 2025-03-04 at 12:00 | **Agrees**, with one precision: 12:00 is the *last hourly* hour. `RegulatingBalancePowerdata` is used up to and including the hour 12:00-13:00 Danish time, `ImbalancePrice` from 13:00. If the thesis says the 15-minute data start at 12:00, it should say 13:00 (the dataset starts at 12:15; its first three quarters are not used). The "hour 10" in `thesis_checks.md` was my misreading and should be disregarded. |
| Library of 636 daily vectors, 1 January 2023 to 30 September 2024 | **Agrees.** {library_matrix.shape[0]} vectors, {library["date"].min():%Y-%m-%d} to {library["date"].max():%Y-%m-%d}; the range has {len(calendar)} calendar days and the {len(library_missing)} clock-change days are not in it. |
| Validation CRPS 100.0 (chosen), 108.5 (July 2021), 102.1 (July 2023) | **Agrees** after rounding: {dkk(selection.loc["2023-01-01", "crps"])}, {dkk(selection.loc["2021-07-01", "crps"])}, {dkk(selection.loc["2023-07-01", "crps"])}. July 2022: {dkk(selection.loc["2022-07-01", "crps"])}. |
| Validation 80% coverage 83.4% (chosen) and 94.9% (July 2021) | **Agrees:** {r4(selection.loc["2023-01-01", "cov_80"])} and {r4(selection.loc["2021-07-01", "cov_80"])}. |
| Library bias: scenarios 33.5 below actual (chosen), 8.5 above (July 2021) | **Agrees:** {dkk(selection.loc["2023-01-01", "bias"])} and {dkk(selection.loc["2021-07-01", "bias"])}. These are validation numbers from libraries that end on 2023-12-31 ({int(selection.loc["2023-01-01", "library_days"])} days for the chosen start), not the 636-day test library. On the test period the bias is {dkk(b2[("original", "all")]["bias"])}. |
| Forecast inputs: prices of d-1, d-2, d-3, d-7; wind and solar forecasts for d-1 and d-7; realized consumption d-2 and d-7; weekday dummies | **Agrees, but the list is not complete.** The model also gets hour of day, month and a holiday dummy. Wind is two series (onshore and offshore). The prices are all 24 hours of each lag day ({len(price_features)} features); wind, solar and consumption are the same hour only. {len(FEATURES)} features in all. |
| Daily recalibration on a four-year window up to d-1; window grows from the 2021 data start | **Agrees.** Step 03: `window_start = max(data_start, day - pd.DateOffset(years=4))`, training rows with `date < day`. The window is shorter than four years until {first_full:%Y-%m-%d}, so it is still growing during the first three months of the test period. |
| Hyperparameters tuned once with validation MAE; training loss MAE | **Agrees.** One Optuna study, objective validation MAE, LightGBM objective `l1`. The number of trees comes from early stopping in that study and is then fixed. |
| A four-year training window holds about 35,000 hourly rows | **Agrees:** {window_text}. A full four-year window is 1,461 calendar days minus the 7 or 8 clock-change days in it, which gives 34,872 or 34,896 rows. |

Not in the list above, but worth knowing:

- **No crisis flag exists** in the feature set (D3). If the thesis mentions one, it is not in the code.
- **The naive forecast is the price 24 real hours earlier**, which differs from "the same hour yesterday" in the
  first hours of the day after a clock change (C1).
- **Validation and test scenario scores use different libraries** (B3): same method, 363 against 636 days.
- **`thesis_checks.md` is superseded on four points:** A1 (hour index: now confirmed), A6 (switch hour: 12:00 is
  right), C2 and C3 (naive forecast and DM test: now on all {n_days} days with the thesis's naive definition).
  Its C4 numbers stand unchanged.
""")

path = DIAG_DIR / "mac_checks.md"
path.write_text("\n".join(out), encoding="utf-8")
print(f"wrote {path} ({len(path.read_text(encoding='utf-8').splitlines())} lines)")
