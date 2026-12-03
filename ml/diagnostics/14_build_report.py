"""
Diagnostic 14: join the report fragments into ml/output/diagnostics/report.md.

Diagnostics 11, 12 and 13 write the fragments with numbers (parts 1, 2, 3a
and 4). The summary, the solver setup text (3b, 3c) and the plan (part 5) are
written by hand and kept in the same parts folder. Run 11-13 first.
"""

from diag_common import DIAG_DIR, PARTS_DIR

ORDER = ["part0.md", "part1.md", "part2.md", "part3a.md", "part3bc.md", "part4.md", "part5.md"]
HEADINGS = {"part3a.md": "## Part 3: solver setup (read from the code, nothing rerun)"}

sections = []
for name in ORDER:
    text = (PARTS_DIR / name).read_text(encoding="utf-8").strip()
    if name in HEADINGS:
        text = HEADINGS[name] + "\n\n" + text
    sections.append(text)

report = DIAG_DIR / "report.md"
report.write_text("\n\n".join(sections) + "\n", encoding="utf-8")
print(f"wrote {report} ({len(report.read_text(encoding='utf-8').splitlines())} lines)")
