## Part 1: scenario mean vs point forecast

All prices are DKK/MWh. Errors and residuals are `actual - point forecast`, so a negative
number means the forecast was too high. Hour is the array position 0-23 in `scenarios_test.npz`.

**Residual library.** `residual_library.parquet` and steps 5-6 are not on this PC, so the library is
reconstructed from the scenarios: every `scenario - point forecast` is one drawn residual vector.
Over the 36,300 draws there are exactly **636 distinct 24-hour vectors**, which matches
the number of 24-hour days from `LIBRARY_START` 2023-01-01 to 2024-09-30. Each vector was drawn
23-84 times (median 57). So the scenarios are
`point forecast + one whole-day residual vector`, drawn with replacement from one fixed library
that is the same for every test day. **100 scenarios are drawn per day**, of which
85-99 are distinct.

**De-meaning.** The library's hourly means are far from zero (table below, down to
-69.9 at hour 14), and the scenario mean differs from the point
forecast by exactly the mean of the drawn residuals. So the residuals are **not de-meaned** per hour
before they are added. Whether step 5 or 6 does any other centring cannot be read here because the
scripts are not on this PC, but nothing in the saved scenarios suggests it.

The library has a few extreme days: the largest absolute residual is 3,332
DKK/MWh (the lowest scenario price in the test set is -3,547). Without the 5 most
extreme days the mean residual over all hours is -22.2 instead of -22.3.

### 1a-1c by hour, all 363 test days

| hour | library mean residual | library median residual | test mean error (actual - forecast) | test median error | mean (scenario mean - forecast) | MAE forecast | MAE scenario mean | RMSE forecast | RMSE scenario mean |
|---|---|---|---|---|---|---|---|---|---|
| 0 | 0.1 | 9.0 | 1.5 | 4.8 | -0.5 | 75.8 | 77.4 | 111.0 | 112.2 |
| 1 | -8.8 | 1.5 | 1.3 | 5.5 | -9.2 | 74.9 | 77.9 | 111.3 | 113.0 |
| 2 | -15.6 | -0.6 | -0.6 | 6.0 | -15.8 | 79.4 | 83.7 | 119.3 | 121.5 |
| 3 | -23.9 | 0.5 | -7.9 | 1.8 | -24.3 | 83.5 | 89.3 | 124.7 | 126.8 |
| 4 | -25.4 | -3.5 | -12.3 | -3.1 | -25.8 | 90.5 | 94.6 | 132.4 | 133.9 |
| 5 | -17.1 | 2.3 | -3.1 | 10.4 | -18.2 | 102.6 | 107.9 | 148.3 | 151.0 |
| 6 | -21.9 | -13.5 | -6.5 | 3.9 | -22.3 | 130.3 | 134.0 | 176.3 | 179.1 |
| 7 | -3.1 | -0.2 | 40.0 | 28.2 | -4.4 | 186.2 | 188.7 | 287.8 | 290.6 |
| 8 | -6.1 | -0.0 | 56.1 | 29.5 | -6.9 | 201.4 | 204.0 | 333.0 | 336.0 |
| 9 | -26.4 | -19.3 | 14.2 | 3.4 | -26.3 | 188.0 | 190.5 | 311.7 | 316.6 |
| 10 | -37.8 | -32.6 | -6.3 | -4.9 | -37.6 | 189.9 | 191.5 | 291.2 | 294.8 |
| 11 | -56.4 | -41.3 | -28.4 | -36.8 | -56.2 | 192.6 | 193.0 | 281.7 | 283.8 |
| 12 | -65.0 | -42.0 | -37.2 | -39.9 | -64.8 | 188.6 | 188.5 | 270.3 | 271.6 |
| 13 | -67.5 | -47.0 | -34.4 | -36.1 | -67.8 | 187.1 | 188.9 | 272.1 | 274.6 |
| 14 | -69.9 | -46.2 | -27.1 | -38.3 | -70.3 | 190.8 | 192.9 | 284.0 | 288.8 |
| 15 | -53.7 | -34.3 | 3.5 | -14.7 | -54.1 | 208.6 | 214.3 | 328.9 | 336.9 |
| 16 | -26.2 | -8.4 | 31.3 | 10.7 | -26.5 | 237.6 | 242.5 | 405.2 | 410.9 |
| 17 | -11.3 | 1.2 | 60.7 | 34.2 | -11.9 | 272.9 | 276.8 | 520.8 | 524.3 |
| 18 | 7.7 | 17.1 | 74.6 | 45.5 | 6.8 | 276.3 | 278.1 | 441.9 | 443.6 |
| 19 | 39.7 | 30.5 | 76.5 | 43.4 | 38.6 | 289.4 | 289.4 | 435.8 | 433.0 |
| 20 | 33.8 | 21.2 | 18.3 | 35.2 | 32.4 | 255.0 | 257.8 | 358.6 | 363.4 |
| 21 | -6.6 | 4.5 | -5.3 | 17.8 | -7.8 | 204.7 | 207.6 | 291.2 | 295.1 |
| 22 | -34.8 | -11.4 | -18.1 | 19.2 | -35.7 | 180.7 | 189.6 | 247.6 | 251.0 |
| 23 | -39.9 | -8.4 | -14.4 | 32.5 | -40.8 | 166.9 | 179.3 | 224.4 | 228.5 |

Correlation across the 24 hours between the library's mean residual and the test year's mean
error: 0.74.

### 1c and average bias, overall and by season

| season | days | mean error forecast | mean error scenario mean | mean (scenario mean - forecast) | MAE forecast | MAE scenario mean | RMSE forecast | RMSE scenario mean |
|---|---|---|---|---|---|---|---|---|
| all | 363 | 7.3 | 30.2 | -22.9 | 177.2 | 180.8 | 293.1 | 296.0 |
| Nov-Feb | 120 | 27.9 | 51.2 | -23.3 | 232.6 | 237.5 | 402.0 | 408.0 |
| Mar-Oct | 243 | -2.8 | 19.9 | -22.7 | 149.9 | 152.8 | 220.3 | 220.6 |

### 1d daily spread error

Spread error is `forecast spread - actual spread`; a negative signed error means the forecast
is flatter than the actual day.

| season | measure | mean actual spread | mean forecast spread | MAE forecast | signed error forecast | mean scenario mean spread | MAE scenario mean | signed error scenario mean |
|---|---|---|---|---|---|---|---|---|
| all | max - min | 916.5 | 620.6 | 373.3 | -295.9 | 698.5 | 343.5 | -217.9 |
| all | top 4 - bottom 4 | 745.4 | 548.0 | 278.2 | -197.4 | 608.2 | 257.6 | -137.2 |
| Nov-Feb | max - min | 801.5 | 453.7 | 429.3 | -347.7 | 495.1 | 408.6 | -306.3 |
| Nov-Feb | top 4 - bottom 4 | 647.5 | 403.1 | 337.1 | -244.4 | 438.5 | 325.2 | -209.0 |
| Mar-Oct | max - min | 973.2 | 703.0 | 345.7 | -270.3 | 799.0 | 311.4 | -174.3 |
| Mar-Oct | top 4 - bottom 4 | 793.8 | 619.6 | 249.1 | -174.2 | 692.0 | 224.3 | -101.8 |

### 1e by season

The overall and spread tables above already have one row per season. The hourly tables by season
follow. The library columns are left out because the reconstructed library has no dates.

#### Nov-Feb (120 days)

| hour | test mean error (actual - forecast) | test median error | mean (scenario mean - forecast) | MAE forecast | MAE scenario mean | RMSE forecast | RMSE scenario mean |
|---|---|---|---|---|---|---|---|
| 0 | 10.4 | 4.6 | -0.5 | 95.6 | 98.4 | 133.9 | 136.0 |
| 1 | 13.0 | 9.8 | -9.4 | 95.3 | 100.8 | 136.7 | 140.5 |
| 2 | 12.1 | 12.0 | -15.7 | 96.0 | 101.9 | 140.4 | 144.6 |
| 3 | 1.3 | 0.8 | -24.1 | 97.2 | 104.4 | 143.6 | 148.3 |
| 4 | -10.6 | -15.3 | -25.5 | 103.9 | 108.5 | 149.5 | 152.7 |
| 5 | -1.9 | -2.5 | -17.9 | 113.0 | 118.1 | 161.5 | 165.0 |
| 6 | -31.6 | -43.3 | -21.5 | 141.5 | 141.2 | 193.3 | 194.4 |
| 7 | 22.0 | -33.0 | -4.1 | 226.3 | 228.9 | 385.7 | 388.1 |
| 8 | 88.3 | 40.2 | -7.3 | 281.0 | 282.5 | 491.7 | 495.0 |
| 9 | 68.6 | 23.9 | -27.0 | 259.3 | 263.6 | 461.7 | 470.8 |
| 10 | 47.2 | 12.1 | -38.2 | 242.5 | 246.4 | 413.1 | 423.5 |
| 11 | 20.0 | -22.3 | -57.4 | 235.4 | 238.0 | 380.9 | 392.0 |
| 12 | 16.6 | -26.4 | -66.3 | 227.6 | 231.4 | 357.4 | 370.6 |
| 13 | 25.1 | -18.1 | -69.4 | 228.2 | 235.6 | 361.1 | 376.2 |
| 14 | 40.3 | 22.6 | -72.8 | 245.7 | 260.1 | 395.9 | 412.8 |
| 15 | 58.9 | 24.2 | -56.6 | 297.2 | 307.0 | 491.2 | 504.4 |
| 16 | 102.0 | 29.2 | -27.6 | 360.4 | 368.1 | 631.3 | 640.0 |
| 17 | 196.0 | 54.3 | -11.9 | 461.2 | 465.8 | 841.2 | 846.3 |
| 18 | 134.9 | 60.9 | 7.6 | 411.7 | 412.9 | 635.8 | 636.6 |
| 19 | 43.8 | 55.4 | 38.8 | 353.1 | 356.1 | 491.8 | 492.7 |
| 20 | -53.0 | -33.0 | 31.2 | 285.8 | 293.1 | 352.6 | 365.1 |
| 21 | -50.2 | 4.7 | -7.7 | 249.0 | 250.7 | 306.6 | 308.2 |
| 22 | -45.1 | 6.2 | -35.5 | 244.9 | 249.2 | 299.3 | 297.8 |
| 23 | -39.6 | 12.5 | -41.1 | 230.3 | 237.1 | 283.5 | 283.1 |

#### Mar-Oct (243 days)

| hour | test mean error (actual - forecast) | test median error | mean (scenario mean - forecast) | MAE forecast | MAE scenario mean | RMSE forecast | RMSE scenario mean |
|---|---|---|---|---|---|---|---|
| 0 | -2.8 | 5.5 | -0.5 | 66.0 | 67.0 | 97.7 | 98.4 |
| 1 | -4.5 | 2.7 | -9.1 | 64.8 | 66.6 | 96.2 | 96.6 |
| 2 | -6.9 | 2.6 | -15.9 | 71.3 | 74.7 | 107.3 | 108.2 |
| 3 | -12.4 | 1.8 | -24.3 | 76.8 | 81.9 | 114.2 | 114.7 |
| 4 | -13.1 | 3.4 | -26.0 | 83.8 | 87.7 | 123.0 | 123.6 |
| 5 | -3.7 | 14.2 | -18.3 | 97.4 | 102.9 | 141.3 | 143.6 |
| 6 | 5.8 | 26.5 | -22.7 | 124.8 | 130.4 | 167.3 | 171.0 |
| 7 | 49.0 | 52.3 | -4.6 | 166.4 | 168.8 | 224.2 | 227.6 |
| 8 | 40.3 | 29.5 | -6.7 | 162.1 | 165.2 | 215.1 | 218.2 |
| 9 | -12.7 | -4.8 | -26.0 | 152.8 | 154.4 | 199.8 | 200.6 |
| 10 | -32.7 | -9.1 | -37.3 | 163.9 | 164.4 | 205.9 | 203.1 |
| 11 | -52.3 | -41.6 | -55.6 | 171.4 | 170.8 | 216.6 | 210.8 |
| 12 | -63.7 | -41.9 | -64.1 | 169.3 | 167.4 | 214.6 | 205.9 |
| 13 | -63.8 | -39.7 | -67.0 | 166.8 | 165.9 | 215.1 | 206.8 |
| 14 | -60.3 | -55.8 | -69.1 | 163.6 | 159.8 | 207.5 | 201.1 |
| 15 | -23.8 | -22.6 | -52.9 | 164.8 | 168.5 | 206.0 | 209.4 |
| 16 | -3.6 | 4.6 | -25.9 | 176.9 | 180.5 | 220.0 | 223.5 |
| 17 | -6.2 | 29.9 | -11.8 | 179.8 | 183.5 | 236.0 | 238.6 |
| 18 | 44.8 | 41.0 | 6.4 | 209.4 | 211.6 | 303.5 | 306.3 |
| 19 | 92.6 | 43.4 | 38.5 | 258.0 | 256.4 | 405.3 | 400.2 |
| 20 | 53.5 | 44.3 | 33.0 | 239.8 | 240.4 | 361.5 | 362.6 |
| 21 | 16.8 | 24.4 | -7.9 | 182.9 | 186.3 | 283.3 | 288.5 |
| 22 | -4.8 | 26.2 | -35.9 | 149.1 | 160.2 | 217.5 | 224.4 |
| 23 | -1.9 | 35.3 | -40.6 | 135.6 | 150.8 | 188.5 | 196.0 |

### 1f plot

`ml/output/diagnostics/hourly_bias.png`
