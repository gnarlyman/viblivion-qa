"""Does somebody look on? She crouches until nobody does, as one action, and gives it up after a while.

The caller says who counts as looking on, and what is done unseen."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from vibqa.play import alignment, quest_spots, skills
from vibqa.play import protocol as P
from vibqa.play.brain import onward_state

LOOK = 12  # frames between two looks at the sneak eye
IN_A_ROW = 3  # looks without a witness: the eye still shows the time before for a moment
PATIENCE = 60 * P.SHIM_FPS  # frames at a door. Those who walk the street have gone by then, once or twice
WATCHED, UNSEEN, BROKEN = "watched", "unseen", "interrupted"
WHY = "crouched until nobody looks on"  # said with a `wait` at a door, which `at_door` carries out
LATER = 1.0  # hours of the game before the same door is worth another such wait


def until(watched: Callable[[], bool], step: Callable[[], Any], looks: int) -> bool | None:
    """Whether a moment came in which nobody looked. None: she no longer crouches, or a menu is open.
    `step` lets the game run on, and says whether she still can wait."""
    clear = 0
    for _ in range(looks):
        if not step():
            return None
        clear = 0 if watched() else clear + 1
        if clear >= IN_A_ROW:
            return True
    return False


def at_door(session: Any, door: str) -> dict[str, Any]:
    """Crouch before this door until nobody looks, and stand up again when that is in vain. Two guards in
    the street of Agarmir's house looked away for a second now and then. In waits of half a second each that
    counted as getting nowhere, and ended two sessions. So did crouching and standing up as moves."""
    start, steps, frames = session.cur, 0, 0
    skills.crouch(session, True)

    def step() -> bool:
        nonlocal steps, frames
        obs = session.step(P.TurnFile(session.seq, LOOK, False), "hide")
        steps, frames = steps + 1, frames + int(obs.get("frames_run", 0))
        crouched = obs.get("mode") == 1 and (obs.get("body") or {}).get("sneaking") == 1
        return crouched and (obs.get("hp") or 0) >= (start.get("hp") or 0) and not (
            skills._hostiles(obs, skills.HOSTILE_NEAR))

    clear = until(lambda: bool(alignment.watcher(session)), step, PATIENCE // LOOK)
    out = {"steps": steps, "frames": frames}
    if clear:
        return {"outcome": UNSEEN, **out}
    skills.crouch(session, False)
    if clear is None:
        return {"outcome": BROKEN, **out}
    who = alignment.watcher(session) or "somebody"
    onward_state(session).watched[door] = quest_spots._hours(session)
    return {"outcome": WATCHED, **out, "hint": f"{who} looked on all the while. {OTHER_HOUR}"}


OTHER_HOUR = "Do something else and come back at another hour: fewer people are about in the evening."


def door(session: Any) -> str | None:
    """The door before which she waits now, until nobody looks on."""
    plan = onward_state(session).plan or {}
    return plan["door"] if plan.get("next") == "hide" else None


def in_vain(session: Any, door: str | None) -> bool:
    """Whether she waited at this door only just now, and somebody looked on to the end."""
    at = onward_state(session).watched.get(door)
    return at is not None and quest_spots._hours(session) - at < LATER
