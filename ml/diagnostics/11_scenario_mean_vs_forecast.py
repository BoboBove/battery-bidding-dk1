"""
Diagnostic 11: scenario mean vs point forecast on the test period (report Part 1).

Reads ml/output/scenarios_test.npz only. The residual library file
(residual_library.parquet) is not on this machine, so the library is
reconstructed from the scenarios: every scenario minus the point forecast of
its day is one drawn residual vector, and the distinct vectors over all
36,300 draws are the library days that were sampled. The reconstruction has
no dates, so the library cannot be split by season.

Output: ml/output/diagnostics/part1_*.csv, hourly_bias.png and parts/part1.md
"""

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

from diag_common import DIAG_DIR, SEASONS, load_scenarios, md_table, season_masks, write_part

dates, actual, forecast, scenarios = load_scenarios()
n_days, n_scen, n_hours = scenarios.shape
scen_mean = scenarios.mean(axis=1)
masks = season_masks(dates)
hours = pd.Index(range(n_hours), name="hour")

# Reconstruct the library. Rounding to 6 decimals removes floating point noise
# from the subtraction; the count of distinct vectors is the same for 2 to 8 decimals.
drawn = (scenarios - forecast[:, None, :]).reshape(-1, n_hours)
library, draw_counts = np.unique(np.round(drawn, 6), axis=0, return_counts=True)
distinct_per_day = [len(np.unique(np.round(scenarios[i] - forecast[i], 6), axis=0)) for i in range(n_days)]

# Realized forecast error in the test year, same sign as the residuals (actual - forecast)
error_fc = actual - forecast
error_sm = actual - scen_mean
shift = scen_mean - forecast


def hourly_table(mask, with_library):
    """Parts a, b and c by hour for the days in mask."""
    cols = {}
    if with_library:
        cols["library mean residual"] = library.mean(axis=0)
        cols["library median residual"] = np.median(library, axis=0)
    cols["test mean error (actual - forecast)"] = error_fc[mask].mean(axis=0)
    cols["test median error"] = np.median(error_fc[mask], axis=0)
    cols["mean (scenario mean - forecast)"] = shift[mask].mean(axis=0)
    cols["MAE forecast"] = np.abs(error_fc[mask]).mean(axis=0)
    cols["MAE scenario mean"] = np.abs(error_sm[mask]).mean(axis=0)
    cols["RMSE forecast"] = np.sqrt((error_fc[mask] ** 2).mean(axis=0))
    cols["RMSE scenario mean"] = np.sqrt((error_sm[mask] ** 2).mean(axis=0))
    return pd.DataFrame(cols, index=hours)


def overall_row(mask):
    """Part c over all hours of the days in mask, plus the average bias terms."""
    return {
        "days": int(mask.sum()),
        "mean error forecast": error_fc[mask].mean(),
        "mean error scenario mean": error_sm[mask].mean(),
        "mean (scenario mean - forecast)": shift[mask].mean(),
        "MAE forecast": np.abs(error_fc[mask]).mean(),
        "MAE scenario mean": np.abs(error_sm[mask]).mean(),
        "RMSE forecast": np.sqrt((error_fc[mask] ** 2).mean()),
        "RMSE scenario mean": np.sqrt((error_sm[mask] ** 2).mean()),
    }


def spreads(prices):
    """Per day: max minus min, and the mean of the 4 highest minus the mean of the 4 lowest hourly prices."""
    ordered = np.sort(prices, axis=1)
    return {"max - min": ordered[:, -1] - ordered[:, 0],
            "top 4 - bottom 4": ordered[:, -4:].mean(axis=1) - ordered[:, :4].mean(axis=1)}


spread = {"actual": spreads(actual), "forecast": spreads(forecast), "scenario mean": spreads(scen_mean)}
spread_rows = []
for season in SEASONS:
    m = masks[season]
    for measure in ["max - min", "top 4 - bottom 4"]:
        row = {"season": season, "measure": measure, "mean actual spread": spread["actual"][measure][m].mean()}
        for name in ["forecast", "scenario mean"]:
            # The spread error is forecast spread minus actual spread, so a
            # negative signed error means the forecast is too flat.
            err = spread[name][measure][m] - spread["actual"][measure][m]
            row[f"mean {name} spread"] = spread[name][measure][m].mean()
            row[f"MAE {name}"] = np.abs(err).mean()
            row[f"signed error {name}"] = err.mean()
        spread_rows.append(row)
spread_table = pd.DataFrame(spread_rows).set_index(["season", "measure"])

hourly = {season: hourly_table(masks[season], with_library=(season == "all")) for season in SEASONS}
overall = pd.DataFrame({season: overall_row(masks[season]) for season in SEASONS}).T
overall.index.name = "season"
overall["days"] = overall["days"].astype(int)

for season in SEASONS:
    hourly[season].to_csv(DIAG_DIR / f"part1_hourly_{season.replace('-', '_').lower()}.csv")
overall.to_csv(DIAG_DIR / "part1_overall.csv")
spread_table.to_csv(DIAG_DIR / "part1_spreads.csv")

# How the hourly library bias lines up with the hourly test error
lib_mean, test_mean = library.mean(axis=0), error_fc.mean(axis=0)
corr = np.corrcoef(lib_mean, test_mean)[0, 1]
# The largest residuals in the library, because single extreme days move the hourly means
extreme = np.abs(library).max(axis=1)
lib_trimmed = library[extreme < np.sort(extreme)[-5]]   # library without its 5 most extreme days

fig, ax = plt.subplots(figsize=(9, 4.5))
ax.axhline(0, color="grey", linewidth=0.8)
ax.plot(hours, lib_mean, marker="o", label=f"Residual library, mean residual ({len(library)} days, 2023-01-01 to 2024-09-30)")
ax.plot(hours, test_mean, marker="s", label=f"Test year, mean realized error ({n_days} days)")
ax.plot(hours, shift.mean(axis=0), linestyle="--", color="black", linewidth=1,
        label="Mean of (scenario mean - point forecast)")
ax.set_xlabel("Hour of day")
ax.set_ylabel("DKK/MWh (actual - point forecast)")
ax.set_xticks(range(0, 24, 2))
ax.set_title("Hourly mean residual in the library vs hourly mean realized error in the test year")
ax.legend(fontsize=8)
fig.tight_layout()
plot_path = DIAG_DIR / "hourly_bias.png"
fig.savefig(plot_path, dpi=150)

text = f"""
## Part 1: scenario mean vs point forecast

All prices are DKK/MWh. Errors and residuals are `actual - point forecast`, so a negative
number means the forecast was too high. Hour is the array position 0-23 in `scenarios_test.npz`.

**Residual library.** `residual_library.parquet` and steps 5-6 are not on this PC, so the library is
reconstructed from the scenarios: every `scenario - point forecast` is one drawn residual vector.
Over the {len(drawn):,} draws there are exactly **{len(library)} distinct 24-hour vectors**, which matches
the number of 24-hour days from `LIBRARY_START` 2023-01-01 to 2024-09-30. Each vector was drawn
{draw_counts.min()}-{draw_counts.max()} times (median {int(np.median(draw_counts))}). So the scenarios are
`point forecast + one whole-day residual vector`, drawn with replacement from one fixed library
that is the same for every test day. **{n_scen} scenarios are drawn per day**, of which
{min(distinct_per_day)}-{max(distinct_per_day)} are distinct.

**De-meaning.** The library's hourly means are far from zero (table below, down to
{lib_mean.min():.1f} at hour {int(lib_mean.argmin())}), and the scenario mean differs from the point
forecast by exactly the mean of the drawn residuals. So the residuals are **not de-meaned** per hour
before they are added. Whether step 5 or 6 does any other centring cannot be read here because the
scripts are not on this PC, but nothing in the saved scenarios suggests it.

The library has a few extreme days: the largest absolute residual is {np.abs(library).max():,.0f}
DKK/MWh (the lowest scenario price in the test set is {scenarios.min():,.0f}). Without the 5 most
extreme days the mean residual over all hours is {lib_trimmed.mean():.1f} instead of {library.mean():.1f}.

### 1a-1c by hour, all {n_days} test days

{md_table(hourly["all"], digits=1)}

Correlation across the 24 hours between the library's mean residual and the test year's mean
error: {corr:.2f}.

### 1c and average bias, overall and by season

{md_table(overall, digits=1)}

### 1d daily spread error

Spread error is `forecast spread - actual spread`; a negative signed error means the forecast
is flatter than the actual day.

{md_table(spread_table, digits=1)}

### 1e by season

The overall and spread tables above already have one row per season. The hourly tables by season
follow. The library columns are left out because the reconstructed library has no dates.

#### Nov-Feb ({int(masks["Nov-Feb"].sum())} days)

{md_table(hourly["Nov-Feb"], digits=1)}

#### Mar-Oct ({int(masks["Mar-Oct"].sum())} days)

{md_table(hourly["Mar-Oct"], digits=1)}

### 1f plot

`ml/output/diagnostics/hourly_bias.png`
"""
write_part("part1.md", text)
print(overall.round(2).to_string())
print(spread_table.round(2).to_string())
print(hourly["all"].round(1).to_string())
print("corr", corr, "lib mean all hours", library.mean(), "trimmed", lib_trimmed.mean())
print("top extreme library days (max abs residual):", np.sort(extreme)[-8:].round(0))
