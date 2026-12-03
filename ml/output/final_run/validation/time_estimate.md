### Time estimate from the pilot

Written by `ml/final/f11_time_estimate.py`. "pilot" is the mean time per pilot day times the number of days;
"worst case" is every MILP at its time limit. A night is 10 hours.

| part | model | limit (s) | pilot: s per day | pilot (h) | worst case (h) | pilot (nights) | worst case (nights) |
|---|---|---|---|---|---|---|---|
| risk-neutral, 363 days | unchanged model | 300 | 163.8 | 16.5 | 30.2 | 1.7 | 3.0 |
| risk-neutral, 363 days | unchanged model | 900 | 404.1 | 40.7 | 90.8 | 4.1 | 9.1 |
| risk-neutral, 363 days | unchanged model | 1,800 | 584.1 | 58.9 | 181.5 | 5.9 | 18.1 |
| risk-neutral, 363 days | ordering constraints | 300 | 89.7 | 9.0 | 30.2 | 0.9 | 3.0 |
| CVaR stage 2: 6 configurations on 121 days | unchanged model | 900 | 4,487.5 | 150.8 | 242.0 | 15.1 | 24.2 |
| CVaR stage 3: kappa 0.5 and 1, both alpha, on the other 242 days | unchanged model | 900 | 3,628.8 | 243.9 | 363.0 | 24.4 | 36.3 |
| CVaR a) 6 configurations on 121 days | unchanged model | 900 | 4,487.5 | 150.8 | 242.0 | 15.1 | 24.2 |
| CVaR b) 6 configurations on 363 days | unchanged model | 900 | 4,487.5 | 452.5 | 726.0 | 45.2 | 72.6 |
| CVaR c) kappa 0.5 and 1, both alpha, on 363 days | unchanged model | 900 | 3,628.8 | 365.9 | 544.5 | 36.6 | 54.5 |
| CVaR stage 2: 6 configurations on 121 days | unchanged model | 1,800 | 6,967.0 | 234.2 | 484.0 | 23.4 | 48.4 |
| CVaR stage 3: kappa 0.5 and 1, both alpha, on the other 242 days | unchanged model | 1,800 | 5,687.8 | 382.3 | 726.0 | 38.2 | 72.6 |
| CVaR a) 6 configurations on 121 days | unchanged model | 1,800 | 6,967.0 | 234.2 | 484.0 | 23.4 | 48.4 |
| CVaR b) 6 configurations on 363 days | unchanged model | 1,800 | 6,967.0 | 702.5 | 1,452.0 | 70.3 | 145.2 |
| CVaR c) kappa 0.5 and 1, both alpha, on 363 days | unchanged model | 1,800 | 5,687.8 | 573.5 | 1,089.0 | 57.4 | 108.9 |
| CVaR stage 2: 6 configurations on 121 days | ordering constraints | 300 | 1,536.2 | 51.6 | 80.7 | 5.2 | 8.1 |
| CVaR stage 3: kappa 0.5 and 1, both alpha, on the other 242 days | ordering constraints | 300 | 1,246.9 | 83.8 | 121.0 | 8.4 | 12.1 |
| CVaR a) 6 configurations on 121 days | ordering constraints | 300 | 1,536.2 | 51.6 | 80.7 | 5.2 | 8.1 |
| CVaR b) 6 configurations on 363 days | ordering constraints | 300 | 1,536.2 | 154.9 | 242.0 | 15.5 | 24.2 |
| CVaR c) kappa 0.5 and 1, both alpha, on 363 days | ordering constraints | 300 | 1,246.9 | 125.7 | 181.5 | 12.6 | 18.1 |
| CVaR stage 2: 6 configurations on 121 days | ordering constraints | 900 | 2,478.3 | 83.3 | 242.0 | 8.3 | 24.2 |
| CVaR stage 3: kappa 0.5 and 1, both alpha, on the other 242 days | ordering constraints | 900 | 1,993.4 | 134.0 | 363.0 | 13.4 | 36.3 |
| CVaR a) 6 configurations on 121 days | ordering constraints | 900 | 2,478.3 | 83.3 | 242.0 | 8.3 | 24.2 |
| CVaR b) 6 configurations on 363 days | ordering constraints | 900 | 2,478.3 | 249.9 | 726.0 | 25.0 | 72.6 |
| CVaR c) kappa 0.5 and 1, both alpha, on 363 days | ordering constraints | 900 | 1,993.4 | 201.0 | 544.5 | 20.1 | 54.5 |

Weights of the CVaR configurations relative to the one the pilot ran (v1 mean solve times, 121 days, 300 s limit):

| configuration | weight |
|---|---|
| CVaR^max, alpha 0.10 | 1.00 |
| CVaR^max, alpha 0.20 | 0.92 |
| constrained, alpha 0.10, kappa 0.25 | 0.60 |
| constrained, alpha 0.10, kappa 0.5 | 0.69 |
| constrained, alpha 0.10, kappa 1 | 1.00 |
| constrained, alpha 0.20, kappa 0.25 | 0.55 |
| constrained, alpha 0.20, kappa 0.5 | 0.66 |
| constrained, alpha 0.20, kappa 1 | 0.93 |

Mean solve time in the pilot of the configuration it ran (alpha 0.10, kappa 1), seconds:

| model | limit (s) | CVaR^max | constrained | CVaR^max solved | constrained solved | days |
|---|---|---|---|---|---|---|
| unchanged model | 900 | 618 | 744 | 6 | 6 | 12 |
| unchanged model | 1,800 | 1,068 | 1,108 | 6 | 8 | 12 |
| ordering constraints | 300 | 221 | 251 | 7 | 5 | 12 |
| ordering constraints | 900 | 320 | 420 | 12 | 10 | 12 |
