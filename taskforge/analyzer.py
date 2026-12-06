"""Seam inventory: which classes/methods exist at the pinned commit (AST), so recipes can be skipped if a seam is gone."""
from __future__ import annotations

import ast
from pathlib import Path

from .recipes.base import Seam


def inventory(root: str | Path) -> set[tuple[str, str]]:
    """Return {(file, 'Class.method' | 'Class' | 'function')} for every python file under src/."""
    root = Path(root)
    found: set[tuple[str, str]] = set()
    for f in sorted((root / "src").rglob("*.py")):
        rel = f.relative_to(root).as_posix()
        tree = ast.parse(f.read_text())
        for node in tree.body:
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                found.add((rel, node.name))
            elif isinstance(node, ast.ClassDef):
                found.add((rel, node.name))
                for sub in node.body:
                    if isinstance(sub, (ast.FunctionDef, ast.AsyncFunctionDef)):
                        found.add((rel, f"{node.name}.{sub.name}"))
                    elif isinstance(sub, (ast.Assign, ast.AnnAssign)):
                        targets = sub.targets if isinstance(sub, ast.Assign) else [sub.target]
                        for t in targets:
                            if isinstance(t, ast.Name):
                                found.add((rel, f"{node.name}.{t.id}"))
    return found


def missing_seams(inv: set[tuple[str, str]], seams: list[Seam]) -> list[Seam]:
    """Seams that are not present. Instance attributes set in __init__ are accepted when the class exists."""
    out = []
    for s in seams:
        if (s.file, s.symbol) in inv:
            continue
        cls = s.symbol.split(".")[0]
        if "." in s.symbol and (s.file, cls) in inv and (s.file, f"{cls}.__init__") in inv:
            continue
        out.append(s)
    return out
