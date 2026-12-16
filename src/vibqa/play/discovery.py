"""Select short, state-changing interactions from independently audited play sessions."""

from __future__ import annotations

import math
import re
from collections import defaultdict
from pathlib import Path
from typing import Any

from vibqa.play import checkpoints, store
from vibqa.play.breadcrumb_audit import load_attempt
from vibqa.play.judge import _physical_activate, _physical_sample, _sample_valid

_FORM_ID = re.compile(r"(?:0x)?([0-9a-f]{1,8})", re.IGNORECASE)
_HASH = re.compile(r"[0-9a-f]{64}")
_DOOR_FORM_TYPE = 24


def _form_id(raw: Any) -> str | None:
    match = _FORM_ID.fullmatch(raw) if isinstance(raw, str) else None
    if match and int(match[1], 16):
        return match[1].upper().zfill(8)
    return None


def _pose(values: Any, size: int) -> bool:
    return (
        isinstance(values, list)
        and len(values) == size
        and all(type(value) in (int, float) and math.isfinite(value) for value in values)
    )


def _same_aim(obs: dict, initial: dict) -> bool:
    return (
        _sample_valid(obs)
        and obs.get("mode") == 1
        and obs.get("fade_lock") == obs.get("top_menu") == 0
        and all(obs.get(key) == initial[key] for key in ("cell_id", "target", "pos", "rot"))
    )


def _neutral_wait(row: dict) -> bool:
    return (
        row.get("actor") == "harness"
        and row.get("phase") == "checkpoint"
        and row["action"]["type"] == "wait"
        and _physical_sample(row)
        and re.fullmatch(r"turn \d+\nframes \d+\nstop_on_target 0\nend\n", row["compiled"]) is not None
        and not any(row["result"]["delivered"].values())
    )


def _quicksave(save: dict) -> bool:
    return not (
        save.get("actor") != "harness"
        or save.get("phase") != "checkpoint"
        or save["action"] != {"type": "press", "key": "quicksave"}
        or not _physical_sample(save)
        or not re.fullmatch(
            r"turn \d+\nframes \d+\nstop_on_target 0\n0 key_down 0x3F\n3 key_up 0x3F\nend\n",
            save["compiled"],
        )
        or {key: value for key, value in save["result"]["delivered"].items() if value}
        != {"key_down": 1, "key_up": 1}
    )


def _interaction(turns: list[dict], start: int) -> tuple[dict, int, int] | None:
    save = turns[start]
    if not _quicksave(save):
        return None
    initial = save["before"]
    target = initial.get("target") or {}
    ref = _form_id(target.get("ref"))
    source = _form_id(initial.get("cell_id"))
    if (
        not ref
        or not source
        or target.get("form_type") != _DOOR_FORM_TYPE
        or not _pose(initial.get("pos"), 3)
        or not _pose(initial.get("rot"), 2)
        or not _same_aim(initial, initial)
        or not _same_aim(save["after"], initial)
    ):
        return None

    end = start + 1
    while end < len(turns) and _neutral_wait(turns[end]):
        if not _same_aim(turns[end]["after"], initial):
            return None
        end += 1
    if end == start + 1 or end == len(turns):
        return None

    row = turns[end]
    if (
        row.get("actor") != "model"
        or row.get("phase") != "play"
        or not _physical_activate(row)
        or not _same_aim(row["before"], initial)
        or row["result"]["stop_reason"] != "cell_changed"
    ):
        return None
    delivered = {key: value for key, value in row["result"]["delivered"].items() if value}
    if delivered != {"key_down": 1, "key_up": 1}:
        return None
    after = row["after"]
    destination = _form_id(after.get("cell_id"))
    if not destination or destination == source or not _sample_valid(after) or after.get("mode") != 1:
        return None

    press, release = (int(line.split()[0]) for line in row["compiled"].splitlines()[3:5])
    if press != 0 or release <= press:
        return None
    observed_target = (row.get("model_obs") or {}).get("target") or {}
    label = observed_target.get("name") if _form_id(observed_target.get("ref")) == ref else None
    return (
        {
            "kind": "cell_change",
            "turn": row["turn"],
            "seq": row["seq"],
            "model_turn": row["model_turn"],
            "target": ref,
            "source": source,
            "destination": destination,
            "position": initial["pos"],
            "label": label if isinstance(label, str) and label.strip() else f"Door {ref}",
            "key_frames": release - press,
        },
        end - 1,
        after["frame"] - save["after"]["frame"],
    )


def _inventory(obs: dict) -> dict[str, int] | None:
    possessions = obs.get("possessions") or {}
    if not possessions.get("items_complete") or not isinstance(possessions.get("items"), list):
        return None
    counts: dict[str, int] = defaultdict(int)
    for item in possessions["items"]:
        form = _form_id(item.get("id"))
        if not form or type(item.get("count")) is not int or item["count"] < 0:
            return None
        counts[form] += item["count"]
    return dict(counts)


def _menu_click(click: dict, model: dict) -> list[str] | None:
    if (
        not _physical_sample(click)
        or click["actor"] != "skill"
        or click["phase"] != "menu_select"
        or click["action"].get("kind") != "click"
        or click["result"]["stop_reason"] != "menu_closed"
        or model["actor"] != "model"
        or model["action"]["type"] != "menu_select"
        or model["result"].get("skill_turns") != [click["turn"], click["turn"]]
        or model["after"] != click["after"]
    ):
        return None
    events = click["compiled"].splitlines()[3:-1]
    if not 2 <= len(events) <= 16 or not (
        re.fullmatch(r"\d+ mouse_button 0 down", events[-2])
        and re.fullmatch(r"\d+ mouse_button 0 up", events[-1])
        and all(re.fullmatch(r"\d+ mouse_move -?\d+ -?\d+", line) for line in events[:-2])
    ):
        return None
    expected = {"btn_down": 1, "btn_up": 1, "mouse_dx": 0, "mouse_dy": 0}
    for event in events[:-2]:
        dx, dy = map(int, event.split()[2:])
        expected["mouse_dx"] += dx
        expected["mouse_dy"] += dy
    if {k: v for k, v in click["result"]["delivered"].items() if v} != {
        k: v for k, v in expected.items() if v
    }:
        return None
    # Leave time for the ordinary runner's menu animation before the original relative click.
    return [f"{65 + int(line.split()[0])} {line.split(' ', 1)[1]}" for line in events]


def _menu_interaction(turns: list[dict], saved_turn: int, folder: Path) -> dict | None:
    saved = turns[saved_turn]["after"]
    i = saved_turn + 1
    while i < len(turns) and turns[i].get("seq") is None and turns[i].get("after") == saved:
        i += 1
    if i >= len(turns):
        return None
    row = turns[i]
    if row.get("actor") != "model" or not _physical_activate(row):
        return None
    before, after = row["before"], row["after"]
    target = before.get("target") or {}
    ref, source = _form_id(target.get("ref")), _form_id(before.get("cell_id"))
    if (
        not ref
        or not source
        or not _same_aim(before, saved)
        or not _sample_valid(after)
        or after["cell_id"] != before["cell_id"]
        or after.get("mode") != 2
        or row["result"]["stop_reason"] != "menu_opened"
        or {k: v for k, v in row["result"]["delivered"].items() if v}
        not in ({"key_down": 1, "forced_release": 1}, {"key_down": 1, "key_up": 1})
        or row["compiled"].splitlines()[3:5] != ["0 key_down 0x39", "3 key_up 0x39"]
    ):
        return None
    label = (row.get("model_obs") or {}).get("target") or {}
    case = {
        "source": source,
        "target": ref,
        "position": saved["pos"],
        "label": label.get("name") if _form_id(label.get("ref")) == ref and label.get("name") else ref,
        "inputs": ["0 key_down 0x39", "3 key_up 0x39"],
        "turn": row["turn"],
        "seq": row["seq"],
        "model_turn": row["model_turn"],
    }
    if after.get("top_menu") == 1009:
        from vibqa.probe_dialogue import speaker_signature

        actors = [a for a in before.get("nearby", []) if _form_id(a.get("ref")) == ref]
        if (
            target.get("form_type") != 35
            or len(actors) != 1
            or actors[0].get("dead") != 0
            or actors[0].get("hostile") != 0
            or label.get("dead") is not False
            or _form_id(label.get("ref")) != ref
        ):
            return None
        for part in turns[i : i + 5]:
            if part is not row and (
                part.get("phase") != "dialogue"
                or not _physical_sample(part)
                or any(part["result"]["delivered"].values())
            ):
                break
            if part["after"].get("top_menu") != 1009:
                break
            frame = part.get("frame")
            if frame != f"frames/t{part['seq'] + 1:04d}.png":
                continue
            path = folder / frame
            if path.is_file() and (signature := speaker_signature(path)):
                return {**case, "kind": "dialogue", "speaker": signature, "source_frame": frame}
        return None
    if after.get("top_menu") not in (1008, 1001) or i + 2 >= len(turns):
        return None
    click, model = turns[i + 1 : i + 3]
    events = _menu_click(click, model)
    end = click.get("after") or {}
    if (
        not events
        or end.get("mode") != 1
        or end.get("top_menu") != 0
        or end.get("cell_id") != saved["cell_id"]
        or not _sample_valid(end)
    ):
        return None
    prev, post = _inventory(before), _inventory(end)
    if prev is None or post is None:
        return None
    changes = {
        k: post.get(k, 0) - prev.get(k, 0)
        for k in sorted(prev.keys() | post.keys())
        if post.get(k, 0) != prev.get(k, 0)
    }
    if not changes:
        return None
    return {
        **case,
        "kind": "inventory",
        "inputs": case["inputs"] + events,
        "changes": changes,
        "turn": click["turn"],
        "seq": click["seq"],
        "model_turn": model["model_turn"],
    }


def _find(turns: list[dict], start: int, folder: Path, kind: str | None) -> tuple[dict, int, int] | None:
    if kind in (None, "cell_change") and (door := _interaction(turns, start)):
        return door
    if kind == "cell_change" or not _quicksave(turns[start]):
        return None
    last = start
    while last + 1 < len(turns) and _neutral_wait(turns[last + 1]):
        last += 1
    saved = turns[last]["after"]
    if (
        last == start
        or not _pose(saved.get("pos"), 3)
        or not _pose(saved.get("rot"), 2)
        or not _same_aim(saved, saved)
        or saved["cell_id"] != turns[start]["before"]["cell_id"]
    ):
        return None
    case = None
    if kind in (None, "inventory", "dialogue"):
        case = _menu_interaction(turns, last, folder)
    if case is None and kind in (None, "combat"):
        from vibqa.play.combat_discovery import combat

        case = combat(turns, start, last)
    if not case or (kind and case["kind"] != kind):
        return None
    return case, last, turns[case["turn"]]["after"]["frame"] - turns[start]["after"]["frame"]


def effect_key(candidate: dict) -> tuple:
    return (
        candidate.get("kind", "cell_change"),
        candidate["source"],
        candidate["target"],
        candidate.get("destination"),
        tuple(sorted(candidate.get("changes", {}).items())),
    )


def _receipts(result: dict, manifest: dict, turns: list[dict]) -> list[dict]:
    sid = manifest["session_id"]
    build = {key: manifest["build"].get(key) for key in ("id", "label", "git_sha")}
    parent = f"new_game:{sid}"
    previous_turn = -1
    receipts = []
    for node in result["nodes"]:
        if node.get("error"):
            continue
        turn = node.get("turn")
        if (
            type(turn) is not int
            or not previous_turn < turn < len(turns)
            or node.get("node_id") != checkpoints.node_id(sid, turn)
            or node.get("session_id") != sid
            or node.get("parent") != parent
            or node.get("goal") != manifest["goal"]
            or node.get("build") != build
            or node.get("injected")
        ):
            raise ValueError("checkpoint chain does not match the fresh session")
        receipts.append(node)
        parent = node["node_id"]
        previous_turn = turn
    return receipts


def _verify_save(root: Path, receipt: dict, saved: dict) -> None:
    nid = receipt["node_id"]
    node = checkpoints.load(root, nid, verify=True)
    save = Path(node.pop("save"))
    node.pop("dir")
    if (
        node != receipt
        or not _HASH.fullmatch(node.get("save_sha256") or "")
        or node.get("save_bytes") != save.stat().st_size
        or any(node.get(key) != saved.get(key) for key in ("cell_id", "pos", "rot", "watch"))
        or not checkpoints._parses(save)
    ):
        raise ValueError("checkpoint save or metadata does not match the audited turn")


def discover(root: Path, session_ids: list[str], build_id: int, kind: str | None = None) -> dict:
    """Return eligible source traces ranked by independent fresh starts and replay length."""
    candidates: list[tuple[dict, int, tuple]] = []
    rejected: list[dict] = []
    starts: dict[tuple, set[str]] = defaultdict(set)
    for sid in sorted(set(session_ids)):
        try:
            if not store.SESSION_ID_RE.fullmatch(sid) or sid in {".", ".."}:
                raise ValueError("invalid session ID")
            manifest, result, turns = load_attempt(root / sid, require_pass=False)
            if manifest["build"]["id"] != build_id:
                raise ValueError(f"session ran build {manifest['build']['id']} instead of {build_id}")
            receipts = _receipts(result, manifest, turns)
        except (ValueError, KeyError, TypeError) as exc:
            rejected.append({"session_id": sid, "reason": str(exc)})
            continue
        before_count = len(candidates)
        for receipt in receipts:
            found = _find(turns, receipt["turn"], root / sid, kind)
            if found is None:
                continue
            candidate, saved_turn, elapsed = found
            nid, digest = receipt["node_id"], receipt.get("save_sha256")
            try:
                _verify_save(root, receipt, turns[saved_turn]["after"])
            except (OSError, ValueError, TypeError) as exc:
                rejected.append({"session_id": sid, "node_id": nid, "reason": str(exc)})
                continue
            git_sha = manifest["build"]["git_sha"]
            candidate.update(session_id=sid, node_id=nid, save_sha256=digest, git_sha=git_sha)
            effect = (git_sha, *effect_key(candidate))
            starts[effect].add(sid)
            candidates.append((candidate, elapsed, effect))
        if before_count == len(candidates):
            rejected.append({"session_id": sid, "reason": "no qualifying checkpoint activation"})

    for candidate, _, effect in candidates:
        candidate["repetitions"] = len(starts[effect])
    candidates.sort(
        key=lambda item: (
            item[0].get("death_hp", 0) > 0,
            -item[0]["repetitions"],
            item[1],
            item[0]["node_id"],
        )
    )
    return {"candidates": [candidate for candidate, _, _ in candidates], "rejected": rejected}
