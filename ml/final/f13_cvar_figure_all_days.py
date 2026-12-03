"""
Final run, step 13: the lower tail of realized daily profit on all 363 test days.

f10 draws risk_return_frontier on the 121 days on which all six CVaR
configurations were solved, where the realized CVaR at alpha = 0.10 rests on
12 days. This figure uses the configurations solved on all 363 days instead,
D, the risk-neutral S, kappa = 0.5 and kappa = 1, and shows the empirical
distribution function of their realized daily profit, cut at the worst quarter
of days, as the cdf figures of Conejo et al. (2010, Sec. 4.3). Nothing is
solved here; the daily profits are read from the saved day files.

Usage (from the project folder): python ml/final/f13_cvar_figure_all_days.py

Input:  <out>/optimization_days/*_rn.parquet and *_cvar.parquet
Output: <out>/results_test/figures/profit_tail (pdf and png)
"""

import common  # noqa: F401  (puts ml/ on the path for config)
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

from config import ALPHAS, OPT_DAYS_DIR, OUT_DIR

fig_dir = OUT_DIR / "results_test" / "figures"

# Style of f10_results.py
WIDTH, SMALL = 6.3, 8
BLUE, DARK_ORANGE = "#1f5aa6", "#9c2f16"
plt.rcParams.update({"font.family": "serif", "mathtext.fontset": "cm", "font.size": 9, "axes.titlesize": 9,
                     "axes.labelsize": 9, "xtick.labelsize": 9, "ytick.labelsize": 9, "legend.fontsize": SMALL,
                     "axes.spines.top": False, "axes.spines.right": False, "axes.grid": True, "grid.alpha": 0.25,
                     "axes.axisbelow": True, "pdf.fonttype": 42})
money = matplotlib.ticker.StrMethodFormatter("{x:,.0f}")
SHARE = 0.25             # the figure shows the worst quarter of days


def read(part):
    return pd.concat([pd.read_parquet(f) for f in sorted(OPT_DAYS_DIR.glob(f"*_{part}.parquet"))], ignore_index=True)


rn = read("rn").pivot(index="date", columns="strategy", values="profit").sort_index()
cv = read("cvar")
cv = cv[cv["strategy"] == "S"]
assert len(rn) == 363, f"{len(rn)} test days, expected 363"

KAPPAS_SHOWN = [0.5, 1.0]


def ecdf(ax, profit, **style):
    x = np.sort(profit.to_numpy(dtype=float))
    ax.step(x, np.arange(1, len(x) + 1) / len(x), where="post", **style)


# One panel per CVaR setting, each against the risk-neutral S only: with two lines per panel,
# a thick light one and a thin dark one, the figure also reads in black and white. D is left out,
# since it lies almost on top of S; its numbers are in the table of the risk-averse results.
fig, axes = plt.subplots(len(ALPHAS), len(KAPPAS_SHOWN), figsize=(WIDTH, 4.6), sharex=True, sharey=True,
                         squeeze=False)
for row, alpha in enumerate(ALPHAS):
    for column, kappa in enumerate(KAPPAS_SHOWN):
        ax = axes[row, column]
        profit = cv[(cv["alpha"] == alpha) & (cv["kappa"] == kappa)].set_index("date")["profit"]
        assert set(profit.index) == set(rn.index), f"alpha {alpha}, kappa {kappa} is not solved on every test day"
        ecdf(ax, rn["S"], color=BLUE, alpha=0.45, linewidth=2.6, label="S, risk-neutral")
        ecdf(ax, profit, color=DARK_ORANGE, linewidth=1.2, label=f"κ = {kappa:g}")
        ax.set_ylim(0, SHARE)
        ax.set_xlim(-700, 600)
        ax.xaxis.set_major_formatter(money)
        ax.yaxis.set_major_formatter(matplotlib.ticker.PercentFormatter(1.0, decimals=0))
        ax.set_title(f"α = {alpha:.2f}, κ = {kappa:g}")
        ax.legend(loc="upper left", frameon=False)
for ax in axes[-1]:
    ax.set_xlabel("Realized daily profit (DKK)")
for ax in axes[:, 0]:
    ax.set_ylabel("Share of days with\nat most this profit")
fig.align_ylabels()
fig.tight_layout()
for suffix, extra in [("pdf", {"metadata": {"CreationDate": None}}), ("png", {"dpi": 200})]:
    fig.savefig(fig_dir / f"profit_tail.{suffix}", **extra)
print(f"wrote {fig_dir / 'profit_tail.pdf'}")
