"""
Shared helpers for the diagnostic scripts in ml/diagnostics/.

The diagnostics only read the saved inputs and day files. They never write
outside ml/output/diagnostics/ and never solve an optimization model.
"""

import sys
from pathlib import Path

import numpy as np
import pandas as pd

# The pipeline modules live one folder up, in ml/
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from config import OPT_DAYS_DIR, OUT_DIR, SCENARIOS_PATH  # noqa: E402

DIAG_DIR = OUT_DIR / "diagnostics"
PARTS_DIR = DIAG_DIR / "parts"     # one markdown fragment per part, joined by 14_build_report.py
PARTS_DIR.mkdir(parents=True, exist_ok=True)

WINTER_MONTHS = {11, 12, 1, 2}
SEASONS = ["all", "Nov-Feb", "Mar-Oct"]
TOL = 1e-6   # same tolerance as battery_models.TOL


def load_scenarios():
    """Actual prices, point forecast and scenarios for the 363 test days, as saved by step 6."""
    data = np.load(SCENARIOS_PATH)
    dates = pd.to_datetime([str(d) for d in data["dates"]])
    return dates, data["actual"], data["forecast"], data["scenarios"]


def season_masks(dates):
    """Boolean day masks for all days, November to February, and March to October."""
    winter = np.array([d.month in WINTER_MONTHS for d in dates])
    return {"all": np.ones(len(dates), dtype=bool), "Nov-Feb": winter, "Mar-Oct": ~winter}


def read_part(part):
    """All day tables of one part ("rn" or "cvar") stacked, as in 10_summarize.py."""
    files = sorted(OPT_DAYS_DIR.glob(f"*_{part}.parquet"))
    return pd.concat([pd.read_parquet(f) for f in files], ignore_index=True)


def md_table(df, digits=2, index=True):
    """A pandas table as GitHub markdown, with floats rounded to the given number of digits."""
    if index:
        df = df.reset_index()

    def cell(x):
        if isinstance(x, (bool, np.bool_)):
            return "yes" if x else "no"
        if isinstance(x, (float, np.floating)):
            return "n/a" if np.isnan(x) else f"{x:,.{digits}f}"
        if isinstance(x, (int, np.integer)):
            return f"{x:,}"
        return str(x)

    lines = ["| " + " | ".join(str(c) for c in df.columns) + " |",
             "|" + "|".join("---" for _ in df.columns) + "|"]
    for row in df.itertuples(index=False):
        lines.append("| " + " | ".join(cell(x) for x in row) + " |")
    return "\n".join(lines)


def write_part(name, text):
    """Save one markdown fragment of the report."""
    path = PARTS_DIR / name
    path.write_text(text.strip() + "\n", encoding="utf-8")
    print(f"wrote {path}")
