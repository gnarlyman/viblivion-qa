"""Is she somewhere she cannot get out of? (AI-620)

`rt_shara_20` slid off a walkway into a hollow by the lava. For ten minutes every walk ended stuck, the model
asked for the next one, and small finds on the way counted as gains. Nobody plays on from such a place:
they go back to the last save. So this counts the walks that failed since a path last ran beside her, and the
saves made since then are no use either.
"""

from __future__ import annotations

import math
from typing import Any

from vibqa.play import climb
from vibqa.play import protocol as P

LONG = 180 * P.SHIM_FPS  # so long without a path beside her
FAILS = 8  # and so many walks that got nowhere
BESIDE = 130.0
MOVED = 60.0  # looked at again after so much ground
FAILED = {"stuck", "same_blocked_route", "node_on_other_floor", "no_safe_route", "blocked", "timeout"}


class Stranded:
    def __init__(self) -> None:
        self.frames = self.fails = 0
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
        self.fails += rec.get("actor") == "model" and (rec.get("result") or {}).get("stop_reason") in FAILED
        if self._at and self._at[0] == cell and math.dist(self._at[1], pos) < MOVED:
            return
        moved, self._at = not self._at or self._at[0] != cell, (cell, pos)
        grid = skills.nav_for(session, obs)
        if moved and P.is_interior(obs) or not hasattr(grid, "near") or skills._submerged(obs) or any(
                abs(p[2] - pos[2]) <= climb.LEVEL for _, p in climb.spots(grid, pos, BESIDE)):
            self.frames = self.fails = 0
            self.since = rec.get("turn")

    @property
    def lost(self) -> bool:
        return self.fails >= FAILS and self.frames >= LONG

    def told(self) -> dict[str, Any] | None:
        return {"since": self.since, "walks": self.fails} if self.lost else None
