"""Extract one observed NPC-topic journal interaction without replaying subsequent movement."""

from __future__ import annotations

import math
import re
from pathlib import Path

from vibqa.play import barter_discovery as B
from vibqa.play import discovery as D
from vibqa.play import v3

_SERVICES = {"Goodbye", "Persuasion", "Barter", "Training", "Repair", "Spells", "Recharge",
             "Spell Making", "Enchanting"}


def _start_aim(obs, saved):
    # A stationary post-save grounding correction is not a new approach to the NPC.
    return (D._sample_valid(obs) and obs.get("mode") == 1
            and obs.get("fade_lock") == obs.get("top_menu") == 0
            and all(obs.get(k) == saved[k] for k in ("cell_id", "target", "rot"))
            and D._pose(obs.get("pos"), 3) and D._pose(saved.get("pos"), 3)
            and obs["pos"][:2] == saved["pos"][:2] and abs(obs["pos"][2] - saved["pos"][2]) <= 1)


def _notices(obs):
    return {s.strip() for key in ("hud", "hud_since") for s in obs.get(key, [])
            if isinstance(s, str) and v3.quest_notice(s)}


def extract(turns: list[dict], last: int, folder: Path) -> dict | None:
    """Require an untouched checkpoint aim, a real topic click, then input-free automatic closure."""
    try:
        if type(last) is not int or not 0 <= last < len(turns) or not D._quicksave(turns[last]):
            return None
        saved = previous = turns[last]["after"]
        held = D._complete_inventory(saved)
        if held is None:
            return None
        i = last + 1
        while i < len(turns):
            row = turns[i]
            if row.get("seq") is None:
                if (row.get("actor") != "model" or row.get("phase") != "play"
                        or row.get("action", {}).get("type") != "consult"
                        or row.get("before") != previous or row.get("after") != previous):
                    return None
            elif D._neutral_wait(row) and row["before"] == previous:
                previous = row["after"]
            else:
                break
            if not _start_aim(previous, saved) or D._complete_inventory(previous) != held:
                return None
            i += 1
        if i >= len(turns) or turns[i]["before"] != previous or not _start_aim(previous, saved):
            return None
        case = D._activated_menu(turns, i, folder)
        if not case or case.get("kind") != "dialogue" or _notices(previous):
            return None
        anchor = turns[i]["before"]["frame"]
        start = previous
        previous = turns[i]["after"]

        def unchanged(obs):
            return (D._sample_valid(obs) and D._complete_inventory(obs) == held
                    and all(obs.get(k) == start[k] for k in ("cell_id", "pos", "rot")))

        def idle(row):
            return (
                row.get("actor") == "skill" and row.get("phase") == "dialogue"
                and row.get("action") == {"type": "skill_step", "kind": "dialogue"}
                and D._physical_sample(row) and row["before"] == previous
                and row["result"].get("delivered") == D._NO_INPUT
                and re.fullmatch(r"turn \d+\nframes (?:[1-9]|[1-9]\d|1[0-7]\d|180)\n"
                                 r"stop_on_target 0\nend\n", row.get("compiled", "")) is not None
                and unchanged(row["after"])
            )

        if not unchanged(previous) or previous.get("top_menu") != 1009 or _notices(previous):
            return None
        j = i + 1
        while j < len(turns) and turns[j].get("phase") == "dialogue":
            row = turns[j]
            if not idle(row) or row["after"].get("top_menu") != 1009 or _notices(row["after"]):
                return None
            previous = row["after"]
            j += 1
            if previous["frame"] - anchor > 600:
                return None
        offset = previous["frame"] - anchor
        part = B._click(turns, j, previous, offset)
        if not part:
            return None
        menu, choice, events = part
        if menu.get("kind") != "dialogue" or choice["label"] in _SERVICES:
            return None
        goodbye = [r for r in menu.get("options", []) if r.get("label") == "Goodbye"]
        cursor = previous.get("cursor")
        if len(goodbye) != 1 or not D._pose(cursor, 2):
            return None
        point, topic_point = goodbye[0].get("_px"), choice.get("_px")
        if (not D._pose(point, 2) or not D._pose(topic_point, 2)
                or not 0 <= point[0] < 640 or not 0 <= point[1] < 480
                or math.dist(point, topic_point) < 8):
            return None
        goodbye_move = [round(point[k] - cursor[k]) for k in (0, 1)]
        if any(abs(cursor[k] + goodbye_move[k] - point[k]) > 0.5 for k in (0, 1)):
            return None
        decision = turns[j + 1]
        previous = turns[j]["after"]
        if not unchanged(previous) or previous.get("top_menu") != 1009:
            return None
        notices = _notices(previous)
        j += 2
        for _ in range(24):
            if j >= len(turns) or not idle(turns[j]):
                return None
            row = turns[j]
            previous = row["after"]
            notices.update(_notices(previous))
            relative = previous["frame"] - anchor
            if not 0 < relative <= 2300:
                return None
            if previous.get("mode") == 1 and previous.get("top_menu") == 0:
                if len(notices) != 1:
                    return None
                notice = next(iter(notices))
                if not notice.startswith(("Quest updated: ", "Quest added: ")):
                    return None
                title = notice.partition(": ")[2].strip()
                if not title:
                    return None
                return {
                    **case, "kind": "journal_update", "topic": choice["label"], "quest_title": title,
                    "inputs": list(case["inputs"]) + events, "_activation": i,
                    "turn": row["turn"], "seq": row["seq"], "model_turn": decision["model_turn"],
                    "settle_frames": relative,
                    "goodbye_move": goodbye_move,
                }
            if previous.get("mode") != 2 or previous.get("top_menu") != 1009:
                return None
            j += 1
        return None
    except (KeyError, TypeError, ValueError, IndexError, AttributeError, OSError):
        return None
