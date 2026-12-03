"""
Final run, step 8: hourly DK1 imbalance prices for the days of one period.

The imbalance price is only used to settle the deviations after a repair
(battery_models.realize_stochastic). It does not depend on the forecast.

  --period test   The file that v1 used, ml/output_v1/imbalance_prices_test.parquet, is copied after
                  its hash is checked against ml/output_v1_manifest.csv. A new download could differ from
                  what the API returned for v1, and nothing about these prices has changed. How that file
                  was built: 08_imbalance_prices.py (RegulatingBalancePowerdata up to and including the hour
                  from 12:00 on 2025-03-04, ImbalancePrice averaged to hours from 13:00).
  --period val    Downloaded here. The validation period lies before the change to 15-minute settlement,
                  so only the hourly dataset is needed. Used for the trial run of the pipeline on
                  validation days.

Usage (from the project folder): python ml/final/f08_imbalance.py --period val

Output: <out>/imbalance_prices_<period>.parquet (date, hour, imbalance_price)
"""

import argparse
import hashlib
import shutil
import time

import common
import numpy as np
import pandas as pd
import requests

from config import AREA, ML_DIR, OUT_DIR

parser = argparse.ArgumentParser(description="Imbalance prices for one period.")
common.add_period_argument(parser, choices=("val", "test"))
args = parser.parse_args()
common.check_period(args)
log = common.Log("f08_imbalance")
path = OUT_DIR / f"imbalance_prices_{args.period}.parquet"

if args.period == "test":
    source = ML_DIR / "output_v1" / "imbalance_prices_test.parquet"
    manifest = pd.read_csv(ML_DIR / "output_v1_manifest.csv").set_index("path")
    digest = hashlib.sha256(source.read_bytes()).hexdigest().upper()
    assert digest == manifest.loc["imbalance_prices_test.parquet", "sha256"], "the v1 file is not the frozen one"
    shutil.copyfile(source, path)
    common.write_stamp(path, copied_from=str(source), sha256=digest)
    log.line(f"test: copied the v1 file (sha256 {digest[:16]}...) to {path}")
    raise SystemExit

start, end = (pd.Timestamp(d) for d in common.PERIODS["val"])
params = {"start": (start - pd.Timedelta(days=1)).strftime("%Y-%m-%d"),
          "end": (end + pd.Timedelta(days=2)).strftime("%Y-%m-%d"),
          "filter": f'{{"PriceArea":["{AREA}"]}}', "sort": "HourUTC asc", "limit": 0}
for attempt in range(5):
    r = requests.get("https://api.energidataservice.dk/dataset/RegulatingBalancePowerdata", params=params, timeout=180)
    if r.status_code != 429:
        break
    time.sleep(int(r.headers.get("Retry-After", 60)))
r.raise_for_status()
prices = pd.DataFrame(r.json()["records"])
# As in 08_imbalance_prices.py: hours are identified in UTC and labelled in Danish time
prices["utc"] = pd.to_datetime(prices["HourUTC"])
prices["dk"] = prices["utc"].dt.tz_localize("UTC").dt.tz_convert("Europe/Copenhagen").dt.tz_localize(None)
prices["date"] = prices["dk"].dt.normalize()
prices["hour"] = prices["dk"].dt.hour
prices = prices[prices["date"].between(start, end)]
assert prices["utc"].is_unique and prices["ImbalancePriceDKK"].notna().all()

# The same days as the scenarios (the clock-change day is not forecast)
scenario_days = pd.to_datetime([str(d) for d in np.load(OUT_DIR / "scenarios_val.npz")["dates"]])
prices = prices[prices["date"].isin(scenario_days)]
assert prices.groupby("date").size().eq(24).all() and prices["date"].nunique() == len(scenario_days)
prices = prices.rename(columns={"ImbalancePriceDKK": "imbalance_price"})[["date", "hour", "imbalance_price"]]
prices.to_parquet(path, index=False)
common.write_stamp(path, source="RegulatingBalancePowerdata")
log.line(f"val: {prices['date'].nunique()} days x 24 hours. Saved {path}")
