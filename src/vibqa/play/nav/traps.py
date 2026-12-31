"""Traps that fire for as long as somebody stands in their area.

The dart walls of Fort Bulwark hang on an area 700 units wide. Its script arms itself again after six
seconds, so whoever stays in there is shot at every six seconds, for 60 to 110 health. Urzara fought a
conjurer in it, withdrew, healed and drank in it, and died. Every single loss of that fight came from the
darts, and an atronach that stood 1,200 units off behind two walls was blamed.

So here is asked: is a trap firing at her because she stands where she stands? It is when the area arms
itself again, which its script tells, she has lost health in it since she came in, and nobody is close enough
to have done it. Then nothing else is done in there, and she goes to the nearest point of the paths outside.
"""

from __future__ import annotations

import math
import re
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path
from typing import Any

from vibqa.play import esm_names as E
from vibqa.play import hazards, zones
from vibqa.play import protocol as P
from vibqa.play.nav import walks

LOSS = 0.4  # health: less is rounding
BLADE = 250.0  # units: from here an enemy may have done it
FAR = 1500.0  # units of path to look for a way out
TRIES = 3  # times she leaves the same area. What she wants in there is worth its price then,
SPARE = 2  # as long as she can pay it so many times
NAME = "hazard_near"
WHY = "a trap fires at whoever stands here: out of its area"
HINT = "A trap fires at you here again and again, for as long as you stay in its area. Leave it first."
_REARMS = re.compile(r"^\s*begin\s+gamemode\b(?:(?!^\s*end\s*$).)*?\bset\s+triggered\s+to\s+0\b", re.M | re.S)


@dataclass(slots=True)
class TrapMemory:
    struck: str | None = None  # the area that she has lost health in and has not left since
    left: dict[str, int] = field(default_factory=dict)
    cost: dict[str, float] = field(default_factory=dict)  # the most that one look showed her losing in it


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
    again = getattr(session, "trap_areas", None)
    if not again or not obs.get("pos") or obs.get("mode") != 1:
        return []
    return [(hit["ref"], zones.read(hit["zone"])) for hit in hazards.nearby(session, obs, limit=hazards.TRAPS)
            if hit.get("zone") and hit["base"] in again]


def _in(area: zones.Zone, pos: Any) -> bool:
    return area.crossed(pos[:3], pos[:3])


def observe(session: Any, before: dict[str, Any] | None, after: dict[str, Any]) -> None:
    """Called with every new observation."""
    if after.get("mode") != 1 or not after.get("pos"):
        return  # a menu: the game stands still
    memory = _memory(session)
    was, now = (before or {}).get("hp"), after.get("hp")
    lost = isinstance(was, (int, float)) and isinstance(now, (int, float)) and was - now >= LOSS
    if not lost and memory.struck is None:
        return
    here = {ref for ref, area in _around(session, after) if _in(area, after["pos"])}
    if memory.struck not in here:
        memory.struck = None
    if lost and here and not _foe_at(after):
        memory.struck = min(here)
        memory.cost[memory.struck] = max(was - now, memory.cost.get(memory.struck, 0.0))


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
    memory, hp = _memory(session), session.cur["hp"]
    return memory.left.get(memory.struck, 0) < TRIES or hp <= SPARE * memory.cost[memory.struck]


def paying(session: Any) -> bool:
    """Whether she walks on through it and pays the price: she has left it often enough, and can afford it."""
    return within(session) and not firing(session)


def _way(session: Any, areas: list[zones.Zone]) -> list[list[float]]:
    """The shortest walk along the paths to a point outside of all of them."""
    from vibqa.play import navguide, skills

    pos = session.cur["pos"]
    clear = zones.BODY + navguide.RETRACE_ARRIVE  # the walk ends that far from the point
    grid = skills.nav_for(session, session.cur)
    at = walks.anchor(grid, pos) if hasattr(grid, "near") else None
    far = walks.follow(grid.pts, grid.adj, at[0], FAR) if at else {}
    if off := [i for i in far if not any(area.crossed(grid.pts[i], grid.pts[i], clear) for area in areas)]:
        return [[float(v) for v in grid.pts[i]] for i in walks.back(grid.pts, grid.adj, far, min(
            off, key=far.get))]
    area = areas[0]
    away = [pos[k] - area.pos[k] for k in (0, 1)]
    size = math.hypot(*away) or 1.0
    reach = max(area.half[:2]) + 2 * zones.TALL
    return [[area.pos[0] + away[0] / size * reach, area.pos[1] + away[1] / size * reach, pos[2]]]


def leave(session: Any) -> dict[str, Any] | None:
    """Go out of it, whatever that costs on the way. None when no trap fires at her."""
    from vibqa.play import navguide

    if not firing(session):
        return None
    memory = _memory(session)
    ref = memory.struck
    around = dict(_around(session, session.cur))
    if ref not in around:
        memory.struck = None
        return None
    memory.left[ref] = memory.left.get(ref, 0) + 1
    way = _way(session, [around.pop(ref), *around.values()])
    out = navguide._walk_points(session, None, way, through=True)
    return {**out, "hint": HINT} if memory.struck else out
