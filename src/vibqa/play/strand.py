"""Is she somewhere she cannot get out of? (AI-620)

`rt_shara_20` slid off a walkway into a hollow by the lava. For ten minutes every walk ended stuck, the model
asked for the next one, and small finds on the way counted as gains. Nobody plays on from such a place:
they go back to the last save. So this counts the walks that failed since a path last ran beside her, and the
saves made since then are no use either.

Indoors, where the shapes around her show a closed hole, two failed walks are enough (AI-704). Shara fell into
the pit of the Anguish Keep in four sessions, and spent up to five minutes and ten plans on it each time.
Outdoors she can walk up slopes that the map takes for walls.
"""

from __future__ import annotations

import math
from typing import Any

from vibqa.play import climb, floorroute, lava, solid
from vibqa.play import protocol as P
from vibqa.play.combat.movement import WalkResult

LONG = 180 * P.SHIM_FPS  # so long without a path beside her
FAILS = 8  # and so many walks that got nowhere
BESIDE = 130.0
MOVED = 60.0  # looked at again after so much ground
HOLE, MOST = 1200.0, 7000  # how far to each side it is looked at, and how many columns of floor it may have
SURE = 2  # failed walks before it is looked at
FEW = 20  # columns: less than this is no hole, but a corner that is not known
AT_DOOR = 160.0


def closed(session: Any, obs: dict[str, Any]) -> bool:
    """Whether she is in a hole that no way leads out of: not on foot, by a jump or a fall, or swimming."""
    from vibqa.play import skills
    from vibqa.play.nav import cleared

    placed, world = cleared.standing(session), getattr(session, "world", None)
    if placed is None or not P.is_interior(obs) or not hasattr(world, "water"):
        return False
    pos, cell = [float(v) for v in obs["pos"][:3]], P.parse_hex_id(obs["cell_id"])
    top = world.water(P.fmt_id(cell))
    afloat = top - lava.AFLOAT if top is not None and pos[2] < top else None
    floors = solid.surfaces(placed, None, None, cell, pos, HOLE,
                            -math.inf if afloat is None else afloat, afloat)
    hole: dict[tuple[int, int], float] = {}
    for _, (i, j, z) in floors._paces(pos, {}):
        if len(hole) >= MOST or not (2 <= i < floors.n - 2 and 2 <= j < floors.n - 2):
            return False
        hole[i, j] = z

    def there(p: Any, far: float, level: float) -> bool:
        at, wide = floors.column(p[0], p[1]), math.ceil(far / solid.GRAIN)
        return at is not None and any(
            abs(hole.get((at[0] + a, at[1] + b), math.inf) - p[2]) <= level
            for a in range(-wide, wide + 1) for b in range(-wide, wide + 1))

    grid = skills.nav_for(session, obs)
    doors = floorroute._doors_by_cell(world).get(cell, ()) if hasattr(world, "_by_ref") else ()
    return len(hole) >= FEW and not any(
        there(grid.pts[i], BESIDE, climb.LEVEL) for _, i in (grid.near(*pos[:2], HOLE) if hasattr(
            grid, "near") else ())) and not any(there(d.pos, AT_DOOR, AT_DOOR) for d in doors if d.pos)


class Stranded:
    def __init__(self) -> None:
        self.frames = self.fails = 0
        self.closed = False  # nothing leads out of where she is
        self.since: int | None = None  # the record that last saw her beside a path
        self._at: tuple[Any, list[float]] | None = None

    def see(self, session: Any, rec: dict[str, Any]) -> None:
        """Take in one record, also the small steps between two decisions."""
        from vibqa.play import skills

        obs = rec.get("after")
        if not isinstance(obs, dict) or not obs.get("pos"):
            return
        cell, pos = obs.get("cell_id"), [float(v) for v in obs["pos"][:3]]
        self.frames += int(obs.get("frames_run") or 0)
        result = rec.get("result") or {}
        stop = result.get("stop_reason") if isinstance(result, dict) else result
        failed = rec.get("actor") == "model" and WalkResult.read(stop).stranded
        self.fails += failed
        if failed and self.fails >= SURE and obs.get("mode") == 1:
            self.closed = closed(session, obs)
        if self._at and self._at[0] == cell and math.dist(self._at[1], pos) < MOVED:
            return
        moved, self._at = not self._at or self._at[0] != cell, (cell, pos)
        grid = skills.nav_for(session, obs)
        if moved and P.is_interior(obs) or not hasattr(grid, "near") or skills._submerged(obs) or any(
                abs(p[2] - pos[2]) <= climb.LEVEL for _, p in climb.spots(grid, pos, BESIDE)):
            self.frames = self.fails = 0
            self.closed = False
            self.since = rec.get("turn")

    @property
    def lost(self) -> bool:
        return self.closed or self.fails >= FAILS and self.frames >= LONG

    def told(self) -> dict[str, Any] | None:
        return {"since": self.since, "walks": self.fails, **(
            {"closed": True} if self.closed else {})} if self.lost else None
