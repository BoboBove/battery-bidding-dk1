# Thesis figures

Written by `ml/diagnostics/20_thesis_figures.py` from the day files in `ml/output/optimization_days/` (original
run, 363 risk-neutral days and 121 CVaR days) and in `ml/output/diagnostics/optimization_days_demeaned/`
(recentred run, 363 days). Realized daily profit is the `profit` column, as in `thesis_checks.md`. Nothing
was solved and no existing file was changed. All amounts are DKK.

Commit with the script and the figures: `28b1b962841857dae0af83b92a7b8f5197203ad1`

## Figure 1: `ml/figures/thesis/daily_profit_by_strategy.pdf`

Realized daily profit on the 121 CVaR days (2024-10-01 to 2025-09-28, every third test day). Box
from the 25th to the 75th percentile, line at the median, whiskers at the 5th and 95th percentile, no outlier
dots. White diamond: mean. Dark-red x: mean of the 12 worst days (121 x 0.10 rounded down). Percentiles
are `numpy.percentile` with its default linear interpolation.

| strategy | N | mean | median | 5th pct | 25th pct | 75th pct | 95th pct | mean of the 12 worst days | worst day | days below 0 |
|---|---|---|---|---|---|---|---|---|---|---|
| Perfect foresight | 121 | 1,414.16 | 1,238.37 | 316.59 | 682.28 | 2,037.75 | 2,815.07 | 302.56 | 189.99 | 0 |
| D | 121 | 1,186.30 | 1,081.71 | 51.78 | 465.12 | 1,792.68 | 2,600.32 | 14.43 | -378.68 | 4 |
| S original | 121 | 1,163.31 | 1,093.88 | 7.47 | 462.27 | 1,703.58 | 2,583.43 | -23.38 | -331.37 | 6 |
| S recentred | 121 | 1,183.90 | 1,081.71 | 51.78 | 431.95 | 1,792.68 | 2,600.32 | 14.43 | -378.68 | 4 |
| CVaR, alpha = 0.10, kappa = 0.25 | 121 | 1,164.79 | 1,045.87 | 33.10 | 518.51 | 1,692.69 | 2,570.98 | -6.85 | -321.23 | 5 |
| CVaR, alpha = 0.10, kappa = 0.5 | 121 | 1,149.47 | 977.65 | 56.30 | 430.74 | 1,669.05 | 2,526.62 | 2.31 | -310.61 | 3 |
| CVaR, alpha = 0.10, kappa = 1 | 121 | 1,053.41 | 954.36 | 0.00 | 323.98 | 1,606.07 | 2,507.79 | -42.51 | -241.51 | 6 |
| CVaR, alpha = 0.20, kappa = 0.25 | 121 | 1,160.11 | 1,080.89 | 7.27 | 456.23 | 1,687.17 | 2,575.27 | -36.05 | -323.41 | 6 |
| CVaR, alpha = 0.20, kappa = 0.5 | 121 | 1,160.39 | 1,113.06 | 55.11 | 456.65 | 1,696.14 | 2,502.83 | 2.19 | -313.29 | 3 |
| CVaR, alpha = 0.20, kappa = 1 | 121 | 1,103.09 | 970.57 | 24.97 | 379.41 | 1,715.01 | 2,541.01 | -4.09 | -248.04 | 5 |

- **S recentred** is the recentred run's S on the same 121 dates (`*_rn.parquet` in
  `optimization_days_demeaned/`). Perfect foresight, D and S original are the original run's rows on those dates.
- **EV is left out.** Its realized daily profit differs from S original on 4 of the 121 CVaR
  days (13 of all 363 days; difference above 1e-6 DKK), so its box would repeat the S original box.
- **The y-axis is not capped.** Perfect foresight's 95th percentile is 2,815.07, against
  2,600.32 for the highest of the other strategies, so its whisker does not stretch the axis and no
  whisker value is written next to a box.

## Figure 2: `ml/figures/thesis/cumulative_profit.pdf`

Cumulative realized profit over the 363 test days (2024-10-01 to 2025-09-30), in thousand
DKK in the upper panel. The lower panel is the cumulative difference S - D in DKK for the original and the
recentred run. Nov-Feb is shaded. The two dropped DST days have no point.

Cumulative profit (DKK, not thousands):

| line | at 2024-10-31 (before Nov-Feb) | at 2025-02-28 (end of Nov-Feb) | earned within Nov-Feb | at 2025-09-30 (end of the year) |
|---|---|---|---|---|
| Perfect foresight | 39,716.32 | 173,801.17 | 134,084.85 | 533,890.67 |
| D | 34,280.15 | 120,627.08 | 86,346.93 | 443,517.82 |
| S original | 33,587.76 | 110,610.62 | 77,022.86 | 431,150.66 |
| S recentred | 34,109.49 | 119,593.77 | 85,484.27 | 442,416.75 |

Cumulative S - D (lower panel):

| line | at 2024-10-31 | at 2025-02-28 (end of Nov-Feb) | within Nov-Feb | at 2025-09-30 (end of the year) |
|---|---|---|---|---|
| S original - D | -692.39 | -10,016.46 | -9,324.07 | -12,367.16 |
| S recentred - D | -170.66 | -1,033.32 | -862.66 | -1,101.07 |

- **EV is left out.** EV of the original run differs from S original on 13 of the 363 days, and EV
  of the recentred run differs from D on 0 days.
- **The second panel was added.** In the upper panel D, S original and S recentred end within
  12,367.16
  DKK of each other on an axis that runs to 533,890.67, so the differences
  between them cannot be read there. The figure is 6.3 x 4.2 inches instead of 6.3 x 3.2 to make room.
- D and S recentred end 1,101.07 DKK apart and lie on top
  of each other in the upper panel. S recentred is drawn as a wide line underneath D so that both show, and the
  end labels of D, S recentred and S original are moved apart vertically with a thin leader line to each line end.

## Figure 3: `ml/figures/thesis/risk_return_frontier.pdf`

Mean daily profit against CVaR on the 121 CVaR days, 2 x 2 panels: alpha = 0.10 left and
alpha = 0.20 right, in-sample in the top row and realized in the bottom row. The blue line joins S at
kappa = 0 (risk-neutral), 0.25, 0.5, 1 in that order. D is the grey square. EV is left out.
Each panel has its own x-axis; the y-axis is shared within a row. Everything is computed from the day files, with
the definitions of `thesis_checks.md` B1:

- **In-sample x**: the mean over the 121 days of the CVaR at that alpha over the day's 100 scenario profits.
  S at kappa = 0: `cvar_rn` in the CVaR^max rows of `*_cvar.parquet`. CVaR configs: `in_sample_cvar`. D: computed
  from the saved schedule (`D_c`, `D_d` in `*_rn_arrays.npz`) on the scenarios in `scenarios_test.npz`.
- **In-sample y**: the mean of `in_sample_expected`; for D the mean scenario profit of its schedule.
- **Realized x**: the Rockafellar-Uryasev CVaR at that alpha of the 121 daily profits, with the fractional
  weight on the day at the boundary.
- **Realized y**: the mean realized daily profit.

The plotted values:

| alpha | point | realized CVaR | mean realized daily profit | mean in-sample CVaR | mean in-sample expected profit |
|---|---|---|---|---|---|
| 0.10 | D | 16.07 | 1,186.30 | 389.56 | 1,081.27 |
| 0.10 | S, kappa = 0 | -21.42 | 1,163.31 | 355.27 | 1,112.69 |
| 0.10 | S, kappa = 0.25 | -5.20 | 1,164.79 | 385.18 | 1,104.45 |
| 0.10 | S, kappa = 0.5 | 3.30 | 1,149.47 | 414.52 | 1,091.99 |
| 0.10 | S, kappa = 1 | -42.01 | 1,053.41 | 472.13 | 992.50 |
| 0.20 | D | 139.02 | 1,186.30 | 518.68 | 1,081.27 |
| 0.20 | S, kappa = 0 | 130.41 | 1,163.31 | 489.10 | 1,112.69 |
| 0.20 | S, kappa = 0.25 | 114.35 | 1,160.11 | 510.55 | 1,106.59 |
| 0.20 | S, kappa = 0.5 | 141.46 | 1,160.39 | 527.95 | 1,098.40 |
| 0.20 | S, kappa = 1 | 103.03 | 1,103.09 | 564.30 | 1,039.20 |

## Style

All three figures use `thesis_style()` in the script: matplotlib, serif font, mathtext fontset "cm", base size 9
(size 8 for the x tick labels of Figure 1, the legend and the labels inside the panels), no top and right
spines, grid alpha 0.25, no figure titles, width 6.3 inches, PDF with embedded TrueType fonts
(`pdf.fonttype` 42) and a 200 dpi PNG. Colours: D grey #555555, S original #1f5aa6, S recentred #7fa7d9,
perfect foresight black, CVaR configs #f4a261, #e76f51, #9c2f16 for kappa = 0.25, 0.5, 1.
`ml/diagnostics/copy_figures_to_latex.py` copies the PDFs to the `figures/` folder of the LaTeX project.
