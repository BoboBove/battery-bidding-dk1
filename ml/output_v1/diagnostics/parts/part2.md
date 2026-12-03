## Part 2: what the risk-neutral stochastic bids look like

Each hour has one purchase bid and one sale bid. Acceptance is recomputed for all 100 scenarios
with the clearing rule in `battery_models.clear`, and matches the price-dependent flags saved by the
run on every day. A bid that no scenario accepts is set to quantity 0 by `canonical_bids`, so
"never cleared" and "no bid" are the same thing in the saved files.

### 2a classification (363 days x 24 hours x 2 sides = 17,424 bids)

| kind | buy | sell | both sides |
|---|---|---|---|
| always cleared | 2,334 | 1,538 | 3,872 |
| no bid (never cleared) | 6,011 | 7,147 | 13,158 |
| price-dependent | 367 | 27 | 394 |

- Price-dependent bids: **394**, in **391 of 8,712 day-hours**
  (4.5%).
- Days with at least one price-dependent bid: **209 of 363**
  (154 days are purely quantity-only).

| season | days | days with a price-dependent bid | price-dependent day-hours |
|---|---|---|---|
| all | 363 | 209 | 391 |
| Nov-Feb | 120 | 74 | 161 |
| Mar-Oct | 243 | 135 | 230 |

The price-dependent bids themselves:

| side | bids | mean_quantity | median_share_of_scenarios_accepting | cleared_on_actual_price |
|---|---|---|---|---|
| buy | 367 | 0.64 | 0.02 | 3 |
| sell | 27 | 0.69 | 0.99 | 18 |

### 2b the 350 days where S and EV earn exactly the same

| the 350 days with equal profit | days |
|---|---|
| bids identical to x^EV (quantity-only, same quantities every hour) | 153 |
| quantity-only bids, but other quantities than x^EV | 0 |
| has price-dependent bids, cleared position on the actual day equals x^EV | 197 |
| has price-dependent bids, cleared position differs from x^EV, profit still equal | 0 |

So on 153 days the submitted bids are literally x^EV, and on
197 days the stochastic strategy did submit price-dependent bids
(358 of them) but on the actual prices they cleared
into exactly the EV position. In-sample VSS on these 197 days sums to
1,036 DKK, against 1,154 DKK over all days.

### 2c the 13 days where they differ

Repair and imbalance settlement exist only for the stochastic bids. EV (like D and PF) is a feasible
schedule bid quantity-only, always clears in full, and is never repaired, so that column is "not
applicable" for EV rather than "no".

| date | profit S | profit EV | S - EV | price-dependent bids | of which cleared on actual price | repair S | imbalance S | MILP status | MILP gap |
|---|---|---|---|---|---|---|---|---|---|
| 2024-10-31 | 345.92 | 454.78 | -108.86 | 1 | 1 | no | 0.00 | optimal | 0.03% |
| 2024-11-22 | 552.05 | 552.05 | 0.00 | 0 | 0 | no | 0.00 | time_limit | 2.06% |
| 2024-12-02 | 788.86 | 724.00 | 64.87 | 3 | 1 | no | 0.00 | time_limit | 5.54% |
| 2024-12-14 | -857.88 | -648.41 | -209.46 | 3 | 0 | no | 0.00 | optimal | 0.09% |
| 2024-12-18 | -8.90 | 206.06 | -214.96 | 4 | 0 | no | 0.00 | time_limit | 5.67% |
| 2024-12-22 | 398.53 | 407.84 | -9.31 | 4 | 2 | no | 0.00 | time_limit | 19.99% |
| 2025-01-07 | 70.46 | 52.25 | 18.22 | 2 | 0 | no | 0.00 | time_limit | 23.05% |
| 2025-01-17 | 599.94 | 628.72 | -28.79 | 3 | 1 | no | 0.00 | time_limit | 3.63% |
| 2025-02-10 | 465.13 | 465.13 | 0.00 | 2 | 0 | no | 0.00 | optimal | 0.1% |
| 2025-04-16 | 1,618.20 | 1,625.44 | -7.24 | 3 | 0 | no | 0.00 | optimal | 0.1% |
| 2025-05-12 | 2,344.69 | 2,328.47 | 16.22 | 3 | 1 | no | 0.00 | optimal | 0.1% |
| 2025-06-11 | 2,294.06 | 2,296.40 | -2.35 | 3 | 0 | no | 0.00 | optimal | 0.1% |
| 2025-08-05 | 213.82 | 214.14 | -0.32 | 2 | 0 | no | 0.00 | optimal | 0.08% |

Sum of S - EV over these days: -482.0 DKK. On 2 of the 13 days the
difference is below 0.01 DKK, which is rounding in the solver's quantities and not a different bid.

### 2d imbalance and repair per strategy

PF, D and EV: 0 days, 0 DKK by construction (see 2c). The CVaR rows cover the 121 CVaR days only.

| strategy | days | days repaired | deviation volume MWh | imbalance result DKK | repaired dates |
|---|---|---|---|---|---|
| S risk-neutral | 363 | 0 | 0.00 | 0.00 |  |
| S CVaR a=0.10 k=0.25 | 121 | 0 | 0.00 | 0.00 |  |
| S CVaR a=0.10 k=0.50 | 121 | 0 | 0.00 | 0.00 |  |
| S CVaR a=0.10 k=1.00 | 121 | 2 | 0.17 | -339.58 | 2024-10-25, 2024-12-04 |
| S CVaR a=0.20 k=0.25 | 121 | 0 | 0.00 | 0.00 |  |
| S CVaR a=0.20 k=0.50 | 121 | 0 | 0.00 | 0.00 |  |
| S CVaR a=0.20 k=1.00 | 121 | 2 | 0.09 | -136.78 | 2024-12-04, 2025-01-15 |

### Extra: where the EV schedule loses against the deterministic schedule

Not asked for, but it answers the first question directly. EV and D solve the same LP
(`solve_dispatch`) on two price vectors, the scenario mean and the point forecast, so the profit
difference is `sum_t actual_t * (net sale EV_t - net sale D_t)` and splits exactly by hour.

| season | days | profit D | profit EV | profit S | EV - D | EV / D | days EV schedule = D schedule | days EV > D | days EV < D | full cycles per day D | full cycles per day EV |
|---|---|---|---|---|---|---|---|---|---|---|---|
| all | 363 | 443,517.82 | 431,632.64 | 431,150.66 | -11,885.18 | 0.97 | 48 | 140 | 175 | 1.77 | 2.08 |
| Nov-Feb | 120 | 86,346.93 | 77,402.29 | 77,022.86 | -8,944.64 | 0.90 | 7 | 47 | 66 | 1.48 | 1.94 |
| Mar-Oct | 243 | 357,170.89 | 354,230.35 | 354,127.81 | -2,940.54 | 0.99 | 41 | 93 | 109 | 1.91 | 2.15 |

The 10 worst days for EV account for -8,142 DKK and the 30 worst for -14,259 DKK of the
total -11,885 DKK. The 10 worst days:

| date | profit D | profit EV | EV - D | full cycles D | full cycles EV |
|---|---|---|---|---|---|
| 2025-01-20 | 6,730.63 | 5,053.96 | -1,676.67 | 1.95 | 2.00 |
| 2025-01-15 | 1,446.48 | -155.03 | -1,601.51 | 0.50 | 1.95 |
| 2024-11-05 | 4,485.60 | 3,548.35 | -937.24 | 1.00 | 2.00 |
| 2024-11-04 | 2,130.11 | 1,372.86 | -757.25 | 2.00 | 2.00 |
| 2024-11-07 | 3,091.17 | 2,475.84 | -615.33 | 1.90 | 2.00 |
| 2025-08-06 | 984.11 | 402.72 | -581.39 | 1.56 | 2.35 |
| 2025-07-01 | 4,357.84 | 3,830.57 | -527.27 | 1.45 | 1.45 |
| 2024-11-14 | 737.41 | 214.20 | -523.21 | 1.00 | 2.40 |
| 2025-01-22 | 1,101.87 | 632.51 | -469.36 | 1.45 | 1.90 |
| 2024-10-29 | 1,819.65 | 1,366.70 | -452.95 | 2.00 | 2.00 |

By hour. Net sale is `d - c` in MW, so negative means buying. The DKK columns are cash-flow
differences: an hour where EV buys more is negative even if that purchase pays off later, so
only the column totals are a profit difference.

| hour | mean net sale D (MW) | mean net sale EV (MW) | EV - D profit, all (DKK) | EV - D profit, Nov-Feb | EV - D profit, Mar-Oct |
|---|---|---|---|---|---|
| 0 | 0.15 | 0.26 | 11,715.79 | 6,188.27 | 5,527.52 |
| 1 | -0.06 | -0.01 | 4,760.40 | 1,768.63 | 2,991.78 |
| 2 | -0.13 | -0.07 | 12,382.66 | 4,591.30 | 7,791.36 |
| 3 | -0.29 | -0.41 | -11,984.99 | -5,928.25 | -6,056.74 |
| 4 | -0.27 | -0.42 | -23,019.94 | -9,702.44 | -13,317.50 |
| 5 | -0.08 | -0.06 | 4,640.41 | 5,186.07 | -545.66 |
| 6 | 0.17 | 0.15 | -6,337.83 | -305.32 | -6,032.51 |
| 7 | 0.51 | 0.57 | 14,064.84 | 9,759.30 | 4,305.54 |
| 8 | 0.45 | 0.53 | 21,635.35 | 16,079.18 | 5,556.16 |
| 9 | 0.07 | 0.09 | 4,002.29 | 4,001.58 | 0.71 |
| 10 | -0.02 | -0.02 | -263.92 | -272.06 | 8.14 |
| 11 | -0.06 | -0.06 | -938.22 | -1,370.29 | 432.07 |
| 12 | -0.29 | -0.39 | -12,909.00 | -14,308.81 | 1,399.81 |
| 13 | -0.77 | -0.87 | -19,800.51 | -19,351.74 | -448.76 |
| 14 | -0.61 | -0.70 | -19,668.07 | -15,058.04 | -4,610.03 |
| 15 | -0.16 | -0.13 | 1,884.41 | -1,495.41 | 3,379.81 |
| 16 | 0.03 | 0.01 | -7,708.15 | -7,925.82 | 217.67 |
| 17 | 0.20 | 0.12 | -35,147.19 | -30,769.29 | -4,377.90 |
| 18 | 0.35 | 0.32 | -2,253.06 | 8,215.61 | -10,468.67 |
| 19 | 0.33 | 0.57 | 76,168.15 | 45,619.68 | 30,548.47 |
| 20 | 0.42 | 0.51 | 24,562.31 | 6,829.07 | 17,733.24 |
| 21 | 0.18 | 0.16 | -6,730.04 | 271.84 | -7,001.88 |
| 22 | -0.06 | -0.08 | -4,909.53 | -1,945.55 | -2,963.98 |
| 23 | -0.82 | -0.98 | -36,031.33 | -9,022.15 | -27,009.18 |
