"""CLI: python -m taskforge run --repo <click clone> --commit <sha> --out tasks"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

from . import pipeline
from .dotenv import load_dotenv
from .llm import make_provider
from .repo import resolve_commit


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
    r.add_argument("--llm", choices=["gemini", "groq", "openrouter", "anthropic"], help="also let a model propose and draft new features (needs GEMINI_API_KEY / GROQ_API_KEY / OPENROUTER_API_KEY / ANTHROPIC_API_KEY)")
    r.add_argument("--llm-model", help="model name (default: TASKFORGE_MODEL or provider default; Gemini falls back to the best model the key can use)")
    r.add_argument("--llm-candidates", type=int, default=6)
    r.add_argument("--llm-only", action="store_true", help="do not use the built-in recipes")
    v = sub.add_parser("verify-commit", help="print the full 40-char sha for a rev")
    v.add_argument("--repo", required=True)
    v.add_argument("rev")
    a = p.parse_args(argv)
    load_dotenv()
    if a.cmd == "verify-commit":
        print(resolve_commit(a.repo, a.rev))
        return 0
    rep = pipeline.run(Path(a.repo).resolve(), a.commit, Path(a.out).resolve(), Path(a.work).resolve(), a.count, a.python, a.mutants, a.only,
                       provider=make_provider(a.llm, a.llm_model) if a.llm else None, llm_candidates=a.llm_candidates if a.llm else 0,
                       use_recipes=not a.llm_only)
    ok = len(rep["selected"]) >= a.count
    print(f"\nselected {len(rep['selected'])}/{a.count}: {rep['selected']}")
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
