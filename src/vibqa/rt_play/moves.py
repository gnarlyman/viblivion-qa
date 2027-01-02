"""What she could do next, as one list that a fast decision model chooses from (AI-526).

`situation-v1` asks Sonnet to write each action and stops the game for it: 1,192 of 2,867 seconds in
life_01_050. A decision model writes nothing. It picks from a list in a fifth of a second, so the list has to
hold every sensible action, ready to run. In four v1 sessions Sonnet's choices were menu rows, people to ask,
doors, bodies, jobs from `readiness` and places from the journal, and all of those are in the observation.
What is not, such as the name of a far town, comes from the plan that Sonnet writes in the background.

This module only reads the observation. What may be done at this moment is decided by `allowed`.
"""

from __future__ import annotations

import json
import math
import re
from collections.abc import Callable, Container, Iterable, Mapping
from dataclasses import dataclass
from types import MappingProxyType
from typing import Any

from vibqa.play import locks, loot, onward, potions, told, vision
from vibqa.play import protocol as P
from vibqa.play.combat.movement import WalkResult
from vibqa.play.skills import KEY_NOTE
from vibqa.play.state.memory import world_memory
from vibqa.play.ui import menus
from vibqa.play.ui.memory import ui_memory

_REFUSAL_WORDS = ("may not exit", "until you have", "cannot leave", "authorized")
_NO_PICK_SPELL_RE = re.compile(
    r'Your (?:spell|scroll) "([^"]+)" opens it at once: cast with that name as item\.'
)


def _lock_open_action(
    seen: Mapping[str, Any], lock_action: dict[str, Any] | None
) -> dict[str, Any] | None:
    if lock_action is not None:
        return lock_action
    note = str((seen.get("target") or {}).get("lock_note") or "")
    if m := _NO_PICK_SPELL_RE.search(note):
        return {"type": "cast", "item": m.group(1)}
    return None


def refused_door_text(session: Any, ref: Any) -> str | None:
    """Return the active refusal text for `ref`, or None when not currently refused."""
    norm = P.fmt_id(P.parse_hex_id(ref)) if ref else None
    if not norm or session is None:
        return None
    if callable(fn := getattr(told, "refused_doors", None)):
        if text := (fn(session) or {}).get(norm):
            return str(text)
    said = world_memory(session).said.get(norm)
    if not isinstance(said, Mapping):
        return None
    text = str(said.get("text") or "").strip()
    if not text:
        return None
    if "bag" in said and said["bag"] != told._bag(session):
        return None
    use = said.get("use")
    if isinstance(use, Mapping) and told._acted_since(session, use, norm):
        return None
    low = text.casefold()
    latched = norm in (getattr(session, "door_latches", None) or ())
    if latched or said.get("times", 0) >= 2 or any(tok in low for tok in _REFUSAL_WORDS):
        return text
    return None


def refused_door_refs(session: Any, refs: Iterable[Any]) -> set[str]:
    """Door refs from `refs` that currently refused to open."""
    out: set[str] = set()
    for ref in refs:
        if (norm := P.fmt_id(P.parse_hex_id(ref)) if ref else None) and refused_door_text(session, norm):
            out.add(norm)
    return out


def unlootable_corpse_refs(session: Any, rows: Iterable[Mapping[str, Any]]) -> set[str]:
    """Dead actor refs that must not be offered for looting."""
    if session is None:
        return set()
    mem = ui_memory(session)
    refused = {
        norm for r in (mem.unsaved.get("refused_corpses") or ())
        if (norm := P.fmt_id(P.parse_hex_id(r)))
    }
    base_by_ref: dict[str, str] = {}
    cur = getattr(session, "cur", None)
    if isinstance(cur, Mapping):
        for raw in P.nearby_raw(cur):
            if raw.get("ref") and raw.get("base"):
                base_by_ref[raw["ref"]] = raw["base"]
    checker = getattr(loot, "corpse_unlootable", None)
    foe_forbids = getattr(loot, "foe_forbids", None)
    out: set[str] = set()
    for row in rows:
        if not isinstance(row, Mapping) or not row.get("dead"):
            continue
        norm = P.fmt_id(P.parse_hex_id(row.get("ref"))) if row.get("ref") else None
        if not norm:
            continue
        if row.get("no_loot") or norm in refused or (
            callable(foe_forbids) and foe_forbids(session, norm)
        ):
            out.add(norm)
            continue
        if callable(checker):
            base = row.get("base") or base_by_ref.get(norm)
            if base and checker(session, base):
                out.add(norm)
    return out

MOST = 60  # of one list
SURVEYED = 6
DETAIL = 170  # letters about one menu row
RISKY = 0.02  # a chance of death within ten seconds that is worth a word
FAR = 2500.0  # units: nobody walks farther to talk
CHORES = re.compile(r"\bUse (repair|practice|spar|brew|gather)\b")  # in the `how` of a goal
_LOCK_WAIT_UNTIL = re.compile(r"\bwait_hour with until (\d{1,2})\b")


def _lock_wait_until(seen: Mapping[str, Any]) -> int | None:
    note = str((seen.get("target") or {}).get("lock_note") or "")
    match = _LOCK_WAIT_UNTIL.search(note)
    return int(match[1]) % 24 if match else None
LIGHTEN = "Drop the spare things worth least until you can walk again, in one action"
PAGES = {"inventory", "container", "item_selection", "magic"}
LEAVES = {"go_to", "travel", "fast_travel", "rejoin_path", "retreat", "evade"}  # a fight behind her
WALKS = {"go_to", "travel", "fast_travel", "rejoin_path", "retreat", "follow", "ask", "loot", "gather",
         "spar", "carry"}
PACK, AROUND = 3, 600.0  # so many enemies this near, and a step back from one of them is a step to the next

Allowed = Callable[[dict[str, Any]], dict[str, Any] | None]


@dataclass(frozen=True, slots=True)
class Move:
    key: str  # what the decision model answers with
    text: str
    action: dict[str, Any]
    source: str  # plan | situation | menu | here | goal | quest | survey | idle

    @property
    def same(self) -> str:
        return same(self.action)


CLOSE = 700.0  # units: an enemy this near comes along through a door


def surrounded(seen: dict[str, Any]) -> bool:
    """Whether she has a pack on her. In 163 of 659 recorded steps back three or more enemies were within 600
    units: 72% ended under a blow within seconds, and three moves later 35 health were gone. With one or two
    near it cost none (AI-871)."""
    return sum(bool(row.get("hostile") and not row.get("dead") and row.get("dist", math.inf) < AROUND)
               for row in seen.get("nearby") or ()) >= PACK


def no_escape(rows: list[Move], seen: dict[str, Any]) -> list[Move]:
    """Say of each door offered as a way out that those on her have come through one before (AI-873)."""
    who = [str(row.get("name") or "someone") for row in seen.get("nearby") or ()
           if row.get("followed_her") and row.get("dist", math.inf) < CLOSE]
    if not who:
        return rows
    note = f" [{', '.join(dict.fromkeys(who))} followed you through a door before and will most likely again]"
    return [Move(row.key, row.text + note, row.action, row.source)
            if row.key == "way_back" or row.key.startswith("withdraw_via_") else row for row in rows]


def on_the_way(rows: list[Move], doors: list[dict[str, Any]] | None) -> list[Move]:
    """Of the doors of this place, which one the way she is on leads through. Two in the Rending Halls lead to
    the Chaos Stronghold, one of them down to where she started (AI-623)."""
    if not doors:
        return rows
    route = [door["ref"] for door in doors]

    def said(ref: str) -> str:
        return ": the next door on her way" if ref == route[0] else (
            ": on her way, later" if ref in route else ", not on her way")

    return [Move(row.key, row.text + said(row.action["ref"]), row.action, row.source)
            if row.source == "here" and row.key.startswith("door_") else row for row in rows]


def same(action: dict[str, Any]) -> str:
    return json.dumps(action, sort_keys=True, separators=(",", ":"))


def listed(
    seen: dict[str, Any],
    *,
    plan: Iterable[tuple[str, str, dict[str, Any]]] = (),
    quests: Iterable[str] = (),
    unasked: set[str] | None = None,
    allowed: Allowed = lambda action: action,
    wanted: str = "",
    lost: bool = False,
    emptied: Container[str] = (),
    victims: Mapping[str, str] = MappingProxyType({}),
    in_vain: dict[str, Any] | None = None,
    most: int = MOST,
    blocked: Callable[[Move], bool] = lambda _move: False,
    refused_doors: Container[str] = (),
    unlootable: Container[str] = (),
    lock_action: dict[str, Any] | None = None,
) -> list[Move]:
    """Each action once, the plan's first. `plan` holds (key, text, action), `quests` the titles that `travel`
    finds the way for, `unasked` the people she has not asked everything yet, `wanted` the words of the plan.
    `lost`: she has turned pages for a while and nothing came of it. `emptied`: what she has searched.
    `victims`: whom she may attack though they mean her no harm, and why.
    `in_vain`: what she did last, when the menu looks as it did before."""
    rows = [Move(key, text, action, "plan") for key, text, action in plan]
    rows += _menu(seen, wanted.casefold(), lost, in_vain) if seen.get("menu") else _world(
        seen, quests, unasked, wanted.casefold(), emptied, victims, refused_doors, unlootable,
        lock_action=lock_action)
    if question(seen.get("menu") or {}):
        rows = [r for r in rows if r.action["type"] == "menu_select"]
    if seen.get("over_encumbered") and not seen.get("menu"):  # she cannot take a step
        rows = [r for r in rows if r.action["type"] not in WALKS | {"evade"}]
    if seen.get("hemmed_in") and not seen.get("menu"):  # nor here: enemies fill the only way (AI-790)
        rows = [r for r in rows if r.action["type"] not in WALKS | {"evade"}]
    if seen.get("at_your_heels") and not seen.get("menu"):  # a long run would be her death (AI-801)
        rows = [r for r in rows if r.action["type"] != "travel" or not r.action.get("past_enemies")]
    out: list[Move] = []
    known: set[str] = set()
    keys: set[str] = set()
    for row in rows:
        action = allowed(row.action)
        if action is None or (what := same(action)) in known:
            continue
        key, n = row.key, 2
        while key in keys:
            key, n = f"{row.key}_{n}", n + 1
        known |= {what, same({k: v for k, v in action.items() if k != "past_enemies"})}
        keys.add(key)
        out.append(Move(key, row.text, action, row.source))
    if not seen.get("menu") and retreat_pointless(seen):
        out = [
            r
            for r in out
            if r.source == "plan"
            or (
                r.action["type"] not in ("retreat", "evade")
                and r.key != "survey_road_escape"
                and (not r.action.get("past_enemies") or _through_door(r, seen))
            )
        ] or out
    vitals = _player_hp(seen) if not seen.get("menu") else None
    if (
        vitals is not None
        and vitals[0] >= HALF_HEALTH * vitals[1]
        and _sole_fast_duel(seen) is not None
        and any(r.action["type"] == "attack" and not blocked(r) for r in out)
    ):
        out = [
            r
            for r in out
            if r.source == "plan"
            or not (
                r.action["type"] in ("evade", "retreat")
                or r.key == "survey_road_escape"
                or bool(r.action.get("past_enemies"))
                or (_through_door(r, seen) and r.action["type"] != "activate")
            )
        ] or out
    if vitals is not None and (pursuers := _fast_melee_pursuers(seen)[1]):
        priced: list[Move] = []
        seen_actions: set[str] = set()
        for r in out:
            if (
                r.source != "plan"
                and _through_door(r, seen)
                and (d_dist := _door_dist(r, seen)) is not None
                and d_dist > 0
            ):
                cost = _door_chase_cost(d_dist, pursuers)
                if cost >= vitals[0]:
                    continue
                if cost >= 5.0:
                    can_run = (
                        r.action["type"] in ("travel", "go_to")
                        and not seen.get("hemmed_in")
                        and not (seen.get("at_your_heels") and r.action["type"] == "travel")
                    )
                    run_action = (
                        r.action
                        if r.action.get("past_enemies")
                        else (allowed({**r.action, "past_enemies": True}) if can_run else None)
                    )
                    if run_action is not None:
                        text = (
                            f"{r.text} (costs about {cost:.0f} health on the run)"
                            if "costs about " not in r.text
                            else r.text
                        )
                        r = Move(r.key, text, run_action, r.source)
            act_key = same(r.action)
            if act_key in seen_actions:
                continue
            seen_actions.add(act_key)
            priced.append(r)
        out = priced
    return _no_lost_cause(seen, out)[:most]


PLAYER_RUN_UPS = 220.0
HALF_HEALTH = 0.5
_ARCHETYPE_SPEED: dict[str, float] = {
    "fast_charger": 290.0,
    "scamp_skirmisher": 240.0,
    "creature_melee": 235.0,
    "dremora_melee": 235.0,
    "humanoid_melee": 225.0,
    "generic_melee": 220.0,
    "ranged_caster": 210.0,
}
_RANGED_WORDS = (
    "archer", "mage", "imp", "necromancer", "conjurer",
    "shaman", "spriggan", "wisp", "lich", "scamp",
)
_CHARGER_WORDS = ("wolf", "boar", "lion", "clannfear", "bear", "rat", "hound")


def _player_hp(seen: Mapping[str, Any]) -> tuple[float, float] | None:
    hp, full = seen.get("hp"), seen.get("max_hp")
    if isinstance(hp, bool) or isinstance(full, bool):
        return None
    if isinstance(hp, (int, float)) and isinstance(full, (int, float)):
        if math.isfinite(hp) and math.isfinite(full) and full > 0:
            return float(hp), float(full)
    return None


def _fast_melee_pursuers(seen: Mapping[str, Any]) -> tuple[int, list[dict[str, Any]]]:
    """Return (total_live_hostiles, fast_melee_pursuers) merged from nearby, situation, and foe_speeds."""
    sit = seen.get("situation") if isinstance(seen.get("situation"), Mapping) else {}
    fight = sit.get("fight") if isinstance(sit.get("fight"), Mapping) else {}
    fight_by_ref = {
        str(r.get("ref") or "").upper(): r
        for r in fight.get("foes") or ()
        if isinstance(r, Mapping) and r.get("ref")
    }
    nb_by_ref: dict[str, Mapping[str, Any]] = {}
    for r in seen.get("nearby") or ():
        if isinstance(r, Mapping) and r.get("ref") and not r.get("dead"):
            if r.get("hostile") or r.get("enemy") or r.get("attacks"):
                nb_by_ref[str(r["ref"]).upper()] = r
    sh_by_ref: dict[str, Mapping[str, Any]] = {}
    for r in sit.get("hostiles") or ():
        if isinstance(r, Mapping) and r.get("ref") and not r.get("dead"):
            sh_by_ref[str(r["ref"]).upper()] = r
    raw_speeds = seen.get("foe_speeds") if isinstance(seen.get("foe_speeds"), Mapping) else {}
    speeds = {str(k).upper(): float(v) for k, v in raw_speeds.items() if isinstance(v, (int, float))}
    all_refs = list(dict.fromkeys((*sh_by_ref, *nb_by_ref)))
    has_vitals = _player_hp(seen) is not None
    pursuers: list[dict[str, Any]] = []
    for ref in all_refs:
        nb = nb_by_ref.get(ref) or {}
        sh = sh_by_ref.get(ref) or {}
        ff = fight_by_ref.get(ref) or {}
        threat = sh.get("threat") if isinstance(sh.get("threat"), Mapping) else {}
        name = str(sh.get("name") or nb.get("name") or "")
        low_name = name.casefold()
        kind = str(sh.get("type") or nb.get("type") or "")
        arch = str(threat.get("archetype") or ff.get("archetype") or "")
        if "ranged" in threat:
            ranged = bool(threat.get("ranged"))
        else:
            ranged = arch in ("ranged_caster", "scamp_skirmisher") or any(
                w in low_name for w in _RANGED_WORDS
            )
        if ranged:
            continue
        if ref in speeds:
            speed = speeds[ref]
        elif isinstance(threat.get("move_speed"), (int, float)):
            speed = float(threat["move_speed"])
        elif arch in _ARCHETYPE_SPEED:
            speed = _ARCHETYPE_SPEED[arch]
        elif has_vitals and (name or kind):
            if any(w in low_name for w in _CHARGER_WORDS):
                speed = 290.0
            elif "dremora" in low_name or kind == "CREA":
                speed = 235.0
            elif kind == "NPC_":
                speed = 225.0
            else:
                speed = 0.0
        else:
            speed = 0.0
        if "mudcrab" in low_name:
            speed = min(speed, 110.0)
        if speed < PLAYER_RUN_UPS:
            continue
        dist_raw = sh.get("dist", nb.get("dist"))
        dist = float(dist_raw) if isinstance(dist_raw, (int, float)) else 200.0
        reach_raw = threat.get("reach")
        reach = float(reach_raw) if isinstance(reach_raw, (int, float)) and reach_raw > 0 else 145.0
        dps_raw = threat.get("expected_dps")
        dps = float(dps_raw) if isinstance(dps_raw, (int, float)) and dps_raw > 0 else 8.0
        unwinnable = bool(
            nb.get("killable") is False
            or nb.get("outlook")
            or ff.get("immune") is True
            or ff.get("killable") == "no"
        )
        pursuers.append({
            "ref": ref,
            "speed": speed,
            "dist": dist,
            "reach": reach,
            "dps": dps,
            "unwinnable": unwinnable,
        })
    return len(all_refs), pursuers


def _sole_fast_duel(seen: Mapping[str, Any]) -> dict[str, Any] | None:
    if _player_hp(seen) is None or (seen.get("behind_the_door") or ()):
        return None
    total_live, pursuers = _fast_melee_pursuers(seen)
    if total_live != 1 or len(pursuers) != 1 or pursuers[0]["unwinnable"]:
        return None
    return pursuers[0]


def _door_dist(row: Move, seen: Mapping[str, Any]) -> float | None:
    act = row.action
    if act["type"] == "activate":
        return 0.0
    if act["type"] == "go_to":
        ref = str(act.get("ref") or "").upper()
        if ref:
            for r in seen.get("nearby") or ():
                if isinstance(r, Mapping) and str(r.get("ref") or "").upper() == ref:
                    val = r.get("estimated_walk") or r.get("dist")
                    if isinstance(val, (int, float)) and val >= 0:
                        return float(val)
        sit = seen.get("situation") if isinstance(seen.get("situation"), Mapping) else {}
        spot_id = row.key.removeprefix("withdraw_via_") if row.key.startswith("withdraw_via_") else ""
        for sp in sit.get("tactical_spots") or ():
            if isinstance(sp, Mapping) and (
                (spot_id and sp.get("id") == spot_id)
                or (ref and str(sp.get("ref") or "").upper() == ref)
            ):
                val = sp.get("dist")
                if isinstance(val, (int, float)) and val >= 0:
                    return float(val)
        return None
    if act["type"] == "travel" and "option" in act:
        opt = act.get("option")
        for r in seen.get("survey") or ():
            if isinstance(r, Mapping) and r.get("i") == opt:
                walk = r.get("estimated_walk")
                after = r.get("walk_after_gate")
                if (
                    isinstance(walk, (int, float))
                    and isinstance(after, (int, float))
                    and 0 < after < walk
                ):
                    return float(walk - after)
                val = walk if isinstance(walk, (int, float)) else r.get("dist")
                if isinstance(val, (int, float)) and val >= 0:
                    return float(val)
    return None


def _door_chase_cost(door_dist: float, pursuers: list[dict[str, Any]]) -> float:
    t_door = door_dist / PLAYER_RUN_UPS
    if t_door <= 0.25:
        return 0.0
    cost = 0.0
    for f in pursuers:
        gap = max(0.0, f["dist"] - f["reach"])
        if gap <= 40.0:
            t_catch = 0.0
        elif f["speed"] > PLAYER_RUN_UPS:
            t_catch = gap / (f["speed"] - PLAYER_RUN_UPS)
        else:
            t_catch = math.inf
        exposed = max(0.0, t_door - t_catch)
        cost += exposed * f["dps"] * 1.25
    return cost


def _through_door(row: Move, seen: Mapping[str, Any]) -> bool:
    """Whether an escape move crosses or heads to a door rather than running over open ground."""
    if row.key == "way_back" or row.key.startswith("withdraw_via_"):
        return True
    act = row.action
    if act["type"] == "go_to" and (ref := str(act.get("ref") or "").upper()):
        return any(
            isinstance(r, Mapping)
            and str(r.get("ref") or "").upper() == ref
            and (r.get("type") == "DOOR" or bool(r.get("leads_to")))
            for r in seen.get("nearby") or ()
        )
    if act["type"] == "travel" and "option" in act:
        opt = act.get("option")
        return any(
            isinstance(r, Mapping)
            and r.get("i") == opt
            and (r.get("type") == "DOOR" or bool(r.get("leads_to")))
            for r in seen.get("survey") or ()
        )
    return False


def retreat_pointless(seen: Mapping[str, Any]) -> bool:
    """Whether a getaway run just proved useless here (`blocked` or pursuer kept pace)."""
    if seen.get("no_getaway"):
        return True
    last = seen.get("last")
    if not isinstance(last, Mapping):
        return False
    act = last.get("action")
    kind = act.get("type") if isinstance(act, Mapping) else act
    if kind != "retreat":
        return False
    raw = last.get("result")
    detail = (
        raw.detail
        if hasattr(raw, "detail") and isinstance(raw.detail, Mapping)
        else raw
        if isinstance(raw, Mapping)
        else {}
    )
    outcome = str(detail.get("outcome") or "").casefold()
    hint = str(detail.get("hint") or "").casefold()
    return bool(outcome == "blocked" or "kept up with you" in hint or detail.get("retreat_failing"))


def _no_lost_cause(seen: dict[str, Any], rows: list[Move]) -> list[Move]:
    """Without the blows at what heals as fast as she can hurt it, as long as she can go somewhere. It said so
    beside each of them, and batch1_neutral_054 struck at a Gloom Wraith all the same. Of seven such fights
    three were her death, and the one she won was the plan's: the troll was all but dead (AI-833)."""
    lost = {r["ref"] for r in seen.get("nearby") or () if r.get("killable") is False}
    last_out = ((seen.get("last") or {}).get("result") or {}).get("outcome")
    if (
        not lost
        or seen.get("menu")
        or last_out in ("hp_drop", "same_blocked_route", "stuck", "blocked")
        or not any(r.action["type"] in LEAVES for r in rows)
    ):
        return rows
    return [r for r in rows if r.source == "plan" or r.action["type"] != "attack"
            or r.action.get("ref") not in lost]


# --- in a menu ---

def question(menu: dict[str, Any]) -> bool:
    """They want an answer first. Tab and more asking did nothing there, 48 times out of 48. batch1_good_003
    ended as stalled in front of Chanel (AI-770)."""
    rows = menu.get("options") or ()
    return menu.get("kind") == "dialogue" and bool(rows) and all(r.get("label") != "Goodbye" for r in rows)


def face(seen: dict[str, Any]) -> tuple[Any, ...] | None:
    """What the open menu looks like. The same twice: whatever she did in between did nothing."""
    menu = seen.get("menu")
    return (menu.get("kind"), str(menu.get("text")), *(str(r.get("label")) for r in menu.get("options") or ())
            ) if menu else None


def _menu(seen: dict[str, Any], wanted: str, lost: bool, in_vain: dict[str, Any] | None = None) -> list[Move]:
    menu = seen["menu"]
    kind = menu.get("kind")
    if kind == "pause":  # to load, to save and to quit are the harness's business
        return [Move("close", "Go on with the game", {"type": "menu_select", "option": row["i"]}, "menu")
                for row in menu.get("options") or () if row.get("label") == "Return"]
    if kind == "lockpick" and (seen.get("last") or {}).get("action") != "menu_select" and (
            row := locks.chosen(menu)):  # she opened it to pick it, and was asked again whether she would
        pick = {"type": "menu_select", "option": row["i"]}
        return [Move("pick", "Pick the lock, as you decided", pick, "menu")]
    heavy = seen.get("over_encumbered") and kind == "inventory"
    out = [Move("lighten", LIGHTEN, {"type": "drop"}, "menu")] if heavy else []
    for chore in ("sell", "buy", "repair"):  # one action for a whole page of clicks
        if isinstance(row := menu.get(chore), dict) and isinstance(row.get("action"), dict):
            out.append(Move(f"{chore}_all", _CHORES[chore] + _more(row, {"action"}), row["action"], "menu"))
    if kind == "dialogue" and any(not row.get("already_heard") for row in menu.get("options") or ()):
        out.append(Move("ask_all", "Ask about everything new here, in one action, and then take leave",
                        {"type": "ask"}, "menu"))
    leave = menus.option(menu, "Exit", "Close", *(("Done",) if kind == "persuasion" else ()))
    for row in menu.get("options") or ():
        i, label = row.get("i"), str(row.get("label") or "")
        if i == leave and kind != "level_up":
            continue  # below, as the one way to leave
        # `sell` and `buy` go through a whole shop. By hand only what the plan names: left alone with the
        # list, the decision model sold the best sword she had, one unsure click after the other.
        goods = menu.get("barter") and isinstance(row.get("stats"), dict)
        if kind in PAGES and (lost or goods) and label.casefold() not in wanted:
            continue
        out.append(Move(f"pick_{i}", f"Choose \"{label}\"{_more(row, {'i', 'label'})}",
                        {"type": "menu_select", "option": i}, "menu"))
        if heavy and isinstance(row.get("stats"), dict):
            out.append(Move(f"drop_{i}", f"Drop {label} on the ground: you carry too much to walk"
                            f"{_more(row['stats'], ())}", {"type": "drop", "option": i}, "menu"))
    if kind == "sleep_wait":
        out += [Move(f"hours_{n}", f"Set the time to {n} hour{'s' if n > 1 else ''}",
                     {"type": "set_hours", "hours": n}, "menu") for n in (1, 4, 8)]
    bye = kind == "dialogue" and any(row.get("label") == "Goodbye" for row in menu.get("options") or ())
    if kind not in ("message", "generic", "level_up") and not bye:  # one way to leave is enough
        # Tab does nothing at a lock, a book and the list of a smith. Their own button always works. What has
        # just left the menu as it was is not done again: Mograsha pressed Tab six times before a smith.
        ways = [{"type": "press", "key": "tab"}]
        if leave is not None:
            ways.insert(0, {"type": "menu_select", "option": leave})
        n = ways.index(in_vain) + 1 if in_vain in ways else 0
        out.append(Move("close", "Close this menu and go on in the world: nothing here is needed",
                        ways[n % len(ways)], "menu"))
    return out


_CHORES = {
    "sell": "Sell everything she never uses, in one action",
    "buy": "Look through all their armor for something better than hers, in one action",
    "repair": "Pay the smith for the repairs that are cheap, in one action",
}


def _more(row: dict[str, Any], but: Iterable[str]) -> str:
    left = {k: v for k, v in row.items() if k not in but and v not in (None, "", [], {})}
    if not left:
        return ""
    text = json.dumps(left, separators=(", ", ": "), ensure_ascii=False).replace('"', "")[1:-1]
    return f" ({text[:DETAIL]})"


# --- in the world ---

def _world(
    seen: dict[str, Any],
    quests: Iterable[str],
    unasked: set[str] | None,
    wanted: str,
    emptied: Container[str],
    victims: Mapping[str, str] = MappingProxyType({}),
    refused_doors: Container[str] = (),
    unlootable: Container[str] = (),
    lock_action: dict[str, Any] | None = None,
) -> list[Move]:
    # `heal` drinks by itself when a spell is too slow, where v1's card opens the pack for it.
    pick = _lock(seen)
    open_act = _lock_open_action(seen, lock_action) if pick else None
    bleak = {r["ref"]: r["outlook"] for r in seen.get("nearby") or () if r.get("outlook")}
    vials = {r["ref"]: _vials(r) for r in seen.get("nearby") or () if r.get("poison")}
    # Two mages "with 100% health" had 14 and 12 in all, and batch1_knight_003 ran from them (AI-771).
    health = {h.get("ref"): h.get("hp") for h in (seen.get("situation") or {}).get("hostiles") or ()}
    whole = str(seen.get("fight_outlook") or "")
    out = [Move(str(row["id"]),
                pick if pick and row["id"] == "activate_target" else _card(row, bleak, vials, whole),
                {"type": "heal"} if "drink" in str(row["id"]) else (
                    open_act if open_act is not None and row["id"] == "activate_target" else row["action"]
                ), "situation")
           for row in (seen.get("situation") or {}).get("options") or ()
           if pick != "" or row["id"] != "activate_target"]
    hurt = seen.get("injury") or {}
    if hurt.get("missing_hp") and not hurt.get("heals_as_you_go"):
        out.append(Move("heal", f"Heal yourself: {seen['injury']['missing_hp']} health is missing",
                        {"type": "heal"}, "here"))
    ill = seen.get("conditions") or {}
    if ill.get("cure_carried"):
        out.append(Move("cure", f"Cure your {' and '.join(ill['diseases'])}: use one of the "
                                f"{ill['cure_carried']} cures for it that you carry",
                        {"type": "drink", "query": potions.CURE}, "here"))
    out += [Move(f"quest_{n}", f"Go on with the quest \"{title}\": travel to where it goes on",
                 {"type": "travel", "query": title}, "quest") for n, title in enumerate(quests, 1)]
    at_hand = "" if pick is not None or (seen.get("target") or {}).get("crime_warning") else (
        seen.get("target") or {}).get("ref") or ""
    out += _one_leave(out, [
        row for thing in seen.get("nearby") or () for row in _thing(
            thing,
            unasked,
            wanted,
            at_hand,
            health,
            victims.get(thing.get("ref")),
            refused_doors,
            unlootable,
        )
        if row.action["type"] != "loot" or thing["ref"] not in emptied], seen)
    if (wait_until := _lock_wait_until(seen)) is not None:
        out.append(Move(f"wait_until_{wait_until}",
                        f"This is locked: wait until {wait_until:02d}:00",
                        {"type": "wait_hour", "until": wait_until}, "here"))
    title = vision.only_a_title(seen.get("survey") or (), seen.get("survey_query"))
    for row in found(seen):
        where = row.get("place") or row.get("leads_to") or ""
        quest = f"what the quest \"{row['for_quest']}\" is about, " if row.get("for_quest") else ""
        but = ", who is dead" if row.get("dead") else ""
        but += f" ({row['no_way']})" if row.get("no_way") else ""
        but += f" ({row['sleep']})" if row.get("sleep") else ""  # whose bed it is
        but += _danger(row)
        if title:
            but += f" (a book or letter: only its title has \"{seen.get('survey_query')}\" in it)"
        out.append(Move(f"found_{row.get('i')}", f"Travel to {row.get('name')}{but}"
                        + (f" in {where}" if where else "") + f", {_far(row)}: {quest}found when she looked "
                        f"for \"{seen.get('survey_query')}\"", {"type": "travel", "option": row.get("i")},
                        "survey"))
    if not (seen.get("situation") or {}).get("hostiles"):
        out += _chores(seen)
    elif heavy := seen.get("over_encumbered"):
        wears = f" The spell wears off in {heavy['burden_ends_s']} s." if heavy.get("burden_ends_s") else ""
        out.insert(0, Move("lighten", f"{LIGHTEN}. You cannot walk, only fight where you stand. The pack "
                           f"stops the clock: nobody hits you meanwhile.{wears}", {"type": "drop"}, "here"))
    if WalkResult.read((seen.get("last") or {}).get("result")).wedged:
        out += [Move(f"step_{way}", f"You are wedged: step {way} for a second",
                     {"type": "move", "dir": way, "ms": 900.0, "stop_on_target": False}, "here")
                for way in ("back", "left", "right")]
    if (seen.get("pathgrid") or {}).get("on_pathgrid") is False:
        out.append(Move("back_on_path", "Step back onto walkable ground", {"type": "rejoin_path"}, "here"))
    return out


def _danger(row: dict[str, Any]) -> str:
    """Who beat her there, or dangers along the way (AI-879, AI-1194)."""
    notes = [
        str(val).strip()
        for val in (
            row.get("danger"),
            row.get("on_the_way") or row.get("way_danger"),
            row.get("way_deaths"),
        )
        if val and str(val).strip()
    ]
    return f" [DANGER: {'; '.join(dict.fromkeys(notes))}]" if notes else ""


def found(seen: dict[str, Any]) -> list[dict[str, Any]]:
    """What the last search found and no shut gate keeps from her. Nothing, when one keeps her from the very
    one she asked for: what only sounds like it is no help (AI-584)."""
    rows = seen.get("survey") or ()
    return [] if onward.shut_in(rows, seen.get("survey_query")) else [
        row for row in rows if not row.get("shut_off")][:SURVEYED]


def _expedition_active(seen: Mapping[str, Any]) -> bool:
    if seen.get("expedition_active") or seen.get("expedition"):
        return True
    goals = seen.get("your_goals")
    return bool(isinstance(goals, Mapping) and goals.get("expedition"))


def _hammers_carried(seen: Mapping[str, Any]) -> bool:
    if isinstance(seen.get("hammers_carried"), bool):
        return bool(seen["hammers_carried"])
    needs = (seen.get("readiness") or {}).get("needs")
    if isinstance(needs, Mapping) and isinstance(needs.get("hammers"), Mapping):
        if (needs["hammers"].get("have") or 0) > 0:
            return True
    items = (seen.get("possessions") or {}).get("items") or ()
    return any(
        isinstance(i, Mapping)
        and str(i.get("id") or "").lstrip("0xX").upper() == "C"
        and (i.get("count") or 0) > 0
        for i in items
    )


def _chores(seen: dict[str, Any]) -> list[Move]:
    """What an open goal says to do, and the pack when something in it needs a hand."""
    in_expedition = _expedition_active(seen)
    safe = not (seen.get("situation") or {}).get("hostiles") and not any(
        isinstance(r, Mapping) and r.get("hostile") and not r.get("dead")
        for r in seen.get("nearby") or ()
    )
    can_repair_here = safe and _hammers_carried(seen)
    goals = seen.get("your_goals") or {}
    out = []
    for row in [goals.get("working_on"), *(goals.get("open") or ())]:
        for what in dict.fromkeys(CHORES.findall(str((row or {}).get("how") or ""))):
            if in_expedition and not (what == "repair" and can_repair_here):
                continue
            out.append(Move(f"{what}_now", f"{what.capitalize()} now, in one action, for the goal "
                            f"\"{row['goal']}\"", {"type": what}, "goal"))
    if seen.get("over_encumbered"):  # first, because she cannot take a step
        text = f"{LIGHTEN}. You carry too much and cannot walk"
        pack = [
            Move("lighten", text, {"type": "drop"}, "here"),
            Move("open_pack", "Open your pack and choose yourself what to give up, only if the action "
                 "above was not enough", {"type": "press", "key": "inventory"}, "here"),
            *out,
        ]
        if in_expedition and seen.get("broken_gear"):
            pack.append(Move("open_pack_broken", "Open your pack: something you wear is broken",
                             {"type": "press", "key": "inventory"}, "here"))
        return pack
    if not in_expedition and (useless := (seen.get("ballast") or {}).get("items")):
        out.append(Move("lighten", f"Drop what is heavy and of no use any more, in one action: "
                        f"{', '.join(useless)}", {"type": "drop"}, "here"))
    if (
        not in_expedition
        and safe
        and isinstance(chore := seen.get("stash_chore"), Mapping)
        and not any(m.action.get("type") == "stash" for m in out)
    ):
        out.append(Move(
            "stash_now",
            f"Store spare gear at {chore['where']} ({chore['items']}, {chore['weight']} weight), "
            "in one action",
            {"type": "stash"},
            "here",
        ))
    if seen.get("broken_gear"):
        out.append(Move("open_pack", "Open your pack: something you wear is broken",
                        {"type": "press", "key": "inventory"}, "here"))
    return out


GATE = ("opened_by", "stands_open", "no_switch")  # what `levers.row_note` says of one


TURNS = ": its statue does not face the right way yet"  # see `turning.note`


def _lock(seen: dict[str, Any]) -> str | None:
    """What it means to open the locked door before her, "" when it would be burglary that does not suit her
    or that somebody would see (`locks.note`), None when it is not locked or she has the key. "" too for a
    gate, which only its switch moves, and for a switch that has done its work (AI-571)."""
    if any((seen.get("target") or {}).get(k) for k in ("used", "inert", *GATE)):
        return ""
    door, note = seen.get("target") or {}, str((seen.get("target") or {}).get("lock_note") or "")
    if not door.get("lock_prompt") or note.startswith(KEY_NOTE.split("(")[0]):
        return None
    if door.get("crime_warning") and not note.startswith((locks.UNSEEN, locks.IN_SIGHT)):
        return ""
    return f"Pick the lock of {door.get('name') or 'this'}, only if the way leads through it. {note}".rstrip()


def _vials(row: dict[str, Any]) -> str:
    """What the bottles in her pack do to this enemy. batch1_knight_035 chose to run from a Painted Troll, and
    only its planner had read of the six bottles made for it (AI-805)."""
    return f" ({'. '.join(str(row['poison']).split('. ')[:2])})" if row.get("poison") else ""


def _card(row: dict[str, Any], bleak: dict[str, str], vials: dict[str, str] | None = None,
          whole: str = "") -> str:
    """`bleak`: who cannot be brought down, and why. `vials`: whom she has poison for. `whole`: what the fight
    with all of them would cost, when that is much.

    The forecast looks a few seconds ahead. "Costs about 19 health" stood beside a blow at two ogres. The
    brief said 751, and that fight took 1,421 and the life of batch1_neutral_057 (AI-836)."""
    whom = row["action"].get("ref") if (row.get("action") or {}).get("type") == "attack" else None
    if whom and (why := bleak.get(whom)):
        return f"{row.get('summary') or ''} (it {why})"
    if whom and vials and whom in vials:
        row = {**row, "summary": f"{row.get('summary') or ''}{vials[whom]}"}
    text, death, lost = str(row.get("summary") or ""), row.get("p_death_10s") or 0, row.get(
        "expected_hp_delta") or 0
    risks = [f"{death:.0%} risk of death"] if death >= RISKY else []
    if whom and whole:
        risks.append(whole)
    elif lost <= -5:
        soon = f" in the first {row['horizon_s']:.0f} s" if whom and row.get("horizon_s") else ""
        risks.append(f"costs about {-lost:.0f} health{soon}")
    return text + (f" ({', '.join(risks)})" if risks else "")


def _far(row: dict[str, Any]) -> str:
    units = row.get("estimated_walk") or row.get("dist")
    return f"{units / 21.3:.0f} m away" if isinstance(units, (int, float)) else "somewhere"


def _unhurt_open_duel(
    cards: list[Move], flees: list[Move], seen: Mapping[str, Any] | None
) -> bool:
    """Whether cards already price an attack on the sole fast melee foe above half health."""
    if len(flees) != 1 or not seen:
        return False
    vitals = _player_hp(seen)
    if vitals is None or vitals[0] < HALF_HEALTH * vitals[1]:
        return False
    ref = flees[0].action.get("ref")
    if not any(c.action["type"] == "attack" and c.action.get("ref") == ref for c in cards):
        return False
    duel = _sole_fast_duel(seen)
    return duel is not None and duel["ref"] == str(ref or "").upper()


def _one_leave(
    cards: list[Move], rows: list[Move], seen: Mapping[str, Any] | None = None
) -> list[Move]:
    """To get away is one idea, whoever it is from. Mazgra stood against Mankar Camoran, his two children and
    an atronach. Four moves said "Get away from" one of them, and each ended within a second under the blows
    of the other three. The next name was a new move: 25 choices in 35 seconds (AI-709). A card that has
    weighed a retreat goes before them all, else the nearest one's is left."""
    flees = [row for row in rows if row.action["type"] == "retreat"]
    if any(card.action["type"] == "retreat" for card in cards) or _unhurt_open_duel(cards, flees, seen):
        kept: list[Move] = []
    else:
        kept = flees[:1]
    return [row for row in rows if row.action["type"] != "retreat" or row in kept]


def _thing(row: dict[str, Any], unasked: set[str] | None, wanted: str = "", at_hand: str = "",
           healths: dict[Any, Any] | None = None, victim: str | None = None,
           refused_doors: Container[str] = (), unlootable: Container[str] = ()) -> list[Move]:
    """`at_hand`: what one press would use or take now. `healths`: how much each enemy has left. `victim`: why
    she may attack this one, who means her no harm."""
    ref, kind, name = row.get("ref"), row.get("type"), row.get("name")
    if not ref or any(row.get(k) for k in (
            "destroyed", "unreachable", "signpost", "locked", "no_way", "inert")):
        return []
    called, key = name or "something without a name", f"{name or kind}_{ref}".replace(" ", "_")
    if kind in ("NPC_", "CREA"):
        if row.get("dead"):
            if row.get("no_loot") or ref in unlootable:
                return []
            return [Move(f"loot_{key}", f"Search the body of {called}, {_far(row)}"
                         + (f": it has {row['has']}" if row.get("has") else ""),
                         {"type": "loot", "ref": ref}, "here")]
        if row.get("hostile") or row.get("enemy") or row.get("attacks"):
            health = f" with {row['health_pct']}% health" if "health_pct" in row else ""
            if isinstance(left := (healths or {}).get(ref), (int, float)):
                health += f" ({left:.0f} points)" if health else f" with {left:.0f} health"
            note = f" ({row['enemy']})" if isinstance(row.get("enemy"), str) else ""
            note += (f" (it {row['outlook']})" if row.get("outlook") else
                     f" ({row['with_help']})" if row.get("with_help") else _vials(row))
            return [Move(f"fight_{key}", f"Fight {called}{health}, {_far(row)}{note}",
                         {"type": "attack", "ref": ref, "style": "tactical"}, "here"),
                    Move(
                        f"leave_{key}",
                        f"Get away from {called}: out by a door or a run along the paths",
                        {"type": "retreat", "ref": ref},
                        "here",
                    )]
        if victim and any(w in wanted for w in called.casefold().split() if len(w) > 3):
            return [Move(f"fight_{key}", f"Attack {called}, {_far(row)}, who means you no harm: {victim}",
                         {"type": "attack", "ref": ref, "style": "tactical"}, "here")]
        if kind == "NPC_" and (row.get("dist") or 0) <= FAR:
            new = unasked is None or ref in unasked
            if not new and wanted and not any(w in wanted for w in called.casefold().split() if len(w) > 3):
                return []  # they told all they had, and the plan has nothing for them
            return [Move(f"ask_{key}", f"Walk to {called}, {_far(row)}, and "
                         + ("ask about everything" if new else "talk again: they told all they had before"),
                         {"type": "ask", "ref": ref}, "here")]
        return []
    if kind == "DOOR":
        if ref in refused_doors:
            return []
        to, back = row.get("leads_to"), row.get("back_to_previous")
        return [Move(f"door_{key}", f"Go through {called}" + (f" to {to}" if to else "") + f", {_far(row)}"
                     + (", back to where she came from" if back else "")
                     + (", a dead end" if row.get("dead_end") else "") + _danger(row),
                     {"type": "go_to", "ref": ref},
                     "here")]
    if kind == "CONT":
        return [Move(f"open_{key}", f"Search {called}, {_far(row)}", {"type": "loot", "ref": ref}, "here")]
    if row.get("carry_it"):
        return [Move(f"carry_{key}", f"Take hold of {called}, {_far(row)}, and hold it into the places "
                     "around here that wait for it", {"type": "carry", "ref": ref}, "here")]
    if row.get("take_it"):
        return [Move(f"take_{key}", f"Take {called}, {_far(row)}: a quest waits for it",
                     {"type": "loot", "ref": ref}, "here")]
    if ref == at_hand and (row.get("quest_item") or kind == "ACTI" and name and not row.get("used")
                           and not any(row.get(k) for k in GATE)):
        opens = f": it opens the {row['opens']}" if row.get("opens") else (
            TURNS if row.get("pulls_left") else "")
        return [Move(f"use_{key}", f"Use {called} now, it is right before her{opens}", {"type": "activate"},
                     "here")]
    if row.get("quest_item"):
        return [Move(f"take_{key}", f"Walk to {called}, {_far(row)}: a quest needs it",
                     {"type": "go_to", "ref": ref}, "here")]
    if kind == "ACTI" and (row.get("opens") or any(row.get(k) for k in GATE)):
        # A closed gate is no place to go, its lever is. A lever used once would shut it again (AI-546). And
        # an open one is no place either: "Walk to Metal Gate" found nothing there to use, twice (AI-571). Nor
        # is a handle behind the drawbridge that it lets down: batch1_good_150 set out for one twice.
        return [] if row.get("used") or row.get("beyond") or not row.get("opens") else [
            Move(f"use_{key}", f"Walk to {called}, {_far(row)}, and use it: it opens the {row['opens']}",
                 {"type": "go_to", "ref": ref}, "here")]
    if kind == "ACTI" and name:
        if "stands_right" in row or row.get("pulls_left") == 0:
            return []  # a statue is turned by its handle, and that one is done
        turns = ", and use it" + TURNS if row.get("pulls_left") else ""
        return [Move(f"use_{key}", f"Walk to {called}, {_far(row)}{turns}",
                     {"type": "go_to", "ref": ref}, "here")]
    return []


def available(rows: list[Move], blocked: Callable[[Move], bool]) -> list[Move]:
    """Apply cooldowns after every other fallback so an exhausted list cannot revive a blocked input."""
    eligible = [m for m in rows if m.key == "close" or not blocked(m)]
    return eligible or [Move("wait", "Observe until another move is safe",
                             {"type": "wait", "ms": 500.0}, "idle")]


def detour(approach: str, avoid: tuple[tuple[float, float, float], ...],
           pos: list[float], yaw: float, allowed: Allowed) -> Move | None:
    """One short movement relative to the camera, then observe again.

    At a bank, traverse across the obstruction. For a higher route or another
    entrance, first back out of the approach. Never issue a jump from a height.
    """
    directions = {
        "flank_left": ("left", "back", "right"),
        "flank_right": ("right", "back", "left"),
        "shore_side": ("left", "right", "back"),
        "drop_from_above": ("back", "left", "right"),
        "alternate_entry": ("back", "right", "left"),
    }
    for direction in directions.get(approach, ()):
        angle = math.radians(yaw + {"left": -90, "right": 90, "back": 180}[direction])
        dx, dy = math.sin(angle), math.cos(angle)
        if any(math.dist(pos, point) < 400 and
               (point[0] - pos[0]) * dx + (point[1] - pos[1]) * dy > 1 for point in avoid):
            continue
        if action := allowed({"type": "move", "dir": direction, "ms": 650.0}):
            return Move("detour", f"Try {approach.replace('_', ' ')}. Move {direction} to clear it.",
                        action, "vision")
    return None
