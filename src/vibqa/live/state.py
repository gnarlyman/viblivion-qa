"""What the pages show about live video, read from the streamers' files. Never starts or asks one."""

from __future__ import annotations

import json
from contextlib import suppress
from pathlib import Path

from vibqa.live import frames
from vibqa.play import store

_journal: dict = {}


def streamer(root: Path, sid: str) -> dict | None:
    """The running streamer of a session, if any."""
    entry = store.read_json_cached(root / "live_video" / f"{sid}.json")
    if not isinstance(entry, dict) or not isinstance(entry.get("port"), int) or not store.owner_alive(entry):
        return None
    return entry


def video_state(root: Path, sid: str, status: dict) -> dict:
    """For the session cards: whether live video can be watched, and the recording in progress."""
    entry = streamer(root, sid)
    rec = (entry or {}).get("recording")
    return {
        "video": frames.available(status.get("game_pid")),
        "recording": {"started_at": rec.get("started_at")}
        if isinstance(rec, dict) and rec.get("state") in ("starting", "recording") else None,
    }


def recording_history(root: Path) -> list[dict]:
    """All finished recordings, oldest first. Treat the cached entries as read-only."""
    path = root / "live_video" / "recordings.jsonl"
    try:
        stamp = path.stat()
        signature = (stamp.st_mtime_ns, stamp.st_size)
        if _journal.get("key") != (str(path), signature):
            rows = []
            for line in path.read_text(encoding="utf-8").splitlines():
                with suppress(ValueError):
                    row = json.loads(line)
                    if isinstance(row, dict):
                        rows.append(row)
            _journal.update(key=(str(path), signature), rows=rows)
    except OSError:
        return []
    return _journal["rows"]


def recordings(root: Path, sid: str) -> list[dict]:
    """Finished recordings of a session, oldest first."""
    return [{k: v for k, v in r.items() if k != "session_id"} for r in recording_history(root)
            if r.get("session_id") == sid]
