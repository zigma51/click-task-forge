"""Quality gates that run on every candidate: mutation testing, clarity lint, novelty check."""
from __future__ import annotations

import ast
import io
import random
import re
import shutil
import subprocess
import tokenize
from dataclasses import dataclass, field
from pathlib import Path

from .recipes.base import FeatureSpec
from .repo import git, run_feature_tests

# ---------------------------------------------------------------- mutation testing
OPERATORS: list[tuple[str, str, str | None]] = [
    ("eq->ne", r"==", "!="), ("ne->eq", r"!=", "=="),
    ("lt->le", r"(?<![<-])<(?![<=])", "<="), ("ge->gt", r">=", ">"), ("gt->ge", r"(?<![->])>(?![>=])", ">="),
    ("le->lt", r"<=", "<"),
    ("and->or", r"\band\b", "or"), ("or->and", r"\bor\b", "and"),
    ("not-in->in", r"\bnot in\b", "in"), ("is-not->is", r"\bis not\b", "is"),
    ("true->false", r"\bTrue\b", "False"), ("false->true", r"\bFalse\b", "True"),
    ("not-drop", r"\bif not ", "if "), ("continue->pass", r"\bcontinue\b", "pass"),
    ("sort-drop", r"\.sort\(\)", ".reverse()"), ("startswith->endswith", r"\.startswith\(", ".endswith("),
    ("if-negate", r"^(\s*)(if|elif) (?!not )([\w.]+):$", None), ("if-unnegate", r"^(\s*)(if|elif) not ([\w.]+):$", None),
    ("for-reverse", r"^(\s*)for (.+) in (.+):$", None), ("return-none", r"^(\s*)return (?!None$)(.+)$", None),
    ("stmt-delete", r"^(\s*)([\w.]+\(.*\))$", None),
    ("int+1", r"(?<![\w.\"'])1(?![\w.\"'])", "2"), ("zero->one", r"(?<![\w.\"'])0(?![\w.\"'])", "1"),
]


@dataclass
class Mutant:
    file: str
    line: int
    operator: str
    original: str
    mutated: str
    killed: bool | None = None


def added_lines(patch: str) -> dict[str, list[int]]:
    """{file: [line numbers added by the patch]} parsed from a unified diff."""
    out: dict[str, list[int]] = {}
    cur, n = None, 0
    for ln in patch.splitlines():
        if ln.startswith("+++ b/"):
            cur = ln[6:]
            out.setdefault(cur, [])
        elif ln.startswith("@@"):
            m = re.search(r"\+(\d+)", ln)
            n = int(m.group(1)) if m else 0
        elif cur and ln.startswith("+") and not ln.startswith("+++"):
            out[cur].append(n)
            n += 1
        elif cur and not ln.startswith("-"):
            n += 1
    return out


def _code_lines(source: str) -> set[int]:
    """Line numbers that hold executable code (not comments, docstrings, blank lines or signature annotations)."""
    tree = ast.parse(source)
    skip: set[int] = set()
    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.ClassDef, ast.Module)) and node.body:
            first = node.body[0]
            if isinstance(first, ast.Expr) and isinstance(first.value, ast.Constant) and isinstance(first.value.value, str):
                skip.update(range(first.lineno, first.end_lineno + 1))
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            skip.update(range(node.lineno, node.body[0].lineno))   # signature lines
        if isinstance(node, (ast.Import, ast.ImportFrom)):
            skip.update(range(node.lineno, node.end_lineno + 1))
    comments = {t.start[0] for t in tokenize.generate_tokens(io.StringIO(source).readline) if t.type == tokenize.COMMENT}
    return {i for i, l in enumerate(source.splitlines(), 1) if l.strip() and i not in skip and i not in comments
            and not l.lstrip().startswith(("#", "@"))}


def _strip_strings(line: str) -> str:
    return re.sub(r"(\"[^\"]*\"|'[^']*')", lambda m: "\0" * len(m.group(0)), line)


def generate_mutants(root: Path, patch: str, limit: int = 60, seed: int = 7) -> list[Mutant]:
    mutants: list[Mutant] = []
    for file, lines in added_lines(patch).items():
        if not file.endswith(".py"):
            continue
        source = (root / file).read_text()
        code = _code_lines(source)
        src_lines = source.splitlines()
        for ln in lines:
            if ln not in code:
                continue
            text = src_lines[ln - 1]
            masked = _strip_strings(text)
            for name, pat, repl in OPERATORS:
                for m in re.finditer(pat, masked):
                    if repl is None:
                        ind = m.group(1)
                        if name == "if-negate":
                            mutated = f"{ind}{m.group(2)} not {m.group(3)}:"
                        elif name == "if-unnegate":
                            mutated = f"{ind}{m.group(2)} {m.group(3)}:"
                        elif name == "for-reverse":
                            mutated = f"{ind}for {m.group(2)} in reversed(list({m.group(3)})):"
                        elif name == "return-none":
                            mutated = f"{ind}return None"
                        else:
                            mutated = f"{ind}pass"
                    else:
                        mutated = text[:m.start()] + repl + text[m.end():]
                    try:
                        ast.parse("\n".join(src_lines[:ln - 1] + [mutated] + src_lines[ln:]))
                    except SyntaxError:
                        # a one-line change inside a multi-line statement can still be valid; skip invalid ones
                        continue
                    mutants.append(Mutant(file, ln, name, text.strip(), mutated.strip()))
                    break
    random.Random(seed).shuffle(mutants)
    return mutants[:limit]


def run_mutation(root: Path, spec: FeatureSpec, patch: str, python: str, limit: int = 60) -> dict:
    """Mutate the oracle workspace one line at a time; a mutant is killed when the feature tests fail."""
    mutants = generate_mutants(root, patch, limit)
    for m in mutants:
        path = root / m.file
        original = path.read_text()
        lines = original.splitlines(keepends=True)
        lines[m.line - 1] = re.sub(r"\S.*", lambda _: m.mutated, lines[m.line - 1].rstrip("\n"), count=1) + "\n"
        path.write_text("".join(lines))
        try:
            ok, _ = run_feature_tests(root, spec.test_filename, python)
            m.killed = not ok
        except subprocess.TimeoutExpired:
            m.killed = True
        finally:
            path.write_text(original)
    killed = sum(1 for m in mutants if m.killed)
    return {"total": len(mutants), "killed": killed, "score": round(killed / len(mutants), 3) if mutants else None,
            "survivors": [{"file": m.file, "line": m.line, "operator": m.operator, "original": m.original,
                           "mutated": m.mutated} for m in mutants if not m.killed]}


# ---------------------------------------------------------------- clarity lint
def _phrases(test_source: str) -> set[str]:
    """Message fragments the tests assert on (>= 2 words), lowercased."""
    out: set[str] = set()
    tree = ast.parse(test_source)
    for node in ast.walk(tree):
        lits: list[str] = []
        if isinstance(node, ast.Assert):
            for sub in ast.walk(node.test):
                if isinstance(sub, ast.Constant) and isinstance(sub.value, str):
                    lits.append(sub.value)
        if isinstance(node, ast.Call) and getattr(node.func, "attr", "") == "raises" or (
                isinstance(node, ast.Call) and any(k.arg == "match" for k in node.keywords)):
            for k in node.keywords:
                if k.arg == "match" and isinstance(k.value, ast.Constant):
                    lits.append(k.value.value)
        for s in lits:
            for m in re.finditer(r"[A-Za-z]+(?:'[A-Za-z]+)?(?: [A-Za-z]+(?:'[A-Za-z]+)?)+", re.sub(r"(?<!\w)-{1,2}[\w-]+,?", " ", s)):
                words = m.group(0)
                if len(words.split()) >= 2:
                    out.add(words.lower())
    return out


def _test_defined_text(test_source: str) -> str:
    """String constants of the test file that are NOT part of an assertion / match (text the tests produce themselves)."""
    tree = ast.parse(test_source)
    asserted: set[int] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Assert):
            asserted.update(id(n) for n in ast.walk(node.test))
        if isinstance(node, ast.Call):
            for k in node.keywords:
                if k.arg == "match":
                    asserted.update(id(n) for n in ast.walk(k.value))
    parts = [n.value.lower() for n in ast.walk(tree)
             if isinstance(n, ast.Constant) and isinstance(n.value, str) and id(n) not in asserted]
    return "\n".join(parts)


def clarity_lint(spec: FeatureSpec, patch: str, base_src: str) -> dict:
    """Everything the tests rely on must be discoverable from instruction.md (or already exist upstream)."""
    instr = re.sub(r"\s+", " ", spec.instruction.lower().replace("`", ""))
    own = _test_defined_text(spec.test_source)
    known = [p.lower() for p in spec.existing_phrases]
    problems: list[str] = []
    for ph in sorted(_phrases(spec.test_source)):
        ph_n = re.sub(r"\s+", " ", ph)
        if ph_n in instr or ph_n in base_src or ph_n in own or any(ph_n in k for k in known):
            continue
        first = ph_n.split()[0]
        if any(c.strip() and ph_n.startswith(c.strip()) for c in own.split("\n") if len(c.strip()) >= 3):
            continue
        problems.append(f"message fragment not specified: {ph!r}")
    for ln in patch.splitlines():
        if ln.startswith("+") and not ln.startswith("+++"):
            m = re.match(r"\+\s+(\w+): [^=]+= [^,]+,\s*$", ln)   # new keyword parameter in a signature
            if m and f"{m.group(1)}" not in spec.instruction:
                problems.append(f"new parameter not mentioned: {m.group(1)}")
    return {"ok": not problems, "problems": problems}


# ---------------------------------------------------------------- novelty
def novelty_check(repo: Path, base: str, spec: FeatureSpec, upstream_rev: str = "origin/main") -> dict:
    """The feature must not exist at upstream HEAD nor anywhere in upstream history (otherwise it is not novel)."""
    hits: list[str] = []
    revs = {"base": base}
    try:
        revs["upstream"] = git("rev-parse", "--verify", upstream_rev, cwd=repo).strip()
    except Exception:
        pass
    for label, rev in revs.items():
        for pat in spec.novelty_patterns:
            out = subprocess.run(["git", "grep", "-I", "-n", "-E", pat.replace(r"\b", "\\b"), rev, "--", "src", "docs", "CHANGES.rst"],
                                 cwd=repo, capture_output=True, text=True).stdout
            if out.strip():
                hits.append(f"{label}: {pat} -> {out.splitlines()[0][:100]}")
    for pat in spec.novelty_patterns:
        out = subprocess.run(["git", "log", "--all", "--format=%h", "-G", pat, "--", "src"],
                             cwd=repo, capture_output=True, text=True).stdout.split()
        # history hits that are on commits at or before the base are fine only if the feature is gone; any hit is suspicious
        if out:
            hits.append(f"history: {pat} touched in {len(out)} commit(s), e.g. {out[0]}")
    return {"ok": not hits, "hits": hits, "checked_revs": revs}
