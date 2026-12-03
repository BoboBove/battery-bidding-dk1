### Solver pilot on validation days

Written by `ml/final/f09_solver_pilot.py`. 12 of 12 pilot days: 2024-01-12, 2024-02-04, 2024-02-26, 2024-03-20, 2024-04-13, 2024-05-06, 2024-05-28, 2024-06-20, 2024-07-13, 2024-08-05, 2024-08-27, 2024-09-19.
Scenarios: `scenarios_val.npz`. Gap target 0.1%. Objectives in DKK, times in seconds on this PC. A
status `optimal` means the 0.1% gap was reached. No bid was cleared against actual prices.

#### Risk-neutral MILP at 300, 900 and 1800 s

| date | status 300 | gap 300 | time 300 | objective 300 | status 900 | gap 900 | time 900 | objective 900 | status 1800 | gap 1800 | time 1800 | objective 1800 | bids changed 300 to 900 | bids changed 900 to 1800 |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 2024-01-12 | time_limit | 15.822% | 300 | 325.30 | optimal | 0.097% | 783 | 325.30 | optimal | 0.097% | 783 | 325.30 | 0 | 0 |
| 2024-02-04 | time_limit | 5.121% | 300 | 477.67 | time_limit | 2.374% | 900 | 477.75 | optimal | 0.094% | 1395 | 477.75 | 4 | 0 |
| 2024-02-26 | time_limit | 10.790% | 300 | 370.02 | time_limit | 0.217% | 900 | 370.02 | optimal | 0.051% | 913 | 370.02 | 0 | 0 |
| 2024-03-20 | optimal | 0.088% | 163 | 495.53 | optimal | 0.088% | 163 | 495.53 | optimal | 0.088% | 163 | 495.53 | 0 | 0 |
| 2024-04-13 | time_limit | 4.403% | 300 | 380.47 | time_limit | 3.313% | 900 | 380.47 | time_limit | 3.313% | 1800 | 380.47 | 0 | 0 |
| 2024-05-06 | optimal | 0.082% | 65 | 805.77 | optimal | 0.082% | 65 | 805.77 | optimal | 0.082% | 65 | 805.77 | 0 | 0 |
| 2024-05-28 | optimal | 0.099% | 23 | 921.92 | optimal | 0.099% | 23 | 921.92 | optimal | 0.099% | 23 | 921.92 | 0 | 0 |
| 2024-06-20 | time_limit | 2.430% | 300 | 816.93 | time_limit | 0.925% | 900 | 816.93 | optimal | 0.090% | 1653 | 816.93 | 0 | 0 |
| 2024-07-13 | optimal | 0.096% | 124 | 774.89 | optimal | 0.096% | 124 | 774.89 | optimal | 0.096% | 124 | 774.89 | 0 | 0 |
| 2024-08-05 | optimal | 0.081% | 51 | 1,161.03 | optimal | 0.081% | 51 | 1,161.03 | optimal | 0.081% | 51 | 1,161.03 | 0 | 0 |
| 2024-08-27 | optimal | 0.079% | 28 | 1,180.88 | optimal | 0.079% | 28 | 1,180.88 | optimal | 0.079% | 28 | 1,180.88 | 0 | 0 |
| 2024-09-19 | optimal | 0.098% | 12 | 1,424.61 | optimal | 0.098% | 12 | 1,424.61 | optimal | 0.098% | 12 | 1,424.61 | 0 | 0 |

| limit (s) | days at the gap | days at the limit | median gap | largest gap | total solve time (s) | mean solve time (s) | sum of in-sample objectives | against 1800 s | sum of bounds | days with changed bids from the previous limit | changed hourly bids (of 48 per day) |
|---|---|---|---|---|---|---|---|---|---|---|---|
| 300 | 7 | 5 | 0.099% | 15.822% | 1,965.73 | 163.81 | 9,135.02 | -0.001% | 9,293.52 | 0 | 0 |
| 900 | 8 | 4 | 0.098% | 3.313% | 4,848.62 | 404.05 | 9,135.10 | -0.000% | 9,173.76 | 1 | 4 |
| 1,800 | 11 | 1 | 0.092% | 3.313% | 7,008.77 | 584.06 | 9,135.10 | 0.000% | 9,155.43 | 0 | 0 |

Rule (pre-registered): the smallest limit whose summed in-sample objective is within 0.1% of the 1800 s value. **Risk-neutral: 300 s.**

#### CVaR part, alpha = 0.1, kappa = 1 (12 days)

CVaR^max (objective: the CVaR):

| date | status 300 | gap 300 | time 300 | objective 300 | status 900 | gap 900 | time 900 | objective 900 | status 1800 | gap 1800 | time 1800 | objective 1800 |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 2024-01-12 | time_limit | inf | 300 | 0.00 | optimal | 0.000% | 304 | 0.00 | optimal | 0.000% | 304 | 0.00 |
| 2024-02-04 | time_limit | inf | 300 | 0.00 | time_limit | inf | 900 | 0.00 | time_limit | 374949.654% | 1800 | 0.00 |
| 2024-02-26 | time_limit | inf | 300 | 0.00 | time_limit | 5637449.933% | 900 | 0.00 | time_limit | 1878894.669% | 1800 | 0.00 |
| 2024-03-20 | time_limit | inf | 300 | 0.00 | time_limit | 2299232.721% | 900 | 0.00 | time_limit | 1183092.631% | 1800 | 0.00 |
| 2024-04-13 | time_limit | inf | 300 | 0.00 | time_limit | 56922306.991% | 900 | 0.00 | time_limit | 43168157.958% | 1800 | 0.00 |
| 2024-05-06 | time_limit | 0.960% | 300 | 366.12 | optimal | 0.070% | 429 | 367.42 | optimal | 0.070% | 429 | 367.42 |
| 2024-05-28 | optimal | 0.089% | 182 | 382.46 | optimal | 0.089% | 182 | 382.46 | optimal | 0.089% | 182 | 382.46 |
| 2024-06-20 | time_limit | 52.359% | 300 | 146.67 | time_limit | 3.331% | 900 | 156.37 | time_limit | 2.160% | 1800 | 158.16 |
| 2024-07-13 | time_limit | 34.859% | 300 | 78.66 | time_limit | 23.243% | 900 | 79.07 | time_limit | 19.451% | 1800 | 79.07 |
| 2024-08-05 | time_limit | 8.449% | 300 | 550.91 | optimal | 0.078% | 819 | 551.08 | optimal | 0.078% | 819 | 551.08 |
| 2024-08-27 | optimal | 0.093% | 59 | 525.98 | optimal | 0.093% | 59 | 525.98 | optimal | 0.093% | 59 | 525.98 |
| 2024-09-19 | optimal | 0.097% | 224 | 579.79 | optimal | 0.097% | 224 | 579.79 | optimal | 0.097% | 224 | 579.79 |

| limit (s) | days at the gap | days at the limit | median gap | largest gap | total solve time (s) | mean solve time (s) | sum of objectives | against 1800 s |
|---|---|---|---|---|---|---|---|---|
| 300 | 3 | 9 | 43.609% | inf | 3,165.80 | 263.82 | 2,630.60 | -0.506% |
| 900 | 6 | 6 | 1.714% | inf | 7,417.88 | 618.16 | 2,642.18 | -0.068% |
| 1,800 | 6 | 6 | 1.129% | 43168157.958% | 12,817.80 | 1,068.15 | 2,643.97 | 0.000% |

CVaR-constrained MILP (objective: expected profit):

| date | status 900 | gap 900 | time 900 | objective 900 | threshold 900 | status 1800 | gap 1800 | time 1800 | objective 1800 | threshold 1800 |
|---|---|---|---|---|---|---|---|---|---|---|
| 2024-01-12 | optimal | 0.000% | 621 | 58.79 | 0.00 | optimal | 0.000% | 621 | 58.79 | 0.00 |
| 2024-02-04 | time_limit | 472.072% | 900 | 58.51 | 0.00 | time_limit | 342.843% | 1800 | 57.48 | 0.00 |
| 2024-02-26 | time_limit | 421.485% | 900 | 15.21 | 0.00 | time_limit | 96.373% | 1800 | 15.22 | -0.00 |
| 2024-03-20 | time_limit | 332.430% | 900 | 44.67 | -0.00 | optimal | 0.035% | 1198 | 44.67 | -0.00 |
| 2024-04-13 | time_limit | 596.328% | 900 | 57.99 | 0.00 | time_limit | 197.814% | 1800 | 57.99 | 0.00 |
| 2024-05-06 | optimal | 0.061% | 639 | 706.79 | 367.42 | optimal | 0.061% | 639 | 706.79 | 367.42 |
| 2024-05-28 | optimal | 0.005% | 622 | 834.84 | 382.46 | optimal | 0.005% | 622 | 834.84 | 382.46 |
| 2024-06-20 | time_limit | 36.128% | 900 | 570.02 | 156.37 | optimal | 0.082% | 1373 | 545.11 | 158.16 |
| 2024-07-13 | time_limit | 15.993% | 900 | 527.13 | 79.07 | time_limit | 8.285% | 1800 | 527.16 | 79.07 |
| 2024-08-05 | optimal | 0.000% | 771 | 983.52 | 551.08 | optimal | 0.000% | 771 | 983.52 | 551.08 |
| 2024-08-27 | optimal | 0.000% | 140 | 1,045.69 | 525.98 | optimal | 0.000% | 140 | 1,045.69 | 525.98 |
| 2024-09-19 | optimal | 0.088% | 732 | 1,238.28 | 579.79 | optimal | 0.088% | 732 | 1,238.28 | 579.79 |

| limit (s) | days at the gap | days at the limit | median gap | largest gap | total solve time (s) | mean solve time (s) | sum of objectives | against 1800 s |
|---|---|---|---|---|---|---|---|---|
| 900 | 6 | 6 | 8.041% | 596.328% | 8,926.70 | 743.89 | 6,141.45 | 0.424% |
| 1,800 | 8 | 4 | 0.072% | 342.843% | 13,297.62 | 1,108.13 | 6,115.53 | 0.000% |

Rule applied to the CVaR^max objective: **900 s.** The objective of the constrained problem is not comparable across limits when its threshold moves with CVaR^max.

| limit (s) | CVaR^max, mean time (s) | constrained, mean time (s) | both, mean time per day (s) |
|---|---|---|---|
| 900 | 618.16 | 743.89 | 1,362.05 |
| 1,800 | 1,068.15 | 1,108.13 | 2,176.28 |

#### Formulation changes, risk-neutral MILP at 300 s

| model | days | days at the gap | total solve time (s) | time against unchanged | sum of objectives | sum of bounds | median gap | largest gap | rule 1 | rule 2 | rule 3 | proposed |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| unchanged (v1 formulation, Gurobi defaults) | 12 | 7 | 1,965.73 |  | 9,135.02 | 9,293.52 | 0.099% | 15.822% |  |  |  |  |
| big-M per hour and scenario | 12 | 7 | 1,877.56 | -4.5% | 9,135.02 | 9,284.09 | 0.100% | 12.284% | yes | yes | no | no |
| ordering constraints | 12 | 12 | 1,076.87 | -45.2% | 9,134.51 | 9,140.96 | 0.076% | 0.100% | yes | yes | yes | yes |
| big-M and ordering | 12 | 12 | 1,106.80 | -43.7% | 9,134.60 | 9,141.59 | 0.086% | 0.100% | yes | yes | yes | yes |
| MIPFocus 1 | 12 | 6 | 2,327.46 | +18.4% | 9,135.16 | 9,440.87 | 0.760% | 35.996% | yes | yes | no | no |
| MIPFocus 2 | 12 | 10 | 1,583.18 | -19.5% | 9,134.63 | 9,156.28 | 0.091% | 3.914% | yes | yes | yes | yes |
| MIPFocus 3 | 12 | 10 | 1,611.70 | -18.0% | 9,134.95 | 9,143.30 | 0.094% | 0.257% | yes | yes | yes | yes |

Rule 1: where both models reach the gap, the objectives differ by at most 0.1%. Rule 2: on no day is the objective more than 0.1% below the unchanged model. Rule 3: total solve time at least 10% lower.

Per day: status, solve time, objective, and how many of the 48 hourly bids differ from the unchanged model.

| date | unchanged | big-M per hour and scenario | ordering constraints | big-M and ordering | MIPFocus 1 | MIPFocus 2 | MIPFocus 3 |
|---|---|---|---|---|---|---|---|
| 2024-01-12 | time_li 300 s 325.30 | time_li 300 s 325.30 (0 bids differ) | optimal 134 s 325.30 (0 bids differ) | optimal 144 s 325.30 (0 bids differ) | time_li 300 s 325.30 (0 bids differ) | time_li 300 s 325.30 (0 bids differ) | time_li 300 s 325.30 (0 bids differ) |
| 2024-02-04 | time_li 300 s 477.67 | time_li 300 s 477.67 (0 bids differ) | optimal 186 s 477.67 (0 bids differ) | optimal 183 s 477.63 (1 bids differ) | time_li 300 s 477.75 (4 bids differ) | optimal 218 s 477.63 (1 bids differ) | optimal 218 s 477.59 (1 bids differ) |
| 2024-02-26 | time_li 300 s 370.02 | time_li 300 s 370.02 (0 bids differ) | optimal 160 s 370.02 (1 bids differ) | optimal 148 s 370.02 (0 bids differ) | time_li 300 s 370.02 (0 bids differ) | time_li 300 s 370.02 (0 bids differ) | time_li 300 s 370.02 (0 bids differ) |
| 2024-03-20 | optimal 163 s 495.53 | optimal 148 s 495.53 (0 bids differ) | optimal 75 s 495.53 (0 bids differ) | optimal 77 s 495.53 (0 bids differ) | time_li 300 s 495.53 (0 bids differ) | optimal 105 s 495.53 (0 bids differ) | optimal 119 s 495.53 (0 bids differ) |
| 2024-04-13 | time_li 300 s 380.47 | time_li 300 s 380.47 (0 bids differ) | optimal 226 s 380.47 (0 bids differ) | optimal 243 s 380.47 (0 bids differ) | time_li 300 s 380.47 (0 bids differ) | optimal 254 s 380.47 (0 bids differ) | optimal 294 s 380.47 (0 bids differ) |
| 2024-05-06 | optimal 65 s 805.77 | optimal 44 s 805.77 (0 bids differ) | optimal 31 s 805.66 (3 bids differ) | optimal 34 s 805.74 (2 bids differ) | optimal 112 s 805.77 (0 bids differ) | optimal 39 s 805.74 (2 bids differ) | optimal 65 s 805.74 (2 bids differ) |
| 2024-05-28 | optimal 23 s 921.92 | optimal 22 s 921.92 (0 bids differ) | optimal 17 s 921.92 (0 bids differ) | optimal 16 s 921.92 (0 bids differ) | optimal 25 s 921.92 (0 bids differ) | optimal 21 s 921.92 (0 bids differ) | optimal 22 s 921.92 (0 bids differ) |
| 2024-06-20 | time_li 300 s 816.93 | time_li 300 s 816.93 (0 bids differ) | optimal 151 s 816.90 (2 bids differ) | optimal 160 s 816.93 (0 bids differ) | time_li 300 s 816.93 (0 bids differ) | optimal 199 s 816.93 (0 bids differ) | optimal 150 s 816.93 (0 bids differ) |
| 2024-07-13 | optimal 124 s 774.89 | optimal 72 s 774.89 (0 bids differ) | optimal 37 s 774.89 (0 bids differ) | optimal 42 s 774.89 (0 bids differ) | optimal 280 s 774.89 (0 bids differ) | optimal 61 s 774.54 (1 bids differ) | optimal 54 s 774.89 (0 bids differ) |
| 2024-08-05 | optimal 51 s 1,161.03 | optimal 55 s 1,161.03 (0 bids differ) | optimal 37 s 1,160.65 (3 bids differ) | optimal 32 s 1,160.67 (2 bids differ) | optimal 65 s 1,161.08 (1 bids differ) | optimal 47 s 1,161.04 (2 bids differ) | optimal 42 s 1,161.06 (1 bids differ) |
| 2024-08-27 | optimal 28 s 1,180.88 | optimal 24 s 1,180.88 (0 bids differ) | optimal 15 s 1,180.88 (0 bids differ) | optimal 17 s 1,180.88 (0 bids differ) | optimal 32 s 1,180.88 (0 bids differ) | optimal 27 s 1,180.88 (0 bids differ) | optimal 30 s 1,180.88 (0 bids differ) |
| 2024-09-19 | optimal 12 s 1,424.61 | optimal 11 s 1,424.61 (0 bids differ) | optimal 8 s 1,424.61 (0 bids differ) | optimal 9 s 1,424.61 (0 bids differ) | optimal 13 s 1,424.61 (0 bids differ) | optimal 14 s 1,424.61 (0 bids differ) | optimal 18 s 1,424.61 (0 bids differ) |

#### Supplementary: the CVaR part with the ordering constraints (12 days)

Not in the pre-registration; run after the variants showed what the ordering constraints do for the risk-neutral MILP. Same days, alpha and kappa, at 300 and 900 s, next to the unchanged model.

| problem | model | limit (s) | days | days at the gap | median gap | largest gap | mean solve time (s) | sum of objectives |
|---|---|---|---|---|---|---|---|---|
| CVaRmax | unchanged | 300 | 12 | 3 | 43.609% | inf | 263.82 | 2,630.60 |
| CVaRmax | unchanged | 900 | 12 | 6 | 1.714% | inf | 618.16 | 2,642.18 |
| CVaRmax | unchanged | 1,800 | 12 | 6 | 1.129% | 43168157.958% | 1,068.15 | 2,643.97 |
| CVaRmax | ordering constraints | 300 | 12 | 7 | 0.094% | inf | 220.97 | 2,634.06 |
| CVaRmax | ordering constraints | 900 | 12 | 12 | 0.009% | 0.100% | 320.02 | 2,643.57 |
| CVaR | unchanged | 900 | 12 | 6 | 8.041% | 596.328% | 743.89 | 6,141.45 |
| CVaR | unchanged | 1,800 | 12 | 8 | 0.072% | 342.843% | 1,108.13 | 6,115.53 |
| CVaR | ordering constraints | 300 | 12 | 5 | 0.472% | 37632051.907% | 250.61 | 6,169.46 |
| CVaR | ordering constraints | 900 | 12 | 10 | 0.085% | 37632051.907% | 420.04 | 6,086.77 |

Per day with the ordering constraints: status, solve time, objective, gap.

| date | CVaRmax 300 | CVaRmax 900 | CVaR 300 | CVaR 900 |
|---|---|---|---|---|
| 2024-01-12 | optimal 91 s 0.00 gap 0.000% | optimal 91 s 0.00 gap 0.000% | optimal 133 s 58.79 gap 0.000% | optimal 133 s 58.79 gap 0.000% |
| 2024-02-04 | time_li 300 s 0.00 gap inf | optimal 452 s 0.00 gap 0.000% | time_li 300 s 43.31 gap 452.311% | optimal 349 s 58.51 gap 0.000% |
| 2024-02-26 | time_li 300 s 0.00 gap inf | optimal 409 s 0.00 gap 0.000% | time_li 300 s 15.21 gap 125.379% | optimal 673 s 15.21 gap 0.051% |
| 2024-03-20 | time_li 300 s 0.00 gap 44122.155% | optimal 466 s 0.00 gap 0.000% | time_li 300 s 0.00 gap 37632051.907% | time_li 900 s 0.00 gap 37632051.907% |
| 2024-04-13 | time_li 300 s 0.00 gap inf | optimal 504 s 0.00 gap 0.000% | time_li 300 s 50.37 gap 310.286% | time_li 900 s 57.99 gap 1.909% |
| 2024-05-06 | optimal 239 s 367.32 gap 0.033% | optimal 239 s 367.32 gap 0.033% | optimal 117 s 707.26 gap 0.075% | optimal 117 s 707.26 gap 0.075% |
| 2024-05-28 | optimal 225 s 382.46 gap 0.099% | optimal 225 s 382.46 gap 0.099% | time_li 300 s 834.84 gap 0.243% | optimal 306 s 834.84 gap 0.083% |
| 2024-06-20 | optimal 246 s 158.16 gap 0.000% | optimal 246 s 158.16 gap 0.000% | optimal 242 s 545.11 gap 0.100% | optimal 242 s 545.11 gap 0.100% |
| 2024-07-13 | time_li 300 s 69.56 gap 83.940% | optimal 858 s 79.07 gap 0.100% | optimal 224 s 632.63 gap 0.022% | optimal 255 s 527.13 gap 0.000% |
| 2024-08-05 | optimal 192 s 550.91 gap 0.088% | optimal 192 s 550.91 gap 0.088% | time_li 300 s 993.39 gap 4.094% | optimal 664 s 993.39 gap 0.100% |
| 2024-08-27 | optimal 86 s 525.98 gap 0.018% | optimal 86 s 525.98 gap 0.018% | time_li 300 s 1,045.69 gap 0.702% | optimal 310 s 1,045.69 gap 0.089% |
| 2024-09-19 | optimal 73 s 579.66 gap 0.072% | optimal 73 s 579.66 gap 0.072% | optimal 191 s 1,242.86 gap 0.086% | optimal 191 s 1,242.86 gap 0.086% |
