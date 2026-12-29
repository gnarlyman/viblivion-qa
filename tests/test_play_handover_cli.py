"""CLI tests for `vibqa play handover <career>`."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from types import SimpleNamespace

import pytest

from vibqa.play import career, cli


def _make_cfg(tmp_path: Path) -> SimpleNamespace:
    return SimpleNamespace(artifacts_root=tmp_path)


def test_handover_cli_requests_active_career_session(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    root = tmp_path / "ai_sessions"
    home = career.folder(root, "hero")
    home.mkdir(parents=True)
    session_dir = root / "hero_001"
    session_dir.mkdir(parents=True)
    career.save(
        home,
        {
            "name": "hero",
            "sessions": [{"session": "hero_001", "part": "story", "from": ""}],
        },
    )

    parser = argparse.ArgumentParser()
    sub = parser.add_subparsers(dest="cmd", required=True)
    cli.add_play_parser(sub)
    args = parser.parse_args(["play", "handover", "hero"])

    rc = cli.play_main(_make_cfg(tmp_path), args)  # type: ignore[arg-type]
    assert rc == 0

    out = json.loads(capsys.readouterr().out)
    assert out == {"career": "hero", "session_id": "hero_001", "cmd": "handover"}

    control_lines = (session_dir / "control.jsonl").read_text(encoding="utf-8").splitlines()
    assert len(control_lines) == 1
    entry = json.loads(control_lines[0])
    assert entry["cmd"] == "handover"
    assert isinstance(entry.get("at"), str) and entry["at"]


def test_handover_cli_rejects_missing_or_inactive_career(tmp_path: Path) -> None:
    root = tmp_path / "ai_sessions"
    home = career.folder(root, "retired")
    home.mkdir(parents=True)
    career.save(
        home,
        {
            "name": "retired",
            "sessions": [{"session": "retired_001", "ended": "stopped"}],
        },
    )

    parser = argparse.ArgumentParser()
    sub = parser.add_subparsers(dest="cmd", required=True)
    cli.add_play_parser(sub)

    for name in ("missing", "retired"):
        args = parser.parse_args(["play", "handover", name])
        with pytest.raises(SystemExit, match="is not being played"):
            cli.play_main(_make_cfg(tmp_path), args)  # type: ignore[arg-type]
