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

import ast
import hashlib
import json
import math
import os
import pickle
import re
import shutil
import time
from collections.abc import Iterator
from datetime import UTC, datetime
from functools import lru_cache
from itertools import groupby, pairwise
from pathlib import Path
from struct import error as struct_error
from typing import Any

from vibqa.play import advancement, creation, journal, protocol, v3
from vibqa.play.judge import is_new_game_lineage
from vibqa.play.progress import Progress
from vibqa.play.skills import DIALOGUE_MAX_LINES
from vibqa.play.walkthrough import Walkthrough

QUIET_HOSTILE_RANGE = 1500.0
ARRIVAL_WAITS = 6  # one initial fade check and up to five half-second motion checks
DIALOGUE_CLEARANCE = 500
SAVE_WAIT_S = 20.0
SAVE_BEGINS_S = 4.0  # in a game that runs on: no file by then, and the game has refused to save
# rt_shara_16 saved at 36 doors, five of them in one guild house. She stands still for a second each time, and
# that was 80 of 1,150 seconds (AI-606).
DOORS_APART_S = 60.0
NEW_MAILBOX_FRAMES = 600  # it took 11 to 13 each time
NEW_MAILBOX_UNITS = 300.0
SAVE_WAIT_MS = 500  # one harness `wait` turn while the quicksave is written
PLAYER_REF = 0x14
NOTICE = 1011  # a text and "Continue", over the world
_ARTIFACT_ID = re.compile(r"[A-Za-z0-9_-]+")
_INPUT_VERBS = {"key_down", "key_up", "mouse_move", "mouse_button", "mouse_wheel"}
_SHORTCUT_KEYS = {0x29, 0x43}  # console, quickload (DIK)


def nodes_root(sessions_root: Path) -> Path:
    return sessions_root / "_nodes"


def _sha256(p: Path) -> str:
    h = hashlib.sha256()
    with p.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def _save_hash(path: Path, cache: Path) -> str:
    """Only immutable committed saves qualify. Rehash changed and uncached files."""
    stamp = path.stat()
    key = [stamp.st_size, stamp.st_mtime_ns]
    receipt = cache / "save_hash" / f"{path.parent.name}.json"
    old = _read_json(receipt)
    if isinstance(old, dict) and old.get("stamp") == key and isinstance(old.get("sha256"), str):
        return old["sha256"]
    digest = _sha256(path)
    after = path.stat()
    if [after.st_size, after.st_mtime_ns] != key:
        raise ValueError(f"Checkpoint changed during verification: {path}")
    try:
        receipt.parent.mkdir(parents=True, exist_ok=True)
        tmp = receipt.with_suffix(f".{os.getpid()}.tmp")
        tmp.write_text(json.dumps(dict(stamp=key, sha256=digest)), encoding="utf-8")
        tmp.replace(receipt)
    except OSError:
        pass
    return digest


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


def ready_bed(rec: dict, obs: dict, saved: dict) -> tuple[int, str] | None:
    """Before resting, preserve the actual bed pick independently of the optional approach samples."""
    if saved.get("ready_to_level_up") is not True or type(saved.get("level")) is not int:
        return None
    from vibqa.play.vision import _is_bed

    raw = obs.get("target") or {}
    shown = (rec.get("model_obs_after") or {}).get("target") or {}
    ref = protocol.fmt_id(_ref(raw.get("ref")))
    if (
        (rec.get("action") or {}).get("type") in ("travel", "go_to")
        and (rec.get("result", {}).get("go_to") or {}).get("outcome") == "arrived"
        and ref and shown.get("ref") == ref and raw.get("form_type") == 32 and _is_bed(shown)
        and obs.get("crime_warning") is False and shown.get("crime_warning") is False
        and not why_not_quiet(obs)
    ):
        return saved["level"], ref
    return None


def interaction_target(rec: dict, obs: dict, sampled: set[str], *, pending_fade: bool = False) -> str | None:
    """Match a quiet arrival. A pending fade permits a neutral wait at a static target only."""
    if len(sampled) >= 8 or (rec.get("result", {}).get("go_to") or {}).get("outcome") != "arrived":
        return None
    action = rec.get("action") or {}
    if action.get("type") == "go_to":
        intended = action.get("ref")
    elif action.get("type") == "travel":
        survey = (rec.get("model_obs") or {}).get("survey") or []
        entry = next((hit for hit in survey if hit.get("i") == action.get("option")), {})
        intended = entry.get("via_ref") or entry.get("ref")
    else:
        return None
    raw = obs.get("target") or {}
    target = (rec.get("model_obs_after") or {}).get("target") or {}
    ref = protocol.fmt_id(_ref(raw.get("ref")))
    kind = target.get("type")
    if (
        not ref or ref in sampled or ref != target.get("ref") or _ref(ref) != _ref(intended)
        or kind != protocol.FORM_TYPES.get(raw.get("form_type"))
        or (kind != "BOOK" and (target.get("crime_warning") or obs.get("crime_warning")))
        or why_not_quiet(obs) != ("fade" if pending_fade else None)
        or (pending_fade and kind in ("NPC_", "CREA"))
    ):
        return None
    if kind == "NPC_" and target.get("dead") is False and target.get("hostile") is False:
        return ref
    if kind == "BOOK":
        # Sample the approach for a read-and-Exit check. No transfer is authorized.
        known = type(obs.get("crime_warning")) is bool and obs["crime_warning"] is target.get("crime_warning")
        return ref if known and _ref(raw.get("base")) else None
    if (
        kind == "ACTI" and target.get("name")
        and _ref(raw.get("base")) and target.get("crime_warning") is False
        and obs.get("crime_warning") is False
    ):
        return ref
    if kind in ("NPC_", "CREA") and target.get("dead") is True:
        return ref
    if kind == "CONT" or (kind == "DOOR" and target.get("leads_to")):
        return ref
    return None


def health_share(obs: dict[str, Any]) -> float | None:
    hp, full = obs.get("hp"), (obs.get("possessions") or {}).get("max_hp")
    numbers = isinstance(hp, (int, float)) and isinstance(full, (int, float)) and full > 0
    return round(hp / full, 2) if numbers else None


def why_not_quiet(obs: dict[str, Any]) -> str | None:
    """None when a save is a stable start: a valid sample, no menu or fade, on land, no live hostile near.
    Otherwise the reason (the save waits for a later turn)."""
    valid = obs.get("valid", True)
    if not valid or (isinstance(valid, dict) and not all(valid.values())):
        return "invalid sample"
    if int(obs.get("mode", 0)) != 1:
        return "menu"
    if isinstance(obs.get("hp"), (int, float)) and obs["hp"] <= 0:
        return "dead"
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
    # Only a fade with no other hazard is eligible for an arrival wait.
    if obs.get("fade_lock"):
        return "fade"
    return None


def hunted(obs: dict[str, Any]) -> bool:
    """An enemy is in view, however far. batch1_neutral_041 was saved at 38 percent of her health with an Ogre
    after her and no word of it. She began there again, and lived 103 seconds (AI-782)."""
    return any(isinstance(n, dict) and n.get("hostile") == 1 and not n.get("dead") and n.get("ft") in (35, 36)
               and _ref(n.get("ref")) != PLAYER_REF for n in obs.get("nearby") or ())


def node_id(session_id: str, turn: int) -> str:
    return f"{session_id}_t{turn:05d}"


def _clean_snapshot(session: Any) -> dict[str, Any]:
    origin = getattr(session, "clean_origin", None) or {}
    guide = getattr(session, "guide", None)
    skipped = (guide.report() if guide else origin).get("skipped")
    return {
        "first_obs_check": session.manifest.get("first_obs_check"),
        "launches": session.manifest.get("launches"),
        "plan": session.guide_plan if guide is not None else origin.get("plan"),
        **({"skipped": skipped} if skipped else {}),
        "matched": guide.resolved() if guide is not None else origin.get("matched", []),
    }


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
    clean = _clean_snapshot(session) if is_new_game_lineage(session.opt.goal) else None
    session.execute({"type": "press", "key": "quicksave"}, actor="harness", phase="checkpoint")
    began = time.monotonic()
    deadline = began + SAVE_WAIT_S
    refused = began + (SAVE_BEGINS_S if getattr(session.opt, "real_time", False) else SAVE_WAIT_S)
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
        if time.monotonic() > (deadline if st is not None and st.st_mtime_ns > before else refused):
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
        "archetype": session.opt.archetype,
        "alignment": session.opt.alignment,
        **({"character_sheet": who} if (who := creation.sheet(session)) else {}),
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
    if clean is not None:
        node["clean_progress"] = clean
        if stats := advancement.snapshot(d / "save.ess"):
            node["advancement"] = stats
    journal.write_once(d / "node.json", node)
    return node


def load(sessions_root: Path, nid: str, *, verify: bool = False) -> dict[str, Any]:
    """The node, with `dir` and `save`. `verify` checks the save against the hash recorded when it was
    taken (a session starting from it; lineage walks skip the hash)."""
    d = nodes_root(sessions_root) / nid
    node = _read_json(d / "node.json")
    if not isinstance(node, dict) or not (d / "save.ess").is_file():
        raise ValueError(f"no save-tree node {nid!r} under {nodes_root(sessions_root)}")
    if (verify and node.get("save_sha256")
            and _save_hash(d / "save.ess", sessions_root / "_cache") != node["save_sha256"]):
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


def _clean_chain(root: Path, nid: Any) -> list[dict[str, Any]]:
    chain: list[dict[str, Any]] = []
    seen: set[str] = set()
    while True:
        if not isinstance(nid, str) or not _ARTIFACT_ID.fullmatch(nid) or nid in seen:
            raise ValueError(f"invalid or cyclic New Game lineage at {nid!r}")
        seen.add(nid)
        node = load(root, nid, verify=True)
        sid, turn = node.get("session_id"), node.get("turn")
        goal = node.get("goal")
        if (
            not isinstance(sid, str)
            or not _ARTIFACT_ID.fullmatch(sid)
            or type(turn) is not int
            or turn < 1
            or nid != node_id(sid, turn)
            or node.get("node_id") != nid
            or not isinstance(goal, str)
            or not is_new_game_lineage(goal)
            or not node.get("save_sha256")
            or node.get("injected")
        ):
            raise ValueError(f"save-tree node {nid!r} lacks clean New Game provenance")
        chain.append(node)
        nid = node.get("parent")
        if nid == f"new_game:{sid}":
            if goal != "new_game":
                raise ValueError("New Game lineage must start with the new_game goal")
            return list(reversed(chain))


def _selects_saved_game(row: dict[str, Any]) -> bool:
    menu = (row.get("model_obs") or {}).get("menu") or {}
    menu_kind = menu.get("kind")
    if menu_kind not in ("title", "pause"):
        return False
    selection = row["action"].get("option")
    for option in menu.get("options") or []:
        if option.get("i") == selection:
            label = str(option.get("label", "")).strip().casefold()
            return label in ("load", "load game") or (menu_kind == "title" and label == "continue")
    return False


def _verify_turn(row: dict[str, Any], seq: int, *, allow_console: bool = False) -> tuple[int, bool]:
    actor, action = row.get("actor"), row.get("action")
    if actor not in ("model", "human", "skill", "harness") or not isinstance(action, dict):
        raise ValueError("unrecognized input in New Game turn history")
    uses_console = allow_console and (
        action.get("type") == "console"
        or (action.get("type") == "skill_step" and action.get("kind") == "console")
    )
    assisted = (
        actor == "human" or (row.get("decision") or {}).get("source") in ("external", "mock")
        or uses_console
    )
    # The shim may record markers privately. Only the model's input constitutes advice.
    view = row.get("model_obs") or {}
    if not isinstance(view, dict):
        raise ValueError("invalid model observation in New Game turn history")
    assisted |= bool(view.get("compass") or view.get("markers"))
    if row.get("attempt") != 0 or action.get("type") == "raw" or row.get("injected"):
        raise ValueError("injected, raw or restarted input in New Game turn history")
    if "marker" in action:
        raise ValueError("quest-marker input in New Game turn history")
    if protocol.at_load_menu(row.get("before") or {}):
        raise ValueError("input from load menu during New Game session")
    if action.get("type") == "menu_select" and _selects_saved_game(row):
        raise ValueError("loaded another save during New Game session")
    if row.get("seq") is None:
        return seq, assisted
    if row["seq"] != seq or not isinstance(row.get("compiled"), str):
        raise ValueError("incomplete physical input sequence in New Game session")
    before, after = row.get("before"), row.get("after")
    if (
        not isinstance(before, dict)
        or before.get("seq") != seq
        or not isinstance(after, dict)
        or after.get("seq") != seq + 1
    ):
        raise ValueError("incomplete physical observation sequence in New Game session")
    for line in row["compiled"].splitlines():
        fields = line.split()
        if not fields or not fields[0].isdecimal():
            continue
        if len(fields) < 3 or fields[1] not in _INPUT_VERBS:
            raise ValueError("non-physical input in New Game turn history")
        if (
            fields[1] in ("key_down", "key_up") and int(fields[2], 0) in _SHORTCUT_KEYS
            and not (uses_console and int(fields[2], 0) == 0x29)
        ):
            raise ValueError("console or quickload shortcut in New Game turn history")
    return seq + 1, assisted


def remember_completions(titles: list[str], obs: dict[str, Any]) -> None:
    """Keep unique completed titles from player-visible notifications, never driver claims."""
    popup = v3.quest_popup(obs)
    if popup.get("qadd_quest_message", "").casefold() == "quest completed":
        title = popup.get("qadd_quest_name")
        if title and title not in titles:
            titles.append(title)
    for line in obs.get("hud_since") or ():
        if not isinstance(line, str):
            continue
        header, _, title = line.partition(":")
        title = title.strip()
        if header.strip().casefold() == "quest completed" and title and title not in titles:
            titles.append(title)


def code_id() -> str | None:
    """The copy of the code a career plays with (career.snapshot), or None for the working tree."""
    home = Path(__file__).resolve().parents[3]
    return home.name if home.parent.name == "code" else None


def _same_code(session: Path) -> bool:
    """Whether this session was played with the code of this one."""
    try:
        manifest = json.loads((session / "manifest.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        manifest = {}
    return manifest.get("code") == code_id()


def _same_game_goes_on(last: dict[str, Any], row: dict[str, Any]) -> bool:
    """Whether the numbers start again at 0 because the running game got a new mailbox (`_restore_bmp`): its
    frames go on, and she stands where she stood. The saves of five sessions were refused for it."""
    now = row.get("before") or {}
    frames = (last.get("frame"), now.get("frame"))
    return (row.get("seq") == 0 and all(type(n) is int for n in frames)
            and 0 <= frames[1] - frames[0] <= NEW_MAILBOX_FRAMES
            and protocol.parse_hex_id(last.get("cell_id")) == protocol.parse_hex_id(now.get("cell_id"))
            and math.dist(last["pos"], now["pos"]) <= NEW_MAILBOX_UNITS)


def _checkpoint_turns(
    path: Path,
    checkpoints: list[int],
    legacy_steps: list[dict[str, Any]],
    completed: list[str] | None = None,
    visits: Progress | None = None,
    allow_console: bool = False,
) -> Iterator[tuple[dict[str, Any], bool, int]]:
    """Validate one journal scan, yielding cumulative evidence at each requested F5."""
    first: dict[str, Any] = {}
    pending: dict[int, dict[str, Any]] = {}
    expected = seq = boundary = matched = 0
    last: dict[str, Any] = {}
    assisted = moved = False
    # Four walks to a journal had failed before the walk was mended. shara_after_054 saw the four, and tried
    # everything else for ten decisions (AI-455).
    walks = visits is None or _same_code(path.parent)
    try:
        with journal.open_lines(path) as fh:
            for line in fh:
                if not line.endswith(b"\n"):
                    break
                if not line.strip():
                    continue
                try:
                    row = json.loads(line)
                except ValueError as exc:
                    raise ValueError("malformed New Game turn history") from exc
                turn = row.get("turn") if isinstance(row, dict) else None
                fence = checkpoints[boundary]
                if type(turn) is not int or turn < expected or turn in pending or turn > fence:
                    raise ValueError("incomplete or duplicated New Game turn history")
                if turn - expected > DIALOGUE_MAX_LINES:
                    raise ValueError("incomplete New Game turn history beyond dialogue substeps")
                pending[turn] = row
                # A model action can be appended after its dialogue substeps. F5 is appended only after
                # those records, so an unresolved gap at a checkpoint is missing evidence.
                while expected in pending:
                    current = pending.pop(expected)
                    if expected == 0:
                        before = current.get("before")
                        if not isinstance(before, dict):
                            raise ValueError("missing first physical observation for New Game session")
                        first = {key: before.get(key) for key in ("mode", "top_menu", "cell_id")}
                    if seq and not moved and _same_game_goes_on(last, current):
                        seq, moved = 0, True  # a session gets such a mailbox once
                    if allow_console:
                        seq, turn_assisted = _verify_turn(current, seq, allow_console=True)
                    else:
                        seq, turn_assisted = _verify_turn(current, seq)
                    assisted |= turn_assisted
                    if current.get("seq") is not None:
                        last = current["after"]
                    if visits is not None and current.get("model_turn") is not None:
                        visits.remember_visit(current, source_session=path.parent.name, walks=walks)
                    if (
                        completed is not None and current.get("seq") is not None
                        and current.get("phase") != "checkpoint"
                    ):
                        remember_completions(completed, current["after"])
                    if expected == fence:
                        if (
                            current["actor"] != "harness"
                            or current.get("phase") != "checkpoint"
                            or current.get("seq") is None
                            or current["action"] != {"type": "press", "key": "quicksave"}
                        ):
                            raise ValueError("New Game node is missing its physical quicksave turn")
                        yield first, assisted, matched
                        boundary += 1
                        if boundary == len(checkpoints):
                            return
                    elif legacy_steps:
                        matched = _legacy_match_count(legacy_steps, current, matched)
                    expected += 1
                if turn == fence and pending:
                    raise ValueError("incomplete New Game turn history before quicksave")
    except OSError as exc:
        raise ValueError("unreadable New Game turn history") from exc
    raise ValueError("incomplete New Game turn history")


def _clean_start(
    manifest: dict[str, Any],
    node: dict[str, Any],
    parent: dict[str, Any] | None,
    first: dict[str, Any],
    proof: dict[str, Any],
) -> None:
    opts = manifest.get("options") or {}
    console_allowed = opts.get("allow_console") is True
    expected = parent["node_id"] if parent else None
    seed_hash = parent["save_sha256"] if parent else None
    if (
        manifest.get("from_node") != expected
        or (opts.get("from_node") or None) != expected
        or opts.get("start_seed") is not None
        or "seed_save_sha256" not in manifest
        or manifest["seed_save_sha256"] != seed_hash
    ):
        raise ValueError(f"New Game node {node['node_id']!r} has unrelated or seeded ancestry")
    check = proof.get("first_obs_check") or {}
    if check.get("ok") is not True:
        raise ValueError("New Game session lacks a verified first observation")
    if parent is None:
        if (
            check.get("origin") != "new_game"
            or check.get("menu") != "title"
            or check.get("saves") != 0
            or first.get("mode") != 2
            or first.get("top_menu") != 1044
            or first.get("cell_id")
        ):
            raise ValueError("New Game lineage did not start at a verified title with empty Saves")
    elif not (
        first.get("mode") == 1
        # A notice can be up before the first look, over the world of the save (AI-769).
        or (first.get("mode") == 2 and first.get("top_menu") == NOTICE and parent.get("cell_id"))
    ) or (parent.get("cell_id") and _ref(first.get("cell_id")) != _ref(parent["cell_id"])):
        raise ValueError("New Game continuation did not start in the parent save's cell")
    launches = proof.get("launches") or []
    if len(launches) != 1:
        raise ValueError("New Game session has no unique launch record")
    launch = launches[0]
    ini = {
        (section.casefold(), key.casefold()): value for section, key, value in launch.get("ini_overrides", [])
    }
    if (
        launch.get("env", {}).get("VIBQA_INPUT_SCRIPT")
        or ini.get(("general", "sharnessconsole"))
        or ini.get(("general", "bharnessgodmode")) != "0"
        or ini.get(("general", "ballowconsole")) != ("1" if console_allowed else "0")
        or (parent is None and ini.get(("general", "sharnessloadsave")) != "")
    ):
        raise ValueError("New Game session launch allows seeded or injected input")


def _legacy_match_count(steps: list[dict[str, Any]], row: dict[str, Any], matched: int) -> int:
    # Old journals have the hint shown immediately after each model decision, but not its exact evidence
    # sequence for skill substeps. Recover the prefix from those view snapshots, never from model reasons.
    for key in ("model_obs", "model_obs_after"):
        view = row.get(key)
        if not isinstance(view, dict):
            continue
        hint = view.get("walkthrough")
        if not isinstance(hint, dict):
            continue
        index = hint.get("step")
        if (
            type(index) is not int
            or not 1 <= index <= len(steps)
            or hint.get("total") != len(steps)
            or hint.get("instruction") != steps[index - 1]["instruction"]
            or index < matched + 1
        ):
            raise ValueError("inconsistent walkthrough history in legacy New Game session")
        matched = index - 1
    return matched


# What the check below runs. A change in one of these makes every remembered result void.
_CHECKED_BY = ("compare/ess_diff.py", "probe_saves.py", *(f"play/{name}.py" for name in (
    "advancement", "agenda", "belongings", "checkpoints", "curiosity", "danger", "judge", "journal",
    "practice", "progress", "protocol", "walkthrough")))
# Of these it uses so much only. Healing is worked on often, and each change cost 164 seconds at the next
# start of every character (AI-670). A new action in v3.py cost eight minutes each (AI-891).
_CHECKED_PART = {"play/care.py": ("_number", "restores_health", "self_restoration"),
                 "play/v3.py": ("CHARACTER_CREATION_MENU", "MENU_NAMES", "_shown", "quest_notice",
                                "quest_popup")}
_VERIFIER_FILES = _CHECKED_BY
REMEMBERED = 256  # results of one career. A session leaves about 40


def _names(node: ast.stmt) -> set[str]:
    """What this statement at the top of a file defines."""
    targets = getattr(node, "targets", None) or [getattr(node, "target", None)]
    return {name for name in (getattr(node, "name", None), *(getattr(t, "id", None) for t in targets))
            if name}


@lru_cache(maxsize=64)
def _code(path: Path, stamp: int, only: tuple[str, ...] = ()) -> str:
    """What this file does, without its comments and docstrings. `only`: this much of it."""
    tree = ast.parse(path.read_bytes())
    if only:
        tree.body = [n for n in tree.body if _names(n) & set(only)]
    for node in ast.walk(tree):
        if isinstance(node, (ast.Module, ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)) and (
                ast.get_docstring(node, clean=False) is not None):
            node.body = node.body[1:]
    return ast.dump(tree)


def _prefix_keys(root: Path, groups: list[tuple[str, list[dict[str, Any]]]],
                 snapshots: dict[str, str] | None = None) -> list[str]:
    """Hash verifier logic and evidence incrementally, independent of unrelated releases."""
    digest = hashlib.sha256()
    package = Path(__file__).resolve().parents[1]
    for name, only in [*((name, ()) for name in _VERIFIER_FILES), *_CHECKED_PART.items()]:
        file = package / name
        digest.update(_code(file, file.stat().st_mtime_ns, only).encode())

    def include(path: Path):
        try:
            size, at = journal.signature(path)
            digest.update(f"{path.name} {size} {at}\n".encode())
        except OSError:
            digest.update(f"{path.name} -\n".encode())

    keys = []
    for sid, saved in groups:
        digest.update(f"session {sid}\n".encode())
        for name in ("manifest.json", "turns.jsonl", "result.json"):
            include(root / sid / name)
        for node in saved:
            digest.update(f"node {node['node_id']}\n".encode())
            for name in ("node.json", "save.ess"):
                include(Path(node["dir"]) / name)
            if snapshots is not None:
                snapshots[node["node_id"]] = digest.hexdigest()
        keys.append(digest.hexdigest())
    return keys


def _home(root: Path, nid: str) -> Path:
    """Where the results of its career are: `batch1_good` for the node batch1_good_186_t05463. With one place
    for all, the starts of others pushed out what a career with an hours-long session needs (AI-1049)."""
    career = nid.rpartition("_t")[0].rpartition("_")[0]
    return root / "_cache" / "clean_progress" / (career or "other")


def _recall(home: Path, key: str) -> dict[str, Any] | None:
    try:
        return pickle.loads((home / f"{key}.pkl").read_bytes())
    except (OSError, pickle.PickleError, EOFError, AttributeError, ImportError, IndexError):
        return None


def _remember(home: Path, key: str, state: dict[str, Any]) -> None:
    """Never in the way of a start: without it the next one only takes longer."""
    try:
        home.mkdir(parents=True, exist_ok=True)
        fresh = home / f"{key}.{os.getpid()}.tmp"
        fresh.write_bytes(pickle.dumps(state))
        fresh.replace(home / f"{key}.pkl")
    except OSError:
        pass


def _trim(home: Path) -> None:
    try:
        kept = sorted(home.glob("*.pkl"), key=lambda p: p.stat().st_mtime, reverse=True)
        for old in kept[REMEMBERED:]:
            old.unlink(missing_ok=True)
    except OSError:
        pass


def clean_progress(root: Path, node: dict[str, Any], *, visits: Progress | None = None) -> dict[str, Any]:
    """Verify a branch rooted in New Game and return its guide prefix and human/mock attribution.

    With `visits`, the start of a session, the state after each whole session is remembered. Shara's 132
    sessions are 15 GB of turns, and reading all of them took two minutes of every start (AI-528)."""
    parent: dict[str, Any] | None = None
    plan: dict[str, Any] | None = None
    matched: list[str] = []
    assisted = False
    skipped: list[str] = []
    completed: list[str] = []
    groups = [(sid, list(rows)) for sid, rows in groupby(
        _clean_chain(root, node.get("node_id")), key=lambda saved: saved["session_id"])]
    home, begin = _home(root, str(node.get("node_id"))), 0
    snapshots: dict[str, str] = {}
    keys = _prefix_keys(root, groups, snapshots) if visits is not None else []
    for known in range(len(keys), 0, -1):
        if state := _recall(home, keys[known - 1]):
            parent, plan, matched, assisted, skipped, completed = (state[k] for k in (
                "parent", "plan", "matched", "assisted", "skipped", "completed"))
            for name, value in state["visits"].items():
                setattr(visits, name, value)
            begin = known
            break
    for sid, saved_nodes in groups[begin:]:
        session_dir = root / sid
        manifest = _read_json(session_dir / "manifest.json")
        if not isinstance(manifest, dict) or manifest.get("session_id") != sid:
            raise ValueError(f"New Game session {sid!r} lacks its write-once session manifest")
        goal = manifest.get("goal")
        if any(saved["goal"] != goal for saved in saved_nodes):
            raise ValueError(f"New Game session {sid!r} manifest goal does not match its checkpoints")
        turns = [saved["turn"] for saved in saved_nodes]
        if any(earlier >= later for earlier, later in pairwise(turns)):
            raise ValueError("New Game parent is not an earlier checkpoint in the session")
        session_plan = manifest.get("walkthrough")
        if session_plan is not None:
            Walkthrough(session_plan)  # validate the embedded plan before using it
        legacy = any(saved.get("clean_progress") is None for saved in saved_nodes)
        if legacy and goal != "new_game":
            raise ValueError(f"Continuation session {sid!r} lacks a clean checkpoint snapshot")
        legacy_proof: dict[str, Any] = {}
        if legacy:
            result = _read_json(session_dir / "result.json") or {}
            legacy_proof = {
                "first_obs_check": result.get("first_obs_check"),
                "launches": (result.get("run") or {}).get("launches"),
            }
        legacy_steps = session_plan.get("steps", []) if legacy and session_plan is not None else []
        evidence = _checkpoint_turns(
            session_dir / "turns.jsonl", turns, legacy_steps, completed, visits,
            allow_console=(manifest.get("options") or {}).get("allow_console") is True,
        )
        assisted |= manifest.get("driver") in ("external", "mock")
        for saved, (first, input_assisted, legacy_count) in zip(saved_nodes, evidence, strict=True):
            assisted |= input_assisted
            snapshot = saved.get("clean_progress")
            if snapshot is not None and (
                not isinstance(snapshot, dict)
                or "plan" not in snapshot
                or not isinstance(snapshot.get("matched"), list)
            ):
                raise ValueError("invalid saved New Game checkpoint metadata")
            if saved is saved_nodes[0]:
                _clean_start(
                    manifest, saved, parent, first, snapshot if snapshot is not None else legacy_proof
                )
            saved_plan = snapshot["plan"] if snapshot is not None else session_plan
            if saved_plan != (session_plan if session_plan is not None else plan):
                raise ValueError("saved guide differs from the session's recorded walkthrough")
            expected = [step["id"] for step in saved_plan.get("steps", [])] if saved_plan is not None else []
            saved_matches = snapshot["matched"] if snapshot is not None else expected[:legacy_count]
            if saved_matches != expected[: len(saved_matches)]:
                raise ValueError("invalid saved walkthrough prefix")
            if saved_plan == plan and saved_matches[: len(matched)] != matched:
                raise ValueError("saved walkthrough prefix regressed from its parent")
            skipped = (snapshot or {}).get("skipped", [])
            matched, plan, parent = saved_matches, saved_plan, saved
            if visits is not None:
                visits.practice.checkpoint(Path(saved["save"]))
                _remember(home, snapshots[saved["node_id"]], {
                    "parent": parent, "plan": plan, "matched": matched, "assisted": assisted,
                    "skipped": skipped,
                    "completed": completed, "visits": vars(visits).copy()})
    if visits is not None and begin < len(groups):
        _trim(home)
    return {
        "matched": matched,
        "assisted": assisted,
        "plan": plan,
        **({"completed_quests": completed} if completed else {}),
        **({"skipped": skipped} if skipped else {}),
    }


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
