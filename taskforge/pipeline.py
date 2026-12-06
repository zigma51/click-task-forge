"""End-to-end factory: analyse -> propose -> build oracle -> gate -> select -> package -> validate -> report."""
from __future__ import annotations

import json
import shutil
import subprocess
import sys
import time
from dataclasses import asdict
from pathlib import Path

from . import analyzer, gates
from .package import write_package
from .recipes import ALL_RECIPES
from .recipes.base import FeatureSpec
from .repo import EditError, apply_edits, checkout, collect, diff, resolve_commit, run_feature_tests, run_verifier

MIN_MUTATION_SCORE = 0.85


def log(msg: str) -> None:
    print(f"[forge {time.strftime('%H:%M:%S')}] {msg}", flush=True)


def evaluate(repo: Path, base: str, spec: FeatureSpec, work: Path, python: str, base_src: str,
             baseline_ids: list[str], mutants: int) -> dict:
    """Run every gate for one candidate. Returns a record (never raises for a bad candidate)."""
    rec: dict = {"task_id": spec.task_id, "recipe": spec.recipe, "subsystem": spec.subsystem, "difficulty": spec.difficulty,
                 "behaviours": spec.behaviours, "gates": {}, "accepted": False, "reasons": []}
    ws = work / f"oracle-{spec.task_id}"
    try:
        root = checkout(repo, base, ws)
        apply_edits(root, spec.edits)
    except EditError as exc:
        rec["reasons"].append(f"edit: {exc}")
        return rec
    patch = diff(root)
    rec["patch"] = {"files": sorted(gates.added_lines(patch)), "added_lines": sum(len(v) for v in gates.added_lines(patch).values())}
    (root / "tests" / spec.test_filename).write_text(spec.test_source)

    ok, tail = run_feature_tests(root, spec.test_filename, python, detail=True)
    rec["gates"]["oracle_feature_tests"] = ok
    if not ok:
        rec["reasons"].append("reference solution fails its own tests; pytest output (first failure):\n" + tail[-2500:])
        return rec

    # fail-to-pass ids, taken from the oracle run
    ids = collect(root, python, [f"tests/{spec.test_filename}"])
    f2p = sorted(k for k, v in ids.items() if v == "passed")
    rec["fail_to_pass"] = len(f2p)

    # the same tests on the untouched baseline must all fail
    base_root = checkout(repo, base, work / f"nop-{spec.task_id}")
    (base_root / "tests" / spec.test_filename).write_text(spec.test_source)
    base_ids = collect(base_root, python, [f"tests/{spec.test_filename}"])
    still_pass = sorted(k for k in f2p if base_ids.get(k) == "passed")
    # a few tests (e.g. "default behaviour unchanged") are legitimately green before the change; keep them as
    # regression guards but they must not dominate
    rec["gates"]["feature_tests_fail_on_baseline"] = len(still_pass) <= max(3, len(f2p) // 4)
    rec["green_on_baseline"] = len(still_pass)
    f2p = [k for k in f2p if k not in still_pass]
    rec["fail_to_pass"] = len(f2p)
    if not rec["gates"]["feature_tests_fail_on_baseline"]:
        rec["reasons"].append(f"{len(still_pass)} feature tests already pass on baseline")

    # whole-suite regression check on the oracle
    full = collect(root, python, ["tests"])
    p2p_set = set(baseline_ids)
    regress = sorted(k for k in p2p_set if full.get(k) != "passed")
    rec["gates"]["no_regressions"] = not regress
    if regress:
        rec["reasons"].append(f"{len(regress)} regression(s), e.g. {regress[0]}")

    rec["mutation"] = gates.run_mutation(root, spec, patch, python, limit=mutants)
    rec["gates"]["mutation_score"] = (rec["mutation"]["score"] or 0) >= MIN_MUTATION_SCORE
    if not rec["gates"]["mutation_score"]:
        rec["reasons"].append(f"mutation score {rec['mutation']['score']} < {MIN_MUTATION_SCORE}")

    rec["clarity"] = gates.clarity_lint(spec, patch, base_src)
    rec["gates"]["clarity"] = rec["clarity"]["ok"]
    if not rec["clarity"]["ok"]:
        rec["reasons"].append("clarity: " + "; ".join(rec["clarity"]["problems"][:3]))

    rec["novelty"] = gates.novelty_check(repo, base, spec)
    rec["gates"]["novelty"] = rec["novelty"]["ok"]
    if not rec["novelty"]["ok"]:
        rec["reasons"].append("novelty: " + "; ".join(rec["novelty"]["hits"][:2]))

    rec["accepted"] = all(rec["gates"].values())
    rec["_patch"], rec["_f2p"] = patch, f2p
    return rec


def select(accepted: list[dict], n: int) -> tuple[list[dict], list[dict]]:
    """Greedy diversity selection: model-generated tasks first, at most one task per subsystem, then the rest by novelty of behaviours."""
    order = {"hard": 0, "medium": 1, "easy": 2}
    # model-proposed tasks win ties for a subsystem slot: the factory should invent tasks, recipes are the fallback
    pool = sorted(accepted, key=lambda r: (r.get("origin") != "llm", order.get(r["difficulty"], 3), -len(r["behaviours"])))
    chosen: list[dict] = []
    used_sub: set[str] = set()
    used_beh: set[str] = set()
    for r in pool:
        if r["subsystem"] in used_sub:
            continue
        chosen.append(r)
        used_sub.add(r["subsystem"])
        used_beh.update(r["behaviours"])
        if len(chosen) == n:
            break
    for r in pool:
        if len(chosen) == n:
            break
        if r not in chosen and not (set(r["behaviours"]) & used_beh):
            chosen.append(r)
            used_beh.update(r["behaviours"])
    rejected = [r for r in accepted if r not in chosen]
    return chosen, rejected


def run(repo: Path, rev: str, out: Path, work: Path, count: int = 5, python: str = sys.executable,
        mutants: int = 60, only: list[str] | None = None, provider=None, llm_candidates: int = 0,
        use_recipes: bool = True, max_repairs: int = 2) -> dict:
    t0 = time.time()
    base = resolve_commit(repo, rev)
    assert len(base) == 40
    log(f"baseline commit {base}")
    out.mkdir(parents=True, exist_ok=True)
    work.mkdir(parents=True, exist_ok=True)

    base_root = checkout(repo, base, work / "baseline")
    inv = analyzer.inventory(base_root)
    log(f"inventory: {len(inv)} symbols in src/")
    base_src = "\n".join(f.read_text().lower() for f in (base_root / "src").rglob("*.py"))
    baseline = collect(base_root, python, ["tests"])
    baseline_ids = sorted(k for k, v in baseline.items() if v == "passed")
    stats = {s: sum(1 for v in baseline.values() if v == s) for s in sorted(set(baseline.values()))}
    log(f"baseline suite: {stats}")
    if any(k.startswith("COLLECT_ERROR") for k in baseline):
        raise SystemExit("baseline suite has collection errors; aborting")

    candidates: list[FeatureSpec] = []
    skipped: list[dict] = []
    for R in (ALL_RECIPES if use_recipes else []):
        recipe = R()
        miss = analyzer.missing_seams(inv, recipe.seams)
        if miss:
            skipped.append({"recipe": recipe.name, "missing": [f"{s.file}:{s.symbol}" for s in miss]})
            log(f"skip recipe {recipe.name}: missing {[s.symbol for s in miss]}")
            continue
        for spec in recipe.build(inv):
            if only is None or spec.task_id in only:
                candidates.append(spec)
    proposer = None
    if provider is not None and llm_candidates:
        from .llm import LLMError, LLMProposer
        proposer = LLMProposer(provider, base_root, inv, base, [s.task_id for s in candidates])
        try:
            log(f"asking the model for {llm_candidates} feature ideas")
            ideas = proposer.ideas(llm_candidates)
            log("ideas: " + ", ".join(i.get("task_id", "?") for i in ideas))
            for n, idea in enumerate(ideas, 1):
                try:
                    log(f"drafting {n}/{len(ideas)}: {idea.get('task_id')}")
                    candidates.append(proposer.draft(idea))
                except Exception as exc:  # a bad draft is a rejected candidate, not a crash
                    skipped.append({"recipe": "llm:" + str(idea.get("task_id")), "missing": [f"draft failed: {exc}"]})
                    log(f"  draft failed: {exc}")
        except (LLMError, OSError, ValueError, KeyError) as exc:
            skipped.append({"recipe": "llm", "missing": [f"proposer failed: {exc}"]})
            log(f"LLM proposer failed: {exc}")
    log(f"{len(candidates)} candidates proposed")

    records = []
    specs: dict[str, FeatureSpec] = {}
    for spec in candidates:
        attempt = 0
        while True:
            log(f"evaluating {spec.task_id}" + (f" (repair {attempt})" if attempt else ""))
            rec = evaluate(repo, base, spec, work, python, base_src, baseline_ids, mutants)
            rec["origin"], rec["repairs"] = spec.origin, attempt
            log(f"  accepted={rec['accepted']} gates={rec['gates']} reasons={rec['reasons']}")
            if rec["accepted"] or spec.origin != "llm" or proposer is None or attempt >= max_repairs:
                break
            attempt += 1
            try:
                spec = proposer.repair(spec, rec["reasons"])
            except Exception as exc:
                rec["reasons"].append(f"repair failed: {exc}")
                break
        specs[spec.task_id] = spec
        records.append(rec)

    accepted = [r for r in records if r["accepted"]]
    chosen, not_selected = select(accepted, count)
    for r in not_selected:
        r["reasons"].append("not selected: overlaps an already selected task (diversity rule)")
    log("selected: " + ", ".join(r["task_id"] for r in chosen))

    validation = []
    for r in chosen:
        spec = specs[r["task_id"]]
        pkg = write_package(out, spec, base, r["_patch"], r["_f2p"], baseline_ids)
        v = validate_package(repo, base, pkg, work, python)
        r["validation"] = v
        validation.append({"task_id": spec.task_id, **v})
        log(f"  validated {spec.task_id}: nop={v['nop_reward']} oracle={v['oracle_reward']}")

    for r in records:
        r.pop("_patch", None)
        r.pop("_f2p", None)
    report = {"repository": "pallets/click", "base_commit": base, "baseline_suite": stats, "requested": count,
              "selected": [r["task_id"] for r in chosen], "skipped_recipes": skipped, "candidates": records,
              "elapsed_sec": round(time.time() - t0, 1)}
    (out.parent / "forge_report.json").write_text(json.dumps(report, indent=2))
    return report


def validate_package(repo: Path, base: str, pkg: Path, work: Path, python: str) -> dict:
    """The Harbor validation matrix, emulated locally with the package's own verifier:
    nop (no change) must score 0.0; oracle (solution.patch applied) must score 1.0."""
    nop_root = checkout(repo, base, work / f"v-nop-{pkg.name}")
    nop, nop_rep = run_verifier(nop_root, pkg, python)
    orc_root = checkout(repo, base, work / f"v-oracle-{pkg.name}")
    subprocess.run(["git", "apply", str(pkg / "solution" / "solution.patch")], cwd=orc_root, check=True)
    orc, orc_rep = run_verifier(orc_root, pkg, python)
    return {"nop_reward": nop, "oracle_reward": orc, "ok": nop == 0.0 and orc == 1.0,
            "oracle_report": {k: orc_rep.get(k) for k in ("fail_to_pass_total", "fail_to_pass_passed", "pass_to_pass_total", "n_regressions")},
            "nop_report": {k: nop_rep.get(k) for k in ("fail_to_pass_total", "fail_to_pass_passed", "n_regressions")}}
