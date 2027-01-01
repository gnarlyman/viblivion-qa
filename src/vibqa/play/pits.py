"""Pits that kill (AI-635).

Below the walkway in the Test of Perception lies a box that nobody sees. Whoever touches it is dead. A blade
swung across the path, knocked rt_shara_22 off it at 242 of 297 health, and it went on walking to the next
corner of its route: along the slope beside the walkway, down into the box, in twelve steps. The game has such
boxes in seven places, all at the bottom of something deep.

So whoever is over one and has come off the path, sideways and down, goes straight back to it before anything
else, whatever keys the walk, the fight or the step aside had in mind. It turns nobody's view: she runs
sideways or backwards too.

Just as far as the path, and not when she stands on level ground a step below it. Veyra stood on such a block
of the walkway, 50 units beside the path, and meant to jump on over the rubble. This took the jump, of 84
frames, for a slip and made it a run back to the path of that length: across the walkway, off the other side
and down into the pit at full health."""

from __future__ import annotations

import math
import re
from typing import Any, NamedTuple

from vibqa.play import protocol as P
from vibqa.play import solid

# Half the sides of the boxes at scale 1, by model, as their collision shapes have them.
BOXES = {"killbox01.nif": (222.0, 157.0, 30.0)}
GROWN = 200.0  # units round the box that count too
ASIDE, DOWN = 45.0, 10.0  # she is off the path from here on: units beside it, and below it
LOOK, UPWARD = 500.0, 400.0  # how far off a path is looked for, and how high above her
TRIES = 120  # steps in a row, of a sixth of a second
HELD, EACH = 8, 6  # steps on one spot until she tries it at an angle, and how many of each angle
ANGLES = (1, -1, 2, -2)  # eighths of a circle off the straight way back
MOVED = 12.0  # units: she gets on
HOP = 4  # she jumps on each such step that brings her no higher
LEVEL = 0.9  # of the ground under her feet, upright: on the side of the walkway it is 0.7 and less
PACE = 6.5  # units a frame she runs
KEYS = {(1, 0): ("forward",), (1, 1): ("forward", "right"), (0, 1): ("right",), (-1, 1): ("back", "right"),
        (-1, 0): ("back",), (-1, -1): ("back", "left"), (0, -1): ("left",), (1, -1): ("forward", "left")}
_KILLS = re.compile(r"begin\s+ontrigger(?:actor)?\b[^\n]*\n(?P<body>.*?)^\s*end\b", re.S | re.M)


class Pit(NamedTuple):
    pos: tuple[float, float, float]
    half: tuple[float, float, float]
    turn: float  # radians, clockwise

    def under(self, pos: list[float]) -> bool:
        """Whether that point is above this box, or in it."""
        dx, dy = pos[0] - self.pos[0], pos[1] - self.pos[1]
        c, s = math.cos(self.turn), math.sin(self.turn)
        return (abs(dx * c - dy * s) <= self.half[0] + GROWN and abs(dx * s + dy * c) <= self.half[1] + GROWN
                and pos[2] >= self.pos[2] - self.half[2])


def kills(source: str) -> bool:
    """Whether this script kills whoever touches its box, without asking anything first."""
    code = re.sub(r";[^\r\n]*", "", source.casefold()).replace("\r", "")
    return any(re.search(r"\.\s*kill\b", found["body"]) and not re.search(r"\bif\b", found["body"])
               for found in _KILLS.finditer(code))


def box(model: str, scale: float) -> list[float] | None:
    half = BOXES.get(model.casefold().replace("/", "\\").rpartition("\\")[2])
    return [round(v * scale, 1) for v in half] if half else None


def here(session: Any, obs: dict[str, Any]) -> bool:
    """Whether she is above one."""
    rows = getattr(getattr(session, "world", None), "pits", None)
    cell = P.fmt_id(P.parse_hex_id(obs.get("cell_id"))) if rows and obs.get("cell_id") else None
    return bool(cell and cell in rows and obs.get("pos") and any(p.under(obs["pos"]) for p in rows[cell]))


def nearest(grid: Any, pos: list[float]) -> tuple[float, tuple[float, float, float]] | None:
    """The nearest point of a path that is not far below her, and how far beside it she is."""
    x, y, z = (float(v) for v in pos[:3])
    best = None
    for _, i in grid.near(x, y, LOOK):
        a = grid.pts[i]
        for j in (i, *grid.adj[i]):
            b = grid.pts[j]
            u, v = b[0] - a[0], b[1] - a[1]
            t = max(0.0, min(1.0, ((x - a[0]) * u + (y - a[1]) * v) / (u * u + v * v))) if u or v else 0.0
            at = tuple(p + (q - p) * t for p, q in zip(a[:3], b[:3], strict=True))
            if z - DOWN * 3 <= at[2] <= z + UPWARD:
                off = math.hypot(at[0] - x, at[1] - y)
                if best is None or off < best[0]:
                    best = off, at
    return best


def slipping(session: Any, obs: dict[str, Any]) -> tuple[float, float, float] | None:
    """The point of the path to go back to, when she has come off it over a pit."""
    if obs.get("mode") != 1 or not here(session, obs):
        return None
    from vibqa.play import skills

    grid = skills.nav_for(session, obs)
    way = nearest(grid, obs["pos"]) if hasattr(grid, "near") else None
    if way is None or way[0] <= ASIDE or obs["pos"][2] >= way[1][2] - DOWN:
        return None
    return None if _stands(obs) and obs["pos"][2] >= way[1][2] - solid.STEP else way[1]


def _stands(obs: dict[str, Any]) -> bool:
    """Whether level ground holds her up."""
    body = obs.get("body") or {}
    return body.get("support") == 2 and ((body.get("ground_normal") or [0.0])[-1] or 0.0) >= LEVEL


def mind(session: Any, obs: dict[str, Any], turn: P.TurnFile) -> P.TurnFile:
    """The same step, but back to the path when she is slipping into a pit."""
    if not any(" key_down " in line for line in turn.lines):
        return turn
    back = slipping(session, obs)
    if back is None:
        session._pit, session._pit_spot = (0, None), None
        return turn
    tries, height = getattr(session, "_pit", (0, None))
    if tries >= TRIES:
        return turn  # it is no use, and she has to be able to leave
    session._pit = (tries + 1, obs["pos"][2])
    bearing = P.bearing_deg(obs["pos"], P.yaw_deg_of(obs) or 0.0, list(back))
    # Straight back can be a wall. rt_shara_25 ran against the side of the walkway sixty times, 94 units from
    # the path. Then her walk went on, down into the pit.
    spot, since = getattr(session, "_pit_spot", None) or (obs["pos"], tries)
    if math.dist(spot, obs["pos"]) > MOVED:
        spot, since = obs["pos"], tries
    session._pit_spot = list(spot), since
    if (held := tries - since - HELD) >= 0:
        bearing = P.wrap180(bearing + 45.0 * ANGLES[held // EACH % len(ANGLES)])
    eighth = round(bearing / 45.0)
    dx, _ = P.look_counts(bearing - 45.0 * eighth, 0.0)
    rad = math.radians(45.0 * eighth)
    names = KEYS[round(math.cos(rad) * 1.2), round(math.sin(rad) * 1.2)]
    last = min(turn.frames - 1, math.ceil(math.dist(obs["pos"][:2], back[:2]) / PACE))
    lines = [f"0 mouse_move {dx} 0"] if dx else []
    for dik in [P.KEY_DIK[k] for k in (*names, "run")]:
        lines += [f"0 key_down 0x{dik:02X}", f"{last} key_up 0x{dik:02X}"]
    if height is not None and obs["pos"][2] <= height and tries % HOP == HOP - 1 and last > 4:
        lines += [f"1 key_down 0x{P.KEY_DIK['jump']:02X}", f"4 key_up 0x{P.KEY_DIK['jump']:02X}"]
    turn.lines = sorted(lines, key=lambda line: int(line.split()[0]))
    turn.keep_buttons = 0
    return turn


def catalog(placements: dict, boxes: dict[int, tuple[str, float, float]], forms: dict,
            scripts: dict) -> dict[str, dict]:
    """The boxes of the game that kill, for the world index. `boxes`: model, scale and turn of the placed
    things that could be one."""
    out = {}
    for ref, (model, scale, turn) in boxes.items():
        placed = placements.get(ref)
        spec = forms.get(placed.base) if placed else None
        half = box(model, scale)
        if half and spec and scripts.get(spec[2], {}).get("pit") and placed.pos is not None:
            out[P.fmt_id(ref)] = {"pit": half, "cell": P.fmt_id(placed.cell), "pos": list(placed.pos),
                                  "turn": round(turn, 4)}
    return out
