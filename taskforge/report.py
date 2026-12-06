"""Render runs/<name>/forge_report.json as markdown (validation evidence)."""
from __future__ import annotations

import json
import sys
from pathlib import Path


def render(report: dict) -> str:
    L = [f"# Task factory run: {report['repository']} @ `{report['base_commit']}`", "",
         f"Baseline suite: {report['baseline_suite']}  |  elapsed {report['elapsed_sec']}s", "",
         "| candidate | accepted | f2p | mutation (killed/total) | gates failed | selected | nop | oracle |",
         "|---|---|---|---|---|---|---|---|"]
    for c in report["candidates"]:
        m = c.get("mutation") or {}
        failed = ", ".join(k for k, v in c["gates"].items() if not v) or "-"
        v = c.get("validation") or {}
        L.append(f"| {c['task_id']} | {'yes' if c['accepted'] else 'NO'} | {c.get('fail_to_pass', '-')} | "
                 f"{m.get('killed', '-')}/{m.get('total', '-')} ({m.get('score')}) | {failed} | "
                 f"{'yes' if c['task_id'] in report['selected'] else 'no'} | {v.get('nop_reward', '-')} | {v.get('oracle_reward', '-')} |")
    L += ["", "## Rejections and notes", ""]
    for c in report["candidates"]:
        for r in c["reasons"]:
            L.append(f"* `{c['task_id']}`: {r}")
    L += ["", "## Surviving mutants (test gaps)", ""]
    for c in report["candidates"]:
        for s in (c.get("mutation") or {}).get("survivors", []):
            L.append(f"* `{c['task_id']}` {s['file']}:{s['line']} [{s['operator']}] `{s['original']}`")
    return "\n".join(L) + "\n"


if __name__ == "__main__":
    p = Path(sys.argv[1])
    out = render(json.loads(p.read_text()))
    (p.parent / "REPORT.md").write_text(out)
    print(out)
