"""
Diagnostic 22: how much do the consumption features matter, and the report
(Part 2 of consumption_timing.md, and the whole file).

For 60 test days (every 6th test day) the daily model of step 3 is refit with
the same code, hyperparameters and number of trees, once per feature set:

  a  current features: settlement consumption of d-2 and d-7
  b  the same two lags from the real-time load (ElectricityProdex5MinRealtime,
     hourly mean of production plus exchange), which was known at the deadline
  c  settlement consumption of d-16 and d-21, the lags the documented 9-15 day
     delay allows
  d  no consumption feature

The forecasts go to a temp folder and are reused on the next start, so the
script can be stopped and run again. Part 1 of the report is built from what
21_consumption_timing.py saved in the same temp folder; run that first.
Nothing in the project is changed, nothing is tuned and no MILP is solved.

Usage (from the folder that contains ml/):
  python ml/diagnostics/21_consumption_timing.py
  python ml/diagnostics/22_consumption_effect.py

Output: ml/output/diagnostics/consumption_timing.md
        <temp>/elpris_consumption_timing/refits/ (forecasts and gain importance)
"""

import json
import tempfile
import time
from pathlib import Path

import lightgbm as lgb
import numpy as np
import pandas as pd

from diag_common import DIAG_DIR, SEASONS, season_masks
# diag_common puts ml/ on the import path, so config is imported after it
from config import (AREA, CONSUMPTION_LAG_DAYS, DAILY_FORECASTS_PATH, DATA_DIR, FEATURES, FEATURES_PATH,
                    LIBRARY_CANDIDATES, OPT_DAYS_DIR, PARAMS_PATH, TARGET, TEST, TRAIN, TRAIN_WINDOW_YEARS)

TEMP_DIR = Path(tempfile.gettempdir()) / "elpris_consumption_timing"
REFIT_DIR = TEMP_DIR / "refits"
REFIT_DIR.mkdir(parents=True, exist_ok=True)

DAY_STEP, DAY_OFFSET = 6, 3      # test days 3, 9, 15, ...: 60 of the 363
IMPORTANCE_STEP = 6              # every 6th of those 60 days: 10 days
SAFE_LAGS = [16, 21]             # day d-16 is 15 days old on d-1, the longest documented delay; d-21 is the same weekday as d
CONSUMPTION = [f"consumption_d{k}" for k in CONSUMPTION_LAG_DAYS]


# ---------------------------------------------------------------- helpers

def table(header, rows):
    """A markdown table from a header and rows of already formatted cells."""
    lines = ["| " + " | ".join(header) + " |", "|" + "|".join("---" for _ in header) + "|"]
    lines += ["| " + " | ".join(str(c) for c in row) + " |" for row in rows]
    return "\n".join(lines)


def quote(text):
    """A documentation text as a markdown quote block."""
    return "\n".join("> " + line for line in text.strip().splitlines())


def same_hour(hourly, column, k, name):
    """
    The value at the same hour on day d-k as a long table (date, hour, name).
    The same construction as daily_matrix, shift_days and same_hour in 01_build_features.py.
    """
    matrix = (hourly.pivot_table(index="date", columns="hour", values=column, aggfunc="mean")
              .reindex(columns=range(24)))
    matrix.index = matrix.index + pd.Timedelta(days=k)
    return matrix.stack(future_stack=True).rename(name).reset_index().rename(columns={"level_1": "hour"})


# ---------------------------------------------------------------- data and the four feature sets

df = pd.read_parquet(FEATURES_PATH)
df["hour_of_day"] = df["HourDK"].dt.hour
tuned = json.loads(PARAMS_PATH.read_text())
saved = pd.read_parquet(DAILY_FORECASTS_PATH)

settlement = pd.read_parquet(DATA_DIR / "production_consumption.parquet")
settlement = settlement[settlement["PriceArea"] == AREA].copy()
realtime = pd.read_parquet(TEMP_DIR / "realtime_load_hourly.parquet")
for hourly in (settlement, realtime):
    hourly["date"] = hourly["HourDK"].dt.normalize()
    hourly["hour"] = hourly["HourDK"].dt.hour


def with_columns(new):
    """The feature table with extra columns merged on (date, hour of day)."""
    out = df
    for long_table in new:
        out = out.merge(long_table.rename(columns={"hour": "hour_of_day"}), on=["date", "hour_of_day"], how="left")
    return out


# The helper rebuilds the saved consumption features exactly, so the new columns are built the same way
rebuilt = with_columns([same_hour(settlement, "GrossConsumptionMWh", k, f"check_d{k}") for k in CONSUMPTION_LAG_DAYS])
for k in CONSUMPTION_LAG_DAYS:
    assert np.allclose(rebuilt[f"check_d{k}"], rebuilt[f"consumption_d{k}"], equal_nan=True)

realtime_names = [f"realtime_load_d{k}" for k in CONSUMPTION_LAG_DAYS]
safe_names = [f"consumption_d{k}" for k in SAFE_LAGS]
table_b = with_columns([same_hour(realtime, "load_realtime", k, n) for k, n in zip(CONSUMPTION_LAG_DAYS, realtime_names)])
table_c = with_columns([same_hour(settlement, "GrossConsumptionMWh", k, n) for k, n in zip(SAFE_LAGS, safe_names)])


def swap(new_names):
    """FEATURES with the two consumption features replaced in place, so the column order stays the same."""
    replace = dict(zip(CONSUMPTION, new_names))
    return [replace.get(f, f) for f in FEATURES]


VARIANTS = {
    "a": ("current: settlement consumption d-2 and d-7", df, FEATURES),
    "b": ("real-time load d-2 and d-7", table_b, swap(realtime_names)),
    "c": (f"settlement consumption d-{SAFE_LAGS[0]} and d-{SAFE_LAGS[1]}", table_c, swap(safe_names)),
    "d": ("no consumption feature", df, [f for f in FEATURES if f not in CONSUMPTION]),
}

test_days = sorted(df.loc[df["split"] == "test", "date"].unique())
sample = test_days[DAY_OFFSET::DAY_STEP]
importance_days = sample[::IMPORTANCE_STEP]
data_start = pd.Timestamp(TRAIN[0])


# ---------------------------------------------------------------- the refits (step 3, one day at a time)

def refit(data, features, day):
    """03_daily_forecasts.py for one day: fit on the window ending on d-1, forecast day d."""
    window_start = max(data_start, day - pd.DateOffset(years=TRAIN_WINDOW_YEARS))
    train = data[(data["date"] >= window_start) & (data["date"] < day)]
    model = lgb.train(tuned["params"], lgb.Dataset(train[features], train[TARGET]),
                      num_boost_round=tuned["best_iteration"])
    target = data[data["date"] == day]
    return model, target[["date", "hour", "price"]].assign(forecast=model.predict(target[features]))


seconds_path = REFIT_DIR / "refit_seconds.csv"
for key, (label, data, features) in VARIANTS.items():
    path = REFIT_DIR / f"forecasts_{key}.parquet"
    done = pd.read_parquet(path) if path.exists() else None
    for n, day in enumerate(sample, 1):
        if done is not None and (done["date"] == day).any():
            continue
        started = time.time()
        model, forecast = refit(data, features, day)
        with open(seconds_path, "a") as f:
            f.write(f"{key},{day:%Y-%m-%d},{time.time() - started:.2f}\n")
        if key == "a" and day in importance_days:
            gain = pd.Series(model.feature_importance("gain"), index=features)
            (gain / gain.sum()).rename("gain_share").to_csv(REFIT_DIR / f"importance_{day:%Y-%m-%d}.csv")
        done = forecast if done is None else pd.concat([done, forecast], ignore_index=True)
        done.to_parquet(path, index=False)
        print(f"  {key} ({label}): {n}/{len(sample)} days, {day:%Y-%m-%d}", flush=True)

forecasts = {key: pd.read_parquet(REFIT_DIR / f"forecasts_{key}.parquet").pivot(index="date", columns="hour", values="forecast")
             .loc[sample].to_numpy() for key in VARIANTS}
keep = df[df["date"].isin(sample)]
actual = keep.pivot(index="date", columns="hour_of_day", values="price").loc[sample].to_numpy()
naive = keep.pivot(index="date", columns="hour_of_day", values="naive").loc[sample].to_numpy()
saved_sample = saved[saved["date"].isin(sample)].pivot(index="date", columns="hour", values="forecast").loc[sample].to_numpy()
reproduces = float(np.abs(forecasts["a"] - saved_sample).max())
masks = season_masks(pd.DatetimeIndex(sample))
refit_seconds = pd.read_csv(seconds_path, names=["variant", "date", "seconds"])


# ---------------------------------------------------------------- Part 2 tables

def n1(x):
    return f"{x:,.1f}"


def n2(x):
    return f"{x:,.2f}"


importance = pd.concat({d: pd.read_csv(REFIT_DIR / f"importance_{d:%Y-%m-%d}.csv", index_col=0)["gain_share"]
                        for d in importance_days}, axis=1)
ranks = importance.rank(ascending=False)
order = importance.mean(axis=1).sort_values(ascending=False)
shown = list(order.index[:10]) + [f for f in CONSUMPTION if f not in order.index[:10]]
importance_rows = [[f"`{f}`", int(order.index.get_loc(f)) + 1, f"{importance.loc[f].mean():.2%}",
                    f"{importance.loc[f].min():.2%}", f"{importance.loc[f].max():.2%}",
                    f"{int(ranks.loc[f].min())} to {int(ranks.loc[f].max())}"] for f in shown]
price_share = importance[importance.index.str.startswith("price_")].sum().mean()

accuracy_rows, difference_rows = [], []
for season in SEASONS:
    m = masks[season]
    errors = {key: forecasts[key][m] - actual[m] for key in VARIANTS}
    accuracy_rows.append([season, int(m.sum()), "naive (price 24 hours earlier)", n1(np.abs(naive[m] - actual[m]).mean()),
                          n1(np.sqrt(((naive[m] - actual[m]) ** 2).mean())), "", ""])
    for key, (label, _, _) in VARIANTS.items():
        mae = np.abs(errors[key]).mean()
        daily_gap = np.abs(errors[key]).mean(axis=1) - np.abs(errors["a"]).mean(axis=1)   # per day, variant minus current
        accuracy_rows.append([season, int(m.sum()), f"{key}) {label}", n1(mae), n1(np.sqrt((errors[key] ** 2).mean())),
                              "" if key == "a" else f"{mae - np.abs(errors['a']).mean():+.1f}",
                              "" if key == "a" else f"{daily_gap.std(ddof=1) / np.sqrt(m.sum()):.1f}"])
    for key, (label, _, _) in VARIANTS.items():
        if key == "a":
            continue
        gap = np.abs(forecasts[key][m] - forecasts["a"][m])
        per_day = gap.mean(axis=1)
        difference_rows.append([season, f"{key}) {label}", n1(per_day.mean()), n1(per_day.max()),
                                f"{pd.Timestamp(np.array(sample)[m][per_day.argmax()]):%Y-%m-%d}", n1(gap.max())])

mae = {key: np.abs(forecasts[key] - actual).mean() for key in VARIANTS}
mae_full_year = float(np.abs(saved.loc[saved["split"] == "test", "forecast"] - saved.loc[saved["split"] == "test", "price"]).mean())


# ---------------------------------------------------------------- Part 2.3: what a rerun would take (nothing is run)

def day_hours(folder, pattern):
    """Hours of solver work recorded in the day files of a finished run (their day_seconds column)."""
    files = sorted(folder.glob(pattern))
    return len(files), sum(pd.read_parquet(f, columns=["day_seconds"])["day_seconds"].iloc[0] for f in files) / 3600


n_forecast_days = int(saved["date"].nunique())
assert saved["date"].min() == pd.Timestamp(min(LIBRARY_CANDIDATES))
seconds_a = refit_seconds.loc[refit_seconds["variant"] == "a", "seconds"]
rn_days, rn_hours = day_hours(OPT_DAYS_DIR, "*_rn.parquet")
cvar_days, cvar_hours = day_hours(OPT_DAYS_DIR, "*_cvar.parquet")
rec_days, rec_hours = day_hours(DIAG_DIR / "optimization_days_demeaned", "*_rn.parquet")
tight_days, tight_hours = day_hours(DIAG_DIR / "tight_gap_days", "*.parquet")
step3_hours = seconds_a.mean() * n_forecast_days / 3600

rerun_rows = [
    ["new fetch script", "download the replacement consumption series", "yes, new",
     "about 5 minutes (the real-time download in diagnostic 21 took about that; measured once)"],
    ["`01_build_features.py`", "new consumption columns, corrected availability rule", "yes", "under a minute (not measured)"],
    ["`02_tune.py`", "the hyperparameters and the number of trees were tuned with the current features", "your call",
     "not measured; 50 Optuna trials"],
    ["`03_daily_forecasts.py`", f"{n_forecast_days:,} daily refits", "yes",
     f"about {step3_hours:.1f} hours ({seconds_a.mean():.1f} s per refit here x {n_forecast_days:,} days)"],
    ["`04_evaluate_forecast.py`", "MAE, Diebold-Mariano, figure", "yes", "seconds (not measured)"],
    ["`04b_select_library_start.py`", "the library start may change", "yes", "seconds to a minute (not measured)"],
    ["`05_residual_library.py`, `06_scenarios.py`", "new residuals, new scenarios", "yes", "seconds (not measured)"],
    ["`07_evaluate_scenarios.py`", "coverage, CRPS, figures", "yes", "seconds to a minute (not measured)"],
    ["`08_imbalance_prices.py`", "does not use the forecast", "no", ""],
    ["`09_optimize_days.py`, risk-neutral", f"{rn_days} days", "yes", f"about {rn_hours:.1f} hours (`day_seconds` of the saved day files)"],
    ["`09_optimize_days.py`, CVaR", f"{cvar_days} days", "yes", f"about {cvar_hours:.1f} hours (`day_seconds` of the saved day files)"],
    ["`10_summarize.py`", "summary tables", "yes", "seconds (not measured)"],
    ["diagnostics 11, 12, 13, 14", "read the scenarios and day files", "yes", "minutes (not measured)"],
    ["diagnostic 15 (recentred run)", f"{rec_days} MILP days", "yes", f"about {rec_hours:.1f} hours (`day_seconds` of its day files)"],
    ["diagnostic 16", "summary of 15", "yes", "seconds (not measured)"],
    ["diagnostic 17 (tight gap)", f"{tight_days} MILP days", "yes", f"about {tight_hours:.1f} hours (`day_seconds` of its day files)"],
    ["diagnostics 18, 19, 20", "thesis checks and figures; every number in the thesis changes", "yes", "minutes (not measured)"],
]
solver_hours = rn_hours + cvar_hours + rec_hours + tight_hours


# ---------------------------------------------------------------- Part 1 from the files of diagnostic 21

meta = {p.stem.removeprefix("meta_"): json.loads(p.read_text(encoding="utf-8")) for p in TEMP_DIR.glob("meta_*.json")}
facts = json.loads((TEMP_DIR / "part1_facts.json").read_text(encoding="utf-8"))
observations = [json.loads(line) for line in (TEMP_DIR / "observations.jsonl").read_text(encoding="utf-8").splitlines()]
settlement_meta = meta["ProductionConsumptionSettlement"]
gross_column = next(c for c in settlement_meta["columns"] if c["dbColumn"] == "GrossConsumptionMWh")


def days_behind(observation, name, time_field):
    """Whole days between the Danish calendar day of the query and the newest complete day a dataset holds."""
    record = observation[name]
    newest = pd.Timestamp(record[time_field])
    complete = newest.normalize() if newest.hour == 23 else newest.normalize() - pd.Timedelta(days=1)
    return f"{newest:%Y-%m-%d %H:%M}", f"{complete:%Y-%m-%d}", (pd.Timestamp(observation["queried_dk"]).normalize() - complete).days


observation_rows = []
for o in observations:
    for name, field in [("ProductionConsumptionSettlement", "HourDK"), ("GenerationProdTypeExchange, Preliminary", "TimeDK"),
                        ("ConsumptionGridAreaHour", "TimeDK"), ("GenerationProdTypeExchange", "TimeDK"),
                        ("ElectricityProdex5MinRealtime", "Minutes5DK"), ("ElectricityBalanceNonv", "HourDK")]:
        newest, complete, behind = days_behind(o, name, field)
        observation_rows.append([o["queried_dk"].replace("T", " "), f"`{name}`", newest, complete, behind])
last = observations[-1]
realtime_minutes = (pd.Timestamp(last["queried_utc"]) - pd.Timestamp(last["ElectricityProdex5MinRealtime"]["Minutes5UTC"])).total_seconds() / 60
grid_behind = [days_behind(o, "ConsumptionGridAreaHour", "TimeDK")[2] for o in observations]
timestamp_fields = [f for f in last["settlement_fields"] if f not in ("HourUTC", "HourDK") and any(
    w in f.lower() for w in ("time", "date", "updated", "publish", "version"))]


def agreement_row(name, label):
    a = facts["agreement"][name]
    return [label, f"{a['hours']:,}", f"{a['hours_missing']:,}", f"{a['correlation']:.4f}", n1(a["mean_settlement"]),
            f"{a['mean_difference']:+.1f}", n1(a["mean_abs_difference"]), f"{a['mean_abs_pct_difference']:.2%}"]


def per_year(counts):
    return ", ".join(f"{n} in {year}" for year, n in counts.items()) or "none"


live_lag = " to ".join(f"d-{b + 1}" for b in sorted(set(grid_behind)))


def api(name):
    return f"https://api.energidataservice.dk/meta/dataset/{name}"


candidate_rows = [
    ["`ElectricityProdex5MinRealtime`", "sum of `ProductionLt100MW`, `ProductionGe100MW`, `OffshoreWindPower`, "
     "`OnshoreWindPower`, `SolarPower` and the six `Exchange...` columns (MW)", meta["ElectricityProdex5MinRealtime"]["resolution"],
     f"`dataFrom` {meta['ElectricityProdex5MinRealtime']['dataFrom'][:10]}; DK1 rows from {facts['realtime_first_row_dk']} downloaded",
     f"minutes: newest record {realtime_minutes:.0f} minutes old when queried", "yes: d-2, and d-1 up to the morning"],
    ["`ElectricityBalanceNonv`", "`TotalLoad` (MWh/h)", "1 hour; 15 minutes since 2025-04-23",
     f"`dataFrom` {meta['ElectricityBalanceNonv']['dataFrom'][:10]}; discontinued, newest row {last['ElectricityBalanceNonv']['HourDK'].replace('T', ' ')[:16]}",
     "not stated in the metadata and no longer measurable", "unclear"],
    ["`GenerationProdTypeExchange`", "`GrossCon`", meta["GenerationProdTypeExchange"]["resolution"],
     f"`dataFrom` {meta['GenerationProdTypeExchange']['dataFrom'][:10]}, but `published` {meta['GenerationProdTypeExchange']['published'][:10]}",
     "\"Initial\" version shortly after the hour", "no: published after the test period, and its history holds settlement values"],
    ["`PowerSystemRightNow`", "production and exchange columns, DK1 and DK2 together for production", meta["PowerSystemRightNow"]["resolution"],
     f"`dataFrom` {meta['PowerSystemRightNow']['dataFrom'][:10]}", "minutes", "no: production is not split by price area"],
    ["`ProductionConsumptionSettlement`, older lag", "`GrossConsumptionMWh`", "1 hour", "2005",
     "9-15 days (documented)", f"d-{SAFE_LAGS[0]} and older under the documented worst case"],
    ["`ConsumptionGridAreaHour`", "`ConsumptionkWh` per grid area", "1 hour", f"`dataFrom` {meta['ConsumptionGridAreaHour']['dataFrom'][:10]}",
     "9-15 days (documented)", "no better than the settlement dataset"],
]


# ---------------------------------------------------------------- the report

text = f"""# Consumption timing

Is realized consumption of day d-2 known when the bids for day d close at 12:00 on day d-1?

Written by `ml/diagnostics/21_consumption_timing.py` (Part 1: documentation, API queries, real-time history) and
`ml/diagnostics/22_consumption_effect.py` (Part 2: refits, and this file). No existing script, data file or
output was changed. No MILP was solved and nothing was tuned. Downloads and refits are in the temp folder
`{TEMP_DIR}`. Prices and errors are DKK/MWh.

**What the pipeline does now.** `config.py`: `CONSUMPTION_LAG_DAYS = {CONSUMPTION_LAG_DAYS}`.
`01_build_features.py` takes `GrossConsumptionMWh` of `data/production_consumption.parquet`
(`ProductionConsumptionSettlement`, fetched by `data/Data Fetching.py`) at the same hour on days d-2 and d-7.
Its availability check, `hours_before_delivery`, assumes "realized consumption of day d-k is known when that day
ends" and therefore passes d-2. That assumption is what this report tests.

## Part 1: when is the data published?

### 1.1 What Energi Data Service says

**The dataset's own metadata today** ({api("ProductionConsumptionSettlement")}, field `comment`, read
{observations[0]["queried_dk"][:10]}; `updateFrequency` is `{settlement_meta["updateFrequency"]}`,
`lastMetadataUpdate` {settlement_meta["lastMetadataUpdate"][:10]}). The first two paragraphs and the last one:

{quote(settlement_meta["comment"].split("Data from 2005")[0])}

{quote("**API Request Frequency**" + settlement_meta["comment"].split("**API Request Frequency**")[1])}

So the documentation says: a day appears 9 to 15 days later, and the values are revised afterwards (99% correct
after 15 days, last regular update after 3 months, corrections possible for up to 2 years). The two sentences on
revisions disagree on the horizon ("up to 2 years" and "up to 6 months"); both are quoted as they stand.

**The same metadata, field `caution`**, on the present state of the dataset:

{quote(settlement_meta["caution"])}

**Energinet's data catalogues from the period the thesis data covers.** These were read by hand from the PDFs on
{observations[0]["queried_dk"][:10]}; the scripts do not download them.

- Datakatalog, PDF created 2022-02-07, https://energinet.dk/media/gz0lvxq3/datakatalog-220207.pdf, page 10, on
  `productionconsumptionsettlement`: "Data baseret på datahub udsendes første gang efter 8 dage. Som regel kun
  små senere opdateringer" (data based on DataHub is released for the first time after 8 days; usually only
  small later updates). Page 8, on all DataHub settlement data: "Tidligst tilgængelige efter 8 dage, og opdateres
  gradvist. Ca 99 % korrect efter 1 mdr, i EDS opdateres normalt sidste gang efter 3 mdr." (available after 8
  days at the earliest, and updated gradually; about 99% correct after 1 month, in EDS normally updated for the
  last time after 3 months).
- Data catalog EN, PDF created 2023-05-09, https://www.energidataservice.dk/Data_catalog_EN.pdf, page 6, on the
  same dataset: "Data based on datahub is transmitted for the first time after 8 days. Usually only small later
  updates." and "Rarely used on websites due to slow updating, but should always be used for statistics."

**Not established:** the wording of the dataset page during the test year itself (2024-10 to 2025-09). The
Wayback Machine has a copy of the page from 2025-01-24, but the page is built by JavaScript and the copy holds no
dataset text, and it has no copy of the metadata endpoint. The 2022 and 2023 catalogues and today's metadata
bracket the test year and say the same thing (8 days at the earliest then, 9-15 days now).

### 1.2 What the API shows

**No publication time per record.** A `ProductionConsumptionSettlement` record has these fields and no others:
{", ".join(f"`{f}`" for f in last["settlement_fields"])}. {"None of them is a publication or update time" if not timestamp_fields else "Possible time fields: " + ", ".join(timestamp_fields)},
so the lag of a past day cannot be read from the data. `GenerationProdTypeExchange` has a `Version` field
(Initial, Preliminary, Final) but no time of publication either.

**The newest records, against the clock.** One row per dataset and query (`observations.jsonl` in the temp
folder; one line is added every time script 21 runs). "Days behind" counts from the Danish calendar day of the
query back to the newest complete day in the dataset, so 2 would mean that the day before yesterday is there.

{table(["queried (Danish time)", "dataset", "newest DK1 record (Danish time)", "newest complete day", "days behind"],
       observation_rows)}

- `ProductionConsumptionSettlement` is not a clean measurement today: its `caution` says it is "not updated
  from 17 September until the implementation date" and it has in fact not moved past
  {last["ProductionConsumptionSettlement"]["HourDK"].replace("T", " ")[:16]}. What it does show: when the updates
  stopped (17 September according to the caution), the newest data was from 8 September, so the dataset was
  about 9 days behind then. The exact time of the last update is not known.
- `GenerationProdTypeExchange` shows the same edge from the other side: its newest "Preliminary" record (the
  settlement-based version, "8-10 days delay" in its metadata, {api("GenerationProdTypeExchange")}) is
  {last["GenerationProdTypeExchange, Preliminary"]["TimeDK"].replace("T", " ")[:16]}; everything newer is "Initial"
  (real-time).
- `ConsumptionGridAreaHour` is the live measurement. It is the other hourly consumption dataset from DataHub, its
  description states the same delay ("Data is updated with a 9-15 day delay."), and its `caution` says it "is now
  updating again" since 28 September. It was {" and ".join(str(b) for b in sorted(set(grid_behind)))} days behind
  when queried.
- `ElectricityProdex5MinRealtime` was {realtime_minutes:.0f} minutes behind.

### 1.3 Conclusion

**Consumption of day d-2 at 12:00 on day d-1: no.** At the deadline, day d-2 ended 12 hours ago. The dataset's
metadata gives a delay of 9-15 days, the 2022 and 2023 catalogues give 8 days at the earliest, the dataset stood
about 9 days behind when its updates were paused, and the comparable DataHub dataset is
{" to ".join(str(b) for b in sorted(set(grid_behind)))} days behind today. No source points to a delay shorter
than 8 days at any time.

**Consumption of day d-7 at 12:00 on day d-1: no.** Day d-7 ended 5.5 days before the deadline, which is still
inside the 8 days. Both consumption features use values that were not published when the bid had to be made.

Two further points follow from the documentation:

- The values in `data/production_consumption.parquet` are the revised ones (fetched after the test period), not
  the first release. Even at a lag that was published in time, the value available then could differ a little
  from the one in the file ("99% correct after 15 days").
- `hours_before_delivery` in `01_build_features.py` passes any consumption lag of 2 days or more, so its check
  does not catch this.

### 1.4 What was available in time

{table(["dataset", "column", "resolution", "history", "publication lag", "in time for d-2?"], candidate_rows)}

Sources: `dataFrom`, `published`, `resolution`, `comment` and `caution` of each dataset's metadata
(`https://api.energidataservice.dk/meta/dataset/<name>`, saved as `meta_<name>.json` in the temp folder), and
the newest-record queries above.

**Settlement data at an older lag.** With "9-15 days", day d-k was published by noon on d-1 if k - 1 days are
enough. The documented worst case (15 days) gives d-{SAFE_LAGS[0]}; the documented best case (9 days, with the
daily update "after 8:30 CET") gives d-10; today's live measurement gives {live_lag}. Which lag held on a typical day of 2021-2025 cannot be
established from the API, so d-{SAFE_LAGS[0]} is the only lag the documentation supports for every day. Part 2
uses d-{SAFE_LAGS[0]} and d-{SAFE_LAGS[1]} (d-{SAFE_LAGS[1]} is the same weekday as d).

**`ElectricityProdex5MinRealtime` is the candidate that works.** Its metadata: "The electricity production and
exchange in MW in 5 minutes intervals and updated every 5 minutes." and "The total load, including loses, is
calculated as the sum of production from power plants, solar and wind power plus the exchange to Germany,
Sweden, Norway, and The Netherlands." It was published on {meta["ElectricityProdex5MinRealtime"]["published"][:10]},
before the first training day, and its history is the real-time data itself ("Errors will occur, and will
generally not be corrected"). Script 21 downloaded DK1 from {facts["realtime_first_row_dk"][:10]} to 2025-09-30
({facts["realtime_rows"]:,} rows), took the hourly mean of the sum of the production and exchange columns, and
compared it with `GrossConsumptionMWh` of the same hour from {facts["history_from"]} on (the first day any
variant in Part 2 uses):

{table(["hourly load from", "hours", "hours missing", "correlation with settlement", "mean settlement (MWh)",
        "mean difference", "mean absolute difference", "mean absolute % difference"],
       [agreement_row("ElectricityProdex5MinRealtime", "`ElectricityProdex5MinRealtime`"),
        agreement_row("ElectricityBalanceNonv", "`ElectricityBalanceNonv`")])}

- Hours missing per year, `ElectricityProdex5MinRealtime`: {per_year(facts["realtime_missing_by_year"])};
  `ElectricityBalanceNonv`: {per_year(facts["nonv_missing_by_year"])}. A missing value stays missing in the
  feature, as for the wind and solar forecasts in `01_build_features.py`.
- The metadata does not state the sign of the exchange columns for this dataset. Imports are taken as positive,
  as `ElectricityBalanceNonv` states for its own columns; the correlation above is the check that this is right.
- The real-time load is lower than the settlement consumption on average. The settlement column description
  gives one reason: `GrossConsumptionMWh` "Includes \\"Commercial power self-consumption\\"", and it includes
  solar and local self-consumption, which a grid measurement does not see.
- `ElectricityBalanceNonv` has an hourly `TotalLoad` and existed during the test year, but it is discontinued
  (2026-01-06), changed to 15-minute rows on 2025-04-23 with gaps around the change (its `caution`), and its
  publication lag is not documented. It is listed for completeness and not used in Part 2.

## Part 2: how much does it matter?

Part 1 says no for both lags, so Part 2 was run. The brief's variant b ("replace d-2, keep d-7") no longer fits,
because d-7 has the same problem. Three alternatives are compared with the current features instead. In each,
both consumption features are replaced or removed, at the same position in the feature list:

- **a)** current: settlement consumption of d-2 and d-7 (not available in time)
- **b)** real-time load of d-2 and d-7 from `ElectricityProdex5MinRealtime` (available in time)
- **c)** settlement consumption of d-{SAFE_LAGS[0]} and d-{SAFE_LAGS[1]} (available in time under the documented worst case)
- **d)** no consumption feature

Every fit is `03_daily_forecasts.py` for one day: the window of the last {TRAIN_WINDOW_YEARS} years ending on
d-1, the parameters and the {tuned["best_iteration"]:,} trees of `ml/output/params_tuned.json`, no early stopping.
The hyperparameters were tuned with the current features and were not tuned again. Variant a reproduces the
saved forecasts in `ml/output/daily_forecasts.parquet` on all {len(sample)} days (largest difference
{reproduces:.1e}).

### 2.1 Importance of the consumption features

Gain importance (`feature_importance("gain")`, as a share of the model's total gain) in the current model,
variant a, for {len(importance_days)} test days: {", ".join(f"{d:%Y-%m-%d}" for d in importance_days)}. The table
has the 10 features with the highest mean share{"" if all(f in order.index[:10] for f in CONSUMPTION) else " and the consumption features"}.
There are {len(FEATURES)} features; the {int(importance.index.str.startswith("price_").sum())} price features together hold
{price_share:.1%} of the gain on average.

{table(["feature", "rank by mean share", "mean share of gain", "lowest", "highest", f"rank over the {len(importance_days)} days"],
       importance_rows)}

### 2.2 Effect on accuracy

{len(sample)} test days: every {DAY_STEP}th test day starting with the {DAY_OFFSET + 1}th ({sample[0]:%Y-%m-%d},
{sample[1]:%Y-%m-%d}, ..., {sample[-1]:%Y-%m-%d}); {int(masks["Nov-Feb"].sum())} in Nov-Feb and
{int(masks["Mar-Oct"].sum())} in Mar-Oct. All 24 hours of each day, equal weight. For scale: the MAE of the saved
forecast over all 363 test days is {n1(mae_full_year)}.

{table(["season", "days", "forecast", "MAE", "RMSE", "MAE minus current", "standard error of that difference"],
       accuracy_rows)}

The standard error is that of the mean over days of the daily MAE difference (standard deviation over days /
sqrt(days)). A difference smaller than about twice its standard error cannot be told from zero on this sample.

How far each alternative forecast is from the current one. Per day the absolute difference is averaged over the
24 hours; the table gives the mean and the maximum of that over the days, and the largest single hour.

{table(["season", "forecast", "mean absolute difference per day", "largest day", "date of the largest day",
        "largest single hour"], difference_rows)}

### 2.3 What a full fix would take

Nothing below was run. Times marked "not measured" are my estimate from what the step does. The refit time is
the mean of the {len(seconds_a)} variant-a refits of this script on this PC. The solver hours are the sum of
`day_seconds` in the saved day files; they are what those runs took on the machine that made them, and the MILPs
that stop at the 300 s limit take the same time again on any machine.

{table(["step", "why", "rerun?", "time"], rerun_rows)}

- Forecasts and scenarios (steps 01 to 07): about {step3_hours:.1f} hours, nearly all of it step 03.
- Optimization (step 09): about {rn_hours + cvar_hours:.0f} hours of solver time, of which the CVaR part is
  {cvar_hours:.0f}. With diagnostics 15 and 17: about {solver_hours:.0f} hours. In 10-hour night sessions that
  is {int(np.ceil(solver_hours / 10))} nights.
- Every number, table and figure in the results chapter would change, so the text has to be gone through again.

## Summary

PLACEHOLDER_SUMMARY
"""

gap = {key: mae[key] - mae["a"] for key in "bcd"}
errors_all = {key: np.abs(forecasts[key] - actual).mean(axis=1) for key in VARIANTS}
se = {key: (errors_all[key] - errors_all["a"]).std(ddof=1) / np.sqrt(len(sample)) for key in "bcd"}
moved = {key: np.abs(forecasts[key] - forecasts["a"]).mean() for key in "bcd"}
largest = max("bcd", key=lambda key: abs(gap[key]))
summary = f"""**Part 1.3 in one sentence.** No: `ProductionConsumptionSettlement` is published 8 days after the delivery day at
the earliest (9-15 days according to its metadata today), so neither the d-2 nor the d-7 consumption value was
available at 12:00 on day d-1, and the claim that every input is known before the bids close does not hold for
these two features.

**Size of the effect on forecast MAE.** Small, and not distinguishable from zero on the {len(sample)} days.
Current features: MAE {n1(mae["a"])}. With the real-time load, which was available in time: {n1(mae["b"])}
({gap["b"]:+.1f}, standard error {se["b"]:.1f}). With settlement data at d-{SAFE_LAGS[0]} and d-{SAFE_LAGS[1]}:
{n1(mae["c"])} ({gap["c"]:+.1f}, standard error {se["c"]:.1f}). With no consumption feature at all:
{n1(mae["d"])} ({gap["d"]:+.1f}, standard error {se["d"]:.1f}). The largest change is
{abs(gap[largest]) / mae["a"]:.1%} of the MAE. The two features hold
{importance.loc[CONSUMPTION].sum().mean():.1%} of the model's gain. The individual forecasts do move: the hourly
forecast changes by {n1(moved["b"])} on average with the real-time load ({n1(moved["d"])} with no consumption
feature), so single days in the optimization would come out differently even though the accuracy is the same.
What that does to the profit comparison was not tested, because it needs the MILPs.

**Recommendation: leave the results as they are and correct the claim in the thesis.** The reasons:

- The look-ahead is real, but it buys no accuracy. Replacing the two features with data that was available in
  time gives the same MAE within the noise, in both seasons, and even removing them costs at most
  {abs(gap["d"]) / mae["a"]:.1%}.
- A rerun costs about {step3_hours:.0f} hours of refits and about {solver_hours:.0f} solver hours
  ({int(np.ceil(solver_hours / 10))} nights), and replaces every number, table and figure in the results chapter,
  for a forecast that is as accurate as the current one.
- The comparison between the strategies uses the same forecast and the same scenarios for all of them, so a
  forecast of the same accuracy is not expected to change which strategy comes out ahead. This last point is an
  argument, not a result.

What the thesis should then say: that the consumption features are settlement values from
`ProductionConsumptionSettlement`, which are published 9-15 days after the delivery day and so were not known at
the deadline; that a near-real-time measurement of the same quantity (`ElectricityProdex5MinRealtime`) was; and
that refitting on {len(sample)} test days with that measurement, or without any consumption feature, changes the
MAE by {gap["b"]:+.1f} and {gap["d"]:+.1f} DKK/MWh (this file, section 2.2). The sentence that every input is
known before the bids close has to be changed either way.

If a clean pipeline matters more than the time, the rerun to choose is variant b (real-time load at d-2 and
d-7): it keeps the model as it is and only changes the source of two columns. A cheaper middle way is to rerun
only steps 01 to 07 with variant b into a separate folder (about {step3_hours:.0f} hours), which gives the
forecast accuracy for all 363 days without touching the optimization.

Not established in this report: the publication lag on each single day of 2021-2025 (the API has no publication
time), the wording of the dataset page during the test year, and the effect on realized profits."""

text = text.replace("PLACEHOLDER_SUMMARY", summary)

(TEMP_DIR / "report_numbers.json").write_text(json.dumps({"mae": mae, "mae_full_year": mae_full_year}, indent=1))
path = DIAG_DIR / "consumption_timing.md"
path.write_text(text, encoding="utf-8")
print(f"wrote {path}")
