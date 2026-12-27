"""No step into an area that kills whoever touches it (AI-788).

In the middle of every Oblivion tower and of every Sigil Keep stands a column of fire that nobody sees as what
it is: a touch costs 10,000 health. The search for ways over the ground has known these areas since AI-788. A
fight looks for no way. In `fall_lab_9` a Dremora backed off toward the column, she went after it with the
sword, killed it, healed to 240 of 240, and what was left of her last lunge carried her in: 150 units from a
middle with a radius of 128.

So every step is looked at but those of the ground search, which knows. The keys that lead in are left out. A
walk goes where it is sent, and the paths of the game pass such an area at 19 units, so only what would touch
it counts there. A fight, a dodge or a retreat keeps clear by what she needs to stop, a lunge included. In 150
recorded sessions nobody came nearer than 44 units in a fight and lived, and nobody had to. Of 23,600 recorded
steps in such rooms this changes eight: the last six before that death, and two sideways ones beside the
column."""

from __future__ import annotations

import math
from typing import Any

from vibqa.play import edges, lava, zones
from vibqa.play import protocol as P

GRAIN = 10.0  # units from one look to the next on her way
ELBOW = 30.0  # room to the side of it in a fight: a blow may push her


def touches(rows: list[zones.Zone], pos: list[float], heading: float, reach: float, spare: float) -> bool:
    """Whether the next `reach` units that way bring her into one of these areas, or nearer to its middle when
    she is already this close."""
    ux, uy = math.sin(math.radians(heading)), math.cos(math.radians(heading))
    for zone in rows:
        if not -zone.half[2] - zones.TALL <= pos[2] - zone.pos[2] <= zone.half[2]:
            continue
        if zone.over(pos[0], pos[1], spare):
            if (zone.pos[0] - pos[0]) * ux + (zone.pos[1] - pos[1]) * uy > 0.0:
                return True
            continue
        steps = math.ceil(reach / GRAIN)
        if any(zone.over(pos[0] + ux * reach * n / steps, pos[1] + uy * reach * n / steps, spare)
               for n in range(1, steps + 1)):
            return True
    return False


def mind(session: Any, obs: dict[str, Any], turn: P.TurnFile, kind: str | None = None) -> P.TurnFile:
    """The same step without the keys that lead into such an area."""
    known = getattr(getattr(session, "world", None), "deadly", None)
    if not known or obs.get("mode") != 1 or not obs.get("pos") or not obs.get("cell_id"):
        return turn
    rows = known.get(P.fmt_id(P.parse_hex_id(obs["cell_id"])))
    pressed = {int(line.split()[2], 16) for line in turn.lines if " key_down " in line} & set(lava.ARROWS)
    if not rows or not pressed or kind in edges.OPEN:
        return turn
    yaw = lava.facing(obs, turn)
    walks = kind in edges.WALKS
    reach = lava.PACE * turn.frames + (0.0 if walks else lava.MARGIN)
    spare = zones.BODY + (0.0 if walks else ELBOW)

    def into(keys: set[int]) -> bool:
        way = edges.heading(keys)
        return way is not None and touches(rows, obs["pos"], yaw + way, reach, spare)

    left = edges.kept(pressed, into)
    if left == pressed:
        return turn
    if write := getattr(session, "_append", None):
        write("edges.jsonl", {"seq": session.seq, "kind": kind, "cell": obs["cell_id"], "why": "deadly",
                              "pos": [round(v) for v in obs["pos"][:3]], "keys": sorted(pressed),
                              "left": sorted(left)})
    return lava.without(turn, pressed - left)
