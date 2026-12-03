# Recentred scenarios: summary of the finished days

Scenarios shifted per day and hour so that the scenario mean equals the point forecast (variant A).
Same model, time limit (300 s), gap (0.1%) and MIP start as the original run.

**363 finished days**, 2024-10-01 to 2025-09-30, read from `C:\Users\Alex\Desktop\elpris_run\ml\output\diagnostics\optimization_days_demeaned`. All comparisons below are on
these days only. This file is rewritten every time `16_demeaned_summary.py` runs.

## Realized profit

| strategy | total profit DKK | relative to D | mean per day | negative days |
|---|---|---|---|---|
| D | 443,517.8224 | 1.0000 | 1,221.8122 | 14 |
| EV recentred | 443,517.8224 | 1.0000 | 1,221.8122 | 14 |
| S recentred | 442,416.7518 | 0.9975 | 1,218.7789 | 15 |
| EV original | 431,632.6400 | 0.9732 | 1,189.0706 | 23 |
| S original | 431,150.6638 | 0.9721 | 1,187.7429 | 24 |
| PF | 533,890.6691 | 1.2038 | 1,470.7732 | 0 |

| season | days | D | S recentred / D | S original / D |
|---|---|---|---|---|
| all | 363 | 443,517.8224 | 0.9975 | 0.9721 |
| Nov-Feb | 120 | 86,346.9306 | 0.9900 | 0.8920 |
| Mar-Oct | 243 | 357,170.8918 | 0.9993 | 0.9915 |

## Does EV(recentred) equal D?

EV(recentred) equals D in realized profit on **all 363 days** (largest difference 0.00e+00 DKK). The EV schedule equals the D schedule hour by hour on all 363 days.

## S(recentred) against D

Daily difference is `profit S - profit D`. DM as in Part 4 of the report: "original" is the step 10
formula, Newey-West uses a Bartlett kernel with 5 lags. With few finished days the test means little.

| comparison | days | S / D | sum S - D (DKK) | mean S - D (DKK/day) | days S > D | days S < D | days S = D | DM original | p original | DM Newey-West lag 5 | p Newey-West lag 5 |
|---|---|---|---|---|---|---|---|---|---|---|---|
| S recentred vs D | 363 | 0.9975 | -1,101.0706 | -3.0333 | 7 | 20 | 336 | -2.5219 | 0.0117 | -2.6127 | 0.0090 |
| S original vs D (same days) | 363 | 0.9721 | -12,367.1586 | -34.0693 | 140 | 176 | 47 | -3.3688 | 0.0008 | -2.8112 | 0.0049 |

The days with the largest |S - D| in the recentred run:

| date | S - D (DKK) | price-dependent bids | of which cleared on actual price | repair | MILP status |
|---|---|---|---|---|---|
| 2024-12-18 | -298.11 | 5 | 1 | no | time_limit |
| 2025-02-25 | -193.45 | 3 | 0 | no | time_limit |
| 2025-01-03 | -193.15 | 6 | 0 | no | time_limit |
| 2024-10-11 | -85.38 | 4 | 1 | no | time_limit |
| 2024-12-02 | -66.52 | 6 | 0 | no | time_limit |
| 2025-01-16 | -64.57 | 5 | 0 | no | time_limit |
| 2025-01-31 | 53.52 | 2 | 1 | no | time_limit |
| 2024-10-25 | -50.25 | 3 | 2 | no | time_limit |
| 2025-03-03 | -43.54 | 5 | 0 | no | optimal |
| 2025-03-31 | -42.99 | 2 | 0 | no | optimal |

### Split by MILP status

A day is in the first group only if both the recentred and the original MILP reached the 0.1% gap.
The days of a group are not consecutive, so the Newey-West lags are lags in the filtered sequence
and those rows are indicative.

| MILP status | days |
|---|---|
| both optimal | 252 |
| only the recentred MILP at the time limit | 39 |
| only the original MILP at the time limit | 2 |
| both at the time limit | 70 |

| MILP status: comparison | days | S / D | sum S - D (DKK) | mean S - D (DKK/day) | days S > D | days S < D | days S = D | DM original | p original | DM Newey-West lag 5 | p Newey-West lag 5 |
|---|---|---|---|---|---|---|---|---|---|---|---|
| S recentred vs D: both MILPs optimal | 252 | 0.9997 | -96.9943 | -0.3849 | 3 | 6 | 243 | -1.3789 | 0.1679 | -1.4085 | 0.1590 |
| S original vs D: both MILPs optimal | 252 | 0.9939 | -2,259.7311 | -8.9672 | 98 | 109 | 45 | -1.4367 | 0.1508 | -1.4299 | 0.1527 |
| S recentred vs D: either MILP at the time limit | 111 | 0.9858 | -1,004.0764 | -9.0457 | 4 | 14 | 93 | -2.3600 | 0.0183 | -2.6230 | 0.0087 |
| S original vs D: either MILP at the time limit | 111 | 0.8568 | -10,107.4275 | -91.0579 | 42 | 67 | 2 | -3.1116 | 0.0019 | -2.5667 | 0.0103 |

### Recentred run next to the original full-year result

The original row is the step 10 comparison on all 363 days of the original run. The two rows
cover the same days only when the recentred run is complete.

| comparison | days | S / D | mean S - D (DKK/day) | DM original | p original | DM Newey-West lag 5 | p Newey-West lag 5 |
|---|---|---|---|---|---|---|---|
| S recentred vs D (full year) | 363 | 0.9975 | -3.0333 | -2.5219 | 0.0117 | -2.6127 | 0.0090 |
| S original vs D, step 10 (full year, 363 days) | 363 | 0.9721 | -34.0693 | -3.3688 | 0.0008 | -2.8112 | 0.0049 |

## Time-limit days and gaps by season

| season | days | time-limit days, recentred | time-limit days, original | max gap, recentred | max gap, original | median gap, recentred | median gap, original | mean solve time (s), recentred | mean solve time (s), original |
|---|---|---|---|---|---|---|---|---|---|
| all | 363 | 109 | 72 | 70.39% | 23.42% | 0.10% | 0.10% | 128.5 | 95.3 |
| Nov-Feb | 120 | 92 | 68 | 70.39% | 23.42% | 4.83% | 0.51% | 253.1 | 205.8 |
| Mar-Oct | 243 | 17 | 4 | 25.61% | 1.27% | 0.09% | 0.09% | 67.0 | 40.7 |

## Bid classification of the recentred run

363 days x 24 hours x 2 sides = 17,424 bids.

| kind | buy | sell | both sides |
|---|---|---|---|
| always cleared | 2,030 | 1,292 | 3,322 |
| no bid | 6,244 | 7,383 | 13,627 |
| price-dependent | 438 | 37 | 475 |

- Price-dependent bids: 475, in 471 of 8,712 day-hours.
- Days with at least one price-dependent bid: 228 of 363.
- Price-dependent bids that cleared on the actual price: 28.

How often S is the deterministic schedule:

| the 363 finished days | days |
|---|---|
| bids identical to x^D (quantity-only, same quantities every hour) | 135 |
| quantity-only bids, but other quantities than x^D | 0 |
| has price-dependent bids, cleared position on the actual day equals x^D | 201 |
| has price-dependent bids, cleared position differs from x^D | 27 |

## In-sample VSS and solver statistics

VSS is `RP - EEV` with RP the MILP incumbent, so it is a lower bound when a MILP stopped at the time
limit. The upper bound replaces RP by the MILP's best bound.

| risk-neutral MILP | recentred | original, same days |
|---|---|---|
| sum VSS = RP - EEV (DKK) | 1,334.6558 | 1,154.0357 |
| VSS / sum D | 0.0030 | 0.0026 |
| upper bound, sum (bound - EEV) (DKK) | 5,161.2499 | 2,925.0338 |
| upper bound / sum D | 0.0116 | 0.0066 |
| days with VSS = 0 | 132 | 151 |
| EVPI / sum D | 0.2687 | 0.2316 |
| days at the time limit | 109 | 72 |
| median gap | 0.0010 | 0.0010 |
| max gap | 0.7039 | 0.2342 |
| mean solve time (s) | 128.4960 | 95.2967 |
| days repaired | 0 | 0 |
| imbalance result (DKK) | 0.0000 | 0.0000 |
