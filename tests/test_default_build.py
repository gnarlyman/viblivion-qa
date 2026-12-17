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


def test_explicit_build_remains_available_after_a_hundred_new_registrations(tmp_path: Path) -> None:
    db = Database(tmp_path / "vibqa.sqlite")
    db.init_schema()
    pinned = db.create_build(engine_kind="viblivion", label="campaign", status="ready")
    for i in range(100):
        latest = db.create_build(engine_kind="viblivion", label=f"other-{i}", status="ready")
    assert _pick_viblivion_build(db, pinned)["label"] == "campaign"
    assert _pick_viblivion_build(db, None)["id"] == latest
    with pytest.raises(KeyError, match="not found"):
        _pick_viblivion_build(db, latest + 1)


def test_sweep_finds_a_build_older_than_the_newest_hundred(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """H-506: `vibqa sweep --build-id` looked only at the newest 100 builds."""
    import argparse

    from vibqa import cli

    db = Database(tmp_path / "vibqa.sqlite")
    db.init_schema()
    pinned = db.create_build(engine_kind="viblivion", label="old", status="ready")
    for i in range(100):
        db.create_build(engine_kind="viblivion", label=f"other-{i}", status="ready")
    monkeypatch.setattr(cli, "_sync_db", lambda cfg: db)
    # An invalid --shim-fps stops the sweep right after the build lookup, before any game starts.
    args = argparse.Namespace(build_id=pinned, shim=True, shim_fps=0)
    assert cli._run_sweep_cmd(None, args) == 1  # type: ignore[arg-type]
    out = capsys.readouterr().out
    assert "not found" not in out
    assert "--shim-fps" in out


def test_default_build_none_eligible(tmp_path: Path) -> None:
    db = Database(tmp_path / "vibqa.sqlite")
    db.init_schema()
    db.create_build(engine_kind="viblivion", label="x-INSTRUMENTED", status="ready")
    with pytest.raises(RuntimeError):
        _pick_viblivion_build(db, None)
