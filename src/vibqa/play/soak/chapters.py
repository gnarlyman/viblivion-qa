"""Single-writer rolling journals, bounded history and verified streaming reads.

A raw seal publishes a complete chapter. A single worker later replaces it
with a packed seal after both compressed streams have passed verification.
A crashed writer leaves an unsealed directory. A new writer never reuses it.
"""

from __future__ import annotations

import contextlib
import hashlib
import heapq
import json
import lzma
import math
import os
import shutil
import tempfile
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
        max_bytes: int = 128 * 1024 * 1024,
        capacity: int = 128,
        subprocess_pack: bool = False,
        clock: Callable[[], float] = time.monotonic,
        counters: SessionCounters | None = None,
    ):
        if not math.isfinite(interval_s) or interval_s <= 0:
            raise ValueError("positive chapter duration required")
        if not isinstance(max_bytes, int) or max_bytes <= 0:
            raise ValueError("positive chapter byte limit required")
        self._subprocess_pack = subprocess_pack
        self.root = Path(session) / "chapters"
        self.root.mkdir(parents=True, exist_ok=True)
        self._number = max((int(d.name) for d in self.root.iterdir() if d.name.isdecimal()), default=0)
        if counters is None and self._number:
            last = self.root / f"{self._number:06d}"
            if (last / SEAL).is_file():
                counters = SessionCounters(**metadata(last)["counters"])
        self.turns = TurnRing(capacity, counters=counters)
        self.counters = self.turns.counters
        self.interval_s, self.max_bytes, self.clock = interval_s, max_bytes, clock
        self._lock = threading.Lock()
        self._work = threading.Condition(self._lock)
        self._pending: deque[Path] = deque()
        self._packer: threading.Thread | None = None
        self._stopping = False
        self._pack_error: Exception | None = None
        self._closed = False
        self._files: dict[str, Any] = {}
        self._bytes = dict.fromkeys(STREAMS, 0)
        self.current: Path | None = None

    def _open(self, now: float):
        self._number += 1
        folder = self.root / f"{self._number:06d}"
        folder.mkdir()
        self._start = now
        self._started_at = time.time()
        self._counts = dict.fromkeys(STREAMS, 0)
        self._bytes = dict.fromkeys(STREAMS, 0)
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
                if self.current:
                    over_bytes = self._bytes["turns"] >= self.max_bytes or (
                        stream == "turns"
                        and self._counts["turns"] > 0
                        and self._bytes["turns"] + len(data) > self.max_bytes
                    )
                    if now - self._start >= self.interval_s or over_bytes:
                        self._seal(now)
                if not self.current:
                    self._open(now)
                if self._files[stream].write(data) != len(data):
                    raise OSError("short chapter write")
                self._hashes[stream].update(data)
                self._counts[stream] += 1
                self._bytes[stream] += len(data)
                if turn is not None:
                    self._first = turn if self._first is None else min(self._first, turn)
                    self._last = turn if self._last is None else max(self._last, turn)
                    self.turns.append(row)
                    if self._counts["turns"] == 1:
                        self._link_tail()
            except BaseException:
                self._closed = True
                self._close_files()
                raise

    def _link_tail(self):
        """Expose the current turn shard to packing.end_of and the live equipment viewer.

        A hard link changes only once per chapter and duplicates no bytes. The
        journal itself remains authoritative on filesystems without hard links.
        """
        tail = self.root.parent / "turns.tail.jsonl"
        tmp = self.root.parent / "turns.tail.tmp"
        with contextlib.suppress(OSError):
            tmp.unlink(missing_ok=True)
            tmp.hardlink_to(self.current / "turns.jsonl")
            tmp.replace(tail)

    def _detach_tail(self):
        # Never truncate a stale temporary hard link. Drop the final alias
        # only after the packer has finished with the sealed files.
        tail = self.root.parent / "turns.tail.jsonl"
        tmp = self.root.parent / "turns.tail.tmp"
        tmp.unlink(missing_ok=True)
        with tmp.open("xb") as fp:
            for row in self.turns[-128:]:
                fp.write(journal.dumps_line(row))
            fp.flush()
            os.fsync(fp.fileno())
        _retry_busy(tmp.replace, tail)

    def _close_files(self):
        for f in self._files.values():
            f.close()
        self._files.clear()

    def _seal(self, now, *, defer=False):
        folder = self.current
        if folder is None:
            return None
        try:
            streams = {}
            for name, f in self._files.items():
                f.flush()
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
            if defer:
                self.current = None
                return folder
            self._pending.append(folder)
            if self._packer is None:
                self._stopping = False
                worker = threading.Thread(target=self._run_packer, name="chapter-packer", daemon=True)
                worker.start()
                self._packer = worker
            self._work.notify()
        except BaseException:
            self._closed = True
            self._close_files()
            raise
        self.current = None
        return folder

    def _run_packer(self):
        while True:
            with self._work:
                self._work.wait_for(lambda: self._pending or self._stopping)
                if not self._pending:
                    self._packer = None
                    return
                folder = self._pending.popleft()
            try:
                if self._subprocess_pack:
                    from vibqa.play.packing import start_worker

                    worker = start_worker("--chapter", folder)
                    if worker.wait():
                        raise OSError(f"Chapter worker failed for {folder}")
                else:
                    _pack_chapter(folder)
            except Exception as exc:
                # A failed compression leaves the raw seal readable. Finish
                # the rest of the queue and report the first failure at drain.
                with self._lock:
                    if self._pack_error is None:
                        self._pack_error = exc

    def _drain(self):
        with self._work:
            worker = self._packer
            if worker is None:
                return
            self._stopping = True
            self._work.notify()
        worker.join()
        with self._lock:
            # An explicit wait permits a concurrent append to open a new
            # chapter. Never replace that chapter's live hardlink.
            if self.current is None and self._packer is None and self.turns:
                self._detach_tail()
            if self._pack_error is not None:
                error, self._pack_error = self._pack_error, None
                raise error

    def seal(self, *, wait: bool = True) -> Path | None:
        """Explicit seals wait by default. Timed rotations always enqueue and continue."""
        try:
            with self._lock:
                return self._seal(self.clock()) if not self._closed else None
        finally:
            if wait:
                self._drain()

    def close(self, *, defer_pack=False):
        try:
            with self._lock:
                if not self._closed:
                    self._closed = True
                    self._seal(self.clock(), defer=defer_pack)
                    if defer_pack and self._packer is None and self.turns:
                        self._detach_tail()
        finally:
            self._drain()

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.close()


def _retry_busy(operation, *args):
    """Windows readers can briefly deny rename/delete while sampling live files."""
    for delay in (0.01, 0.05, 0.2, 0.5):
        try:
            return operation(*args)
        except PermissionError:
            time.sleep(delay)
    return operation(*args)


def publish_snapshot(path: Path, data: bytes, *, retry: bool = False) -> bool:
    """Atomically publish a live JSON snapshot, skipping on Windows reader lock unless `retry`."""
    dst = Path(path)
    tmp = dst.with_name(f".{dst.name}.{os.getpid()}.tmp")
    try:
        try:
            tmp.write_bytes(data)
        except FileNotFoundError:
            dst.parent.mkdir(parents=True, exist_ok=True)
            tmp.write_bytes(data)
        if retry:
            _retry_busy(os.replace, tmp, dst)
        else:
            try:
                os.replace(tmp, dst)
            except PermissionError:
                return False
    except OSError:
        return False
    finally:
        with contextlib.suppress(OSError):
            tmp.unlink(missing_ok=True)
    return True


def _verify(fp, path, receipt, *, copy=None):
    sha = hashlib.sha256()
    size = 0
    try:
        while block := fp.read(1024 * 1024):
            size += len(block)
            if size > receipt["bytes"]:
                break
            sha.update(block)
            if copy is not None:
                copy.write(block)
    except (EOFError, lzma.LZMAError) as exc:
        raise ValueError(f"Chapter checksum mismatch for {path}") from exc
    if size != receipt["bytes"] or sha.hexdigest() != receipt["sha256"]:
        raise ValueError(f"Chapter checksum mismatch for {path}")


def _pack(path: Path, receipt: dict):
    packed = journal.packed(path)
    tmp = packed.with_suffix(".xz.part")
    try:
        with path.open("rb") as source, tmp.open("xb") as raw:
            with lzma.open(raw, "wb", preset=1) as dest:
                shutil.copyfileobj(source, dest, length=1024 * 1024)
            raw.flush()
            os.fsync(raw.fileno())
        with lzma.open(tmp, "rb") as check:
            _verify(check, tmp, receipt)
        receipt["packed_bytes"] = tmp.stat().st_size
        tmp.rename(packed)
    finally:
        tmp.unlink(missing_ok=True)


def _pack_chapter(folder: Path):
    info = metadata(folder)
    # The writer already flushed and closed its handles. Forcing hundreds
    # of MB of dirty pages to disk can itself stall the live loop on NTFS.
    # Sync all originals before packing or retiring any of them. Windows
    # requires a writable handle for FlushFileBuffers.
    for name, receipt in info["streams"].items():
        if receipt["bytes"] and "packed_bytes" not in receipt:
            with (folder / f"{name}.jsonl").open("r+b") as raw:
                os.fsync(raw.fileno())
    packed = []
    tmp = folder / "seal.tmp"
    try:
        for name in ("turns", "status"):
            receipt = info["streams"][name]
            if receipt["bytes"] and "packed_bytes" not in receipt:
                path = folder / f"{name}.jsonl"
                _pack(path, receipt)
                if "packed_bytes" in receipt:
                    packed.append(path)
        if not packed:
            return
        info["sha256"] = _seal_digest(info)
        journal.write_once(tmp, info)
        _retry_busy(tmp.replace, folder / SEAL)
    except Exception:
        # Until the seal swap the originals are authoritative.
        tmp.unlink(missing_ok=True)
        for path in packed:
            journal.packed(path).unlink(missing_ok=True)
        raise
    for path in packed:
        _retry_busy(path.unlink)


def _open_shared(path: Path):
    """Allow a sealed file to be retired while a Windows reader holds its handle."""
    if os.name != "nt":
        return path.open("rb")
    import _winapi
    import msvcrt

    # Python's default Windows open omits FILE_SHARE_DELETE.
    share = 1 | 2 | 4  # FILE_SHARE_READ | FILE_SHARE_WRITE | FILE_SHARE_DELETE
    handle = _winapi.CreateFile(str(path), _winapi.GENERIC_READ, share, 0, _winapi.OPEN_EXISTING, 0, 0)
    try:
        fd = msvcrt.open_osfhandle(handle, os.O_RDONLY | os.O_BINARY)
    except BaseException:
        _winapi.CloseHandle(handle)
        raise
    return os.fdopen(fd, "rb")


def mend(session: Path) -> Path | None:
    """Seal the chapter that a session was writing when its process was ended. Without a seal nobody can go on
    from its saves. A line that was not written to its end is cut off."""
    root = Path(session) / "chapters"
    folders = sorted((d for d in root.iterdir() if d.name.isdecimal()), key=lambda d: int(d.name)
                     ) if root.is_dir() else []
    if not folders or (folders[-1] / SEAL).exists():
        return None
    folder, streams, turns = folders[-1], {}, []
    counters = SessionCounters(**metadata(folders[-2])["counters"]) if folders[1:] else SessionCounters()
    for name in STREAMS:
        path, digest, rows, size = folder / f"{name}.jsonl", hashlib.sha256(), 0, 0
        with path.open("ab+") as fp:
            fp.seek(0)
            for line in fp:
                if not line.endswith(b"\n"):
                    fp.truncate(size)
                    break
                digest.update(line)
                rows, size = rows + 1, size + len(line)
                if name == "turns":
                    counters.observe(row := json.loads(line))
                    turns.append(row["turn"])
        streams[name] = dict(rows=rows, bytes=size, sha256=digest.hexdigest())
    began = folder.stat().st_ctime
    meta = dict(schema=SCHEMA, chapter=folder.name, started_at=began,
                duration_s=max(0.0, max((folder / f"{s}.jsonl").stat().st_mtime for s in STREAMS) - began),
                streams=streams, first_turn=min(turns, default=None), last_turn=max(turns, default=None),
                counters=asdict(counters))
    meta["sha256"] = _seal_digest(meta)
    tmp = folder / "seal.tmp"
    tmp.unlink(missing_ok=True)
    journal.write_once(tmp, meta)
    tmp.rename(folder / SEAL)
    return folder


def _seal_digest(info: dict) -> str:
    data = json.dumps(info, sort_keys=True, separators=(",", ":")).encode()
    return hashlib.sha256(data).hexdigest()


def metadata(folder: Path) -> dict:
    with _open_shared(folder / SEAL) as fp:
        info = json.load(fp)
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
    with verified_stream(folder, stream, info) as fp:
        yield from _read_rows(fp, folder / f"{stream}.jsonl", info["streams"][stream], at)


@contextlib.contextmanager
def verified_stream(folder, stream, info, *, reverse=False):
    path = folder / f"{stream}.jsonl"
    receipt = info["streams"][stream]
    with contextlib.ExitStack() as stack:
        if "packed_bytes" not in receipt:
            try:
                source = stack.enter_context(_open_shared(path))
            except (FileNotFoundError, PermissionError):
                # The reader may have captured the raw seal before the swap.
                # Follow a new seal only if it describes the very same bytes.
                latest = metadata(folder)["streams"][stream]
                if "packed_bytes" not in latest:
                    raise
                if any(receipt[k] != latest[k] for k in ("sha256", "bytes", "rows")):
                    raise ValueError(f"Chapter checksum mismatch for {path}") from None
                receipt = latest
        packed = "packed_bytes" in receipt
        if packed:
            path = journal.packed(path)
            if path.stat().st_size != receipt["packed_bytes"]:
                raise ValueError(f"Chapter checksum mismatch for {path}")
            source = stack.enter_context(lzma.open(path, "rb"))
        # LZMA backwards seeks decode from byte zero. Only reverse scans
        # need seekable scratch, released as soon as this shard is consumed.
        copy = stack.enter_context(tempfile.TemporaryFile()) if packed and reverse else None
        _verify(source, path, receipt, copy=copy)
        fp = copy if copy is not None else source
        fp.seek(0)
        yield fp


def _read_rows(fp, path, receipt, at):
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


class TurnHistory:
    """Re-iterable input for the closing judge and outcome, including the still-open tail.

    Turn records are committed after their substeps. Keep the live window in execution
    order, and stream earlier records from disk. Only the writer may use its open tail.
    """

    def __init__(self, writer: ChapterWriter, recent: TurnRing, max_deferred: int):
        self.max_deferred = max_deferred
        self.writer = writer
        self.recent = recent

    def _ordered(self, rows, direction):
        # One decision can be committed after up to max_deferred dialogue rows,
        # even in a different chapter. Sort only that bounded window.
        pending = []
        for row in rows:
            heapq.heappush(pending, (direction * row["turn"], row))
            if len(pending) > self.max_deferred:
                yield heapq.heappop(pending)[1]
        while pending:
            yield heapq.heappop(pending)[1]

    def __iter__(self):
        yield from self._ordered(self._older(), 1)
        yield from self.recent

    def _live_stream(self, folder):
        if folder == self.writer.current:
            try:
                return _open_shared(folder / "turns.jsonl")
            except (FileNotFoundError, PermissionError):
                if not (folder / SEAL).is_file():
                    raise
        return None

    def _older(self):
        first = self.recent[0]["turn"]
        for n in range(1, self.writer._number + 1):
            folder = self.writer.root / f"{n:06d}"
            if source := self._live_stream(folder):
                with source as stream:
                    for line in stream:
                        row = json.loads(line)
                        if row["turn"] < first:
                            yield row
            elif (folder / SEAL).is_file():
                for row in read_chapter(folder):
                    if row["turn"] < first:
                        yield row

    def __getitem__(self, index):
        # The data-driven judge checks whether the opening observation already met the goal.
        if index == 0:
            return next(iter(self))
        raise IndexError(index)

    def __reversed__(self):
        # Judges request the final physical observation, normally in the very last record.
        yield from reversed(self.recent)
        yield from self._ordered(self._backwards(), -1)

    def _backwards(self):
        first = self.recent[0]["turn"]
        for n in range(self.writer._number, 0, -1):
            folder = self.writer.root / f"{n:06d}"
            source = self._live_stream(folder)
            if source is None:
                if not (folder / SEAL).is_file():
                    continue
                source = verified_stream(folder, "turns", metadata(folder), reverse=True)
            with source as stream:
                for line in reverse_lines(stream):
                    row = json.loads(line)
                    if row["turn"] < first:
                        yield row


def reverse_lines(stream):
    """Newest first without reading an entire live hardlink into memory."""
    pos = stream.seek(0, os.SEEK_END)
    tail = b""
    while pos:
        size = min(65536, pos)
        pos -= size
        stream.seek(pos)
        tail, *lines = (stream.read(size) + tail).split(b"\n")
        if not pos:
            lines.insert(0, tail)
        for line in reversed(lines):
            if line:
                yield line
