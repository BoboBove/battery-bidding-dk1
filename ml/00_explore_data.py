"""
Step 0: Explore the DK1 price series before modelling.

Each figure answers one question that shaped a later modelling choice:
  01 price over time     -> how extreme was the 2022 gas crisis? (MAE loss, regimes)
  02 yearly boxplot      -> how different are the years? (which years to train on)
  03 price distribution  -> heavy tails and negative prices? (MAE loss)
  04 daily profile       -> morning/evening peaks? (hour feature, battery arbitrage)
  05 weekly profile      -> weekend effect? (dayofweek feature)
  06 monthly profile     -> seasonality? (month feature)
  07 autocorrelation     -> how far back does the price "remember"? (24h and 168h lags)
  08 daily spread        -> how much can a battery earn per day? (max - min price)

Input:  data/spotprices.parquet
Output: ml/figures/01_*.png ... 08_*.png
"""

import matplotlib.pyplot as plt
import pandas as pd

from config import AREA, DATA_DIR, FIG_DIR

prices = pd.read_parquet(DATA_DIR / "spotprices.parquet")
df = prices[prices["PriceArea"] == AREA].sort_values("HourUTC")
df = df[["HourUTC", "HourDK", "SpotPriceDKK"]].rename(columns={"SpotPriceDKK": "price"})
# Calendar columns from Danish local time (the rhythm people live by)
df["year"] = df["HourDK"].dt.year
df["hour"] = df["HourDK"].dt.hour
df["dayofweek"] = df["HourDK"].dt.dayofweek
df["month"] = df["HourDK"].dt.month
df["date"] = df["HourDK"].dt.normalize()


def save(fig, name):
    fig.tight_layout()
    fig.savefig(FIG_DIR / name, dpi=150)
    plt.close(fig)
    print(f"Saved {name}")


def profile_by_year(column, xlabel, filename, ticks=None, ticklabels=None):
    # Average price for each value of `column`, one line per year.
    # Used for figures 04-06, which only differ in the grouping column.
    fig, ax = plt.subplots(figsize=(9, 4))
    table = df.pivot_table(index=column, columns="year", values="price", aggfunc="mean")
    table.plot(ax=ax, marker="o")
    ax.set_xlabel(xlabel)
    ax.set_ylabel("Mean price (DKK/MWh)")
    if ticks is not None:
        ax.set_xticks(ticks)
        if ticklabels is not None:
            ax.set_xticklabels(ticklabels)
    ax.grid(alpha=0.3)
    save(fig, filename)


# Figure 01 shows the whole price series, where the 2022 gas crisis stands out.
fig, ax = plt.subplots(figsize=(12, 4))
ax.plot(df["HourDK"], df["price"], linewidth=0.3)
ax.set_ylabel("DKK/MWh")
ax.grid(alpha=0.3)
save(fig, "01_price_over_time.png")

# Figure 02 compares the years. Outliers are hidden so the boxes stay readable.
fig, ax = plt.subplots(figsize=(9, 4))
df.boxplot(column="price", by="year", ax=ax, showfliers=False)
ax.set_title("")
fig.suptitle("")
ax.set_xlabel("Year")
ax.set_ylabel("DKK/MWh")
save(fig, "02_yearly_boxplot.png")

# Figure 03 shows the heavy tails and the negative prices.
fig, ax = plt.subplots(figsize=(9, 4))
ax.hist(df["price"], bins=200)
ax.set_yscale("log")   # log scale so the rare extreme prices are visible
ax.set_xlabel("DKK/MWh")
ax.set_ylabel("Hours (log scale)")
ax.grid(alpha=0.3)
save(fig, "03_price_distribution.png")
print(f"  Negative-price hours: {(df['price'] < 0).sum()}")

# Figures 04 to 06 show the daily, weekly and monthly patterns per year.
profile_by_year("hour", "Hour of day (Danish time)", "04_daily_profile.png",
                ticks=range(0, 24, 2))
profile_by_year("dayofweek", "Day of week", "05_weekly_profile.png",
                ticks=range(7), ticklabels=["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"])
profile_by_year("month", "Month", "06_monthly_profile.png", ticks=range(1, 13))

# Correlation between the price and itself k hours earlier. Peaks at 24 and
# 168 are the daily and weekly cycles that motivate the lag features.
# pandas docs: https://pandas.pydata.org/docs/reference/api/pandas.Series.autocorr.html
lags = range(1, 201)
acf = [df["price"].autocorr(lag) for lag in lags]
fig, ax = plt.subplots(figsize=(10, 4))
ax.bar(lags, acf, width=1.0)
ax.axvline(24, color="red", linestyle="--", label="24h")
ax.axvline(168, color="green", linestyle="--", label="168h")
ax.set_xlabel("Lag (hours)")
ax.set_ylabel("Autocorrelation")
ax.legend()
ax.grid(alpha=0.3)
save(fig, "07_autocorrelation.png")

# Max minus min price within a day: the gross margin available to one full
# charge/discharge cycle, before efficiency losses.
daily = df.groupby("date")["price"]
spread = daily.max() - daily.min()
fig, ax = plt.subplots(figsize=(12, 4))
ax.plot(spread.index, spread, linewidth=0.4, alpha=0.5, label="Daily")
ax.plot(spread.index, spread.rolling(30).mean(), color="darkred", label="30-day mean")
ax.set_ylabel("Max - min price (DKK/MWh)")
ax.legend()
ax.grid(alpha=0.3)
save(fig, "08_daily_spread.png")
print("  Mean daily spread per year (DKK/MWh):")
print(spread.groupby(spread.index.year).mean().round(0).to_string())
