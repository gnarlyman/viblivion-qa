"""Validate recorded discovery sources that resumed a clean New Game save."""

from __future__ import annotations

import hashlib
import json
import math
import re
from datetime import datetime
from pathlib import Path
from struct import error as StructError

from vibqa.compare.ess_diff import parse_ess
from vibqa.play import advancement, checkpoints, protocol, store
from vibqa.play import breadcrumb_audit as audit
from vibqa.play.judge import GOALS_DIR, is_new_game_lineage, judge_for, judge_level
from vibqa.play.recovery import MAX_RECOVERIES, recovery_node
from vibqa.play.session import FIRST_POS_TOLERANCE


def _goal_bytes(goal_id: str, digest: str) -> bytes:
    """Resolve only repository goals with identical judge contracts and exact recorded bytes."""
    if (
        not isinstance(goal_id, str) or not re.fullmatch(r"[a-zA-Z0-9_-]+", goal_id)
        or not isinstance(digest, str) or not audit._HASH.fullmatch(digest)
    ):
        raise ValueError("invalid goal identity or digest")
    root = GOALS_DIR.resolve()
    current_path = (root / f"{goal_id}.json").resolve()
    if current_path.parent != root:
        raise ValueError("goal path escapes repository goals")
    current = current_path.read_bytes()
    current_goal = audit._object(json.loads(current))
    if current_goal.get("id") != goal_id:
        raise ValueError("goal id does not match repository path")
    if hashlib.sha256(current).hexdigest() == digest:
        return current
    history = (root / "history").resolve()
    directory = (history / goal_id).resolve()
    archive = (directory / f"{digest}.json").resolve()
    if history.parent != root or directory.parent != history or archive.parent != directory:
        raise ValueError("goal history path escapes repository goals")
    raw = archive.read_bytes()
    if hashlib.sha256(raw).hexdigest() != digest:
        raise ValueError("historical goal digest does not match archived bytes")
    archived_goal = audit._object(json.loads(raw))
    if archived_goal.get("id") != goal_id:
        raise ValueError("historical goal id does not match repository path")
    for goal in (current_goal, archived_goal):
        if not isinstance(goal.get("goal_text"), str) or (
            "self_directed" in goal and type(goal["self_directed"]) is not bool
        ):
            raise ValueError("invalid historical goal directions")
    allowed = {"goal_text", "self_directed"}
    contracts = [
        json.dumps({k: v for k, v in goal.items() if k not in allowed}, sort_keys=True)
        for goal in (current_goal, archived_goal)
    ]
    if contracts[0] != contracts[1]:
        raise ValueError("historical goal changes the judge contract")
    return raw


def _parent(folder: Path, manifest: dict, result: dict) -> tuple[dict, str]:
    nid = manifest["from_node"]
    options, run = manifest["options"], result["run"]
    if (
        not isinstance(nid, str)
        or not store.SESSION_ID_RE.fullmatch(nid)
        or result["from_node"] != nid
        or options["from_node"] != nid
        or manifest.get("origin_assisted") is not False
        or run.get("origin_assisted") is not False
        or options["start_seed"] is not None
        or options.get("cross_build", False) is not False
        or options.get("hold_delays_s") != []
        or result["preroll"] != []
        or run.get("preroll", []) != []
        or (folder / "control.jsonl").exists()
    ):
        raise ValueError("continuation was seeded, assisted, cross-build or operator-controlled")
    root = folder.parent
    parent = checkpoints.load(root, nid)
    if (
        manifest["seed_save_sha256"] != parent["save_sha256"]
        or not audit._HASH.fullmatch(parent["save_sha256"])
        or any(parent["build"].get(key) != manifest["build"][key] for key in ("id", "git_sha"))
    ):
        raise ValueError("continuation does not match its recorded parent save and build")
    clean = checkpoints.clean_progress(root, parent)
    if clean.get("assisted") is not False:
        raise ValueError("parent save has assisted ancestry")
    if manifest["lineage"] != checkpoints.lineage(root, nid):
        raise ValueError("recorded continuation lineage does not match its parent")
    # The manifest's lineage display is capped; carry the actual title origin for independence counting.
    ancestor = parent
    seen = {nid}
    while not ancestor["parent"].startswith("new_game:"):
        ancestor_id = ancestor["parent"]
        if ancestor_id in seen or ancestor["session_id"] == folder.name:
            raise ValueError("continuation has cyclic session ancestry")
        seen.add(ancestor_id)
        ancestor = checkpoints.load(root, ancestor_id)
    if ancestor["session_id"] == folder.name:
        raise ValueError("continuation is part of its own parent lineage")
    return parent, ancestor["session_id"]


def _check_start(parent: dict, result: dict, first: dict) -> None:
    save = parse_ess(Path(parent["save"]))
    cell, pos, valid = protocol.parse_hex_id(first.get("cell_id")), first["pos"], first["valid"]
    exterior = save.pc_cell_id != 0 and save.pc_cell_id in save.worldspaces
    distance = math.dist(pos, save.pc_pos)
    cell_ok = bool(cell) and not (first["cflags"] & 1) if exterior else cell == save.pc_cell_id
    proof = {
        "save_cell": f"{save.pc_cell_id:08X}",
        "save_pos": [round(value, 3) for value in save.pc_pos],
        "obs_cell": protocol.fmt_id(cell),
        "obs_pos": pos,
        "dist": round(distance, 3),
        "valid": valid,
        "save_worldspace": exterior,
        "ok": True,
    }
    if (
        not save.parse_complete
        or not cell_ok
        or cell != protocol.parse_hex_id(parent["cell_id"])
        or not distance <= FIRST_POS_TOLERANCE
        or not isinstance(valid, dict)
        or valid.get("player") is not True
        or valid.get("cell") is not True
        or result["first_obs_check"] != proof
        or result["run"]["first_obs_check"] != proof
    ):
        raise ValueError("first shim observation does not match the physical parent save")


def _check_context(turns: list[dict], expected: dict | None) -> None:
    """The driver sees the failure on its first three decisions and on later alerts."""
    for turn in turns:
        if turn.get("actor") != "model":
            continue
        observed = turn["model_obs"].get("previous_attempt")
        if (turn["model_turn"] < 3 or observed is not None) and observed != expected:
            raise ValueError("model failure context does not match recovery")


def _load_single(folder: Path, manifest: dict) -> tuple[dict, dict, list[dict], str]:
    """Audit every turn of a finished resumed source, including turns after its last checkpoint."""
    try:
        result = audit._read(folder / "result.json")
        goal_id = manifest["goal"]
        if not is_new_game_lineage(goal_id):
            raise ValueError("continuation goal is outside a clean New Game campaign")
        try:
            goal_bytes = _goal_bytes(goal_id, manifest["goal_sha256"])
        except FileNotFoundError as exc:
            raise ValueError("attempt identity does not match a known goal revision") from exc
        goal = audit._identity(folder, manifest, result, goal_id, goal_bytes)
        audit._launch(folder, manifest, result, resumed=True)
        parent, origin = _parent(folder, manifest, result)
        initial_note = (parent.get("driver_note") or "") if parent["goal"] == goal_id else ""
        turns = audit._audited_turns(folder, manifest, result, resumed=True, initial_note=initial_note)
        _check_context(turns, manifest["options"].get("recovery"))
        _check_start(parent, result, turns[0]["before"])
        return goal, result, turns, origin
    except (OSError, ValueError, KeyError, TypeError, IndexError, AttributeError, StructError) as exc:
        raise ValueError(f"{folder.name}: {exc}") from exc


def _recovery_edge(current: dict, prior: dict, result: dict, retried: set[str]) -> None:
    recovery = current["options"]["recovery"]
    reason = result["stop_reason"]
    expected_recovery = {
        "session_id": prior["session_id"], "reason": reason, "failure": result["failure_context"],
    }
    if (
        recovery != expected_recovery
        or reason not in ("dead", "load_menu", "stalled")
        or not isinstance(result["failure_context"], dict)
        or result["failure_context"].get("reason") != reason
        or result.get("sandbox_removed") is not True or result.get("oblivion_processes_after") != []
        or result.get("result_write_error")
    ):
        raise ValueError("recovery does not match a clean failed attempt")
    for key in ("goal", "goal_text", "goal_sha256", "build", "driver", "model", "reasoning_effort",
                "senses", "prompt_file", "shim", "walkthrough"):
        if current.get(key) != prior.get(key):
            raise ValueError(f"recovery changed {key}; attempt identity and run settings must match")
    old, new = prior["options"], current["options"]
    variable = {"from_node", "recovery", "max_turns", "max_active_ms", "wall_limit_s", "skip_idle_check"}
    if {k: v for k, v in old.items() if k not in variable} != {
        k: v for k, v in new.items() if k not in variable
    } or new.get("skip_idle_check") is not False:
        raise ValueError("recovery changed run options")
    for budget, used in (("max_turns", "model_turns"), ("max_active_ms", "virtual_ms")):
        if old[budget] is None and new[budget] is None:
            if type(result[used]) is not int or result[used] < 0:
                raise ValueError("recovery has invalid usage")
            continue
        if (
            any(type(v) is not int or v < 0 for v in (old[budget], new[budget], result[used]))
            or new[budget] <= 0 or new[budget] != old[budget] - result[used]
        ):
            raise ValueError("recovery has incorrect remaining budgets")
    created, finished, next_created = (
        datetime.fromisoformat(s) for s in (prior["created_at"], result["finished_at"], current["created_at"])
    )
    before, after, elapsed = old["wall_limit_s"], new["wall_limit_s"], result["wall_s"]
    if (
        type(elapsed) not in (int, float) or not math.isfinite(elapsed) or elapsed <= 0
        or any(t.tzinfo is None for t in (created, finished, next_created))
        or not created <= finished <= next_created
        or (before is None) != (after is None)
        or (before is not None and (
            any(type(v) not in (int, float) or not math.isfinite(v) or v <= 0 for v in (before, after))
            or not before - (next_created - created).total_seconds() - 2 <= after
            or after > before - elapsed + 0.1
            or after >= before
        ))
    ):
        raise ValueError("recovery timestamps or wall budget disagree")
    expected = recovery_node(result, prior["from_node"], retried)
    if not expected or current["from_node"] != expected or new["from_node"] != expected:
        raise ValueError("recovery did not select the CLI checkpoint")
    retried.add(expected)


def load_attempt(folder: Path, manifest: dict) -> tuple[dict, dict, list[dict], str]:
    """Audit recovery predecessors independently, oldest first, without retaining their turn logs."""
    from vibqa.play import discovery
    from vibqa.play.progress import Progress

    chain = [(folder, manifest)]
    seen = {folder.name}
    current = manifest
    try:
        while current["options"].get("recovery") is not None:
            recovery = current["options"]["recovery"]
            if not isinstance(recovery, dict) or set(recovery) != {"session_id", "reason", "failure"}:
                raise ValueError("malformed recovery provenance")
            sid = recovery["session_id"]
            if (
                not isinstance(sid, str) or not store.SESSION_ID_RE.fullmatch(sid)
                or sid in (".", "..") or sid in seen
            ):
                raise ValueError("invalid or cyclic recovery source")
            if len(chain) > MAX_RECOVERIES:
                raise ValueError("recovery chain exceeds CLI retry limit")
            path = folder.parent / sid
            if path.resolve().parent != folder.parent.resolve():
                raise ValueError("recovery source escapes session root")
            current = audit._read(path / "manifest.json")
            seen.add(sid)
            chain.append((path, current))
        retried: set[str] = set()
        for i in range(len(chain) - 1, 0, -1):
            path, prior = chain[i]
            goal, result, turns, _ = _load_single(path, prior)
            receipts = discovery._receipts(result, prior, turns)
            verify_verdict(folder.parent, prior, goal, result, turns, receipts)
            child_result = audit._read(chain[i - 1][0] / "result.json")
            if child_result["run"]["exe_sha256"] != result["run"]["exe_sha256"]:
                raise ValueError("recovery changed executable bytes")
            memory = Progress()
            model = [t for t in turns if t.get("actor") == "model"]
            for turn in model:
                memory.observe(turn)
            if result["failure_context"] != memory.failure(result["stop_reason"], None):
                raise ValueError("recovery failure context disagrees with recorded decisions")
            if result["stop_reason"] == "stalled" and not memory.stalled:
                raise ValueError("recovery stall was not observed")
            if result["stop_reason"] == "dead" and turns[-1]["after"].get("hp", 1) > 0:
                raise ValueError("recovery death was not observed")
            if result["stop_reason"] == "load_menu" and not protocol.at_load_menu(turns[-1]["after"]):
                raise ValueError("recovery load menu was not observed")
            virtual = round((turns[-1]["after"]["world_frame"] - model[0]["before"]["world_frame"])
                            * 1000 / protocol.SHIM_FPS)
            if result["virtual_ms"] != virtual:
                raise ValueError("recovery active budget disagrees with physical frames")
            _recovery_edge(chain[i - 1][1], prior, result, retried)
            del turns, model, memory
        return _load_single(folder, manifest)
    except (OSError, ValueError, KeyError, TypeError, IndexError, AttributeError) as exc:
        raise ValueError(f"{folder.name}: {exc}") from exc


def verify_verdict(
    root: Path, manifest: dict, goal: dict, result: dict, turns: list[dict], receipts: list[dict],
) -> None:
    """Reconstruct the continuation judge using the observed turns and archived save levels."""
    goal_id, parent = manifest["goal"], manifest["from_node"]
    judge = judge_for(goal_id, goal)
    if judge is None:
        raise ValueError("no independent judge for the continuation goal")
    if judge is judge_level:
        start = checkpoints.nodes_root(root) / parent / "save.ess"
        initial_level = advancement.snapshot(start).get("level")
        nodes = []
        for receipt in receipts:
            saved = checkpoints.load(root, receipt["node_id"], verify=True)
            if {key: value for key, value in saved.items() if key not in ("dir", "save")} != receipt:
                raise ValueError("saved level checkpoint does not match the session receipt")
            level = advancement.snapshot(Path(saved["save"])).get("level")
            if type(level) is not int:
                raise ValueError("physical save does not establish the checkpoint level")
            nodes.append({**receipt, "advancement": {"level": level}})
        checked = judge(turns, goal, forced_stop=False, initial_level=initial_level, nodes=nodes)
    else:
        checked = judge(turns, goal, forced_stop=False)
    checks = {**checked["checks"], "origin_verified": True, "assisted": False, "from_node": parent}
    if (
        result["verdict"] != checked["verdict"]
        or result["judge_checks"] != checks
        or result["verdict_reasons"] != checked["reasons"]
    ):
        raise ValueError("recorded verdict disagrees with the independent continuation judge")
