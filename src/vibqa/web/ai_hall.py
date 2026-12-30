"""All-time AI play. Count attempts once and only count saved progress since the load."""

from __future__ import annotations

import hashlib
import math
import mmap
import re
import struct
from collections import Counter
from functools import lru_cache
from pathlib import Path
from typing import Any

from vibqa.compare.ess_diff import parse_ess
from vibqa.play import quest_log, records
from vibqa.web.ai import _checkpoint, _current_status, _local_file, _sig
from vibqa.web.ai_lifetime import Row, _attempt, _cut, _dict, _list, _num, _parent
from vibqa.web.ai_reports import _read, _scan

# Quest forms with the completed flag in Oblivion.esm. Knights.esp's index varies by save.
MAIN = 0x2A38F  # Light the Dragonfires
KNIGHTS = 0x2D37  # Umaril the Unfeathered
QUESTS = {
    MAIN: "Main quest",
    0x15641: "Shivering Isles · The End of Order",
    KNIGHTS: "Knights of the Nine",
    0x356CA: "Fighters Guild · The Hist",
    0xC03C: "Mages Guild · Confront the King",
    0x36338: "Thieves Guild · The Ultimate Heist",
    0x30062: "Dark Brotherhood · Honor Thy Mother",
    0x1E723: "Tutorial",
    0x1E724: "Deliver the Amulet",
    0x224D8: "Breaking the Siege of Kvatch",
    0x1E72C: "Bruma Gate",
    0x1E72D: "Allies for Bruma",
    0x1E72F: "Defense of Bruma",
    0xC20B: "Paradise",
}


def _saved(path: Path, digest: str) -> Row:
    """Only trust the pinned archive. Keep plugin-local flags separate from base-game IDs."""
    with path.open("rb") as stream:
        if hashlib.file_digest(stream, "sha256").hexdigest() != digest:
            return {}
    save = parse_ess(path)
    if not save.parse_complete or not save.plugins or save.plugins[0].casefold() != "oblivion.esm":
        return {}
    plugins = [p.casefold() for p in save.plugins]
    knight = (plugins.index("knights.esp") << 24 | KNIGHTS) if "knights.esp" in plugins else None
    done = {
        rec.form_id
        for rec in save.change_records
        if rec.form_type == 59
        and rec.flags & quest_log.CHANGE_QUEST_FLAGS
        and rec.data
        and rec.data[0] & quest_log.COMPLETED
    }
    # Never interpret an unknown plugin's quest as a base-game milestone.
    flags = sorted(f for f in done if 0 < f < 0x01000000 and f != KNIGHTS)
    if knight in done:
        flags.append(KNIGHTS)
    xy = []
    if save.pc_cell_id == 0x3C and all(math.isfinite(n) for n in save.pc_pos[:2]):
        xy = [math.floor(n / 4096) for n in save.pc_pos[:2]]
    return dict(
        stats=records.snapshot(path),
        quests=flags,
        name=save.pc_name,
        level=save.pc_level,
        xy=xy,
        place=save.pc_location,
    )


def _save(root: Path, node: Row, cache: Row) -> Row:
    if not node:
        return {}
    nid = node["node_id"]
    path = _local_file(root, "_nodes", nid, "save.ess")
    if not path:
        return {}
    key = [node["save_sha256"], *_sig(path)]
    if cache.get(nid, {}).get("key") != key:
        try:
            value = _saved(path, key[0])
        except (OSError, ValueError, IndexError, OverflowError, struct.error):
            value = {}
        cache[nid] = dict(key=key, value=value)
    return cache[nid]["value"]


def _text(value: Any) -> str:
    return value.strip()[:150] if isinstance(value, str) else ""


def _cell(value):
    try:
        return int(value, 16) if isinstance(value, str) else None
    except ValueError:
        return None


@lru_cache(maxsize=1)
def _tamriel(master: Path, signature: tuple[int, int]) -> dict[int, tuple[int, int]]:
    """Resolve only cells with explicit coordinates in the base game's Tamriel worldspace."""
    from vibqa.play import esm_names, world

    cells = {}
    try:
        with master.open("rb") as file, mmap.mmap(file.fileno(), 0, access=mmap.ACCESS_READ) as data:
            with memoryview(data) as buf:
                for kind, flags, ref, space, _, offset, size in world._records(buf, 0, len(buf)):
                    if kind == b"CELL" and space == 0x3C:
                        body = esm_names._record_data(buf, offset, size, flags)
                        grid = dict(esm_names._subrecords(body)).get(b"XCLC")
                        if grid and (xy := esm_names.grid_of(grid, flags)):
                            cells[ref] = xy
    except (OSError, ValueError, struct.error):
        return {}
    return cells


# Fight labs use the explicit flag. Other lab runners identify their
# sessions by name or label, including sessions launched with lab=False.
_LAB = re.compile(r"\blabs?\b", re.IGNORECASE)


def _is_lab(sid: str, manifest: Row) -> bool:
    options = _dict(manifest.get("options"))
    return options.get("lab") is True or any(
        _LAB.search(value.replace("_", " "))
        for value in (sid, _text(manifest.get("label")), _text(options.get("label")))
    )


def _row(root: Path, sid: str, cache: Row) -> Row:
    manifest = _read(_local_file(root, sid, "manifest.json"))
    st = _current_status(root / sid) or {}
    result = _read(_local_file(root, sid, "result.json"))
    if not manifest or any(doc.get("session_id", sid) != sid for doc in (manifest, st, result)):
        return {}
    start = manifest.get("from_node")
    parent = _parent(root, start, manifest) if start else {}
    tip = _checkpoint(root / sid, st, result or None, manifest)
    own = tip.get("session_id") == sid
    tip = tip if own else parent
    retry, loss, _ = _attempt(root, sid, manifest)
    dead = (result.get("stop_reason") or st.get("stop_reason") or loss.get("reason")) == "dead"
    ms = _num(result.get("virtual_ms", st.get("t_ms")))
    if not (ms or dead or own):
        return {}
    end = _save(root, tip, cache)
    fresh = not start and not manifest.get("seed_save_sha256")
    before = _save(root, parent, cache)
    stats = end.get("stats", {})
    prior = before.get("stats", {})
    delta = {}
    gained = []
    if own and (fresh or before):
        gained = sorted(set(end.get("quests", [])) - set(before.get("quests", [])))
        delta = {
            k: v - prior.get(k, 0)
            for k, v in stats.items()
            if k not in ("Current Bounty", "Largest Bounty", "Horses Owned", "Houses Owned")
            and (fresh or k in prior)
            and v >= prior.get(k, 0)
        }
    sheet = _dict(tip.get("character_sheet"))
    adv = _dict(tip.get("advancement"))
    out = _dict(result.get("outcome"))
    done = _dict(out.get("done"))
    final = _dict(out.get("ended"))
    foes = Counter(_text(_dict(k).get("name")) or "Unknown" for k in _list(done.get("foes_killed")))
    areas = sorted({_text(a) for a in _list(done.get("areas_visited")) if _text(a)})
    place = (
        loss.get("place") or final.get("place") or st.get("location") or loss.get("cell") or final.get("cell")
    )
    return dict(
        sid=sid,
        lab=_is_lab(sid, manifest),
        start=parent.get("node_id"),
        seed=_text(manifest.get("seed_save_sha256")) if not parent else "",
        tip=tip.get("node_id") if own else None,
        retry=retry if parent else None,
        day=_text(manifest.get("created_at"))[:10],
        at=_text(result.get("finished_at") or manifest.get("created_at")),
        death_cell=_cell(loss.get("cell") or final.get("cell")) if dead else None,
        cells=sorted({cell for n in _list(result.get("nodes")) if (cell := _cell(_dict(n).get("cell_id")))}),
        build=str(_dict(manifest.get("build")).get("id") or ""),
        name=_text(sheet.get("name") or end.get("name")),
        race=_text(sheet.get("race")),
        role=_text(sheet.get("class")),
        alignment=_text(tip.get("alignment") or _dict(manifest.get("options")).get("alignment")),
        ms=ms,
        wall=_num(result.get("wall_s", st.get("wall_s"))),
        gold=_num(st.get("gold")),
        level=_num(end.get("level") or adv.get("level")),
        dead=dead,
        place=_text(place),
        death_level=_num(loss.get("level")),
        nearby=list(_dict(loss.get("foes"))) if dead else [],
        foes=foes,
        areas=areas,
        delta=delta,
        stats=stats,
        quests=end.get("quests"),
        gained=gained,
        mastered=sorted(k for k, v in _dict(adv.get("skills")).items() if (_num(v) or 0) >= 100),
        xy=end.get("xy") if own else None,
        location=_text(end.get("place")),
    )


def _origins(by_id: dict[str, Row]) -> dict[str, str]:
    """Resolve ancestry before filtering, including forks from intermediate checkpoints."""
    origins = {}
    for sid in by_id:
        path = set()
        while sid not in origins:
            if sid in path or sid not in by_id:
                # A cycle or a missing session ends the trace at the last known ID.
                origins[sid] = sid
                break
            path.add(sid)
            row = by_id[sid]
            if not row["start"]:
                # Independent new games can have identical names. Repeated imports
                # of the same external save, however, share a single starting point.
                origins[sid] = "seed:" + row["seed"] if row["seed"] else sid
                break
            sid = row["start"].rpartition("_t")[0]
        for child in path:
            origins[child] = origins[sid]
    return origins


def history(root: Path, cache: Row, progress, master: Path | None = None) -> list[Row]:
    rows = _scan(root, cache, progress, _row, career=True) if root.is_dir() else []
    cells: dict[int, tuple[int, int]] = {}
    if master and master.is_file():
        msig = list(_sig(master))
        tcache = _dict(cache.get("tamriel"))
        if tcache.get("key") == msig and isinstance(tcache.get("cells"), dict):
            try:
                cells = {int(k): (int(v[0]), int(v[1])) for k, v in tcache["cells"].items()}
            except (ValueError, TypeError, IndexError):
                cells = {}
        if not cells:
            cells = _tamriel(master, tuple(msig))
            if cells:
                cache["tamriel"] = {
                    "key": msig,
                    "cells": {str(k): [v[0], v[1]] for k, v in cells.items()},
                }
    # Upgrade old indexes without reparsing the archived saves.
    for p in rows:
        if "lab" not in p or ("seed" not in p and not p["start"]):
            manifest = _read(_local_file(root, p["sid"], "manifest.json"))
            p["lab"] = _is_lab(p["sid"], manifest)
            p["seed"] = _text(manifest.get("seed_save_sha256")) if not p["start"] else ""
    by_id = {p["sid"]: p for p in rows}
    origins = _origins(by_id)
    # Retry old misses once per refresh, including saves now visible in a chapter.
    cuts = cache["cuts"] = {k: v for k, v in cache.get("cuts", {}).items() if v is not None}

    def streak(row: Row, *, same_group: bool = False) -> int | None:
        # Follow the save actually loaded. A death after that save belongs to
        # another attempt unless this was an explicit retry of the death.
        elapsed = row["ms"]
        seen = set()
        while elapsed is not None and (start := row["start"]):
            if start in seen:
                return None
            seen.add(start)
            if by_id.get(row["retry"], {}).get("dead"):
                break
            parent = start.rpartition("_t")[0]
            if parent not in by_id:
                return None
            if same_group and by_id[parent]["lab"] != row["lab"]:
                break
            if start not in cuts:
                val = _cut(root, parent, start).get("time_ms")
                cuts[start] = "" if (val is None and _local_file(root, parent, "result.json")) else val
            hit = cuts[start]
            if not isinstance(hit, (int, float)) or isinstance(hit, bool):
                return None
            elapsed += hit
            row = by_id[parent]
        return elapsed

    return [
        dict(
            p,
            origin=origins[p["sid"]],
            visited=sorted({cells[c] for c in p["cells"] if c in cells}),
            fatal=cells.get(p["death_cell"]),
            streak=streak(p),
            group_streak=streak(p, same_group=True),
        )
        for p in rows
    ]


FACETS = ("name", "race", "role", "alignment", "build")


def _kills(stats: Row) -> int:
    return stats.get("People Killed", 0) + stats.get("Creatures Killed", 0)


def _leader(row: Row, value: Any) -> Row:
    return dict(sid=row["sid"], name=row["name"] or row["sid"], value=value, build=row["build"])


def _rank(rows: list[Row], key, ascending=False) -> list[Row]:
    best = {}
    for row in sorted(rows, key=lambda p: p["day"]):
        value = key(row)
        name = row["name"] or row["sid"]
        if value and (
            name not in best or (value < best[name]["value"] if ascending else value > best[name]["value"])
        ):
            best[name] = _leader(row, value)
    return sorted(best.values(), key=lambda x: x["value"], reverse=not ascending)[:10]


def _shared_main_win(data: list[Row], wins: list[Row], journals: list[Row]) -> bool:
    """Only attribute branches to a win we can trace through the loaded saves."""
    completed = [p for p in journals if MAIN in p["quests"]]
    if len(wins) != 1 or len(completed) < 2:
        return False
    by_id = {p["sid"]: p for p in data}
    origin = wins[0]["sid"]
    for branch in completed:
        seen = set()
        while branch["sid"] != origin:
            start = branch["start"]
            if not start or start in seen or MAIN in branch["gained"]:
                return False
            seen.add(start)
            parent = by_id.get(start.rpartition("_t")[0])
            if not parent or MAIN not in (parent["quests"] or []):
                return False
            branch = parent
    return True


def hall(data: list[Row], filters: Row) -> Row:
    def matches(p):
        return (
            all(not filters.get(k) or p[k] == filters[k] for k in FACETS)
            and (not filters.get("since") or p["day"] >= filters["since"])
            and (not filters.get("until") or bool(p["day"] and p["day"] <= filters["until"]))
        )

    # A lab that loads a career's last save must not hide the career's
    # terminal path when labs are excluded. Other filters still select
    # recording sessions and terminal paths within the chosen population.
    labs = filters.get("labs")
    if labs != "include":
        data = [p for p in data if p["lab"] == (labs == "only")]
    consumed = {p["start"] for p in data if p["tip"]}
    retries = {p["retry"] for p in data if p["tip"]}
    rows = [p for p in data if matches(p)]
    tips = [p for p in rows if p["tip"] and p["tip"] not in consumed and p["sid"] not in retries]
    deaths = [p for p in rows if p["dead"]]
    wins = [p for p in rows if MAIN in p["gained"]]
    journals = [p for p in tips if p["quests"] is not None]
    stats = Counter()
    gains = Counter()
    foes = Counter()
    points = {}
    fatal = {}
    for p in rows:
        stats.update(p["delta"])
        gains.update(p["gained"])
        foes.update(p["foes"])
        visited = {tuple(xy) for xy in p["visited"]}
        if p["xy"]:
            visited.add(tuple(p["xy"]))
        for xy in visited:
            point = points.setdefault(xy, dict(xy=xy, label="Tamriel", n=0, sid=p["sid"]))
            point["n"] += 1
        if p["fatal"]:
            fxy = tuple(p["fatal"])
            point = fatal.setdefault(fxy, dict(xy=fxy, label=p["place"], n=0, sid=p["sid"]))
            point["n"] += 1
    quests = Counter(f for p in journals for f in p["quests"])
    saved = [p for p in tips if p["stats"]]
    records = {
        "Highest level": _rank(rows, lambda p: p["level"]),
        "Most kills": _rank(rows, lambda p: _kills(p["stats"])),
        "Most gold": _rank(rows, lambda p: p["gold"]),
        "Longest survival": _rank(rows, lambda p: p["streak" if labs == "include" else "group_streak"]),
        "Most quests": _rank(rows, lambda p: len(p["quests"] or [])),
        "Most books read": _rank(rows, lambda p: p["stats"].get("Books Read")),
        "Largest bounty": _rank(rows, lambda p: p["stats"].get("Largest Bounty")),
        "Most items stolen": _rank(rows, lambda p: p["stats"].get("Items Stolen")),
        "Earliest main quest (day)": _rank(wins, lambda p: p["stats"].get("Days Passed"), ascending=True),
    }
    for alignment in sorted({p["alignment"] for p in tips if p["alignment"]}):
        records[f"Most quests · {alignment.replace('_', ' ')}"] = _rank(
            [p for p in tips if p["alignment"] == alignment], lambda p: len(p["quests"] or [])
        )
    levels = Counter(p["death_level"] or p["level"] for p in deaths)
    return dict(
        facets={k: sorted({p[k] for p in data if p[k]}) for k in FACETS},
        sessions=len(rows),
        lab_sessions=sum(p["lab"] for p in rows),
        lives=len({p["origin"] for p in tips}),
        branches=len(tips),
        deaths=len(deaths),
        journals=len(journals),
        saved=len(saved),
        checkpoints=sum(bool(p["tip"]) for p in rows),
        measured=sum(bool(p["delta"]) for p in rows),
        play=sum(p["ms"] or 0 for p in rows),
        wall=sum(p["wall"] or 0 for p in rows),
        kills=_kills(stats) if "People Killed" in stats else None,
        stats=stats,
        completed=gains.total(),
        main=quests[MAIN] if journals else None,
        main_shared=_shared_main_win(data, wins, journals),
        wins=[_leader(p, p["day"]) for p in wins],
        milestones=[[title, quests[f] if journals else None, gains[f]] for f, title in QUESTS.items()],
        levels=[[n, sum((p["level"] or 0) >= n for p in tips)] for n in (10, 20, 30, 40, 50)],
        feats=[
            [title, sum(bool(p["stats"].get(k)) for p in saved) if saved else None]
            for k, title in (
                ("Houses Owned", "Own a house"),
                ("Days Jailed", "Serve time in jail"),
                ("Days as a Vampire", "Live as a vampire"),
                ("Oblivion Gates Shut", "Close a gate"),
            )
        ],
        skills=Counter(k for p in tips for k in p["mastered"]).most_common(),
        records=records,
        foes=foes.most_common(),
        points=list(points.values()),
        fatalities=list(fatal.values()),
        dangerous=Counter(p["place"] or "Unknown" for p in deaths).most_common(),
        nearby=Counter(k for p in deaths for k in p["nearby"]).most_common(),
        deathLevels=[[k, levels[k]] for k in sorted(levels, key=lambda k: k or 0)],
        areas=Counter(k for p in rows for k in p["areas"]).most_common(),
        recent=[
            _leader(p, p["place"] or "Unknown")
            for p in sorted(deaths, key=lambda p: p["at"], reverse=True)[:10]
        ],
    )
