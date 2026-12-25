"""`vibqa import-scenarios` never overwrites a scenario by itself (H-510)."""

from __future__ import annotations

import json
from dataclasses import replace
from pathlib import Path

import pytest

from vibqa.cli import main
from vibqa.config import load_config
from vibqa.db import Database
from vibqa.scenarios import load_scenario_index

OLD = "# old\n800 key_down 0x11\n"
IMPROVED = "# old\n800 key_down 0x11\n900 key_down 0x01\n"


@pytest.fixture
def cfg(tmp_path, monkeypatch):
    """`s_same` and `s_improved` are here already, `s_new` only in the other repository."""
    host = tmp_path / "host" / "data"
    (host / "scenarios").mkdir(parents=True)
    names = ("s_same", "s_improved", "s_new")
    status = {n: {"status": "confirmed", "note": "host"} for n in names} | {"s_draft": {"status": "draft"}}
    (host / "scenarios_status.json").write_text(json.dumps(status), encoding="utf-8")
    (host / "scenarios" / "s_shots.json").write_text(
        json.dumps({n: {"exit_frame": 900, "shots": "850"} for n in names}), encoding="utf-8"
    )
    for n in names:
        (host / "scenarios" / f"{n}.txt").write_bytes(OLD.replace("\n", "\r\n").encode())
    cfg = replace(
        load_config(), repo_root=tmp_path / "repo", artifacts_root=tmp_path / "qa",
        oblivion_host_repo=tmp_path / "host",
    )
    (cfg.scenarios_dir / "scripts").mkdir(parents=True)
    monkeypatch.setattr("vibqa.cli.load_config", lambda _path=None: cfg)
    assert main(["import-scenarios"]) == 0
    write(cfg, "s_improved", IMPROVED, exit_frame=1000, mods=["fish"])
    write(cfg, "s_new", None)
    return cfg


def write(cfg, name: str, script: str | None, **entry) -> None:
    index, path = cfg.scenarios_dir / "index.json", cfg.scenarios_dir / "scripts" / f"{name}.txt"
    rows = [r for r in load_scenario_index(cfg.scenarios_dir) if script is not None or r["name"] != name]
    if script is None:
        path.unlink()
    else:
        path.write_bytes(script.encode())
        next(r for r in rows if r["name"] == name).update(entry)
    index.write_text(json.dumps({"scenarios": rows}), encoding="utf-8")


def files(folder: Path) -> dict[str, bytes]:
    return {str(p.relative_to(folder)): p.read_bytes() for p in folder.rglob("*") if p.is_file()}


def by_name(cfg) -> dict[str, dict]:
    return {str(r["name"]): r for r in load_scenario_index(cfg.scenarios_dir)}


def test_only_missing_scenarios_are_added(cfg, capsys) -> None:
    before = by_name(cfg)
    capsys.readouterr()
    assert main(["import-scenarios"]) == 0
    out = capsys.readouterr().out
    assert "Added 1, replaced 0" in out and "Kept 1 that differ" in out and "s_improved" in out
    after = by_name(cfg)
    assert {n: after[n] for n in before} == before and set(after) == {"s_same", "s_improved", "s_new"}
    assert (cfg.scenarios_dir / "scripts" / "s_improved.txt").read_text() == IMPROVED
    unchanged = files(cfg.scenarios_dir)
    assert main(["import-scenarios"]) == 0
    assert files(cfg.scenarios_dir) == unchanged


def test_a_named_scenario_is_replaced(cfg, capsys) -> None:
    before = files(cfg.scenarios_dir)
    assert main(["import-scenarios", "--replace", "s_typo"]) == 1
    assert "s_typo" in capsys.readouterr().err and files(cfg.scenarios_dir) == before
    assert main(["import-scenarios", "--replace", "s_improved"]) == 0
    row = by_name(cfg)["s_improved"]
    assert (cfg.scenarios_dir / "scripts" / "s_improved.txt").read_text() == OLD
    assert row["exit_frame"] == 900 and row["mods"] == ["fish"]


def test_a_script_without_an_index_entry_is_kept(cfg, capsys) -> None:
    draft = cfg.scenarios_dir / "scripts" / "s_new.txt"
    draft.write_text("# my draft\n")
    assert main(["import-scenarios"]) == 0
    assert "s_new" in capsys.readouterr().out and draft.read_text() == "# my draft\n"
    assert "s_new" not in by_name(cfg)


def test_sync_updates_the_database_and_no_files(cfg, capsys) -> None:
    before = files(cfg.scenarios_dir)
    assert main(["sync-scenarios"]) == 0
    assert "Loaded 2 scenarios" in capsys.readouterr().out
    assert Database(cfg.db_path).get_scenario("s_improved")["exit_frame"] == 1000
    assert files(cfg.scenarios_dir) == before
