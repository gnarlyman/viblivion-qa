"""Keep new packages layered and ratchet legacy debt independently for each tree."""

from __future__ import annotations

import ast
import io
import re
import tokenize
from collections import Counter
from importlib.util import resolve_name
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1] / "src/vibqa"
# A layer can depend on its foundations, never on a sibling or a controller above it.
LAYERS = {"ipc": 0, "state": 1, "nav": 2, "ui": 2, "combat": 2, "quests": 2, "brain": 3, "soak": 4}
MUTATORS = {
    "append",
    "extend",
    "update",
    "setdefault",
    "pop",
    "popitem",
    "remove",
    "discard",
    "insert",
    "clear",
    "add",
    "sort",
    "reverse",
    "__setitem__",
    "__delitem__",
}
ISSUE = re.compile(r"\bAI-\d+\b")


def session_member(node):
    return isinstance(node, ast.Attribute) and isinstance(node.value, ast.Name) and node.value.id == "session"


def private(node):
    while isinstance(node, (ast.Subscript, ast.Attribute)):
        if session_member(node):
            return node.attr.startswith("_")
        node = node.value
    return False


def imports(node, package):
    if isinstance(node, ast.Import):
        yield from (alias.name for alias in node.names)
    if isinstance(node, ast.ImportFrom):
        base = resolve_name("." * node.level + (node.module or ""), package)
        yield base
        for alias in node.names:
            yield base + "." + alias.name


def violations(code: str, package: str):
    layer = package.split(".")[2] if package.startswith("vibqa.play.") else None
    if "AI-" in code:
        for token in tokenize.generate_tokens(io.StringIO(code).readline):
            if token.type == tokenize.COMMENT:
                for _ in ISSUE.finditer(token.string):
                    yield token.start[0], "issue"
    for node in ast.walk(ast.parse(code)):
        if session_member(node) and node.attr == "__dict__":
            yield node.lineno, "dict"
        elif isinstance(node, (ast.Attribute, ast.Subscript)) and isinstance(node.ctx, (ast.Store, ast.Del)):
            if private(node):
                yield node.lineno, "private"
        elif isinstance(node, ast.Call):
            fn = node.func
            if isinstance(fn, ast.Attribute) and fn.attr in MUTATORS and private(fn.value):
                yield node.lineno, "private"
            if (
                isinstance(fn, ast.Name)
                and fn.id in ("setattr", "delattr", "getattr")
                and len(node.args) >= 2
                and isinstance(node.args[0], ast.Name)
                and node.args[0].id == "session"
                and isinstance(node.args[1], ast.Constant)
            ):
                name = node.args[1].value
                if name == "__dict__":
                    yield node.lineno, "dict"
                elif fn.id != "getattr" and str(name).startswith("_"):
                    yield node.lineno, "private"
        if layer in LAYERS and isinstance(node, (ast.Import, ast.ImportFrom)):
            for name in imports(node, package):
                if name.startswith("vibqa.play."):
                    dep = name.split(".")[2]
                    if dep in LAYERS and dep != layer and LAYERS[dep] >= LAYERS[layer]:
                        yield node.lineno, f"upward import of {dep}"
                        break


# Baseline from 7253da15. Lower these caps as legacy owners are retired.
CAPS = {"play": {"issue": 452, "private": 290, "dict": 272}, "rt_play": {"issue": 51}}


def test_play_architecture():
    errors = []
    for tree, caps in CAPS.items():
        counts = Counter()
        for path in (ROOT / tree).rglob("*.py"):
            parts = path.relative_to(ROOT).parts
            package = ".".join(("vibqa", *parts[:-1]))
            strict = tree == "play" and parts[1] in LAYERS
            for line, rule in violations(path.read_text(encoding="utf-8-sig"), package):
                if strict:
                    errors.append(f"{path.name}:{line} {rule}")
                else:
                    counts[rule] += 1
        for rule, count in counts.items():
            if count > caps.get(rule, 0):
                errors.append(f"{tree} {rule} {count} exceeds {caps.get(rule, 0)}")
    assert not errors, "\n".join(errors)


def test_guard_recognizes_relative_imports_and_indirect_writes():
    sample = """
from .. import combat
from vibqa.play.brain import decide
import vibqa.play.ui
session.__dict__.setdefault("x", 0)
session._cache[key] = 1
setattr(session, "_x", False)
session._items.append(item)
# AI-123
"""
    hits = set(violations(sample, "vibqa.play.nav"))
    assert {rule for _, rule in hits} >= {
        "upward import of combat",
        "upward import of brain",
        "upward import of ui",
        "dict",
        "private",
        "issue",
    }
    assert not list(
        violations(
            'from ..state import WorldSnapshot\nfrom . import walker\nlabel = "AI-123"\nx = session._x',
            "vibqa.play.nav",
        )
    )
