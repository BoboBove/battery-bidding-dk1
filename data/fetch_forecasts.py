"""
Fetch Energinet's day-ahead forecasts of wind and solar power for DK1 from
Energi Data Service (dataset Forecasts_Hour).

Only the column ForecastDayAhead is kept. It is published at 18:00 Danish time
on the day before delivery (dataset metadata:
https://api.energidataservice.dk/meta/dataset/Forecasts_Hour). The fetch
starts in December 2020, so the forecast from 7 days earlier is available for
the first days of 2021.

Usage (from the project folder): python3 data/fetch_forecasts.py
Output: data/wind_solar_forecasts.parquet
"""

import time
from pathlib import Path

import pandas as pd
import requests

OUT = Path(__file__).resolve().parent / "wind_solar_forecasts.parquet"
URL = "https://api.energidataservice.dk/dataset/Forecasts_Hour"
# One request per year keeps each response small
PERIODS = [("2020-12-01", "2022-01-01"), ("2022-01-01", "2023-01-01"), ("2023-01-01", "2024-01-01"),
           ("2024-01-01", "2025-01-01"), ("2025-01-01", "2025-10-01")]

frames = []
for start, end in PERIODS:
    for attempt in range(5):
        r = requests.get(URL, params={"start": start, "end": end, "filter": '{"PriceArea":["DK1"]}',
                                      "limit": 0, "sort": "HourUTC asc"}, timeout=300)
        if r.status_code != 429:   # 429 = rate limited: wait as long as the server asks
            break
        time.sleep(int(r.headers.get("Retry-After", 60)))
    r.raise_for_status()
    frames.append(pd.DataFrame(r.json()["records"]))
    print(f"{start} to {end}: {len(frames[-1])} rows")
    time.sleep(3)

df = pd.concat(frames, ignore_index=True)
df = df[["HourUTC", "HourDK", "ForecastType", "ForecastDayAhead"]]
df["HourUTC"] = pd.to_datetime(df["HourUTC"])
df["HourDK"] = pd.to_datetime(df["HourDK"])
df.to_parquet(OUT, index=False)
print(f"Saved {OUT}: {len(df)} rows, types {sorted(df['ForecastType'].unique())}")
