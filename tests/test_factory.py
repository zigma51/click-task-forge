import json
import subprocess
from pathlib import Path

import pytest

from taskforge import analyzer, gates
from taskforge.pipeline import select
from taskforge.recipes import ALL_RECIPES
from taskforge.recipes.base import Edit, FeatureSpec
from taskforge.repo import EditError, apply_edits

PATCH = """diff --git a/m.py b/m.py
--- a/m.py
+++ b/m.py
@@ -1,2 +1,4 @@
 a = 1
+if a == 1:
+    b = 2
 c = 3
"""


def test_apply_edits_modes(tmp_path):
    (tmp_path / "f.py").write_text("one\ntwo\n")
    apply_edits(tmp_path, [Edit("f.py", "one\n", "X\n", "after"), Edit("f.py", "two\n", "Y\n", "before")])
    assert (tmp_path / "f.py").read_text() == "one\nX\nY\ntwo\n"


@pytest.mark.parametrize("anchor", ["missing", "o"])
def test_anchor_must_occur_exactly_once(tmp_path, anchor):
    (tmp_path / "f.py").write_text("one\ntwo\n")
    with pytest.raises(EditError):
        apply_edits(tmp_path, [Edit("f.py", anchor, "x", "after")])


def test_added_lines_parser():
    assert gates.added_lines(PATCH) == {"m.py": [2, 3]}


def test_mutants_only_on_added_code(tmp_path):
    (tmp_path / "m.py").write_text("a = 1\nif a == 1:\n    b = 2\nc = 3\n")
    ms = gates.generate_mutants(tmp_path, PATCH, limit=50)
    assert ms and all(m.line in (2, 3) for m in ms)
    assert any(m.operator == "eq->ne" for m in ms)


def test_mutants_skip_docstrings_and_comments(tmp_path):
    src = 'def f(x):\n    """doc == True"""\n    # x == 1\n    return x == 2\n'
    (tmp_path / "m.py").write_text(src)
    patch = "+++ b/m.py\n@@ -0,0 +1,4 @@\n+def f(x):\n+    \"\"\"doc == True\"\"\"\n+    # x == 1\n+    return x == 2\n"
    assert {m.line for m in gates.generate_mutants(tmp_path, patch)} == {4}


def test_clarity_flags_unspecified_message():
    spec = FeatureSpec("t", "t", "r", "s", [], "Raise an error.", [], 'def test_x():\n    assert "totally secret words" in out\n', [])
    res = gates.clarity_lint(spec, "", "")
    assert not res["ok"] and "totally secret words" in res["problems"][0]


def test_clarity_accepts_specified_message():
    spec = FeatureSpec("t", "t", "r", "s", [], "The message is `totally secret words`.", [], 'def test_x():\n    assert "totally secret words" in out\n', [])
    assert gates.clarity_lint(spec, "", "")["ok"]


def _rec(tid, sub, beh, diff="medium"):
    return {"task_id": tid, "subsystem": sub, "behaviours": beh, "difficulty": diff}


def test_selection_prefers_distinct_subsystems():
    pool = [_rec("a", "types", ["x"], "hard"), _rec("b", "types", ["y"], "easy"), _rec("c", "help", ["z"]),
            _rec("d", "prompts", ["w"])]
    chosen, rest = select(pool, 3)
    assert {r["task_id"] for r in chosen} == {"a", "c", "d"} and [r["task_id"] for r in rest] == ["b"]


def test_every_recipe_declares_seams_and_unique_ids():
    ids = []
    for R in ALL_RECIPES:
        r = R()
        assert r.seams
        ids += [s.task_id for s in r.build(None)]
    assert len(ids) == len(set(ids)) == 6


def test_analyzer_inventory(tmp_path):
    (tmp_path / "src").mkdir()
    (tmp_path / "src" / "m.py").write_text("class A:\n    def f(self): pass\ndef g(): pass\n")
    inv = analyzer.inventory(tmp_path)
    assert ("src/m.py", "A.f") in inv and ("src/m.py", "g") in inv
