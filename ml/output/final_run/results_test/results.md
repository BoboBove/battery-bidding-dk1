# Results, test period

Written by `ml/final/f10_results.py` from the day files in `output/final_run/optimization_days/`.
363 of 363 days have a risk-neutral day file (2024-10-01 to 2025-09-30).
All amounts are DKK, prices DKK/MWh. Seasons: Nov-Feb and Mar-Oct by delivery date.

- Commit of the code in the day files: `42a1033945dad9103a23782bbdb7788c1da3cf7b`
- Hash of the run configuration in the day files: `0ecae1189bcc6f97`
- Uncommitted changes when a day was solved: no
- This file: commit `5787bbbcf4377d2337d5cfa47ba967a676327db0`, configuration `0ecae1189bcc6f97`
- Configuration: `{'comment': 'Configuration of the final run. Read by ml/config.py when ELPRIS_RUN_CONFIG points here. Every value is decided in ml/output/final_run/plan_and_decisions.md, on the validation period only. Three stages: risk-neutral on all days; all six CVaR configurations on every third day; stage3_kappas for both alphas on the remaining days, until stage3_deadline (YYYY-MM-DD, the last day on which a stage 3 day is started). The pre-flight check refuses a value that is not a date.', 'name': 'final', 'out_dir': 'output/final_run', 'seed': 42, 'n_scenarios': 100, 'consumption_source': 'realtime', 'library_start': '2023-07-01', 'library_mode': 'rolling', 'centring': 'none', 'mip_gap': 0.001, 'time_limit': 300, 'time_limit_cvar': 900, 'milp_options': {'big_m': 'hour', 'order_constraints': True, 'gurobi_params': {}}, 'alphas': [0.1, 0.2], 'kappas': [0.25, 0.5, 1.0], 'cvar_day_step': 3, 'fallback_on_bid_check': True, 'stage3_kappas': [0.5, 1.0], 'stage3_deadline': '2026-11-06'}`


## Point forecast and scenarios on these days

| season | days | MAE | RMSE | mean of actual - forecast | coverage 50% | coverage 80% | coverage 90% | CRPS | CRPS / MAE | bias (scenario mean - actual) | width of the 80% interval |
|---|---|---|---|---|---|---|---|---|---|---|---|
| all | 363 | 175.81 | 291.43 | 5.73 | 46.5% | 76.1% | 85.8% | 132.32 | 0.75 | -17.78 | 486.15 |
| Nov-Feb | 120 | 227.16 | 397.74 | 22.34 | 39.3% | 69.3% | 79.3% | 176.71 | 0.78 | -35.24 | 489.57 |
| Mar-Oct | 243 | 150.45 | 220.80 | -2.47 | 50.1% | 79.5% | 89.0% | 110.40 | 0.73 | -9.15 | 484.46 |

Empirical coverage of the central intervals: 10%: 9.7%, 20%: 19.0%, 30%: 28.1%, 40%: 37.0%, 50%: 46.5%, 60%: 56.2%, 70%: 66.1%, 80%: 76.1%, 90%: 85.8%.

Library (rolling, from 2023-07-01, centring none): 456 residual vectors on the first of these days, 818 on the last. Distinct scenarios per day: 82 to 98.

Residuals (actual - forecast) in the library of the last day: mean -9.61, mean absolute value 160.72; hourly mean from -54.67 (hour 13) to 67.80 (hour 19).


## Fallback days

A MILP whose bids failed the consistency check twice (the second time with Gurobi Seed = 1) was replaced by the quantity-only bids of x^EV (preregistration, Amendment 3). A fallback under a CVaR configuration need not satisfy the CVaR constraint. `check failures` also counts MILPs that passed on the second attempt.

| strategy / configuration | MILPs | check failures (MILPs) | largest mismatch (DKK) | fallback days | dates |
|---|---|---|---|---|---|
| S risk-neutral | 363 | 0 | 0.0000 | 0 | - |
| CVaR^max a=0.10 | 363 | 0 | 0.0000 | 0 | - |
| S a=0.10 k=0.25 | 121 | 0 | 0.0000 | 0 | - |
| S a=0.10 k=0.50 | 363 | 0 | 0.0000 | 0 | - |
| S a=0.10 k=1.00 | 363 | 2 | 0.0348 | 1 | 2025-02-12 |
| CVaR^max a=0.20 | 363 | 0 | 0.0000 | 0 | - |
| S a=0.20 k=0.25 | 121 | 0 | 0.0000 | 0 | - |
| S a=0.20 k=0.50 | 363 | 0 | 0.0000 | 0 | - |
| S a=0.20 k=1.00 | 363 | 1 | 0.0109 | 0 | - |

Fallback MILPs in total: 1.


## Realized profit, risk-neutral part

| strategy | total, all | relative to D, all | total, Nov-Feb | relative to D, Nov-Feb | total, Mar-Oct | relative to D, Mar-Oct | mean per day | days with negative profit |
|---|---|---|---|---|---|---|---|---|
| PF | 533,890.6691 | 1.2008 | 134,084.8458 | 1.5144 | 399,805.8232 | 1.1228 | 1,470.7732 | 0 |
| D | 444,625.9880 | 1.0000 | 88,542.0284 | 1.0000 | 356,083.9596 | 1.0000 | 1,224.8650 | 14 |
| EV | 441,176.2787 | 0.9922 | 88,730.8006 | 1.0021 | 352,445.4781 | 0.9898 | 1,215.3616 | 18 |
| S | 441,143.7847 | 0.9922 | 88,783.1451 | 1.0027 | 352,360.6396 | 0.9895 | 1,215.2721 | 18 |

Total deterministic profit: 444,625.99 on 363 days.

| quantity | value |
|---|---|
| sum(S - D) / sum(D) | -0.0078 |
| sum(S - EV) / sum(D) | -0.0001 |
| sum(PF - S) / sum(D) | 0.2086 |
| sum(PF - D) / sum(D) | 0.2008 |
| sum(S - D), DKK | -3,482.2033 |
| sum(EV - D), DKK | -3,449.7093 |
| sum(S - D), DKK, Nov-Feb | 241.1167 |
| sum(PF - D) / sum(D), Nov-Feb | 0.5144 |
| sum(S - D), DKK, Mar-Oct | -3,723.3200 |
| sum(PF - D) / sum(D), Mar-Oct | 0.1228 |

EV and D: the same realized profit on 24 of 363 days; the same schedule hour by hour on 24 of 363 days. Largest |scenario mean - point forecast| over all days and hours: 1.95e+02.


## Diebold-Mariano tests on daily profit

Difference = profit of the first-named minus the second-named, so a negative statistic means the first earns less. Two-sided p-values from the standard normal. `n/a` where the variance estimate is not positive.

| comparison | N | mean difference per day | days > 0 | days < 0 | days = 0 | DM L=0 | p L=0 | DM L=5 | p L=5 | DM L=7 | p L=7 | sign test p |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| S vs D | 363 | -9.5928 | 155 | 185 | 23 | -1.2522 | 0.2105 | -1.0905 | 0.2755 | -0.9738 | 0.3301 | 0.1156 |
| EV vs D | 363 | -9.5033 | 155 | 184 | 24 | -1.2375 | 0.2159 | -1.0768 | 0.2816 | -0.9636 | 0.3352 | 0.1282 |
| S vs EV | 363 | -0.0895 | 7 | 6 | 350 | -0.3418 | 0.7325 | -0.3409 | 0.7332 | -0.3463 | 0.7292 | 1.0000 |
| S vs D, days where the MILP reached the gap | 353 | -12.9512 | 151 | 179 | 23 | -1.7528 | 0.0796 | -1.4904 | 0.1361 | -1.3825 | 0.1668 | 0.1371 |
| S vs D, days where the MILP stopped at the time limit | 10 | 108.9585 | 4 | 6 | 0 | 1.2290 | 0.2191 | n/a | n/a | 6.7745 | 0.0000 | 0.7539 |
| S vs D, Nov-Feb | 120 | 2.0093 | 52 | 59 | 9 | 0.1154 | 0.9081 | 0.1147 | 0.9087 | 0.0986 | 0.9214 | 0.5692 |
| S vs D, Mar-Oct | 243 | -15.3223 | 103 | 126 | 14 | -2.0366 | 0.0417 | -1.5992 | 0.1098 | -1.4889 | 0.1365 | 0.1458 |

Autocorrelation of the daily S - D, lags 1-7: -0.063, +0.063, +0.072, +0.153, -0.066, +0.080, +0.088 (95% band under no autocorrelation: +-0.103).


## In-sample values and solver statistics, risk-neutral MILP

| season | days | VSS = sum(RP - EEV) / sum(D) | upper bound, sum(bound - EEV) / sum(D) | EVPI = sum(WS - RP) / sum(D) | sum VSS (DKK) | days with VSS = 0 | days at the time limit | median gap | 90th percentile gap | largest gap | mean solve time (s) | total solve time (h) |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| all | 363 | 0.0026 | 0.0036 | 0.2715 | 1,163.8771 | 158 | 10 | 0.0009 | 0.0010 | 0.0798 | 61.5690 | 6.2082 |
| Nov-Feb | 120 | 0.0078 | 0.0097 | 0.5349 | 693.8334 | 43 | 10 | 0.0009 | 0.0010 | 0.0798 | 115.8860 | 3.8629 |
| Mar-Oct | 243 | 0.0013 | 0.0020 | 0.2061 | 470.0437 | 115 | 0 | 0.0009 | 0.0010 | 0.0010 | 34.7457 | 2.3453 |

Stopping rule: 0.1% gap or 300 s (risk-neutral) and 900 s (CVaR MILPs). MILP size: 4,800 binaries, 12,096 variables, 31,252 to 31,252 constraints. Repaired days: 0; deviation volume 0.0000 MWh; net imbalance result 0.00.


## Bids of the risk-neutral stochastic strategy

| kind | buy | sell | both sides |
|---|---|---|---|
| always cleared | 2,303 | 1,482 | 3,785 |
| price-dependent | 354 | 22 | 376 |
| no bid | 6,055 | 7,208 | 13,263 |

| side | price-dependent bids | mean quantity (MW) | median share of scenarios accepting | cleared on the actual price |
|---|---|---|---|---|
| buy | 354 | 0.6560 | 0.0200 | 2 |
| sell | 22 | 0.7973 | 0.9900 | 19 |
| both | 376 | 0.6642 | 0.0200 | 21 |

| the days | days |
|---|---|
| bids identical to x^D (quantity-only) | 16 |
| quantity-only, other quantities than x^D | 142 |
| price-dependent bids, cleared position equals x^D | 7 |
| price-dependent bids, cleared position differs from x^D | 198 |

363 days x 24 hours x 2 sides = 17,424 bids. Days with at least one price-dependent bid: 205. A bid is price-dependent if it has a quantity and is accepted in some but not all scenarios (`battery_models.canonical_bids`).


## Battery use

| strategy | days | full cycles per day, all | full cycles per day, Nov-Feb | full cycles per day, Mar-Oct | simultaneous hours, all | simultaneous hours, Nov-Feb | simultaneous hours, Mar-Oct |
|---|---|---|---|---|---|---|---|
| PF | 363 | 2.0038 | 1.5793 | 2.2135 | 247 | 5 | 242 |
| D | 363 | 1.7408 | 1.4689 | 1.8750 | 115 | 8 | 107 |
| EV | 363 | 2.0156 | 1.8550 | 2.0949 | 175 | 11 | 164 |
| S | 363 | 2.0142 | 1.8542 | 2.0933 | 175 | 11 | 164 |

Hours in total: 8,712. Simultaneous hours: charging and discharging both above 1e-6 MW in the same hour.

| strategy | days ending above e_init | energy left above e_init, sum over days (MWh) | the same valued at the day's mean actual price (DKK) | as a share of the strategy's profit |
|---|---|---|---|---|
| PF | 0 | 0.0000 | 0.0000 | 0.0000 |
| D | 0 | 0.0000 | 0.0000 | 0.0000 |
| EV | 0 | 0.0000 | 0.0000 | 0.0000 |
| S | 2 | 1.0000 | 211.7275 | 0.0005 |

The value in the last two columns is an indication only: it prices the stored energy at the mean price of the day it was left on, not at what it could have earned the next day.


## CVaR part, stage 2: every 3. day, all configurations

121 days, kappa in [0.25, 0.5, 1.0]. Deterministic profit on these days: 143,891.09. "Worst 10%" is the mean of the 12 worst days.

### alpha = 0.10

| strategy | total realized profit | ratio to D | ratio to S risk-neutral | mean daily profit | realized CVaR at 0.10 | mean of the 12 worst days | worst day | days with negative profit | mean in-sample CVaR at 0.10 | mean in-sample expected profit |
|---|---|---|---|---|---|---|---|---|---|---|
| D | 143,891.0857 | 1.0000 | 1.0032 | 1,189.1825 | 12.8618 | 11.1277 | -331.3718 | 4 | 305.0407 | 1,063.3772 |
| EV | 143,368.4188 | 0.9964 | 0.9996 | 1,184.8630 | 12.6711 | 10.7349 | -315.7084 | 4 | 288.6822 | 1,099.1150 |
| S risk-neutral | 143,431.4065 | 0.9968 | 1.0000 | 1,185.3835 | 12.6398 | 10.7034 | -315.7084 | 4 | 294.0880 | 1,102.6785 |
| S a=0.10 k=0.25 | 143,124.4729 | 0.9947 | 0.9979 | 1,182.8469 | 19.5331 | 17.6741 | -369.5571 | 3 | 325.0072 | 1,095.1754 |
| S a=0.10 k=0.50 | 141,345.1377 | 0.9823 | 0.9855 | 1,168.1416 | 37.8244 | 36.3942 | -210.3173 | 3 | 355.5336 | 1,079.9887 |
| S a=0.10 k=1.00 | 122,995.1467 | 0.8548 | 0.8575 | 1,016.4888 | -2.6695 | -3.3341 | -149.8889 | 2 | 416.9780 | 946.0531 |

| strategy | time-limit share | median gap | largest gap | mean solve time (s) | fallback days | days repaired | deviation volume (MWh) | net imbalance result | price-dependent bids per day |
|---|---|---|---|---|---|---|---|---|---|
| CVaR^max (reference, not cleared) | 0.0248 | 0.0007 | 0.0042 | 312.3778 | 0 | n/a | n/a | n/a | n/a |
| S a=0.10 k=0.25 | 0.0248 | 0.0008 | 0.0103 | 193.4096 | 0 | 0.0000 | 0.0000 | 0.0000 | 1.3388 |
| S a=0.10 k=0.50 | 0.0248 | 0.0009 | 0.0356 | 210.5838 | 0 | 1.0000 | 0.0841 | -192.8405 | 1.4711 |
| S a=0.10 k=1.00 | 0.1736 | 0.0009 | 0.1904 | 479.8779 | 0 | 2.0000 | 0.1457 | -61.3384 | 2.2066 |

### alpha = 0.20

| strategy | total realized profit | ratio to D | ratio to S risk-neutral | mean daily profit | realized CVaR at 0.20 | mean of the 12 worst days | worst day | days with negative profit | mean in-sample CVaR at 0.20 | mean in-sample expected profit |
|---|---|---|---|---|---|---|---|---|---|---|
| D | 143,891.0857 | 1.0000 | 1.0032 | 1,189.1825 | 142.5840 | 11.1277 | -331.3718 | 4 | 455.4975 | 1,063.3772 |
| EV | 143,368.4188 | 0.9964 | 0.9996 | 1,184.8630 | 168.0351 | 10.7349 | -315.7084 | 4 | 436.9422 | 1,099.1150 |
| S risk-neutral | 143,431.4065 | 0.9968 | 1.0000 | 1,185.3835 | 168.0194 | 10.7034 | -315.7084 | 4 | 441.4385 | 1,102.6785 |
| S a=0.20 k=0.25 | 143,894.4041 | 1.0000 | 1.0032 | 1,189.2100 | 172.4513 | 26.2534 | -311.1423 | 3 | 459.5529 | 1,097.7029 |
| S a=0.20 k=0.50 | 143,045.2907 | 0.9941 | 0.9973 | 1,182.1925 | 172.7909 | 30.0960 | -306.1027 | 3 | 476.9342 | 1,087.4305 |
| S a=0.20 k=1.00 | 131,253.1994 | 0.9122 | 0.9151 | 1,084.7372 | 102.9963 | -7.9838 | -269.2974 | 3 | 512.3086 | 1,006.2269 |

| strategy | time-limit share | median gap | largest gap | mean solve time (s) | fallback days | days repaired | deviation volume (MWh) | net imbalance result | price-dependent bids per day |
|---|---|---|---|---|---|---|---|---|---|
| CVaR^max (reference, not cleared) | 0.0248 | 0.0006 | 2,899.2936 | 233.2671 | 0 | n/a | n/a | n/a | n/a |
| S a=0.20 k=0.25 | 0.0165 | 0.0008 | 0.0019 | 170.0818 | 0 | 0.0000 | 0.0000 | 0.0000 | 1.2893 |
| S a=0.20 k=0.50 | 0.0165 | 0.0009 | 0.0036 | 195.4066 | 0 | 1.0000 | 0.0000 | 0.0000 | 1.4876 |
| S a=0.20 k=1.00 | 0.1570 | 0.0010 | 0.5290 | 394.0877 | 0 | 0.0000 | 0.0000 | 0.0000 | 1.9008 |

### Battery use on these days

| strategy | days | full cycles per day, all | full cycles per day, Nov-Feb | full cycles per day, Mar-Oct | simultaneous hours, all | simultaneous hours, Nov-Feb | simultaneous hours, Mar-Oct |
|---|---|---|---|---|---|---|---|
| PF | 121 | 2.0584 | 1.6635 | 2.2534 | 90 | 5 | 85 |
| D | 121 | 1.7367 | 1.4387 | 1.8839 | 40 | 6 | 34 |
| EV | 121 | 2.0471 | 1.8547 | 2.1420 | 67 | 7 | 60 |
| S | 121 | 2.0437 | 1.8533 | 2.1377 | 66 | 7 | 59 |
| S a=0.10 k=0.25 | 121 | 1.9539 | 1.7684 | 2.0455 | 60 | 8 | 52 |
| S a=0.10 k=0.50 | 121 | 1.8322 | 1.6110 | 1.9414 | 44 | 5 | 39 |
| S a=0.10 k=1.00 | 121 | 1.3915 | 0.9456 | 1.6117 | 11 | 3 | 8 |
| S a=0.20 k=0.25 | 121 | 1.9530 | 1.7626 | 2.0470 | 61 | 7 | 54 |
| S a=0.20 k=0.50 | 121 | 1.8634 | 1.6574 | 1.9651 | 47 | 6 | 41 |
| S a=0.20 k=1.00 | 121 | 1.4847 | 1.1109 | 1.6694 | 18 | 3 | 15 |

### Diebold-Mariano on these days

Lag k in this sequence is 3k calendar days. Descriptive only (many tests).

| comparison | N | mean difference per day | days > 0 | days < 0 | days = 0 | DM L=0 | p L=0 | DM L=5 | p L=5 | DM L=7 | p L=7 | sign test p |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| S a=0.10 k=0.25 vs D | 121 | -6.3356 | 54 | 67 | 0 | -0.5007 | 0.6166 | -0.5472 | 0.5842 | -0.5415 | 0.5882 | 0.2753 |
| S a=0.10 k=0.25 vs S risk-neutral | 121 | -2.5366 | 54 | 66 | 1 | -0.5564 | 0.5779 | -0.8692 | 0.3847 | -1.0052 | 0.3148 | 0.3153 |
| S a=0.10 k=0.50 vs D | 121 | -21.0409 | 52 | 69 | 0 | -1.5950 | 0.1107 | -3.2384 | 0.0012 | -3.6688 | 0.0002 | 0.1455 |
| S a=0.10 k=0.50 vs S risk-neutral | 121 | -17.2419 | 48 | 73 | 0 | -1.9139 | 0.0556 | -2.2377 | 0.0252 | -2.3143 | 0.0207 | 0.0287 |
| S a=0.10 k=1.00 vs D | 121 | -172.6937 | 23 | 97 | 1 | -6.1250 | 0.0000 | -5.4733 | 0.0000 | -5.6909 | 0.0000 | 0.0000 |
| S a=0.10 k=1.00 vs S risk-neutral | 121 | -168.8947 | 27 | 94 | 0 | -5.8035 | 0.0000 | -4.5124 | 0.0000 | -4.3379 | 0.0000 | 0.0000 |
| S a=0.20 k=0.25 vs D | 121 | 0.0274 | 54 | 66 | 1 | 0.0023 | 0.9982 | 0.0024 | 0.9981 | 0.0022 | 0.9982 | 0.3153 |
| S a=0.20 k=0.25 vs S risk-neutral | 121 | 3.8264 | 58 | 62 | 1 | 1.1327 | 0.2573 | 1.3419 | 0.1796 | 1.7778 | 0.0754 | 0.7843 |
| S a=0.20 k=0.50 vs D | 121 | -6.9900 | 49 | 71 | 1 | -0.6445 | 0.5193 | -0.8476 | 0.3967 | -0.8180 | 0.4134 | 0.0548 |
| S a=0.20 k=0.50 vs S risk-neutral | 121 | -3.1910 | 54 | 67 | 0 | -0.5528 | 0.5804 | -0.6343 | 0.5259 | -0.7675 | 0.4428 | 0.2753 |
| S a=0.20 k=1.00 vs D | 121 | -104.4453 | 32 | 88 | 1 | -4.4311 | 0.0000 | -4.4227 | 0.0000 | -4.8120 | 0.0000 | 0.0000 |
| S a=0.20 k=1.00 vs S risk-neutral | 121 | -100.6463 | 39 | 82 | 0 | -4.1800 | 0.0000 | -3.3486 | 0.0008 | -3.2566 | 0.0011 | 0.0001 |

CVaR MILPs behind these tables: 968; at the time limit: 56; solve time 73.6 h.


## CVaR part, stages 2 and 3: all 363 days, kappa in [0.5, 1.0]

363 days, kappa in [0.5, 1.0]. Deterministic profit on these days: 444,625.99. "Worst 10%" is the mean of the 36 worst days.

### alpha = 0.10

| strategy | total realized profit | ratio to D | ratio to S risk-neutral | mean daily profit | realized CVaR at 0.10 | mean of the 36 worst days | worst day | days with negative profit | mean in-sample CVaR at 0.10 | mean in-sample expected profit |
|---|---|---|---|---|---|---|---|---|---|---|
| D | 444,625.9880 | 1.0000 | 1.0079 | 1,224.8650 | -41.4900 | -43.2373 | -658.6382 | 14 | 326.6807 | 1,087.3952 |
| EV | 441,176.2787 | 0.9922 | 1.0001 | 1,215.3616 | -71.2485 | -73.4656 | -648.4138 | 18 | 309.9855 | 1,120.6400 |
| S risk-neutral | 441,143.7847 | 0.9922 | 1.0000 | 1,215.2721 | -71.3481 | -73.5659 | -648.4138 | 18 | 316.1881 | 1,123.8463 |
| S a=0.10 k=0.50 | 436,162.4533 | 0.9810 | 0.9887 | 1,201.5495 | -34.9764 | -36.8083 | -617.8769 | 16 | 379.9684 | 1,101.0299 |
| S a=0.10 k=1.00 | 384,272.2916 | 0.8643 | 0.8711 | 1,058.6014 | -31.8958 | -32.7155 | -429.5669 | 12 | 442.8557 | 974.0251 |

| strategy | time-limit share | median gap | largest gap | mean solve time (s) | fallback days | days repaired | deviation volume (MWh) | net imbalance result | price-dependent bids per day |
|---|---|---|---|---|---|---|---|---|---|
| CVaR^max (reference, not cleared) | 0.0275 | 0.0006 | 0.0956 | 311.0625 | 0 | n/a | n/a | n/a | n/a |
| S a=0.10 k=0.50 | 0.0138 | 0.0008 | 0.0356 | 185.1055 | 0 | 1.0000 | 0.0841 | -192.8405 | 1.3967 |
| S a=0.10 k=1.00 | 0.1736 | 0.0010 | 0.2369 | 456.0101 | 1 | 5.0000 | 0.1457 | -61.3488 | 2.0551 |

### alpha = 0.20

| strategy | total realized profit | ratio to D | ratio to S risk-neutral | mean daily profit | realized CVaR at 0.20 | mean of the 36 worst days | worst day | days with negative profit | mean in-sample CVaR at 0.20 | mean in-sample expected profit |
|---|---|---|---|---|---|---|---|---|---|---|
| D | 444,625.9880 | 1.0000 | 1.0079 | 1,224.8650 | 134.6751 | -43.2373 | -658.6382 | 14 | 479.2242 | 1,087.3952 |
| EV | 441,176.2787 | 0.9922 | 1.0001 | 1,215.3616 | 129.0185 | -73.4656 | -648.4138 | 18 | 461.4424 | 1,120.6400 |
| S risk-neutral | 441,143.7847 | 0.9922 | 1.0000 | 1,215.2721 | 128.9995 | -73.5659 | -648.4138 | 18 | 466.2653 | 1,123.8463 |
| S a=0.20 k=0.50 | 439,840.9445 | 0.9892 | 0.9970 | 1,211.6830 | 139.3277 | -45.9854 | -613.7230 | 18 | 503.5778 | 1,109.0570 |
| S a=0.20 k=1.00 | 410,221.0942 | 0.9226 | 0.9299 | 1,130.0857 | 116.3963 | -18.3165 | -559.1575 | 10 | 540.5239 | 1,030.7770 |

| strategy | time-limit share | median gap | largest gap | mean solve time (s) | fallback days | days repaired | deviation volume (MWh) | net imbalance result | price-dependent bids per day |
|---|---|---|---|---|---|---|---|---|---|
| CVaR^max (reference, not cleared) | 0.0248 | 0.0007 | 2,899.2936 | 235.2865 | 0 | n/a | n/a | n/a | n/a |
| S a=0.20 k=0.50 | 0.0220 | 0.0008 | 0.0139 | 169.5677 | 0 | 1.0000 | 0.0000 | 0.0000 | 1.3416 |
| S a=0.20 k=1.00 | 0.1157 | 0.0009 | 1.9646 | 379.2274 | 0 | 2.0000 | 0.0426 | -52.1810 | 1.8072 |

### Battery use on these days

| strategy | days | full cycles per day, all | full cycles per day, Nov-Feb | full cycles per day, Mar-Oct | simultaneous hours, all | simultaneous hours, Nov-Feb | simultaneous hours, Mar-Oct |
|---|---|---|---|---|---|---|---|
| PF | 363 | 2.0038 | 1.5793 | 2.2135 | 247 | 5 | 242 |
| D | 363 | 1.7408 | 1.4689 | 1.8750 | 115 | 8 | 107 |
| EV | 363 | 2.0156 | 1.8550 | 2.0949 | 175 | 11 | 164 |
| S | 363 | 2.0142 | 1.8542 | 2.0933 | 175 | 11 | 164 |
| S a=0.10 k=0.50 | 363 | 1.8107 | 1.6321 | 1.8989 | 120 | 10 | 110 |
| S a=0.10 k=1.00 | 363 | 1.3761 | 1.0009 | 1.5614 | 15 | 4 | 11 |
| S a=0.20 k=0.50 | 363 | 1.8428 | 1.6718 | 1.9272 | 127 | 10 | 117 |
| S a=0.20 k=1.00 | 363 | 1.4685 | 1.1549 | 1.6233 | 28 | 4 | 24 |

### Diebold-Mariano on these days

Lag k in this sequence is k days. Descriptive only (many tests).

| comparison | N | mean difference per day | days > 0 | days < 0 | days = 0 | DM L=0 | p L=0 | DM L=5 | p L=5 | DM L=7 | p L=7 | sign test p |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| S a=0.10 k=0.50 vs D | 363 | -23.3155 | 144 | 217 | 2 | -3.2642 | 0.0011 | -2.7025 | 0.0069 | -2.5957 | 0.0094 | 0.0001 |
| S a=0.10 k=0.50 vs S risk-neutral | 363 | -13.7227 | 154 | 207 | 2 | -2.8101 | 0.0050 | -2.2568 | 0.0240 | -2.3312 | 0.0197 | 0.0061 |
| S a=0.10 k=1.00 vs D | 363 | -166.2636 | 69 | 292 | 2 | -10.6320 | 0.0000 | -7.7592 | 0.0000 | -7.1572 | 0.0000 | 0.0000 |
| S a=0.10 k=1.00 vs S risk-neutral | 363 | -156.6708 | 83 | 278 | 2 | -9.3880 | 0.0000 | -6.7996 | 0.0000 | -6.2660 | 0.0000 | 0.0000 |
| S a=0.20 k=0.50 vs D | 363 | -13.1819 | 147 | 211 | 5 | -2.0060 | 0.0449 | -1.7383 | 0.0822 | -1.6219 | 0.1048 | 0.0008 |
| S a=0.20 k=0.50 vs S risk-neutral | 363 | -3.5891 | 169 | 189 | 5 | -0.9597 | 0.3372 | -0.7553 | 0.4501 | -0.7513 | 0.4525 | 0.3153 |
| S a=0.20 k=1.00 vs D | 363 | -94.7793 | 97 | 263 | 3 | -7.5279 | 0.0000 | -5.6482 | 0.0000 | -5.1108 | 0.0000 | 0.0000 |
| S a=0.20 k=1.00 vs S risk-neutral | 363 | -85.1865 | 119 | 241 | 3 | -6.3663 | 0.0000 | -4.7716 | 0.0000 | -4.3909 | 0.0000 | 0.0000 |

CVaR MILPs behind these tables: 2178; at the time limit: 137; solve time 174.9 h.


## Figures

`figures/cumulative_profit`: cumulative realized profit, and cumulative S - D below.

| line | earned, all | earned, Nov-Feb | earned, Mar-Oct |
|---|---|---|---|
| PF | 533,890.67 | 134,084.85 | 399,805.82 |
| D | 444,625.99 | 88,542.03 | 356,083.96 |
| S | 441,143.78 | 88,783.15 | 352,360.64 |
| S - D | -3,482.20 | 241.12 | -3,723.32 |

`figures/daily_profit_by_strategy`: realized daily profit on the 121 CVaR days. Box from the 25th to the 75th percentile, line at the median, whiskers at the 5th and 95th percentile, no outlier dots.

| strategy | N | mean | median | 5th pct | 25th pct | 75th pct | 95th pct | mean of the 12 worst days | worst day | days below 0 |
|---|---|---|---|---|---|---|---|---|---|---|
| Perfect foresight | 121 | 1,414.16 | 1,238.37 | 316.59 | 682.28 | 2,037.75 | 2,815.07 | 302.56 | 189.99 | 0 |
| D | 121 | 1,189.18 | 1,132.29 | 73.99 | 505.76 | 1,769.45 | 2,608.98 | 11.13 | -331.37 | 4 |
| S risk-neutral | 121 | 1,185.38 | 1,065.53 | 51.78 | 549.43 | 1,764.51 | 2,600.32 | 10.70 | -315.71 | 4 |
| CVaR, alpha = 0.10, kappa = 0.25 | 121 | 1,182.85 | 1,070.82 | 54.36 | 529.51 | 1,798.09 | 2,602.76 | 17.67 | -369.56 | 3 |
| CVaR, alpha = 0.10, kappa = 0.5 | 121 | 1,168.14 | 1,055.21 | 97.71 | 506.39 | 1,734.26 | 2,590.60 | 36.39 | -210.32 | 3 |
| CVaR, alpha = 0.10, kappa = 1 | 121 | 1,016.49 | 951.78 | 0.00 | 313.07 | 1,625.99 | 2,411.40 | -3.33 | -149.89 | 2 |
| CVaR, alpha = 0.20, kappa = 0.25 | 121 | 1,189.21 | 1,063.05 | 52.67 | 537.03 | 1,797.48 | 2,599.36 | 26.25 | -311.14 | 3 |
| CVaR, alpha = 0.20, kappa = 0.5 | 121 | 1,182.19 | 1,062.28 | 71.84 | 514.17 | 1,758.83 | 2,598.27 | 30.10 | -306.10 | 3 |
| CVaR, alpha = 0.20, kappa = 1 | 121 | 1,084.74 | 958.31 | 5.83 | 379.02 | 1,659.90 | 2,589.69 | -7.98 | -269.30 | 3 |

`figures/risk_return_frontier`: mean daily profit against CVaR, in-sample (mean over days of the CVaR over the day's scenario profits) and realized (Rockafellar-Uryasev CVaR over the days).

| alpha | row | point | CVaR | mean profit |
|---|---|---|---|---|
| 0.10 | in-sample | S, kappa = 0 | 294.09 | 1,102.68 |
| 0.10 | in-sample | S, kappa = 0.25 | 325.01 | 1,095.18 |
| 0.10 | in-sample | S, kappa = 0.5 | 355.53 | 1,079.99 |
| 0.10 | in-sample | S, kappa = 1 | 416.98 | 946.05 |
| 0.10 | in-sample | D | 305.04 | 1,063.38 |
| 0.10 | realized | S, kappa = 0 | 12.64 | 1,185.38 |
| 0.10 | realized | S, kappa = 0.25 | 19.53 | 1,182.85 |
| 0.10 | realized | S, kappa = 0.5 | 37.82 | 1,168.14 |
| 0.10 | realized | S, kappa = 1 | -2.67 | 1,016.49 |
| 0.10 | realized | D | 12.86 | 1,189.18 |
| 0.20 | in-sample | S, kappa = 0 | 441.44 | 1,102.68 |
| 0.20 | in-sample | S, kappa = 0.25 | 459.55 | 1,097.70 |
| 0.20 | in-sample | S, kappa = 0.5 | 476.93 | 1,087.43 |
| 0.20 | in-sample | S, kappa = 1 | 512.31 | 1,006.23 |
| 0.20 | in-sample | D | 455.50 | 1,063.38 |
| 0.20 | realized | S, kappa = 0 | 168.02 | 1,185.38 |
| 0.20 | realized | S, kappa = 0.25 | 172.45 | 1,189.21 |
| 0.20 | realized | S, kappa = 0.5 | 172.79 | 1,182.19 |
| 0.20 | realized | S, kappa = 1 | 103.00 | 1,084.74 |
| 0.20 | realized | D | 142.58 | 1,189.18 |
