"""Air under water (AI-493).

The Test of Courage is a flooded shaft 4,700 deep, with a potion of water breathing in a chest at its top.
onward_try_054 took the potion and dived. At a third of its air the walk ended, 870 from the hatch at the
bottom and 3,800 below the surface. It opened its pack, closed it again and swam up. The air was gone after
480 of them, and from there every walk was broken off after a few steps, because drowning takes health.

The potions lie there for the swimmer to find: one chest above the water, one half way down. rt_shara_26
passed both at less than 300 units and drowned at the bottom (AI-637). So what holds one is taken in passing,
under water too, when the way leads down and she has none.

And before a walk ends for want of air, she uses what lets her breathe: a potion first, for the pack stops the
game, else a spell she knows. A walk that is nearly there goes on. And the loss of health to drowning ends no
walk: standing still costs more.
"""

from __future__ import annotations

import math
from typing import Any

from vibqa.play import protocol as P
from vibqa.play.combat.memory import combat_memory

EFFECT, CODE = "Water Breathing", "WABR"
AFLOAT = "WAWA"  # Water Walking
PACE = 60.0  # units a second that a swimmer covers, upwards (onward_try_054: 480 in 8 s)
SPARE = 3.0  # seconds of air to have left at the goal
CASTS = 2
ATTEMPT = 5.0  # seconds that a potion or a spell for it takes, if it works or not
TOO_LOW = "skill level is too low"  # what the game says to a spell that she cannot cast yet
ASIDE = 600.0  # units from her way to a potion for it
SWIM = 250.0  # units a second that she swims along (rt_shara_26: 6,900 in 26 s)
LOSS = 60.0  # health a second that drowning takes (rt_shara_26: 297 in five seconds)
DOOR_TRIES = 3
GASP = 8.0  # seconds of air: with less she does what saves her life, before anything else
UP = 100.0  # her feet are this far below the surface when her head is in the air
CAME_UP = ("Your air ran out under water, and you came up for it. What lets you breathe there has to work "
           "before you go down again, and for as long as you stay.")
DROWNED = ("You drowned in this fight: your air ran out, and that killed you, not the enemy. "
           "Fight it from the shore or at the surface, or go up for air in time.")


def drowning(obs: dict[str, Any]) -> bool:
    body = obs.get("body")
    air = body.get("breath") if isinstance(body, dict) and body.get("underwater") == 1 else None
    return isinstance(air, (int, float)) and 0 <= air <= 0.05


def _gives(info: dict[str, Any] | None, kind: str) -> bool:
    effects = (info or {}).get("effects") or []
    return bool((info or {}).get("name")) and info.get("kind", kind) == kind and any(
        e.get("effect") == EFFECT for e in effects) and all(
        e.get("range") == "self" and e.get("hostile") is False for e in effects)


def _working(obs: dict[str, Any]) -> bool:
    return any(isinstance(e, dict) and e.get("active") and e.get("code") == CODE
               for e in (obs.get("possessions") or {}).get("effects") or ())


def _rows(session: Any, field: str, kind: str) -> list[tuple[str, int]]:
    """(name, count) of the potions or spells she has for it."""
    magic, book = getattr(session, "magic", None), (session.cur.get("possessions") or {})
    out = []
    for row in (book.get(field) or ()) if magic is not None else ():
        info = magic.describe(P.fmt_id(P.parse_hex_id(row.get("id"))) or "")
        if _gives(info, kind) and (kind == "spell" or row.get("ft") == 40 and (row.get("count") or 0) > 0):
            out.append((info["name"], row.get("count") or 1))
    return out


def _diving(session: Any, obs: dict[str, Any], goal: list[float] | None) -> bool:
    """She is under water, or where she is going lies in it."""
    if (obs.get("body") or {}).get("underwater") == 1:
        return True
    level = getattr(getattr(session, "world", None), "water", None)
    level = level(obs.get("cell_id")) if level and obs.get("cell_id") and P.is_interior(obs) else None
    return level is not None and goal is not None and goal[2] < level - UP


def sink(session: Any, goal: Any) -> bool:
    """Take off what holds her on top of the water, when she is going to a place below it. Whether anything
    came off. Elara walked about for five minutes over the sunken door of Deepscorn Hollow, with a necklace of
    Water Walking on, before the planner had her drop it."""
    from vibqa.play import loot

    obs, tries = session.cur, combat_memory(session).air_tries
    level = getattr(getattr(session, "world", None), "water", lambda cell: None)(obs.get("cell_id"))
    if level is None or not goal or goal[2] >= level - UP or tries.get("worn", 0) >= DOOR_TRIES:
        return False
    items = {e.get("source_id") for e in (obs.get("possessions") or {}).get("effects") or ()
             if isinstance(e, dict) and e.get("active") and e.get("code") == AFLOAT}
    names = [name for fid in sorted(filter(None, items)) if (name := session.name_of(None, fid))
             and loot._equipped(session, name)]
    if not names:
        return False
    tries["worn"] = tries.get("worn", 0) + 1
    if off := loot._Search(session).take_off(names):
        tries.pop("worn")
    return bool(off)


def beside(session: Any, obs: dict[str, Any], tried: set[str], goal: list[float] | None) -> dict | None:
    """The nearest thing on her way that holds a potion for it, while she goes under water and has none."""
    from vibqa.play import loot

    magic, holders = getattr(session, "magic", None), getattr(session, "holders", None) or {}
    pos = obs.get("pos")
    if not pos or magic is None or not _diving(session, obs, goal) or _working(obs) or (
            _rows(session, "items", "potion")):
        return None

    def holds(row: dict[str, Any]) -> bool:
        inside = holders.get(row["base"]) or () if row["type"] == "CONT" else (
            (row["base"],) if row["type"] == "ALCH" else ())
        return any(_gives(magic.describe(fid), "potion") for fid in inside)

    air = (obs.get("body") or {}).get("breath")
    under = (obs.get("body") or {}).get("underwater") == 1 and isinstance(air, (int, float))
    skip = tried | loot.emptied(session) | set(loot.unreached(session)) | (
        combat_memory(session).opened_bodies)
    rows = [(math.dist(pos[:3], row["pos"][:3]), row["ref"], row) for row in P.nearby_raw(obs)
            if row["type"] in ("CONT", "ALCH") and row["ref"] not in skip and row.get("pos") and holds(row)]
    rows = [r for r in rows if r[0] <= ASIDE and not (under and r[0] / SWIM + SPARE > air)]
    return min(rows, key=lambda r: r[:2])[2] if rows else None


def held(obs: dict[str, Any]) -> bool:
    """She is under water and lives on the air she took down."""
    from vibqa.play import skills

    return skills._breath_pct(obs) is not None and not _working(obs)


def short(obs: dict[str, Any]) -> bool:
    """And that is nearly gone."""
    from vibqa.play import skills

    return held(obs) and (obs["body"]["breath"] <= GASP or skills._breath_pct(obs) < skills.LOW_BREATH_PCT)


def due(session: Any, obs: dict[str, Any]) -> bool:
    """Whether `rescue` has something to do. batch1_knight_015 waited ten seconds for a plan with eleven
    seconds of air left (AI-779)."""
    return obs.get("mode") == 1 and short(obs) and combat_memory(session).air_tries.get("up", 0) < DOOR_TRIES


def _rise(session: Any, obs: dict[str, Any]) -> float:
    """Seconds up to the air, endless where the water has no known height or a ceiling was in the way."""
    level = getattr(getattr(session, "world", None), "water", None)
    level = level(obs.get("cell_id")) if level and obs.get("cell_id") else None
    if level is None or combat_memory(session).air_tries.get("roof"):
        return math.inf
    return max(0.0, level - UP - obs["pos"][2]) / PACE


def must_rise(session: Any, obs: dict[str, Any]) -> bool:
    """Whether a fight has to pause for air: what is left just takes her up, or it is short in any case."""
    if not held(obs):
        return False
    rise = _rise(session, obs)
    return short(obs) or rise < math.inf and obs["body"]["breath"] <= rise + SPARE


AIR = ("breathing", "surfaced", "not_underwater")  # the ends of `rise` with which she has it


def rise(session: Any) -> dict[str, Any]:
    """Get air in a fight: with a potion or a spell where she is, else at the surface."""
    from vibqa.play import skills

    if getattr(session, "new_game", False) and fetch(session):
        return {"outcome": "breathing", "steps": 0, "frames": 0}
    if combat_memory(session).air_tries.get("roof"):
        return {"outcome": "ceiling", "steps": 0, "frames": 0}
    return skills.surface(session)


def rescue(session: Any, obs: dict[str, Any]) -> dict[str, Any] | None:
    """What to do at the end of a step when she is nearly out of air and nothing gives her more: through the
    nearest door she can still get to, or up when that is no farther. Nobody thinks it over: each question
    costs her seconds. batch1_knight_015 made for a door 720 away, with the air 40 above her (AI-779)."""
    from vibqa.play import esm_names, loot, skills

    if obs.get("mode") != 1:
        return None
    if skills._breath_pct(obs) is None:
        combat_memory(session).air_tries.clear()  # her head is in the air
        return None
    if not short(obs):
        return None
    air = obs["body"]["breath"]
    index, mine, doors = getattr(session, "names_index", None), None, []
    for row in P.nearby_raw(obs):
        if row["type"] == "DOOR" and row.get("pos") and skills.is_load_door(session, row["ref"]):
            key = esm_names.reciprocal_key(index, row["ref"]) if hasattr(index, "lock_keys") else None
            if key:
                mine = loot.belongings_counts(session) if mine is None else mine
            if not key or key in mine:
                doors.append(row)
    left = air + (obs.get("hp") or 0.0) / LOSS
    near = sorted((math.dist(obs["pos"][:3], r["pos"][:3]), r["ref"]) for r in doors)
    tries = combat_memory(session).air_tries
    rise = _rise(session, obs) if tries.get("up", 0) < DOOR_TRIES else math.inf
    for gap, ref in near:
        if gap / SWIM <= min(left, rise) and tries.get(ref, 0) < DOOR_TRIES:
            tries[ref] = tries.get(ref, 0) + 1
            at_it = skills._target_ref(obs) == ref
            return {"action": {"type": "activate"} if at_it else {"type": "go_to", "ref": ref},
                    "why": f"{air:.0f} seconds of air left: out by the nearest door"}
    if tries.get("up", 0) < DOOR_TRIES:
        tries["up"] = tries.get("up", 0) + 1
        return {"action": {"type": "surface"}, "why": f"{air:.0f} seconds of air left: up"}
    return None


def fetch(session: Any) -> bool:
    """Drink or cast what lets her breathe under water. Whether it works now."""
    from vibqa.play import combat_magic
    from vibqa.play.magic import _key

    if _working(session.cur):
        return True
    if names := {_key(name) for name, _ in _rows(session, "items", "potion")}:
        combat_magic.drink(
            session, EFFECT, names=names, stock=lambda: sum(n for _, n in _rows(session, "items", "potion")),
            fits=lambda r: r.get("category") == "Potions" and _key(r["label"]) in names)
        if _working(session.cur):
            return True
    tries = combat_memory(session).air_tries
    for name, _ in _rows(session, "spells", "spell")[
            :0 if tries.get("refused") or combat_magic.silenced(session.cur) else 1]:
        if session.cur.get("mode") != 1 or not combat_magic.select(session, name)[0]:
            return False
        for _ in range(CASTS):
            session.step(P.compile_action({"type": "press", "key": "cast"}, session.seq), "breath_cast")
            if any(TOO_LOW in str(line).casefold() for line in session.cur.get("hud") or ()):
                tries["refused"] = 1
                return False
            session.step(P.TurnFile(session.seq, P.SHIM_FPS, False), "breath_cast_end")
            if session.cur.get("mode") != 1 or _working(session.cur):
                break
    return _working(session.cur)


def helped(session: Any, obs: dict[str, Any]) -> bool:
    """The air and her health do not last up to the surface: what lets her breathe is the only way there.
    Whether it works now. batch1_knight_215 knew Buoyancy, had its full magicka, and swam up for 31 seconds
    from 3,000 below with 23 seconds of air. It drowned 220 units under the surface."""
    if not held(obs) or not getattr(session, "new_game", False):
        return False
    up, air, tries = _rise(session, obs), obs["body"]["breath"], combat_memory(session).air_tries
    if up == math.inf or up <= air + (obs.get("hp") or 0.0) / LOSS or tries.get("vain", 0) >= CASTS:
        return False
    if fetch(session):
        return True
    tries["vain"] = tries.get("vain", 0) + 1
    return False


def ends(session: Any, obs: dict[str, Any], share: float | None = None, *, left: float | None = None) -> bool:
    """Whether a walk has to end because less than `share` percent of her air is left, or under the open sky
    just enough to get up. `left`: how far she still has to go.

    vanilla_new_evil_009 had 5.6 seconds of it on the bed of the Niben, 320 below the air. That takes 5.3, and
    ten more went into a spell that she could not cast. The next session drowned there in the same way.

    What helps her is used while there is still time to get up without it: a spell of thirty seconds can then
    be cast again and again on one long dive."""
    from vibqa.play import skills

    now = skills._breath_pct(obs)
    if now is None:
        return False
    air = (obs.get("body") or {}).get("breath") or 0.0
    up = _rise(session, obs) if P.is_interior(obs) is False else math.inf
    spare = math.inf if up == math.inf else air - up - SPARE
    there = left is not None and left / PACE + SPARE <= air
    if not there and helped(session, obs):
        return False
    early = ATTEMPT < spare <= 2 * ATTEMPT and not there
    if early and getattr(session, "new_game", False) and fetch(session):
        return False
    if spare > 0 and now >= (skills.LOW_BREATH_PCT if share is None else share):
        return False
    if spare > ATTEMPT and getattr(session, "new_game", False) and fetch(session):
        return False
    return not there
