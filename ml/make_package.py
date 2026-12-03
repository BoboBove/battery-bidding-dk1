"""
Build a zip with only what the optimization run needs on another machine.

Included: the optimization code, config.py, requirements.txt, README.md,
check_setup.py with its Mac reference values, collect_results.py, and the two
input files the optimization reads. scenarios_test.npz holds the scenarios,
the point forecast and the actual prices; imbalance_prices_test.parquet holds
the imbalance prices.

Left out: the ML pipeline (steps 0-8, not needed to optimize), raw data,
figures, old optimization results, __pycache__ and virtual environments.

The zip keeps the ml/ folder structure, so all relative paths work after
unpacking. Usage (on the Mac): python3 ml/make_package.py
"""

import zipfile
from pathlib import Path

from config import IMBALANCE_PATH, ML_DIR, REFERENCE_PATH, SCENARIOS_PATH

PROJECT_DIR = ML_DIR.parent
ZIP_PATH = PROJECT_DIR / "elpris_optimization_package.zip"
ROOT = "elpris_run"   # the folder the zip unpacks to

files = [ML_DIR / name for name in [
    "config.py", "battery_models.py", "optimization_runs.py",
    "09_optimize_days.py", "10_summarize.py",
    "check_setup.py", "collect_results.py",
    "requirements.txt", "README.md",
]] + [REFERENCE_PATH, SCENARIOS_PATH, IMBALANCE_PATH]

missing = [f.name for f in files if not f.exists()]
assert not missing, f"missing files: {missing} (run check_setup.py --make-reference for the reference)"

with zipfile.ZipFile(ZIP_PATH, "w", compression=zipfile.ZIP_DEFLATED) as z:
    for f in files:
        z.write(f, f"{ROOT}/{f.relative_to(PROJECT_DIR).as_posix()}")

print(f"Built {ZIP_PATH} ({ZIP_PATH.stat().st_size / 1e6:.1f} MB):")
with zipfile.ZipFile(ZIP_PATH) as z:
    for info in z.infolist():
        print(f"  {info.filename:<60} {info.file_size / 1e3:9.1f} kB")
