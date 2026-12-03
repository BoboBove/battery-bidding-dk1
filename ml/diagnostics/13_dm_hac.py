"""
Diagnostic 13: Diebold-Mariano tests with a Newey-West (HAC) variance (report Part 4).

The original test in 10_summarize.py divides the mean daily profit difference
by its sample standard deviation over sqrt(N), which assumes no serial
correlation. Here the variance of the mean is replaced by the Newey-West
long-run variance with a Bartlett kernel:

    V = gamma_0 + 2 * sum_{k=1..L} (1 - k / (L + 1)) * gamma_k,   DM = mean / sqrt(V / N)

Newey & West (1987), "A simple, positive semi-definite, heteroskedasticity
and autocorrelation consistent covariance matrix", Econometrica 55(3).
The lag L follows the common rule L = floor(4 * (N / 100)^(2/9)) from
Newey & West (1994). L = 7 (one week) is shown as a sensitivity check.

Output: ml/output/diagnostics/part4_dm.csv and parts/part4.md
"""

import numpy as np
import pandas as pd
from scipy import stats

from diag_common import DIAG_DIR, md_table, read_part, write_part


def original_dm(diff):
    """The statistic of 10_summarize.diebold_mariano, on the daily differences."""
    dm = diff.mean() / diff.std(ddof=1) * np.sqrt(len(diff))
    return dm, 2 * (1 - stats.norm.cdf(abs(dm)))


def newey_west_dm(diff, lags):
    """DM statistic with the Newey-West long-run variance, Bartlett weights and the given number of lags."""
    n = len(diff)
    centred = diff - diff.mean()
    long_run = centred @ centred / n
    for k in range(1, lags + 1):
        gamma_k = centred[k:] @ centred[:-k] / n
        long_run += 2 * (1 - k / (lags + 1)) * gamma_k
    dm = diff.mean() / np.sqrt(long_run / n)
    return dm, 2 * (1 - stats.norm.cdf(abs(dm)))


def rule_of_thumb_lag(n):
    return int(np.floor(4 * (n / 100) ** (2 / 9)))


rn = read_part("rn")
daily = rn.pivot(index="date", columns="strategy", values="profit").sort_index()
optimal = (rn[rn["strategy"] == "S"].set_index("date")["milp_status"] == "optimal").loc[daily.index]

# Each row: strategy B against strategy A, difference Pi^B - Pi^A as in step 10
comparisons = [
    ("S vs D", daily["S"] - daily["D"]),
    ("EV vs D", daily["EV"] - daily["D"]),
    ("S vs EV", daily["S"] - daily["EV"]),
    ("S vs D, optimally solved days", (daily["S"] - daily["D"])[optimal]),
]
rows = []
for name, diff in comparisons:
    d = diff.to_numpy()
    lag = rule_of_thumb_lag(len(d))
    dm0, p0 = original_dm(d)
    dm1, p1 = newey_west_dm(d, lag)
    dm7, p7 = newey_west_dm(d, 7)
    rows.append({"comparison": name, "N": len(d), "mean difference DKK/day": d.mean(),
                 "DM original": dm0, "p original": p0,
                 "NW lag": lag, "DM Newey-West": dm1, "p Newey-West": p1,
                 "DM NW lag 7": dm7, "p NW lag 7": p7})
table = pd.DataFrame(rows).set_index("comparison")
table.to_csv(DIAG_DIR / "part4_dm.csv")

text = f"""
## Part 4: Diebold-Mariano with Newey-West variance

Daily difference is `profit B - profit A` for "B vs A", so a negative DM means B earns less.
Two-sided p-values from the standard normal, as in step 10. "Original" is the step 10 formula
(sample standard deviation, no autocorrelation correction). Step 10 itself only prints S vs D and
S vs EV; the other two original values are the same formula applied to those differences.

**Lag choice:** Bartlett kernel with `L = floor(4 * (N/100)^(2/9))`, which gives L = 5 for both
N = 363 and N = 291. L = 7 (one week) is shown as a sensitivity check.

{md_table(table, digits=4)}

Notes:
- The 291 optimally solved days are not consecutive (the 72 time-limit days are removed, mostly
  from November to February), so the lags in that row are lags in the filtered sequence, not
  calendar days. Treat that row as indicative.
- S vs EV is zero on 350 of 363 days, so its variance comes from a handful of days and the normal
  approximation is weak for that row with either variance.
"""
write_part("part4.md", text)
print(table.round(4).to_string())
