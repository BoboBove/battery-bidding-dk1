"""
Zip the finished day files, so the results can be brought back to the Mac.

Only complete day files are included (no .tmp files from an interrupted
write). The zip keeps the path ml/output/optimization_days/, so unpacking it
in the project folder on the Mac puts the files where 10_summarize.py looks.

Usage (from the folder that contains ml/): python ml/collect_results.py
"""

import platform
import zipfile
from datetime import datetime

from config import ML_DIR, OPT_DAYS_DIR

files = sorted(f for f in OPT_DAYS_DIR.glob("*") if f.suffix in {".parquet", ".npz"})
if not files:
    raise SystemExit(f"No finished day files in {OPT_DAYS_DIR}.")

stamp = datetime.now().strftime("%Y%m%d-%H%M")
zip_path = ML_DIR.parent / f"optimization_results_{platform.node()}_{stamp}.zip"
with zipfile.ZipFile(zip_path, "w", compression=zipfile.ZIP_DEFLATED) as z:
    for f in files:
        z.write(f, f.relative_to(ML_DIR.parent).as_posix())

n_rn = sum(f.name.endswith("_rn.parquet") for f in files)
n_cvar = sum(f.name.endswith("_cvar.parquet") for f in files)
print(f"Built {zip_path} ({zip_path.stat().st_size / 1e6:.1f} MB)")
print(f"  risk-neutral days: {n_rn}, CVaR days: {n_cvar}")
print("On the Mac, unpack it in the project folder (the one that contains ml/).")
