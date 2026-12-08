"""H-120: instrumented builds are never the implicit default viblivion build."""

from __future__ import annotations

from pathlib import Path

import pytest

from vibqa.db import Database
from vibqa.runners.viblivion_runner import _pick_viblivion_build


def test_default_build_skips_instrumented(tmp_path: Path) -> None:
    db = Database(tmp_path / "vibqa.sqlite")
    db.init_schema()
    good = db.create_build(engine_kind="viblivion", label="main-allprs", status="ready")
    traced = db.create_build(
        engine_kind="viblivion", label="g67-trace-INSTRUMENTED-no-sweeps", status="ready"
    )
    assert _pick_viblivion_build(db, None)["id"] == good
    # Explicit selection still works.
    assert _pick_viblivion_build(db, traced)["id"] == traced


def test_default_build_none_eligible(tmp_path: Path) -> None:
    db = Database(tmp_path / "vibqa.sqlite")
    db.init_schema()
    db.create_build(engine_kind="viblivion", label="x-INSTRUMENTED", status="ready")
    with pytest.raises(RuntimeError):
        _pick_viblivion_build(db, None)
