"""H-149: the default sweep set skips confirmed scenarios whose script file is gone."""

from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace

from vibqa.cli import _confirmed_with_scripts


def test_confirmed_scenarios_without_a_script_are_skipped(tmp_path: Path, capsys) -> None:
    (tmp_path / "scripts").mkdir()
    (tmp_path / "scripts" / "s_here.txt").write_text("0 wait\n", encoding="utf-8")
    cfg = SimpleNamespace(scenarios_dir=tmp_path)
    kept = _confirmed_with_scripts(cfg, [{"name": "s_here"}, {"name": "s_gone"}])  # type: ignore[arg-type]
    assert [s["name"] for s in kept] == ["s_here"]
    assert "skipping s_gone" in capsys.readouterr().out
