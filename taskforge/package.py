"""Write a Harbor 0.25.x task package from a validated FeatureSpec."""
from __future__ import annotations

import json
import shutil
import stat
from pathlib import Path

from .recipes.base import FeatureSpec
from .repo import ASSETS

PYTEST_VERSION = "9.2.0"
REPO_URL = "https://github.com/pallets/click.git"

DOCKERFILE = """FROM python:3.13-slim

RUN apt-get update && apt-get install -y --no-install-recommends git ca-certificates \\
    && rm -rf /var/lib/apt/lists/*

# Starting repository: pallets/click pinned to the verified baseline commit (never modified by the factory).
RUN git clone --quiet {repo_url} /app \\
    && git -C /app checkout --quiet --detach {base} \\
    && git -C /app config user.email agent@example.com \\
    && git -C /app config user.name agent

WORKDIR /app
RUN pip install --no-cache-dir -e . pytest=={pytest}
"""

TASK_TOML = """schema_version = "1.4"
source = "click-task-forge"

[task]
name = "click-task-forge/{task_id}"
description = "{title}"

[metadata]
repository = "pallets/click"
base_commit = "{base}"
track = "coding-task-factory"
recipe = "{recipe}"
subsystem = "{subsystem}"
difficulty = "{difficulty}"
task_type = "feature"
fail_to_pass = {n_f2p}
pass_to_pass = {n_p2p}
tags = ["python", "click", "feature"]

[verifier]
timeout_sec = 900.0

[agent]
timeout_sec = 1800.0

[environment]
build_timeout_sec = 900.0
cpus = 2
memory_mb = 4096
"""

TEST_SH = """#!/bin/bash
# Harbor verifier entrypoint: reward is written to /logs/verifier/reward.txt by verify.py
set -u
mkdir -p /logs/verifier
cd /app
python /tests/verify.py
if [ ! -f /logs/verifier/reward.txt ]; then echo 0 > /logs/verifier/reward.txt; fi
"""

SOLVE_SH = """#!/bin/bash
set -euo pipefail
cd /app
git apply /solution/solution.patch
"""


def write_package(out: Path, spec: FeatureSpec, base: str, patch: str, f2p: list[str], p2p: list[str]) -> Path:
    d = out / spec.task_id
    if d.exists():
        shutil.rmtree(d)
    (d / "environment").mkdir(parents=True)
    (d / "tests" / "feature").mkdir(parents=True)
    (d / "solution").mkdir()
    (d / "task.toml").write_text(TASK_TOML.format(
        task_id=spec.task_id, title=spec.title.replace('"', "'"), base=base, recipe=spec.recipe,
        subsystem=spec.subsystem, difficulty=spec.difficulty, n_f2p=len(f2p), n_p2p=len(p2p)))
    (d / "instruction.md").write_text(spec.instruction)
    (d / "environment" / "Dockerfile").write_text(DOCKERFILE.format(repo_url=REPO_URL, base=base, pytest=PYTEST_VERSION))
    (d / "tests" / "test.sh").write_text(TEST_SH)
    shutil.copy(ASSETS / "verify.py", d / "tests" / "verify.py")
    (d / "tests" / "feature" / spec.test_filename).write_text(spec.test_source)
    (d / "tests" / "fail_to_pass.json").write_text(json.dumps(f2p, indent=1))
    (d / "tests" / "pass_to_pass.json").write_text(json.dumps(p2p))
    (d / "tests" / "base_commit.txt").write_text(base + "\n")
    (d / "solution" / "solution.patch").write_text(patch)
    (d / "solution" / "solve.sh").write_text(SOLVE_SH)
    for sh in (d / "tests" / "test.sh", d / "solution" / "solve.sh"):
        sh.chmod(sh.stat().st_mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)
    return d
