"""
Shared settings for the ML pipeline.

Every script imports from here, so each setting (split dates, feature list,
file paths) is defined in exactly one place.
"""

import json
import os
from pathlib import Path

# Paths are built from this file's location, so the scripts can be run from any folder.
ML_DIR = Path(__file__).resolve().parent
DATA_DIR = ML_DIR.parent / "data"      # raw parquet files from Energi Data Service
OUT_DIR = ML_DIR / "output"            # everything the pipeline produces
FIG_DIR = ML_DIR / "figures"           # figures for the thesis
OUT_DIR.mkdir(exist_ok=True)
FIG_DIR.mkdir(exist_ok=True)

FEATURES_PATH = OUT_DIR / "features.parquet"
PARAMS_PATH = OUT_DIR / "params_tuned.json"
# Point forecasts from the daily recalibrated model, for every day it forecasts
DAILY_FORECASTS_PATH = OUT_DIR / "daily_forecasts.parquet"
RESIDUALS_PATH = OUT_DIR / "residual_library.parquet"
SCENARIOS_PATH = OUT_DIR / "scenarios_test.npz"
IMBALANCE_PATH = OUT_DIR / "imbalance_prices_test.parquet"
# One file per finished day and part ("rn" or "cvar"), so a run can stop and resume
OPT_DAYS_DIR = OUT_DIR / "optimization_days"
REFERENCE_PATH = ML_DIR / "reference_day1_mac.json"   # check_setup.py compares a new machine with these

AREA = "DK1"
SEED = 42            # fixed seed so every run gives the same result
N_SCENARIOS = 100    # price scenarios per test day

# The chronological split (thesis: "Validation and evaluation"). All dates
# are Danish delivery dates, because the bidding decision is made per
# delivery day. Both ends of each period are included. These are the only
# split dates in the pipeline; every script reads them from here.
#
# 2020 is left out because COVID lockdowns distorted demand.
#
# The test period is one full year and is the last part of the dataset, with
# no overlap with training or validation. This follows Lago et al. (2021),
# "Forecasting day-ahead electricity prices: A review of state-of-the-art
# algorithms, best practices and an open-access benchmark", Applied Energy 293,
# Sec. 5.1 and Sec. 7: a test period of at least one year covers every season,
# and taking it from the end of the data mimics real forecasting.
# The data stops on 2025-09-30 because day-ahead moved to 15-minute resolution
# on 2025-10-01.
TRAIN = ("2021-01-01", "2023-12-31")   # fit the model
VAL = ("2024-01-01", "2024-09-30")     # early stopping and Optuna tuning
TEST = ("2024-10-01", "2025-09-30")    # touched only in the final evaluation

# Daily recalibration (Lago et al. 2021, Sec. 5.6 and the checklist in Sec. 7):
# every day the model is refit on the data up to the day before and then
# forecasts that one day. The calibration window is the last 4 years, as for
# the DNN in Lago et al. (2021, Sec. 4.3.2). Our data start in 2021, so the
# window grows until it reaches 4 years.
TRAIN_WINDOW_YEARS = 4

# Candidate first days of the residual library. They cover all regimes
# (2021-07-01), from the crisis peak (2022-07-01), post-crisis only
# (2023-01-01) and the most recent half-year before validation (2023-07-01).
# The daily forecasts start at the earliest candidate, so every candidate
# library consists of daily recalibrated forecast errors.
LIBRARY_CANDIDATES = ["2021-07-01", "2022-07-01", "2023-01-01", "2023-07-01"]

# First day of the residual library used for the test scenarios. It is chosen
# by 04b_select_library_start.py as the candidate with the lowest CRPS on the
# validation period, using only residuals from before validation. The test
# period plays no part in the choice.
LIBRARY_START = "2023-01-01"   # chosen by 04b (lowest validation CRPS)

TARGET = "price"   # DK1 day-ahead price in DKK/MWh

# The features follow Lago et al. (2021), "Forecasting day-ahead electricity
# prices: A review of state-of-the-art algorithms, best practices and an
# open-access benchmark", Applied Energy 293, Sec. 4.1. Bids are due at 12:00
# on day d-1, so every feature must be known by then. 01_build_features.py
# checks this for every feature.
#
# Prices: all 24 hourly prices of days d-1, d-2, d-3 and d-7, for every hour of
# day d. The d-1 prices cleared around 12:45 on d-2, so they are known in time.
# The full daily price vectors replace rolling statistics, because they hold
# the same information aligned with calendar days.
PRICE_LAG_DAYS = [1, 2, 3, 7]
# Wind and solar: Energinet's day-ahead forecast for the same hour on days d-1
# and d-7 (Lago et al. use the forecasts for d-1 and d-7 besides d). The
# forecast for day d itself is published at 18:00 on d-1, after the bid
# deadline, so it cannot be used.
FORECAST_LAG_DAYS = [1, 7]
FORECAST_TYPES = {"Onshore Wind": "wind_onshore", "Offshore Wind": "wind_offshore", "Solar": "solar"}
# Consumption: realized consumption at the same hour on days d-2 and d-7.
# Energi Data Service has no consumption forecast, and day d-1 is not over
# at the bid deadline.
CONSUMPTION_LAG_DAYS = [2, 7]
# Where the two consumption features come from:
#   "settlement"  GrossConsumptionMWh of ProductionConsumptionSettlement (v1). It is
#                 published 9-15 days after delivery, so it was not known at the
#                 deadline (ml/output/diagnostics/consumption_timing.md).
#   "realtime"    the hourly load from ElectricityProdex5MinRealtime
#                 (data/fetch_realtime_load.py), published within minutes.
# The features sit at the same place in the list under both sources, with names
# that say which one it is.
CONSUMPTION_SOURCE = "settlement"
CONSUMPTION_PREFIX = {"settlement": "consumption", "realtime": "load_rt"}


def feature_list(consumption_source):
    return (
        [f"price_d{k}_h{h:02d}" for k in PRICE_LAG_DAYS for h in range(24)]
        + [f"{name}_da_d{k}" for k in FORECAST_LAG_DAYS for name in FORECAST_TYPES.values()]
        + [f"{CONSUMPTION_PREFIX[consumption_source]}_d{k}" for k in CONSUMPTION_LAG_DAYS]
        # Calendar: hour of day, month and holidays as before. Day of week as seven
        # dummy variables, as in Lago et al. (2021, Sec. 4.1).
        + ["hour", "month", "is_holiday"]
        + [f"dow_{i}" for i in range(7)]   # dow_0 = Monday
    )


FEATURES = feature_list(CONSUMPTION_SOURCE)

# Battery and optimization constants (thesis Sec. 3.5, "Notation and battery model"
# and the notation tables). One period is one hour, so MW and MWh per period
# are the same number.
P_BAR = 1.0          # power rating in MW, the most the battery can buy or sell per hour
E_BAR = 2.0          # energy capacity in MWh
ETA_C = 0.9          # charging efficiency, Krishnamurthy et al. (2018)
ETA_D = 0.9          # discharging efficiency, Krishnamurthy et al. (2018); round trip 0.81
E_INIT = 1.0         # state of charge at the start and end of every day (half full), eq. (terminal)
DELTA = 1.0          # margin on the bid price range in DKK/MWh (big-M and bid price bounds)

# The CVaR part of the run. It needs 1 + len(KAPPAS) MILPs per alpha, most of
# which stop at the time limit, so it is run on a subsample of the test days
# and a reduced grid. kappa = 0 is not in the list, because it is the
# risk-neutral solution, which is solved for every day anyway (thesis).
ALPHAS = [0.10, 0.20]          # CVaR tail fractions
KAPPAS = [0.25, 0.5, 1.0]      # CVaR tightness, eq. (theta), kappa > 0 only
# Every CVAR_DAY_STEP-th test day, starting with the first. With step 3 the
# subsample cycles through all weekdays, because 3 and 7 are coprime: day
# 1, 4, 7, ... falls on every weekday in turn. Lowering the step to 2 or 1
# later only runs the days that are missing.
CVAR_DAY_STEP = 3
EPSILON = 1e-4       # tie-breaking weight in the repair problem, eq. (repair)

# Stopping rule for every MILP (thesis: "Solving the mixed-integer programs"):
# whichever comes first of a 0.1% relative gap and 300 seconds.
# https://docs.gurobi.com/projects/optimizer/en/current/reference/parameters.html#mipgap
# https://docs.gurobi.com/projects/optimizer/en/current/reference/parameters.html#timelimit
MIP_GAP = 0.001
TIME_LIMIT = 300

# ---------------------------------------------------------------------------
# Settings that exist since the preparation of the final run. The values here
# are what v1 did, so without a run configuration (below) every script behaves
# as it did for the v1 results in ml/output_v1/.
#
# Scenario design (ml/final/f06_scenarios.py; steps 05 and 06 are the v1 design):
#   LIBRARY_MODE  "fixed"    one library for the whole period, ending the day before it starts
#                 "rolling"  the library for day d holds every residual from LIBRARY_START to d-1
#   CENTRING      "none"     scenario = point forecast + drawn residual vector
#                 "mean"     then shifted per day and hour so the scenario mean is the point forecast
#                 "median"   then shifted per day and hour so the scenario median is the point forecast
LIBRARY_MODE = "fixed"
CENTRING = "none"
# The stochastic MILP (battery_models.solve_bidding):
#   big_m              "hour"           M_t = lambda_max_t - lambda_min_t + delta, as in the thesis
#                      "hour_scenario"  the smallest valid value for each constraint
#   order_constraints  add u_ts >= u_ts' when lambda_ts <= lambda_ts' (and the mirror image for sales)
#   gurobi_params      Gurobi parameters besides MIPGap and TimeLimit, e.g. {"MIPFocus": 1}
MILP_OPTIONS = {"big_m": "hour", "order_constraints": False, "gurobi_params": {}}
TIME_LIMIT_CVAR = TIME_LIMIT   # time limit of the CVaR^max and CVaR-constrained MILPs
# A MILP whose bids fail the consistency check of battery_models.canonical_bids:
#   False  the check raises an error, as in v1
#   True   solve once more with Gurobi Seed = 1, then fall back to the quantity-only bids of x^EV
#          (battery_models.solve_bidding_safe); the day is flagged and never left out
FALLBACK_ON_BID_CHECK = False
# The CVaR part in stages (ml/final/f09_optimize.py). Stage 2 is the CVaR part as in v1: ALPHAS x KAPPAS
# on every CVAR_DAY_STEP-th day. If STAGE3_KAPPAS is a list, stage 3 then runs these kappas for every
# alpha on the remaining days, until STAGE3_DEADLINE (a date, the last day on which a stage 3 day is
# started). None means no stage 3, as in v1.
STAGE3_KAPPAS = None
STAGE3_DEADLINE = None
RUN_NAME = "v1"
RUN_CONFIG_PATH = None         # the run configuration file, if one is used
RUN_CONFIG = {}                # its content

# Run configuration. If the environment variable ELPRIS_RUN_CONFIG names a JSON
# file, the settings in that file replace the values above, and every output
# goes to the folder the file names. Unknown keys are an error, so a typing
# mistake cannot pass silently. Every script reads its settings from this
# module, so one file decides a whole run.
_RUN_CONFIG_KEYS = {
    "name": "RUN_NAME", "seed": "SEED", "n_scenarios": "N_SCENARIOS",
    "consumption_source": "CONSUMPTION_SOURCE",
    "library_start": "LIBRARY_START", "library_mode": "LIBRARY_MODE", "centring": "CENTRING",
    "mip_gap": "MIP_GAP", "time_limit": "TIME_LIMIT", "time_limit_cvar": "TIME_LIMIT_CVAR",
    "milp_options": "MILP_OPTIONS",
    "alphas": "ALPHAS", "kappas": "KAPPAS", "cvar_day_step": "CVAR_DAY_STEP",
    "fallback_on_bid_check": "FALLBACK_ON_BID_CHECK",
    "stage3_kappas": "STAGE3_KAPPAS", "stage3_deadline": "STAGE3_DEADLINE",
}
if os.environ.get("ELPRIS_RUN_CONFIG"):
    RUN_CONFIG_PATH = Path(os.environ["ELPRIS_RUN_CONFIG"]).resolve()
    RUN_CONFIG = json.loads(RUN_CONFIG_PATH.read_text(encoding="utf-8"))
    _unknown = set(RUN_CONFIG) - set(_RUN_CONFIG_KEYS) - {"out_dir", "comment"}
    assert not _unknown, f"unknown keys in {RUN_CONFIG_PATH}: {sorted(_unknown)}"
    for _key, _name in _RUN_CONFIG_KEYS.items():
        if _key in RUN_CONFIG:
            globals()[_name] = RUN_CONFIG[_key]
    assert CONSUMPTION_SOURCE in CONSUMPTION_PREFIX and LIBRARY_MODE in ("fixed", "rolling")
    assert CENTRING in ("none", "mean", "median")
    MILP_OPTIONS = {"big_m": "hour", "order_constraints": False, "gurobi_params": {}, **MILP_OPTIONS}
    assert set(MILP_OPTIONS) == {"big_m", "order_constraints", "gurobi_params"}
    assert MILP_OPTIONS["big_m"] in ("hour", "hour_scenario")
    FEATURES = feature_list(CONSUMPTION_SOURCE)
    if "out_dir" in RUN_CONFIG:
        OUT_DIR = ML_DIR / RUN_CONFIG["out_dir"]
        FIG_DIR = OUT_DIR / "figures"
        OUT_DIR.mkdir(parents=True, exist_ok=True)
        FIG_DIR.mkdir(exist_ok=True)
        FEATURES_PATH = OUT_DIR / "features.parquet"
        PARAMS_PATH = OUT_DIR / "params_tuned.json"
        DAILY_FORECASTS_PATH = OUT_DIR / "daily_forecasts.parquet"
        RESIDUALS_PATH = OUT_DIR / "residual_library.parquet"
        SCENARIOS_PATH = OUT_DIR / "scenarios_test.npz"
        IMBALANCE_PATH = OUT_DIR / "imbalance_prices_test.parquet"
        OPT_DAYS_DIR = OUT_DIR / "optimization_days"
