"""
Final run, preparation: assemble ml/output/final_run/plan_and_decisions.md.

The text is in ml/output/final_run/plan_src.md. A line of the form
    <<include: validation/solver_pilot.md>>
is replaced by that file (path relative to ml/output/final_run/), so every
table in the plan is the one the script that computed it wrote, not a copy
typed by hand.

Usage (from the project folder): python ml/final/f12_build_plan.py
"""

import re

import common
from config import OUT_DIR

source = (OUT_DIR / "plan_src.md").read_text(encoding="utf-8")


def include(match):
    return (OUT_DIR / match.group(1).strip()).read_text(encoding="utf-8").strip()


text = re.sub(r"^<<include: (.+?)>>$", include, source, flags=re.MULTILINE)
(OUT_DIR / "plan_and_decisions.md").write_text(text, encoding="utf-8")
print(f"wrote {OUT_DIR / 'plan_and_decisions.md'}: {len(text.splitlines())} lines, config {common.STAMP['config_sha256'][:16]}")
