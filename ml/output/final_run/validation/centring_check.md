### Centring decided by the validation profit of EV against D

Written by `ml/final/f05b_centring_check.py`, after Amendment 1 of `preregistration.md` was committed. Validation
period, 273 days. Scenarios: no centring, rolling library from 2023-07-01, 100 scenarios, seed 42. D is
the dispatch LP on the point forecast, EV on the scenario mean; both settled on the actual prices. DKK.

| season | days | total D | total EV | EV / D | sum EV - D | days EV > D | days EV < D | days EV = D | PF / D |
|---|---|---|---|---|---|---|---|---|---|
| all | 273 | 248,450.4749 | 256,586.3259 | 1.0327 | 8,135.8511 | 151 | 115 | 7 | 1.2546 |
| January-February | 60 | 15,050.3984 | 11,089.0645 | 0.7368 | -3,961.3339 | 18 | 42 | 0 | 1.5881 |
| March-September | 213 | 233,400.0764 | 245,497.2614 | 1.0518 | 12,097.1849 | 133 | 73 | 7 | 1.2331 |

EV and D have the same schedule on 7 of 273 days.

Diebold-Mariano on the daily difference EV - D (uniform window; negative means EV earns less):

| season | N | mean EV - D per day | L | DM | p two-sided | variance <= 0 |
|---|---|---|---|---|---|---|
| all | 273 | 29.8017 | 0 | 3.2867 | 0.0010 | no |
| all | 273 | 29.8017 | 7 | 1.9165 | 0.0553 | no |
| January-February | 60 | -66.0222 | 0 | -3.7421 | 0.0002 | no |
| January-February | 60 | -66.0222 | 7 | -3.9158 | 0.0001 | no |
| March-September | 213 | 56.7943 | 0 | 5.8333 | 0.0000 | no |
| March-September | 213 | 56.7943 | 7 | 4.5247 | 0.0000 | no |

The scenario mean next to the point forecast, DKK/MWh:

| season | centre | MAE | RMSE | bias (centre - actual) |
|---|---|---|---|---|
| all | point forecast | 134.60 | 187.92 | 4.00 |
| all | scenario mean | 136.79 | 187.16 | -27.28 |
| January-February | point forecast | 94.36 | 124.92 | 9.83 |
| January-February | scenario mean | 103.31 | 133.98 | -34.38 |
| March-September | point forecast | 145.94 | 202.15 | 2.35 |
| March-September | scenario mean | 146.22 | 199.60 | -25.28 |

**Rule:** EV's total profit (256,586.33) is not below D's
(248,450.47), so **centring = none**.

Validation scores of the two centrings with this library (from `scenario_design.csv`; widths and CRPS in DKK/MWh,
bias is scenario mean minus actual price):

| centring | season | days | crps | cov_50 | cov_80 | cov_90 | bias | width_50 | width_80 | width_90 |
|---|---|---|---|---|---|---|---|---|---|---|
| none | all | 273 | 98.99 | 50.0% | 79.9% | 89.8% | -27.28 | 210.70 | 456.39 | 629.77 |
| none | Nov-Feb | 60 | 75.90 | 63.6% | 88.7% | 96.5% | -34.38 | 225.90 | 485.32 | 671.57 |
| none | Mar-Oct | 213 | 105.50 | 46.1% | 77.4% | 87.9% | -25.28 | 206.42 | 448.24 | 618.00 |
| mean | all | 273 | 100.44 | 50.4% | 81.1% | 90.7% | 4.00 | 210.70 | 456.39 | 629.77 |
| mean | Nov-Feb | 60 | 74.95 | 64.6% | 91.0% | 97.8% | 9.83 | 225.90 | 485.32 | 671.57 |
| mean | Mar-Oct | 213 | 107.63 | 46.4% | 78.3% | 88.7% | 2.35 | 206.42 | 448.24 | 618.00 |
