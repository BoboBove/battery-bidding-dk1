"""
Diagnostic 20: three figures for the results section of the thesis.

Figure 1 (daily_profit_by_strategy): the distribution of the realized daily
profit per strategy on the 121 CVaR days. Figure 2 (cumulative_profit): the
cumulative realized profit over the 363 test days, with the cumulative
difference S - D in a second panel. Figure 3 (risk_return_frontier): mean
daily profit against CVaR on the 121 CVaR days, in-sample and realized, for
both values of alpha.

Reads the day files of the original run (ml/output/optimization_days/) and of
the recentred run (ml/output/diagnostics/optimization_days_demeaned/), and the
scenarios in ml/output/scenarios_test.npz for the in-sample numbers of D.
Realized daily profit is the `profit` column, as in 18_thesis_checks.py.
Nothing is solved and no existing file is changed.

All three figures use thesis_style() and are 6.3 inches wide.

Usage (from the folder that contains ml/):
  python ml/diagnostics/20_thesis_figures.py

Output: ml/figures/thesis/daily_profit_by_strategy.pdf and .png
        ml/figures/thesis/cumulative_profit.pdf and .png
        ml/figures/thesis/risk_return_frontier.pdf and .png
        ml/output/diagnostics/thesis_figures.md

ml/diagnostics/copy_figures_to_latex.py copies the PDFs to the LaTeX folder.
"""

import subprocess
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from matplotlib.lines import Line2D
from matplotlib.path import Path as LinePath

from diag_common import DIAG_DIR, TOL, load_scenarios, read_part
from run_tools import load_arrays, read_days
# diag_common puts ml/ on the import path, so config is imported after it
from config import ALPHAS, FIG_DIR, KAPPAS, OPT_DAYS_DIR

DEMEANED_DIR = DIAG_DIR / "optimization_days_demeaned"
THESIS_FIG_DIR = FIG_DIR / "thesis"
THESIS_FIG_DIR.mkdir(parents=True, exist_ok=True)

WIDTH = 6.3                                   # inches, the text width of the thesis
BLACK, GREY, BLUE, LIGHT_BLUE = "black", "#555555", "#1f5aa6", "#7fa7d9"
ORANGES = ["#f4a261", "#e76f51", "#9c2f16"]   # kappa 0.25, 0.5, 1
DARK_RED = "#8b0000"
SHADE = {"color": "grey", "alpha": 0.1, "linewidth": 0}
SMALL = 8                                     # tick labels where space is tight, legends and labels inside the panels


def thesis_style():
    """
    The one style of all thesis figures: serif text with Computer Modern
    maths, base size 9, no top and right spines, a light grid, and fonts
    embedded in the PDF as TrueType (type 42).
    """
    plt.rcParams.update({
        "font.family": "serif",
        "mathtext.fontset": "cm",
        "font.size": 9,
        "axes.titlesize": 9,
        "axes.labelsize": 9,
        "xtick.labelsize": 9,
        "ytick.labelsize": 9,
        "legend.fontsize": SMALL,
        "axes.spines.top": False,
        "axes.spines.right": False,
        "axes.grid": True,
        "grid.alpha": 0.25,
        "axes.axisbelow": True,
        "pdf.fonttype": 42,
    })


thesis_style()


# ---------------------------------------------------------------- helpers

def dkk(x):
    return f"{x:,.2f}"


def table(header, rows):
    """A markdown table from a header and rows of already formatted cells."""
    lines = ["| " + " | ".join(header) + " |", "|" + "|".join("---" for _ in header) + "|"]
    lines += ["| " + " | ".join(str(c) for c in row) + " |" for row in rows]
    return "\n".join(lines)


def worst_mean(profits, k):
    """Mean of the k lowest values."""
    return float(np.sort(np.asarray(profits, dtype=float))[:k].mean())


def cvar(profits, alpha):
    """battery_models.cvar: the Rockafellar-Uryasev value, exact for equally likely outcomes."""
    r = np.asarray(profits, dtype=float)
    return max(z - np.mean(np.maximum(z - r, 0.0)) / alpha for z in r)


def save(fig, name):
    # No creation date in the PDF, so a rerun on the same data gives the same file
    fig.savefig(THESIS_FIG_DIR / f"{name}.pdf", metadata={"CreationDate": None})
    fig.savefig(THESIS_FIG_DIR / f"{name}.png", dpi=200)
    plt.close(fig)


def spread_labels(ax, ys, gap):
    """
    Heights in points (relative to the data heights ys) for labels that must
    not overlap: labels closer than gap points are moved apart, and each
    group of moved labels stays centred on its points.
    """
    heights = np.array([ax.transData.transform((0, y))[1] for y in ys]) * 72 / ax.figure.dpi
    order = np.argsort(heights)
    placed = heights.copy()
    for a, b in zip(order[:-1], order[1:]):
        placed[b] = max(placed[b], placed[a] + gap)
    moved = ~np.isclose(placed, heights)
    for a, b in zip(order[:-1], order[1:]):      # a label pushed by its neighbour belongs to that neighbour's group
        moved[a] |= moved[b]
    if moved.any():
        placed[moved] -= (placed[moved] - heights[moved]).mean()
    return placed - heights


def end_labels(ax, x, ys, labels, colours, gap=10):
    """Write each label to the right of the last point of its line, moved vertically where they would overlap."""
    for y, label, colour, shift in zip(ys, labels, colours, spread_labels(ax, ys, gap)):
        ax.annotate(label, (x, y), xytext=(14, shift), textcoords="offset points", ha="left", va="center",
                    fontsize=SMALL, color=colour, annotation_clip=False,
                    arrowprops={"arrowstyle": "-", "color": colour, "linewidth": 0.5, "shrinkA": 1, "shrinkB": 2})


def point_label(ax, x, y, label, offset, colour):
    """Write a label next to a point, moved by offset (in points) and anchored on the side that faces the point."""
    dx, dy = offset
    return ax.annotate(label, (x, y), xytext=offset, textcoords="offset points", fontsize=SMALL, color=colour,
                       ha="left" if dx > 0 else "right" if dx < 0 else "center",
                       va="bottom" if dy > 0 else "top" if dy < 0 else "center")


def label_problems(ax, texts, points, path):
    """
    What is wrong with the point labels of one panel, as a list of sentences:
    a label that leaves the panel, lies on another label, comes within one
    point of a marker (radius 2.5 points) or crosses the line through path.
    Call after fig.canvas.draw().
    """
    renderer = ax.figure.canvas.get_renderer()
    pixels = ax.figure.dpi / 72                # pixels per point
    panel = ax.get_window_extent(renderer)
    boxes = [t.get_window_extent(renderer) for t in texts]
    markers = ax.transData.transform(points)
    segments = [LinePath(ax.transData.transform([a, b])) for a, b in zip(path[:-1], path[1:])]
    problems = []
    for i, (t, box) in enumerate(zip(texts, boxes)):
        name = f"{ax.get_title()}: label {t.get_text()}"
        if box.x0 < panel.x0 or box.x1 > panel.x1 or box.y0 < panel.y0 or box.y1 > panel.y1:
            problems.append(f"{name} leaves the panel")
        if any(box.padded(3.5 * pixels).contains(x, y) for x, y in markers):
            problems.append(f"{name} touches a marker")
        if any(s.intersects_bbox(box.padded(pixels), filled=False) for s in segments):
            problems.append(f"{name} crosses the line")
        problems += [f"{name} overlaps label {u.get_text()}" for u, other in zip(texts[i + 1:], boxes[i + 1:])
                     if box.overlaps(other)]
    return problems


# ---------------------------------------------------------------- data

rn = read_part("rn")
cv = read_part("cvar")
rd = read_days(DEMEANED_DIR)

profit = rn.pivot(index="date", columns="strategy", values="profit").sort_index()
profit_rec = rd.pivot(index="date", columns="strategy", values="profit").sort_index()
date_strings = list(profit.index)
assert list(profit_rec.index) == date_strings
assert np.allclose(profit["D"], profit_rec["D"], atol=1e-6) and np.allclose(profit["PF"], profit_rec["PF"], atol=1e-6)
dates = pd.to_datetime(date_strings)
n_days = len(dates)

cv_s = cv[cv["strategy"] == "S"].copy()
cv_s["config"] = [f"a={a:.2f} k={k:.2f}" for a, k in zip(cv_s["alpha"], cv_s["kappa"])]
cvar_dates = sorted(cv_s["date"].unique())
cvar_profit = cv_s.pivot(index="date", columns="config", values="profit").loc[cvar_dates]
n_cvar = len(cvar_dates)
k10 = int(np.floor(0.10 * n_cvar))            # whole days in the worst 10%

# EV is left out of both figures; these counts say why
ev_differs = int((np.abs(profit["EV"] - profit["S"]) > TOL).sum())
ev_differs_cvar = int((np.abs(profit.loc[cvar_dates, "EV"] - profit.loc[cvar_dates, "S"]) > TOL).sum())
ev_rec_differs = int((np.abs(profit_rec["EV"] - profit_rec["D"]) > TOL).sum())


# ---------------------------------------------------------------- Figure 1: daily profit by strategy, CVaR days

# name in the table, x tick label, colour, daily profits
boxes = [
    ("Perfect foresight", "Perfect\nforesight", BLACK, profit.loc[cvar_dates, "PF"]),
    ("D", "D", GREY, profit.loc[cvar_dates, "D"]),
    ("S original", "S\noriginal", BLUE, profit.loc[cvar_dates, "S"]),
    ("S recentred", "S\nrecentred", LIGHT_BLUE, profit_rec.loc[cvar_dates, "S"]),
]
for alpha in ALPHAS:
    for kappa, colour in zip(KAPPAS, ORANGES):
        boxes.append((f"CVaR, alpha = {alpha:.2f}, kappa = {kappa:g}", f"κ={kappa:g}", colour,
                      cvar_profit[f"a={alpha:.2f} k={kappa:.2f}"]))
WHITE_MEDIAN = {BLACK, GREY, BLUE, ORANGES[2]}      # fills too dark for a black median line

n_bench = len(boxes) - len(ALPHAS) * len(KAPPAS)
# The benchmark boxes stand 1.15 apart instead of 1, so that the tick labels
# "S original" and "S recentred" do not run into each other
BENCH_STEP = 1.15
positions = np.concatenate([np.arange(n_bench) * BENCH_STEP,
                            (n_bench - 1) * BENCH_STEP + 1 + np.arange(len(boxes) - n_bench)])
box_stats, fig1_rows = [], []
for name, _, _, values in boxes:
    p = values.to_numpy(dtype=float)
    assert len(p) == n_cvar
    q05, q25, q50, q75, q95 = np.percentile(p, [5, 25, 50, 75, 95])
    box_stats.append({"med": q50, "q1": q25, "q3": q75, "whislo": q05, "whishi": q95, "mean": p.mean(),
                      "worst": worst_mean(p, k10)})
    fig1_rows.append([name, len(p), dkk(p.mean()), dkk(q50), dkk(q05), dkk(q25), dkk(q75), dkk(q95),
                      dkk(worst_mean(p, k10)), dkk(p.min()), int((p < 0).sum())])

fig, ax = plt.subplots(figsize=(WIDTH, 3.6))
drawn = ax.bxp(box_stats, positions=positions, widths=0.6, showfliers=False, patch_artist=True,
               boxprops={"linewidth": 0.6, "edgecolor": "black"}, whiskerprops={"linewidth": 0.8, "color": "black"},
               capprops={"linewidth": 0.8, "color": "black"}, medianprops={"linewidth": 1.2})
for patch, median, (_, _, colour, _) in zip(drawn["boxes"], drawn["medians"], boxes):
    patch.set_facecolor(colour)
    median.set_color("white" if colour in WHITE_MEDIAN else "black")
ax.plot(positions, [s["mean"] for s in box_stats], linestyle="none", marker="D", markersize=4.5,
        markerfacecolor="white", markeredgecolor="black", markeredgewidth=0.7, zorder=4)
ax.plot(positions, [s["worst"] for s in box_stats], linestyle="none", marker="x", markersize=4.5,
        color=DARK_RED, markeredgewidth=1.2, zorder=4)
ax.axhline(0, color="black", linewidth=0.5, zorder=1)

# Separators between benchmarks | alpha 0.10 | alpha 0.20, and the group names under the kappa labels
ax.grid(axis="x", visible=False)
for i, alpha in enumerate(ALPHAS):
    group = positions[n_bench + i * len(KAPPAS):][:len(KAPPAS)]
    ax.axvline(group[0] - 0.5, ymax=0.84, color="black", linewidth=0.5, alpha=0.5)      # stops below the legend
    under = ax.get_xaxis_transform()
    ax.plot([group[0] - 0.3, group[-1] + 0.3], [-0.105, -0.105], color="black", linewidth=0.6,
            transform=under, clip_on=False)
    ax.text(group.mean(), -0.125, f"CVaR, α = {alpha:.2f}", transform=under, ha="center", va="top")
ax.set_xticks(positions, [label for _, label, _, _ in boxes])
ax.tick_params(axis="x", length=0, labelsize=SMALL)      # "S recentred" is wider than its box slot at size 9
ax.set_ylim(top=1.2 * max(s["whishi"] for s in box_stats))      # room for the legend above the whiskers
ax.set_xlim(positions[0] - 0.6, positions[-1] + 0.6)
ax.set_ylabel("Realized daily profit (DKK)")
ax.yaxis.set_major_formatter(matplotlib.ticker.StrMethodFormatter("{x:,.0f}"))
ax.legend(handles=[
    Line2D([], [], linestyle="none", marker="D", markersize=4.5, markerfacecolor="white", markeredgecolor="black",
           markeredgewidth=0.7, label="Mean"),
    Line2D([], [], linestyle="none", marker="x", markersize=4.5, color=DARK_RED, markeredgewidth=1.2,
           label=f"Mean of the {k10} worst days (worst 10%)"),
], loc="upper right", frameon=False, fontsize=SMALL, handletextpad=0.3, borderaxespad=0.1)
fig.tight_layout()
save(fig, "daily_profit_by_strategy")

other_top = max(s["whishi"] for s in box_stats[1:])


# ---------------------------------------------------------------- Figure 2: cumulative profit, all test days

lines = [
    ("Perfect foresight", BLACK, profit["PF"]),
    ("D", GREY, profit["D"]),
    ("S original", BLUE, profit["S"]),
    ("S recentred", LIGHT_BLUE, profit_rec["S"]),
]
cumulative = {name: values.to_numpy(dtype=float).cumsum() for name, _, values in lines}
difference = {"S original − D": cumulative["S original"] - cumulative["D"],
              "S recentred − D": cumulative["S recentred"] - cumulative["D"]}

winter_start, winter_end = pd.Timestamp("2024-11-01"), pd.Timestamp("2025-03-01")
last_winter_day = int(np.where(dates < winter_end)[0][-1])
before_winter = int(np.where(dates < winter_start)[0][-1])
month_starts = pd.date_range(dates[0], dates[-1], freq="MS")
month_labels = [f"{d:%b}\n{d:%Y}" if i == 0 or d.month == 1 else f"{d:%b}" for i, d in enumerate(month_starts)]

fig, (top, bottom) = plt.subplots(2, 1, figsize=(WIDTH, 4.2), sharex=True, height_ratios=[3, 1])
# D and S recentred end 1,101 DKK apart, less than a line width here, so S
# recentred is drawn wide and underneath to keep both visible
widths = {"Perfect foresight": 1.2, "D": 0.9, "S original": 1.2, "S recentred": 2.6}
for name, colour, _ in lines:
    top.plot(dates, cumulative[name] / 1000, color=colour, linewidth=widths[name],
             zorder=2 if name == "S recentred" else 3)
for (name, values), colour in zip(difference.items(), [BLUE, LIGHT_BLUE]):
    bottom.plot(dates, values, color=colour, linewidth=1.2)
bottom.axhline(0, color="black", linewidth=0.5, zorder=1)
for ax in (top, bottom):
    ax.axvspan(winter_start, winter_end, **SHADE)
    ax.yaxis.set_major_formatter(matplotlib.ticker.StrMethodFormatter("{x:,.0f}"))
top.text(winter_start + (winter_end - winter_start) / 2, 0.97, "Nov–Feb", transform=top.get_xaxis_transform(),
         ha="center", va="top", fontsize=SMALL, color=GREY)
top.set_ylim(bottom=0)
top.set_ylabel("Cumulative realized profit\n(thousand DKK)")
bottom.set_ylabel("Cumulative\nS − D (DKK)")
bottom.set_xlabel("Delivery date")
bottom.set_xticks(month_starts, month_labels)
bottom.set_xlim(dates[0], dates[-1])
fig.align_ylabels()
fig.tight_layout(rect=(0, 0, 0.81, 1), h_pad=0.6)
fig.canvas.draw()                      # the labels are placed from the final positions of the line ends
end_labels(top, dates[-1], [cumulative[name][-1] / 1000 for name, _, _ in lines], [name for name, _, _ in lines],
           [colour for _, colour, _ in lines])
end_labels(bottom, dates[-1], [values[-1] for values in difference.values()], list(difference), [BLUE, LIGHT_BLUE])
save(fig, "cumulative_profit")

fig2_rows = []
for name, _, _ in lines:
    c = cumulative[name]
    fig2_rows.append([name, dkk(c[before_winter]), dkk(c[last_winter_day]), dkk(c[last_winter_day] - c[before_winter]),
                      dkk(c[-1])])
diff_rows = [[name.replace("−", "-"), dkk(values[before_winter]), dkk(values[last_winter_day]),
              dkk(values[last_winter_day] - values[before_winter]), dkk(values[-1])]
             for name, values in difference.items()]


# ---------------------------------------------------------------- Figure 3: risk-return frontier, CVaR days

scenario_dates, _, _, scenarios = load_scenarios()
assert [d.strftime("%Y-%m-%d") for d in scenario_dates] == date_strings
cv_max = cv[cv["strategy"] == "CVaRmax"]
s_rn_expected = rn[rn["strategy"] == "S"].set_index("date").loc[cvar_dates, "in_sample_expected"]
# Profit of the D schedule in each of the day's 100 scenarios, as in thesis_checks.md B1
d_schedules = [load_arrays(OPT_DAYS_DIR, d) for d in cvar_dates]
d_scenario_profits = np.array([scenarios[date_strings.index(d)] @ (a["D_d"] - a["D_c"])
                               for d, a in zip(cvar_dates, d_schedules)])
assert d_scenario_profits.shape[0] == n_cvar

# (row, alpha) -> the S points in the order kappa = 0, 0.25, 0.5, 1 and the D point, as (CVaR, mean profit)
KAPPA_PATH = [0.0] + list(KAPPAS)
frontier = {}
for alpha in ALPHAS:
    config_rows = [cv_s[cv_s["config"] == f"a={alpha:.2f} k={kappa:.2f}"].set_index("date").loc[cvar_dates]
                   for kappa in KAPPAS]
    cvar_rn = cv_max[cv_max["alpha"] == alpha].set_index("date").loc[cvar_dates, "cvar_rn"]
    frontier["in-sample", alpha] = {
        "S": [(cvar_rn.mean(), s_rn_expected.mean())]
             + [(r["in_sample_cvar"].mean(), r["in_sample_expected"].mean()) for r in config_rows],
        "D": (np.mean([cvar(p, alpha) for p in d_scenario_profits]), d_scenario_profits.mean(axis=1).mean()),
    }
    realized = [profit.loc[cvar_dates, "S"]] + [r["profit"] for r in config_rows]
    frontier["realized", alpha] = {
        "S": [(cvar(p, alpha), p.mean()) for p in realized],
        "D": (cvar(profit.loc[cvar_dates, "D"], alpha), profit.loc[cvar_dates, "D"].mean()),
    }

# Where each label sits relative to its point, in points (right, up), for the
# S points in the order of KAPPA_PATH and then D. Chosen per panel by looking
# at the PNG; label_problems() below fails the run if the data ever moves a
# label onto the line, a marker, another label or the panel edge.
LABEL_OFFSETS = {
    ("in-sample", 0.10): [(0, 5), (4, 4), (4, 4), (-6, -2), (6, 0)],
    ("in-sample", 0.20): [(0, 5), (4, 4), (4, 4), (-6, -2), (6, 0)],
    ("realized", 0.10): [(0, 5), (4, 4), (6, 0), (5, -4), (0, 5)],
    ("realized", 0.20): [(0, 5), (0, -5), (6, 0), (5, -4), (0, 5)],
}
# Horizontal margin per panel, as a share of the data range. The realized alpha = 0.20 panel has its
# rightmost point (kappa = 0.5) labelled on the right and needs the room for it.
X_MARGIN = {("realized", 0.20): 0.33}
ROW_NAMES = {"in-sample": "In-sample", "realized": "Realized"}
# The x labels are wider than a panel at size 9, so they break after the comma
X_LABELS = {"in-sample": "mean CVaR within a day,\nα = {alpha:.2f} (DKK)",
            "realized": f"CVaR across the {n_cvar} days,\nα = {{alpha:.2f}} (DKK)"}

fig, axes = plt.subplots(2, 2, figsize=(WIDTH, 5.2), sharey="row")
labelled = []
for row, kind in zip(axes, ROW_NAMES):
    for ax, alpha in zip(row, ALPHAS):
        s_points, d_point = frontier[kind, alpha]["S"], frontier[kind, alpha]["D"]
        ax.plot(*zip(*s_points), color=BLUE, linewidth=1.2, marker="o", markersize=5, zorder=3)
        ax.plot(*d_point, linestyle="none", marker="s", markersize=5, color=GREY, zorder=3)
        ax.margins(x=X_MARGIN.get((kind, alpha), 0.16), y=0.14)      # room for the labels around the outer points
        ax.set_title(f"{ROW_NAMES[kind]}, α = {alpha:.2f}")
        ax.set_xlabel(X_LABELS[kind].format(alpha=alpha))
        ax.yaxis.set_major_formatter(matplotlib.ticker.StrMethodFormatter("{x:,.0f}"))
        names = [f"κ={kappa:g}" for kappa in KAPPA_PATH] + ["D"]
        colours = [BLUE] * len(KAPPA_PATH) + [GREY]
        texts = [point_label(ax, x, y, name, offset, colour) for (x, y), name, offset, colour
                 in zip(s_points + [d_point], names, LABEL_OFFSETS[kind, alpha], colours)]
        labelled.append((ax, texts, s_points + [d_point], s_points))
    row[0].set_ylabel(f"Mean daily profit,\n{kind} (DKK)")
fig.align_ylabels()
fig.tight_layout(h_pad=1.2, w_pad=1.0)
fig.canvas.draw()
problems = [p for item in labelled for p in label_problems(*item)]
save(fig, "risk_return_frontier")          # saved first, so a failing check can be looked at in the PNG
assert not problems, "\n".join(problems)

fig3_rows = []
for alpha in ALPHAS:
    for i, name in enumerate(["D"] + [f"S, kappa = {kappa:g}" for kappa in KAPPA_PATH]):
        (x_real, y_real), (x_in, y_in) = [frontier[kind, alpha]["D"] if i == 0 else frontier[kind, alpha]["S"][i - 1]
                                          for kind in ["realized", "in-sample"]]
        fig3_rows.append([f"{alpha:.2f}", name, dkk(x_real), dkk(y_real), dkk(x_in), dkk(y_in)])


# ---------------------------------------------------------------- the markdown file

# The commit that holds this script. Empty on the first run, before the script is committed.
this_file = Path(__file__).resolve()
commit = subprocess.run(["git", "log", "-1", "--format=%H", "--", this_file.name], cwd=this_file.parent,
                        capture_output=True, text=True).stdout.strip()

pf = box_stats[0]
text = f"""# Thesis figures

Written by `ml/diagnostics/20_thesis_figures.py` from the day files in `ml/output/optimization_days/` (original
run, {n_days} risk-neutral days and {n_cvar} CVaR days) and in `ml/output/diagnostics/optimization_days_demeaned/`
(recentred run, {n_days} days). Realized daily profit is the `profit` column, as in `thesis_checks.md`. Nothing
was solved and no existing file was changed. All amounts are DKK.

Commit with the script and the figures: {f"`{commit}`" if commit else "not committed yet"}

## Figure 1: `ml/figures/thesis/daily_profit_by_strategy.pdf`

Realized daily profit on the {n_cvar} CVaR days ({cvar_dates[0]} to {cvar_dates[-1]}, every third test day). Box
from the 25th to the 75th percentile, line at the median, whiskers at the 5th and 95th percentile, no outlier
dots. White diamond: mean. Dark-red x: mean of the {k10} worst days ({n_cvar} x 0.10 rounded down). Percentiles
are `numpy.percentile` with its default linear interpolation.

{table(["strategy", "N", "mean", "median", "5th pct", "25th pct", "75th pct", "95th pct",
        f"mean of the {k10} worst days", "worst day", "days below 0"], fig1_rows)}

- **S recentred** is the recentred run's S on the same {n_cvar} dates (`*_rn.parquet` in
  `optimization_days_demeaned/`). Perfect foresight, D and S original are the original run's rows on those dates.
- **EV is left out.** Its realized daily profit differs from S original on {ev_differs_cvar} of the {n_cvar} CVaR
  days ({ev_differs} of all {n_days} days; difference above 1e-6 DKK), so its box would repeat the S original box.
- **The y-axis is not capped.** Perfect foresight's 95th percentile is {dkk(pf["whishi"])}, against
  {dkk(other_top)} for the highest of the other strategies, so its whisker does not stretch the axis and no
  whisker value is written next to a box.

## Figure 2: `ml/figures/thesis/cumulative_profit.pdf`

Cumulative realized profit over the {n_days} test days ({date_strings[0]} to {date_strings[-1]}), in thousand
DKK in the upper panel. The lower panel is the cumulative difference S - D in DKK for the original and the
recentred run. Nov-Feb is shaded. The two dropped DST days have no point.

Cumulative profit (DKK, not thousands):

{table(["line", f"at {date_strings[before_winter]} (before Nov-Feb)", f"at {date_strings[last_winter_day]} (end of Nov-Feb)",
        "earned within Nov-Feb", f"at {date_strings[-1]} (end of the year)"], fig2_rows)}

Cumulative S - D (lower panel):

{table(["line", f"at {date_strings[before_winter]}", f"at {date_strings[last_winter_day]} (end of Nov-Feb)", "within Nov-Feb",
        f"at {date_strings[-1]} (end of the year)"], diff_rows)}

- **EV is left out.** EV of the original run differs from S original on {ev_differs} of the {n_days} days, and EV
  of the recentred run differs from D on {ev_rec_differs} days.
- **The second panel was added.** In the upper panel D, S original and S recentred end within
  {dkk(max(cumulative[n][-1] for n in ["D", "S original", "S recentred"]) - min(cumulative[n][-1] for n in ["D", "S original", "S recentred"]))}
  DKK of each other on an axis that runs to {dkk(cumulative["Perfect foresight"][-1])}, so the differences
  between them cannot be read there. The figure is {WIDTH} x 4.2 inches instead of {WIDTH} x 3.2 to make room.
- D and S recentred end {dkk(abs(cumulative["D"][-1] - cumulative["S recentred"][-1]))} DKK apart and lie on top
  of each other in the upper panel. S recentred is drawn as a wide line underneath D so that both show, and the
  end labels of D, S recentred and S original are moved apart vertically with a thin leader line to each line end.

## Figure 3: `ml/figures/thesis/risk_return_frontier.pdf`

Mean daily profit against CVaR on the {n_cvar} CVaR days, 2 x 2 panels: alpha = {ALPHAS[0]:.2f} left and
alpha = {ALPHAS[1]:.2f} right, in-sample in the top row and realized in the bottom row. The blue line joins S at
kappa = 0 (risk-neutral), {", ".join(f"{kappa:g}" for kappa in KAPPAS)} in that order. D is the grey square. EV is left out.
Each panel has its own x-axis; the y-axis is shared within a row. Everything is computed from the day files, with
the definitions of `thesis_checks.md` B1:

- **In-sample x**: the mean over the {n_cvar} days of the CVaR at that alpha over the day's 100 scenario profits.
  S at kappa = 0: `cvar_rn` in the CVaR^max rows of `*_cvar.parquet`. CVaR configs: `in_sample_cvar`. D: computed
  from the saved schedule (`D_c`, `D_d` in `*_rn_arrays.npz`) on the scenarios in `scenarios_test.npz`.
- **In-sample y**: the mean of `in_sample_expected`; for D the mean scenario profit of its schedule.
- **Realized x**: the Rockafellar-Uryasev CVaR at that alpha of the {n_cvar} daily profits, with the fractional
  weight on the day at the boundary.
- **Realized y**: the mean realized daily profit.

The plotted values:

{table(["alpha", "point", "realized CVaR", "mean realized daily profit", "mean in-sample CVaR",
        "mean in-sample expected profit"], fig3_rows)}

## Style

All three figures use `thesis_style()` in the script: matplotlib, serif font, mathtext fontset "cm", base size 9
(size {SMALL} for the x tick labels of Figure 1, the legend and the labels inside the panels), no top and right
spines, grid alpha 0.25, no figure titles, width {WIDTH} inches, PDF with embedded TrueType fonts
(`pdf.fonttype` 42) and a 200 dpi PNG. Colours: D grey {GREY}, S original {BLUE}, S recentred {LIGHT_BLUE},
perfect foresight black, CVaR configs {", ".join(ORANGES)} for kappa = {", ".join(f"{kappa:g}" for kappa in KAPPAS)}.
`ml/diagnostics/copy_figures_to_latex.py` copies the PDFs to the `figures/` folder of the LaTeX project.
"""
path = DIAG_DIR / "thesis_figures.md"
path.write_text(text, encoding="utf-8")
print(f"wrote {path}")
