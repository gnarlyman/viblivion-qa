"""What a play session did, from game data alone (AI-340).

The goal verdict (`judge.py`) asks one question: was the goal's last gate met? Long goals such as
kvatch_gear are rarely finished in one session, so nearly every run read `failed`, including runs
that cured a disease, repaired their gear, killed foes and started a quest. The run outcome below
says how the run ended and what it got done. Every entry comes from the game: shim observations
(HUD lines, quest popups, nearby actors, possessions, the gold watch) and checkpoint saves. Nothing
the driver claims is counted.
"""

from __future__ import annotations

import heapq
import json
import math
import re
from collections import Counter
from collections.abc import Callable, Iterable
from pathlib import Path
from typing import Any

from vibqa.play import advancement, checkpoints, v3
from vibqa.play.soak import recording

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
_STALLED = ("stalled", "give_up", "loop_guard", "hung")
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


class Tally:
    """What the turns show, one after the other. A session counts along while it plays: to read a hundred
    minutes back from disk three times took six, and she stood in the game all that time."""

    def __init__(self, window: int = 0) -> None:
        self.window = window  # so many turns may come after one that began later
        self.rows = 0
        self.proofs: list[dict[str, Any]] = []  # her saves, and what a person did
        self.first: dict[str, Any] = {}
        self.last: dict[str, Any] = {}
        self.have_pack = self.showing = False
        self.cured = 0
        self.completed: list[str] = []
        self.updated: list[str] = []
        self.skills: list[tuple[str, Any, bool]] = []  # skill, turn, whether the clock was known
        self.notices: dict[str, int] = {}
        self.found: list[str] = []
        self.afflictions: list[str] = []
        self.seen_lines: set[tuple[int, str]] = set()
        self.cells: list[str] = []
        self.alive: set[str] = set()
        self.kills: dict[str, tuple[Any, Any]] = {}
        # A foe counts only if the player went for it: it was under the crosshair or an attack's target.
        # Guards and companions kill too (13 "kills" in the tutorial were mostly Baurus' and the Blades').
        self.aimed: set[str] = set()
        self._order = 0
        self._late: list[tuple[int, int, dict[str, Any]]] = []

    def add(self, row: dict[str, Any]) -> None:
        """A turn, as it is written down."""
        self.rows += 1
        if row.get("actor") == "human" or row.get("actor") == "harness" and row.get("phase") == "checkpoint":
            self.proofs.append({k: row.get(k) for k in ("turn", "actor", "phase", "action")})
        heapq.heappush(self._late, (row["turn"], self.rows, row))
        if len(self._late) > self.window:
            self.see(heapq.heappop(self._late)[2])

    def settle(self) -> Tally:
        """No more turns come."""
        self.proofs.sort(key=lambda t: t["turn"])
        while self._late:
            self.see(heapq.heappop(self._late)[2])
        return self

    def see(self, t: dict[str, Any]) -> None:
        """The next turn."""
        order, self._order = self._order, self._order + 1
        action = t.get("action") if isinstance(t.get("action"), dict) else {}
        if action.get("type") == "attack" and action.get("ref"):
            self.aimed.add(_key(action["ref"]))
        for obs in (t.get("before"), t.get("after")):
            if isinstance(obs, dict) and isinstance(obs.get("target"), dict) and obs["target"].get("ref"):
                self.aimed.add(_key(obs["target"]["ref"]))
            if isinstance(obs, dict) and obs.get("valid", True) is not False:
                if not self.have_pack:
                    if not self.first or obs.get("possessions"):
                        self.first = obs
                    self.have_pack = bool(obs.get("possessions"))
                if not self.have_pack or obs.get("possessions"):
                    self.last = obs
        obs = t.get("after")
        if not isinstance(obs, dict):
            return
        now = any(c in s.casefold() for s in _menu_text(obs) for c in _CURED)
        self.cured += int(now and not self.showing)
        self.showing = now
        frame = obs.get("frame") if isinstance(obs.get("frame"), int) else -order-1
        # Track notices even inside the saved interval. A line can linger across the save.
        # nat_01_w t663, 664, 666 were one Destruction rank, confirmed by t669.
        sampled = type(obs.get("world_frame")) is int and obs["world_frame"] >= 0
        if sampled:
            gained = advancement.fresh_gains(obs, self.notices)
            self.skills += [(name, t.get("turn"), True) for name in gained]
        for line in _hud_lines(obs):
            if (frame, line) in self.seen_lines:
                continue
            self.seen_lines.add((frame, line))
            if m := _SKILL_UP.match(line):
                # Older logs have no world clock. Retain their per-frame fallback.
                if not sampled:
                    self.skills.append((m[1], t.get("turn", -1), False))
            elif m := _FOUND.match(line):
                if m.group(1) not in self.found:
                    self.found.append(m.group(1))
            elif (m := _CAUGHT.match(line)) and (m[1] or m[2]) not in self.afflictions:
                self.afflictions.append(m[1] or m[2])
            elif v3.quest_notice(line):
                head, _, title = line.partition(":")
                self._quest(title.strip(), head.strip().casefold() == "quest completed")
        popup = v3.quest_popup(obs)
        self._quest(popup.get("qadd_quest_name"),
                    popup.get("qadd_quest_message", "").casefold() == "quest completed")
        cell = obs.get("cell_id")
        if cell and (not self.cells or self.cells[-1] != cell):
            self.cells.append(cell)
        here = obs.get("pos")
        for row in obs.get("nearby") or ():
            if not isinstance(row, dict) or row.get("ft") not in (35, 36) or not row.get("ref"):
                continue
            ref = _key(row["ref"])
            if row.get("dead") == 0 and row.get("hostile") == 1:
                self.alive.add(ref)
            elif row.get("dead") == 1 and ref in self.alive and ref not in self.kills:
                there = row.get("pos")
                if not here or not there or math.dist(here[:2], there[:2]) <= KILL_RADIUS:
                    self.kills[ref] = row.get("ref"), row.get("base")

    def _quest(self, title: str | None, over: bool) -> None:
        rows = self.completed if over else self.updated
        if title and title not in rows:
            rows.append(title)

    def gains(self, saved_turn: int, saved: dict[str, int]) -> Counter:
        """The skill ranks: what the save says up to it, and what the screen said after it."""
        skills = Counter({name: n for name, n in saved.items() if n})
        for name, turn, sampled in self.skills:
            if name not in saved or (type(turn) is int or not sampled) and turn > saved_turn:
                skills[name] += 1
        return skills


def run_outcome(
    turns: Iterable[dict[str, Any]] | Tally,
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
    """{"label", "headline", "done": {...}, "ended": {...}} for one session's records, or their tally."""
    name_of = name_of or (lambda ref, base: None)
    place_of = place_of or (lambda cell: None)
    if isinstance(turns, Tally):
        tally = turns
    else:
        tally = Tally()
        for row in turns:
            tally.see(row)
    first, last, cured, found = tally.first, tally.last, tally.cured, tally.found
    completed, updated, afflictions, cells = tally.completed, tally.updated, tally.afflictions, tally.cells
    skills = tally.gains(*_skill_delta(start_stats, nodes))
    kills = {ref: name_of(*who) or "a foe" for ref, who in tally.kills.items() if ref in tally.aimed}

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
    res_path = session_dir / "result.json"
    if not res_path.is_file() or not recording.available(session_dir):
        return None
    res = json.loads(res_path.read_text(encoding="utf-8"))
    turns = recording.turns(session_dir, observations=True)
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

