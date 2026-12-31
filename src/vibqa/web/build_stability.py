"""Crash evidence from game exits. A verdict or an observation timeout alone is insufficient."""

from __future__ import annotations

import hashlib
import re
import sqlite3
import time
from collections import Counter
from datetime import UTC, datetime
from pathlib import Path

from vibqa import crashes
from vibqa.config import AppConfig
from vibqa.crash_dumps import is_crash_exit_code, is_tool_kill_exit_code, local_dump_folder
from vibqa.play import store
from vibqa.web.ai import _local_file, _sig
from vibqa.web.ai_lifetime import Row, _dict, _num
from vibqa.web.ai_reports import _read, _scan


def _exception(code: int | None) -> bool:
    # -1 is also a generic failure sentinel.
    return type(code) is int and code & 0xFFFFFFFF != 0xFFFFFFFF and is_crash_exit_code(code)


def _attempt(root: Path, sid: str, cache: Row) -> Row:
    manifest = _read(_local_file(root, sid, "manifest.json"))
    build = _dict(manifest.get("build")).get("id")
    result = _read(_local_file(root, sid, "result.json"))
    if (
        not build
        or not result
        or result.get("session_id", sid) != sid
        or manifest.get("session_id", sid) != sid
    ):
        return {}
    game = _dict(result.get("game"))
    reason = result.get("stop_reason")
    crashes = []
    forced = False
    for key, value in game.items():
        if key != "final" and not key.startswith("attempt"):
            continue
        event = _dict(value)
        code = event.get("exit_code")
        forced |= bool(event.get("killed")) or is_tool_kill_exit_code(code)
        if event.get("crash_dump") or (not event.get("killed") and _exception(code)):
            crashes.append(
                dict(
                    code=code,
                    at=str(event.get("crash_at") or "")[:140],
                    dump=bool(event.get("crash_dump")),
                    attempt=key,
                )
            )
    final = _dict(game.get("final"))
    if not (crashes or forced or result.get("virtual_ms") or final.get("exit_code") is not None):
        return {}
    kind = "other"
    if crashes:
        kind = "crash"
    elif reason == "obs_timeout":
        kind = "timeout"
    elif forced or reason == "ended_by_tool":
        kind = "forced"
    elif final.get("parked") is True:
        kind = "kept"  # the character's next session plays on in the same game (AI-880)
    elif final.get("exit_code") == 0 and reason not in ("game_exited", "shim_exit", "error"):
        kind = "clean"
    running = _dict(result.get("running"))
    return dict(
        build=str(build),
        sid=sid,
        kind=kind,
        game=[running["pid"], running.get("born")] if running.get("pid") else None,
        loads=_num(running.get("loads")) or 0,
        crashes=crashes,
        start=manifest.get("created_at"),
        end=result.get("finished_at"),
        reason=reason,
        ms=_num(result.get("virtual_ms")),
    )


def _time(value: str | None) -> float | None:
    try:
        stamp = datetime.fromisoformat(value or "")
        return (stamp if stamp.tzinfo else stamp.replace(tzinfo=UTC)).timestamp()
    except (ValueError, TypeError, OverflowError, OSError):
        return None


def _longest(rows: list[Row]) -> Row | None:
    """The game that was played in for longest without a restart, over all the sessions it carried."""
    games: dict[tuple, list[Row]] = {}
    for row in rows:
        if row.get("game"):
            games.setdefault(tuple(row["game"]), []).append(row)
    best = max(games.values(), key=lambda own: sum(r.get("ms") or 0 for r in own), default=None)
    return best and dict(
        ms=sum(r.get("ms") or 0 for r in best),
        sessions=len(best),
        loads=max(r.get("loads") or 0 for r in best),
        crashed=any(r["kind"] == "crash" for r in best),
        sid=max(best, key=lambda r: _time(r["end"]) or 0)["sid"],
    )


def _summary(rows: list[Row], latest_dump: float | None = None) -> Row:
    counts = Counter(row["kind"] for row in rows)
    crashes = [row for row in rows if row["kind"] == "crash"]
    crashes.sort(key=lambda row: _time(row["end"]) or 0, reverse=True)
    last = _time(crashes[0]["end"]) if crashes else None
    if latest_dump is not None:
        last = max(last or 0, latest_dump)
    # Exclude overlapping games, unconfirmed exits and any undated crash from the clean exposure.
    known = all(_time(row["end"]) is not None for row in crashes)
    clean = [
        row for row in rows
        if row["kind"] in ("clean", "kept") and (last is None or (_time(row["start"]) or 0) >= last)
    ]
    timed = [row["ms"] for row in rows if row.get("ms") is not None]
    return dict(
        total=len(rows),
        counts=counts,
        ms=sum(timed) if timed else None,
        timed=len(timed),
        since=sum(row.get("ms") or 0 for row in clean) if known and timed else None,
        clean_since=len(clean) if known else None,
        exits=sum(len(row["crashes"]) for row in crashes),
        recent=crashes[:10],
    )


def _dump_key(row: Row) -> tuple[str, str, str]:
    # WER can write both Oblivion64.exe.PID.dmp and Oblivion64.exe(1).PID.dmp
    # for the same fault. Preserve the owner directory and PID in the key.
    path = re.sub(r"(?i)(\.exe)\(\d+\)(?=\.\d+\.dmp$)", r"\1", row["dump"])
    return path.casefold(), row["at"].casefold(), row["code"].casefold()


def _unlinked(root: Path, listing: list[Row]) -> list[Row]:
    """Additional build evidence only. Session exits and scenario exits already have their own counts."""
    seen = {_dump_key(row) for row in listing if row.get("ours", True) and row["dump"]}
    out = []
    for row in listing:
        if row.get("ours", True) or not row.get("build") or row.get("state") not in ("kept", "rotates"):
            continue
        key = _dump_key(row)
        if key in seen or row.get("code") == "cut off":
            continue
        seen.add(key)
        owner = row["who"]
        sid = owner.removeprefix("ai_")
        # A sandbox name is only a hint. Require a local manifest for this build
        # and a watchable session before offering a link.
        if not store.SESSION_ID_RE.fullmatch(sid) or sid.startswith(("_", ".")):
            sid = ""
        if sid:
            manifest = _read(_local_file(root, sid, "manifest.json"))
            if _dict(manifest.get("build")).get("id") != row["build"] or not any(
                _local_file(root, sid, f) for f in store.STATUS_FILES
            ):
                sid = ""
        out.append(
            dict(
                build=row["build"],
                sid=sid,
                owner=owner,
                end=datetime.fromtimestamp(row["when"], UTC).isoformat(),
                at=row["at"],
                code=row["code"],
                issue=row.get("issue", ""),
                state=row["state"],
            )
        )
    return out


def _extra_dumps(cfg: AppConfig, root: Path, cache: Row, sessions: list[Row]) -> list[Row]:
    """A full crash listing reads every result and scenario summary. Reuse it between dump changes."""
    folder = local_dump_folder("Oblivion64.exe")
    if not folder:
        return []
    signature = hashlib.blake2s()
    for pattern in ("*.dmp", "kept/*/*.dmp"):
        for path in sorted(folder.glob(pattern)):
            signature.update(repr((str(path), _sig(path))).encode())
    signature.update(repr([(p["sid"], p["end"]) for p in sessions if p["crashes"]]).encode())
    current = signature.hexdigest()
    if current != cache.get("signature") or time.time() - cache.get("scanned", 0) > 900:
        rows = crashes.listing(cfg, cfg.repo_root / "docs", dumps=folder)
        cache.update(signature=current, scanned=time.time(), extra=_unlinked(root, rows))
    return cache["extra"]


def stability(root: Path, cache: Row, progress, cfg: AppConfig | None = None) -> dict[str, list[Row]]:
    sessions = _scan(root, cache, progress, _attempt) if root.is_dir() else []
    extra = _extra_dumps(cfg, root, cache, sessions) if cfg else []
    return {"sessions": sessions, "extra": extra}


def build_report(data: dict[str, list[Row]], db: Path, build: int) -> Row:
    sessions = [row for row in data["sessions"] if row["build"] == str(build)]
    runs = []
    if db.is_file():
        conn = sqlite3.connect(db.as_uri() + "?mode=ro", uri=True, timeout=1)
        try:
            query = """SELECT id, scenario_name, status, exit_code, started_at, finished_at FROM runs
                       WHERE build_id=? AND finished_at IS NOT NULL
                       AND status NOT IN ('cancelled','pending','running')"""
            for rid, name, status, code, start, end in conn.execute(query, (build,)):
                kind = {"timeout": "timeout", "ok": "clean"}.get(status, "other")
                if kind != "timeout" and _exception(code):
                    kind = "crash"
                runs.append(
                    dict(
                        id=rid,
                        reason=name,
                        kind=kind,
                        start=start,
                        end=end,
                        crashes=[dict(code=code)] if kind == "crash" else [],
                    )
                )
        finally:
            conn.close()
    extra = [d for d in data.get("extra", []) if d["build"] == build]
    last_dump = max((_time(d["end"]) or 0 for d in extra), default=None)
    ai = {**_summary(sessions, last_dump), "longest": _longest(sessions)}
    scenarios = _summary(runs, last_dump)
    latest = max(
        (p["end"] for p in [*extra, *ai["recent"], *scenarios["recent"]] if p["end"]),
        key=lambda end: _time(end) or 0,
        default=None,
    )
    return dict(
        build=build,
        ai=ai,
        runs=scenarios,
        extra=extra,
        total_crashes=ai["exits"] + scenarios["exits"] + len(extra),
        latest=latest,
    )
