"""Milestone saves as a tree (docs/AI_PLAY_DESIGN.md "Milestone saves as a tree").

A node is a save reached by natural play plus a write-once `node.json`: its parent node, the session and
turn that reached it, build, cell, pose, the watched quest and item state, and the save's hash. The edge
from the parent is the session's turn log up to that turn. A session can start from any node
(`vibqa play start --from-node <id>`), so a test of the return trip need not replay the fish hunt.

The save is the game's own quicksave (F5, UACTN_QUICKSAVE, PlayerCharacter.cpp:5530), pressed by the
harness when a watched quest stage completes and the game is quiet. It is a natural action, not an
injected state; no console command runs. Nodes live in `<ai_sessions>/_nodes/<id>/`, append-only like
the sessions (vibqa.play.journal): `save.ess` and `node.json` are written once, and every session started
from a node appends its reload check to `loads.jsonl` (the design's "verify at once": the first
observation must match the save's cell and position).
"""

from __future__ import annotations

import hashlib
import json
import math
import shutil
import time
from datetime import UTC, datetime
from pathlib import Path
from struct import error as struct_error
from typing import Any

from vibqa.play import journal

QUIET_HOSTILE_RANGE = 1500.0
SAVE_WAIT_S = 20.0
SAVE_WAIT_MS = 500  # one harness `wait` turn while the quicksave is written
PLAYER_REF = 0x14


def nodes_root(sessions_root: Path) -> Path:
    return sessions_root / "_nodes"


def _sha256(p: Path) -> str:
    h = hashlib.sha256()
    with p.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def _parses(p: Path) -> bool:
    from vibqa.compare.ess_diff import parse_ess

    try:
        parse_ess(p)
    except (OSError, ValueError, IndexError, struct_error):
        return False
    return True


def _read_json(p: Path) -> Any:
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


def quest_signature(obs: dict[str, Any]) -> dict[str, tuple[int, ...]]:
    """The completed stages of every watched quest (`q<formid>` watch entries)."""
    w = obs.get("watch") if isinstance(obs.get("watch"), dict) else {}
    out: dict[str, tuple[int, ...]] = {}
    for k, v in (w or {}).items():
        if k.startswith("q") and isinstance(v, dict) and isinstance(v.get("done"), list):
            out[k[1:]] = tuple(sorted(int(s) for s in v["done"]))
    return out


def new_stages(old: dict[str, tuple[int, ...]], new: dict[str, tuple[int, ...]]) -> dict[str, list[int]]:
    out: dict[str, list[int]] = {}
    for q, done in new.items():
        added = sorted(set(done) - set(old.get(q, ())))
        if added:
            out[q] = added
    return out


def _ref(raw: Any) -> int | None:
    try:
        return int(str(raw), 16)
    except (TypeError, ValueError):
        return None


def why_not_quiet(obs: dict[str, Any]) -> str | None:
    """None when a save is a stable start: a valid sample, no menu or fade, on land, no live hostile near.
    Otherwise the reason (the save waits for a later turn)."""
    if not obs.get("valid", True):
        return "invalid sample"
    if int(obs.get("mode", 0)) != 1:
        return "menu"
    if obs.get("fade_lock"):
        return "fade"
    body = obs.get("body") if isinstance(obs.get("body"), dict) else {}
    if body.get("in_water") or body.get("swimming"):
        return "in water"
    pos = obs.get("pos")
    for n in obs.get("nearby") or []:
        if not isinstance(n, dict) or not n.get("hostile") or n.get("dead"):
            continue
        if _ref(n.get("ref")) == PLAYER_REF:
            continue
        if pos and n.get("pos") and math.dist(pos, n["pos"]) <= QUIET_HOSTILE_RANGE:
            return "hostile near"
    return None


def node_id(session_id: str, turn: int) -> str:
    return f"{session_id}_t{turn:05d}"


def commit(
    session: Any,
    root: Path,
    *,
    trigger: dict[str, Any],
    parent: str | None,
    extra: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Press quicksave, wait for a fresh complete file, store it as a node. Returns the node (or an
    `{"error": ...}` record; a failed save never ends the session)."""
    qs = session.sandbox / "Saves" / "quicksave.ess"
    before = qs.stat().st_mtime_ns if qs.is_file() else 0
    turn = session.turn_index
    session.execute({"type": "press", "key": "quicksave"}, actor="harness", phase="checkpoint")
    deadline = time.monotonic() + SAVE_WAIT_S
    last: tuple[int, int] | None = None
    torn = False
    while True:
        # A new file whose size and mtime held for one wait, and that parses whole: a save the game paused
        # in the middle of writing is stable for a moment but has no complete form-ID table. (Stat by path
        # is current for a file another process holds open on NTFS; a directory listing is not.)
        st = qs.stat() if qs.is_file() else None
        sig = (st.st_size, st.st_mtime_ns) if st is not None else None
        if st is not None and st.st_mtime_ns > before and st.st_size > 0 and sig == last:
            if _parses(qs):
                break
            torn = True
        last = sig
        if time.monotonic() > deadline:
            return {"error": "quicksave incomplete" if torn else "quicksave not written", "turn": turn}
        session.execute({"type": "wait", "ms": SAVE_WAIT_MS}, actor="harness", phase="checkpoint")
    nid = node_id(session.id, turn)
    d = nodes_root(root) / nid
    d.mkdir(parents=True, exist_ok=False)
    shutil.copy2(qs, d / "save.ess")
    if _sha256(qs) != _sha256(d / "save.ess"):  # rewritten while copied: keep the node out of the tree
        return {"error": "quicksave changed while copied", "turn": turn}
    obs = session.cur
    node = {
        "node_id": nid,
        "parent": parent,
        "created_at": datetime.now(UTC).isoformat(timespec="seconds"),
        "session_id": session.id,
        "turn": turn,
        "goal": session.opt.goal,
        "build": {k: session.build.get(k) for k in ("id", "label", "git_sha")},
        "senses": session.opt.senses,
        "pov": "first" if session.opt.senses >= 3 else "save",
        "trigger": trigger,
        "cell_id": obs.get("cell_id"),
        "pos": obs.get("pos"),
        "rot": obs.get("rot"),
        "watch": obs.get("watch"),
        "save_sha256": _sha256(d / "save.ess"),
        "save_bytes": (d / "save.ess").stat().st_size,
        **(extra or {}),
    }
    journal.write_once(d / "node.json", node)
    return node


def load(sessions_root: Path, nid: str, *, verify: bool = False) -> dict[str, Any]:
    """The node, with `dir` and `save`. `verify` checks the save against the hash recorded when it was
    taken (a session starting from it; lineage walks skip the hash)."""
    d = nodes_root(sessions_root) / nid
    node = _read_json(d / "node.json")
    if not isinstance(node, dict) or not (d / "save.ess").is_file():
        raise ValueError(f"no save-tree node {nid!r} under {nodes_root(sessions_root)}")
    if verify and node.get("save_sha256") and _sha256(d / "save.ess") != node["save_sha256"]:
        raise ValueError(f"save-tree node {nid!r}: save.ess does not match its recorded sha256")
    return {**node, "dir": str(d), "save": str(d / "save.ess")}


def lineage(sessions_root: Path, nid: str, *, limit: int = 64) -> list[str]:
    """The node and its ancestors, nearest first (a `seed:` parent ends the chain)."""
    out: list[str] = []
    cur: str | None = nid
    while cur and len(out) < limit:
        out.append(cur)
        if cur.startswith("seed:"):
            break
        try:
            cur = load(sessions_root, cur).get("parent")
        except ValueError:
            break
    return out


def list_nodes(sessions_root: Path, goal: str | None = None) -> list[dict[str, Any]]:
    root = nodes_root(sessions_root)
    out: list[dict[str, Any]] = []
    if not root.is_dir():
        return out
    for d in root.iterdir():
        p = d / "node.json"
        if not p.is_file():
            continue
        n = _read_json(p)
        if isinstance(n, dict) and (goal is None or n.get("goal") == goal):
            n["loads"] = journal.read_lines(d / "loads.jsonl")
            out.append(n)
    out.sort(key=lambda n: str(n.get("created_at") or ""))
    return out


def record_load(sessions_root: Path, nid: str, check: dict[str, Any], session_id: str) -> None:
    j = journal.Journal(nodes_root(sessions_root) / nid / "loads.jsonl")
    try:
        j.append({"session_id": session_id, "at": datetime.now(UTC).isoformat(timespec="seconds"), **check})
    finally:
        j.close()
