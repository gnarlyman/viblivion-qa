"""Traps that fire for as long as somebody stands in their area.

The dart walls of Fort Bulwark hang on an area 700 units wide. Its script arms itself again after six
seconds, so whoever stays in there is shot at every six seconds, for 60 to 110 health. Urzara fought a
conjurer in it, withdrew, healed and drank in it, and died. Every single loss of that fight came from the
darts, and an atronach that stood 1,200 units off behind two walls was blamed.

So here is asked: is a trap firing at her because she stands where she stands? It is when the area arms
itself again, which its script tells, she has lost health in it since she came in, and nobody is close enough
to have done it. Then nothing else is done in there, and she goes to the nearest point of the paths outside.

And: can she pay for what she wants in there? What it takes from her in a frame is measured, and so is the
way that is left. Elara turned back 175 units before the handle that opens the only way on, eleven times: a
walk of forty health was left, and the way out cost more.

The spike pits of the Ayleids are such areas too. Their cover sinks under whoever treads on it, and comes up
again with her on it. It sinks anew ten seconds later: in Vahtacen Lorsel Brienne stood still on it to heal,
and lay in the pit again. So there is no blow to wait for. Down there she waits for the cover to rise, and
then the first thing she does is to walk off it.

The blades over the walkways of the Ayleids come down every ten seconds on whoever stands below. Elara healed
there, and got ready for a fight.
"""

from __future__ import annotations

import math
import re
from dataclasses import dataclass, field
from functools import lru_cache
from itertools import pairwise
from pathlib import Path
from typing import Any

from vibqa.play import esm_names as E
from vibqa.play import hazards, levers, smashers, swings, turning, zones
from vibqa.play import protocol as P
from vibqa.play.nav import walks

LOSS = 0.4  # health: less is rounding
BLADE = 250.0  # units: from here an enemy may have done it
FAR = 1500.0  # units of path to look for a way out
TRIES = 3  # times she leaves the same area. What she wants in there is worth its price then
PACE = 5.0  # units a frame at a run
USE = 60  # frames to turn to something in reach and use it
FIRST = 60  # frames that the first loss counts for at the least: it comes at one blow
SPARE = 1.3  # so much more than it has cost so far it may cost yet
NAME = "hazard_near"
WHY = "a trap fires at whoever stands here: out of its area"
HINT = "A trap fires at you here again and again, for as long as you stay in its area. Leave it first."
SUNK = 60.0  # units below its rim: the cover has gone down with her
LEVEL = 10.0  # and so near to it she can step off again
RISE, RISES = 500, 24  # ms from one look to the next while it comes up, and how often: it takes six seconds
_REARMS = re.compile(r"^\s*begin\s+gamemode\b(?:(?!^\s*end\s*$).)*?\bset\s+triggered\s+to\s+0\b", re.M | re.S)


@dataclass(slots=True)
class TrapMemory:
    struck: str | None = None  # the area that she has lost health in and has not left since
    bound: tuple[float, float] | None = None  # which way she went as the cover sank under her
    left: dict[str, int] = field(default_factory=dict)
    toll: dict[str, tuple[float, int]] = field(default_factory=dict)  # health lost in it, in so many frames


def _memory(session: Any) -> TrapMemory:
    memory = getattr(session, "trap_memory", None)
    if not isinstance(memory, TrapMemory):
        memory = session.trap_memory = TrapMemory()
    return memory


def rearms(source: str) -> bool:
    """Whether the script of this trigger area is ready again after a while."""
    code = re.sub(r";[^\r\n]*", "", source.casefold()).replace("\r", "")
    return "ontrigger" in code and bool(_REARMS.search(code))


@lru_cache(maxsize=2)
def _again(paths: E.Files, _: str) -> frozenset[str]:
    scripts, things = set(), {}
    for kind, form, record in E.records(paths, {b"SCPT", b"ACTI"}):
        subs = dict(E._subrecords(record))
        if kind == b"SCPT" and rearms(subs.get(b"SCTX", b"").decode("cp1252", "replace")):
            scripts.add(form)
        elif kind == b"ACTI" and len(script := subs.get(b"SCRI", b"")) == 4:
            things[form] = int.from_bytes(script, "little")
    return frozenset(P.fmt_id(form) for form, script in things.items() if script in scripts)


def load(master: Path, plugins: E.Plugins = None) -> frozenset[str]:
    """The kinds of trigger areas that arm themselves again."""
    return _again(*E.active(master, plugins))


def _around(session: Any, obs: dict[str, Any]) -> list[tuple[str, zones.Zone]]:
    """The areas near her that arm themselves again."""
    again = getattr(session, "trap_areas", None) or ()
    if not obs.get("pos") or obs.get("mode") != 1:
        return []
    near = hazards.nearby(session, obs, limit=hazards.TRAPS)
    return [(hit["ref"], zones.read(hit["zone"])) for hit in near
            if hit.get("zone") and (hit["base"] in again or hit.get("lid"))] + [
        (hit["ref"], area) for hit in near if (area := swings.area(hit, hit["pos"]))]


def _in(area: zones.Zone, pos: Any) -> bool:
    return area.crossed(pos[:3], pos[:3])


def _sunk(session: Any, obs: dict[str, Any]) -> str | None:
    """The pit that she lies in."""
    return next((hit["ref"] for hit in hazards.nearby(session, obs, limit=hazards.TRAPS) if hit.get("lid")
                 and _in(area := zones.read(hit["zone"]), obs["pos"]) and _deep(area, obs, SUNK)), None)


def _deep(area: zones.Zone, obs: dict[str, Any], most: float) -> bool:
    return obs["pos"][2] < area.pos[2] + area.half[2] - most


def observe(session: Any, before: dict[str, Any] | None, after: dict[str, Any]) -> None:
    """Called with every new observation."""
    if after.get("mode") != 1 or not after.get("pos"):
        return  # a menu: the game stands still
    memory = _memory(session)
    was, now = (before or {}).get("hp"), after.get("hp")
    lost = isinstance(was, (int, float)) and isinstance(now, (int, float)) and was - now >= LOSS
    sunk = _sunk(session, after)
    if not lost and memory.struck is None and not sunk:
        return
    here = {ref for ref, area in _around(session, after) if _in(area, after["pos"])}
    if memory.struck not in here:
        memory.struck = None
    if sunk:
        if memory.struck != sunk and (pos := (before or {}).get("pos")):
            memory.bound = after["pos"][0] - pos[0], after["pos"][1] - pos[1]
        memory.struck = sunk
    elif lost and here and not _foe_at(after):
        memory.struck = min(here)
    else:
        lost = False
    if memory.struck:
        paid, frames = memory.toll.get(memory.struck, (0.0, 0))
        memory.toll[memory.struck] = (paid + (was - now if lost else 0.0),
                                      frames + int(after.get("frames_run") or 0))


def _foe_at(obs: dict[str, Any]) -> bool:
    return any(row.get("hostile") == 1 and not row.get("dead") and row.get("pos")
               and math.dist(row["pos"], obs["pos"]) <= BLADE for row in P.nearby_raw(obs))


def within(session: Any) -> bool:
    """Whether what takes her health is a trap that has such an area, and she stands in it. That ground has an
    end on every side, so it is no barrier (see `hurting`), and to stand still is the worst she can do."""
    memory, obs = _memory(session), getattr(session, "cur", None) or {}
    return bool(memory.struck) and obs.get("mode") == 1 and not _foe_at(obs)


def firing(session: Any) -> bool:
    """Whether she has to get out of here before she does anything else."""
    if not within(session):
        return False
    memory = _memory(session)
    if memory.left.get(memory.struck, 0) < TRIES and not _at_switch(session):
        return True
    return session.cur["hp"] <= _price(memory, _length(session, session.cur["pos"]) + USE * PACE)


def _at_switch(session: Any) -> bool:
    """Whether she has something under the crosshair that is still to be used: a handle of a gate that is
    shut, or of a statue that looks the wrong way."""
    from vibqa.play import skills

    ref = skills._target_ref(session.cur)
    note = levers.row_note(session, ref) if ref else {}
    return bool(ref) and ("opens" in note and not note.get("used") or bool(turning.left(session, ref)))


def _price(memory: TrapMemory, units: float) -> float:
    """The health that so long a walk in there takes."""
    paid, frames = memory.toll.get(memory.struck, (0.0, 0))
    return SPARE * paid / max(frames, FIRST) * units / PACE


def paying(session: Any, left: float | None = None, goal: Any = None) -> bool:
    """Whether she walks on through it and pays the price. `goal` is where this walk leads, and `left` how far
    that is yet. A goal in the area has to be used and left again. She also goes on when that is the shorter
    way out."""
    if not within(session):
        return False
    if smashers.on(session):  # one ride is the whole price of a plate: it is paid, and back is as far as on
        return True
    memory, pos = _memory(session), session.cur["pos"]
    area = dict(_around(session, session.cur)).get(memory.struck)
    if area is None or goal is None:
        return not firing(session)
    rest = math.dist(pos[:3], goal[:3]) if left is None else float(left)
    if _in(area, goal):
        return session.cur["hp"] > _price(memory, rest + _length(session, goal) + USE * PACE)
    rest = min(rest, 2 * math.hypot(*area.half[:2]))  # the rest of the walk is outside
    return session.cur["hp"] > _price(memory, rest) or rest <= _length(session, pos)


def _length(session: Any, pos: Any) -> float:
    """How far it is from there out of the area."""
    areas = dict(_around(session, session.cur))
    first = areas.pop(_memory(session).struck, None)
    way = [list(pos[:3]), *_way(session, [first, *areas.values()], pos)] if first else []
    return sum(math.dist(a, b) for a, b in pairwise(way))


def _way(session: Any, areas: list[zones.Zone], pos: Any = None,
         bound: tuple[float, float] | None = None) -> list[list[float]]:
    """The shortest walk along the paths to a point outside of all of them, and through no gate that is shut.
    The hole where a drawbridge will lie is one, also while it is coming down: Elara was led out over it.
    `bound`: on that side if there is a point, for a pit can fill the whole passage that she came to cross."""
    from vibqa.play import navguide, skills

    pos = pos or session.cur["pos"]
    clear = zones.BODY + navguide.RETRACE_ARRIVE  # the walk ends that far from the point
    grid = skills.nav_for(session, session.cur)
    at = walks.anchor(grid, pos) if hasattr(grid, "near") else None
    if at:
        made, floor = levers.split(grid), levers._floor(session)
        shut = frozenset(i for i, gate in floor.of.items() if made and gate in made.walls
                         or levers.coming_down(session, gate)) if floor else frozenset()
        pts, adj = (floor.pts, floor.adj) if floor else (grid.pts, grid.adj)
        far = walks.follow(pts, adj, at[0], FAR, shut=shut)
        if off := [i for i in far if not any(area.crossed(pts[i], pts[i], clear) for area in areas)]:
            on = [i for i in off if bound and sum((pts[i][k] - pos[k]) * bound[k] for k in (0, 1)) > 0.0]
            off = on or off
            return [[float(v) for v in pts[i]] for i in walks.back(pts, adj, far, min(off, key=far.get))]
    area = areas[0]
    away = [pos[k] - area.pos[k] for k in (0, 1)]
    size = math.hypot(*away) or 1.0
    reach = max(area.half[:2]) + 2 * zones.TALL
    return [[area.pos[0] + away[0] / size * reach, area.pos[1] + away[1] / size * reach, pos[2]]]


def _rise(session: Any, area: zones.Zone) -> dict[str, Any]:
    """In a pit: stand until the cover has come up with her."""
    steps = frames = 0
    lids = [zones.read(hit["zone"]) for hit in hazards.nearby(session, session.cur, limit=hazards.TRAPS)
            if hit.get("lid")]
    while area in lids and steps < RISES and session.cur.get("mode") == 1 and _deep(area, session.cur, LEVEL):
        obs = session.step(P.compile_action({"type": "wait", "ms": RISE}, session.seq), "rise")
        steps, frames = steps + 1, frames + int(obs.get("frames_run") or 0)
    return {"steps": steps, "frames": frames}


def leave(session: Any) -> dict[str, Any] | None:
    """Go out of it, whatever that costs on the way. None when no trap fires at her."""
    return out(session) if firing(session) else None


def out(session: Any) -> dict[str, Any] | None:
    """The same when what she wanted in there is done. None when she does not stand in one."""
    from vibqa.play import navguide

    if not within(session):
        return None
    memory = _memory(session)
    ref = memory.struck
    around = dict(_around(session, session.cur))
    if ref not in around:
        memory.struck = None
        return None
    memory.left[ref] = memory.left.get(ref, 0) + 1
    area = around.pop(ref)
    up = _rise(session, area)
    if session.cur.get("mode") != 1:
        return {**up, "outcome": "menu_opened"}
    walk = navguide._walk_points(session, None, _way(session, [area, *around.values()], bound=memory.bound),
                                 through=True)
    walk = {**walk, "steps": walk["steps"] + up["steps"], "frames": walk["frames"] + up["frames"]}
    return {**walk, "hint": HINT} if memory.struck else walk
