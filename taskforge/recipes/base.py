"""Recipe abstractions.

A *recipe* is a parametrised generator of feature tasks.  It declares the code seams it needs
(so it can be skipped when a commit does not offer them), and produces `FeatureSpec` objects: a
requirement document, a reference implementation expressed as anchored text edits, and feature tests.
Everything downstream (patch creation, validation, packaging) is generic.
"""
from __future__ import annotations

from dataclasses import dataclass, field


@dataclass
class Edit:
    """An anchored text edit.  `anchor` must occur exactly once in `file` at the base commit."""

    file: str
    anchor: str
    text: str
    mode: str = "after"  # after | before | replace


@dataclass
class FeatureSpec:
    task_id: str            # slug used for folder and test file names
    title: str
    recipe: str             # recipe family that produced it
    subsystem: str          # types | parameters | commands | help | prompts  (used for diversity)
    behaviours: list[str]   # behaviour tags (used for diversity)
    instruction: str        # instruction.md (the ONLY thing the evaluated agent sees)
    edits: list[Edit]       # reference implementation
    test_source: str        # feature tests (pytest)
    novelty_patterns: list[str]  # regexes that must NOT match upstream sources (feature must be new)
    difficulty: str = "medium"
    params: dict = field(default_factory=dict)
    origin: str = "recipe"  # recipe | llm
    existing_phrases: list[str] = field(default_factory=list)  # output text produced by pre-existing click behaviour

    @property
    def test_filename(self) -> str:
        return f"test_forge_{self.task_id.replace('-', '_')}.py"


@dataclass
class Seam:
    """Something in the code base a recipe hooks into (verified by the analyzer)."""

    file: str
    symbol: str   # e.g. "Group.resolve_command" or "BoolParamType"


class Recipe:
    name: str = "recipe"
    subsystem: str = ""
    seams: list[Seam] = []

    def build(self, inventory) -> list[FeatureSpec]:  # pragma: no cover - interface
        raise NotImplementedError
