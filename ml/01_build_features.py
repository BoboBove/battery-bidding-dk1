"""
Step 1: Build the feature dataset (features after Lago et al. 2021, Sec. 4.1; see config.py).

One row per delivery hour (day d, hour h). The features are built from day x
hour matrices in Danish time, so "day d-k" always means the calendar day k
days before delivery, also around daylight-saving changes.

Input:  data/spotprices.parquet, data/production_consumption.parquet,
        data/wind_solar_forecasts.parquet (from data/fetch_forecasts.py)
Output: ml/output/features.parquet (features, target, the seasonal naive
        forecast and the split for every hour)
"""

import textwrap
from datetime import date, timedelta

import numpy as np
import pandas as pd
from dateutil.easter import easter   # ships with pandas, no extra install

from config import (AREA, CONSUMPTION_LAG_DAYS, CONSUMPTION_PREFIX, CONSUMPTION_SOURCE, DATA_DIR, FEATURES,
                    FEATURES_PATH, FORECAST_LAG_DAYS, FORECAST_TYPES, PRICE_LAG_DAYS, TEST, TRAIN, VAL)


def danish_holidays(year: int) -> set:
    # Days where demand looks like a Sunday. Easter-based holidays move each year.
    e = easter(year)
    days = {
        date(year, 1, 1),                        # New Year
        date(year, 6, 5),                        # Constitution Day
        date(year, 12, 24), date(year, 12, 25),  # Christmas
        date(year, 12, 26), date(year, 12, 31),
    }
    for offset in [-3, -2, 0, 1, 39, 49, 50]:    # Maundy Thu .. Whit Monday
        days.add(e + timedelta(days=offset))
    if year < 2024:                              # Great Prayer Day, abolished 2024
        days.add(e + timedelta(days=26))
    return days


def daily_matrix(hourly, column):
    """
    A (date x 24 hours) matrix of one hourly column, in Danish local time.
    A 23-hour daylight-saving day has no hour 2, which stays missing. A 25-hour
    day has two hour-2 values, which are averaged.
    """
    return (hourly.pivot_table(index="date", columns="hour", values=column, aggfunc="mean")
            .reindex(columns=range(24)))


def shift_days(matrix, k):
    """Re-index a daily matrix so the row for day d holds the values of day d-k."""
    shifted = matrix.copy()
    shifted.index = shifted.index + pd.Timedelta(days=k)
    return shifted


def same_hour(matrix, k, name):
    """The value at the same hour h on day d-k, as a long table (date, hour, name)."""
    return (shift_days(matrix, k).stack(future_stack=True)
            .rename(name).reset_index().rename(columns={"level_1": "hour"}))


def hours_before_delivery(feature):
    """
    When the newest information in a feature becomes available, in hours
    relative to midnight at the start of delivery day d (so -12 is noon on d-1).
      price_d{k}_hXX         day d-k clears around 12:45 on day d-k-1
      <type>_da_d{k}         the day-ahead forecast for d-k is published at 18:00 on d-k-1
      consumption_d{k}       realized consumption of day d-k is known when that day ends
      calendar variables     known in advance
    """
    if feature.startswith("price_d"):
        k = int(feature.split("_")[1][1:])
        return -24 * (k + 1) + 12.75
    if "_da_d" in feature:
        k = int(feature.rsplit("_d", 1)[1])
        return -24 * (k + 1) + 18
    if feature.startswith("consumption_d"):
        # The v1 rule. It is too optimistic: the settlement data are published
        # 9-15 days after delivery (ml/output/diagnostics/consumption_timing.md).
        k = int(feature.rsplit("_d", 1)[1])
        return -24 * (k - 1)
    if feature.startswith("load_rt_d"):
        # Real-time load of day d-k: the last 5-minute value of that day is
        # published within minutes of midnight, so the day is known when it ends.
        k = int(feature.rsplit("_d", 1)[1])
        return -24 * (k - 1)
    if feature in ["hour", "month", "is_holiday"] or feature.startswith("dow_"):
        return -np.inf
    raise ValueError(f"no availability rule for {feature}")


# Every feature must be known before the bid deadline at noon on d-1.
for f in FEATURES:
    assert hours_before_delivery(f) <= -12, f"{f} is not known before noon on d-1"

# Load the hourly prices for DK1. They are the target and the source of the price features.
prices = pd.read_parquet(DATA_DIR / "spotprices.parquet")
prices = prices[prices["PriceArea"] == AREA].sort_values("HourUTC")
df = prices[["HourUTC", "HourDK", "SpotPriceDKK"]].rename(columns={"SpotPriceDKK": "price"})
df["date"] = df["HourDK"].dt.normalize()   # delivery day
df["hour"] = df["HourDK"].dt.hour
assert (df["HourUTC"].diff().dropna() == pd.Timedelta(hours=1)).all(), "gap in the price data"

# The seasonal naive forecast used as the baseline (thesis: "the price 24
# hours earlier"). It is taken 24 real hours back in UTC, which always exists,
# also on the day after the 23-hour daylight-saving day, where hour 2 of d-1
# does not exist in Danish time. The rows are consecutive UTC hours (checked
# above), so 24 rows back is 24 hours back. Not a feature.
df["naive"] = df["price"].shift(24)

# Prices: all 24 prices of each lag day, the same for every hour of day d.
price_matrix = daily_matrix(df, "price")
for k in PRICE_LAG_DAYS:
    lagged = shift_days(price_matrix, k)
    lagged.columns = [f"price_d{k}_h{h:02d}" for h in range(24)]
    df = df.merge(lagged, left_on="date", right_index=True, how="left")

# Wind and solar day-ahead forecasts at the same hour on the lag days. Missing
# forecasts stay missing: LightGBM handles missing values natively by sending
# them to whichever side of each split reduces the loss most, so nothing is imputed.
# https://lightgbm.readthedocs.io/en/latest/Advanced-Topics.html#missing-value-handle
fc = pd.read_parquet(DATA_DIR / "wind_solar_forecasts.parquet")
fc["date"] = fc["HourDK"].dt.normalize()
fc["hour"] = fc["HourDK"].dt.hour
for source_name, name in FORECAST_TYPES.items():
    matrix = daily_matrix(fc[fc["ForecastType"] == source_name], "ForecastDayAhead")
    for k in FORECAST_LAG_DAYS:
        df = df.merge(same_hour(matrix, k, f"{name}_da_d{k}"), on=["date", "hour"], how="left")

# Realized consumption at the same hour on the lag days: the settlement value
# (v1) or the real-time load (config.CONSUMPTION_SOURCE). Both are hourly series
# with HourDK and go through the same daily_matrix and same_hour.
source_file, source_column = {"settlement": ("production_consumption.parquet", "GrossConsumptionMWh"),
                              "realtime": ("realtime_load_hourly.parquet", "LoadRealtimeMW")}[CONSUMPTION_SOURCE]
prod = pd.read_parquet(DATA_DIR / source_file)
prod = prod[prod["PriceArea"] == AREA].copy()
prod["date"] = prod["HourDK"].dt.normalize()
prod["hour"] = prod["HourDK"].dt.hour
consumption = daily_matrix(prod, source_column)
for k in CONSUMPTION_LAG_DAYS:
    df = df.merge(same_hour(consumption, k, f"{CONSUMPTION_PREFIX[CONSUMPTION_SOURCE]}_d{k}"),
                  on=["date", "hour"], how="left")

# Calendar features in Danish local time, the rhythm people live by
df["month"] = df["HourDK"].dt.month
holidays = set().union(*(danish_holidays(y) for y in df["HourDK"].dt.year.unique()))
df["is_holiday"] = df["HourDK"].dt.date.isin(holidays).astype(int)
for i in range(7):
    df[f"dow_{i}"] = (df["HourDK"].dt.dayofweek == i).astype(int)

# Label every row with its split, using the dates in config.py.
df["split"] = "unused"
for name, (start, end) in [("train", TRAIN), ("val", VAL), ("test", TEST)]:
    df.loc[df["date"].between(start, end), "split"] = name

# Daylight-saving days have 23 or 25 hours. The battery model works on
# 24-hour days, so those two days per year are not forecast. Their prices are
# still used as features for the following days.
hours_in_day = df.groupby("date")["price"].transform("size")
df = df[hours_in_day == 24]

df = df[["HourUTC", "HourDK", "date", "split", "price", "naive"] + FEATURES].reset_index(drop=True)
df.to_parquet(FEATURES_PATH, index=False)

print(f"{len(FEATURES)} features, all known before noon on d-1:")
print(textwrap.fill(", ".join(FEATURES), width=100))
used = df[df["split"] != "unused"]
print("\nMissing values in the used splits (LightGBM handles them natively):")
print(used[FEATURES].isna().sum()[lambda s: s > 0].to_string())
print(f"\nSaved {FEATURES_PATH}")
print(df.groupby("split")["date"].agg(["min", "max", "nunique"]).rename(columns={"nunique": "days"}))
