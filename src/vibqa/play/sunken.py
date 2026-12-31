"""Bodies that have sunk through the ground.

The game can leave a dead creature where it fell and let what is drawn of it sink through the ground, on and
on, 17 units a second. Skeletons, wraiths and ghosts do that. Gable the Traitor has a key that a quest waits
for. Veyrala went back to the wreck for it four times: the loot said "wrong floor", and the news said that
Gable has it. At the place of death there is nothing to see or to search either: tried in the game.

So here is asked: can anybody still get at this body? Seen once, it is kept with the save, as the dead are,
and asked anew whenever the body is drawn near her.
"""

from __future__ import annotations

import math
from typing import Any

from vibqa.play import ground
from vibqa.play import protocol as P
from vibqa.play.state.memory import world_memory

WHY = "the body has sunk through the ground, and nobody gets at it"
HINT = "The body has sunk through the ground. Nobody can search it: do without it, and go on."


def _kept(session: Any) -> list[int]:
    state = getattr(session, "_stash", None)
    return state.setdefault("sunken", []) if isinstance(state, dict) else world_memory(session).sunken


def _floor(session: Any, obs: dict[str, Any], at: list[float]) -> float | None:
    """The lowest that anything can lie there: the land outdoors, the lowest path of a room."""
    from vibqa.play import skills

    if P.is_interior(obs):
        points = getattr(skills.nav_for(session, obs), "pts", None)
        return min((p[2] for p in points), default=None) if points is not None else None
    land, world = getattr(session, "ground", None), getattr(session, "world", None)
    if not isinstance(land, ground.Ground) or world is None or not obs.get("cell_id"):
        return None
    space = P.parse_hex_id(world.worldspace(P.fmt_id(P.parse_hex_id(obs["cell_id"]))))
    return land.height(space, *at[:2]) if space is not None else None


def _under(session: Any, obs: dict[str, Any], row: dict[str, Any]) -> bool:
    from vibqa.play import skills

    if (at := skills.slid(row)) is None or (floor := _floor(session, obs, at)) is None:
        return False
    # What is drawn is a ball around the place of death and the body: so far off the body may be reckoned.
    loose = 2.0 * (row["rad"] - math.dist(row["mid"], row["point"]))
    return at[2] < floor - loose - skills.OFF_LEVEL


def gone(session: Any, ref: str | None) -> bool:
    """Whether nobody can get at this body any more."""
    form, kept, obs = P.parse_hex_id(ref), _kept(session), getattr(session, "cur", None) or {}
    if form is None:
        return False
    row = next((r for r in P.nearby_raw(obs) if r["ref"] == P.fmt_id(form)), None)
    if row and row["dead"] and row.get("mid") and (now := _under(session, obs, row)) != (form in kept):
        kept.append(form) if now else kept.remove(form)
    return form in kept
