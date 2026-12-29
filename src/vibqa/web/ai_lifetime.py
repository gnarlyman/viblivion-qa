"""An AI session's surviving save path and the attempts that led to it.

Never sum whole ancestor sessions. A continued save can be hours earlier than
the last turn, and the attempt that died can have left no save at all.
"""

from __future__ import annotations

import json
import lzma
import math
from collections import Counter
from functools import lru_cache
from pathlib import Path
from typing import Any, NamedTuple

from vibqa.play import journal, store
from vibqa.play.soak.chapters import SEAL, metadata, verified_stream
from vibqa.web.ai import _chapter_files, _checkpoint, _current_status, _local_file, _sig, checkpoint_metadata

Row = dict[str, Any]


def _dict(value: Any) -> Row:
    return value if isinstance(value, dict) else {}


def _list(value: Any) -> list:
    return value if isinstance(value, list) else []


def _num(value: Any) -> int | float | None:
    if type(value) in (int, float) and math.isfinite(value) and value >= 0:
        return value
    return None


def _doc(root: Path, sid: str, name: str) -> Row:
    path = _local_file(root, sid, name)
    return _dict(store.read_json_cached(path)) if path else {}


def _usage(row: Row) -> Row:
    tokens = _dict(row.get("tokens"))
    return {
        "time_ms": _num(row.get("virtual_ms", row.get("t_ms"))),
        "wall_s": _num(row.get("wall_s")),
        "turns": _num(row.get("model_turns", row.get("turn"))),
        "calls": _num(row.get("model_calls")),
        "input": _num(tokens.get("input")),
        "output": _num(tokens.get("output")),
        "cost": _num(row.get("cost_usd")),
    }


@lru_cache(maxsize=2048)
def _at(path: Path, signature: tuple[int, int], checkpoint: str, seal_sig: tuple = ()) -> Row:
    """First status announcing the save, never the last status still using it."""
    needle = checkpoint.encode()
    try:
        if seal_sig:
            source = verified_stream(path.parent, "status", metadata(path.parent))
        else:
            source = lzma.open(path, "rb") if path.suffix == ".xz" else path.open("rb")
        with source as stream:
            for line in stream:
                if needle not in line or not line.endswith(b"\n"):
                    continue
                try:
                    status = _dict(json.loads(line))
                except ValueError:
                    continue
                if status.get("checkpoint_id") == checkpoint:
                    return _usage(status)
    except (OSError, EOFError, lzma.LZMAError, KeyError, TypeError, ValueError):
        pass
    return {}


def _cut(root: Path, sid: str, checkpoint: str) -> Row:
    if not checkpoint or not store.SESSION_ID_RE.fullmatch(sid) or sid in (".", ".."):
        return {}
    for name in ("status.jsonl", "status.jsonl.xz"):
        path = _local_file(root, sid, name)
        if path and (values := _at(path, _sig(path), checkpoint)):
            return values
    for path in _chapter_files(root / sid, "status.jsonl"):
        seal = path.parent / SEAL
        if values := _at(path, _sig(path), checkpoint, _sig(seal) if seal.is_file() else ()):
            return values
    snapshot = _doc(root, sid, "status.json")
    # A last-known checkpoint can outlive its save by hours. A snapshot is
    # exact only at that zero-based record, never just because its ID matches.
    owner, _, turn = checkpoint.rpartition("_t")
    if (owner == sid and turn.isdecimal() and len(turn) <= 12 and snapshot.get("checkpoint_id") == checkpoint
            and snapshot.get("records") == int(turn) + 1):
        return _usage(snapshot)
    return {}


@lru_cache(maxsize=4096)
def _segment(root: Path, tip: str) -> Row:
    """A compact summary of one immutable stretch of the checkpoint tree."""
    node = checkpoint_metadata(root, tip)
    if not node:
        return {}
    sid = node["session_id"]
    cells: set[str] = set()
    count = 0
    broken = False
    level = _dict(node.get("advancement")).get("level")
    while True:
        count += 1
        if cell := node.get("cell_id"):
            cells.add(str(cell))
        parent = node.get("parent")
        if not isinstance(parent, str) or parent.startswith(("new_game:", "seed:")):
            break
        prev = checkpoint_metadata(root, parent)
        if not prev or (prev["session_id"] == sid and prev["turn"] >= node["turn"]):
            broken = True
            break
        if prev["session_id"] != sid:
            break
        node = prev
    return {
        "first_node": node["node_id"],
        "broken": broken,
        "from": parent,
        "saves": count,
        "cells": cells,
        "level": level,
        "first_level": _dict(node.get("advancement")).get("level"),
    }


def _parent(root: Path, start: str, manifest: Row) -> Row:
    node = checkpoint_metadata(root, start)
    if not node or (manifest.get("seed_save_sha256") and manifest["seed_save_sha256"] != node["save_sha256"]):
        return {}
    return node


def _history(
    root: Path, sid: str, st: Row, result: Row, manifest: Row, tip: Row
) -> tuple[list[Row], list[str]]:
    history = []
    seen = set()
    issues = []
    current = sid
    node = tip
    while True:
        if current in seen:
            issues.append("Repeated session in save history.")
            break
        seen.add(current)
        own = node and node["session_id"] == current
        part = _segment(root, node["node_id"]) if own else {}
        start = manifest.get("from_node") or part.get("from")
        if own and (not part or part.get("broken")):
            issues.append(f"Incomplete checkpoint history in {current}.")
        checkpoint = str(st.get("checkpoint_id") or "")
        expects_node = checkpoint and not checkpoint.startswith(("seed:", "new_game:"))
        if current == sid and not node and (expects_node or result.get("nodes")):
            issues.append("The latest checkpoint is unavailable.")
        build = _dict(manifest.get("build")) or _dict(node.get("build"))
        cutoff = node["node_id"] if own else None
        usage = _usage({**st, **result}) if current == sid else _cut(root, current, cutoff)
        if usage.get("time_ms") is None:
            issues.append(f"No timing at the save in {current}.")
        history.append(
            {
                **part,
                "sid": current,
                "from": start,
                "checkpoint": cutoff,
                "usage": usage,
                "build": build.get("id") or build.get("label"),
                "started": manifest.get("created_at"),
            }
        )
        if current != sid:
            last = (_current_status(root / current) or {}).get("checkpoint_id")
            if last and last != cutoff:
                history[-1]["earlier_save"] = True
        if part.get("broken"):
            break
        if own and part and manifest.get("from_node") and start != part["from"]:
            issues.append("The recorded starting save differs from the checkpoint parent.")
            break
        if not start or str(start).startswith(("seed:", "new_game:")):
            if str(start).startswith("seed:") or (not start and manifest.get("seed_save_sha256")):
                issues.append("History begins at an imported save.")
            break
        node = _parent(root, start, manifest)
        if not node:
            issues.append("An earlier save is missing or does not match the recorded starting save.")
            break
        current = node["session_id"]
        manifest = _doc(root, current, "manifest.json")
    history.reverse()
    return history, issues


class _Career(NamedTuple):
    edges: dict[str, tuple[str, str]]
    losses: dict[str, Row]
    fork: Row


@lru_cache(maxsize=64)
def _career(path: Path, signature: tuple[int, int]) -> _Career:
    """Keep the actual retry choice, even when a later run rewound the same career."""
    edges = {}
    losses = {}
    decisions = {}
    fork = {}
    name = path.parent.name
    with path.open("rb") as stream:
        for line in stream:
            if not line.endswith(b"\n"):
                continue
            try:
                state = _dict(json.loads(line))
            except ValueError:
                continue
            fork = _dict(state.get("forked_from")) or fork
            for loss in _list(state.get("losses")):
                lost = _dict(loss).get("session")
                if isinstance(lost, str) and lost.rpartition("_")[0] == name:
                    losses[lost] = loss
            sessions = _list(state.get("sessions"))
            if not sessions:
                continue
            last = _dict(sessions[-1])
            sid = last.get("session")
            if (
                not isinstance(sid, str)
                or not store.SESSION_ID_RE.fullmatch(sid)
                or sid.rpartition("_")[0] != name
            ):
                continue
            if last.get("ended"):
                decisions.setdefault(sid, state.get("node"))
            if len(sessions) > 1:
                prev = _dict(sessions[-2])
                old = prev.get("session")
                # A fork copies the parent's session and loss lists. Only a retry
                # recorded by this same career connects the two attempts.
                if not isinstance(old, str) or not decisions.get(old) or decisions[old] != last.get("from"):
                    continue
                if prev.get("what") in ("retry", "aside"):
                    edges[sid] = (old, decisions[old])
                elif old in edges and edges[old][1] == decisions[old] == prev.get("from"):
                    # A restart before the next save still continues this retry.
                    edges[sid] = edges[old]
    return _Career(edges, losses, fork)


def _attempt(root: Path, sid: str, manifest: Row) -> tuple[str | None, Row, str | None]:
    """Return the previous retry, this attempt’s loss, and its fork origin."""
    name, _, index = sid.rpartition("_")
    if not name or not index.isdigit() or name in (".", ".."):
        return None, {}, None
    start = manifest.get("from_node")
    for folder in ("_careers", "_lives"):
        path = _local_file(root, folder, name, "career.jsonl")
        if not path:
            continue
        try:
            career = _career(path, _sig(path))
        except OSError:
            continue
        loss = career.losses.get(sid, {})
        if folder == "_careers":
            prev, saved = career.edges.get(sid, (None, None))
            fork = career.fork.get("career") if start and career.fork.get("node") == start else None
            return prev if start and saved == start else None, loss, fork
        # rt-play lives omit the sessions array. The launch briefing marks a
        # retry and carries the previous loss. Never inherit a copied sibling.
        context = _dict(_dict(manifest.get("options")).get("career"))
        recent = _list(context.get("losses"))
        old = _dict(recent[-1]).get("session") if recent else None
        if (
            context.get("again")
            and isinstance(old, str)
            and old in career.losses
            and old == f"{name}_{int(index) - 1:0{len(index)}d}"
        ):
            return old, loss, None
        return None, loss, None
    return None, {}, None


def _survival(root: Path, history: list[Row], st: Row, result: Row) -> Row:
    """Follow retry edges only for survival. A fork at a save excludes a later death."""
    sid = history[-1]["sid"]
    ancestors = {row["sid"]: row for row in history}
    attempts = []
    seen = set()
    cut = None
    complete = True
    while sid not in seen:
        seen.add(sid)
        manifest = _doc(root, sid, "manifest.json")
        retry, loss, fork = _attempt(root, sid, manifest)
        if fork and sid in ancestors:
            ancestors[sid]["forked_from"] = fork
        if cut is None:
            end = {**st, **result} if len(seen) == 1 else _doc(root, sid, "result.json")
            elapsed = _usage(end)["time_ms"]
            reason = end.get("stop_reason") or loss.get("reason")
        else:
            end = {}
            elapsed = _cut(root, sid, cut).get("time_ms")
            reason = None
        death = None
        if reason == "dead":
            final = _dict(_dict(end.get("outcome")).get("ended"))
            death = {
                "sid": sid,
                "place": loss.get("place") or final.get("place") or loss.get("cell") or final.get("cell"),
                "level": loss.get("level") or ancestors.get(sid, {}).get("level"),
                "foes": _dict(loss.get("foes")),
                "at": end.get("finished_at"),
            }
        attempts.append((elapsed, death))
        if retry:
            if manifest.get("from_node") and not _parent(root, manifest["from_node"], manifest):
                complete = False
                break
            sid, cut = retry, None
            continue
        start = manifest.get("from_node") or ancestors.get(sid, {}).get("from")
        if not start or str(start).startswith(("seed:", "new_game:")):
            break
        parent = _parent(root, start, manifest)
        if not parent or sid == history[0]["sid"]:
            complete = False
            break
        sid, cut = parent["session_id"], start
    else:
        complete = False

    deaths = []
    streak = longest = 0
    known = complete
    for elapsed, death in reversed(attempts):
        if elapsed is None:
            known = complete = False
        streak += elapsed or 0
        longest = max(streak, longest)
        if death:
            deaths.append({**death, "survived_ms": streak if known else None})
            known = True
            streak = 0
    places = Counter(str(d["place"]) for d in deaths if d["place"])
    return {
        "deaths": deaths,
        "places": places.most_common(5),
        "complete": complete,
        "current_ms": streak if known else None,
        "longest_ms": longest if complete else None,
        "average_ms": round(sum(d["survived_ms"] for d in deaths[1:]) / (len(deaths) - 1))
        if complete and len(deaths) > 1
        else None,
    }


def lifetime(d: Path) -> Row:
    root = d.parent
    st = _current_status(d) or {}
    result = _doc(root, d.name, "result.json")
    manifest = _doc(root, d.name, "manifest.json")
    tip = _checkpoint(d, st, result or None, manifest)
    history, issues = _history(root, d.name, st, result, manifest, tip)
    survival = _survival(root, history, st, result)
    if not survival["complete"]:
        issues.append("Survival history is incomplete. Unknown streaks are omitted.")
    cells = set()
    total = Counter()
    for row in history:
        row.pop("broken", None)
        cells.update(row.pop("cells", ()))
        total.update({k: v for k, v in row["usage"].items() if v is not None})
        start = row.get("from")
        if isinstance(start, str) and checkpoint_metadata(root, start):
            path = _local_file(root, "_nodes", start, "loads.jsonl")
            if path:
                loads = journal.read_lines(path)
                sessions = {v.get("session_id") for v in loads if isinstance(v, dict) and v.get("ok", True)}
                if len(sessions) > 1:
                    row["shared"] = True
    for key in ("cost", "input", "output", "calls"):
        if any(row["usage"].get(key) is None for row in history):
            total.pop(key, None)
    first = checkpoint_metadata(root, history[0].get("first_node"))
    skills = _dict(first.get("advancement")).get("skills")
    return {
        "history": history,
        "first_skills": _dict(skills),
        "survival": survival,
        "total": dict(total),
        "saves": sum(row.get("saves", 0) for row in history),
        "cells": len(cells),
        "issues": issues,
        "checkpoint": tip.get("node_id"),
    }
