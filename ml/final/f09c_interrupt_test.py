"""
Final run, preparation: is stopping safe? A test on validation days.

Runs f09_optimize.py on three validation days with the trial configuration
(20 s limits) in a console window of its own and stops it twice:

  1. with Ctrl+C in the middle of a risk-neutral day (the way a person stops it)
  2. by killing the process in the middle of a CVaR day (what a power cut or a
     forced restart does)

After each stop it checks that every finished day file is still there and
unchanged, byte for byte, that the day being solved left no day file, and that
the next start skips the finished days and goes on with the interrupted one.
The run is then left to finish.

Run it with the trial configuration. It deletes and rebuilds the trial's
optimization_days_val folder and touches nothing else.

Usage (from the project folder):
  $env:ELPRIS_RUN_CONFIG = "ml\\final_run_trial_config.json"; python ml/final/f09c_interrupt_test.py
"""

import hashlib
import shutil
import subprocess
import sys
import time
from pathlib import Path

import common
from config import OUT_DIR, RUN_NAME, TIME_LIMIT

assert RUN_NAME == "trial" and TIME_LIMIT <= 60, "use the trial configuration"
DATES = ["2024-08-27", "2024-01-12", "2024-05-17"]   # the first solves in a few seconds, the others run to the limit
FOLDER = OUT_DIR / "optimization_days_val"
SCRIPT = Path(__file__).with_name("f09_optimize.py")
log = common.Log("f09c_interrupt_test")


def start():
    return subprocess.Popen([sys.executable, str(SCRIPT), "--period", "val", "--dates", *DATES],
                            creationflags=subprocess.CREATE_NEW_CONSOLE)


def hashes():
    """Every finished day (its day file exists) with the hashes of its files."""
    out = {}
    for day_file in sorted(FOLDER.glob("*.parquet")):
        date, part = day_file.stem.split("_")
        files = [day_file, FOLDER / f"{date}_{part}_arrays.npz"] + ([FOLDER / f"{date}_rn_solution.npz"] if part == "rn" else [])
        out[day_file.name] = [hashlib.sha256(f.read_bytes()).hexdigest() for f in files]
    return out


def wait_for(name, process, extra_seconds):
    """Wait until a day file exists, then a little longer, so the next day is in the middle of its solve."""
    while not (FOLDER / name).exists():
        assert process.poll() is None, "the run ended before the day was saved"
        time.sleep(0.5)
    time.sleep(extra_seconds)


def ctrl_c(pid):
    """Send Ctrl+C to the console of another process: attach to its console and raise the event there."""
    code = ("import ctypes, time; k = ctypes.windll.kernel32; k.FreeConsole(); "
            f"assert k.AttachConsole({pid}); k.SetConsoleCtrlHandler(None, True); "
            "assert k.GenerateConsoleCtrlEvent(0, 0); time.sleep(2)")
    subprocess.run([sys.executable, "-c", code], check=True)


def check(before, what, missing):
    after = hashes()
    assert all(after.get(name) == h for name, h in before.items()), f"{what}: a finished day changed or is gone"
    assert missing not in after, f"{what}: the interrupted day was saved"
    log.line(f"{what}: {len(before)} finished day file(s) unchanged, {missing} not saved, "
             f"{len(list(FOLDER.glob('*.tmp')))} temporary file(s) left")


if FOLDER.exists():
    shutil.rmtree(FOLDER)

# 1. Ctrl+C in the middle of the second risk-neutral day
run = start()
wait_for(f"{DATES[0]}_rn.parquet", run, 8)
before = hashes()
ctrl_c(run.pid)
code = run.wait(timeout=120)
log.line(f"Ctrl+C during the risk-neutral part of {DATES[1]}: the run ended by itself with exit code {code}")
assert code == 130, "after Ctrl+C the run should end with exit code 130"
check(before, "after Ctrl+C", f"{DATES[1]}_rn.parquet")

# 2. The next start goes on with the interrupted day; then the process is killed in the middle of a CVaR day
run = start()
wait_for(f"{DATES[2]}_rn.parquet", run, 45)   # all three risk-neutral days saved, the first CVaR day half solved
assert hashes().keys() >= before.keys() | {f"{d}_rn.parquet" for d in DATES}
before = hashes()
run.kill()
run.wait()
log.line(f"process killed during the CVaR part of {DATES[0]}")
check(before, "after the kill", f"{DATES[0]}_cvar.parquet")

# 3. The next start finishes everything
run = start()
code = run.wait()
after = hashes()
assert code == 0 and all(after.get(name) == h for name, h in before.items())
assert set(after) == {f"{d}_{part}.parquet" for d in DATES for part in ("rn", "cvar")}
assert not list(FOLDER.glob("*.tmp"))
log.line(f"third start finished the run (exit code 0): {len(after)} day files, the earlier ones unchanged, no temporary file left")
print("\nStopping is safe: at most the day being solved is lost, and the next start continues with it.")
