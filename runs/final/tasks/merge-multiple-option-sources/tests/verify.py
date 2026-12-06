#!/usr/bin/env python3
"""Verifier shipped inside every generated task package (copied to /tests/verify.py).

Reward rules (Innodata / Harbor 0.25.x):
  * any pass_to_pass (existing regression) test that does not pass  -> reward 0.0
  * otherwise reward = (# fail_to_pass tests passing) / (# fail_to_pass tests)
A reward of 1.0 therefore means: every feature test and every regression test passes.

Environment (defaults match the Harbor container layout):
  REPO   repository root          (/app)
  TESTS  directory with this file (/tests)
  LOGS   verifier output dir      (/logs/verifier)

`verify.py --collect OUT.json [PATH ...]` runs pytest on the repository and writes {nodeid: outcome};
the task factory uses it to compute pass_to_pass lists and to run validation with *this same code*.
"""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
from pathlib import Path


def run_suite(repo: Path, targets: list[str]) -> dict[str, str]:
    import pytest

    outcomes: dict[str, str] = {}

    class Recorder:
        def pytest_runtest_logreport(self, report):
            n = report.nodeid
            if report.when == "call":
                outcomes[n] = "xfailed" if (report.skipped and hasattr(report, "wasxfail")) else report.outcome
            elif report.when == "setup" and report.outcome != "passed":
                outcomes[n] = "skipped" if report.skipped else "error"
            elif report.when == "teardown" and report.failed:
                outcomes[n] = "error"

        def pytest_collectreport(self, report):
            if report.failed:
                outcomes["COLLECT_ERROR::" + report.nodeid] = "error"

    os.chdir(repo)
    if str(repo / "src") not in sys.path and (repo / "src").is_dir():
        sys.path.insert(0, str(repo / "src"))
    pytest.main(["-p", "no:cacheprovider", "-q", "--tb=no", "-W", "ignore", *targets], plugins=[Recorder()])
    return outcomes


def restore_existing_tests(repo: Path, tests_dir: Path) -> None:
    """Undo agent edits to tracked test files (new test files are left alone)."""
    base = tests_dir / "base_commit.txt"
    if not base.exists():
        return
    sha = base.read_text().strip()
    try:
        subprocess.run(["git", "-C", str(repo), "checkout", "-q", sha, "--", "tests"], check=True,
                       capture_output=True, timeout=60)
    except Exception as exc:  # best effort
        print("warning: could not restore tests:", exc)


def verify() -> float:
    repo = Path(os.environ.get("REPO", "/app"))
    tests = Path(os.environ.get("TESTS", "/tests"))
    logs = Path(os.environ.get("LOGS", "/logs/verifier"))
    logs.mkdir(parents=True, exist_ok=True)
    reward = 0.0
    report: dict = {"error": None}
    try:
        f2p = json.loads((tests / "fail_to_pass.json").read_text())
        p2p = json.loads((tests / "pass_to_pass.json").read_text())
        restore_existing_tests(repo, tests)
        for feature_file in sorted((tests / "feature").glob("*.py")):
            shutil.copy(feature_file, repo / "tests" / feature_file.name)
        outcomes = run_suite(repo, ["tests"])
        regressions = [n for n in p2p if outcomes.get(n) != "passed"]
        passed = [n for n in f2p if outcomes.get(n) == "passed"]
        reward = 0.0 if regressions else len(passed) / len(f2p)
        report.update(fail_to_pass_total=len(f2p), fail_to_pass_passed=len(passed),
                      pass_to_pass_total=len(p2p), regressions=regressions[:50], n_regressions=len(regressions),
                      failed_feature_tests=[n for n in f2p if outcomes.get(n) != "passed"],
                      collect_errors=[k for k in outcomes if k.startswith("COLLECT_ERROR::")])
    except Exception as exc:  # never leave the harness without a reward
        report["error"] = repr(exc)
        reward = 0.0
    report["reward"] = reward
    (logs / "reward.txt").write_text(f"{reward}\n")
    (logs / "forge_report.json").write_text(json.dumps(report, indent=2))
    print(json.dumps(report, indent=2))
    return reward


if __name__ == "__main__":
    if len(sys.argv) >= 3 and sys.argv[1] == "--collect":
        out = Path(sys.argv[2])
        res = run_suite(Path(os.environ.get("REPO", os.getcwd())), sys.argv[3:] or ["tests"])
        out.write_text(json.dumps(res))
    else:
        verify()
