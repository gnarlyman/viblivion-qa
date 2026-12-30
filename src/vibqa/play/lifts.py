"""The lifts in the small towers of Oblivion planes (AI-586).

A blood-stained plate, the "Corpse Masher", lies on the floor of the tower. Two trigger zones work it, one
over the plate and one a thousand units higher: whoever steps on it is carried up a second later, and whoever
steps into its shaft above calls it down. The walkway above has a switch for when it is not there, the floor
has two. The path data has a ring round it on both levels and nothing between them, so the way through such a
tower was unknown: rt_shara_12 stood at the foot of a keep that is entered from their upper floors, and found
no way in.

`navgrid.load` joins the two rings by way of the plate. Here a walk that comes to it lets itself be
carried."""
from __future__ import annotations

import math
from typing import Any

from vibqa.play import levers
from vibqa.play import protocol as P
from vibqa.play.state.memory import world_memory

AWAY = "lift_away"
CALLED = "called"
ON = 150.0  # so near its middle she stands on it
THERE = 45.0  # units of height: it has arrived
RIDE = 20 * P.SHIM_FPS  # it takes 13 seconds
STARTS = 5 * P.SHIM_FPS  # it takes one
STEP = P.SHIM_FPS // 4
COMES = 14 * P.SHIM_FPS
LEVEL = 250.0  # a switch hangs this near the height of the floor it is for


def _state(session: Any) -> dict[str, dict[str, Any]]:
    """Which of them stand above, with the hour. Kept with the storage state, like the gates."""
    state = getattr(session, "_stash", None)
    if not isinstance(state, dict):
        return world_memory(session).lifts
    return state.setdefault("lifts", {})


def is_up(session: Any, lift: Any) -> bool:
    """They lie below until somebody uses them, and again after three days."""
    from vibqa.play import loot

    row = _state(session).get(lift.ref)
    return bool(row and row["up"] and loot._hours(session) - row["at"] < levers.HOURS)


def _note(session: Any, lift: Any, up: bool) -> None:
    from vibqa.play import loot

    _state(session)[lift.ref] = {"up": up, "at": loot._hours(session)}


def here(session: Any) -> tuple[Any, ...]:
    data = getattr(session, "levers", None)
    cell = P.parse_hex_id((getattr(session, "cur", None) or {}).get("cell_id"))
    return data.lifts.get(cell, ()) if isinstance(data, levers.Levers) else ()


def _next(session: Any, wps: list[list[float]]) -> tuple[Any, bool, int] | None:
    """The lift this way leads onto next: up or down, and how many of its points that takes."""
    at = (getattr(session, "cur", None) or {}).get("pos")
    for lift in here(session) if wps and at else ():
        for up, on, off in ((True, lift.low, lift.high), (False, lift.high, lift.low)):
            if len(wps) > 1 and math.dist(wps[0], on) < 5 and math.dist(wps[1], off) < 5:
                return lift, up, 2
            if math.dist(wps[0], off) < 5 and abs(at[2] - on[2]) < abs(at[2] - off[2]):
                return lift, up, 1  # the way onto it is behind her
    return None


def ride(session: Any, wps: list[list[float]]) -> dict[str, Any] | None:
    """Be carried when the way leads up or down a lift and she stands on it. None: walk on."""
    if not (found := _next(session, wps)):
        return None
    lift, up, points = found
    pos = session.cur["pos"]
    out = {"outcome": AWAY, "steps": 0, "frames": 0, "lift": lift.ref}
    if points == 2 and is_up(session, lift) is up:
        return {**out, "hint": _hint(lift, pos)}  # it went there without her: do not step into the shaft
    if math.dist(pos[:2], lift.low[:2]) > ON:
        return None
    began = before = pos[2]
    goal = (lift.high if up else lift.low)[2]
    while out["frames"] < RIDE and session.cur.get("mode") == 1:
        z = session.cur["pos"][2]
        if abs(z - goal) <= THERE and abs(z - before) < 1:
            _note(session, lift, up)
            return {**out, "outcome": "carried", "points": points}
        if out["frames"] >= STARTS and abs(z - began) < THERE:
            break
        before = z
        obs = session.step(P.TurnFile(session.seq, STEP, False), "lift")
        out["steps"] += 1
        out["frames"] += int(obs.get("frames_run") or STEP)
    _note(session, lift, not up)  # it was not here, and her step has called it
    return {**out, "hint": _hint(lift, pos)}


def _hint(lift: Any, pos: list[float]) -> str:
    switch = _switch(lift, pos)
    by = f"{switch.name} {switch.ref} beside it calls it" if switch else "nothing here calls it"
    return f"The lift stands on the other level: {by}. Do not step into the shaft before it has come."


def _switch(lift: Any, pos: list[float]) -> Any:
    rows = [s for s in lift.calls if abs(s.pos[2] - pos[2]) <= LEVEL]
    return min(rows, key=lambda s: math.dist(s.pos, pos), default=None)


def call(session: Any, ref: str) -> dict[str, Any]:
    """Have it come to the level she stands on."""
    from vibqa.play import skills

    lift = next((x for x in here(session) if x.ref == ref), None)
    switch = _switch(lift, session.cur["pos"]) if lift else None
    if switch is None:
        return {"outcome": AWAY, "steps": 0, "frames": 0}
    above = abs(session.cur["pos"][2] - lift.high[2]) < abs(session.cur["pos"][2] - lift.low[2])
    out = {k: v for k, v in skills._go_to(session, switch.ref).items()}
    if skills._target_ref(session.cur) != switch.ref or session.cur.get("mode") != 1:
        return {**out, "outcome": out.get("outcome") if out.get("outcome") != "arrived" else AWAY}
    actions = [{"type": "activate"}] if is_up(session, lift) is not above else []
    for action in [*actions, *[{"type": "wait", "ms": 1000}] * (COMES // P.SHIM_FPS)]:
        if session.cur.get("mode") != 1:
            break
        obs = session.step(P.compile_action(action, session.seq), "lift")
        out["steps"] = int(out.get("steps") or 0) + 1
        out["frames"] = int(out.get("frames") or 0) + int(obs.get("frames_run") or 0)
    _note(session, lift, above)
    return {**out, "outcome": CALLED}
