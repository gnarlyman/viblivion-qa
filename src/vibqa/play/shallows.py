"""Where a fish cannot follow.

Some creatures only swim: so says the game's record of them. On dry ground nothing of theirs reaches her.
Veyrala died twice on end in Lake Rumare, with the shore three seconds away."""

from __future__ import annotations

import math
from typing import Any

from vibqa.play import bestiary, trip
from vibqa.play import protocol as P

LOW = 40.0  # depth that a fish still comes into
OUT = 200.0  # units from deeper water, where its bite ends
STEP, FAR = 64.0, 2500.0  # of the look for such a place
SAFE = "It cannot leave the water. Heal and rest here, out of its reach."


def bound(row: dict[str, Any] | None) -> bool:
    """Whether this one never leaves the water."""
    return bool(row) and P.parse_hex_id(row.get("base")) in bestiary.BOOK.swimmers


def level(session: Any) -> float | None:
    world = getattr(session, "world", None)
    return world.water(session.cur.get("cell_id")) if hasattr(world, "water") else None


def depth(session: Any, x: float, y: float) -> float | None:
    """How deep the water of the open land is there. Negative: so far above it."""
    water, ground = level(session), getattr(session, "ground", None)
    if water is None or ground is None or P.is_interior(session.cur):
        return None
    land = ground.height(P.parse_hex_id(session.world.worldspace(session.cur.get("cell_id"))), x, y)
    return None if land is None else water - land


def _nearest(session: Any, fits: Any) -> list[float] | None:
    x, y = session.cur["pos"][:2]
    for ring in range(int(FAR / STEP)):
        far = ring * STEP
        for k in range(n := max(1, math.ceil(math.tau * ring))):
            at = x + far * math.cos(math.tau * k / n), y + far * math.sin(math.tau * k / n)
            if (deep := depth(session, *at)) is not None and fits(at, deep):
                return [*at, level(session) - deep]
    return None


def _dry(session: Any, at: tuple[float, float], deep: float) -> bool:
    return deep <= 0 and all((depth(session, at[0] + OUT * math.cos(a), at[1] + OUT * math.sin(a)) or 0) < LOW
                             for a in (math.tau * k / 8 for k in range(8)))


def _to(session: Any, spot: list[float] | None) -> dict[str, Any] | None:
    from vibqa.play import navguide, skills

    grid = skills.nav_for(session, session.cur) if spot else None
    return None if grid is None else trip.errand(
        session, lambda: navguide._walk_points(session, grid, [spot], through=True), past_enemies=True)


def ashore(session: Any) -> dict[str, Any] | None:
    """Out of the water by the shortest way. None where no shore is near."""
    return _to(session, _nearest(session, lambda at, deep: _dry(session, at, deep)))

