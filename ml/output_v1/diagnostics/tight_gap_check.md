# Tight-gap check: do the bids stay at x^EV when the MILP is solved harder?

10 days of the original risk-neutral run that reached the 0.1% gap and returned bids identical to
x^EV, solved again with `MIPGap = 1e-05` and `TimeLimit = 1200 s`. Original scenarios,
same MIP start (x^EV as quantity-only bids), all other Gurobi parameters at their defaults as before.

**10 of 10 days finished.**
This file is rewritten every time `17_tight_gap_check.py` runs.

- Days where the bids now differ from x^EV: **1 of 10**
- Days where the cleared position on the actual prices differs from x^EV: 0
- Sum of the in-sample gain RP - EEV: 1.05 DKK on a total EEV of 11,679 DKK
  (0.0090%); at most 1.10 DKK by the MILP bounds
- Sum of realized profit, new minus original: 0.00 DKK
- Days that reached the 1e-05 gap: 10; days stopped at 1200 s: 0

## Solver

| date | season | status | final gap | solve time (s) | original solve time (s) |
|---|---|---|---|---|---|
| 2024-10-23 | Mar-Oct | optimal | 0.0000% | 19 | 19 |
| 2024-11-30 | Nov-Feb | optimal | 0.0000% | 174 | 171 |
| 2024-12-13 | Nov-Feb | optimal | 0.0000% | 18 | 14 |
| 2025-02-07 | Nov-Feb | optimal | 0.0000% | 30 | 28 |
| 2025-03-13 | Mar-Oct | optimal | 0.0000% | 19 | 18 |
| 2025-04-21 | Mar-Oct | optimal | 0.0000% | 34 | 32 |
| 2025-05-27 | Mar-Oct | optimal | 0.0009% | 28 | 25 |
| 2025-06-30 | Mar-Oct | optimal | 0.0008% | 34 | 32 |
| 2025-08-07 | Mar-Oct | optimal | 0.0009% | 40 | 34 |
| 2025-09-11 | Mar-Oct | optimal | 0.0003% | 14 | 13 |

## Bids

| date | bids differ from x^EV | price-dependent bids | cleared position differs from x^EV |
|---|---|---|---|
| 2024-10-23 | yes | 2 | no |
| 2024-11-30 | no | 0 | no |
| 2024-12-13 | no | 0 | no |
| 2025-02-07 | no | 0 | no |
| 2025-03-13 | no | 0 | no |
| 2025-04-21 | no | 0 | no |
| 2025-05-27 | no | 0 | no |
| 2025-06-30 | no | 0 | no |
| 2025-08-07 | no | 0 | no |
| 2025-09-11 | no | 0 | no |

## In-sample objective against EEV

In the original run RP - EEV was 0 on these days, because the returned bids were x^EV itself.

| date | EEV | new objective RP | RP - EEV (DKK) | RP - EEV (% of EEV) | bound - EEV (DKK) | original RP - EEV (DKK) |
|---|---|---|---|---|---|---|
| 2024-10-23 | 1,229.89 | 1,230.95 | 1.05 | 0.09 | 1.05 | -0.00 |
| 2024-11-30 | 393.40 | 393.40 | -0.00 | -0.00 | -0.00 | -0.00 |
| 2024-12-13 | 1,020.26 | 1,020.26 | 0.00 | 0.00 | 0.00 | 0.00 |
| 2025-02-07 | 906.49 | 906.49 | -0.00 | -0.00 | -0.00 | -0.00 |
| 2025-03-13 | 972.23 | 972.23 | -0.00 | -0.00 | -0.00 | -0.00 |
| 2025-04-21 | 687.16 | 687.16 | 0.00 | 0.00 | 0.00 | 0.00 |
| 2025-05-27 | 1,699.44 | 1,699.44 | 0.00 | 0.00 | 0.02 | 0.00 |
| 2025-06-30 | 1,451.69 | 1,451.69 | 0.00 | 0.00 | 0.01 | 0.00 |
| 2025-08-07 | 1,872.12 | 1,872.12 | 0.00 | 0.00 | 0.02 | -0.00 |
| 2025-09-11 | 1,446.15 | 1,446.15 | 0.00 | 0.00 | 0.00 | 0.00 |

## Realized profit

| date | realized profit, original | realized profit, new | realized new - original |
|---|---|---|---|
| 2024-10-23 | 1,692.10 | 1,692.10 | 0.00 |
| 2024-11-30 | 324.15 | 324.15 | 0.00 |
| 2024-12-13 | 1,414.44 | 1,414.44 | 0.00 |
| 2025-02-07 | 555.30 | 555.30 | 0.00 |
| 2025-03-13 | 774.76 | 774.76 | 0.00 |
| 2025-04-21 | 1,113.95 | 1,113.95 | 0.00 |
| 2025-05-27 | 1,124.18 | 1,124.18 | 0.00 |
| 2025-06-30 | 2,875.92 | 2,875.92 | 0.00 |
| 2025-08-07 | 1,520.22 | 1,520.22 | 0.00 |
| 2025-09-11 | 1,705.46 | 1,705.46 | 0.00 |
