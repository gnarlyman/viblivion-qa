"""Read-only engine history. A Windows PID alone is never evidence of continuity."""

from __future__ import annotations

import json
import math
import re
import threading
import time
from collections import defaultdict
from datetime import datetime
from functools import lru_cache
from pathlib import Path

from vibqa.play import journal, retention
from vibqa.play.soak.chapters import SEAL, metadata
from vibqa.play.soak.recording import legacy
from vibqa.procinfo import probe_process


def _read(path):
    if retention._ordinary(path):
        try:
            data = json.loads(path.read_bytes())
            if isinstance(data, dict):
                return data
        except (OSError, ValueError):
            pass
    return {}


def _character_name(root, sessions):
    """Prefer the most recent save for this process, even just after a handover."""
    from vibqa.web.ai import _NODE, _autosave_name, _local_file, _saved_header, _sig

    def name_at(nid, owner=None):
        match = _NODE.fullmatch(nid) if isinstance(nid, str) else None
        if not match or (owner and match[1] != owner):
            return None
        path = _local_file(root, "_nodes", nid, "save.ess")
        return _saved_header(path, _sig(path))[2] if path else None

    for sid in reversed(sessions):
        folder = root / sid
        if name := name_at(_read(folder / "status.json").get("checkpoint_id"), sid):
            return name
        # A fresh session may still be playing from the previous session's checkpoint.
        if name := name_at(_read(folder / "manifest.json").get("from_node")):
            return name
        if name := _autosave_name(folder):
            return name
    return None


def _result(path):
    """Large pretty-printed results embed entire save histories after the process summary."""
    if not retention._ordinary(path):
        return {}
    try:
        if path.stat().st_size > 262144:
            with path.open("rb") as stream:
                head = stream.read(262144).decode("utf-8", errors="ignore")
            # Only the session writer's one-space top-level indentation qualifies.
            if '\n "nodes":' in head and '\n "running":' in head:
                decoder = json.JSONDecoder()
                return {
                    m[1]: decoder.raw_decode(head, m.end())[0]
                    for m in re.finditer(r'^ "(running|handover|finished_at)": ', head, re.M)
                }
    except (ValueError, OSError):
        pass
    return _read(path)


def _last(path):
    if retention._ordinary(path):
        row = journal.last_line(path, max_back=4 * 1024 * 1024)
        if isinstance(row, dict):
            return row
    return {}


def _number(value):
    return value if type(value) in (int, float) and math.isfinite(value) else None


def _stamp(value):
    if _number(value) is not None:
        return value
    try:
        return datetime.fromisoformat(value).timestamp()
    except (TypeError, ValueError, OverflowError, OSError):
        return None


def _careers(root):
    sessions = {}
    careers = root / "_careers"
    if not retention._ordinary(careers, True):
        return sessions
    for home in careers.iterdir():
        if not retention._ordinary(home, True):
            continue
        state = _last(home / "career.jsonl") or _read(home / "career.json")
        parked = _read(home / "game.json")
        for entry in state.get("sessions") or []:
            if isinstance(entry, dict):
                sid = entry.get("session") or entry.get("session_id")
                if isinstance(sid, str):
                    sessions[sid] = dict(entry, career=home.name)
        for sid in parked.get("sessions") or []:
            if isinstance(sid, str):
                sessions.setdefault(sid, {"career": home.name})["parked_game"] = parked
    return sessions


def _storage(folder, now):
    count = size = invalid = 0
    duration = 0.0
    directory = folder / "chapters"
    if retention._ordinary(directory, True):
        for chapter in directory.iterdir():
            if not chapter.name.isdecimal() or not retention._ordinary(chapter, True):
                continue
            if not retention._ordinary(chapter / SEAL):
                continue
            try:
                meta = metadata(chapter)
                n = sum(int(s.get("packed_bytes", s["bytes"])) for s in meta["streams"].values())
                seconds = float(meta["duration_s"])
                if not math.isfinite(seconds) or seconds < 0:
                    raise ValueError
            except (OSError, TypeError, ValueError, KeyError, AttributeError):
                invalid += 1
                continue
            count += 1
            size += n
            duration += seconds
    ledger = _last(folder / "quarantine.jsonl") or _read(folder / "quarantine.json")
    cooldowns = []
    for entry in ledger.get("cooldowns") or []:
        if not isinstance(entry, dict):
            continue
        until = _stamp(entry.get("expires_at"))
        if until is not None and until > now:
            cooldowns.append(
                {
                    **{k: entry.get(k) for k in ("verb", "target_id", "quest_stage_hash", "failures")},
                    "expires_at": until,
                }
            )
    return dict(
        chapters=count,
        invalid=invalid,
        bytes=size,
        duration_s=duration,
        cooldowns=cooldowns,
        ledger=bool(ledger),
    )


def _key(row, sid):
    pid = row.get("pid")
    if type(pid) is not int or pid <= 0:
        return None
    return (pid, str(row.get("born") or row.get("since") or sid))


def _summary(key, parts, now):
    parts.sort(key=lambda r: (r["end"], r["sid"]))
    sessions = [r["sid"] for r in parts]
    latest = parts[-1]
    start = min(r["start"] for r in parts)
    pid = key[0]
    alive, born = probe_process(pid)
    live = alive == "alive" and born is not None and str(born) == key[1]
    end = now if live else latest["end"]
    # A handover requires a successor. A reload after a death alone proves no release.
    pairs = list(zip(parts, parts[1:], strict=False))
    releases = sum(bool(a["code"] and b["code"] and a["code"] != b["code"]) for a, b in pairs)
    handovers = sum(
        bool(a["handover"] or (a["code"] and b["code"] and a["code"] != b["code"])) for a, b in pairs
    )
    metrics = {}
    for k in ("working_set_mb", "private_mb", "handles"):
        values = [
            sample[k] for part in parts for sample in part["samples"] if _number(sample.get(k)) is not None
        ]
        if values:
            metrics[k] = dict(
                start=values[0],
                latest=values[-1],
                peak=max(values),
                history=values
                if len(values) <= 60
                else [values[round(i * (len(values) - 1) / 59)] for i in range(60)],
            )
    storage = [p["storage"] for p in parts if p["storage"]]
    size = sum(r["bytes"] for r in storage)
    duration = sum(r["duration_s"] for r in storage)
    totals = {
        k: max((s[k] for p in parts for s in p["samples"] if _number(s.get(k)) is not None), default=None)
        for k in ("loads", "cell_loads")
    }
    return dict(
        id=f"{pid}-{key[1]}",
        pid=pid,
        live=live,
        since=start,
        until=end,
        uptime_s=max(0, end - start),
        sessions=sessions,
        codes=[r["code"] for r in parts],
        career=latest["career"],
        build=latest["build"],
        releases=releases,
        handovers=handovers,
        metrics=metrics,
        samples=sum(p["count"] for p in parts),
        chapters=sum(r["chapters"] for r in storage),
        invalid=sum(r["invalid"] for r in storage),
        bytes=size,
        gb_per_100h=size * 360000 / duration / 1e9 if duration else None,
        cooldowns=(latest["storage"] or {}).get("cooldowns", []),
        ledger=bool(latest["storage"] and latest["storage"]["ledger"]),
        **totals,
    )


@lru_cache(maxsize=2048)
def _metrics(path: Path, mtime_ns: int, size: int) -> tuple[dict, ...]:
    return tuple(legacy(path))


def _samples(path: Path):
    try:
        st = path.stat()
        return _metrics(path, st.st_mtime_ns, st.st_size)
    except OSError:
        return ()


def report(root: Path, *, now=None):
    now = time.time() if now is None else now
    runs = defaultdict(list)
    if not root.is_dir():
        return {"runs": []}
    careers = _careers(root)
    # Read small summaries only. Keep the process scan independent of turn logs, frames and mailbox files.
    for folder in root.iterdir():
        sid = folder.name
        if not retention._session_id(sid) or not retention._ordinary(folder, True):
            continue
        entry = careers.get(sid, {})
        path = folder / "proc_metrics.jsonl"
        if (
            not any(k in entry for k in ("game_since", "pid", "parked_game", "running", "loads_in_game"))
            and not path.exists()
            and not (folder / "chapters").is_dir()
        ):
            continue
        result = _result(folder / "result.json")
        game = result.get("running") or entry.get("running") or entry.get("parked_game") or entry
        if not isinstance(game, dict):
            continue
        game_key = _key(game, sid)
        groups = defaultdict(list)
        if retention._ordinary(path):
            for sample in _samples(path):
                key = _key(sample, sid)
                if key and _stamp(sample.get("at")) is not None:
                    groups[key].append(sample)
        if game_key:
            groups.setdefault(game_key, [])
        if not groups:
            continue
        manifest = _read(folder / "manifest.json") if not entry.get("code") or not game.get("build") else {}
        build = manifest.get("build")
        if isinstance(build, dict):
            build = build.get("id")
        for key, rows in groups.items():
            info = game if key == game_key else {}
            times = [_stamp(s["at"]) for s in rows]
            primary = key == game_key or (not game_key and len(groups) == 1)
            start = _stamp(info.get("since") or entry.get("game_since")) if primary else None
            if start is None:
                start = min(times, default=None)
            if start is None:
                continue
            end = max(times, default=start)
            if info:
                end = max(end, _stamp(result.get("finished_at")) or start)
            count = len(rows)
            if info:
                rows.append(
                    dict(info.get("usage") or {}, loads=info.get("loads"), cell_loads=info.get("cell_loads"))
                )
            parked = entry.get("parked_game")
            if parked and _key(parked, sid) == key:
                rows.append({k: parked.get(k) for k in ("loads", "cell_loads")})
            runs[key].append(
                dict(
                    sid=sid,
                    career=entry.get("career"),
                    code=entry.get("code") or manifest.get("code"),
                    handover=info.get("parked") or result.get("handover") or entry.get("handover"),
                    build=info.get("build") or build,
                    start=start,
                    end=end,
                    samples=rows,
                    count=count,
                    storage=_storage(folder, now) if primary else None,
                )
            )
    data = [_summary(key, parts, now) for key, parts in runs.items()]
    for run in data:
        run["character_name"] = _character_name(root, run["sessions"])
    data.sort(key=lambda r: (r["live"], r["until"], r["pid"]), reverse=True)
    return {"runs": data}


class SoakReport:
    """Share one scan across polling browsers."""

    def __init__(self, root):
        self.root = root
        self.lock = threading.Lock()
        self.expires = 0
        self.data = None

    def snapshot(self):
        with self.lock:
            if self.data is None or time.monotonic() >= self.expires:
                self.data = report(self.root)
                self.expires = time.monotonic() + 30
            return self.data
