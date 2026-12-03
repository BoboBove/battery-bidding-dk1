"""
Shared pieces of the final-run scripts in ml/final/.

Importing this module points the pipeline at the final-run configuration
(ml/final_run_config.json) unless ELPRIS_RUN_CONFIG is already set, and puts
ml/ on the import path. So every script in this folder starts with
"import common" and only then imports config and the pipeline modules.

The final-run scripts work on one period at a time:
  pretest  the days before the test period that the library and the validation
           need: earliest library candidate to the last validation day
  val      the validation period
  test     the test period. Only the final run touches it: a script refuses
           the test period unless it is started with --final-run on a clean
           git tree, so the commit hash written into the outputs identifies
           the code that made them.
"""

import hashlib
import json
import os
import subprocess
import sys
from datetime import datetime
from pathlib import Path

ML_DIR = Path(__file__).resolve().parent.parent
os.environ.setdefault("ELPRIS_RUN_CONFIG", str(ML_DIR / "final_run_config.json"))
sys.path.insert(0, str(ML_DIR))

import numpy as np          # noqa: E402
import pandas as pd         # noqa: E402
from scipy import stats     # noqa: E402

import config               # noqa: E402

WINTER_MONTHS = {11, 12, 1, 2}   # as in diagnostics/diag_common.py
PERIODS = {
    "pretest": (min(config.LIBRARY_CANDIDATES), config.VAL[1]),
    "val": config.VAL,
    "test": config.TEST,
}
LOG_DIR = config.OUT_DIR / "logs"
LOG_DIR.mkdir(parents=True, exist_ok=True)


# ---------------------------------------------------------------- provenance

def git(*args):
    return subprocess.run(["git", *args], cwd=ML_DIR, capture_output=True, text=True, check=True).stdout.strip()


def stamp():
    """
    What identifies a run: the commit of the code, whether tracked files differ
    from that commit, and the run configuration with its hash. It is written
    into every output of the final-run scripts.
    """
    text = config.RUN_CONFIG_PATH.read_text(encoding="utf-8")
    return {
        "run_name": config.RUN_NAME,
        "git_commit": git("rev-parse", "HEAD"),
        "git_dirty": bool(git("status", "--porcelain", "--untracked-files=no")),
        "config_file": config.RUN_CONFIG_PATH.name,
        "config_sha256": hashlib.sha256(text.encode("utf-8")).hexdigest(),
        "config": json.loads(text),
    }


STAMP = stamp()


def stamp_table(table):
    """Add the commit and the configuration hash as columns of a table."""
    return table.assign(git_commit=STAMP["git_commit"], git_dirty=STAMP["git_dirty"],
                        config_sha256=STAMP["config_sha256"])


def stamp_arrays(arrays):
    """Add the commit and the whole configuration to a dict of arrays that goes into an npz file."""
    return {**arrays, "git_commit": np.array(STAMP["git_commit"]), "git_dirty": np.array(STAMP["git_dirty"]),
            "config_sha256": np.array(STAMP["config_sha256"]), "config_json": np.array(json.dumps(STAMP["config"]))}


def write_stamp(path, **extra):
    """For outputs that cannot carry the stamp themselves (csv, md, png): a small JSON file next to them."""
    side = path.with_name(path.name + ".stamp.json")
    side.write_text(json.dumps({**STAMP, "written": f"{datetime.now():%Y-%m-%d %H:%M:%S}", **extra}, indent=1),
                    encoding="utf-8")


def add_period_argument(parser, choices=("pretest", "val", "test"), default=None):
    parser.add_argument("--period", choices=choices, default=default or choices[0],
                        help="which days to work on (default: %(default)s)")
    parser.add_argument("--final-run", action="store_true",
                        help="required for --period test; refuses a git tree with uncommitted changes")


def check_period(args):
    """The test period is only touched by the final run, from committed code."""
    if args.period != "test":
        return
    if not args.final_run:
        raise SystemExit("The test period is only touched in the final run. Add --final-run if this is it.")
    if STAMP["git_dirty"]:
        raise SystemExit("Uncommitted changes in tracked files. Commit them first, so the hash in the outputs "
                         "identifies the code of the final run.")


def period_days(table, period):
    """The rows of a table with a date column that belong to a period (both ends included)."""
    start, end = PERIODS[period]
    return table[table["date"].between(start, end)]


def before_test(table):
    """Drop every row of the test period or later. Used by everything that runs before the final run."""
    out = table[table["date"] < pd.Timestamp(config.TEST[0])]
    assert out["date"].max() < pd.Timestamp(config.TEST[0])
    return out


class Log:
    """Print with a time stamp and append the same line to a log file."""

    def __init__(self, name):
        self.path = LOG_DIR / f"{name}.log"
        self.file = open(self.path, "a", encoding="utf-8")
        self.line(f"START {name}  commit {STAMP['git_commit'][:10]}{' (uncommitted changes)' if STAMP['git_dirty'] else ''}"
                  f"  config {STAMP['config_sha256'][:10]}")

    def line(self, text=""):
        stamped = f"{datetime.now():%Y-%m-%d %H:%M:%S}  {text}"
        print(stamped, flush=True)
        self.file.write(stamped + "\n")
        self.file.flush()


def save_atomically(path, write):
    """Write to a temporary name, flush to disk, then rename (as in 09_optimize_days.py)."""
    tmp = path.with_name(path.name + ".tmp")
    with open(tmp, "wb") as f:
        write(f)
        f.flush()
        os.fsync(f.fileno())
    os.replace(tmp, path)


def keep_awake():
    """Keep Windows from sleeping while a long step runs (as in 09_optimize_days.py)."""
    if sys.platform == "win32":
        import atexit
        import ctypes
        ES_CONTINUOUS, ES_SYSTEM_REQUIRED = 0x80000000, 0x00000001
        ctypes.windll.kernel32.SetThreadExecutionState(ES_CONTINUOUS | ES_SYSTEM_REQUIRED)
        atexit.register(ctypes.windll.kernel32.SetThreadExecutionState, ES_CONTINUOUS)


# ---------------------------------------------------------------- statistics used in several steps

def season_masks(dates):
    """Day masks for all days, November to February, and March to October (as in diagnostics/diag_common.py)."""
    winter = np.array([pd.Timestamp(d).month in WINTER_MONTHS for d in dates])
    return {"all": np.ones(len(winter), dtype=bool), "Nov-Feb": winter, "Mar-Oct": ~winter}


def dm_uniform(diff, lag):
    """
    Diebold and Mariano (1995), as in diagnostics/18_thesis_checks.py and the
    thesis: DM = mean / sqrt(V / N) with V = gamma_0 + 2 * sum_{k=1..L} gamma_k
    (uniform window), gamma_k demeaned with the sample mean and divided by N.
    Returns (DM, V). DM is nan when V <= 0.
    """
    diff = np.asarray(diff, dtype=float)
    n = len(diff)
    centred = diff - diff.mean()
    gamma = [centred @ centred / n] + [centred[k:] @ centred[:-k] / n for k in range(1, lag + 1)]
    long_run = gamma[0] + 2 * sum(gamma[1:])
    if long_run <= 0:
        return np.nan, long_run
    return diff.mean() / np.sqrt(long_run / n), long_run


def p_one_sided(dm):
    """P-value of H1: mean difference > 0."""
    return float(1 - stats.norm.cdf(dm))


def p_two_sided(dm):
    return float(2 * (1 - stats.norm.cdf(abs(dm))))


def md_table(df, digits=2, index=False):
    """A pandas table as GitHub markdown (as in diagnostics/diag_common.py)."""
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

    lines = ["| " + " | ".join(str(c) for c in df.columns) + " |", "|" + "|".join("---" for _ in df.columns) + "|"]
    lines += ["| " + " | ".join(cell(x) for x in row) + " |" for row in df.itertuples(index=False)]
    return "\n".join(lines)


def duration(seconds):
    if seconds < 90:
        return f"{seconds:.0f} s"
    if seconds < 5400:
        return f"{seconds / 60:.0f} min"
    return f"{seconds / 3600:.1f} h"
