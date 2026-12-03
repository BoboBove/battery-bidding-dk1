## Part 4: Diebold-Mariano with Newey-West variance

Daily difference is `profit B - profit A` for "B vs A", so a negative DM means B earns less.
Two-sided p-values from the standard normal, as in step 10. "Original" is the step 10 formula
(sample standard deviation, no autocorrelation correction). Step 10 itself only prints S vs D and
S vs EV; the other two original values are the same formula applied to those differences.

**Lag choice:** Bartlett kernel with `L = floor(4 * (N/100)^(2/9))`, which gives L = 5 for both
N = 363 and N = 291. L = 7 (one week) is shown as a sensitivity check.

| comparison | N | mean difference DKK/day | DM original | p original | NW lag | DM Newey-West | p Newey-West | DM NW lag 7 | p NW lag 7 |
|---|---|---|---|---|---|---|---|---|---|
| S vs D | 363 | -34.0693 | -3.3688 | 0.0008 | 5 | -2.8112 | 0.0049 | -2.6324 | 0.0085 |
| EV vs D | 363 | -32.7415 | -3.2488 | 0.0012 | 5 | -2.7424 | 0.0061 | -2.5788 | 0.0099 |
| S vs EV | 363 | -1.3278 | -1.4709 | 0.1413 | 5 | -1.3108 | 0.1899 | -1.2462 | 0.2127 |
| S vs D, optimally solved days | 291 | -27.5745 | -2.7467 | 0.0060 | 5 | -2.3579 | 0.0184 | -2.2793 | 0.0227 |

Notes:
- The 291 optimally solved days are not consecutive (the 72 time-limit days are removed, mostly
  from November to February), so the lags in that row are lags in the filtered sequence, not
  calendar days. Treat that row as indicative.
- S vs EV is zero on 350 of 363 days, so its variance comes from a handful of days and the normal
  approximation is weak for that row with either variance.
