"""Single-writer rolling journals, bounded history and verified streaming reads.

A chapter is published by its seal, after all three files have been flushed.
A crashed writer leaves an unsealed directory. A new writer never reuses it.
"""

from __future__ import annotations

import hashlib
import json
import math
import os
import threading
import time
from collections import deque
from collections.abc import Callable, Iterator, Sequence
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any

from vibqa.play import journal

STREAMS = ("turns", "status", "driver_io")
SCHEMA = "play-chapter/1"
SEAL = "seal.json"


@dataclass(slots=True)
class SessionCounters:
    records: int = 0
    model_turns: int = 0
    harness_turns: int = 0
    skill_turns: int = 0

    def observe(self, row: dict) -> None:
        self.records += 1
        actor = row.get("actor")
        if actor in ("model", "human"):
            self.model_turns += 1
        elif actor == "harness":
            self.harness_turns += 1
        elif actor == "skill":
            self.skill_turns += 1

    def status(self) -> dict[str, int]:
        return {"turn": self.model_turns, "records": self.records}


class TurnRing(Sequence):
    """Indices and slices address the recent window only. Counters span evictions."""

    def __init__(self, capacity: int = 128, *, counters: SessionCounters | None = None):
        if capacity < 1:
            raise ValueError("positive turn capacity required")
        self._rows: deque[dict] = deque(maxlen=capacity)
        self.counters = counters or SessionCounters()

    def append(self, row: dict) -> None:
        self.counters.observe(row)
        self._rows.append(row)

    def __len__(self):
        return len(self._rows)

    def __getitem__(self, index):
        return list(self._rows)[index] if isinstance(index, slice) else self._rows[index]

    def __iter__(self):
        return iter(self._rows)

    def __reversed__(self):
        return reversed(self._rows)


class ChapterWriter:
    """Rotate on the next append after 30 minutes, or explicitly at handover."""

    def __init__(
        self,
        session: Path,
        *,
        interval_s: float = 1800,
        capacity: int = 128,
        clock: Callable[[], float] = time.monotonic,
        counters: SessionCounters | None = None,
    ):
        if not math.isfinite(interval_s) or interval_s <= 0:
            raise ValueError("positive chapter duration required")
        self.root = Path(session) / "chapters"
        self.root.mkdir(parents=True, exist_ok=True)
        self._number = max((int(d.name) for d in self.root.iterdir() if d.name.isdecimal()), default=0)
        if counters is None and self._number:
            last = self.root / f"{self._number:06d}"
            if (last / SEAL).is_file():
                counters = SessionCounters(**metadata(last)["counters"])
        self.turns = TurnRing(capacity, counters=counters)
        self.counters = self.turns.counters
        self.interval_s, self.clock = interval_s, clock
        self._lock = threading.Lock()
        self._closed = False
        self._files: dict[str, Any] = {}
        self.current: Path | None = None

    def _open(self, now: float):
        self._number += 1
        folder = self.root / f"{self._number:06d}"
        folder.mkdir()
        self._start = now
        self._started_at = time.time()
        self._counts = dict.fromkeys(STREAMS, 0)
        self._hashes = {s: hashlib.sha256() for s in STREAMS}
        self._first = self._last = None
        self.current = folder
        for name in STREAMS:
            self._files[name] = (folder / f"{name}.jsonl").open("xb", buffering=0)

    def append(self, stream: str, row: dict) -> None:
        if stream not in STREAMS or not isinstance(row, dict):
            raise ValueError("expected a chapter stream and JSON object")
        turn = row.get("turn") if stream == "turns" else None
        if stream == "turns" and (type(turn) is not int or turn < 0):
            raise ValueError("expected a non-negative journal turn")
        data = journal.dumps_line(row)
        with self._lock:
            if self._closed:
                raise ValueError("closed chapter writer")
            now = self.clock()
            try:
                if self.current and now - self._start >= self.interval_s:
                    self._seal(now)
                if not self.current:
                    self._open(now)
                if self._files[stream].write(data) != len(data):
                    raise OSError("short chapter write")
                self._hashes[stream].update(data)
                self._counts[stream] += 1
                if turn is not None:
                    self._first = turn if self._first is None else min(self._first, turn)
                    self._last = turn if self._last is None else max(self._last, turn)
                    self.turns.append(row)
            except BaseException:
                self._closed = True
                self._close_files()
                raise

    def _close_files(self):
        for f in self._files.values():
            f.close()
        self._files.clear()

    def _seal(self, now):
        folder = self.current
        if folder is None:
            return None
        try:
            streams = {}
            for name, f in self._files.items():
                f.flush()
                os.fsync(f.fileno())
                streams[name] = dict(
                    rows=self._counts[name], bytes=f.tell(), sha256=self._hashes[name].hexdigest()
                )
            self._close_files()
            meta = dict(
                schema=SCHEMA,
                chapter=folder.name,
                started_at=self._started_at,
                duration_s=now - self._start,
                streams=streams,
                first_turn=self._first,
                last_turn=self._last,
                counters=asdict(self.counters),
            )
            meta["sha256"] = _seal_digest(meta)
            tmp = folder / "seal.tmp"
            journal.write_once(tmp, meta)
            tmp.rename(folder / SEAL)
        except BaseException:
            self._closed = True
            self._close_files()
            raise
        self.current = None
        return folder

    def seal(self) -> Path | None:
        with self._lock:
            return self._seal(self.clock()) if not self._closed else None

    def close(self):
        with self._lock:
            if not self._closed:
                self._seal(self.clock())
                self._closed = True

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.close()


def _seal_digest(info: dict) -> str:
    data = json.dumps(info, sort_keys=True, separators=(",", ":")).encode()
    return hashlib.sha256(data).hexdigest()


def metadata(folder: Path) -> dict:
    info = json.loads((folder / SEAL).read_bytes())
    if (
        not isinstance(info, dict)
        or info.get("schema") != SCHEMA
        or info.get("chapter") != folder.name
        or set(info.get("streams") or ()) != set(STREAMS)
    ):
        raise ValueError(f"Invalid chapter seal in {folder}")
    if info.pop("sha256", None) != _seal_digest(info):
        raise ValueError(f"Chapter seal checksum mismatch for {folder}")
    return info


def read_chapter(folder: Path, stream: str = "turns", *, at: int | None = None) -> Iterator[dict]:
    """Verify a sealed stream before yielding any records, even for a one-turn query."""
    if stream not in STREAMS:
        raise ValueError("unknown chapter stream")
    info = metadata(folder)
    if at is not None and (info["first_turn"] is None or not info["first_turn"] <= at <= info["last_turn"]):
        return
    path = folder / f"{stream}.jsonl"
    with path.open("rb") as fp:
        receipt = info["streams"][stream]
        sha = hashlib.file_digest(fp, "sha256").hexdigest()
        if sha != receipt["sha256"] or fp.seek(0, os.SEEK_END) != receipt["bytes"]:
            raise ValueError(f"Chapter checksum mismatch for {path}")
        fp.seek(0)
        rows = 0
        for line in fp:
            row = json.loads(line)
            if not isinstance(row, dict) or not line.endswith(b"\n"):
                raise ValueError(f"Invalid chapter record in {path}")
            rows += 1
            if at is None or row.get("turn") == at:
                yield row
        if rows != receipt["rows"]:
            raise ValueError(f"Chapter record count mismatch for {path}")
