"""A game that is played on in after a death (AI-880): every life keeps its own session, and the build page
still counts its hours."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from vibqa.play import career
from vibqa.web import ai_hall, build_stability


def _life(root: Path, n: int, reason: str, final: dict[str, Any], *, loads: int,
          pid: int = 7) -> dict[str, Any]:
    folder = root / f"x_{n:03d}"
    folder.mkdir(parents=True)
    sid, build = folder.name, {"id": 399}
    manifest = {"session_id": sid, "build": build, "options": {},
                "created_at": f"2026-12-28T1{n}:00:00+00:00"}
    result = {"session_id": sid, "stop_reason": reason, "finished_at": f"2026-12-28T1{n}:30:00+00:00",
              "virtual_ms": 1_800_000, "game": {"final": final},
              "running": {"pid": pid, "born": 5, "loads": loads, "parked": final.get("parked", False)}}
    (folder / "manifest.json").write_text(json.dumps(manifest), encoding="utf-8")
    (folder / "result.json").write_text(json.dumps(result), encoding="utf-8")
    return build_stability._attempt(root, sid, {})


PARKED = {"parked": True, "exit_code": None}


def test_a_death_in_a_game_that_runs_on_is_a_death_and_clean_play(tmp_path: Path) -> None:
    rows = [_life(tmp_path, 1, "dead", PARKED, loads=0), _life(tmp_path, 2, "dead", PARKED, loads=1),
            _life(tmp_path, 3, "stopped", {"exit_code": 0, "clean_exit": True}, loads=2)]
    assert [r["kind"] for r in rows] == ["kept", "kept", "clean"]
    told = build_stability._summary(rows)
    assert told["total"] == 3 and told["since"] == 3 * 1_800_000 and told["exits"] == 0
    longest = build_stability._longest(rows)
    assert longest == {"ms": 3 * 1_800_000, "sessions": 3, "loads": 2, "crashed": False, "sid": "x_003"}
    hall = [ai_hall._row(tmp_path, f"x_{n:03d}", {}) for n in (1, 2, 3)]
    assert [h["dead"] for h in hall] == [True, True, False]
    assert [h["ms"] for h in hall] == [1_800_000] * 3


def test_a_crash_while_the_save_loads_counts_once_and_ends_that_game(tmp_path: Path) -> None:
    crash = {"exit_code": 0xC0000005, "clean_exit": False, "crash_at": "Oblivion64.exe+0x1"}
    rows = [_life(tmp_path, 1, "dead", PARKED, loads=0), _life(tmp_path, 2, "game_exited", crash, loads=1),
            _life(tmp_path, 3, "dead", PARKED, loads=0, pid=8)]
    told = build_stability._summary(rows)
    assert told["exits"] == 1 and told["since"] == 1_800_000  # only what was played after it
    assert build_stability._longest(rows)["crashed"] is True
    result = json.loads((tmp_path / "x_002" / "result.json").read_text(encoding="utf-8"))
    assert career.crashes(result)["crash"][0]["when"] == "in play"


def test_older_sessions_without_a_note_of_their_game_still_count(tmp_path: Path) -> None:
    row = _life(tmp_path, 1, "dead", {"exit_code": 0}, loads=0)
    row.pop("game")
    row.pop("loads")
    assert build_stability._longest([row]) is None and build_stability._summary([row])["clean_since"] == 1
