"""The lifts in the small towers of Oblivion planes (AI-586).

A blood-stained plate, the "Corpse Masher", lies on the floor of the tower. Two trigger zones work it, one
over the plate and one a thousand units higher, and so do the switches on both levels. By the scripts of the
game each of them only turns it over: up when it is down, and down when it is up. So a switch used while the
lift stands beside it sends it away. While it moves, whatever is used is lost. A zone does it again every six
seconds: whoever stays on the plate is carried up and down for good.

The path data has a ring round the plate on both levels and nothing between them. `navgrid.load` joins the two
rings by way of the plate. Here a walk that comes to it lets itself be carried.

Where the plate is can be seen in every frame: the middle of its shape moves with it. A timer once said
"the lift is away" while it was carrying her up. She gave the tower up for that, and on the way out she
stepped into the empty shaft."""
from __future__ import annotations

import math
from collections.abc import Callable
from typing import Any

from vibqa.play import levers
from vibqa.play import protocol as P
from vibqa.play.state.memory import world_memory

AWAY = "lift_away"
CALLED = "called"
WAITS = "lift_waited_for"  # it is on its way, or it has not left yet
CARRIED = "carried"
ON = 150.0  # so near its middle she stands on it
THERE = 60.0  # units of height between her feet and the plate, at most
ABOVE = 22.0  # her feet are this much above the point that its lower level is given by
END = 25.0  # so near its end it is all but there: it swings past by 17 and comes back
CREEP = 0.6  # units a frame. Faster than that it is under way
FRESH = 13 * P.SHIM_FPS  # one way takes that long: two looks further apart tell nothing
STEP = P.SHIM_FPS // 4
LEAVES = 9 * P.SHIM_FPS  # a zone waits up to six seconds, and the plate one more
RIDE = 40 * P.SHIM_FPS  # one way takes 13 seconds. She may have to go down and up again
COMES = 14 * P.SHIM_FPS  # when nobody can see it
STARTS = 3 * P.SHIM_FPS  # after the switch
PRESSES = 3
LEVEL = 250.0  # a switch hangs this near the height of the floor it is for
AIMED = 60.0  # who walks to the plate itself has this spot for a goal


def _state(session: Any) -> dict[str, dict[str, Any]]:
    """Which of them stand above, with the hour. Kept with the storage state, like the gates."""
    state = getattr(session, "_stash", None)
    if not isinstance(state, dict):
        return world_memory(session).lifts
    return state.setdefault("lifts", {})


def is_up(session: Any, lift: Any) -> bool:
    """As far as she knows. They lie below until somebody uses them, and again after three days."""
    from vibqa.play import loot

    row = _state(session).get(lift.ref)
    return bool(row and row["up"] and loot._hours(session) - row["at"] < levers.HOURS)


def _note(session: Any, lift: Any, up: bool) -> dict[str, Any]:
    from vibqa.play import loot

    row = _state(session).setdefault(lift.ref, {})
    row.update(up=up, at=loot._hours(session))
    return row


def here(session: Any) -> tuple[Any, ...]:
    data = getattr(session, "levers", None)
    cell = P.parse_hex_id((getattr(session, "cur", None) or {}).get("cell_id"))
    return data.lifts.get(cell, ()) if isinstance(data, levers.Levers) else ()


def height(session: Any, lift: Any, obs: dict[str, Any] | None = None) -> float | None:
    """How far above its lower level the plate hangs, as the game draws it. None when it is out of view."""
    ref = P.parse_hex_id(lift.ref)
    rest = session.levers.poses.get(ref)
    for row in (session.cur if obs is None else obs).get("nearby") or () if rest else ():
        if P.parse_hex_id(row.get("ref")) == ref and row.get("mid") and row.get("pos"):
            return row["mid"][2] - row["pos"][2] - rest[0]
    return None


def observe(session: Any) -> None:
    """With every step: where the lifts of this place are, and which way they go."""
    frame = (getattr(session, "cur", None) or {}).get("world_frame")
    for lift in here(session):
        if (z := height(session, lift)) is None or not isinstance(frame, int):
            continue
        old = _state(session).get(lift.ref) or {}
        if not (since := frame - old.get("frame", math.inf)):
            continue
        by = z - old["z"] if 0 < since <= FRESH else 0.0
        between = END < z < _rise(lift) - END  # it never rests there
        going = 0 if not by or abs(by) < CREEP * since and not between else 1 if by > 0 else -1
        up = going > 0 if going else z > _rise(lift) / 2
        _note(session, lift, up).update(z=round(z, 1), frame=frame, going=going)


def _rise(lift: Any) -> float:
    return lift.high[2] - lift.low[2]


def stands(session: Any, lift: Any) -> bool | None:
    """Whether it stands above (True) or below (False). None while it is under way."""
    if (z := height(session, lift)) is None:
        return is_up(session, lift)
    if (_state(session).get(lift.ref) or {}).get("going"):
        return None
    return True if z >= _rise(lift) - END else False if z <= END else None


def _aboard(session: Any, lift: Any, obs: dict[str, Any] | None = None) -> bool:
    """Whether the plate is under her feet, and not above her head or at the foot of the shaft."""
    obs = session.cur if obs is None else obs
    if not (pos := obs.get("pos")) or math.dist(pos[:2], lift.low[:2]) > ON:
        return False
    if (z := height(session, lift, obs)) is None:
        z = _rise(lift) if is_up(session, lift) else 0.0
    return abs(pos[2] - (lift.low[2] + z + ABOVE)) <= THERE


def in_transit(session: Any, obs: dict[str, Any] | None = None) -> dict[str, Any] | None:
    """The lift that is carrying her now, and which way. What she had asked for before is not lost then."""
    obs = (getattr(session, "cur", None) or {}) if obs is None else obs
    for lift in here(session):
        if height(session, lift, obs) is None or stands(session, lift) is not None or not _aboard(
                session, lift, obs):
            continue
        going = (_state(session).get(lift.ref) or {}).get("going")
        up = going > 0 if going else is_up(session, lift)
        return {"lift": lift.ref, "dir": "up" if up else "down", "z": obs["pos"][2]}
    return None


def at_hand(session: Any, ref: str | None) -> bool:
    """Whether this is the plate of a lift, or a switch beside which the lift stands already or arrives. To
    use it would only send the lift away: the plate leaves by itself with whoever is on it."""
    pos = (getattr(session, "cur", None) or {}).get("pos")
    for lift in here(session) if ref and pos else ():
        if ref == lift.ref:
            return True
        if any(s.ref == ref for s in lift.calls):
            return stands(session, lift) in (None, _above(lift, pos))
    return False


def _above(lift: Any, pos: list[float]) -> bool:
    return abs(pos[2] - lift.high[2]) < abs(pos[2] - lift.low[2])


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


def _wait(session: Any, out: dict[str, Any], done: Callable[[], bool], most: int) -> bool:
    """Stand still until that is so, or for so many frames."""
    until = out["frames"] + most
    while not done():
        if out["frames"] >= until or session.cur.get("mode") != 1:
            return False
        obs = session.step(P.TurnFile(session.seq, STEP, False), "lift")
        observe(session)
        out["steps"] += 1
        out["frames"] += int(obs.get("frames_run") or STEP)
    return True


def settle(session: Any) -> dict[str, Any] | None:
    """She is being carried: no way can be laid from there. Wait until it stands."""
    if not in_transit(session):
        return None
    out = {"outcome": CARRIED, "steps": 0, "frames": 0, "points": 0}
    _wait(session, out, lambda: in_transit(session) is None, RIDE)
    return out


def ride(session: Any, wps: list[list[float]], goal: list[float] | None = None) -> dict[str, Any] | None:
    """Be carried when the way leads up or down a lift and she stands on it. None: walk on."""
    if not (found := _next(session, wps)):
        return _missing(session, goal) or settle(session)
    lift, up, points = found
    out = {"outcome": AWAY, "steps": 0, "frames": 0, "lift": lift.ref}
    if not _aboard(session, lift):
        if stands(session, lift) is (not up):
            return None  # it is there: get on
        # The plate is on the other level, or on its way: do not step into the shaft, nor stand below it.
        return {**out, "hint": _hint(session, lift)}
    left = [out["frames"]]

    def there() -> bool:
        if stands(session, lift) is not (not up):
            left[0] = out["frames"]
        return stands(session, lift) is up or out["frames"] - left[0] >= LEAVES

    _wait(session, out, there, RIDE)
    if stands(session, lift) is up:
        return {**out, "outcome": CARRIED, "points": points}
    return {**out, "outcome": WAITS, "hint": "She stands on the lift, and it has not brought her there yet. "
                                             "It leaves by itself: try the same way again."}


def _missing(session: Any, goal: list[float] | None) -> dict[str, Any] | None:
    """She walks to the plate itself, and it is not there. Where it lay is a pit that it comes down on."""
    pos = session.cur.get("pos")
    for lift in here(session) if goal and pos else ():
        if math.dist(goal, lift.low) < AIMED and not _above(lift, pos) and stands(session, lift) is not False:
            return {"outcome": AWAY, "steps": 0, "frames": 0, "lift": lift.ref, "hint": _hint(session, lift)}
    return None


def _hint(session: Any, lift: Any) -> str:
    switch = _switch(lift, session.cur["pos"])
    by = f"{switch.name} {switch.ref} beside it calls it" if switch else "nothing here calls it"
    return f"The lift stands on the other level: {by}. Do not step into the shaft before it has come."


def _switch(lift: Any, pos: list[float]) -> Any:
    rows = [s for s in lift.calls if abs(s.pos[2] - pos[2]) <= LEVEL]
    return min(rows, key=lambda s: math.dist(s.pos, pos), default=None)


def call(session: Any, ref: str) -> dict[str, Any]:
    """Have it come to the level she stands on, and wait beside the shaft until it is there."""
    from vibqa.play import skills

    lift = next((x for x in here(session) if x.ref == ref), None)
    switch = _switch(lift, session.cur["pos"]) if lift else None
    if switch is None:
        return {"outcome": AWAY, "steps": 0, "frames": 0}
    above = _above(lift, session.cur["pos"])
    out = {"steps": 0, "frames": 0, **skills._go_to(session, switch.ref)}
    if skills._target_ref(session.cur) != switch.ref or session.cur.get("mode") != 1:
        return {**out, "outcome": out.get("outcome") if out.get("outcome") != "arrived" else AWAY}
    for _ in range(PRESSES):
        _wait(session, out, lambda: stands(session, lift) is not None, RIDE)
        if stands(session, lift) is above or session.cur.get("mode") != 1:
            break
        obs = session.step(P.compile_action({"type": "activate"}, session.seq), "lift")
        observe(session)
        out["steps"] += 1
        out["frames"] += int(obs.get("frames_run") or 0)
        if height(session, lift) is None:
            _wait(session, out, lambda: height(session, lift) is not None, COMES)
            if height(session, lift) is None:
                _note(session, lift, above)
                break
        _wait(session, out, lambda: stands(session, lift) is not (not above), STARTS)
    now = stands(session, lift)
    return {**out, "outcome": CALLED if now is above else WAITS if now is None else AWAY,
            **({} if now is above else {"lift": lift.ref, "hint": _hint(session, lift)})}
