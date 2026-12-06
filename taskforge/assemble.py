"""Combine task packages from several recorded runs into one validated set.

Every package was produced and gated by `taskforge run`; this step only re-validates each one (nop must score 0.0, oracle 1.0)
at the pinned commit, applies the same diversity selection (model-generated tasks first) and records where each task came from.
"""
from __future__ import annotations

import json
import re
import shutil
from pathlib import Path

from .pipeline import select, validate_package
from .repo import resolve_commit


def _meta(pkg: Path) -> dict:
    text = (pkg / "task.toml").read_text()
    get = lambda k, d="": (re.search(rf'^{k}\s*=\s*"([^"]*)"', text, re.M) or [None, d])[1]
    return {"subsystem": get("subsystem", "unknown"), "difficulty": get("difficulty", "medium"), "recipe": get("recipe"),
            "base_commit": get("base_commit")}


def assemble(repo: Path, rev: str, sources: list[Path], out: Path, work: Path, python: str, count: int = 5,
             names: list[str] | None = None, min_model: int = 0) -> dict:
    base = resolve_commit(repo, rev)
    found: dict[str, tuple[Path, Path]] = {}
    for src in sources:
        for pkg in sorted(src.iterdir()):
            if (pkg / "task.toml").is_file() and pkg.name not in found and (not names or pkg.name in names):
                found[pkg.name] = (src, pkg)
    cands, report = [], []
    for name, (src, pkg) in found.items():
        m = _meta(pkg)
        if m["base_commit"] != base:
            print(f"[assemble] skip {name}: base_commit {m['base_commit'][:12]} != {base[:12]}", flush=True)
            continue
        v = validate_package(repo, base, pkg, work, python)
        origin = "llm" if m["recipe"].startswith("llm") else "recipe"
        print(f"[assemble] {name} ({origin}, from {src}): nop={v['nop_reward']} oracle={v['oracle_reward']}", flush=True)
        rec = {"task_id": name, "origin": origin, "source_run": str(src), "subsystem": m["subsystem"], "difficulty": m["difficulty"],
               "behaviours": [], "validation": v, "accepted": v["ok"]}
        report.append(rec)
        if v["ok"]:
            cands.append(rec)
    if min_model:
        # take up to `min_model` model-generated tasks first (distinct subsystems preferred), then fill the rest
        # from the remaining tasks in subsystems not used yet
        llm = [c for c in cands if c["origin"] == "llm"]
        chosen, _ = select(llm, min(min_model, count))
        left = [c for c in cands if c not in chosen]
        used = {c["subsystem"] for c in chosen}
        fresh = [c for c in left if c["subsystem"] not in used] or left
        extra, _ = select(fresh, count - len(chosen))
        chosen += extra
    else:
        chosen, rest = select(cands, count)
    dest = out / "tasks"
    if dest.exists():
        shutil.rmtree(dest)   # never keep packages from an earlier assembly
    dest.mkdir(parents=True)
    for r in chosen:
        target = dest / r["task_id"]
        if target.exists():
            shutil.rmtree(target)
        shutil.copytree(found[r["task_id"]][1], target)
    rep = {"base_commit": base, "min_model": min_model, "requested": count, "selected": [r["task_id"] for r in chosen],
           "selected_origins": {r["task_id"]: r["origin"] for r in chosen}, "candidates": report}
    (out / "assembled_report.json").write_text(json.dumps(rep, indent=2))
    return rep
