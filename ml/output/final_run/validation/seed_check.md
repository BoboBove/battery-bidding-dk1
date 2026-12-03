### Sensitivity of the forecast to the LightGBM seed

Written by `ml/final/f04b_seed_check.py`. Every 9th validation day (30 days, 2024-01-05 to
2024-09-23) refitted with three other seeds; everything else as in the pipeline. DKK/MWh.

| seed | days | MAE | mean abs difference from seed 42 | largest daily mean abs difference |
|---|---|---|---|---|
| 42 (the pipeline) | 30 | 142.50 | 0.00 | 0.00 |
| 1 | 30 | 139.48 | 22.91 | 36.38 |
| 2 | 30 | 141.72 | 23.67 | 42.20 |
| 3 | 30 | 144.27 | 24.78 | 47.26 |

The MAE on these days lies between 139.5 and 144.3 over the four seeds, so the accuracy
does not depend on the seed. A single hourly forecast moves by about
24 DKK/MWh when the seed changes.
