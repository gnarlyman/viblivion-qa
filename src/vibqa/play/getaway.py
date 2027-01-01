"""Getting away from an enemy (AI-1083).

`retreat` walked backwards for up to four seconds, facing it. In 720 of them, in 168 sessions, whoever was
farther off than nine metres stood nearer to her afterwards, and with an enemy close each second cost 3.5
health. One in twenty was rid of it. Those who ran on past their enemies lost nothing, and half were rid of
them. For half of the retreats indoors a door was within 800 units.

So she turns round and runs. Through a door if she is there before any of them, and there she waits for
whoever follows alone. Else along the paths, wherever she is before they are. And she is told whether it
helped: who keeps up with her is not shaken off by running on."""

from __future__ import annotations

import heapq
import math
from typing import Any

from vibqa.play import navguide, shallows, skills, trip
from vibqa.play import protocol as P
from vibqa.play.combat.memory import combat_memory

CLEAR = 1500.0  # units: whoever is farther off is not upon her any more
LEG, LEGS = 4000.0, 3  # units of one run, and how many there are before she looks for something better
WORTH = 600.0  # a shorter run ends in a corner
SEEN = 300.0  # units beside her own trail: nobody lay in wait there as she came by
PAST = 300.0  # units that an enemy may be ahead of her: one blow in passing, where no other way is left
BEARS = 0.25  # share of her health that it may cost
# No door is named: `_door` has looked, and either they follow through it or it leads back to the others.
KEEPS_UP = "It kept up with you: running on does not shake it off. Fight it here while you have health."
NO_WAY = "There is no way off: they are at each door and on each path before you. Fight here."
ALONE = ("You are through the door, and {who} alone came after you. Fight it here and now: the others are "
         "not with it.")
THERE = ("You are through the door and rid of those behind you, but {who} is on this side. Deal with it "
         "here, or get away from it as well.")
NOT_ALONE = ("You are through the door. {who} came after you, and {n} more are on this side. Fight where "
             "only one can reach you, or get away from them all.")
RID = "Nobody is upon you now. Heal before you go on, and do not go back to them as you are."


def _after_her(obs: dict[str, Any], ref: str) -> list[dict[str, Any]]:
    """Whoever she runs from: the one she named, and every other enemy about."""
    return [r for r in P.nearby_raw(obs) if r["type"] in ("NPC_", "CREA") and not r["dead"] and r.get("pos")
            and (r["ref"] == ref or r["hostile"] == 1)]


def _door(session: Any, obs: dict[str, Any], foes: list[dict[str, Any]]) -> str | None:
    """The nearest door to another place that she reaches first. None when doors do not shake them off."""
    from vibqa.play import duel

    followers = [foe for foe in foes if foe["dist"] <= CLEAR and duel._followed(session, obs, foe["ref"])]
    if followers:
        return None
    return duel.escape_door(session, obs, lambda door: all(
        math.dist(obs["pos"], door["pos"]) < math.dist(foe["pos"], door["pos"]) for foe in foes))


def _walks(grid: Any, starts: list[list[float]], before: dict[int, float] | None = None) -> dict[int, float]:
    """How far the points of the paths are from the nearest of `starts`, within one LEG. With `before`, only
    those on a way on which one is everywhere sooner than that."""
    walked: dict[int, float] = {}
    heap: list[tuple[float, int]] = []

    def reach(i: int, far: float) -> None:
        if far <= LEG and far < walked.get(i, math.inf) and far < (before or {}).get(i, math.inf):
            walked[i] = far
            heapq.heappush(heap, (far, i))

    for pos in starts:
        if (near := navguide._nearest_node(grid, pos)) is not None:
            # The nearest point may lie behind whoever one runs from. Its neighbours are as good.
            for i in (near, *grid.adj[near]):
                reach(i, math.dist(pos, grid.pts[i][:3]))
    while heap:
        far, i = heapq.heappop(heap)
        for j in grid.adj[i] if far == walked[i] else ():
            reach(j, far + math.dist(grid.pts[i][:3], grid.pts[j][:3]))
    return walked


def _spot(grid: Any, obs: dict[str, Any], foes: list[dict[str, Any]],
          trail: list[tuple[str, Any]] = ()) -> list[float] | None:
    """The point of the paths farthest from them all, on a way on which she is everywhere first, else on one
    past somebody a step ahead. They walk the paths as well: by the straight line an ogre beside her was first
    at each point of a winding one.

    Where she has been comes before where she has not, if she is rid of them there. Seven of 52 long runs over
    new ground indoors ended beside enemies nobody had seen, and none of eleven over ground she knew. In
    Leafrot Cave she ran from three of the dead to two more, and died there."""
    walked_before = [at for cell, at in trail if cell == str(obs.get("cell_id"))]
    theirs = _walks(grid, [foe["pos"] for foe in foes])
    for late in (0.0, PAST):
        walked = _walks(grid, [obs["pos"]], {i: far + late for i, far in theirs.items()})
        if reach := [i for i, far in walked.items() if far >= WORTH]:
            clear = {i: min(math.dist(foe["pos"], grid.pts[i][:3]) for foe in foes) for i in reach}
            known = [i for i in reach if clear[i] > CLEAR and any(
                math.dist(at, grid.pts[i][:3]) <= SEEN for at in walked_before)]
            best = max(known or reach, key=clear.__getitem__)
            return [float(v) for v in grid.pts[best][:3]]
    return None


def _through(session: Any, door: str, ref: str, foes: list[dict[str, Any]]) -> dict[str, Any]:
    """Out by this door, and who came after her."""
    from vibqa.play import duel

    here = duel.space(session.cur)
    out = duel.escape(session, door, ref=ref, chased=True)
    if out["outcome"] == "pulled":
        first = out["first"]
        name = session.name_of(first, (skills._find(session.cur, first) or {}).get("base")) or "one of them"
        duel.leave_behind(session, [foe["ref"] for foe in foes if foe["ref"] != first], here)
        if all(foe["ref"] != first for foe in foes):
            return {**out, "outcome": "danger", "hint": THERE.format(who=name)}
        combat_memory(session).door_followers.add(first)
        more = sum(r["ref"] != first and r["hostile"] == 1 and r["dist"] <= CLEAR
                   for r in _after_her(session.cur, first))
        return {**out, "outcome": "danger", "followed_by": first,
                "hint": NOT_ALONE.format(who=name, n=more) if more else ALONE.format(who=name)}
    return {**out, "hint": RID} if out["outcome"] == "escaped" else out


def away(session: Any, ref: str) -> dict[str, Any]:
    """Get away from this enemy and from every other one about."""
    start = obs = session.cur
    steps = frames = 0

    def done(outcome: str, **more: Any) -> dict[str, Any]:
        return {**more, "outcome": outcome, "steps": steps + more.get("steps", 0),
                "frames": frames + more.get("frames", 0)}

    if obs.get("mode") != 1:
        return done("interrupted")
    if skills._find(obs, ref) is None:
        return done("lost")
    for _ in range(LEGS):
        foes = _after_her(obs, ref)
        if not foes or foes[0]["dist"] > CLEAR:
            return done("escaped", hint=RID)
        if all(shallows.bound(foe) for foe in foes if foe["dist"] <= CLEAR) and (
                land := shallows.ashore(session)):
            steps, frames = steps + land["steps"], frames + land["frames"]
            safe = land["outcome"] == "arrived"
            return done("escaped" if safe else "danger", hint=shallows.SAFE if safe else KEEPS_UP)
        if door := _door(session, obs, foes):
            return done(**_through(session, door, ref, foes))
        if (grid := skills.nav_for(session, obs)) is None:  # no paths are known here
            return done(**skills.retreat(session, ref))
        if (goal := _spot(grid, obs, foes, combat_memory(session).trail)) is None:
            return done("blocked", hint=NO_WAY) if obs is start else done("danger", hint=KEEPS_UP)
        leg = trip.errand(session, lambda to=goal: navguide._away(session, to), past_enemies=True)
        steps, frames, obs = steps + leg.get("steps", 0), frames + leg.get("frames", 0), session.cur
        if obs.get("mode") != 1 or obs.get("cell_id") is None:
            return done("interrupted")
        if (obs.get("hp") or 0) < (1.0 - BEARS) * (start.get("hp") or 0):
            return done("danger", hint=KEEPS_UP)
        if leg["outcome"] != "arrived" and not leg.get("frames"):
            return done("blocked", hint=leg.get("hint") or NO_WAY)
    return done("danger", hint=KEEPS_UP) if any(
        foe["dist"] <= CLEAR for foe in _after_her(obs, ref)) else done("escaped", hint=RID)
