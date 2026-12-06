"""Git / workspace helpers: checkouts at a pinned commit, anchored edits, patches, test runs."""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import tempfile
from dataclasses import dataclass
from pathlib import Path

from .recipes.base import Edit

ASSETS = Path(__file__).parent / "assets"


class EditError(Exception):
    pass


def git(*args: str, cwd: str | Path, check: bool = True, timeout: int = 300) -> str:
    p = subprocess.run(["git", *args], cwd=cwd, capture_output=True, text=True, timeout=timeout)
    if check and p.returncode != 0:
        raise RuntimeError(f"git {' '.join(args)} failed: {p.stderr.strip()}")
    return p.stdout


def resolve_commit(repo: str | Path, rev: str) -> str:
    return git("rev-parse", "--verify", f"{rev}^{{commit}}", cwd=repo).strip()


def checkout(repo: str | Path, commit: str, dest: str | Path) -> Path:
    """Fresh checkout of `commit` in `dest` (a real git repo whose HEAD is the base commit)."""
    dest = Path(dest)
    if dest.exists():
        shutil.rmtree(dest)
    git("clone", "-q", "--shared", "--no-checkout", str(repo), str(dest), cwd=".")
    git("checkout", "-q", "--detach", commit, cwd=dest)
    return dest


def _unescape(s: str) -> str:
    return s.replace("\\n", "\n").replace("\\t", "\t").replace('\\"', '"')


def _near(text: str, anchor: str) -> str:
    """Show the real lines closest to the first line of a missing anchor so a repair can copy them exactly."""
    import difflib
    lines = text.splitlines()
    first = next((l for l in anchor.splitlines() if l.strip()), "")
    if not first.strip():
        return ""
    best = difflib.get_close_matches(first, lines, n=1, cutoff=0.5)
    if not best:
        return "\nNo similar line exists in that file; choose an anchor you can see in the provided source."
    i = lines.index(best[0])
    block = "\n".join(lines[max(0, i - 2): i + 6])
    return "\nClosest real lines (copy anchors verbatim, including indentation):\n" + block


def apply_edits(root: str | Path, edits: list[Edit]) -> None:
    """Apply anchored edits; every anchor must occur exactly once in its file."""
    root = Path(root)
    by_file: dict[str, str] = {}
    for e in edits:
        text = by_file.get(e.file)
        if text is None:
            f = root / e.file
            if not f.exists():
                raise EditError(f"{e.file} does not exist")
            text = f.read_text()
        n = text.count(e.anchor)
        if n == 0 and "\\n" in e.anchor and "\n" not in e.anchor:
            # the model double-escaped newlines in its JSON: treat literal \n as a newline
            e = Edit(e.file, _unescape(e.anchor), _unescape(e.text), e.mode)
            n = text.count(e.anchor)
        if n != 1:
            msg = f"anchor in {e.file} occurs {n} times (need exactly 1): {e.anchor[:70]!r}"
            if n == 0:
                msg += _near(text, e.anchor)
            raise EditError(msg)
        if e.mode == "after":
            text = text.replace(e.anchor, e.anchor + e.text)
        elif e.mode == "before":
            text = text.replace(e.anchor, e.text + e.anchor)
        elif e.mode == "replace":
            text = text.replace(e.anchor, e.text)
        else:
            raise EditError(f"bad mode {e.mode}")
        by_file[e.file] = text
    for file, text in by_file.items():
        (root / file).write_text(text)


def diff(root: str | Path) -> str:
    return git("diff", "HEAD", "--no-color", cwd=root)


def clean_env(root: Path) -> dict[str, str]:
    env = dict(os.environ)
    env["PYTHONPATH"] = str(root / "src")
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    env.pop("VIRTUAL_ENV", None)
    return env


def collect(root: str | Path, python: str = sys.executable, targets: list[str] | None = None,
            timeout: int = 900) -> dict[str, str]:
    """Run pytest in `root` through the shipped verifier's --collect mode; returns {nodeid: outcome}."""
    root = Path(root)
    with tempfile.TemporaryDirectory() as td:
        out = Path(td) / "out.json"
        env = clean_env(root)
        env["REPO"] = str(root)
        subprocess.run([python, str(ASSETS / "verify.py"), "--collect", str(out), *(targets or ["tests"])],
                       cwd=root, env=env, capture_output=True, text=True, timeout=timeout)
        return json.loads(out.read_text()) if out.exists() else {}


def run_verifier(root: str | Path, package: str | Path, python: str = sys.executable, timeout: int = 900) -> tuple[float, dict]:
    """Execute the package's tests/verify.py against `root` exactly as the Harbor test.sh would."""
    root, package = Path(root), Path(package)
    with tempfile.TemporaryDirectory() as td:
        env = clean_env(root)
        env.update(REPO=str(root), TESTS=str(package / "tests"), LOGS=td)
        subprocess.run([python, str(package / "tests" / "verify.py")], cwd=root, env=env, capture_output=True,
                       text=True, timeout=timeout)
        reward_file = Path(td) / "reward.txt"
        report_file = Path(td) / "forge_report.json"
        reward = float(reward_file.read_text()) if reward_file.exists() else float("nan")
        report = json.loads(report_file.read_text()) if report_file.exists() else {}
        return reward, report


def run_feature_tests(root: str | Path, test_file: str, python: str = sys.executable, timeout: int = 120, detail: bool = False) -> tuple[bool, str]:
    """Fast run of a single feature test file (used by mutation testing). True if everything passed."""
    root = Path(root)
    p = subprocess.run([python, "-m", "pytest", "-p", "no:cacheprovider", "-q", "-x", "--tb=short" if detail else "--tb=no", "-W", "ignore",
                        f"tests/{test_file}"], cwd=root, env=clean_env(root), capture_output=True, text=True, timeout=timeout)
    return p.returncode == 0, (p.stdout + p.stderr)[-(3000 if detail else 400):]
