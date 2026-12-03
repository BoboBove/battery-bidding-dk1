"""
Diagnostic 21: when is the consumption data published? (Part 1 of consumption_timing.md)

The forecast for delivery day d uses realized gross consumption of days d-2
and d-7 from the Energi Data Service dataset ProductionConsumptionSettlement.
This script collects what can be established about when that data becomes
available, and about the datasets that could replace it:

  1. the metadata of the datasets (the documentation Energi Data Service serves
     through its API), saved as it was at the time of the run
  2. the newest record each dataset holds right now, against the clock
  3. the DK1 history of the near-real-time dataset ElectricityProdex5MinRealtime
     and of ElectricityBalanceNonv for the period the features cover, turned
     into an hourly load and compared with the settlement consumption

Nothing in the project is changed. Everything is written to a temp folder
(TEMP_DIR below); 22_consumption_effect.py reads it from
there and writes the report. Every run appends one observation of the newest
records to observations.jsonl, so the script can be run several times.

Usage (from the folder that contains ml/):
  python ml/diagnostics/21_consumption_timing.py

Output: <temp>/elpris_consumption_timing/meta_<dataset>.json
        <temp>/elpris_consumption_timing/observations.jsonl
        <temp>/elpris_consumption_timing/realtime_5min_dk1.parquet, balance_nonv_dk1.parquet
        <temp>/elpris_consumption_timing/realtime_load_hourly.parquet
        <temp>/elpris_consumption_timing/part1_facts.json
"""

import json
import re
import tempfile
import time
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import pandas as pd
import requests

from diag_common import DIAG_DIR  # noqa: F401  (puts ml/ on the import path)
from config import AREA, DATA_DIR, FEATURES_PATH

TEMP_DIR = Path(tempfile.gettempdir()) / "elpris_consumption_timing"
TEMP_DIR.mkdir(exist_ok=True)

API = "https://api.energidataservice.dk"
DATASETS = ["ProductionConsumptionSettlement", "GenerationProdTypeExchange", "ConsumptionGridAreaHour",
            "ElectricityProdex5MinRealtime", "ElectricityBalanceNonv", "PowerSystemRightNow"]
# The real-time load is the sum of production and exchange (metadata comment of
# ElectricityProdex5MinRealtime). BornholmSE4 belongs to DK2 and is left out.
REALTIME_PARTS = ["ProductionLt100MW", "ProductionGe100MW", "OffshoreWindPower", "OnshoreWindPower", "SolarPower",
                  "ExchangeGreatBelt", "ExchangeGermany", "ExchangeNetherlands", "ExchangeGreatBritain",
                  "ExchangeNorway", "ExchangeSweden"]
HISTORY = ("2020-12-01", "2025-10-01")      # Danish time, end not included; covers every lag the features use


def get(path, params=None):
    """One GET against the API. A 429 says how long to wait; wait and try again."""
    for _ in range(8):
        r = requests.get(f"{API}/{path}", params=params, timeout=300)
        if r.status_code == 429:
            wait = int((re.search(r"(\d+) seconds", r.text) or [0, 60])[1]) + 5
            print(f"  rate limit on {path}, waiting {wait} s", flush=True)
            time.sleep(wait)
            continue
        r.raise_for_status()
        time.sleep(4)                        # stay well inside the rate limit
        return r.json()
    raise RuntimeError(f"rate limit never cleared for {path}")


def newest(dataset, time_column, extra_filter=None, columns=None):
    """The newest DK1 record of a dataset, or None if it has no rows."""
    params = {"limit": 1, "sort": f"{time_column} desc",
              "filter": json.dumps({"PriceArea": [AREA], **(extra_filter or {})})}
    if columns:
        params["columns"] = ",".join(columns)
    records = get(f"dataset/{dataset}", params)["records"]
    return records[0] if records else None


# ---------------------------------------------------------------- 1. the documentation

meta = {}
for name in DATASETS:
    meta[name] = get(f"meta/dataset/{name}")
    (TEMP_DIR / f"meta_{name}.json").write_text(json.dumps(meta[name], indent=1, ensure_ascii=False), encoding="utf-8")
    print(f"metadata {name}: update frequency {meta[name].get('updateFrequency')}")


# ---------------------------------------------------------------- 2. the newest records right now

observation = {
    "queried_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S"),
    "queried_dk": pd.Timestamp.now(tz="Europe/Copenhagen").strftime("%Y-%m-%dT%H:%M:%S"),
    "ProductionConsumptionSettlement": newest("ProductionConsumptionSettlement", "HourUTC",
                                              columns=["HourUTC", "HourDK", "GrossConsumptionMWh"]),
    "GenerationProdTypeExchange": newest("GenerationProdTypeExchange", "TimeUTC",
                                         columns=["TimeUTC", "TimeDK", "Version", "GrossCon"]),
    "GenerationProdTypeExchange, Preliminary": newest("GenerationProdTypeExchange", "TimeUTC",
                                                      {"Version": ["Preliminary"]},
                                                      ["TimeUTC", "TimeDK", "Version", "GrossCon"]),
    "ConsumptionGridAreaHour": newest("ConsumptionGridAreaHour", "TimeUTC", columns=["TimeUTC", "TimeDK", "GridArea"]),
    "ElectricityProdex5MinRealtime": newest("ElectricityProdex5MinRealtime", "Minutes5UTC",
                                            columns=["Minutes5UTC", "Minutes5DK", "ProductionGe100MW"]),
    "ElectricityBalanceNonv": newest("ElectricityBalanceNonv", "HourUTC", columns=["HourUTC", "HourDK", "TotalLoad"]),
}
# Every field name a record carries, to see whether any of them is a publication time
observation["settlement_fields"] = sorted(get("dataset/ProductionConsumptionSettlement",
                                              {"limit": 1, "filter": json.dumps({"PriceArea": [AREA]})})["records"][0])
with open(TEMP_DIR / "observations.jsonl", "a", encoding="utf-8") as f:
    f.write(json.dumps(observation) + "\n")
print(json.dumps(observation, indent=1))


# ---------------------------------------------------------------- 3. the real-time history, as an hourly load

path_5min = TEMP_DIR / "realtime_5min_dk1.parquet"
if not path_5min.exists():
    years = pd.date_range(HISTORY[0], HISTORY[1], freq="YS").strftime("%Y-%m-%d").tolist()
    edges = [HISTORY[0]] + years + [HISTORY[1]]
    frames = []
    for start, end in zip(edges[:-1], edges[1:]):
        data = get("dataset/ElectricityProdex5MinRealtime",
                   {"start": start, "end": end, "limit": 0, "sort": "Minutes5UTC asc",
                    "filter": json.dumps({"PriceArea": [AREA]})})
        frames.append(pd.DataFrame(data["records"]))
        print(f"  ElectricityProdex5MinRealtime {start} to {end}: {len(frames[-1]):,} rows", flush=True)
    raw = pd.concat(frames, ignore_index=True).drop_duplicates(["Minutes5UTC"])
    raw.to_parquet(path_5min, index=False)
raw = pd.read_parquet(path_5min)
raw["Minutes5UTC"] = pd.to_datetime(raw["Minutes5UTC"])
raw["Minutes5DK"] = pd.to_datetime(raw["Minutes5DK"])
# A 5-minute row with every part missing is no observation; a missing single part counts as 0
# (ExchangeGreatBritain is empty before the Viking Link opened)
raw["load"] = raw[REALTIME_PARTS].sum(axis=1, min_count=1)
raw["HourUTC"] = raw["Minutes5UTC"].dt.floor("h")
hourly = raw.groupby("HourUTC").agg(HourDK=("Minutes5DK", "min"), load_realtime=("load", "mean"),
                                    rows=("load", "count")).reset_index()
hourly["HourDK"] = hourly["HourDK"].dt.floor("h")

path_nonv = TEMP_DIR / "balance_nonv_dk1.parquet"
if not path_nonv.exists():
    data = get("dataset/ElectricityBalanceNonv",
               {"start": HISTORY[0], "end": HISTORY[1], "limit": 0, "sort": "HourUTC asc",
                "columns": "HourUTC,HourDK,PriceArea,TotalLoad", "filter": json.dumps({"PriceArea": [AREA]})})
    pd.DataFrame(data["records"]).to_parquet(path_nonv, index=False)
nonv = pd.read_parquet(path_nonv)
nonv["HourUTC"] = pd.to_datetime(nonv["HourUTC"])
# Quarter-hour rows since 2025-04-23 (metadata caution); the mean of an hour's rows is its MWh/h
nonv_hourly = (nonv.assign(HourUTC=nonv["HourUTC"].dt.floor("h")).groupby("HourUTC")
               .agg(load_nonv=("TotalLoad", "mean"), rows_nonv=("TotalLoad", "count")).reset_index())

settlement = pd.read_parquet(DATA_DIR / "production_consumption.parquet")
settlement = settlement[settlement["PriceArea"] == AREA][["HourUTC", "HourDK", "GrossConsumptionMWh"]]
features = pd.read_parquet(FEATURES_PATH, columns=["date", "split"])
first_needed = features.loc[features["split"] != "unused", "date"].min() - pd.Timedelta(days=21)

both = (settlement.merge(hourly.drop(columns="HourDK"), on="HourUTC", how="left")
        .merge(nonv_hourly, on="HourUTC", how="left"))
both = both[(both["HourDK"] >= first_needed) & (both["HourDK"] < HISTORY[1])]


def agreement(column):
    """How an hourly real-time load compares with the settlement consumption of the same hour."""
    ok = both[both[column].notna()]
    error = ok[column] - ok["GrossConsumptionMWh"]
    return {"hours": int(len(both)), "hours_missing": int(both[column].isna().sum()),
            "correlation": float(np.corrcoef(ok[column], ok["GrossConsumptionMWh"])[0, 1]),
            "mean_settlement": float(ok["GrossConsumptionMWh"].mean()), "mean_difference": float(error.mean()),
            "mean_abs_difference": float(error.abs().mean()),
            "mean_abs_pct_difference": float((error.abs() / ok["GrossConsumptionMWh"]).mean())}


facts = {
    "history_from": f"{first_needed:%Y-%m-%d}", "history_to": HISTORY[1],
    "agreement": {"ElectricityProdex5MinRealtime": agreement("load_realtime"),
                  "ElectricityBalanceNonv": agreement("load_nonv")},
    "realtime_first_row_dk": f"{raw['Minutes5DK'].min():%Y-%m-%d %H:%M}",
    "realtime_rows": int(len(raw)),
    "realtime_hours_with_fewer_than_12_rows": int((both["rows"].fillna(0) < 12).sum()),
    "nonv_first_row_utc": f"{nonv['HourUTC'].min():%Y-%m-%d %H:%M}",
    "nonv_last_row_utc": f"{nonv['HourUTC'].max():%Y-%m-%d %H:%M}",
    "nonv_missing_by_year": {str(y): int(n) for y, n in
                             both[both["load_nonv"].isna()].groupby(both["HourDK"].dt.year).size().items()},
    "realtime_missing_by_year": {str(y): int(n) for y, n in
                                 both[both["load_realtime"].isna()].groupby(both["HourDK"].dt.year).size().items()},
}
(TEMP_DIR / "part1_facts.json").write_text(json.dumps(facts, indent=1), encoding="utf-8")
print(json.dumps(facts, indent=1))

# The hourly real-time load in Danish time, for the refits of 22_consumption_effect.py
hourly[["HourUTC", "HourDK", "load_realtime", "rows"]].to_parquet(TEMP_DIR / "realtime_load_hourly.parquet", index=False)
print(f"wrote {TEMP_DIR}")
