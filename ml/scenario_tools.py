"""
Shared functions for the residual library, the scenarios and their evaluation.

The choice of library start date (04b, on the validation period) and the final
test run (05-07) must do exactly the same computations. Otherwise the choice
made on validation would not carry over to test. So the computations live here
once, and those scripts import them.
"""

import numpy as np

from config import N_SCENARIOS, SEED

def daily_matrix(df, column):
    """Reshape an hourly column to a (days, 24) matrix with one row per delivery day."""
    return df.pivot(index="date", columns="hour", values=column)


def draw_scenarios(forecast, residuals):
    """
    Scenarios = point forecast + residual vectors of randomly drawn library days.

    forecast has shape (days, 24) and residuals has shape (library days, 24).
    For every day, N_SCENARIOS library days are drawn uniformly at random with
    replacement, so each scenario has probability 1 / N_SCENARIOS. Whole days
    are drawn, not single hours, so each scenario keeps the realistic
    hour-to-hour pattern of forecast errors.

    The random generator is restarted from the same seed on every call. That
    makes the results reproducible, and when several libraries are compared
    they are all sampled with the same random numbers, so the comparison is
    not blurred by luck.
    """
    rng = np.random.default_rng(SEED)
    picks = rng.integers(0, len(residuals), size=(len(forecast), N_SCENARIOS))
    # forecast[:, None, :] has shape (days, 1, 24), residuals[picks] has (days, N, 24).
    # Numpy broadcasting adds the day's forecast to each of its N residual vectors.
    return forecast[:, None, :] + residuals[picks]


def draw_scenarios_by_day(forecast, residuals, first, last):
    """
    As draw_scenarios, but with a library of its own for every day (final run).

    residuals holds the residual vectors of all days that can be in a library,
    in date order. The library of day i is residuals[first[i]:last[i]]. A fixed
    library has the same first and last for every day; in a rolling library
    last[i] grows with the days, so day d can draw every residual up to d-1.

    One generator is started from the seed and draws N_SCENARIOS library
    positions for one day after the other. With the same library for every day
    this gives exactly the scenarios of draw_scenarios.
    """
    rng = np.random.default_rng(SEED)
    out = np.empty((len(forecast), N_SCENARIOS, forecast.shape[1]))
    for i in range(len(forecast)):
        picks = first[i] + rng.integers(0, last[i] - first[i], size=N_SCENARIOS)
        out[i] = forecast[i] + residuals[picks]
    return out


def centre(scenarios, forecast, how):
    """
    Shift the scenarios of each day and hour by one number, so that their
    centre is the point forecast. The spread around the centre is unchanged.

      "none"    no shift
      "mean"    the scenario mean becomes the point forecast (the recentred
                run of diagnostic 15, run_tools.recentre)
      "median"  the scenario median becomes the point forecast

    scenarios is (days, S, 24), forecast is (days, 24).
    """
    if how == "none":
        return scenarios
    centre_now = {"mean": np.mean, "median": np.median}[how](scenarios, axis=1)   # (days, 24)
    return scenarios - (centre_now - forecast)[:, None, :]


def coverage(scenarios, actual, level):
    """
    Share of hours where the actual price lies inside the central `level`
    interval of the scenarios. Well calibrated scenarios give about `level`;
    more means too wide, less means too narrow.
    """
    lower = np.quantile(scenarios, (1 - level) / 2, axis=1)   # (days, 24)
    upper = np.quantile(scenarios, (1 + level) / 2, axis=1)
    return np.mean((actual >= lower) & (actual <= upper))


def crps(scenarios, actual):
    """
    Mean CRPS over all days and hours, in DKK/MWh.

    Ensemble form from Gneiting & Raftery (2007), "Strictly Proper Scoring
    Rules, Prediction, and Estimation", JASA 102(477):
        CRPS = mean|X - y| - 0.5 * mean|X - X'|
    X, X' are scenarios, y is the actual price. Term 1 rewards scenarios close
    to the outcome. Term 2 subtracts their spread, so a distribution is not
    rewarded just for being wide. For a single point forecast it equals MAE.
    """
    term1 = np.abs(scenarios - actual[:, None, :]).mean(axis=1)                 # (days, 24)
    term2 = np.array([np.abs(s[:, None, :] - s[None, :, :]).mean(axis=(0, 1))  # loop over days
                      for s in scenarios])                                     # to save memory
    return (term1 - 0.5 * term2).mean()


def interval_width(scenarios, level):
    """Mean width of the central `level` interval of the scenarios, with the quantile rule of coverage()."""
    lower = np.quantile(scenarios, (1 - level) / 2, axis=1)
    upper = np.quantile(scenarios, (1 + level) / 2, axis=1)
    return np.mean(upper - lower)
