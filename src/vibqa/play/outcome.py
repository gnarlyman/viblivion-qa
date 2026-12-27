"""What a play session did, from game data alone (AI-340).

The goal verdict (`judge.py`) asks one question: was the goal's last gate met? Long goals such as
kvatch_gear are rarely finished in one session, so nearly every run read `failed`, including runs
that cured a disease, repaired their gear, killed foes and started a quest. The run outcome below
says how the run ended and what it got done. Every entry comes from the game: shim observations
(HUD lines, quest popups, nearby actors, possessions, the gold watch) and checkpoint saves. Nothing
the driver claims is counted.
"""

from __future__ import annotations

import json
import math
import re
from collections import Counter
from collections.abc import Callable, Iterable
from pathlib import Path
from typing import Any

from vibqa.play import advancement, checkpoints, journal, v3

GOLD = "0000000F"
KILL_RADIUS = 1500.0  # a foe that dies this close to the player counts as defeated in this run
_SKILL_UP = re.compile(r"^Your (.+?) skill increased\.?$")
_FOUND = re.compile(r"^You found (.+?)\.?$")
# Scripts say "added" of anything they give: a map marker, a key, armor. Only vampirism comes that way.
_CAUGHT = re.compile(r"^(?:You have contracted (.+?)"
                     r"|((?:vampir|embrace of shadows|reign of terror).*?) added)\.?$", re.I)
_CURED = ("afflictions are banished",)
# The game re-announces vampirism and its gifts each time the stage advances; they are one affliction.
_VAMPIRE_GIFTS = ("vampire", "embrace of shadows", "reign of terror")
_STALLED = ("stalled", "give_up", "loop_guard")
_BROKEN = ("error", "symbols_refused", "host_busy", "shim_missing", "boot_failed")

LABELS = ("goal_met", "progressed", "died", "stalled", "no_progress", "error")


def _key(ref: Any) -> str:
    return str(ref or "").upper().replace("0X", "").zfill(8)


def _hud_lines(obs: dict) -> Iterable[str]:
    for line in obs.get("hud_since") or ():
        if isinstance(line, str):
            yield line.strip()


def _menu_text(obs: dict) -> Iterable[str]:
    for tile in obs.get("menu_tiles") or ():
        if isinstance(tile, dict) and isinstance(tile.get("s"), str) and tile.get("v"):
            yield tile["s"]


def _items(obs: dict) -> Counter:
    poss = obs.get("possessions") or {}
    if not poss.get("items_complete", True) or not isinstance(poss.get("items"), list):
        return Counter()
    out: Counter = Counter()
    for item in poss["items"]:
        if isinstance(item, dict) and item.get("id") and isinstance(item.get("count"), int):
            out[_key(item["id"])] += item["count"]
    return out


def _gold(obs: dict) -> int | None:
    n = (obs.get("watch") or {}).get("i" + GOLD)
    return n if isinstance(n, int) and n >= 0 else None


def _skill_delta(start: dict | None, nodes: list[dict] | None) -> tuple[int, dict[str, int]]:
    """A checkpoint covers the turns up to the quicksave. A class change can grant unearned ranks."""
    if not start or not start.get("class_id") or not start.get("skills"):
        return -1, {}
    for node in reversed(nodes or ()):
        end = node.get("advancement") or {}
        turn = node.get("turn")
        if type(turn) is not int or turn < 0 or not end.get("skills"):
            continue
        if any(start.get(k) != end.get(k) for k in ("class_id", "custom_class")):
            break
        return turn, {
            name: max(0, end["skills"][name] - rank)
            for name, rank in start["skills"].items()
            if type(rank) is int and type(end["skills"].get(name)) is int
        }
    return -1, {}


def run_outcome(
    turns: list[dict[str, Any]],
    *,
    stop_reason: str | None,
    verdict: str | None,
    start_level: int | None = None,
    start_stats: dict | None = None,
    nodes: list[dict[str, Any]] | None = None,
    name_of: Callable[[str | None, str | None], str | None] | None = None,
    place_of: Callable[[str | None], str | None] | None = None,
    label_of: Callable[[str | None, list | None], str | None] | None = None,
) -> dict[str, Any]:
    """{"label", "headline", "done": {...}, "ended": {...}} for one session's records."""
    name_of = name_of or (lambda ref, base: None)
    place_of = place_of or (lambda cell: None)
    samples = [
        obs for t in turns for obs in (t.get("before"), t.get("after"))
        if isinstance(obs, dict) and obs.get("valid", True) is not False
    ]
    first = next((o for o in samples if o.get("possessions")), samples[0] if samples else {})
    last = next((o for o in reversed(samples) if o.get("possessions")), samples[-1] if samples else {})

    completed: list[str] = []
    updated: list[str] = []
    saved_turn, gains = _skill_delta(start_stats, nodes)
    skills = Counter({name: n for name, n in gains.items() if n})
    notices: dict[str, int] = {}
    found: list[str] = []
    afflictions: list[str] = []
    seen_lines: set[tuple[int, str]] = set()
    cells: list[str] = []
    alive: dict[str, dict] = {}
    kills: dict[str, str] = {}
    # A foe counts only if the player went for it: it was under the crosshair or an attack's target.
    # Guards and companions kill too (13 "kills" in the tutorial were mostly Baurus' and the Blades').
    aimed: set[str] = set()
    for t in turns:
        action = t.get("action") if isinstance(t.get("action"), dict) else {}
        if action.get("type") == "attack" and action.get("ref"):
            aimed.add(_key(action["ref"]))
        for obs in (t.get("before"), t.get("after")):
            if isinstance(obs, dict) and isinstance(obs.get("target"), dict) and obs["target"].get("ref"):
                aimed.add(_key(obs["target"]["ref"]))
    for t in turns:
        obs = t.get("after")
        if not isinstance(obs, dict):
            continue
        frame = obs.get("frame") if isinstance(obs.get("frame"), int) else id(obs)
        # Track notices even inside the saved interval. A line can linger across the save.
        # nat_01_w t663, 664, 666 were one Destruction rank, confirmed by t669.
        sampled = type(obs.get("world_frame")) is int and obs["world_frame"] >= 0
        if sampled:
            for name in advancement.fresh_gains(obs, notices):
                if name not in gains or (type(t.get("turn")) is int and t["turn"] > saved_turn):
                    skills[name] += 1
        for line in _hud_lines(obs):
            if (frame, line) in seen_lines:
                continue
            seen_lines.add((frame, line))
            if m := _SKILL_UP.match(line):
                # Older logs have no world clock. Retain their per-frame fallback.
                if not sampled and (m[1] not in gains or t.get("turn", -1) > saved_turn):
                    skills[m[1]] += 1
            elif m := _FOUND.match(line):
                if m.group(1) not in found:
                    found.append(m.group(1))
            elif (m := _CAUGHT.match(line)) and (m[1] or m[2]) not in afflictions:
                afflictions.append(m[1] or m[2])
            elif v3.quest_notice(line):
                head, _, title = line.partition(":")
                title = title.strip()
                if head.strip().casefold() == "quest completed":
                    if title and title not in completed:
                        completed.append(title)
                elif title and title not in updated:
                    updated.append(title)
        popup = v3.quest_popup(obs)
        title = popup.get("qadd_quest_name")
        if title:
            if popup.get("qadd_quest_message", "").casefold() == "quest completed":
                if title not in completed:
                    completed.append(title)
            elif title not in updated:
                updated.append(title)
        cell = obs.get("cell_id")
        if cell and (not cells or cells[-1] != cell):
            cells.append(cell)
        here = obs.get("pos")
        for row in obs.get("nearby") or ():
            if not isinstance(row, dict) or row.get("ft") not in (35, 36) or not row.get("ref"):
                continue
            ref = _key(row["ref"])
            if row.get("dead") == 0 and row.get("hostile") == 1:
                alive[ref] = row
            elif row.get("dead") == 1 and ref in alive and ref in aimed and ref not in kills:
                there = row.get("pos")
                if not here or not there or math.dist(here[:2], there[:2]) <= KILL_RADIUS:
                    kills[ref] = name_of(row.get("ref"), row.get("base")) or "a foe"
    cured = _count_cures(turns)  # a cure message stays up for several samples: count each showing once

    gold0, gold1 = _gold(first), _gold(last)
    before, after = _items(first), _items(last)
    gained = []
    for iid, n in (after - before).items():
        if iid == GOLD:
            continue
        gained.append({"id": iid, "name": name_of(iid, iid) or iid, "count": n})
    gained.sort(key=lambda r: (-r["count"], r["name"]))

    levels = [
        (n.get("advancement") or {}).get("level") for n in nodes or ()
        if isinstance((n.get("advancement") or {}).get("level"), int)
    ]
    level_ups = max(0, max(levels) - start_level) if levels and isinstance(start_level, int) else 0

    seen_places: list[str] = []
    for cell in cells:
        if (name := place_of(cell)) and name not in seen_places:
            seen_places.append(name)

    done = {
        "quests_completed": completed,
        "quests_updated": [q for q in updated if q not in completed],
        "skill_increases": dict(skills),
        "level_ups": level_ups,
        "places_discovered": found,
        "areas_visited": seen_places,
        "foes_killed": [{"ref": r, "name": n} for r, n in kills.items()],
        "gold": {
            "start": gold0, "end": gold1,
            "change": gold1 - gold0 if gold0 is not None and gold1 is not None else None,
        },
        "items_gained": gained[:20],
        "afflictions_added": _collapse_vampirism(afflictions, already=_is_vampire(first)),
        "afflictions_cured": cured,
    }
    progress = bool(
        completed or done["quests_updated"] or skills or level_ups or found or kills or cured
        or (done["gold"]["change"] or 0) > 0 or gained
    )
    if verdict == "passed" or stop_reason == "complete":
        # The game reached the goal; "unverified" only means the judge flagged the run as assisted.
        label = "goal_met"
    elif stop_reason == "dead":
        label = "died"
    elif stop_reason in _BROKEN:
        label = "error"
    elif stop_reason in _STALLED:
        label = "stalled"
    else:
        label = "progressed" if progress else "no_progress"
    ended = {
        "stop_reason": stop_reason,
        "cell": last.get("cell_id"),
        "place": (label_of or (lambda cell, pos: place_of(cell)))(last.get("cell_id"), last.get("pos")),
        "hp": last.get("hp"),
    }
    return {"label": label, "headline": _headline(label, ended, done), "done": done, "ended": ended}


def _count_cures(turns: list[dict[str, Any]]) -> int:
    n, showing = 0, False
    for t in turns:
        obs = t.get("after")
        if not isinstance(obs, dict):
            continue
        now = any(c in s.casefold() for s in _menu_text(obs) for c in _CURED)
        if now and not showing:
            n += 1
        showing = now
    return n


_LEADS = {
    "goal_met": "Goal met", "progressed": "Progressed", "died": "Died", "stalled": "Stalled",
    "no_progress": "No progress", "error": "Error",
}


def _plural(n: int, word: str) -> str:
    return f"{n} {word}{'' if n == 1 else 's'}"


def _is_vampire(obs: dict) -> bool:
    effects = (obs.get("possessions") or {}).get("effects") or ()
    return any(isinstance(e, dict) and e.get("active") and e.get("code") == "VAMP" for e in effects)


def _collapse_vampirism(names: list[str], *, already: bool = False) -> list[str]:
    """A vampire at the start of the run caught nothing: its stage changes only re-announce it."""
    if not any(n.casefold().startswith("vampirism") for n in names):
        return names
    out = [n for n in names if not n.casefold().startswith(_VAMPIRE_GIFTS)]
    rest = [n for n in out if not n.casefold().startswith("vampirism")]
    return rest if already else ["Vampirism", *rest]


def _headline(label: str, ended: dict, done: dict) -> str:
    lead = _LEADS[label]
    if label in ("died", "stalled") and (place := ended.get("place")):
        lead += f" {place[0].lower()}{place[1:]}" if place.startswith("Near ") else (
            " in the wilderness" if place == "Cyrodiil wilderness" else f" in {place}"
        )
    parts = []
    if done["quests_completed"]:
        parts.append(f"{_plural(len(done['quests_completed']), 'quest')} completed")
    if done["quests_updated"]:
        parts.append(f"{_plural(len(done['quests_updated']), 'quest')} advanced")
    if done["level_ups"]:
        parts.append(f"+{done['level_ups']} level")
    if n := sum(done["skill_increases"].values()):
        parts.append(f"+{_plural(n, 'skill')}")
    if done["foes_killed"]:
        parts.append(f"{_plural(len(done['foes_killed']), 'foe')} killed")
    if done["afflictions_cured"]:
        parts.append("cured")
    if done["places_discovered"]:
        parts.append(f"{_plural(len(done['places_discovered']), 'place')} found")
    if (g := done["gold"]["change"]) is not None and g != 0:
        parts.append(f"{g:+d} gold")
    if done["items_gained"]:
        parts.append(f"{_plural(len(done['items_gained']), 'item')} gained")
    if done["afflictions_added"]:
        parts.append("caught " + ", ".join(done["afflictions_added"]))
    return " · ".join([lead, *parts])


def summarize_session(
    session_dir: Path, *, name_of=None, place_of=None, label_of=None,
) -> dict[str, Any] | None:
    """The run outcome of a finished session read back from its files (for sessions that ended before
    AI-340). None when it has no result.json or turns."""
    res_path, turns_path = session_dir / "result.json", session_dir / "turns.jsonl"
    if not res_path.is_file() or not journal.kept(turns_path):
        return None
    res = json.loads(res_path.read_text(encoding="utf-8"))
    turns = []
    with journal.open_lines(turns_path) as fh:
        for line in fh:
            try:
                turns.append(json.loads(line))
            except json.JSONDecodeError:
                continue
    start_stats = None
    nid = res.get("from_node")
    if isinstance(nid, str) and re.fullmatch(r"[A-Za-z0-9_.-]+_t[0-9]+", nid):
        try:
            parent = checkpoints.load(session_dir.parent, nid, verify=True)
            start_stats = advancement.snapshot(Path(parent["save"]))
        except (OSError, ValueError):
            pass  # Archived reports can outlive their save tree.
    return run_outcome(
        turns, start_stats=start_stats, stop_reason=res.get("stop_reason"), verdict=res.get("verdict"),
        start_level=(res.get("judge_checks") or {}).get("initial_level"), nodes=res.get("nodes"),
        name_of=name_of, place_of=place_of, label_of=label_of,
    )

