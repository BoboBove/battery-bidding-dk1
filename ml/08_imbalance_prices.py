"""
Step 8: Build one hourly DK1 imbalance price series for the test period.

The repair step in the optimization settles deviations from the day-ahead
schedule at the imbalance price. Energi Data Service publishes it in two
datasets, because the Nordic imbalance settlement moved from hourly to
15-minute resolution on 2025-03-04:

  RegulatingBalancePowerdata  hourly, up to and including the hour 2025-03-04 12:00 (Danish time)
      https://www.energidataservice.dk/tso-electricity/RegulatingBalancePowerdata
  ImbalancePrice              15-minute, from 2025-03-04 12:15 (Danish time)
      https://www.energidataservice.dk/tso-electricity/ImbalancePrice

The 15-minute prices are averaged to one price per hour. For an hourly
schedule this average is exact, not an approximation. The battery's
day-ahead position is constant within the hour, so its deviation d (MWh per
hour) is too, and each quarter carries d/4 MWh. The settlement over the hour is
    d/4 * p1 + d/4 * p2 + d/4 * p3 + d/4 * p4 = d * (p1 + p2 + p3 + p4) / 4,
the deviation times the plain average of the four quarter-hour prices.

Input:  the two datasets above, fetched from the Energi Data Service API
Output: ml/output/imbalance_prices_test.parquet with columns
          date, hour (Danish delivery day and hour, as in the other outputs)
          imbalance_price (DKK/MWh)
"""

import time

import pandas as pd
import requests

from config import AREA, FEATURES_PATH, IMBALANCE_PATH, TEST

API = "https://api.energidataservice.dk/dataset"

# The last hour covered by the hourly dataset (Danish time). From the next
# hour on, the 15-minute dataset is used.
LAST_HOURLY_HOUR_DK = pd.Timestamp("2025-03-04 12:00")


def fetch(dataset, time_column):
    """
    Download one dataset for DK1 around the test period.

    One extra day is fetched on each side so no hour at the edges is missed.
    The API filters on Danish time. The API allows only a few requests per
    minute, so on "429 Too Many Requests" we wait as long as the server asks
    and try again.
    """
    params = {
        "start": (pd.Timestamp(TEST[0]) - pd.Timedelta(days=1)).strftime("%Y-%m-%d"),
        "end": (pd.Timestamp(TEST[1]) + pd.Timedelta(days=2)).strftime("%Y-%m-%d"),
        "filter": f'{{"PriceArea":["{AREA}"]}}',
        "sort": f"{time_column} asc",
        "limit": 0,   # 0 means return every row
    }
    for attempt in range(5):
        r = requests.get(f"{API}/{dataset}", params=params, timeout=180)
        if r.status_code != 429:
            break
        wait = int(r.headers.get("Retry-After", 60))
        print(f"{dataset}: rate limited, waiting {wait} s")
        time.sleep(wait)
    r.raise_for_status()
    df = pd.DataFrame(r.json()["records"])
    # Timestamps are handled in UTC. Danish time repeats an hour when
    # daylight saving ends, so it cannot identify an hour uniquely.
    df["utc"] = pd.to_datetime(df[time_column.replace("DK", "UTC")])
    df["dk"] = pd.to_datetime(df[time_column])
    return df


hourly = fetch("RegulatingBalancePowerdata", "HourDK")
hourly = hourly[hourly["dk"] <= LAST_HOURLY_HOUR_DK]
hourly = hourly[["utc", "ImbalancePriceDKK"]]

quarter = fetch("ImbalancePrice", "TimeDK")
# Assign each quarter to its hour (in UTC) and average the four prices.
quarter["utc"] = quarter["utc"].dt.floor("h")
quarter = quarter[quarter["utc"] > hourly["utc"].max()]
quarter_counts = quarter.groupby("utc")["ImbalancePriceDKK"].count()
assert (quarter_counts == 4).all(), "an hour does not have four quarter-hour prices"
quarter = quarter.groupby("utc", as_index=False)["ImbalancePriceDKK"].mean()

prices = pd.concat([hourly, quarter], ignore_index=True).sort_values("utc")

# Keep the test period. Its first hour is midnight Danish time on the first
# test day, and its last hour is 23:00 Danish time on the last test day.
prices["dk"] = prices["utc"].dt.tz_localize("UTC").dt.tz_convert("Europe/Copenhagen")
prices["date"] = prices["dk"].dt.tz_localize(None).dt.normalize()
prices = prices[prices["date"].between(TEST[0], TEST[1])]

# Every UTC hour of the test period must be present exactly once, with a price.
expected = pd.date_range(prices["utc"].min(), prices["utc"].max(), freq="h")
assert prices["utc"].is_unique, "duplicate hours"
assert len(prices) == len(expected), f"{len(expected) - len(prices)} hours missing"
assert prices["ImbalancePriceDKK"].notna().all(), "missing prices"
assert prices["date"].min() == pd.Timestamp(TEST[0]) and prices["date"].max() == pd.Timestamp(TEST[1])
print(f"Imbalance prices: {len(prices)} hours from {prices['dk'].min()} to {prices['dk'].max()}, no gaps")

# Keep the same days as the scenarios. The daylight-saving days (23 or 25
# hours) are dropped in step 1, so drop them here too.
prices["hour"] = prices["dk"].dt.hour
features = pd.read_parquet(FEATURES_PATH)
test_days = features.loc[features["split"] == "test", "date"].unique()
prices = prices[prices["date"].isin(test_days)]
assert prices.groupby("date").size().eq(24).all() and prices["date"].nunique() == len(test_days)

prices = prices.rename(columns={"ImbalancePriceDKK": "imbalance_price"})
prices[["date", "hour", "imbalance_price"]].to_parquet(IMBALANCE_PATH, index=False)
print(f"Kept {prices['date'].nunique()} days x 24 hours, matching the scenarios. Saved {IMBALANCE_PATH}")
