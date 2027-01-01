"""The way for the character of a session: what she can do and what stands open for her goes into `plan`, and
its answer comes back in the words of an action's result."""

from __future__ import annotations

import math
from typing import Any

from vibqa.play import floorroute, levers
from vibqa.play.nav import NoWay, Way
from vibqa.play.nav.memory import door_memory
from vibqa.play.nav.plan import Atlas, Can, with_locks
from vibqa.play.protocol import fmt_id, is_interior, nearby_raw, parse_hex_id
from vibqa.play.state import WorldSnapshot

BY_CHANCE = "a place drawn by lot: look again from there"


def _cell(obs: dict[str, Any]) -> int | None:
    return parse_hex_id(str(obs.get("cell_id") or obs.get("cell") or ""))


def came_by(session: Any) -> int | None:
    """The plane of Oblivion she was in last: its caves and towers lead back to it. The world index learns it,
    with what she knows of the doors in there that are drawn by lot."""
    world = getattr(session, "world", None)
    if not hasattr(world, "came_by"):
        return None
    been = reversed(getattr(session, "area_history", None) or ())
    lands = (world.plane(parse_hex_id(cell)) for cell in been)
    world.came_by = next((land for land in lands if land is not None), world.came_by)
    state = getattr(session, "_stash", None) or {}
    world.gate_in = state.get("gate_in")
    world.fallen = {parse_hex_id(door): parse_hex_id(to) for door, to in state.get("lots", {}).items()}
    return world.came_by


def _opens(session: Any) -> frozenset[int]:
    """The locked doors that are none for her: she has seen them open, or carries the key."""
    index = getattr(session, "names_index", None)
    bag = (getattr(session, "cur", None) or {}).get("possessions") or {}
    pack = {parse_hex_id(item.get("id")) for item in bag.get("items") or () if item.get("count")}
    keys = {**getattr(index, "reciprocal_lock_keys", {}), **getattr(index, "lock_keys", {})}
    return frozenset(map(parse_hex_id, door_memory(session).seen_open)) | {
        parse_hex_id(door) for door, key in keys.items() if parse_hex_id(key) in pack}


def gave_out(session: Any) -> frozenset[str]:
    """Doors to leave out for now. Once she has come through another one, the walk to them is a new one."""
    came = getattr(session, "came_by", None)
    return frozenset(ref for ref, by in door_memory(session).gave_out.items() if by == came)


def round_about(session: Any, obs: dict[str, Any], door: str, goal: tuple[int, Any]) -> bool:
    """A walk to this door got stuck. Whether others lead to the goal too: then this one is left out."""
    plan = atlas(session, obs)
    if plan is None or not obs.get("pos") or not {_cell(obs), goal[0]} <= plan.world._cells.keys():
        return False
    without = plan.can._replace(shut=plan.can.shut | {parse_hex_id(door)})
    found = plan.plan((_cell(obs), obs["pos"]), goal, without)
    if not isinstance(found, Way) or found.unsure or not found.steps:
        return False
    door_memory(session).gave_out[door] = getattr(session, "came_by", None)
    return True


def firm(plan: Atlas, cell: int, at: Any) -> tuple[int, Any]:
    """In the water or on a rock no path tells which floor she is on: then it is that of the nearest path."""
    space, part = plan.place(cell, at)
    paths = plan._paths(space) if part is None and at is not None else None
    if paths is None or not len(paths.pts):
        return cell, at
    return cell, tuple(min(paths.pts, key=lambda p: math.dist(p[:3], at[:3]))[:3])


def only_back(session: Any, obs: dict[str, Any], ref: Any) -> bool:
    """Whether this door elsewhere leads to the very floor she stands on."""
    world, door = getattr(session, "world", None), parse_hex_id(str(ref or ""))
    rec = getattr(world, "_by_ref", {}).get(door)
    if rec is None or not obs.get("pos") or (plan := atlas(session, obs)) is None:
        return False
    beyond, cell = world._by_ref.get(rec.link), _cell(obs)
    if beyond is None or cell not in world._cells or world._space(rec.cell) == world._space(cell):
        return False
    if world._space(beyond.cell) != world._space(cell) or not apart(session, obs):
        return False
    out = plan.stand(beyond, out=True)[1]
    return out is not None and plan.place(*firm(plan, beyond.cell, out)) == (
        plan.place(*firm(plan, cell, obs["pos"])))


def atlas(session: Any, obs: dict[str, Any] | None = None) -> Atlas | None:
    """The plan, with all that is known of her now. None without the game's data."""
    world, nav = getattr(session, "world", None), getattr(session, "nav", None)
    found: Atlas | None = getattr(world, "atlas", None)
    if found is None:
        return None
    if nav is not None and found.nav is not nav:
        found.walk_on(nav)
    came_by(session)
    shut = frozenset(map(parse_hex_id, levers.doors_off(session) | gave_out(session)))
    can = Can(shut, levers.stand_open(session), tuple(levers.drops(session).values()), _opens(session))
    found.can = with_locks(can, WorldSnapshot.from_obs(obs), found.world) if obs else can
    return found


def way(session: Any, obs: dict[str, Any], cell: int, at: Any) -> Way | NoWay | None:
    """The way from where she is to a spot in that cell. None when nothing is known to go by."""
    here, plan = _cell(obs), atlas(session, obs)
    if plan is None or not obs.get("pos") or not {here, cell} <= plan.world._cells.keys():
        return None
    return plan.plan((here, obs["pos"]), (cell, at))


def locked_out(session: Any, obs: dict[str, Any], cell: int, at: Any, round_it: Way | None = None) -> Any:
    """The first door she knows to be locked on a way that would be there without such doors, or that would
    lead through fewer doors than the way `round_it`. Elara was led out of Vilverin Wendesel and up through
    the whole ruin, and nobody spoke of the locked gate on the short way or of its key in a chest near by."""
    told = getattr(getattr(session, "nav", None), "told", None) or {}
    shut = {ref: gate for ref, gate in levers.locked_doors(session).items() if told.get(ref) is False}
    if not shut:
        return None
    kept = dict(told)

    def without(refs: Any) -> Any:
        plan = session.world.atlas
        behind = frozenset(map(parse_hex_id, levers.only_behind(session, refs)))
        can = plan.can._replace(shut=plan.can.shut - behind)
        for ref in refs:
            told.pop(ref, None)
        try:
            return plan.plan((_cell(obs), obs["pos"]), (cell, at), can)
        finally:
            told.clear()
            told.update(kept)

    def helps(found: Any) -> bool:
        return isinstance(found, Way) and (round_it is None or len(found.steps) < len(round_it.steps))

    if not helps(found := without(shut)):
        return None
    rooms = [_cell(obs), *(session.world._by_ref[rec.link].cell for rec, _ in found.steps if rec.link)]
    near = [gate for room in rooms for gate in shut.values() if gate.cell == room]
    # Another locked door in one of these rooms need not be on the way.
    return next((gate for gate in near if len(near) > 1 and not helps(without(shut.keys() - {gate.ref}))),
                near[0] if near else None)


def apart(session: Any, obs: dict[str, Any]) -> bool:
    """Whether she is where only doors may join two places: under a roof, or in a plane of Oblivion."""
    cell = _cell(obs)
    return bool(is_interior(obs)) or floorroute._space(getattr(session, "world", None), cell) != cell


def _spot(session: Any, obs: dict[str, Any], target: dict[str, Any]) -> tuple[int, Any]:
    """The cell of a thing near her, and where one stands to use it."""
    world, cell = session.world, _cell(obs)
    rec = world._by_ref.get(parse_hex_id(str(target.get("ref") or "")))
    if rec is not None and rec.cell in world._cells and world._space(rec.cell) == world._space(cell):
        return rec.cell, floorroute._front(rec)
    return cell, target.get("pos")


def bound_for(session: Any, obs: dict[str, Any], ref: str | None) -> tuple[int, Any] | None:
    """The spot she is on her way to when she goes to `ref`, for `head_for` once she is behind a door."""
    if not ref or atlas(session, obs) is None:
        return None
    row = next((r for r in nearby_raw(obs) if r["ref"] == ref), {})
    cell, at = (_cell(obs), row["pos"]) if row.get("type") in ("NPC_", "CREA") else _spot(
        session, obs, {"ref": ref, "pos": row.get("pos")})
    return (cell, at) if at else None


def head_for(session: Any, spot: tuple[int, Any]) -> None:
    """The doors to that spot are the ones `pending` tells from now on."""
    session.world.atlas.heading = spot


def steps(session: Any, found: Way, pos: Any) -> list[dict[str, Any]]:
    """The doors of the way, as far as anybody can tell where they lead."""
    world, out = session.world, []
    for rec in world.atlas.certain(found):
        row = {"ref": fmt_id(rec.ref)}
        if hasattr(rec, "opens"):
            row["leads_to"] = f"nowhere: it opens the {rec.opens[0].name}"
        elif rec.link is None:
            row["leads_to"] = "the level below: it drops the floor she stands on"
        else:
            beyond = world._by_ref[rec.link].cell
            row["leads_to"] = BY_CHANCE if world.atlas.drawn(rec) else world._cell_name(beyond) or fmt_id(
                beyond)
        if not out and (front := floorroute._front(rec)):
            row |= {"dist": round(found.first), "dz": round(front[2] - pos[2])}
        out.append(row)
    return out


def by_doors(session: Any, obs: dict[str, Any], target: dict[str, Any] | None) -> dict[str, Any] | None:
    """The doors to `target`, a thing near her, when no walk leads there from this floor."""
    if not target or atlas(session, obs) is None or not obs.get("pos") or not apart(session, obs):
        return None
    cell, at = _spot(session, obs, target)
    found = way(session, obs, cell, at) if at else None
    if not isinstance(found, Way) or not found.steps:
        return None
    session.world.atlas.heading = cell, at
    rows = steps(session, found, obs["pos"])
    return {
        "via_ref": rows[0]["ref"], "via_leads_to": rows[0]["leads_to"], "door_chain": rows,
        "hint": "That is on another floor that no walk here reaches. go_to via_ref and activate it, "
                "then follow door_chain door by door: each door's far side is the floor of the next.",
    }


def pending(session: Any, obs: dict[str, Any]) -> list[dict[str, Any]] | None:
    """The doors still ahead on the way she was last told, from where she stands now. It is forgotten once she
    is there, or in the open air."""
    plan = getattr(getattr(session, "world", None), "atlas", None)
    if plan is None or plan.heading is None or not obs.get("pos"):
        return None
    found = way(session, obs, *plan.heading) if apart(session, obs) else None
    if isinstance(found, Way) and found.steps:
        return [{k: row[k] for k in ("ref", "leads_to")} for row in steps(session, found, obs["pos"])]
    plan.heading = None
    return None


def off_the_paths(session: Any, obs: dict[str, Any], ref: str | None, goal: Any) -> dict[str, Any] | None:
    """She stands on a floor that no path is on, and `goal` is on another: the way round by the doors.

    The door from the Catacombs of Sancre Tor opens onto a pool in the Entry Hall. A character walked at the
    paths from there for four minutes, though the Catacombs have a second door to that hall."""
    if not obs.get("pos") or not is_interior(obs) or (plan := atlas(session, obs)) is None:
        return None
    part = plan.place(_cell(obs), obs["pos"])[1]
    return by_doors(session, obs, {"ref": ref, "pos": goal}) if part is not None and part < 0 else None


def cut_off(session: Any, obs: dict[str, Any], goal: Any) -> bool:
    """Whether that is on another level of this place, and no way there is known."""
    if not goal or not obs.get("pos") or not apart(session, obs) or (plan := atlas(session, obs)) is None:
        return False
    cell = _cell(obs)
    here, there = plan.place(cell, obs["pos"]), plan.place(cell, goal)
    if None in (here[1], there[1]) or here == there:
        return False
    return plan.reach(cell, obs["pos"], exact=False).to(there, goal) is None


def cut_off_from_home(session: Any, obs: dict[str, Any]) -> bool:
    """Whether she is behind an Oblivion Gate and no way back to it is known."""
    world, pos = getattr(session, "world", None), obs.get("pos")
    if not pos or not hasattr(world, "behind_gate") or not world.behind_gate(obs.get("cell_id")) or (
            plan := atlas(session, obs)) is None:
        return False
    gate, cell = world.gate_of(world.came_by), _cell(obs)
    if gate is None or (at := floorroute._front(gate)) is None:
        return False
    space, part = here = plan.place(cell, pos)
    if part is not None:  # else in the air, or off the paths: as it was in this place
        there = plan.place(gate.cell, at)
        plan.lost[space] = there[1] is not None and here != there and (
            plan.reach(cell, pos, exact=False).to(there, at) is None)
    return plan.lost.get(space, False)


def worked(session: Any, ref: str | None) -> dict[str, Any] | None:
    """The switch that is a step of the way, told like a door: of a great gate, or of a floor that falls."""
    world, nav = getattr(session, "world", None), getattr(session, "nav", None)
    pulls = floorroute._pulls(nav, frozenset()) if nav is not None else ()
    rec = levers.drops(session).get(ref) or next((p for p in pulls if fmt_id(p.ref) == ref), None)
    return world.step(rec) if rec is not None else None
