import hashlib
import json
from pathlib import Path
from typing import Any

import pytest

from vibqa.scenarios import get_current_scenario


class _FakeDb:
    def __init__(self, row: dict[str, Any] | None) -> None:
        self.row = row
        self.synced: list[dict[str, Any]] = []

    def get_scenario(self, name: str) -> dict[str, Any] | None:
        return self.row

    def sync_scenarios_from_index(self, entries: list[dict[str, Any]]) -> int:
        self.synced.extend(entries)
        e = entries[0]
        self.row = {
            "name": e["name"],
            "status": (self.row or {}).get("status", e.get("status")),
            "shot_frames": e["shot_frames"],
            "exit_frame": e["exit_frame"],
            "script_sha256": e["source_sha256"],
        }
        return 1


def _row(sha: str) -> dict[str, Any]:
    return {
        "name": "s_x",
        "status": "confirmed",
        "shot_frames": [400],
        "exit_frame": 800,
        "script_sha256": sha,
    }


def _setup(tmp_path: Path, script: bytes, index_sha: str | None) -> str:
    (tmp_path / "scripts").mkdir()
    (tmp_path / "scripts" / "s_x.txt").write_bytes(script)
    entries = []
    if index_sha is not None:
        entries.append(
            {"name": "s_x", "subsystem": "Misc", "exit_frame": 900, "shot_frames": [500],
             "source_sha256": index_sha}
        )
    (tmp_path / "index.json").write_text(json.dumps({"scenarios": entries}), encoding="utf-8")
    return hashlib.sha256(script).hexdigest()


def test_matching_row_is_returned_unchanged(tmp_path: Path) -> None:
    sha = _setup(tmp_path, b"100 key_down 0x29\n", None)
    db = _FakeDb(_row(sha))
    assert get_current_scenario(db, tmp_path, "s_x")["shot_frames"] == [400]
    assert not db.synced


def test_stale_row_is_resynced_from_index_keeping_status(tmp_path: Path) -> None:
    sha = _setup(tmp_path, b"100 key_down 0x29\n", None)
    _setup_index = tmp_path / "index.json"
    _setup_index.write_text(
        json.dumps(
            {
                "scenarios": [
                    {
                        "name": "s_x",
                        "subsystem": "Misc",
                        "status": "unconfirmed",
                        "exit_frame": 900,
                        "shot_frames": [500],
                        "source_sha256": sha,
                    }
                ]
            }
        ),
        encoding="utf-8",
    )
    db = _FakeDb(_row("old"))
    sc = get_current_scenario(db, tmp_path, "s_x")
    assert sc["shot_frames"] == [500] and sc["exit_frame"] == 900
    assert db.synced and db.synced[0]["status"] == "confirmed"


def test_mismatch_everywhere_raises(tmp_path: Path) -> None:
    _setup(tmp_path, b"100 key_down 0x29\n", "also-old")
    db = _FakeDb(_row("old"))
    with pytest.raises(RuntimeError, match="matches neither"):
        get_current_scenario(db, tmp_path, "s_x")
