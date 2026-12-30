"""Incremental session indexes. All disk work runs outside the request thread."""

from __future__ import annotations

import json
import logging
import os
import tempfile
import threading
import time
from pathlib import Path

from vibqa.play import store
from vibqa.web.ai import _local_file, _sig, _status_path
from vibqa.web.ai_lifetime import Row, _dict

log = logging.getLogger(__name__)


def _read(path: Path | None) -> Row:
    try:
        return _dict(json.loads(path.read_bytes())) if path else {}
    except (OSError, ValueError):
        return {}


def _signature(root: Path, sid: str, career: bool) -> list[int]:
    paths = [_local_file(root, sid, name) for name in ("manifest.json", "result.json")]
    paths.insert(1, _status_path(root / sid))
    if not paths[0]:
        return []
    name, _, index = sid.rpartition("_")
    if career and name not in (".", "..") and index.isdigit():
        paths.extend(_local_file(root, folder, name, "career.jsonl") for folder in ("_careers", "_lives"))
    return [n for path in paths for n in (_sig(path) if path else (0, 0))]


def _scan(root: Path, cache: Row, progress, extract, *, career=False) -> list[Row]:
    rows = {}
    saves = cache.setdefault("saves", {})
    old = cache.get("rows", {})
    ids = sorted(
        d.name for d in root.iterdir() if not d.name.startswith("_") and store.SESSION_ID_RE.fullmatch(d.name)
    )
    for i, sid in enumerate(ids):
        if i % 20 == 0:
            progress(i, len(ids))
        key = _signature(root, sid, career)
        if not key:
            continue
        entry = old.get(sid, {})
        if entry.get("key") != key:
            try:
                entry = dict(key=key, data=extract(root, sid, saves))
            except (OSError, ValueError, TypeError, KeyError, IndexError, AttributeError, OverflowError):
                log.warning("Cannot index AI session %s", sid, exc_info=True)
                continue
        rows[sid] = entry
    cache["rows"] = rows
    return [e["data"] for e in rows.values() if e["data"]]


def _write_atomic(path: Path, payload: object) -> None:
    path.parent.mkdir(exist_ok=True, parents=True)
    raw = json.dumps(payload, separators=(",", ":"), allow_nan=False).encode()
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as temp:
        temp_name = temp.name
        temp.write(raw)
    try:
        os.replace(temp_name, path)
    except BaseException:
        Path(temp_name).unlink(missing_ok=True)
        raise


class Report:
    """Refresh on demand, serving the previous snapshot while the next one is prepared."""

    def __init__(self, root: Path, name: str, collect):
        self.root = root
        self.path = root.parent / "db" / f"web-{name}-v1.json"
        self.snapshot_path = root.parent / "db" / f"web-{name}-snapshot-v1.json"
        self.collect = collect
        self.lock = threading.Lock()
        self.next = 0.0
        self.info = {}
        self.data = None
        self._loaded_disk = False

    def _load_snapshot_locked(self) -> None:
        if self._loaded_disk or self.data is not None:
            return
        self._loaded_disk = True
        snap = _read(self.snapshot_path)
        if "data" in snap and snap["data"] is not None:
            self.data = snap["data"]
            if isinstance(snap.get("updated"), int):
                self.info = dict(updated=snap["updated"])

    def warm(self) -> None:
        if self.snapshot_path.is_file() or self.path.is_file():
            self.snapshot()

    def snapshot(self):
        with self.lock:
            self._load_snapshot_locked()
            if time.monotonic() >= self.next:
                self.next = float("inf")
                prev_updated = self.info.get("updated")
                self.info = dict(
                    refreshing=True,
                    **({"updated": prev_updated} if isinstance(prev_updated, int) else {}),
                )
                threading.Thread(target=self._refresh, name=self.path.stem, daemon=True).start()
            return self.data, dict(self.info)

    def _progress(self, done, total):
        with self.lock:
            self.info.update(done=done, total=total)

    def _refresh(self):
        try:
            cache = _read(self.path)
            data = self.collect(self.root, cache, self._progress)
            updated = int(time.time())
            with self.lock:
                self._loaded_disk = True
                self.data = data
                self.info = dict(updated=updated)
            _write_atomic(self.path, cache)
            _write_atomic(self.snapshot_path, dict(updated=updated, data=data))
        except Exception:
            log.exception("Error refreshing %s", self.path.name)
            with self.lock:
                self.info = dict(error=True)
        finally:
            with self.lock:
                self.next = time.monotonic() + 90
