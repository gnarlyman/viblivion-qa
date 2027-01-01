"""`vibqa crashes`: every crash with its place, its dump and its issue (H-517)."""

import json
import sqlite3
from pathlib import Path
from types import SimpleNamespace

from test_crash_dumps import minidump

from vibqa import crashes


def _root(tmp_path: Path) -> SimpleNamespace:
    cfg = SimpleNamespace(artifacts_root=tmp_path, artifacts_dir=tmp_path / "artifacts",
                          db_path=tmp_path / "vibqa.sqlite")
    db = sqlite3.connect(cfg.db_path)
    db.execute("CREATE TABLE builds (id INTEGER, exe_path TEXT)")
    db.execute("INSERT INTO builds VALUES (359, 'E:/builds/main/Oblivion64.exe')")
    db.execute("CREATE TABLE runs (id INTEGER, engine_kind TEXT, scenario_name TEXT, build_id INTEGER,"
               " exit_code INTEGER, summary_json TEXT, started_at TEXT)")
    db.executemany("INSERT INTO runs VALUES (?,?,?,?,?,?,?)", [
        (1, "viblivion", "s_a", 359, 0, "{}", "2026-12-24T10:00:00+00:00"),
        (2, "viblivion", "s_b", 359, 3221225477, json.dumps({"crash_dump": str(tmp_path / "old.dmp")}),
         "2026-12-24T11:00:00+00:00"),
        (3, "viblivion", "s_c", 359, 3221225477, "{}", "2026-12-24T12:00:00+00:00"),
        (4, "retail", "s_c", None, 3221225477, "{}", "2026-12-24T12:00:00+00:00")])
    db.commit()
    db.close()
    return cfg


def _session(root: Path, name: str, reason: str, end: dict) -> Path:
    home = root / "ai_sessions" / name
    home.mkdir(parents=True)
    (home / "result.json").write_text(json.dumps({
        "stop_reason": reason, "game": {"final": end},
        "run": {"symbols": {"exe_path": "E:/builds/main/Oblivion64.exe"}}}), encoding="utf-8")
    return home


def test_every_crash_is_listed_with_its_dump_and_its_issue(tmp_path):
    cfg = _root(tmp_path)
    kept = tmp_path / "dumps" / "kept" / "life_01_008" / "Oblivion64.exe.5.dmp"
    kept.parent.mkdir(parents=True)
    kept.write_bytes(minidump(0x140390B42))
    # The record names the place the dump was moved from; the note beside it knows better.
    home = _session(tmp_path, "life_01_008", "game_exited",
                    {"exit_code": 3221225477, "crash_dump": str(tmp_path / "dumps" / kept.name)})
    (home / "crash").mkdir()
    (home / "crash" / "where.txt").write_text(f"{kept}\n", encoding="utf-8")
    _session(tmp_path, "fine", "stopped", {"exit_code": 0})
    page = tmp_path / "docs" / "issues" / "G-198" / "README.md"
    page.parent.mkdir(parents=True)
    page.write_text("Crash at `Oblivion64.exe+0x390B42`.", encoding="utf-8")
    rows = {r["who"]: r for r in crashes.listing(cfg, tmp_path / "docs", tmp_path / "none")}
    assert set(rows) == {"life_01_008", "V#2", "V#3"}
    life = rows["life_01_008"]
    assert (life["at"], life["issue"], life["build"], life["phase"], life["state"], life["dump"]) == (
        "Oblivion64.exe+0x390b42", "G-198", 359, "in play", "kept", str(kept))
    assert (rows["V#2"]["state"], rows["V#3"]["state"]) == ("gone", "none")
    text = crashes.report(list(rows.values()), 20)
    assert "3 crashes, 3 shown. Dumps: 1 kept, 0 rotates, 1 gone, 1 none" in text
    assert str(kept) in text and "1x Oblivion64.exe+0x390b42 on build 359 (G-198)" in text


def test_a_dump_no_record_names_is_listed_too(tmp_path):
    # The static audit has a database of its own: 75 dumps lay in the folder, and the list said nothing.
    cfg, dumps = _root(tmp_path), tmp_path / "dumps"
    dumps.mkdir()
    (dumps / "Oblivion64.exe.7.dmp").write_bytes(minidump(0x140390B42))
    (dumps / "Oblivion64.exe.8.dmp").write_bytes(b"MDMP")  # cut off
    _session(tmp_path, "life_01_009", "game_exited",
             {"exit_code": 3221225477, "crash_dump": str(dumps / "Oblivion64.exe.9.dmp")})
    (dumps / "Oblivion64.exe.9.dmp").write_bytes(minidump(0x140390B42))
    rows = crashes.listing(cfg, tmp_path / "docs", dumps)
    loose = {Path(r["dump"]).name: r for r in rows if not r.get("ours", True)}
    assert set(loose) == {"Oblivion64.exe.7.dmp", "Oblivion64.exe.8.dmp"}  # the session's own comes once
    assert loose["Oblivion64.exe.7.dmp"]["at"] == "Oblivion64.exe+0x390b42"
    assert loose["Oblivion64.exe.8.dmp"]["code"] == "cut off"
    assert "started from" in crashes.report(rows, 20)


def test_a_place_in_windows_names_no_issue_but_the_dump_does():
    # Two heap failures end at the same place of ntdll, and the second was listed as the first.
    known = {"ntdll.dll+0x117eb5": "G-208", r"f:\kept\a\oblivion64.exe.1.dmp": "G-226",
             "oblivion64.exe+0x390b42": "G-198"}
    heap = {"at": "ntdll.dll+0x117eb5", "dump": r"F:\kept\b\Oblivion64.exe.2.dmp"}
    assert crashes._issue(heap, known) == ""
    assert crashes._issue({**heap, "dump": r"F:\kept\a\Oblivion64.exe.1.dmp"}, known) == "G-226"
    assert crashes._issue({"at": "Oblivion64.exe+0x390b42", "dump": None}, known) == "G-198"
