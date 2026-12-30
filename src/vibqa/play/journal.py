"""Append-only session files (AI-3 redesign, docs/AI_PLAY_DESIGN.md "Live AI Sessions page").

A play session never renames, deletes or reopens a file a reader can see. Every live file is an append-only
JSON-lines journal the session opens once and holds open, so a reader in another process (the WebUI, an
agent's monitor, an antivirus scanner) can never make a write fail: on Windows a rename over an open file
fails, and so can a fresh open against a reader that denies write sharing, but writes through a handle
already held do not. Each record is one `write()` of a complete line; a reader ignores bytes after the last
newline (a torn tail while the line is still being written, or after a crash).

Readers: `last_line` (current state from the end of the file), `read_lines` (every complete line).

The long journals of a finished session are packed (`play/packing.py`): `turns.jsonl` is then
`turns.jsonl.xz`. `open_lines`, `kept` and `signature` take either.
"""

from __future__ import annotations

import io
import json
import lzma
import os
import threading
from contextlib import ExitStack
from pathlib import Path
from typing import Any, BinaryIO

PACKED, CONTENTS = ".xz", "packed.json"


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


def packed(path: Path) -> Path:
    return path.with_name(path.name + PACKED)


def kept(path: Path) -> bool:
    """Whether there is this journal, as it was written or packed."""
    return path.is_file() or packed(path).is_file()


def _shards(path: Path):
    """Only fall back for a missing flat journal. Chapter-aware readers handle mixed prefixes."""
    if path.name in ("turns.jsonl", "status.jsonl", "driver_io.jsonl"):
        from vibqa.play.soak.recording import _chapters

        yield from _chapters(path.parent)


class _ChapterReader(io.RawIOBase):
    """Verified, forward-only byte stream for checkpoint validation and career recovery."""

    def __init__(self, folders, stream):
        self._folders = iter(folders)
        self._stream = stream
        self._file = None
        self._stack = ExitStack()

    def readable(self):
        return True

    def readinto(self, buffer):
        from vibqa.play.soak.chapters import metadata, verified_stream

        while True:
            if self._file is None:
                folder = next(self._folders, None)
                if folder is None:
                    return 0
                ctx = verified_stream(folder, self._stream, metadata(folder))
                self._file = self._stack.enter_context(ctx)
            if size := self._file.readinto(buffer):
                return size
            self._stack.close()
            self._file = None

    def close(self):
        self._stack.close()
        self._file = None
        super().close()


def open_lines(path: Path) -> BinaryIO:
    """The journal's bytes from the start, as it was written or packed. Unpacking takes a tenth of the time
    that reading the JSON does."""
    try:
        return path.open("rb")
    except FileNotFoundError:
        if not packed(path).is_file():
            if folders := list(_shards(path)):
                return io.BufferedReader(_ChapterReader(folders, path.stem))
            raise
        return lzma.open(packed(path), "rb")  # type: ignore[return-value]


def signature(path: Path) -> tuple[int, int]:
    """Size and time of the journal as it was written: the same before and after packing."""
    try:
        stat = path.stat()
        return stat.st_size, stat.st_mtime_ns
    except FileNotFoundError:
        if not packed(path).is_file() and (folders := list(_shards(path))):
            from vibqa.play.soak.chapters import metadata

            size = latest = 0
            for folder in folders:
                receipt = metadata(folder)["streams"][path.stem]
                file = folder / path.name
                if "packed_bytes" in receipt:
                    file = packed(file)
                size += receipt["bytes"]
                latest = max(latest, file.stat().st_mtime_ns)
            return size, latest
        try:
            row = json.loads((path.parent / CONTENTS).read_bytes())[path.name]
            return int(row["bytes"]), int(row["mtime_ns"])
        except (KeyError, TypeError, ValueError):
            raise FileNotFoundError(path) from None


def read_lines(path: Path) -> list[Any]:
    """Every complete, parseable line (a torn last line is skipped)."""
    try:
        with open_lines(Path(path)) as fh:
            raw = fh.read()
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
