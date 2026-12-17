"""Select short, state-changing interactions from independently audited play sessions."""

from __future__ import annotations

import math
import re
from collections import defaultdict
from pathlib import Path
from typing import Any

from PIL import Image

from vibqa import probe_effects
from vibqa.compare.ess_diff import SKILL_NAMES, parse_ess
from vibqa.play import advancement, checkpoints, continuation_audit, quest_log, store, v3
from vibqa.play.breadcrumb_audit import load_attempt
from vibqa.play.judge import _physical_activate, _physical_sample, _sample_valid
from vibqa.probe_saves import inventory_count, inventory_counts

_FORM_ID = re.compile(r"(?:0x)?([0-9a-f]{1,8})", re.IGNORECASE)
_HASH = re.compile(r"[0-9a-f]{64}")
_DOOR_FORM_TYPE = 24
_KEY_FORM_TYPE = 39
_GOLD = "0000000F"
_NO_INPUT = dict.fromkeys(
    ("key_down", "key_up", "mouse_dx", "mouse_dy", "btn_down", "btn_up", "forced_release"), 0,
)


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


def _neutral_wait(row: dict, phase: str = "checkpoint") -> bool:
    return (
        row.get("actor") == "harness"
        and row.get("phase") == phase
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


def _menu_click(click: dict, model: dict, offset: int = 65, *, first: int | None = None) -> list[str] | None:
    if (
        not _physical_sample(click)
        or click["actor"] != "skill"
        or click["phase"] != "menu_select"
        or click["action"].get("kind") != "click"
        or click["result"]["stop_reason"] != "menu_closed"
        or model["actor"] != "model"
        or model["action"]["type"] != "menu_select"
        or model["result"].get("skill_turns") != [click["turn"] if first is None else first, click["turn"]]
        or model["after"] != click["after"]
    ):
        return None
    return _relative_click(click, offset)


def _relative_click(click: dict, offset: int) -> list[str] | None:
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
    return [f"{offset + int(line.split()[0])} {line.split(' ', 1)[1]}" for line in events]


def _sleep(turns: list[dict], i: int, case: dict) -> dict | None:
    """Recognize Rest, three distinct increases and Exit, allowing neutral menu settling."""
    start = turns[i]
    shown = (start.get("model_obs") or {}).get("target") or {}
    if (
        start["before"]["target"].get("form_type") != 32 or shown.get("type") != "FURN"
        or _form_id(shown.get("ref")) != case["target"]
        or start["before"].get("crime_warning") is not False or shown.get("crime_warning") is not False
    ):
        return None
    gains: dict[str, int] = {}
    inputs = list(case["inputs"])
    # Retail can resume polling at +307 after sleep. Keep the first selection
    # clear of that loading transition while preserving the recorded clicks.
    offsets = (65, 360, 405, 450, 495)
    step = 0
    first = i + 1
    for j in range(i + 1, min(i + 30, len(turns) - 1)):
        if j < first:  # The verified model summary duplicates the physical click.
            continue
        row = turns[j]
        if not _physical_sample(row) or row["after"]["cell_id"] != start["before"]["cell_id"]:
            return None
        action = row["action"]
        if step == 1 and row["actor"] == "model" and action["type"] == "wait":
            if row["compiled"].splitlines()[3:-1] or any(row["result"]["delivered"].values()):
                return None
            first = j + 1
            continue
        if row["actor"] != "skill" or row["phase"] != "menu_select":
            return None
        kind = action.get("kind")
        delivered = {k: v for k, v in row["result"]["delivered"].items() if v}
        if kind == "resolve_cursor" and step == 0 and j == i + 1:
            if (
                row["compiled"].splitlines()[3:-1] != ["0 mouse_move 1 1"]
                or delivered != {"mouse_dx": 1, "mouse_dy": 1}
            ):
                return None
            inputs.append("58 mouse_move 1 1")
            continue
        if (
            kind == "settle_level_menu" and step == 1
            and not delivered and not row["compiled"].splitlines()[3:-1]
        ):
            continue
        if kind != "click" or row["before"]["top_menu"] != (1012 if step == 0 else 1027):
            return None
        events = _relative_click(row, offsets[step])
        model = turns[j + 1]
        if (
            not events or model.get("actor") != "model" or model["action"].get("type") != "menu_select"
            or model["result"].get("skill_turns") != [first, j] or model["after"] != row["after"]
            or model["result"].get("stop_reason") != "clicked"
        ):
            return None
        menu = (model.get("model_obs") or {}).get("menu") or {}
        options = menu.get("options", [])
        option = next((o for o in options if o.get("i") == model["action"].get("option")), {})
        inputs.extend(events)
        if step == 0:
            if menu.get("kind") != "sleep_wait" or option.get("label") != "Rest":
                return None
        elif menu.get("kind") != "level_up":
            return None
        elif step < 4:
            name = option.get("attribute")
            if not name or name in gains or option.get("selected") is not False:
                return None
            gains[name] = option.get("bonus")
        else:
            chosen = {o.get("attribute"): o.get("bonus") for o in options if o.get("selected") is True}
            if (
                chosen != gains or option.get("label") != "Exit" or row["after"]["mode"] != 1
                or row["after"]["top_menu"] != 0 or row["result"]["stop_reason"] != "menu_closed"
            ):
                return None
            return {**case, "kind": "level_up", "gains": gains, "inputs": inputs,
                    "turn": j, "seq": row["seq"], "model_turn": model["model_turn"]}
        step += 1
        first = j + 2
    return None


def _book_base(row: dict) -> str | None:
    before = row["before"]
    target = before.get("target") or {}
    shown = (row.get("model_obs") or {}).get("target") or {}
    warning = before.get("crime_warning")
    ref = _form_id(target.get("ref"))
    if (
        target.get("form_type") == 21 and shown.get("type") == "BOOK"
        # An ownership warning bars taking the book, not reading it and choosing Exit.
        and type(warning) is bool and shown.get("crime_warning") is warning
        and ref is not None and _form_id(shown.get("ref")) == ref
        and _inventory(before) is not None
    ):
        return _form_id(target.get("base"))
    return None


def _book_exit_key(case: dict, folder: Path, row: dict, result: dict) -> tuple | None:
    """Only reuse an observed Exit for this exact copy, executable and capture layout."""
    exe = (result.get("run") or {}).get("exe_sha256")
    frame = row.get("frame")
    if not isinstance(exe, str) or not _HASH.fullmatch(exe) or frame != f"frames/t{row['seq'] + 1:04d}.png":
        return None
    try:
        with Image.open(folder / frame) as capture:
            if capture.size != (640, 480):
                return None
    except OSError:
        return None
    return (exe, case["source"], case["target"], case["book_base"], case["label"])


def _book_exits(turns: list[dict], folder: Path, result: dict) -> dict:
    """The gate can sample a transition instead of the page. Learn only the closing click here."""
    exits = {}
    for i, row in enumerate(turns):
        if (
            row.get("actor") != "model" or row.get("phase") != "play"
            or row.get("action", {}).get("type") != "activate"
            or row.get("after", {}).get("top_menu") != 1026
            or not _sample_valid(row["before"]) or row["before"].get("mode") != 1
        ):
            continue
        case = _activated_menu(turns, i, folder)
        if not case or case["kind"] != "skill_book":
            continue
        key = _book_exit_key(case, folder, row, result)
        if not key:
            continue
        click = turns[i + 1]
        cursor = row["after"].get("cursor")
        menu = v3.menu_of(row["after"], clean=True) or {}
        option = turns[i + 2]["action"]["option"]
        point = next((o.get("_px") for o in menu.get("options", []) if o["i"] == option), None)
        delivered = click["result"]["delivered"]
        if not _pose(cursor, 2) or not _pose(point, 2) or any(
            abs(cursor[j] + delivered.get(axis, 0) - point[j]) > 2
            for j, axis in enumerate(("mouse_dx", "mouse_dy"))
        ):
            continue
        source = dict(session_id=folder.name, turn=case["turn"], model_turn=case["model_turn"])
        exits.setdefault(key, (case["inputs"][2:], source))
    return exits


def _complete_inventory(obs: dict) -> dict[str, int] | None:
    if (obs.get("possessions") or {}).get("items_complete") is not True:
        return None
    return _inventory(obs)


def _greeting_reward(turns: list[dict], start: int, i: int, case: dict) -> dict | None:
    """Read a payment on dialogue entry, followed only by audited input-free samples."""
    activation = turns[i]
    initial, opened = activation["before"], activation["after"]
    prior, paid = _complete_inventory(initial), _complete_inventory(opened)
    if activation.get("phase") != "play" or prior is None or paid is None:
        return None
    changes = {k: paid.get(k, 0) - prior.get(k, 0) for k in prior.keys() | paid.keys()}
    gold = changes.pop(_GOLD, 0)
    if (
        gold <= 0 or any(changes.values()) or opened.get("fade_lock") != 0
        or not _pose(opened.get("pos"), 3) or opened["pos"][:2] != initial["pos"][:2]
    ):
        return None

    previous = turns[start]["before"]
    for step in turns[start:i]:
        if step.get("before") != previous or (
            step is not turns[start] and (not _neutral_wait(step) or step["result"]["delivered"] != _NO_INPUT)
        ):
            return None
        for obs in (previous, step["after"]):
            # Allow vertical settling after a stop while requiring the same exact pick, view and XY.
            if (
                not _pose(obs.get("pos"), 3) or obs["pos"][:2] != initial["pos"][:2]
                or abs(obs["pos"][2] - initial["pos"][2]) > 16
                or not _same_aim(obs, {**initial, "pos": obs["pos"]})
                or _complete_inventory(obs) != prior
            ):
                return None
        previous = step["after"]
    if initial != previous:
        return None

    previous = opened
    closed_at = None
    for index in range(i + 1, len(turns)):
        step = turns[index]
        obs, action = step.get("after") or {}, step.get("action") or {}
        if step.get("before") != previous:
            return None
        if (
            closed_at is None and step.get("seq") is None and step.get("actor") == "model"
            and step.get("phase") == "play" and action == {"type": "listen"} and obs == previous
            and step.get("compiled") is None and (step.get("result") or {}).get("skill_turns") == []
            and not (step.get("result") or {}).get("delivered")
        ):
            continue
        if closed_at is None:
            if (
                step.get("actor") != "skill" or step.get("phase") != "dialogue"
                or action != {"type": "skill_step", "kind": "dialogue"} or not _physical_sample(step)
                or not re.fullmatch(r"turn \d+\nframes \d+\nstop_on_target 0\nend\n", step["compiled"])
                or step["result"]["delivered"] != _NO_INPUT
            ):
                return None
        elif not _neutral_wait(step, "settle") or step["result"]["delivered"] != _NO_INPUT:
            return None
        if (
            not _sample_valid(obs) or obs.get("cell_id") != initial["cell_id"]
            or not _pose(obs.get("pos"), 3) or obs["pos"][:2] != initial["pos"][:2]
            or _complete_inventory(obs) != paid
        ):
            return None
        elapsed = obs["frame"] - initial["frame"]
        if elapsed > 4800:
            return None
        if obs.get("mode") == 1 and obs.get("top_menu") == 0:
            if closed_at is None:
                if step["result"].get("stop_reason") != "menu_closed" or elapsed < 150:
                    return None
                closed_at = elapsed
            if obs.get("fade_lock") == 0:
                return {
                    **case, "kind": "greeting_reward", "changes": {_GOLD: gold}, "settled_frame": closed_at,
                }
        elif closed_at is not None or (
            obs.get("mode"), obs.get("top_menu"), obs.get("fade_lock")
        ) != (2, 1009, 0):
            return None
        previous = obs
    return None


def _lesson_quote(menu: dict) -> tuple[str, int, int] | None:
    """Read the sole skill and posted cost in a live trainer menu."""
    if menu.get("kind") != "training":
        return None
    lines = menu.get("text") or []
    skills = [name for name in lines if name in SKILL_NAMES]
    costs = [int(m[1]) for s in lines if (m := re.fullmatch(r"Cost: ([1-9]\d*)", s))]
    gold = [int(m[1]) for s in lines if (m := re.fullmatch(r"Your Gold: (\d+)", s))]
    if len(skills) == len(costs) == len(gold) == 1 and costs[0] <= gold[0]:
        return skills[0], costs[0], gold[0]
    return None


def _training(turns: list[dict], i: int, case: dict) -> dict | None:
    """One lesson, optionally preceded by a price check. Retain all of the actual clicks."""
    start = turns[i]
    prior = _complete_inventory(start["before"])
    previous = start["after"]
    if not prior or not prior.get(_GOLD) or _complete_inventory(previous) != prior:
        return None
    inputs = list(case["inputs"])
    paid = None
    j = i + 1
    while j < len(turns) and turns[j].get("phase") == "dialogue":
        row = turns[j]
        if (
            row.get("actor") != "skill" or row.get("before") != previous or not _physical_sample(row)
            or row["result"].get("delivered") != _NO_INPUT or row["after"].get("top_menu") != 1009
            or row["after"].get("cell_id") != previous["cell_id"]
            or _complete_inventory(row["after"]) != prior
        ):
            return None
        previous = row["after"]
        j += 1
    if previous["frame"] - start["before"]["frame"] >= 560:
        return None
    for index in range(5):
        while j < len(turns) and turns[j].get("seq") is None:
            query = turns[j]
            if (
                query.get("actor") != "model" or query["action"].get("type") != "consult"
                or query.get("before") != previous or query.get("after") != previous
                or query.get("compiled") or query["result"].get("skill_turns") != []
            ):
                return None
            j += 1
        if j + 1 >= len(turns):
            return None
        first = j
        if not index and turns[j]["action"].get("kind") == "resolve_cursor":
            move = turns[j]
            if (
                j + 2 >= len(turns) or move.get("actor") != "skill" or move["phase"] != "menu_select"
                or move["before"] != previous or not _physical_sample(move)
                or move["compiled"].splitlines()[3:-1] != ["0 mouse_move 1 1"]
                or move["result"]["delivered"] != {**_NO_INPUT, "mouse_dx": 1, "mouse_dy": 1}
                or move["after"].get("top_menu") != 1009 or _complete_inventory(move["after"]) != prior
            ):
                return None
            inputs.append("585 mouse_move 1 1")
            previous = move["after"]
            j += 1
        click, model = turns[j:j + 2]
        after = click["after"]
        if (
            not _physical_sample(click) or click["actor"] != "skill" or click["phase"] != "menu_select"
            or click["before"] != previous or click["action"].get("kind") != "click"
            or click["result"].get("stop_reason") not in ("completed", "menu_closed")
            or after.get("cell_id") != start["before"]["cell_id"] or not _sample_valid(after)
            or model["actor"] != "model" or model["action"].get("type") != "menu_select"
            or model.get("seq") is not None or model["result"].get("skill_turns") != [first, j]
            or model["before"] != turns[first]["before"] or model["after"] != after
            or not (events := _relative_click(click, 600 + 160 * index))
        ):
            return None
        inputs.extend(events)
        menu = v3.menu_of(previous, width=640, height=480, clean=True) or {}
        choice = model["action"].get("option")
        labels = [o["label"] for o in menu.get("options", []) if o["i"] == choice]
        if type(choice) is not int or len(labels) != 1:
            return None
        if paid:
            if (
                previous.get("top_menu") != 1009 or labels != ["Goodbye"]
                or (after.get("mode"), after.get("top_menu")) != (1, 0)
                or _complete_inventory(after) != prior
            ):
                return None
            return {
                **case, "kind": "training", "inputs": inputs, "skill": paid[0], "cost": paid[1],
                "tracked_items": sorted(prior.keys() - {_GOLD}), "turn": j, "seq": click["seq"],
                "model_turn": model["model_turn"], "_activation": i,
            }
        if previous.get("top_menu") == 1009 and labels == ["Training"]:
            if after.get("top_menu") != 1028:
                return None
        elif previous.get("top_menu") == 1028 and after.get("top_menu") == 1009:
            if labels == ["Training"]:
                paid = _lesson_quote(menu)
                if not paid or paid[2] != prior[_GOLD]:
                    return None
                prior[_GOLD] -= paid[1]
                if not prior[_GOLD]:
                    del prior[_GOLD]
            elif labels != ["Exit"] or index != 1:
                return None
        else:
            return None
        if after.get("mode") != 2 or _complete_inventory(after) != prior:
            return None
        previous = after
        j += 2
    return None


def _menu_interaction(
    turns: list[dict], saved_turn: int, folder: Path, *, greeting_start: int | None = None,
) -> dict | None:
    saved = turns[saved_turn]["after"]
    i = saved_turn + 1
    while i < len(turns) and turns[i].get("seq") is None and turns[i].get("after") == saved:
        i += 1
    if i >= len(turns):
        return None
    if not _same_aim(turns[i].get("before") or {}, saved):
        return None
    case = _activated_menu(turns, i, folder)
    if greeting_start is not None and case and case["kind"] == "dialogue":
        return _greeting_reward(turns, greeting_start, i, case) or case
    return case


def _activated_menu(turns: list[dict], i: int, folder: Path) -> dict | None:
    row = turns[i]
    if row.get("actor") != "model" or not _physical_activate(row):
        return None
    before, after = row["before"], row["after"]
    target = before.get("target") or {}
    ref, source = _form_id(target.get("ref")), _form_id(before.get("cell_id"))
    if (
        not ref
        or not source
        or not _sample_valid(after)
        or after["cell_id"] != before["cell_id"]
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
        "position": before["pos"],
        "label": label.get("name") if _form_id(label.get("ref")) == ref and label.get("name") else ref,
        "inputs": ["0 key_down 0x39", "3 key_up 0x39"],
        "turn": row["turn"],
        "seq": row["seq"],
        "model_turn": row["model_turn"],
    }
    if after.get("mode") != 2:
        if (
            after.get("mode") == 1 and after.get("fade_lock") == 1 and after.get("top_menu") == 0
            and (base := _book_base(row)) and _inventory(before) == _inventory(after)
        ):
            return {**case, "kind": "skill_book", "book_base": base}
        return None
    if after.get("top_menu") == 1012:
        return _sleep(turns, i, case)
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
    if after.get("top_menu") not in (1008, 1001, 1026, 1011) or i + 2 >= len(turns):
        return None
    j = i + 1
    opened = after
    if after["top_menu"] == 1011 and turns[j]["action"].get("kind") == "resolve_cursor":
        settle = turns[j]
        if (
            j + 2 >= len(turns) or not _physical_sample(settle)
            or settle["actor"] != "skill" or settle["phase"] != "menu_select"
            or settle["before"] != after or settle["after"].get("cell_id") != before["cell_id"]
            or settle["compiled"].splitlines()[3:-1] != ["0 mouse_move 1 1"]
            or {k: v for k, v in settle["result"]["delivered"].items() if v} != {"mouse_dx": 1, "mouse_dy": 1}
            or v3.quest_popup(settle["after"]) != v3.quest_popup(after)
        ):
            return None
        j += 1
        opened = settle["after"]
    click, model = turns[j : j + 2]
    # A scripted quest popup can arrive seconds after the activation on both engines.
    offset = 300 if after["top_menu"] == 1011 else 65
    events = _menu_click(click, model, offset, first=turns[i + 1]["turn"])
    end = click.get("after") or {}
    if (
        not events
        or end.get("mode") != 1
        or end.get("top_menu") != 0
        or end.get("cell_id") != before["cell_id"]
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
    if after["top_menu"] == 1011:
        popup = v3.quest_popup(after)
        menu = v3.menu_of(opened, clean=True) or {}
        choice = model["action"].get("option")
        if (
            changes or target.get("form_type") != 18 or not _form_id(target.get("base"))
            or label.get("type") != "ACTI" or _form_id(label.get("ref")) != ref
            or label.get("crime_warning") is not False or before.get("crime_warning") is not False
            or not popup.get("qadd_quest_name") or not popup.get("map_item_body")
            or popup.get("qadd_quest_message") != "Quest updated"
            or click.get("before") != opened or type(choice) is not int
            or not any(o["i"] == choice and o["label"] == "Continue" for o in menu.get("options", []))
        ):
            return None
        if j != i + 1:
            events.insert(0, f"{offset - 7} mouse_move 1 1")
        return {
            **case, "kind": "journal_update", "quest_title": popup["qadd_quest_name"],
            "inputs": case["inputs"] + events, "turn": click["turn"], "seq": click["seq"],
            "model_turn": model["model_turn"],
        }
    if after["top_menu"] == 1026:
        base = _book_base(row)
        menu = v3.menu_of(after, clean=True) or {}
        choice = model["action"].get("option")
        if (
            changes or not base
            or click.get("before") != after or type(choice) is not int
            or not any(o["i"] == choice and o["label"] == "Exit" for o in menu.get("options", []))
        ):
            return None
        return {
            **case, "kind": "skill_book", "book_base": base, "inputs": case["inputs"] + events,
            "turn": click["turn"], "seq": click["seq"], "model_turn": model["model_turn"],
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


def _keyed_aim(turns: list[dict], start: int, initial: dict) -> int:
    """Skip read-only surveys and an audited, stationary go_to confirmation."""
    previous = initial
    i = start
    while i < len(turns):
        row = turns[i]
        action, result = row.get("action") or {}, row.get("result") or {}
        if row.get("before") != previous:
            break
        if (
            row.get("seq") is None and row.get("actor") == "model" and row.get("phase") == "play"
            and action.get("type") == "survey" and result.get("skill_turns") == []
            and not result.get("delivered") and row.get("compiled") is None and row.get("after") == previous
        ):
            i += 1
            continue
        if i + 1 >= len(turns):
            break
        wrapper = turns[i + 1]
        target = _form_id((initial.get("target") or {}).get("ref"))
        if not (
            row.get("actor") == "skill" and row.get("phase") == "go_to"
            and action == {"type": "skill_step", "kind": "confirm"} and _physical_sample(row)
            and re.fullmatch(r"turn \d+\nframes \d+\nstop_on_target 0\nend\n", row["compiled"])
            and result["delivered"] == _NO_INPUT and _same_aim(row["after"], initial)
            and wrapper.get("actor") == "model" and wrapper.get("phase") == "play"
            and wrapper.get("seq") is None and wrapper.get("compiled") is None
            and wrapper.get("action") == {"type": "go_to", "ref": target}
            and wrapper.get("before") == previous and wrapper.get("after") == row["after"]
            and (wrapper.get("result") or {}).get("skill_turns") == [row["turn"], row["turn"]]
            and (wrapper.get("result") or {}).get("stop_reason") == "arrived"
            and not (wrapper.get("result") or {}).get("delivered")
        ):
            break
        previous = row["after"]
        i += 2
    return i


def _keyed_door(turns: list[dict], start: int, initial: dict) -> tuple[dict, int] | None:
    """Observe a key-specific message, its only confirmation and the ensuing uncontested transition."""
    target = initial.get("target") or {}
    ref, source = _form_id(target.get("ref")), _form_id(initial.get("cell_id"))
    if (
        not ref or not source or target.get("form_type") != _DOOR_FORM_TYPE
        or not _pose(initial.get("pos"), 3) or not _pose(initial.get("rot"), 2)
        or not _same_aim(initial, initial)
    ):
        return None
    i = _keyed_aim(turns, start, initial)
    if i + 3 >= len(turns):
        return None
    row, click, model = turns[i:i + 3]
    before, opened = row.get("before") or {}, row.get("after") or {}
    view = row.get("model_obs") or {}
    shown, key = view.get("target") or {}, view.get("mapped_lock_key") or {}
    key_id, key_name = _form_id(key.get("id")), key.get("name")
    possessions = before.get("possessions") or {}
    counts = _complete_inventory(before)
    if (
        row.get("actor") != "model" or row.get("phase") != "play" or not _physical_activate(row)
        or not _same_aim(before, initial) or (i > start and before != turns[i - 1]["after"])
        or (i == start and before != initial) or row["result"].get("stop_reason") != "menu_opened"
        or row["compiled"].splitlines()[3:5] != ["0 key_down 0x39", "3 key_up 0x39"]
        or {k: v for k, v in row["result"]["delivered"].items() if v}
        not in ({"key_down": 1, "forced_release": 1}, {"key_down": 1, "key_up": 1})
        or _form_id(shown.get("ref")) != ref or shown.get("type") != "DOOR"
        or counts is None or not key_id or counts.get(key_id, 0) <= 0 or key.get("carried") is not True
        or not isinstance(key_name, str) or not key_name.strip()
        or any(_form_id(item.get("id")) == key_id and item.get("ft") != _KEY_FORM_TYPE
               for item in possessions["items"])
        or not _sample_valid(opened) or opened.get("cell_id") != before["cell_id"]
        or (opened.get("mode"), opened.get("top_menu"), opened.get("fade_lock")) != (2, 1001, 0)
    ):
        return None
    expected = {
        "kind": "message", "text": [f"Door opened with {key_name}."], "options": [{"i": 0, "label": "Ok"}],
    }
    sampled = v3.menu_of(opened, clean=True) or {}
    sampled_options = [{"i": opt.get("i"), "label": opt.get("label")} for opt in sampled.get("options", [])]
    if (
        sampled.get("kind") != expected["kind"] or sampled.get("text") != expected["text"]
        or sampled_options != expected["options"]
        or (model.get("model_obs") or {}).get("menu") != expected
        or model.get("action") != {"type": "menu_select", "option": 0}
        or click.get("before") != opened or model.get("before") != opened
        or model.get("phase") != "play" or model.get("seq") is not None or model.get("compiled") is not None
        or (model.get("result") or {}).get("delivered")
    ):
        return None
    # Leave a fixed allowance for loading the message and preserve the measured cursor movement.
    events = _menu_click(click, model, offset=120)
    closed = click.get("after") or {}
    if (
        not events or len(events) != 3 or not re.fullmatch(r"120 mouse_move -?\d{1,4} -?\d{1,4}", events[0])
        or events[1:] != ["123 mouse_button 0 down", "126 mouse_button 0 up"]
        or not _sample_valid(closed) or closed.get("cell_id") != before["cell_id"]
        or (closed.get("mode"), closed.get("top_menu")) != (1, 0)
    ):
        return None
    previous, destination = closed, None
    for end in range(i + 3, len(turns)):
        step = turns[end]
        if (
            not _neutral_wait(step, "settle") or step["result"]["delivered"] != _NO_INPUT
            or step["before"] != previous
        ):
            return None
        obs = step["after"]
        cell = _form_id(obs.get("cell_id"))
        if (
            not cell or not _sample_valid(obs) or (obs.get("mode"), obs.get("top_menu")) != (1, 0)
            or obs["frame"] - closed["frame"] > 180 or (destination and cell != destination)
        ):
            return None
        if cell != source:
            if destination is None and step["result"]["stop_reason"] != "cell_changed":
                return None
            destination = cell
            if obs.get("fade_lock") == 0:
                return ({
                    "kind": "keyed_door", "source": source, "destination": destination, "target": ref,
                    "key_id": key_id, "position": initial["pos"], "label": shown.get("name") or ref,
                    "turn": row["turn"], "seq": row["seq"], "model_turn": row["model_turn"],
                    "inputs": ["0 key_down 0x39", "3 key_up 0x39", *events],
                }, end)
        previous = obs
    return None


def _keyed_checkpoint(turns: list[dict], start: int, last: int) -> tuple[dict, int] | None:
    initial = turns[last]["after"]
    previous = turns[start]["before"]
    for step in turns[start:last + 1]:
        if (
            step["before"] != previous or not _same_aim(previous, initial)
            or not _same_aim(step["after"], initial)
            or (step is not turns[start] and step["result"]["delivered"] != _NO_INPUT)
        ):
            return None
        previous = step["after"]
    return _keyed_door(turns, last + 1, initial)


def _topic_departure(turns: list[dict], closure: int, end: int) -> bool:
    """Allow a short same-cell departure before saving. Never replay this suffix.

    A source entry is a hypothesis. Only a fresh probe with both controls can establish its cause.
    """
    if not closure < end <= closure + 128:
        return False
    previous = turns[closure]["after"]
    held = _complete_inventory(previous)
    if held is None:
        return False
    for row in turns[closure + 1:end]:
        if row.get("seq") is None:
            # Summaries of navigation skills may span multiple physical samples.
            if row["action"].get("type") not in ("consult", "survey", "plan", "follow", "go_to", "travel"):
                return False
            continue
        after = row["after"]
        delivered = row["result"]["delivered"]
        if (
            row["before"] != previous or not _physical_sample(row) or not _sample_valid(after)
            or after.get("cell_id") != previous.get("cell_id") or _complete_inventory(after) != held
            or delivered.get("btn_down") or delivered.get("btn_up")
        ):
            return False
        commands = row["compiled"].splitlines()[3:-1]
        if row["phase"] == "play":
            # A map glance only, no selections or travel.
            transition = previous.get("top_menu"), after.get("top_menu")
            key = {(0, 1): "0x3E", (1, 0): "0x0F"}.get(transition)
            if not key or commands != [f"0 key_down {key}", f"3 key_up {key}"]:
                return False
        elif (
            row["phase"] not in ("settle", "follow", "go_to", "travel")
            or previous.get("mode") != 1 or after.get("mode") != 1 or after.get("top_menu") != 0
            or any(not re.fullmatch(
                r"\d+ (?:mouse_move -?\d+ -?\d+|key_(?:up|down) 0x(?:11|1E|1F|20|2A))", command
            ) for command in commands)
        ):
            return False
        previous = after
    return previous.get("mode") == 1 and previous == turns[end]["before"]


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
    if kind in (None, "keyed_door") and (keyed := _keyed_checkpoint(turns, start, last)):
        case, end = keyed
        return {**case, "_landing": end}, last, turns[end]["after"]["frame"] - turns[start]["after"]["frame"]
    case = None
    if kind in (None, "journal_update") and (saved.get("target") or {}).get("form_type") == 35:
        from vibqa.play import topic_discovery

        if topic := topic_discovery.extract(turns, start, folder):
            return topic, last, turns[topic["turn"]]["after"]["frame"] - turns[start]["after"]["frame"]
    if kind in (None, "barter") and (saved.get("target") or {}).get("form_type") == 35:
        from vibqa.play.barter_discovery import exchange

        case = exchange(turns, last, folder)
        if case:
            return case, last, turns[case["turn"]]["after"]["frame"] - turns[start]["after"]["frame"]
    if kind in (
        None, "inventory", "dialogue", "skill_book", "level_up", "greeting_reward", "journal_update",
        "training",
    ):
        greeting_start = start if kind in (None, "greeting_reward") else None
        case = _menu_interaction(turns, last, folder, greeting_start=greeting_start)
        if kind in (None, "training") and case and case["kind"] == "dialogue":
            case = _training(turns, case["turn"], case) or case
    if case is None and kind in (None, "combat"):
        from vibqa.play.combat_discovery import combat

        case = combat(turns, start, last)
    if not case or (kind and case["kind"] != kind):
        return None
    activation = turns[case["turn"]]
    end_frame = (
        activation["before"]["frame"] + case["settled_frame"]
        if case["kind"] == "greeting_reward" else activation["after"]["frame"]
    )
    return case, last, end_frame - turns[start]["after"]["frame"]


def effect_key(candidate: dict) -> tuple:
    return (
        candidate.get("kind", "cell_change"),
        candidate["source"],
        candidate["target"],
        candidate.get("destination"),
        tuple(sorted(candidate.get("changes", candidate.get("gains", {})).items())),
        candidate.get("from_level"),
        candidate.get("key_id"),
        candidate.get("quest"), candidate.get("stage"), candidate.get("entry"),
        candidate.get("skill"), candidate.get("cost"),
    )


def _receipts(result: dict, manifest: dict, turns: list[dict]) -> list[dict]:
    sid = manifest["session_id"]
    build = {key: manifest["build"].get(key) for key in ("id", "label", "git_sha")}
    parent = manifest.get("from_node") or f"new_game:{sid}"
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
            source = "resumed" if manifest.get("from_node") else "fresh"
            raise ValueError(f"checkpoint chain does not match the {source} session")
        receipts.append(node)
        parent = node["node_id"]
        previous_turn = turn
    return receipts


def _journal_gain(before: quest_log.SavedJournal | None, after: quest_log.SavedJournal | None) -> dict | None:
    """The newest saved entry must be the only change to the ordered journal."""
    if not before or not after or not after.entries or after.entries[1:] != before.entries:
        return None
    quest, stage, item = after.entries[0]
    if (
        not all(type(v) is int for v in (quest, stage, item))
        or not 0 < quest <= 0xFFFFFF or stage < 0 or item < 0 or after.entries[0] in before.entries
    ):
        return None
    return {"quest": f"{quest:08X}", "stage": stage, "entry": item}


def _book_gain(before: dict, after: dict) -> str | None:
    old, new = before.get("skills", {}), after.get("skills", {})
    if (
        not before.get("level") or before["level"] != after.get("level")
        or old.keys() != set(SKILL_NAMES) or old.keys() != new.keys()
    ):
        return None
    changed = [name for name in old if old[name] != new[name]]
    if len(changed) == 1 and new[changed[0]] == old[changed[0]] + 1:
        return changed[0]
    return None


def _verify_save(root: Path, receipt: dict, saved: dict) -> Path:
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
    return save


def _verify_lesson(seed: Path, saved: Path, case: dict, inventory: dict | None) -> None:
    before, after = advancement.snapshot(seed), advancement.snapshot(saved)
    prior, current = inventory_counts(seed), inventory_counts(saved)
    paid = prior.pop(_GOLD, 0)
    remaining = current.pop(_GOLD, 0)
    if (
        not before.get("class_id") or before["class_id"] != after.get("class_id")
        or _book_gain(before, after) != case["skill"]
        or not inventory or inventory.get(_GOLD) != paid or paid - remaining != case["cost"]
        or remaining < 0 or prior != current
    ):
        raise ValueError("saved ranks or payment did not match the lesson")


def _verify_keyed_transition(
    root: Path, turns: list[dict], receipts: list[dict], candidate: dict, landing: int,
    seed: Path, digest: str,
) -> None:
    key = candidate["key_id"]
    observed = _complete_inventory(turns[candidate["turn"]]["before"])
    if observed is None or inventory_count(seed, key) != observed.get(key, 0):
        raise ValueError("saved key count does not match the aimed door observation")
    end = landing + 1
    post = next((receipt for receipt in receipts if receipt["turn"] == end), None)
    if (
        post is None or post.get("save_sha256") == digest or not _quicksave(turns[end])
        or turns[end]["before"] != turns[landing]["after"]
    ):
        raise ValueError("missing immediate keyed door destination checkpoint")
    last, prior = end, turns[landing]["after"]
    while True:
        step = turns[last]
        obs = step["after"]
        if (
            step["before"] != prior or _form_id(obs.get("cell_id")) != candidate["destination"]
            or not _sample_valid(obs)
            or (obs.get("mode"), obs.get("top_menu"), obs.get("fade_lock")) != (1, 0, 0)
            or (last > end and step["result"]["delivered"] != _NO_INPUT)
        ):
            raise ValueError("destination changed before its checkpoint settled")
        if last + 1 >= len(turns) or not _neutral_wait(turns[last + 1]):
            break
        last += 1
        prior = obs
    saved = parse_ess(_verify_save(root, post, obs))
    exterior = (
        saved.pc_cell_id and saved.pc_cell_id in saved.worldspaces
        and type(obs.get("cflags")) is int and not (obs["cflags"] & 1)
    )
    if (
        not saved.parse_complete or not _pose(obs.get("pos"), 3) or math.dist(saved.pc_pos, obs["pos"]) > 1.0
        or (saved.pc_cell_id != int(candidate["destination"], 16) and not exterior)
    ):
        raise ValueError("physical save does not match the keyed door destination")


def _keyed_resume(
    root: Path, manifest: dict, turns: list[dict], receipts: list[dict],
) -> tuple[dict, int] | None:
    initial = turns[0]["before"]
    found = _keyed_door(turns, 0, initial)
    if found is None:
        return None
    candidate, landing = found
    parent = checkpoints.load(root, manifest["from_node"], verify=True)
    digest, pos = parent["save_sha256"], parent.get("pos")
    # The continuation audit checks the actual loaded ESS position. For a replay
    # seed also require its authenticated recorded aim and at most 1 unit of Z settle.
    if (
        digest != manifest["seed_save_sha256"] or parent.get("cell_id") != initial["cell_id"]
        or parent.get("rot") != initial["rot"] or not _pose(pos, 3)
        or pos[:2] != initial["pos"][:2] or abs(pos[2] - initial["pos"][2]) > 1.0
    ):
        raise ValueError("resumed keyed door aim does not match its saved parent")
    _verify_keyed_transition(root, turns, receipts, candidate, landing, Path(parent["save"]), digest)
    candidate.update(node_id=parent["node_id"], save_sha256=digest)
    return candidate, turns[landing]["after"]["frame"] - initial["frame"]


def discover(root: Path, session_ids: list[str], build_id: int, kind: str | None = None) -> dict:
    """Return eligible source traces ranked by independent fresh starts and replay length."""
    candidates: list[tuple[dict, int, tuple]] = []
    rejected: list[dict] = []
    starts: dict[tuple, set[str]] = defaultdict(set)
    exits: dict[tuple, tuple] = {}
    pending: list[tuple[dict, int, tuple, str, tuple | None]] = []
    for sid in sorted(set(session_ids)):
        try:
            if not store.SESSION_ID_RE.fullmatch(sid) or sid in {".", ".."}:
                raise ValueError("invalid session ID")
            folder = root / sid
            manifest = checkpoints._read_json(folder / "manifest.json")
            resumed = isinstance(manifest, dict) and manifest.get("from_node") is not None
            if resumed:
                goal, result, turns, origin = continuation_audit.load_attempt(folder, manifest)
            else:
                manifest, result, turns = load_attempt(folder, require_pass=False)
                origin = sid
            if manifest["build"]["id"] != build_id:
                raise ValueError(f"session ran build {manifest['build']['id']} instead of {build_id}")
            receipts = _receipts(result, manifest, turns)
            if resumed:
                continuation_audit.verify_verdict(root, manifest, goal, result, turns, receipts)
        except (OSError, ValueError, KeyError, TypeError) as exc:
            rejected.append({"session_id": sid, "reason": str(exc)})
            continue
        before_count = len(candidates)
        git_sha = manifest["build"]["git_sha"]
        if resumed and kind in (None, "keyed_door") and turns:
            try:
                if head := _keyed_resume(root, manifest, turns, receipts):
                    candidate, elapsed = head
                    candidate.update(session_id=sid, git_sha=git_sha)
                    effect = (git_sha, *effect_key(candidate))
                    starts[effect].add(origin)
                    candidates.append((candidate, elapsed, effect))
            except (OSError, ValueError, KeyError, TypeError) as exc:
                rejected.append({"session_id": sid, "node_id": manifest["from_node"], "reason": str(exc)})
        if kind in (None, "skill_book"):
            for key, exit_data in _book_exits(turns, folder, result).items():
                exits.setdefault(key, exit_data)
        for index, receipt in enumerate(receipts):
            found = _find(turns, receipt["turn"], root / sid, kind)
            if found is None:
                continue
            candidate, saved_turn, elapsed = found
            nid, digest = receipt["node_id"], receipt.get("save_sha256")
            try:
                seed = _verify_save(root, receipt, turns[saved_turn]["after"])
                if candidate["kind"] == "keyed_door":
                    landing = candidate.pop("_landing")
                    _verify_keyed_transition(root, turns, receipts, candidate, landing, seed, digest)
                if candidate["kind"] == "greeting_reward":
                    prior = _complete_inventory(turns[candidate["turn"]]["before"])
                    if prior is None or inventory_count(seed, _GOLD) != prior.get(_GOLD, 0):
                        raise ValueError("saved gold does not match the pre-greeting observation")
                if candidate.get("kind") in (
                    "skill_book", "level_up", "journal_update", "training", "barter",
                ):
                    leveling = candidate["kind"] == "level_up"
                    journal = candidate["kind"] == "journal_update"
                    if index + 1 >= len(receipts):
                        if candidate["kind"] in ("training", "barter"):
                            raise ValueError(f"no post-{candidate['kind']} checkpoint")
                        if journal:
                            raise ValueError("no post-journal checkpoint")
                        raise ValueError("no post-level save" if leveling else "no post-reading checkpoint")
                    post = receipts[index + 1]
                    end = post["turn"]
                    topic = journal and "topic" in candidate
                    if end <= candidate["turn"] or not _quicksave(turns[end]):
                        raise ValueError("interaction not isolated before next save")
                    if topic:
                        if not _topic_departure(turns, candidate["turn"], end):
                            raise ValueError("further interaction before topic checkpoint")
                        candidate.pop("_activation")
                    elif any(
                        r.get("seq") is not None and not _neutral_wait(r, "settle")
                        for r in turns[candidate["turn"] + 1:end]
                    ):
                        raise ValueError("interaction not isolated before next save")
                    saved = _verify_save(root, post, turns[end]["after"])
                    if post["save_sha256"] == digest:
                        raise ValueError("unchanged checkpoint after interaction")
                    if journal:
                        if topic and inventory_counts(seed) != inventory_counts(saved):
                            raise ValueError("topic checkpoint inventory changed")
                        gain = _journal_gain(quest_log.snapshot(seed), quest_log.snapshot(saved))
                        if not gain:
                            raise ValueError("no isolated new saved journal entry")
                        candidate.update(gain)
                    elif candidate["kind"] == "training":
                        activation = turns[candidate.pop("_activation")]
                        _verify_lesson(seed, saved, candidate, _complete_inventory(activation["before"]))
                    elif candidate["kind"] == "barter":
                        from vibqa.play.barter_discovery import verify_payment

                        activation = turns[candidate.pop("_activation")]
                        verify_payment(seed, saved, candidate["changes"], activation["before"])
                    else:
                        before, after = advancement.snapshot(seed), advancement.snapshot(saved)
                        if leveling:
                            candidate.update(
                                from_level=before.get("level"), attributes=before.get("attributes"),
                            )
                            positive = {**candidate, "control": False}
                            if not probe_effects.level_matches(positive, before, after):
                                raise ValueError("sleep and selected attributes did not match saved gains")
                        else:
                            gain = _book_gain(before, after)
                            if not gain:
                                raise ValueError("reading did not produce one isolated skill rank")
                            candidate.update(skill=gain)
                    candidate.update(post_node_id=post["node_id"])
            except (OSError, ValueError, TypeError) as exc:
                rejected.append({"session_id": sid, "node_id": nid, "reason": str(exc)})
                continue
            candidate.update(session_id=sid, node_id=nid, save_sha256=digest, git_sha=git_sha)
            effect = (git_sha, *effect_key(candidate))
            if candidate["kind"] == "skill_book" and len(candidate["inputs"]) == 2:
                key = _book_exit_key(candidate, folder, turns[candidate["turn"]], result)
                pending.append((candidate, elapsed, effect, origin, key))
                continue
            starts[effect].add(origin)
            candidates.append((candidate, elapsed, effect))
        if before_count == len(candidates) and not any(c["session_id"] == sid for c, *_ in pending):
            rejected.append({"session_id": sid, "reason": "no qualifying checkpoint activation"})

    for candidate, elapsed, effect, origin, key in pending:
        if key not in exits:
            rejected.append({
                "session_id": candidate["session_id"], "node_id": candidate["node_id"],
                "reason": "no audited Exit click for this book and build",
            })
            continue
        events, source = exits[key]
        candidate["inputs"].extend(events)
        candidate["exit_source"] = source
        starts[effect].add(origin)
        candidates.append((candidate, elapsed, effect))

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
