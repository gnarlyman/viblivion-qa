"""Every crash of the game with where it happened and where its dump is (H-517): `vibqa crashes`.

Two records are read: the runs in the database and the results of the play sessions. A dump is looked for
where the record says, then in the crash folder beside the record (`where.txt` or the file itself). Then come
the dumps that no record names: a game started by hand, or from another artifacts root with a database of its
own. The issue comes from the pages under `docs/issues`: the one that names this offset in the game's file.
"""

from __future__ import annotations

import datetime as dt
import json
import re
import sqlite3
from collections import Counter
from pathlib import Path
from typing import Any

from vibqa.config import AppConfig
from vibqa.crash_dumps import crash_place, is_crash_exit_code, local_dump_folder, pe_image_timestamp

KEPT, ROTATES, GONE, NONE = "kept", "rotates", "gone", "none"
EXE = "Oblivion64.exe+"


def _dump(named: str | None, home: Path) -> tuple[Path | None, str]:
    """(the dump's file, how safe it is)"""
    places = [Path(named)] if named else []
    try:
        noted = (home / "where.txt").read_text(encoding="utf-8")
        places += [Path(line) for line in noted.splitlines() if line]
    except OSError:
        pass
    places += sorted(home.glob("*.dmp"))
    for path in places:
        if path.is_file():
            return path, KEPT if path.parent == home or "kept" in path.parts else ROTATES
    return (places[0], GONE) if places else (None, NONE)


def _row(who: str, when: float, what: str, build: Any, code: int, end: dict[str, Any], home: Path,
         phase: str) -> dict[str, Any]:
    path, state = _dump(end.get("crash_dump"), home)
    place = crash_place(path) if path and state in (KEPT, ROTATES) else {}
    return {"who": who, "when": when, "what": what, "build": build, "code": f"0x{code & 0xFFFFFFFF:08X}",
            "phase": phase, "at": place.get("at") or end.get("crash_at") or "", "dump": str(path or ""),
            "state": state}


def _ask(cfg: AppConfig, query: str) -> list[tuple[Any, ...]]:
    if not cfg.db_path.is_file():
        return []
    db = sqlite3.connect(f"{cfg.db_path.resolve().as_uri()}?mode=ro", uri=True)
    try:
        return db.execute(query).fetchall()
    finally:
        db.close()


def of_runs(cfg: AppConfig) -> list[dict[str, Any]]:
    out = []
    for run, scenario, build, code, summary, started in _ask(
            cfg, "SELECT id, scenario_name, build_id, exit_code, summary_json, started_at FROM runs"
                 " WHERE engine_kind = 'viblivion' AND exit_code IS NOT NULL"):
        if not is_crash_exit_code(code):
            continue
        when = dt.datetime.fromisoformat(started) if started else dt.datetime.fromtimestamp(0, dt.UTC)
        when = when if when.tzinfo else when.replace(tzinfo=dt.UTC)
        home = cfg.artifacts_dir / f"vib_run_{run}" / "crash"
        out.append(_row(f"V#{run}", when.timestamp(), scenario or "", build, code,
                        json.loads(summary or "{}"), home, ""))
    return out


def of_sessions(cfg: AppConfig) -> list[dict[str, Any]]:
    out, root = [], cfg.artifacts_root / "ai_sessions"
    builds = {Path(exe): build for build, exe in _ask(cfg, "SELECT id, exe_path FROM builds ORDER BY id")}
    for path in root.glob("*/result.json"):
        try:
            result, when = json.loads(path.read_text(encoding="utf-8")), path.stat().st_mtime
        except (OSError, ValueError):
            continue
        phase = "in play" if result.get("stop_reason") == "game_exited" else "on quit"
        exe = Path(((result.get("run") or {}).get("symbols") or {}).get("exe_path") or "")
        for end in (result.get("game") or {}).values():
            if isinstance(end, dict) and is_crash_exit_code(end.get("exit_code")):
                out.append(_row(path.parent.name, when, "AI play", builds.get(exe),
                                end["exit_code"], end, path.parent / "crash", phase))
    return out


def of_nobody(
    folder: Path | None,
    rows: list[dict[str, Any]],
    *,
    stamp_to_build: dict[int, int] | None = None,
    sessions_root: Path | None = None,
) -> list[dict[str, Any]]:
    """The dumps no run or session of ours names (including preserved dumps under `<dumps>/kept/`)."""
    named = {Path(row["dump"]).name for row in rows if row["dump"]}
    candidates: list[tuple[Path, str]] = []
    if folder:
        candidates.extend((p, ROTATES) for p in sorted(folder.glob("*.dmp")))
        kept = folder / "kept"
        if kept.is_dir():
            candidates.extend((p, KEPT) for p in sorted(kept.glob("*/*.dmp")))
    out: list[dict[str, Any]] = []
    for path, state in candidates:
        if path.name in named:
            continue
        place = crash_place(path)
        home = Path(place.get("exe") or "?").parent
        stamp = int(place.get("image") or 0)
        build_id = (stamp_to_build or {}).get(stamp) if stamp else None
        if build_id is None and sessions_root and home.name.startswith("ai_"):
            manifest = sessions_root / home.name.removeprefix("ai_") / "manifest.json"
            if manifest.is_file():
                try:
                    data = json.loads(manifest.read_text(encoding="utf-8", errors="replace"))
                    bid = (data.get("build") or {}).get("id")
                    if isinstance(bid, int):
                        build_id = bid
                except (OSError, ValueError):
                    pass
        who = path.parent.name if state == KEPT else (home.name or "?")
        out.append({
            "who": who,
            "when": path.stat().st_mtime,
            "what": f"started from {home}",
            "build": build_id,
            "code": place.get("code") or "cut off",
            "phase": "",
            "at": place.get("at") or "",
            "dump": str(path),
            "state": state,
            "ours": False,
        })
    return out


def issues(docs: Path) -> dict[str, str]:
    """{module+offset, or the path of a dump (casefolded): the issue whose page names it}."""
    out: dict[str, str] = {}
    for page in sorted((docs / "issues").glob("G-*/README.md")):
        try:
            text = page.read_text(encoding="utf-8")
        except OSError:
            continue
        for mod, offset in re.findall(r"\b([A-Za-z0-9_.-]+\.(?:exe|dll))\+0x([0-9a-fA-F]{3,})\b", text):
            out.setdefault(f"{mod.casefold()}+0x{offset.casefold()}", page.parent.name)
        for offset in re.findall(r"\+0x([0-9a-fA-F]{4,})\b", text):
            out.setdefault(f"{EXE.casefold()}0x{offset.casefold()}", page.parent.name)
        for dump in re.findall(r"\b[A-Za-z]:\\[^`|\n]+?\.dmp\b", text):
            out.setdefault(dump.casefold(), page.parent.name)
    return out


def _issue(row: dict[str, Any], known: dict[str, str]) -> str:
    """By its dump, or else by its place in the game. A place in a file of Windows says only how it ended:
    every broken heap ends at the same one, and G-226 passed for G-208."""
    at = str(row["at"]).casefold()
    here = known.get(at, "") if at.startswith(EXE.casefold()) else ""
    return known.get(str(row["dump"]).casefold()) or here


def listing(cfg: AppConfig, docs: Path, dumps: Path | None = None) -> list[dict[str, Any]]:
    """All crashes, the newest first. `dumps`: where Windows writes them."""
    known = issues(docs)
    stamp_to_build: dict[int, int] = {}
    for build_id, exe in _ask(cfg, "SELECT id, exe_path FROM builds ORDER BY id"):
        if exe:
            stamp = pe_image_timestamp(Path(exe))
            if stamp > 0:
                stamp_to_build[stamp] = int(build_id)
    rows = [*of_runs(cfg), *of_sessions(cfg)]
    rows += of_nobody(
        dumps or local_dump_folder(EXE.rstrip("+")),
        rows,
        stamp_to_build=stamp_to_build,
        sessions_root=cfg.artifacts_root / "ai_sessions",
    )
    return [
        {**row, "issue": _issue(row, known)}
        for row in sorted(rows, key=lambda r: -r["when"])
    ]


def report(rows: list[dict[str, Any]], limit: int) -> str:
    lines = [f"{'when':<17}{'where':<20}{'build':<7}{'crashed at':<28}{'issue':<7}{'':<9}dump"]
    for row in rows[:limit]:
        when = dt.datetime.fromtimestamp(row["when"]).strftime("%Y-%m-%d %H:%M")
        lines.append(f"{when:<17}{row['who']:<20}{row['build'] or '':<7}{row['at'] or row['code']:<28}"
                     f"{row['issue']:<7}{row['phase']:<9}"
                     + (row["dump"] if row["state"] == KEPT else f"[{row['state']}] {row['dump']}".rstrip())
                     + ("" if row.get("ours", True) else f" ({row['what']})"))
    states = Counter(row["state"] for row in rows)
    lines.append(f"{len(rows)} crashes, {min(limit, len(rows))} shown. Dumps: " + ", ".join(
        f"{states[s]} {s}" for s in (KEPT, ROTATES, GONE, NONE)))
    again = Counter((row["at"], row["build"], row["issue"]) for row in rows if row["at"])
    if again:
        lines.append("Most often: " + "; ".join(
            f"{n}x {at}" + (f" on build {build}" if build else "") + (f" ({issue})" if issue else "")
            for (at, build, issue), n in again.most_common(5)))
    return "\n".join(lines)
