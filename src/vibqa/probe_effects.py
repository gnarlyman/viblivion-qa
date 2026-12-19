"""Replay bounded interaction traces and check target-specific postconditions."""

from __future__ import annotations

import hashlib
import re
import shutil
from pathlib import Path

from vibqa.compare.ess_diff import ATTRIBUTE_NAMES, SKILL_NAMES
from vibqa.play import advancement, quest_log, records
from vibqa.probe_dialogue import dialogue_visible
from vibqa.probe_saves import actor_dead, inventory_count, inventory_counts

KINDS = (
    "inventory", "dialogue", "combat", "skill_book", "level_up", "greeting_reward", "keyed_door",
    "journal_update", "training", "barter",
)
_CLICK_MENU_KINDS = ("inventory", "skill_book", "level_up", "journal_update", "training", "barter")
_ACTIVATE = ["0 key_down 0x39", "3 key_up 0x39"]
_SHEATH_ACTIVATE = ["0 key_down 0x21", "3 key_up 0x21", "90 key_down 0x39", "93 key_up 0x39"]
_KEY = re.compile(r"key_(down|up) 0x(11|1E|1F|20|2A)")
_MOVE = re.compile(r"mouse_move -?\d{1,4} -?\d{1,4}")
_CLICK = re.compile(r"mouse_button 0 (down|up)")


def _book_identity(spec: dict) -> bool:
    book = spec.get("book_base")
    return (
        spec.get("skill") in SKILL_NAMES
        and isinstance(book, str)
        and re.fullmatch(r"[0-9A-F]{8}", book) is not None
        and book != "00000000"
    )


def _journal_identity(spec: dict) -> bool:
    quest = spec.get("quest")
    return (
        isinstance(quest, str) and re.fullmatch(r"[0-9A-F]{8}", quest) is not None and quest != "00000000"
        and all(type(spec.get(key)) is int and spec[key] >= 0 for key in ("stage", "entry"))
    )


def _journal_matches(spec: dict, before: object, after: object) -> bool:
    quest = spec["quest"]
    expected = (quest, spec["stage"], spec["entry"])
    journals = []
    for rows in (before, after):
        if not isinstance(rows, list) or any(
            not isinstance(row, list) or len(row) != 3 or row[0] != quest
            or any(type(value) is not int or value < 0 for value in row[1:])
            for row in rows
        ):
            return False
        entries = {tuple(row) for row in rows}
        if len(entries) != len(rows):
            return False
        journals.append(entries)
    old, new = journals
    return expected not in old and new == (old if spec["control"] else old | {expected})


def interaction_started(spec: dict) -> bool:
    """A Goodbye control still enters dialogue, omitting just the topic under investigation."""
    return not spec["control"] or (spec["kind"] == "journal_update" and spec.get("goodbye") is True)


def journal_measured(check: dict) -> bool:
    """Require the expected saved journal addition, or verified omission."""
    spec = check.get("spec")
    if not isinstance(spec, dict) or spec.get("kind") != "journal_update" or not _journal_identity(spec):
        return False
    if type(spec.get("control")) is not bool:
        return False
    active = interaction_started(spec)
    if "topic" in spec and (
        check.get("inventory_unchanged") is not True or check.get("journal_isolated") is not True
        or check.get("speaker_seen") is not active
    ):
        return False
    return (
        check.get("passed") is True and check.get("activate_delivered") is active
        and check.get("menu_seen") is active and check.get("returned_to_game") is True
        and all(isinstance(s, str) and re.fullmatch(r"[a-f0-9]{64}", s)
                for s in (spec.get("save_sha256"), check.get("snapshot_sha256")))
        and spec["save_sha256"] != check["snapshot_sha256"]
        and _journal_matches(spec, check.get("journal_before"), check.get("journal_after"))
    )


def _training_identity(spec: dict) -> bool:
    tracked = spec.get("tracked_items")
    return (
        spec.get("skill") in SKILL_NAMES
        and type(spec.get("cost")) is int and 0 < spec["cost"] <= 0x7FFFFFFF
        and isinstance(tracked, list) and len(tracked) <= 256
        and all(isinstance(item, str) and re.fullmatch(r"[0-9A-F]{8}", item)
                and item not in ("00000000", "0000000F") for item in tracked)
        and len(set(tracked)) == len(tracked)
    )


def _barter_identity(spec: dict) -> bool:
    changes = spec.get("changes")
    if not isinstance(changes, dict) or len(changes) != 2 or "0000000F" not in changes:
        return False
    gold = changes["0000000F"]
    goods = [(k, v) for k, v in changes.items() if k != "0000000F"]
    item, delta = goods[0]
    return (
        type(gold) is int and 0 < abs(gold) <= 0x7FFFFFFF
        and isinstance(item, str) and re.fullmatch(r"00[0-9A-F]{6}", item) is not None
        and item != "00000000" and type(delta) is int and abs(delta) == 1 and gold * delta < 0
    )


def _barter_matches(spec: dict, check: dict) -> bool:
    before, after = check.get("inventory_before"), check.get("inventory_after")
    for rows in (before, after):
        if not isinstance(rows, dict) or any(
            not isinstance(k, str) or not re.fullmatch(r"[0-9A-F]{8}", k) or k == "00000000"
            or type(n) is not int or not 0 <= n <= 0x7FFFFFFF for k, n in rows.items()
        ):
            return False
    changes = {k: after.get(k, 0) - before.get(k, 0) for k in before.keys() | after.keys()
               if after.get(k, 0) != before.get(k, 0)}
    recorded = check.get("changes")
    return (
        isinstance(recorded, dict) and all(type(n) is int for n in recorded.values())
        and changes == ({} if spec["control"] else spec["changes"]) and recorded == changes
    )


def barter_measured(check: dict) -> bool:
    """Require a complete saved exchange, confirmed menu sequence and verified input delivery."""
    spec = check.get("spec")
    if not isinstance(spec, dict) or spec.get("kind") != "barter" or not _barter_identity(spec):
        return False
    try:
        from vibqa import probes

        probes._validate(spec)
    except (ValueError, KeyError, TypeError):
        return False
    control = spec.get("control")
    return (
        type(control) is bool and check.get("passed") is True
        and check.get("activate_delivered") is (not control)
        and check.get("menu_seen") is (not control)
        and type(check.get("menu_clicks")) is int and check.get("returned_to_game") is True
        and check["menu_clicks"] == (
            0 if control else sum(line.endswith("mouse_button 0 down") for line in spec["inputs"])
        )
        and all(isinstance(s, str) and re.fullmatch(r"[a-f0-9]{64}", s)
                for s in (spec.get("save_sha256"), check.get("snapshot_sha256")))
        and spec["save_sha256"] != check["snapshot_sha256"] and _barter_matches(spec, check)
    )


_LESSON_COUNTERS = ("Training Sessions", "Skill Increases")


def _lesson_state(path: Path) -> dict:
    saved = advancement.snapshot(path)
    counters = records.snapshot(path)
    return {
        **{k: saved.get(k) for k in ("level", "class_id", "skills")},
        **{k: counters.get(k) for k in _LESSON_COUNTERS},
    }


def _training_matches(spec: dict, result: dict) -> bool:
    before, after = result.get("progression_before"), result.get("progression_after")
    if not isinstance(before, dict) or not isinstance(after, dict):
        return False
    if not _same_level(before.get("level"), after.get("level")):
        return False
    class_id = before.get("class_id")
    if (not isinstance(class_id, str) or not re.fullmatch(r"[0-9A-F]{8}", class_id)
            or class_id == "00000000" or class_id != after.get("class_id")):
        return False
    old_ranks, new_ranks = before.get("skills"), after.get("skills")
    for ranks in (old_ranks, new_ranks):
        if (not isinstance(ranks, dict) or ranks.keys() != set(SKILL_NAMES)
                or any(type(rank) is not int or not 0 <= rank <= 100 for rank in ranks.values())):
            return False
    learned = not spec["control"]
    for key in _LESSON_COUNTERS:
        old, new = before.get(key), after.get(key)
        if type(old) is not int or type(new) is not int or old < 0 or new - old != int(learned):
            return False
    skill = spec["skill"]
    gold_before, gold_after = result.get("gold_before"), result.get("gold_after")
    changes = result.get("inventory_changes")
    return (
        all(new_ranks[name] - rank == int(learned and name == skill) for name, rank in old_ranks.items())
        and type(gold_before) is type(gold_after) is int
        and gold_before >= spec["cost"] and gold_after >= 0
        and gold_before - gold_after == (spec["cost"] if learned else 0)
        and isinstance(changes, dict) and changes.keys() == set(spec["tracked_items"])
        and all(type(delta) is int and delta == 0 for delta in changes.values())
    )


def training_measured(check: dict) -> bool:
    """Require the recorded lesson and payment, or the unchanged omission."""
    spec = check.get("spec")
    if not isinstance(spec, dict) or spec.get("kind") != "training" or not _training_identity(spec):
        return False
    control = spec.get("control")
    return (
        type(control) is bool and check.get("passed") is True
        and check.get("activate_delivered") is (not control)
        and check.get("menu_seen") is (not control) and check.get("returned_to_game") is True
        and all(isinstance(s, str) and re.fullmatch(r"[a-f0-9]{64}", s)
                for s in (spec.get("save_sha256"), check.get("snapshot_sha256")))
        and spec["save_sha256"] != check["snapshot_sha256"]
        and _training_matches(spec, check)
    )


def _level_identity(spec: dict) -> bool:
    attrs, gains = spec.get("attributes"), spec.get("gains")
    return (
        type(spec.get("from_level")) is int and spec["from_level"] >= 1
        and isinstance(attrs, dict) and attrs.keys() == set(ATTRIBUTE_NAMES)
        and all(type(v) is int and 0 <= v <= 100 for v in attrs.values())
        and isinstance(gains, dict) and len(gains) == 3 and gains.keys() <= attrs.keys()
        and all(type(v) is int and 1 <= v <= 5 and attrs[k] + v <= 100 for k, v in gains.items())
    )


def level_state(saved: dict) -> dict:
    return {k: saved.get(k) for k in ("level", "attributes", "ready_to_level_up", "skill_advance_count")}


def level_matches(spec: dict, before: dict, after: dict) -> bool:
    """One complete, unbanked promotion or its unchanged omission control."""
    if not _level_identity(spec) or type(spec.get("control")) is not bool:
        return False
    for state, applied in ((before, False), (after, not spec["control"])):
        if not isinstance(state, dict):
            return False
        attrs = state.get("attributes")
        if (
            type(state.get("level")) is not int or state["level"] != spec["from_level"] + int(applied)
            or state.get("ready_to_level_up") is not (not applied)
            or type(state.get("skill_advance_count")) is not int
            or state["skill_advance_count"] != (0 if applied else 10)
            or not isinstance(attrs, dict) or attrs.keys() != spec["attributes"].keys()
            or any(type(attrs[k]) is not int or attrs[k] != v + (spec["gains"].get(k, 0) if applied else 0)
                   for k, v in spec["attributes"].items())
        ):
            return False
    return True


def level_measured(check: dict) -> bool:
    spec = check.get("spec")
    return (
        isinstance(spec, dict) and spec.get("kind") == "level_up" and check.get("passed") is True
        and check.get("activate_delivered") is (not spec.get("control"))
        and all(isinstance(s, str) and re.fullmatch("[a-f0-9]{64}", s)
                for s in (spec.get("save_sha256"), check.get("snapshot_sha256")))
        and spec["save_sha256"] != check["snapshot_sha256"]
        and level_matches(spec, check.get("progression_before"), check.get("progression_after"))
    )


def _reward_identity(spec: dict) -> bool:
    changes = spec.get("changes")
    return (
        isinstance(changes, dict) and changes.keys() == {"0000000F"}
        and type(changes["0000000F"]) is int and 0 < changes["0000000F"] <= 0x7FFFFFFF
        and type(spec.get("settled_frame")) is int and 150 <= spec["settled_frame"] <= 4800
        and spec.get("inputs") == _ACTIVATE and isinstance(spec.get("speaker"), str)
        and re.fullmatch(r"[a-zA-Z0-9+/]{387}=", spec["speaker"]) is not None
    )


def reward_measured(check: dict) -> bool:
    """Require the recorded speaker, automatic closure and a measured payment or omission."""
    spec = check.get("spec")
    if not isinstance(spec, dict) or spec.get("kind") != "greeting_reward" or not _reward_identity(spec):
        return False
    control, at = spec.get("control"), spec.get("action_frame")
    shots = check.get("speaker_shots")
    before, after = check.get("gold_before"), check.get("gold_after")
    return (
        type(control) is bool and type(at) is int and check.get("passed") is True
        and check.get("activate_delivered") is (not control) and check.get("returned_to_game") is True
        and all(isinstance(s, str) and re.fullmatch("[a-f0-9]{64}", s)
                for s in (spec.get("save_sha256"), check.get("snapshot_sha256")))
        and spec["save_sha256"] != check["snapshot_sha256"]
        and isinstance(shots, list)
        and all(type(n) is int and n in (at + 75, at + 130, at + 190) for n in shots)
        and (not shots if control else len(set(shots)) >= 2)
        and type(before) is type(after) is int and before >= 0
        and after - before == (0 if control else spec["changes"]["0000000F"])
        and check.get("changes") == {"0000000F": after - before}
        and type(check["changes"]["0000000F"]) is int
    )


def _keyed_identity(spec: dict) -> bool:
    commands = spec.get("inputs")
    return (
        all(isinstance(s, str) and re.fullmatch("[0-9A-F]{8}", s) and s != "00000000" for s in (
            spec.get("key_id"), spec.get("destination"), spec.get("source"), spec.get("target"),
        ))
        and len({spec[k] for k in ("key_id", "destination", "source", "target")}) == 4
        and isinstance(commands, list) and len(commands) == 5 and commands[:2] == _ACTIVATE
        and isinstance(commands[2], str) and commands[2].startswith("120 ")
        and _MOVE.fullmatch(commands[2][4:]) is not None
        and commands[3:] == ["123 mouse_button 0 down", "126 mouse_button 0 up"]
    )


def keyed_measured(check: dict) -> bool:
    spec = check.get("spec")
    if not isinstance(spec, dict) or spec.get("kind") != "keyed_door" or not _keyed_identity(spec):
        return False
    control = spec.get("control")
    return (
        type(control) is bool and check.get("passed") is True
        and check.get("activate_delivered") is (not control)
        and check.get("confirmation_seen") is (not control)
        and type(check.get("key_count")) is int and check["key_count"] > 0
        and check.get("observed") == spec["source" if control else "destination"]
        and type(check.get("consecutive")) is int and check["consecutive"] >= 10
    )


def _validate_topic(spec: dict) -> None:
    inputs = spec["inputs"]
    move = spec.get("goodbye_move")
    if (
        spec["kind"] != "journal_update" or not isinstance(spec.get("topic"), str)
        or not 1 <= len(spec["topic"].strip()) <= 120 or not spec["topic"].isprintable()
        or not isinstance(spec.get("speaker"), str)
        or not re.fullmatch(r"[a-zA-Z0-9+/]{387}=", spec["speaker"])
        or ("goodbye" in spec and (spec["goodbye"] is not True or not spec.get("control")))
        or type(spec.get("settle_frames")) is not int or not isinstance(move, list) or len(move) != 2
        or any(type(d) is not int or abs(d) > size for d, size in zip(move, (640, 480), strict=True))
        or not all(_MOVE.fullmatch(line.partition(" ")[2]) for line in inputs[2:-2])
        or not inputs[-2].endswith(" mouse_button 0 down") or not inputs[-1].endswith(" mouse_button 0 up")
    ):
        raise ValueError("Invalid dialogue topic")
    at = [int(line.split()[0]) for line in inputs[2:]]
    if (
        at[0] < 75 or at[-2] < 80 or at[-1] - at[-2] != 3 or any(t >= at[-2] for t in at[:-2])
        or not at[-1] < spec["settle_frames"] <= 3200
        or all(abs(d - sum(int(s.split()[j]) for s in inputs[2:-2])) < 6 for j, d in enumerate(move, 2))
    ):
        raise ValueError("Invalid topic timing or overlapping Goodbye")


def validate(spec: dict) -> None:
    """Do not accept arbitrary commands from a journal or an edited scenario."""
    kind, inputs = spec["kind"], spec.get("inputs")
    if (
        not isinstance(inputs, list)
        or not 1 <= len(inputs) <= 240
        or not all(isinstance(x, str) for x in inputs)
    ):
        raise ValueError("Invalid physical inputs")
    if kind == "keyed_door":
        if not _keyed_identity(spec):
            raise ValueError("Invalid keyed door confirmation")
        return
    if kind == "greeting_reward":
        if not _reward_identity(spec):
            raise ValueError("Invalid greeting reward evidence")
        return
    if kind == "dialogue":
        if inputs != _ACTIVATE or not re.fullmatch(r"[a-zA-Z0-9+/]{387}=", spec.get("speaker", "")):
            raise ValueError("Invalid dialogue evidence")
        return
    if kind == "inventory":
        changes = spec.get("changes")
        if (
            not isinstance(changes, dict)
            or not 1 <= len(changes) <= 64
            or any(
                not re.fullmatch("[0-9A-F]{8}", k) or k == "00000000" or type(n) is not int or n == 0
                for k, n in changes.items()
            )
        ):
            raise ValueError("Invalid inventory changes")
    if kind == "journal_update" and not _journal_identity(spec):
        raise ValueError("Invalid journal entry evidence")
    if kind == "skill_book" and not _book_identity(spec):
        raise ValueError("Invalid skill book evidence")
    if kind == "level_up" and not _level_identity(spec):
        raise ValueError("Invalid level-up evidence")
    if kind == "training" and not _training_identity(spec):
        raise ValueError("Invalid paid lesson evidence")
    if kind == "barter":
        if not _barter_identity(spec) or set(spec) != {
            "version", "kind", "control", "action_frame", "source", "target", "position",
            "save_sha256", "inputs", "changes",
        }:
            raise ValueError("Invalid barter evidence")
    if kind in _CLICK_MENU_KINDS:
        input_limit = 168 if kind == "barter" else 84 if kind in ("training", "level_up") else 18
        prefix = _SHEATH_ACTIVATE if kind == "barter" and inputs[:4] == _SHEATH_ACTIVATE else _ACTIVATE
        if inputs[:len(prefix)] != prefix or not 4 <= len(inputs) <= input_limit:
            raise ValueError("Invalid menu input")
        inputs = inputs[len(prefix):]
    held = set()
    clicks = 0
    previous = int(prefix[-1].split()[0]) if kind == "barter" else (
        3 if kind in ("skill_book", "level_up", "journal_update", "training") else -1
    )
    last_frame = 2300 if kind == "barter" else 1600 if kind == "training" else 550
    frame_pattern = r"\d{1,4}" if kind in ("training", "barter") else r"\d{1,3}"
    for line in inputs:
        at, _, action = line.partition(" ")
        if not re.fullmatch(frame_pattern, at) or not previous <= int(at) <= last_frame:
            raise ValueError("Invalid action timing")
        previous = int(at)
        if _MOVE.fullmatch(action):
            continue
        if match := _CLICK.fullmatch(action):
            control = "button"
            clicks += int(match[1] == "down")
        elif kind == "combat" and (match := _KEY.fullmatch(action)):
            control = match[2]
        else:
            raise ValueError("Unexpected probe input")
        if (control in held) == (match[1] == "down"):
            raise ValueError("Unbalanced probe input")
        if match[1] == "down":
            held.add(control)
        else:
            held.remove(control)
    allowed_clicks = {"level_up": (5,), "training": (3, 5), "barter": tuple(range(5, 11))}.get(kind, (1,))
    if held or not clicks or (kind in _CLICK_MENU_KINDS and clicks not in allowed_clicks):
        raise ValueError("Incomplete probe input")
    if any(k in spec for k in ("topic", "goodbye", "goodbye_move", "settle_frames")):
        _validate_topic(spec)


def _snapshot_frame(spec: dict) -> int:
    if spec["kind"] == "journal_update" and "topic" in spec:
        return spec["action_frame"] + spec["settle_frames"] + 180
    if spec["kind"] == "greeting_reward":
        return spec["action_frame"] + spec["settled_frame"] + 180
    return spec["action_frame"] + int(spec["inputs"][-1].split()[0]) + 100


def schedule(spec: dict) -> tuple[list[int], int]:
    at = spec["action_frame"]
    if spec["kind"] == "keyed_door":
        return [at - 18, at + 90, at + 330, at + 420], at + 490
    if spec["kind"] == "dialogue":
        return [at - 18, at + 75, at + 130, at + 190], at + 300
    snap = _snapshot_frame(spec)
    if spec["kind"] == "greeting_reward":
        return [at - 18, at + 75, at + 130, at + 190, snap - 35], snap + 110
    shots = [at - 18, at + 45, snap - 35]
    if spec["kind"] == "barter" and spec["inputs"][:4] == _SHEATH_ACTIVATE:
        shots[1] = at + 135
    if spec["kind"] == "journal_update":
        first = int(spec["inputs"][2].split()[0])
        if first > 70:
            shots.insert(2, at + first - 20)
    if spec["kind"] == "level_up":
        clicks = [int(s.split()[0]) for s in spec["inputs"] if s.endswith("mouse_button 0 down")]
        shots[2:2] = [at + clicks[1] - 8, at + clicks[-1] - 8]
    if spec["kind"] in ("training", "barter"):
        clicks = [int(s.split()[0]) for s in spec["inputs"] if s.endswith("mouse_button 0 down")]
        shots[2:2] = [at + n - 8 for n in clicks]
    if spec["kind"] == "combat":
        first = next(int(line.split()[0]) for line in spec["inputs"] if "mouse_button" in line)
        shots = [at - 18, at + first + 10, snap - 35]
    return shots, snap + 110


def timeline(spec: dict) -> list[str]:
    """Omit the whole menu interaction, or just the attack buttons while retaining the approach."""
    kind, at = spec["kind"], spec["action_frame"]
    events = []
    inputs = spec["inputs"]
    if spec.get("goodbye"):
        # Use a two-frame cursor movement to reach the recorded Goodbye button.
        click = int(inputs[-2].split()[0])
        x, y = spec["goodbye_move"]
        inputs = [
            *inputs[:2], f"{click - 4} mouse_move {x // 2} {y // 2}",
            f"{click - 3} mouse_move {x - x // 2} {y - y // 2}", *inputs[-2:],
        ]
    for line in inputs:
        offset, action = line.split(" ", 1)
        if not interaction_started(spec) and (kind != "combat" or action.startswith("mouse_button")):
            continue
        events.append(f"{at + int(offset)} {action}")
    if kind not in ("dialogue", "keyed_door"):
        snap = _snapshot_frame(spec)
        events.extend([f"{snap} key_down 0x3F", f"{snap + 3} key_up 0x3F"])
    return events


def _input_events(log: str, shim: bool) -> list[tuple[int, str]] | None:
    lines = [line for line in log.splitlines() if line.startswith("IN ")]
    if shim:
        n = len(lines)
        if f"events_delivered={n}/{n} " not in log:
            return None
    else:
        edge = "IN frame=622 btn 0 up"
        if edge not in lines:
            return None
        lines = lines[lines.index(edge) + 1 :]
    events = []
    for line in lines:
        header = r"IN f=\d+ rel=(\d+) (.+)" if shim else r"IN frame=(\d+) (.+)"
        hit = re.fullmatch(header, line)
        if not hit:
            return None
        data = hit[2]
        if m := re.fullmatch(r"kbd dik=(0x[0-9A-Fa-f]+|\d+)(?: sc=\d+)? (down|up)", data):
            action = f"key_{m[2]} 0x{int(m[1], 0):02X}"
        elif m := re.fullmatch(r"mouse dx=(-?\d+) dy=(-?\d+)", data):
            action = f"mouse_move {m[1]} {m[2]}"
        elif m := re.fullmatch(r"btn[= ](\d+)(?: sdl=\d+)? (down|up)", data):
            action = f"mouse_button {m[1]} {m[2]}"
        else:
            return None
        events.append((int(hit[1]), action))
    return events


def delivery_frame(spec: dict, path: Path, shim: bool, frame: int) -> int | None:
    """Validate every event, then anchor an interaction to its first actual device poll."""
    try:
        actual = _input_events(path.read_text(encoding="latin1"), shim)
    except OSError:
        return None
    expected = timeline(spec)
    if actual is None or len(actual) != len(expected):
        return None
    # Align to the actual world anchor. Loading and menu polling can move individual edges.
    want = sorted((int(s.split()[0]) - spec["action_frame"] + frame, s.split(" ", 1)[1]) for s in expected)
    actual.sort()
    if any(a != b or abs(i - j) > 2 for (i, a), (j, b) in zip(want, actual, strict=True)):
        return None
    # Controls or traces with an initial wait can have no input on the reference tick.
    if not interaction_started(spec) or not want or want[0][0] != frame:
        return frame
    return actual[0][0]


def archive_snapshot(spec: dict | None, saves: Path, output: Path) -> Path | None:
    """Keep F5 evidence separate from the ordinary comparison's injected end saves."""
    if not spec or spec["kind"] not in (*_CLICK_MENU_KINDS, "combat", "greeting_reward"):
        return None
    source = saves / "quicksave.ess"
    if not source.is_file():
        return None
    path = output / "probe_after.ess"
    shutil.copyfile(source, path)
    return path


def combat_measured(check: dict) -> bool:
    """Confirm both the saved life states and the claimed replay result, including omissions."""
    spec = check.get("spec") or {}
    control = spec.get("control")
    snapshot = check.get("snapshot_sha256")
    dead = check.get("dead_after")
    return (
        spec.get("kind") == "combat"
        and type(control) is bool
        and check.get("attack_delivered") is (not control)
        and isinstance(snapshot, str)
        and re.fullmatch("[a-f0-9]{64}", snapshot) is not None
        and snapshot != spec.get("save_sha256")
        and check.get("dead_before") is False
        and type(dead) is bool
        and check.get("passed") is (dead != control)
    )


_READING_COUNTERS = ("Books Read", "Skill Books Read", "Skill Increases")
_BOOK_STATS = (*_READING_COUNTERS, "Items Stolen", "Current Bounty", "Largest Bounty")


def _book_credit(path: Path, saved: dict) -> dict:
    """Total the unspent attribute credit across the current and any pending level windows."""
    windows = saved.get("attribute_skill_counts")
    if not windows or any(
        not isinstance(row, dict) or any(type(row.get(k)) is not int or row[k] < 0 for k in ATTRIBUTE_NAMES)
        for row in windows
    ):
        return {}
    stats = records.snapshot(path)
    return {
        **{k: sum(row[k] for row in windows) for k in ATTRIBUTE_NAMES},
        **{k: stats.get(k) for k in _BOOK_STATS},
    }


def _credited_reading(spec: dict, check: dict) -> bool:
    before, after = check.get("credit_before"), check.get("credit_after")
    if not isinstance(before, dict) or not isinstance(after, dict):
        return False
    governed = next(
        (k for k, skills in advancement._GOVERNED_SKILLS.items() if spec["skill"] in skills), None
    )
    if not governed:
        return False
    for key in (*ATTRIBUTE_NAMES, *_BOOK_STATS):
        previous, current = before.get(key), after.get(key)
        expected = int(not spec["control"] and (key == governed or key in _READING_COUNTERS))
        if (
            type(previous) is not int or type(current) is not int
            or previous < 0 or current - previous != expected
        ):
            return False
    return True


def book_start(check: dict) -> tuple:
    """Values that must agree across repeats and engines after book_measured."""
    return (
        check["level_before"], check["skill_before"], check["book_count_before"],
        *(check["credit_before"][k] for k in (*ATTRIBUTE_NAMES, *_BOOK_STATS)),
    )


def book_measured(check: dict) -> bool:
    """Validate the measured rank, book count and input behind a passing book probe."""
    spec = check.get("spec")
    if not isinstance(spec, dict) or spec.get("kind") != "skill_book" or not _book_identity(spec):
        return False
    control = spec.get("control")
    before, after = check.get("skill_before"), check.get("skill_after")
    book_before, book_after = check.get("book_count_before"), check.get("book_count_after")
    seed, saved = spec.get("save_sha256"), check.get("snapshot_sha256")
    level_before, level_after = check.get("level_before"), check.get("level_after")
    return (
        type(control) is bool
        and check.get("passed") is True
        and check.get("activate_delivered") is (not control)
        and check.get("skill") == spec["skill"]
        and check.get("book_base") == spec["book_base"]
        and all(isinstance(value, str) and re.fullmatch(r"[a-f0-9]{64}", value) for value in (seed, saved))
        and seed != saved
        and _same_level(level_before, level_after)
        and all(type(rank) is int and 0 <= rank <= 100 for rank in (before, after))
        and after - before == (0 if control else 1)
        and check.get("other_rank_changes") == {}
        and type(book_before) is int and type(book_after) is int
        and book_before == book_after
        and _credited_reading(spec, check)
    )


def _same_level(before: object, after: object) -> bool:
    return type(before) is int and type(after) is int and before >= 1 and after == before


def _check_book_ranks(spec: dict, seed: Path, after: Path, result: dict) -> str | None:
    """Credit a rank only when both full saved skill sets and the inventory agree."""
    before_save = advancement.snapshot(seed)
    after_save = advancement.snapshot(after)
    previous = before_save.get("skills") or {}
    current = after_save.get("skills") or {}
    skill = spec["skill"]
    result["skill"] = skill
    result["book_base"] = spec["book_base"]
    result["skill_before"] = previous.get(skill)
    result["skill_after"] = current.get(skill)
    result["level_before"] = before_save.get("level")
    result["level_after"] = after_save.get("level")
    result["book_count_before"] = inventory_count(seed, spec["book_base"])
    result["book_count_after"] = inventory_count(after, spec["book_base"])
    if not _same_level(result["level_before"], result["level_after"]):
        return "missing or changed saved level"
    expected_skills = set(SKILL_NAMES)
    if any(
        ranks.keys() != expected_skills
        or any(type(rank) is not int or not 0 <= rank <= 100 for rank in ranks.values())
        for ranks in (previous, current)
    ):
        return "missing or invalid saved skill ranks"
    result["other_rank_changes"] = {
        name: current[name] - previous[name] for name in SKILL_NAMES
        if name != skill and current[name] != previous[name]
    }
    if result["book_count_before"] != result["book_count_after"]:
        return "book inventory changed during the reading probe"
    if current[skill] - previous[skill] != (0 if spec["control"] else 1):
        return "unexpected change to the selected skill rank"
    if result["other_rank_changes"]:
        return "another skill rank changed during the reading probe"
    result["credit_before"] = _book_credit(seed, before_save)
    result["credit_after"] = _book_credit(after, after_save)
    if not _credited_reading(spec, result):
        return "missing or unexpected reading statistics, theft, bounty or attribute credit"
    return None


def _keyed_door(spec: dict, after: list, frame: int, seed: Path) -> dict:
    """Activation alone leaves a confirmation open. Verify the prompt then the actual crossing."""
    control = spec["control"]
    result = {"passed": False}
    if not seed.is_file() or hashlib.sha256(seed.read_bytes()).hexdigest() != spec["save_sha256"]:
        return {**result, "reason": "keyed door seed mismatch"}
    try:
        count = result["key_count"] = inventory_count(seed, spec["key_id"])
    except ValueError as exc:
        return {**result, "reason": f"unreadable key evidence: {exc}"}
    if count < 1:
        return {**result, "reason": "key absent from seed"}
    source, dest = spec["source"], spec["destination"]
    window = {n - frame: sample for n, sample in after}
    if any(i not in window or window[i].cell_id != source for i in range(120)):
        return {**result, "reason": "incomplete source telemetry before confirmation"}
    if any(window[i].mode != (1 if control else 2) for i in range(70, 120)):
        return {**result, "reason": "unexpected confirmation window"}
    result["confirmation_seen"] = not control
    expected = source if control else dest
    streak = peak = 0
    previous = None
    for n, sample in after:
        if sample.cell_id not in ("", "00000000", source, dest):
            return {**result, "reason": "unexpected cell in keyed door replay"}
        if control and (sample.cell_id != source or sample.mode != 1):
            return {**result, "reason": "omission did not remain in gameplay in source"}
        if n >= frame + 123 and sample.mode == 1 and sample.cell_id == expected:
            streak = streak + 1 if previous == n - 1 else 1
            previous = n
            peak = max(peak, streak)
    if peak < 10:
        return {**result, "reason": "missing sustained gameplay after confirmation"}
    return {**result, "observed": expected, "consecutive": peak, "passed": True, "reason": "verified"}


def verify(spec: dict, stream: list, frame: int, *, seed: Path, output: Path, shim: bool) -> dict:
    control = spec["control"]
    result = {}
    if spec["kind"] == "skill_book":
        result.update(skill_before=None, skill_after=None, book_count_before=None, book_count_after=None)

    def reject(reason: str) -> dict:
        return {**result, "passed": False, "reason": reason}

    after = [(n, s) for n, s in stream if n >= frame]
    if spec["kind"] == "keyed_door":
        return _keyed_door(spec, after, frame, seed)
    if not after or any(s.cell_id != spec["source"] for _, s in after):
        return reject("left source cell or missing post-action track")
    reward = spec["kind"] == "greeting_reward"
    if spec["kind"] == "dialogue" or reward:
        menu_frames = {n for n, s in after if s.mode == 2}
        result["menu_samples"] = len(menu_frames)
        # The same entry window applies to both sides. A later tutorial message
        # can interrupt ordinary play. Still check every shot for the speaker.
        observed = {n for n, s in after if s.mode in {1, 2, 3, 4, 5}}
        if not all(n in observed for n in range(frame, frame + 191)):
            return reject("incomplete dialogue telemetry")
        if control:
            if any(n <= frame + 60 for n in menu_frames):
                return reject("dialogue control entered menu mode in the entry window")
        elif not any(all(n + i in menu_frames for i in range(10)) for n in menu_frames if n <= frame + 60):
            return reject("no sustained menu entry after Activate")
        prefix = "vib" if shim else "retail"
        matches = []
        for index in schedule(spec)[0]:
            shot = output / f"{prefix}_f{index:05d}.png"
            if not shot.is_file():
                return reject("missing dialogue screenshot")
            if dialogue_visible(shot, spec["speaker"]):
                if index < spec["action_frame"]:
                    return reject("dialogue was already visible")
                matches.append(index)
        result["speaker_shots"] = matches
        if (control and matches) or (not control and len(matches) < 2):
            return reject("recorded speaker and dialogue layout not confirmed")
        if reward:
            end = frame + _snapshot_frame(spec) - spec["action_frame"]
            timeline = [(n, s.mode) for n, s in after if n <= end]
            if len(timeline) != end - frame + 1 or any(
                n != frame + i or mode not in (1, 2, 4, 5) for i, (n, mode) in enumerate(timeline)
            ):
                return reject("incomplete greeting telemetry")
            # Both engines can enter through mode 5 and return through mode 4.
            # Allow those transitions only next to the one sustained dialogue, followed
            # by gameplay through the final screenshot and the save. Omission stays in game.
            sequence = "".join(str(mode) for _, mode in timeline)
            if not re.fullmatch(r"1+" if control else r"1*5*2{10,}4*1{36,}", sequence):
                return reject("unexpected menu or missing automatic dialogue closure")
            if any(index >= spec["action_frame"] + 191 for index in matches):
                return reject("dialogue still visible after greeting")
            result["returned_to_game"] = True
    if spec["kind"] != "dialogue":
        path = output / "probe_after.ess"
        if not path.is_file():
            return reject("missing post-action quicksave")
        result["snapshot_sha256"] = hashlib.sha256(path.read_bytes()).hexdigest()
        if result["snapshot_sha256"] == spec["save_sha256"]:
            return reject("unchanged checkpoint bytes")
        if not seed.is_file() or hashlib.sha256(seed.read_bytes()).hexdigest() != spec["save_sha256"]:
            return reject("checkpoint digest mismatch")
        try:
            if reward:
                old = result["gold_before"] = inventory_count(seed, "0000000F")
                new = result["gold_after"] = inventory_count(path, "0000000F")
                result["changes"] = {"0000000F": new - old}
                if new - old != (0 if control else spec["changes"]["0000000F"]):
                    return reject("unexpected saved greeting payment")
            elif spec["kind"] == "inventory":
                if (any(s.mode == 2 for n, s in after if n < frame + 65)) == control:
                    return reject("unexpected transfer menu state")
                changes = {k: inventory_count(path, k) - inventory_count(seed, k) for k in spec["changes"]}
                result["changes"] = changes
                if any(n != (0 if control else spec["changes"][k]) for k, n in changes.items()):
                    return reject("unexpected inventory delta")
            elif spec["kind"] == "journal_update":
                window = {n: sample.mode for n, sample in after}
                click = next(int(s.split()[0]) for s in spec["inputs"] if s.endswith("mouse_button 0 down"))
                # Retail's first post-input sample is one frame later than its trigger.
                click_frame = frame + click - int(not shim)
                entry_window = range(frame, click_frame)
                snap_frame = frame + _snapshot_frame(spec) - spec["action_frame"]
                if any(window.get(n) not in (1, 2, 3, 4, 5) for n in entry_window):
                    return reject("incomplete journal menu telemetry")
                result["menu_seen"] = any(window[n] == 2 for n in entry_window)
                result["returned_to_game"] = window.get(snap_frame) == 1
                active = interaction_started(spec)
                if (result["menu_seen"] != active or not result["returned_to_game"]
                        or (active and window[click_frame - 1] != 2)):
                    return reject("unexpected journal menu state")
                quest = int(spec["quest"], 16)
                entries = []
                for field, save, digest in (
                    ("journal_before", seed, spec["save_sha256"]),
                    ("journal_after", path, result["snapshot_sha256"]),
                ):
                    journal = quest_log.snapshot(save, expected_sha256=digest)
                    if journal:
                        entries.append(journal.entries)
                    result[field] = None if journal is None else [
                        [spec["quest"], stage, entry]
                        for form, stage, entry in journal.entries if form == quest
                    ]
                if not _journal_matches(spec, result["journal_before"], result["journal_after"]):
                    return reject("missing, repeated or unexpected saved journal entry")
                if "topic" in spec:
                    expected = () if control else ((quest, spec["stage"], spec["entry"]),)
                    if len(entries) != 2 or entries[1] != expected + entries[0]:
                        return reject("other journal changes in topic probe")
                    result["journal_isolated"] = True
                    if inventory_counts(seed) != inventory_counts(path):
                        return reject("unexpected inventory change in topic probe")
                    result["inventory_unchanged"] = True
                    prefix = "vib" if shim else "retail"
                    index = spec["action_frame"] + int(spec["inputs"][2].split()[0]) - 20
                    shot = output / f"{prefix}_f{index:05d}.png"
                    if not shot.is_file():
                        return reject("missing topic screenshot")
                    result["speaker_seen"] = dialogue_visible(shot, spec["speaker"])
                    if result["speaker_seen"] != active:
                        return reject("unexpected speaker before topic click")
            elif spec["kind"] == "barter":
                snap_frame = frame + _snapshot_frame(spec) - spec["action_frame"]
                observed = [(n, s.mode) for n, s in after if n <= snap_frame]
                if len(observed) != snap_frame - frame + 1 or any(
                    n != frame + i for i, (n, _) in enumerate(observed)
                ):
                    return reject("incomplete or ambiguous barter telemetry")
                window = dict(observed)
                activate_at = 90 if spec["inputs"][:4] == _SHEATH_ACTIVATE else 0
                sequence = "".join(str(mode) for _, mode in observed)
                if not re.fullmatch(r"1+" if control else r"1*5*2{10,}4*1{36,}", sequence):
                    return reject("unexpected barter menu sequence")
                if not control and (
                    any(window[n] != 1 for n in range(frame, frame + activate_at))
                    or not any(window[n] == 2 for n in range(frame + activate_at, frame + activate_at + 65))
                ):
                    return reject("barter menu did not follow Activate")
                result["menu_seen"] = not control
                result["returned_to_game"] = True
                clicks = [int(s.split()[0]) for s in spec["inputs"] if s.endswith("mouse_button 0 down")]
                if not control and any(window.get(frame + click - 3) != 2 for click in clicks):
                    return reject("barter click was not preceded by a menu")
                # The state stream proves menu timing, not the label of the button.
                result["menu_clicks"] = 0 if control else len(clicks)
                result["inventory_before"] = inventory_counts(seed)
                result["inventory_after"] = inventory_counts(path)
                old, new = result["inventory_before"], result["inventory_after"]
                result["changes"] = {
                    k: new.get(k, 0) - old.get(k, 0) for k in old.keys() | new.keys()
                    if new.get(k, 0) != old.get(k, 0)
                }
                if not _barter_matches(spec, result):
                    return reject("unexpected saved barter exchange")
            elif spec["kind"] == "training":
                window = {n: sample.mode for n, sample in after}
                snap_frame = frame + _snapshot_frame(spec) - spec["action_frame"]
                if any(window.get(n) not in (1, 2, 3, 4, 5) for n in range(frame, snap_frame + 1)):
                    return reject("incomplete paid lesson telemetry")
                result["menu_seen"] = any(window[n] == 2 for n in range(frame, frame + 65))
                result["returned_to_game"] = window[snap_frame] == 1
                if result["menu_seen"] == control or not result["returned_to_game"]:
                    return reject("unexpected paid lesson menu state")
                if control and any(window[n] != 1 for n in range(frame, snap_frame + 1)):
                    return reject("paid lesson omission did not remain in gameplay")
                if not control:
                    clicks = [int(s.split()[0]) for s in spec["inputs"] if s.endswith("mouse_button 0 down")]
                    if any(window.get(frame + click - 3) != 2 for click in clicks):
                        return reject("paid lesson click was not preceded by a menu")
                for suffix, save in (("before", seed), ("after", path)):
                    result[f"progression_{suffix}"] = _lesson_state(save)
                old_inventory, new_inventory = inventory_counts(seed), inventory_counts(path)
                result["gold_before"] = old_inventory.pop("0000000F", 0)
                result["gold_after"] = new_inventory.pop("0000000F", 0)
                tracked = set(spec["tracked_items"])
                changes = {}
                for item in sorted(old_inventory.keys() | new_inventory.keys() | tracked):
                    delta = new_inventory.get(item, 0) - old_inventory.get(item, 0)
                    if delta or item in tracked:
                        changes[item] = delta
                result["inventory_changes"] = changes
                if not _training_matches(spec, result):
                    return reject("missing or unexpected lesson skill, counters, class, level or inventory")
            elif spec["kind"] in ("skill_book", "level_up"):
                window = {n: s.mode for n, s in after}
                through_snapshot = _snapshot_frame(spec) - spec["action_frame"]
                level = spec["kind"] == "level_up"
                if any(n not in window for n in range(frame, frame + through_snapshot + 1)):
                    return reject("incomplete level telemetry" if level else "incomplete reading telemetry")
                entered_menu = any(window[n] == 2 for n in range(frame, frame + 65))
                if entered_menu == control or window[frame + through_snapshot] != 1:
                    return reject("unexpected sleep menu state" if level else "unexpected reading menu state")
                if level:
                    if any(window[n] == 2 for n in range(frame + 140, frame + through_snapshot)) == control:
                        return reject("unexpected level-up menu state")
                    before_save = result["progression_before"] = level_state(advancement.snapshot(seed))
                    after_save = result["progression_after"] = level_state(advancement.snapshot(path))
                    if not level_matches(spec, before_save, after_save):
                        return reject("unexpected saved level, readiness, major count or attribute gains")
                elif reason := _check_book_ranks(spec, seed, path, result):
                    return reject(reason)
            else:
                if any(s.mode != 1 for n, s in after):
                    return reject("combat interrupted by a menu")
                through_snapshot = _snapshot_frame(spec) - spec["action_frame"]
                observed = {n for n, _ in after}
                if any(n not in observed for n in range(frame, frame + through_snapshot + 1)):
                    return reject("incomplete combat telemetry")
                result["dead_before"] = actor_dead(seed, spec["target"])
                result["dead_after"] = actor_dead(path, spec["target"])
                if result["dead_before"] or result["dead_after"] == control:
                    return reject("target life state did not match the experimental condition")
        except ValueError as exc:
            return reject(f"unreadable save evidence: {exc}")
    return {**result, "passed": True, "reason": "verified"}
