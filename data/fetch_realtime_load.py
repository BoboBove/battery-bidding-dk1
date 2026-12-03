"""
Fetch the real-time DK1 load from Energi Data Service (dataset
ElectricityProdex5MinRealtime) and aggregate it to hourly values.

The settlement consumption in production_consumption.parquet is published 9-15
days after delivery, so it is not known when the bids close (see
ml/output/diagnostics/consumption_timing.md). This dataset is published within
minutes. It has no load column; the dataset's own description defines the load:

    "The total load, including loses, is calculated as the sum of production
    from power plants, solar and wind power plus the exchange to Germany,
    Sweden, Norway, and The Netherlands."

So load = the five production columns + the six exchange columns of DK1 (import
is positive in all of them). BornholmSE4 belongs to DK2 and is left out.

The fetch starts in December 2020, as for the wind and solar forecasts, so the
value from 7 days earlier exists for the first days of 2021.

Hourly aggregation (the other series come as one row per hour with HourUTC and
HourDK, so the result has the same two columns):
  - a 5-minute row is assigned to the UTC hour it starts in
  - the hourly value is the mean of the 5-minute loads of that hour, in MW,
    which is the energy of the hour in MWh
  - an hour needs at least MIN_ROWS of its 12 five-minute values; with fewer
    the hour is missing and stays missing (LightGBM handles missing values)
  - an hourly load of zero or less is set to missing (one hour, see aggregate)
  - HourDK is the Danish local time of the same hour, as Energinet gives it in
    Minutes5DK. 01_build_features.py then turns HourDK into delivery day and
    hour exactly as it does for the other series.

Usage (from the project folder): python data/fetch_realtime_load.py
       python data/fetch_realtime_load.py --aggregate-only    # no download, rebuild the hourly file
Output: data/realtime_load_5min.parquet    the rows as downloaded, untouched
        data/realtime_load_hourly.parquet  HourUTC, HourDK, PriceArea, LoadRealtimeMW, Rows5Min
        data/realtime_load_meta.json       the dataset metadata as served on the day of the download
"""

import argparse
import json
import time
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd
import requests

DATA_DIR = Path(__file__).resolve().parent
RAW = DATA_DIR / "realtime_load_5min.parquet"
HOURLY = DATA_DIR / "realtime_load_hourly.parquet"
META = DATA_DIR / "realtime_load_meta.json"

API = "https://api.energidataservice.dk"
DATASET = "ElectricityProdex5MinRealtime"
AREA = "DK1"
# One request per year keeps each response small. The end of a period is not included.
PERIODS = [("2020-12-01", "2021-01-01"), ("2021-01-01", "2022-01-01"), ("2022-01-01", "2023-01-01"),
           ("2023-01-01", "2024-01-01"), ("2024-01-01", "2025-01-01"), ("2025-01-01", "2025-10-01")]

PRODUCTION = ["ProductionLt100MW", "ProductionGe100MW", "OffshoreWindPower", "OnshoreWindPower", "SolarPower"]
EXCHANGE = ["ExchangeGreatBelt", "ExchangeGermany", "ExchangeNetherlands", "ExchangeGreatBritain",
            "ExchangeNorway", "ExchangeSweden"]
PARTS = PRODUCTION + EXCHANGE
# An hour is used if at least half of its twelve 5-minute values exist.
MIN_ROWS = 6


def get(path, params=None):
    """One GET against the API. On 429 (rate limit) wait as long as the server asks and try again."""
    for _ in range(8):
        r = requests.get(f"{API}/{path}", params=params, timeout=300)
        if r.status_code == 429:
            wait = int(r.headers.get("Retry-After", 60)) + 5
            print(f"  rate limited, waiting {wait} s", flush=True)
            time.sleep(wait)
            continue
        r.raise_for_status()
        time.sleep(4)   # stay well inside the rate limit
        return r.json()
    raise RuntimeError(f"rate limit never cleared for {path}")


def download():
    meta = get(f"meta/dataset/{DATASET}")
    meta["fetched_utc"] = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S")
    META.write_text(json.dumps(meta, indent=1, ensure_ascii=False), encoding="utf-8")
    frames = []
    for start, end in PERIODS:
        data = get(f"dataset/{DATASET}", {"start": start, "end": end, "limit": 0, "sort": "Minutes5UTC asc",
                                          "filter": json.dumps({"PriceArea": [AREA]})})
        frames.append(pd.DataFrame(data["records"]))
        print(f"{start} to {end}: {len(frames[-1]):,} rows", flush=True)
    raw = pd.concat(frames, ignore_index=True)
    raw["Minutes5UTC"] = pd.to_datetime(raw["Minutes5UTC"])
    raw["Minutes5DK"] = pd.to_datetime(raw["Minutes5DK"])
    assert raw["Minutes5UTC"].is_unique, "a 5-minute interval was returned twice"
    raw.to_parquet(RAW, index=False)
    print(f"Saved {RAW}: {len(raw):,} rows, {raw['Minutes5DK'].min()} to {raw['Minutes5DK'].max()} Danish time")


def aggregate():
    raw = pd.read_parquet(RAW)
    # A row counts as an observation if at least one part is there. A single
    # missing part counts as 0 MW: ExchangeGreatBritain is empty until the
    # Viking Link opened, and the other parts are complete (printed below).
    raw["load"] = raw[PARTS].sum(axis=1, min_count=1)
    raw["HourUTC"] = raw["Minutes5UTC"].dt.floor("h")
    raw["HourDK"] = raw["Minutes5DK"].dt.floor("h")
    # One UTC hour is one Danish hour, so HourDK is the same within a group
    assert raw.groupby("HourUTC")["HourDK"].nunique().eq(1).all()
    hourly = (raw.groupby("HourUTC")
              .agg(HourDK=("HourDK", "first"), LoadRealtimeMW=("load", "mean"), Rows5Min=("load", "count"))
              .reset_index())
    # Every hour of the period gets a row, so a gap in the download is a missing value and not a missing row
    all_hours = pd.DataFrame({"HourUTC": pd.date_range(hourly["HourUTC"].min(), hourly["HourUTC"].max(), freq="h")})
    hourly = all_hours.merge(hourly, on="HourUTC", how="left")
    local = hourly["HourUTC"].dt.tz_localize("UTC").dt.tz_convert("Europe/Copenhagen").dt.tz_localize(None)
    assert (hourly["HourDK"].isna() | (hourly["HourDK"] == local)).all(), "Minutes5DK is not Danish local time"
    hourly["HourDK"] = local
    hourly["Rows5Min"] = hourly["Rows5Min"].fillna(0).astype(int)
    hourly.loc[hourly["Rows5Min"] < MIN_ROWS, "LoadRealtimeMW"] = float("nan")
    # A load of zero or less is not a measurement of consumption. The dataset
    # says of itself that "errors will occur, and will generally not be
    # corrected", so such an hour is set to missing. The rule needs no
    # hindsight: the value is impossible the moment it is published.
    impossible = hourly["LoadRealtimeMW"] <= 0
    print("\nHours with a load of zero or less, set to missing:")
    print(hourly.loc[impossible, ["HourDK", "LoadRealtimeMW"]].to_string(index=False) if impossible.any() else "  none")
    hourly.loc[impossible, "LoadRealtimeMW"] = float("nan")
    hourly.insert(2, "PriceArea", AREA)
    hourly.to_parquet(HOURLY, index=False)

    print(f"\n5-minute rows: {len(raw):,}; missing values per part:")
    print(raw[PARTS].isna().sum().to_string())
    print(f"5-minute rows with every part missing: {int(raw['load'].isna().sum())}")
    counts = hourly["Rows5Min"].value_counts().sort_index()
    print("\nHours by number of 5-minute values:")
    print(counts.to_string())
    missing = hourly[hourly["LoadRealtimeMW"].isna()]
    print(f"\nHours: {len(hourly):,}; missing (fewer than {MIN_ROWS} values): {len(missing)}")
    if len(missing):
        print(missing.groupby(missing["HourDK"].dt.year).size().rename("missing hours per year").to_string())
    print(f"Saved {HOURLY}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Fetch the real-time DK1 load and aggregate it to hourly values.")
    parser.add_argument("--aggregate-only", action="store_true", help="skip the download")
    args = parser.parse_args()
    if not args.aggregate_only:
        download()
    aggregate()
