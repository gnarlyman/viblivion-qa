"""The way to an enemy the fight itself knows no way to.

One question: who walks when an enemy is far off, out of sight, and not joined to her by the paths of the
place? The chase of the duel follows those paths alone. Without one it took the straight line behind the last
point for a way, ran against the rock, turned back to the point, and so on in a ring. The walker knows more:
drops, gaps, gates, lifts. So it walks there first, and the fight begins on arrival.
"""

from __future__ import annotations

import math
from typing import Any

from vibqa.play import protocol as P
from vibqa.play import trip
from vibqa.play.nav import near

FAR = 600.0  # units: nearer than this the fight finds its own way


def lost(session: Any, foe: dict[str, Any] | None) -> bool:
    """Whether the paths do not lead to this enemy, and she does not see it either."""
    from vibqa.play import skills

    at, obs = (foe or {}).get("pos"), session.cur
    if not at or not obs.get("pos") or foe.get("dead") or foe.get("los") == 1 or obs.get("mode") != 1:
        return False
    if math.dist(at[:3], obs["pos"][:3]) <= FAR or skills.swims(obs):
        return False
    grid = skills.nav_for(session, obs)
    if not hasattr(grid, "anchored_route"):
        return False
    return not grid.anchored_route(list(obs["pos"]), list(at), off_factor=near.OFF_GRID_LAND)


def to(session: Any, ref: str) -> dict[str, Any] | None:
    """Walk to an enemy the fight knows no way to. None when it knows one. A walk ends when an enemy comes.
    If that is the very one, and there is still no way, it stands below a drop or behind a gap: go on."""
    from vibqa.play import duel, skills

    want = P.fmt_id(P.parse_hex_id(ref))

    def still() -> bool:
        return lost(session, duel._raw(session.cur, want))

    if not still():
        return None
    out = trip.errand(session, lambda: skills.go_to(session, want))
    if out.get("outcome") == "hostile_near" and out.get("hostile") == want and still() and not any(
            other != want for other in trip._about(session.cur)):
        on = trip.errand(session, lambda: skills.go_to(session, want), past_enemies=True)
        out = {**on, "steps": out["steps"] + on["steps"], "frames": out["frames"] + on["frames"]}
    return out
