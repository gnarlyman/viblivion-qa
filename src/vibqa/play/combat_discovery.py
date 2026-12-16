"""Find replayable fights in audited checkpoint traces."""

from __future__ import annotations

import math
import re

from vibqa.play.judge import _physical_sample, _sample_valid

_MAX_FRAMES = 550
_MAX_EVENTS = 240
_MOVEMENT_KEYS = {"0x11", "0x1E", "0x1F", "0x20", "0x2A"}
_ACTOR_TYPES = {35, 36}
_DELIVERY_FIELDS = ("key_down", "key_up", "mouse_dx", "mouse_dy", "btn_down", "btn_up", "forced_release")
_INPUT = re.compile(
    r"\d+ (?:mouse_move -?\d+ -?\d+|mouse_button 0 (?:up|down)|key_(?:up|down) 0x[0-9a-fA-F]{2})"
)


def _ref(value: object) -> str | None:
    if isinstance(value, str) and (match := re.fullmatch(r"(?:0x)?([0-9a-f]{8})", value, re.I)):
        return match[1].upper() if int(match[1], 16) else None
    return None


def _input_events(row: dict) -> list[tuple[int, str]] | None:
    """Decode the compiled events and reconcile their aggregate physical delivery."""
    if not _physical_sample(row):
        return None
    lines = row["compiled"].splitlines()
    if (
        len(lines) < 4
        or lines[2] != "stop_on_target 0"
        or lines[-1] != "end"
        or not re.fullmatch(r"frames [1-9]\d*", lines[1])
    ):
        return None

    events = []
    held = set()
    counts = dict.fromkeys(_DELIVERY_FIELDS, 0)
    for line in lines[3:-1]:
        if not _INPUT.fullmatch(line):
            return None
        frame, command = line.split(" ", 1)
        offset = int(frame)
        if offset >= row["result"]["frames_run"] or offset >= int(lines[1].split()[1]):
            return None
        events.append((offset, command))

    # The compiler can emit mouse and keyboard groups in either order.
    events.sort(key=lambda item: item[0])
    for _, command in events:
        verb, arg, *rest = command.split()
        if verb == "mouse_move":
            counts["mouse_dx"] += int(arg)
            counts["mouse_dy"] += int(rest[0])
            continue
        if verb == "mouse_button":
            control = "button 0"
            direction = rest[0]
            field = f"btn_{direction}"
        else:
            control = f"0x{arg[2:].upper()}"
            if control not in _MOVEMENT_KEYS:
                return None
            direction = verb.removeprefix("key_")
            field = verb
        if (direction == "down") == (control in held):
            return None
        if direction == "down":
            held.add(control)
        else:
            held.remove(control)
        counts[field] += 1

    delivered = row["result"]["delivered"]
    if held or any(count != delivered.get(field, 0) for field, count in counts.items()):
        return None
    return events


def _gameplay(sample: dict, source: str) -> bool:
    return (
        _sample_valid(sample)
        and _ref(sample.get("cell_id")) == source
        and sample.get("mode") == 1
        and sample.get("top_menu") == 0
    )


def _actor(sample: dict, ref: str) -> dict | None:
    if not sample.get("nearby_ok"):
        return None
    return next((actor for actor in sample.get("nearby", []) if _ref(actor.get("ref")) == ref), None)


def _hp(actor: dict) -> float | None:
    hp = actor.get("hp")
    return hp if type(hp) in (int, float) and math.isfinite(hp) else None


def _targeted_attack(row: dict, ref: str) -> bool:
    target = row["before"].get("target") or {}
    return (
        row.get("actor") == "skill"
        and row.get("phase") == "attack"
        and _ref(target.get("ref")) == ref
        and target.get("form_type") in _ACTOR_TYPES
        and row["result"]["delivered"].get("btn_down", 0) > 0
    )


def _confirmed_fight(turns: list[dict], rows: list[dict], end: int, ref: str, source: str) -> dict | None:
    """Require measured HP drops on this actor to occur during targeted attack inputs."""
    for row in rows:
        before, after = (_actor(row[key], ref) for key in ("before", "after"))
        if before is None or after is None:
            return None
        hp_before, hp_after = _hp(before), _hp(after)
        if hp_before is None or hp_after is None or before.get("dead") != 0:
            return None
        if hp_after < hp_before and not _targeted_attack(row, ref):
            return None

    next_physical = summary = None
    for row in turns[end + 1 :]:
        if next_physical is None and row.get("seq") is not None:
            next_physical = row
        if summary is None and row.get("actor") == "model" and row.get("phase") == "play":
            summary = row
        if next_physical is not None and summary is not None:
            break
    else:
        return None
    span = summary.get("result", {}).get("skill_turns")
    action = summary.get("action", {})
    if (
        next_physical is None
        or not _physical_sample(next_physical)
        or not _gameplay(next_physical["after"], source)
        or (_actor(next_physical["after"], ref) or {}).get("dead") != 1
        or summary.get("seq") is not None
        or action.get("type") != "attack"
        or _ref(action.get("ref")) != ref
        or not isinstance(span, list)
        or len(span) != 2
        or not span[0] <= turns[end]["turn"] <= span[1]
        or type(summary.get("model_turn")) is not int
    ):
        return None
    return summary


def combat(turns: list[dict], start: int, saved_turn: int) -> dict | None:
    """Return one short, physically delivered fight following a verified checkpoint."""
    if not 0 <= start < saved_turn < len(turns):
        return None
    saved = turns[saved_turn]["after"]
    source = _ref(saved.get("cell_id"))
    position = saved.get("pos")
    if (
        not source
        or not _gameplay(saved, source)
        or saved.get("fade_lock") != 0
        or not isinstance(position, list)
        or len(position) != 3
        or not all(type(value) in (int, float) and math.isfinite(value) for value in position)
    ):
        return None

    inputs: list[tuple[int, str]] = []
    actions: list[dict] = []
    first_input = None
    for index in range(saved_turn + 1, len(turns)):
        row = turns[index]
        if row.get("seq") is None:
            continue
        before, after = row["before"], row["after"]
        if (
            not _gameplay(before, source)
            or not _gameplay(after, source)
            or after["frame"] - saved["frame"] > _MAX_FRAMES
        ):
            return None
        events = _input_events(row)
        if events is None or len(inputs) + len(events) > _MAX_EVENTS:
            return None
        actions.append(row)
        if events:
            if first_input is None:
                first_input = before["frame"] + events[0][0]
            inputs.extend((before["frame"] + offset - first_input, command) for offset, command in events)

        target = _ref((before.get("target") or {}).get("ref"))
        if not target or not _targeted_attack(row, target):
            continue
        pre, post = (_actor(sample, target) or {} for sample in (before, after))
        hp_before, hp_after = _hp(pre), _hp(post)
        if (
            pre.get("dead") != 0
            or not pre.get("hostile")
            or post.get("dead") != 1
            or hp_before is None
            or hp_after is None
            or not hp_before > max(0, hp_after)
        ):
            continue
        summary = _confirmed_fight(turns, actions, index, target, source)
        if summary is None or first_input is None:
            continue
        visible = summary.get("model_obs") or {}
        names = [visible.get("target") or {}, *(visible.get("nearby") or [])]
        label = next((entry.get("name") for entry in names if _ref(entry.get("ref")) == target), None)
        return {
            "kind": "combat",
            "source": source,
            "target": target,
            "position": position,
            "label": label if isinstance(label, str) and label.strip() else f"Actor {target}",
            "turn": row["turn"],
            "seq": row["seq"],
            "model_turn": summary["model_turn"],
            "inputs": [f"{offset} {command}" for offset, command in inputs],
            "death_hp": hp_after,
            "duration_frames": after["frame"] - first_input,
        }
    return None
