"""Append-only session files (H-192 redesign, docs/AI_PLAY_DESIGN.md "Live AI Sessions page").

A play session never renames, deletes or reopens a file a reader can see. Every live file is an append-only
JSON-lines journal the session opens once and holds open, so a reader in another process (the WebUI, an
agent's monitor, an antivirus scanner) can never make a write fail: on Windows a rename over an open file
fails, and so can a fresh open against a reader that denies write sharing, but writes through a handle
already held do not. Each record is one `write()` of a complete line; a reader ignores bytes after the last
newline (a torn tail while the line is still being written, or after a crash).

Readers: `last_line` (current state from the end of the file), `read_lines` (every complete line).
"""

from __future__ import annotations

import json
import os
import threading
from pathlib import Path
from typing import Any


def dumps_line(obj: Any) -> bytes:
    return (json.dumps(obj, ensure_ascii=False, default=str, separators=(",", ":")) + "\n").encode("utf-8")


class Journal:
    """One append-only JSON-lines file, opened on first use and held until close()."""

    def __init__(self, path: Path) -> None:
        self.path = Path(path)
        self._fh: Any = None
        self._lock = threading.Lock()

    def append(self, obj: Any) -> None:
        data = dumps_line(obj)
        with self._lock:
            if self._fh is None:
                self._fh = open(self.path, "ab", buffering=0)  # noqa: SIM115 - held for the session
            self._fh.write(data)

    def close(self) -> None:
        with self._lock:
            if self._fh is not None:
                try:
                    self._fh.close()
                finally:
                    self._fh = None


def write_once(path: Path, obj: Any) -> None:
    """A file written exactly once, straight to its final name (manifest.json, result.json). Readers see it
    only once it is complete: a session publishes the name (a status line) after this returns, and a reader
    that finds it half-written fails to parse and simply tries again."""
    data = json.dumps(obj, indent=1, ensure_ascii=False, default=str).encode("utf-8")
    with open(path, "xb") as fh:
        fh.write(data)
        fh.flush()
        os.fsync(fh.fileno())


def last_line(path: Path, *, max_back: int = 64 * 1024) -> Any:
    """The last complete JSON line of `path` (reads at most `max_back` bytes from the end), or None."""
    try:
        with open(path, "rb") as fh:
            size = fh.seek(0, os.SEEK_END)
            n = min(size, max_back)
            fh.seek(size - n)
            raw = fh.read(n)
    except OSError:
        return None
    end = raw.rfind(b"\n")
    if end < 0:
        return None
    start = raw.rfind(b"\n", 0, end) + 1
    if start == 0 and n < size:
        return None  # the line is longer than max_back
    try:
        return json.loads(raw[start:end])
    except ValueError:
        return None


def read_lines(path: Path) -> list[Any]:
    """Every complete, parseable line (a torn last line is skipped)."""
    try:
        raw = Path(path).read_bytes()
    except OSError:
        return []
    out = []
    for ln in raw[: raw.rfind(b"\n") + 1].split(b"\n"):
        if ln.strip():
            try:
                out.append(json.loads(ln))
            except ValueError:
                continue
    return out
