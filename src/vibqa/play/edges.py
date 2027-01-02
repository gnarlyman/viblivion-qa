"""No step over an edge that she cannot get back up (AI-703).

In four sessions in a row Shara fell off the walkway of the Anguish Keep in a fight, 800 to 1,000 units, and
then into the pit at the bottom, which nobody gets out of. rt_shara_49 walked backwards for 25 steps while
it aimed a staff. The duel had a guard of its own, but it guessed the edges from the paths, and a staff, a
retreat or a step aside had none.

The shapes of the place tell where the floor ends (`solid`), and a few are not known: so there is ground where
a path runs, too. The middle of a Sigil Keep breaks apart once the stone is taken, and is not on the map.

So no key is pressed that leads over an edge, whoever wants it. In a fight that is any drop higher than a
jump, unless she goes forward and a way leads back up from down there (AI-723). On a walk it is only one that
hurts, for the way may lead down a ledge. A jump and the steps on a looked-up way are left alone.

Not the hop of a walk that got stuck. It goes nowhere in particular, and what she is stuck at can be this
guard: the twins sw_r3_2 stood below a portal with no way up, were kept from the edge five times, hopped, and
walked on in the air, where the guard saw no floor under them. They fell 1,400 and 1,800 units (AI-789).

What can move is part of the floor here, where it stands until somebody uses it. The balcony before the upper
portal of The Blood Feast comes down once the stone is taken, so it was not on the map, and fall_lab_4 was
kept from it a hundred times (AI-795).

The side of a rock that is too steep to walk on is no floor either. Veyra stepped onto the shoulder of the
one in the Forbidden Grotto, twice, and there every key was free: 200 units farther down it was over, and she
fell into the lava (AI-894). Whoever stands on such a place goes back to the floor, and nowhere else that is
deep. A walk is left alone there: it follows a path, and of ten such steps in 37,000 none led to a fall.

Whoever runs over an edge flies on. Mograsha ran after a mage, 100 units above a ledge with a way back up,
flew over that ledge and slid down the rock behind it into a hole nobody gets out of. So there must be a way
back from where she comes down at a run, too.

The side of a mountain has no floor for far more than such a look. Veyra ran down it after a foe, nothing was
known there, and every key was free for 1,300 units (AI-1115). Where no floor is found, what lies under her
counts: how deep she slides."""

from __future__ import annotations

import math
import threading
from collections.abc import Callable
from typing import Any

from vibqa.play import ground, lava, solid
from vibqa.play import protocol as P
from vibqa.play.state.memory import world_memory

_SEQ_KEY = ("_last_intervened_seq",)


def last_intervened_seq(session: Any) -> int:
    known = world_memory(session).edge_backs
    return max(int(getattr(session, "_edge_stop", -99)), int(known.get(_SEQ_KEY, -99)))

LOW = 90.0  # a jump brings her back up
AROUND = 500.0  # units a look reaches to each side
NEXT, KEPT = 150.0, 320.0  # from its middle: where the next one begins, and where it is of no more use
WAIT = 0.05  # seconds a step waits for the first look at a place
FEET = 40.0  # her own floor is nearer than this to her feet, else she is in the air, swims or is on a slope
HOME, UPHILL = 200.0, 300.0  # from a slope: how far the floor may be that she goes back to, and how high
TOWARD = 60.0  # degrees off the way there
GAP = 3  # columns without a floor that she runs across
OUT = 12  # and so many are looked at for the ground below: under a cliff that leans over there is none
BESIDE, LONG = 40.0, 450.0  # units: a path so near has ground under it, and how long its pieces may be
MARGIN = 40.0  # to stop in, in a fight
BY_WALL = 2  # columns: a floor on the map ends so far from a wall
RUN, PULL = lava.PACE * P.SHIM_FPS, 530.0  # units a second, and how much faster she falls with each: measured
BESIDE_HER = 35.0  # degrees off her way: so near an edge on that side she slides over it, or is pushed
DEEP = 10_000.0  # below her. A chasm of 2,000 units was no drop to a look of 1,500 (AI-789)
STOPPED = 40  # steps that a stop at an edge counts for why a walk got stuck
HINT = "She stands at the edge of a deep drop, and no way on from there is known. Go another way."
OPEN = lava.KNOWS
WALKS = {"walk", "aside", "carry"}
BLIND = "unstuck"  # a hop out of a corner
HOPPED, HOP_STEPS = 130.0, 10  # so high, and she is down again after so many steps
MOVES = ("forward", "right", "back", "left")
JUMP, FORWARD = P.KEY_DIK["jump"], P.KEY_DIK["forward"]


class _Look(threading.Thread):
    """The floors around one spot, made beside the game: where many files are read for the first time it takes
    a second, and she walks on meanwhile."""

    def __init__(self, place: Any, pos: list[float], make: Callable[[], solid.Surfaces]) -> None:
        super().__init__(name="edges", daemon=True)
        self.place, self.pos, self.make = place, pos, make
        self.floors: solid.Surfaces | None = None
        self.start()

    def run(self) -> None:
        try:
            self.floors = self.make()
        except (OSError, ValueError, IndexError, KeyError):
            pass  # nothing is known of this place

    def covers(self, place: Any, pos: list[float], far: float) -> bool:
        return self.place == place and math.dist(self.pos, pos) <= far


def _map(session: Any, obs: dict[str, Any]) -> solid.Surfaces | None:
    """The floors around her, None while they are not known. The next look begins before the last one ends."""
    from vibqa.play.nav import cleared

    placed, world = cleared.standing(session), getattr(session, "world", None)
    if placed is None or not hasattr(world, "worldspace"):
        return None
    pos, cell = [float(v) for v in obs["pos"][:3]], obs["cell_id"]
    space = None if P.is_interior(obs) else P.parse_hex_id(world.worldspace(P.fmt_id(P.parse_hex_id(cell))))
    place, land = space or cell, getattr(session, "ground", None)
    looks = world_memory(session).edge_looks  # the last one that is ready, and the next one
    if not looks or not looks[-1].is_alive() and not looks[-1].covers(place, pos, NEXT):
        looks.append(_Look(place, pos, lambda: solid.surfaces(
            placed, land if isinstance(land, ground.Ground) else None, space, P.parse_hex_id(cell), pos,
            AROUND, deep=DEEP, rest=True)))
    if looks[-1].is_alive() and not any(k.covers(place, pos, KEPT) for k in looks[:-1]):
        looks[-1].join(WAIT)
    if not looks[-1].is_alive():
        del looks[:-1]
    return next((k.floors for k in looks if not k.is_alive() and k.covers(place, pos, KEPT)), None)


def _path(grid: Any, x: float, y: float, z: float) -> float | None:
    """The height of a path that runs over this spot, about as high as she is."""
    if not hasattr(grid, "near"):
        return None
    for _, i in grid.near(x, y, LONG):
        ax, ay, az = grid.pts[i][:3]
        for j in (i, *grid.adj[i]):
            bx, by, bz = grid.pts[j][:3]
            n2 = (bx - ax) ** 2 + (by - ay) ** 2
            t = max(0.0, min(1.0, ((x - ax) * (bx - ax) + (y - ay) * (by - ay)) / n2)) if n2 else 0.0
            h = az + t * (bz - az)
            if abs(h - z) <= LOW and math.hypot(x - ax - t * (bx - ax), y - ay - t * (by - ay)) <= BESIDE:
                return h
    return None


def _home(floors: solid.Surfaces, pos: list[float]) -> float | None:
    """The way back to the nearest floor for whoever stands on a slope beside it."""
    n, best = math.ceil(HOME / solid.GRAIN), (HOME, 0.0, 0.0)
    for x, y in ((i * solid.GRAIN, j * solid.GRAIN) for i in range(-n, n + 1) for j in range(-n, n + 1)):
        if (far := math.hypot(x, y)) < best[0] and any(
                pos[2] - FEET <= h <= pos[2] + UPHILL for h in floors.heights(pos[0] + x, pos[1] + y)):
            best = far, x, y
    return math.degrees(math.atan2(*best[1:])) if best[0] < HOME else None


def fall(floors: solid.Surfaces, pos: list[float], heading: float, reach: float,
         grid: Any = None, feet: float = FEET, slopes: bool = False) -> tuple[float, list[float] | None]:
    """How far she falls within `reach` units that way, and where to: 0 when she does not, or when nothing is
    known. `feet`: her floor is no farther below her than this. `slopes`: without one she stands on the side
    of a rock, and only the way back to the floor is free."""
    ux, uy = math.sin(math.radians(heading)), math.cos(math.radians(heading))
    own = floors._near(pos, FEET, feet, 1)
    if not own and (not slopes or (back := _home(floors, pos)) is not None and abs(
            (heading - back + 180.0) % 360.0 - 180.0) <= TOWARD):
        return 0.0, None
    if not own and back is None and pos[2] - floors.gap(pos[0], pos[1], pos[2] + solid.STEP)[0] > feet:
        return 0.0, None  # in the air
    z, open_at, below, slides = own[0][2] if own else pos[2], 0, None, None
    for n in range(1, math.ceil(reach / solid.GRAIN) + OUT + 1):
        x, y = pos[0] + ux * n * solid.GRAIN, pos[1] + uy * n * solid.GRAIN
        if (at := floors.column(x, y)) is None:
            break
        here = floors.heights(x, y)
        if on := [h for h in here if z - LOW <= h <= z + solid.STEP]:
            if open_at >= GAP:
                return 0.0, None  # a gap in what is known, not in the ground
            z, open_at, below = max(on), 0, None
            continue
        if (h := _path(grid, x, y, z)) is not None:
            z, open_at, below = h, 0, None
            continue
        if not open_at and n * solid.GRAIN > reach + solid.GRAIN:
            return 0.0, None  # the edge is farther off
        if open_at < GAP and floors._blocked(*at, z):
            return 0.0, None  # a wall or a rail is in the way
        open_at += 1
        if (under := floors.gap(x, y, (slides[2] if slides else z) + solid.STEP)[0]) > -math.inf:
            slides = [x, y, under]
        h = max((h for h in here if h < z), default=-math.inf)
        if h > (-math.inf if below is None else below[2]):
            below = [x, y, h]
        if open_at >= GAP and below is not None:
            break
    low = below or slides  # no floor as far as she looks: down the side of a mountain
    return (z - low[2], low) if open_at >= GAP and low is not None else (0.0, None)


def landing(floors: solid.Surfaces, pos: list[float], z: float, heading: float) -> list[float] | None:
    """Where she comes down when she runs from her floor at `z` over the edge that way. None: on nothing that
    holds her, or on nothing that is known."""
    ux, uy = math.sin(math.radians(heading)), math.cos(math.radians(heading))
    feet, aloft = z, 0
    for n in range(1, floors.n):
        x, y = pos[0] + ux * n * solid.GRAIN, pos[1] + uy * n * solid.GRAIN
        if (at := floors.column(x, y)) is None:
            return None
        here = floors.heights(x, y)
        if not aloft and (on := [h for h in here if z - solid.STEP <= h <= z + solid.STEP]):
            z = feet = max(on)
            continue
        aloft += 1
        before, feet = feet, z - PULL / 2 * (aloft * solid.GRAIN / RUN) ** 2
        if on := [h for h in here if feet <= h <= before + solid.STEP]:
            return [x, y, max(on)]
        if floors._blocked(*at, feet):  # against a wall, and down along it
            under = floors._near([x, y, feet], 0.0, solid.FALL, BY_WALL)
            i, j, h = max(under, key=lambda at: at[2], default=(0, 0, 0.0))
            return floors.spot(i, j, h) if under else None
    return None


def stopped(session: Any) -> bool:
    """Whether an edge was what kept her from going on a moment ago."""
    return session.seq - getattr(session, "_edge_stop", -STOPPED) < STOPPED


def drop(floors: solid.Surfaces, pos: list[float], heading: float, reach: float, grid: Any = None) -> float:
    return fall(floors, pos, heading, reach, grid)[0]


def _back_up(session: Any, floors: solid.Surfaces, low: list[float], pos: list[float]) -> bool:
    """Whether she can walk or jump back up to where she stands. A look takes up to 0.1 seconds."""
    known = world_memory(session).edge_backs
    key = (floors.x0, floors.y0, *(round(v / 64.0) for v in (*low, *pos)))
    if key not in known:
        if len(known) > 200:
            last_seq = known.get(_SEQ_KEY)
            known.clear()
            if last_seq is not None:
                known[_SEQ_KEY] = last_seq
        known[key] = floors.way(low, [(pos, 0.0)]) is not None
    return known[key]


def heading(keys: set[int]) -> float | None:
    """The way these keys carry her, in degrees off where she looks. None when they cancel out."""
    x = sum(math.sin(math.radians(lava.ARROWS[k])) for k in keys)
    y = sum(math.cos(math.radians(lava.ARROWS[k])) for k in keys)
    return math.degrees(math.atan2(x, y)) if math.hypot(x, y) > 0.1 else None


def kept(pressed: set[int], bad: Callable[[set[int]], bool]) -> set[int]:
    """What may stay of these keys. Along the edge is fine: of two, only the one that leads over it goes."""
    if not bad(pressed):
        return pressed
    return next((keys for k in pressed if (keys := pressed - {k}) and not bad(keys)), set())


def _held_for(turn: P.TurnFile, key: int) -> int:
    """Frames this key is down in the step."""
    at = {way: int(line.split()[0]) for line in turn.lines for way in ("down", "up")
          if f" key_{way} 0x{key:02X}" in line}
    return at.get("up", turn.frames) - at["down"]


def _judge(session: Any, obs: dict[str, Any], yaw: float,
           walks: bool) -> Callable[[set[int], float], bool] | None:
    """What tells whether these keys lead over an edge within so many units, for whoever looks that way.
    None where nobody can tell."""
    from vibqa.play import skills

    if (not getattr(session, "new_game", False) or obs.get("mode") != 1 or not obs.get("pos")
            or not obs.get("cell_id") or (obs.get("body") or {}).get("swimming") == 1
            or (floors := _map(session, obs)) is None):
        return None
    feet = HOPPED if session.seq - getattr(session, "_blind_hop", -HOP_STEPS) < HOP_STEPS else FEET
    most, grid = solid.FALL if walks else LOW, skills.nav_for(session, obs)
    # Outdoors `lava.mind` has seen to that, by the height of the land
    hot = lava.level(session, obs) if P.is_interior(obs) else None

    def over(keys: set[int], reach: float) -> bool:
        if (off := heading(keys)) is None:
            return False
        way = yaw + off
        down, low = fall(floors, obs["pos"], way, reach, grid, feet, slopes=not walks)
        if not walks and FORWARD in keys and any(
                fall(floors, obs["pos"], way + side, MARGIN, grid, feet)[0] > solid.FALL
                for side in (-BESIDE_HER, BESIDE_HER)):
            return True
        if hot is not None and low and down > LOW and low[2] < hot - lava.WADE:
            return True  # no fall into lava is a short one (AI-894)
        if down <= most:
            return False
        if (FORWARD not in keys or down > solid.FALL or not low
                or not _back_up(session, floors, low, obs["pos"])):
            return True
        if not (own := floors._near(obs["pos"], FEET, feet, 1)):
            return False  # from the side of a rock she goes back to the floor
        flown = landing(floors, obs["pos"], own[0][2], way)
        return flown is None or own[0][2] - flown[2] > solid.FALL or not _back_up(
            session, floors, flown, obs["pos"])

    return over


def shut(session: Any, obs: dict[str, Any], turn: P.TurnFile) -> frozenset[str]:
    """The ways that lead over an edge in a fight, once she has turned as this step says."""
    if (over := _judge(session, obs, lava.facing(obs, turn), walks=False)) is None:
        return frozenset()
    reach = lava.PACE * turn.frames + MARGIN
    return frozenset(name for name in MOVES if over({P.KEY_DIK[name]}, reach))


def mind(session: Any, obs: dict[str, Any], turn: P.TurnFile, kind: str | None = None) -> P.TurnFile:
    """The same step without the keys that lead over an edge."""
    down = {int(line.split()[2], 16) for line in turn.lines if " key_down " in line}
    pressed = down & set(lava.ARROWS)
    hop = JUMP in down and (kind or "").startswith(BLIND)
    if not pressed or kind in OPEN or JUMP in down and not hop:
        return turn
    if hop:
        session._blind_hop = session.seq
    walks = kind in WALKS or hop
    if (over := _judge(session, obs, lava.facing(obs, turn), walks)) is None:
        return turn
    if hop:  # its keys are pressed one after another
        left = {k for k in pressed if not over({k}, lava.PACE * _held_for(turn, k) + MARGIN)}
    else:
        reach = lava.PACE * turn.frames + (0.0 if walks else MARGIN)
        left = kept(pressed, lambda keys: over(keys, reach))
    if left == pressed:
        return turn
    if FORWARD in pressed - left:
        session._edge_stop = session.seq
    world_memory(session).edge_backs[_SEQ_KEY] = int(session.seq)
    if write := getattr(session, "_append", None):
        write("edges.jsonl", {"seq": session.seq, "kind": kind, "cell": obs["cell_id"], "pos": [
            round(v) for v in obs["pos"][:3]], "keys": sorted(pressed), "left": sorted(left)})
    return lava.without(turn, pressed - left)
