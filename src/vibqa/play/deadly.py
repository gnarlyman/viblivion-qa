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
column.

How far a step brings her is her own speed. All three characters of batch 1 began with 5 units a frame and
make 8 to 9 by now. batch1_knight_072 was let go 95 units toward the column for a step counted as 50, and
burned (AI-863). Of 15,400 recorded steps in such rooms her own speed changes that one alone."""

from __future__ import annotations

import math
from typing import Any

from vibqa.play import edges, lava, zones
from vibqa.play import protocol as P
from vibqa.play.state.memory import STRIDES as STRIDES
from vibqa.play.state.memory import world_memory

GRAIN = 10.0  # units from one look to the next on her way
ELBOW = 30.0  # room to the side of it in a fight: a blow may push her
STRIDE, LEAP = (8, 60), 12.0  # frames that tell her speed, and the fastest run
DEEP = 60.0  # what lies farther in than this is out of her reach from outside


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


def pace(session: Any, obs: dict[str, Any]) -> float:
    """The most units a frame she has lately made. Asked before every step."""
    now, pos, cell = obs.get("world_frame"), obs.get("pos"), obs.get("cell_id")
    memory = world_memory(session)
    seen = memory.strides
    was, memory.strode = memory.strode, (now, pos, cell)
    if was and pos and was[1] and cell == was[2] and isinstance(now, int) and isinstance(was[0], int) and (
            STRIDE[0] <= now - was[0] <= STRIDE[1]):
        made = math.dist(pos[:2], was[1][:2]) / (now - was[0])
        if made < LEAP:
            seen.append(made)
    return max(lava.PACE, *seen) if seen else lava.PACE


def holds(session: Any, pos: list[float] | None) -> bool:
    """Whether what lies there is out of reach for good, because it lies in such an area. batch1_knight_072
    went for a body in the column of The Flesh Spire (AI-863)."""
    obs, known = getattr(session, "cur", None) or {}, getattr(getattr(session, "world", None), "deadly", None)
    if not known or not pos or not obs.get("cell_id"):
        return False
    return any(abs(pos[2] - zone.pos[2]) <= zone.half[2] and zone.over(pos[0], pos[1], -DEEP)
               for zone in known.get(P.fmt_id(P.parse_hex_id(obs["cell_id"])), ()))


def mind(session: Any, obs: dict[str, Any], turn: P.TurnFile, kind: str | None = None) -> P.TurnFile:
    """The same step without the keys that lead into such an area."""
    known, fast = getattr(getattr(session, "world", None), "deadly", None), pace(session, obs)
    if not known or obs.get("mode") != 1 or not obs.get("pos") or not obs.get("cell_id"):
        return turn
    rows = known.get(P.fmt_id(P.parse_hex_id(obs["cell_id"])))
    pressed = {int(line.split()[2], 16) for line in turn.lines if " key_down " in line} & set(lava.ARROWS)
    if not rows or not pressed or kind in edges.OPEN:
        return turn
    yaw = lava.facing(obs, turn)
    walks = kind in edges.WALKS
    reach = fast * turn.frames + (0.0 if walks else lava.MARGIN)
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
