"""CLI: python -m taskforge run --repo <click clone> --commit <sha> --out tasks"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

from . import pipeline
from .dotenv import load_dotenv
from .llm import make_provider
from .repo import resolve_commit


def _provider(a):
    prov = make_provider(a.llm, None if a.llm_model == "auto" else a.llm_model)
    if a.llm_model == "auto":
        print(f"[forge] auto-selected model: {prov.auto_select()}", flush=True)
    return prov


def main(argv=None) -> int:
    p = argparse.ArgumentParser(prog="taskforge", description="Automated Harbor task factory for pallets/click")
    sub = p.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("run", help="generate, gate, select, package and validate tasks")
    r.add_argument("--repo", required=True, help="local clone of pallets/click")
    r.add_argument("--commit", required=True, help="baseline commit (full sha or rev)")
    r.add_argument("--out", default="runs/main/tasks")
    r.add_argument("--work", default="/tmp/taskforge-work")
    r.add_argument("--count", type=int, default=5)
    r.add_argument("--mutants", type=int, default=60)
    r.add_argument("--python", default=sys.executable, help="interpreter with pytest (and click deps) installed")
    r.add_argument("--only", nargs="*")
    r.add_argument("--llm", choices=["gemini", "groq", "openrouter", "bynara", "bazaarlink", "aicredits", "anthropic"], help="also let a model propose and draft new features (needs GEMINI_API_KEY / GROQ_API_KEY / OPENROUTER_API_KEY / BYNARA_API_KEY / BAZAARLINK_API_KEY / AICREDITS_API_KEY / ANTHROPIC_API_KEY)")
    r.add_argument("--llm-model", help="model name (default: TASKFORGE_MODEL or provider default; Gemini falls back to the best model the key can use)")
    r.add_argument("--llm-candidates", type=int, default=6)
    r.add_argument("--llm-only", action="store_true", help="do not use the built-in recipes")
    m = sub.add_parser("models", help="list and probe the models a key can use, and print the best one for this job")
    m.add_argument("--llm", choices=["groq", "openrouter", "bynara", "bazaarlink", "aicredits"], required=True)
    m.add_argument("--top", type=int, default=5)
    s = sub.add_parser("assemble", help="re-validate task packages from several recorded runs and select one combined set")
    s.add_argument("--repo", required=True)
    s.add_argument("--commit", required=True)
    s.add_argument("--from", dest="sources", nargs="+", required=True, help="directories that contain task packages")
    s.add_argument("--out", required=True)
    s.add_argument("--work", default="/tmp/taskforge-work")
    s.add_argument("--count", type=int, default=5)
    s.add_argument("--python", default=sys.executable)
    s.add_argument("--only", nargs="*")
    s.add_argument("--min-model", type=int, default=0, help="take up to N model-generated tasks first, then fill with other subsystems")
    v = sub.add_parser("verify-commit", help="print the full 40-char sha for a rev")
    v.add_argument("--repo", required=True)
    v.add_argument("rev")
    a = p.parse_args(argv)
    load_dotenv()
    if a.cmd == "models":
        prov = make_provider(a.llm)
        for score, mid in prov.rank_models()[:15]:
            print(f"{score:6.1f}  {mid}")
        print("best (probed):", prov.auto_select(a.top))
        return 0
    if a.cmd == "verify-commit":
        print(resolve_commit(a.repo, a.rev))
        return 0
    if a.cmd == "assemble":
        from .assemble import assemble
        rep = assemble(Path(a.repo).resolve(), a.commit, [Path(x).resolve() for x in a.sources], Path(a.out).resolve(),
                       Path(a.work).resolve(), a.python, a.count, a.only, a.min_model)
        print(f"\nselected {len(rep['selected'])}/{a.count}: {rep['selected_origins']}")
        return 0 if len(rep["selected"]) >= a.count else 1
    rep = pipeline.run(Path(a.repo).resolve(), a.commit, Path(a.out).resolve(), Path(a.work).resolve(), a.count, a.python, a.mutants, a.only,
                       provider=_provider(a) if a.llm else None, llm_candidates=a.llm_candidates if a.llm else 0,
                       use_recipes=not a.llm_only)
    ok = len(rep["selected"]) >= a.count
    print(f"\nselected {len(rep['selected'])}/{a.count}: {rep['selected']}")
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
