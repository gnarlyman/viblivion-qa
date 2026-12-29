"""The height of the land, and a way over it where the path network has none (AI-390).

43 percent of the outdoor steps are taken more than 700 units from the next point of the path network. There
a walk was one straight line. life_01_021 left the network at a dead end, 9,000 units from the herbs she
wanted, and ran over a cliff: 84 of 182 health.

The master file holds the height of the land every 128 units (`LAND`, `VHGT`). It knows nothing of rocks,
walls and bridges, so the network comes first and this is for the legs beside it.

A land within another one, like a walled city or the Fringe, has heights of its own in the file, and the game
never uses them: what she walks on there is the land of the one around it. Where the two differ, 12,300
recorded steps in 17 such places were on that and 37 on the other. In the Fringe a third of all steps were
over no land at all (AI-914)."""

from __future__ import annotations

import heapq
import math
import os
import struct
import uuid
from pathlib import Path
from typing import Any

import numpy as np

from vibqa.play import protocol as P
from vibqa.play.esm_names import _GRP, _REC, _record_data, _subrecords, grid_of

ON = os.environ.get("VIBQA_GROUND", "1") == "1"
VERSION = 3
WORLD = 0x3C  # Tamriel. The walled cities are mostly walls, and the network is dense there
ON_LAND = 150.0  # higher above the land than this she stands on a bridge, a wall or a rock
CELL = 4096.0
SIDE = 33  # heights along one side of a cell, the last row shared with the next cell
STEP = 128.0  # between two of them
HEIGHT = 8.0  # one unit of the file


def _heights(rec: bytes) -> np.ndarray | None:
    """33 by 33 heights in units of 8, row by row to the north, from one LAND record."""
    raw = next((v for k, v in _subrecords(rec) if k == b"VHGT"), None)
    if raw is None or len(raw) < 4 + SIDE * SIDE:
        return None
    base = struct.unpack_from("<f", raw)[0]
    steps = np.frombuffer(raw, np.int8, SIDE * SIDE, 4).reshape(SIDE, SIDE).astype(np.int32)
    # The first of each row counts from the first of the row before, the rest from their neighbor to the west.
    steps[:, 0] = np.cumsum(steps[:, 0])
    return np.cumsum(steps, axis=1) + round(base)


def build(esm_path: Path) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """(world, x, y) of every exterior cell with land, its heights, and (world, the one around it)."""
    buf = memoryview(Path(esm_path).read_bytes())
    keys: list[tuple[int, int, int]] = []
    lands: list[np.ndarray] = []
    at: dict[int, tuple[int, int]] = {}
    within: list[tuple[int, int]] = []

    def walk(off: int, end: int, space: int | None, cell: int) -> None:
        while off + 20 <= end:
            if bytes(buf[off : off + 4]) == b"GRUP":
                _, size, label, kind = _GRP.unpack_from(buf, off)
                lab = struct.unpack("<I", label)[0]
                if kind == 0 and label == b"WRLD":
                    walk(off + 20, off + size, None, 0)
                elif kind == 1:
                    walk(off + 20, off + size, lab, 0)
                elif space is not None and kind in (4, 5):
                    walk(off + 20, off + size, space, cell)
                elif space is not None and kind in (6, 8, 9, 10):
                    walk(off + 20, off + size, space, lab)
                off += size
                continue
            kind, size, flags, ref = _REC.unpack_from(buf, off)
            body, off = off + 20, off + 20 + size
            if kind == b"WRLD":
                rec = _record_data(buf, body, size, flags)
                if outer := next((v for k, v in _subrecords(rec) if k == b"WNAM"), None):
                    within.append((ref, struct.unpack("<I", outer)[0]))
                continue
            if space is None or kind not in (b"CELL", b"LAND"):
                continue
            rec = _record_data(buf, body, size, flags)
            if kind == b"CELL":
                given = next((v for k, v in _subrecords(rec) if k == b"XCLC"), None)
                if (grid := grid_of(given, flags)) and (given or (space, *grid) not in keys):
                    at[ref] = grid
            elif cell in at and (land := _heights(rec)) is not None:
                keys.append((space, *at[cell]))
                lands.append(np.clip(land, -32768, 32767).astype(np.int16))

    walk(20 + _REC.unpack_from(buf, 0)[1], len(buf), None, 0)
    return (np.array(keys, np.int64).reshape(-1, 3),
            np.stack(lands) if lands else np.zeros((0, SIDE, SIDE), np.int16),
            np.array(within, np.int64).reshape(-1, 2))


def load(esm_path: Path, cache_dir: Path) -> Ground:
    """The heights stay on disk and are read cell by cell."""
    p = Path(esm_path)
    st = p.stat()
    name = f"ground_{p.name}_{st.st_size}_{int(st.st_mtime)}_v{VERSION}"
    files = [Path(cache_dir) / f"{name}_{part}.npy" for part in ("cells", "heights", "within")]
    if not all(f.is_file() for f in files):
        Path(cache_dir).mkdir(parents=True, exist_ok=True)
        for f, data in zip(files, build(p), strict=True):
            tmp = f.with_suffix(f".{uuid.uuid4().hex}.tmp")
            try:
                with tmp.open("wb") as out:
                    np.save(out, data)
                try:
                    tmp.replace(f)
                except PermissionError:
                    if not f.is_file():
                        raise  # another session may hold the published file open
            finally:
                tmp.unlink(missing_ok=True)
    return Ground(np.load(files[0]), np.load(files[1], mmap_mode="r"), np.load(files[2]))


class Ground:
    def __init__(self, cells: np.ndarray, heights: np.ndarray, within: Any = ()) -> None:
        self.cells = {tuple(int(v) for v in row): i for i, row in enumerate(cells)}
        self.within = {int(world): int(outer) for world, outer in within}
        self.heights = heights
        self._read: dict[int, list[list[int]]] = {}
        self._faces: dict[int, list[list[list[float]]]] = {}

    def _cell(self, world: int, i: int, j: int) -> int | None:
        """Which land lies at this corner. The game's own rule (`TESWorldSpace::FindLandDataInFile`)."""
        while world in self.within:
            world = self.within[world]
        return self.cells.get((world, i // (SIDE - 1), j // (SIDE - 1)))

    def corner(self, world: int, i: int, j: int) -> float | None:
        """The height at the corner `i` steps east and `j` steps north of the origin."""
        n = self._cell(world, i, j)
        if n is None:
            return None
        rows = self._read.get(n)
        if rows is None:
            rows = self._read[n] = self.heights[n].tolist()
        return rows[j % (SIDE - 1)][i % (SIDE - 1)] * HEIGHT

    def height(self, world: int, x: float, y: float) -> float | None:
        i, j = math.floor(x / STEP), math.floor(y / STEP)
        corners = [self.corner(world, i + a, j + b) for b in (0, 1) for a in (0, 1)]
        if None in corners:
            return None
        u, v = x / STEP - i, y / STEP - j
        a, b, c, d = corners
        return a + (b - a) * u + (d - b) * v if u >= v else a + (d - c) * u + (c - a) * v

    def slope(self, world: int, i: int, j: int, north: bool | int) -> float | None:
        """How steep the land is in the square north-east of a corner, in one of its two faces.

        The game lays every square as two triangles, parted from its south-west to its north-east corner. The
        land that is drawn parts every other square the other way, the land she walks on does not: 63,000
        recorded steps tell so. `rt_shara_46` was held 20 times where a face of 46.7 degrees meets one of
        48.5. With the four corners evened out there was no such line (AI-684)."""
        n = self._cell(world, i, j)
        if n is None:
            return None
        faces = self._faces.get(n)
        if faces is None:
            faces = self._faces[n] = steepness(np.maximum(self.heights[n] * HEIGHT, AFLOAT)).tolist()
        return faces[j % (SIDE - 1)][i % (SIDE - 1)][bool(north)]

    def _faced(self, world: int, spot: tuple[int, int], sides: tuple, up: bool) -> float | None:
        """How steep a way over these faces is, on its better side. None when nobody can go there."""
        best = None
        for side in sides:
            steep = 0.0
            for i, j, north in side:
                face = self.slope(world, spot[0] + i, spot[1] + j, north)
                if face is None or face > (STEEP if up else DOWN):
                    break
                steep = max(steep, face)
            else:
                best = steep if best is None else min(best, steep)
        return best

    def clear(self, world: int, a: list[float], b: list[float], dry: bool = False) -> bool:
        """Whether the straight line from `a` to `b` can be walked, as far as the land goes. `dry`: without
        swimming, for there is lava (AI-616)."""
        far = math.hypot(b[0] - a[0], b[1] - a[1])
        n = max(1, math.ceil(far / SAMPLE))
        before = None
        for k in range(n + 1):
            x, y = a[0] + (b[0] - a[0]) * k / n, a[1] + (b[1] - a[1]) * k / n
            h = self.height(world, x, y)
            if h is None or dry and h < DEEP:
                return False
            if before is not None and not _passable(before, h, far / n):
                return False
            if 0 < k < n and h > DEEP:
                dx, dy = HAIR * (a[1] - b[1]) / far, HAIR * (b[0] - a[0]) / far
                sides = [(_face(x / STEP + s * dx, y / STEP + s * dy),) for s in (1, -1)]
                if self._faced(world, (0, 0), sides, h > before) is None:
                    return False
            before = h
        return True

    def way(self, world: int, starts: list[tuple[list[float], float]], goal: list[float],
            avoid: list[list[float]] | None = None, dry: bool = False
            ) -> tuple[int, list[list[float]]] | None:
        """The cheapest way to `goal` from one of `starts`, each with what it costs to be there: which one it
        is, and the points to walk by, the goal last. None where the land lets nobody through."""
        gx, gy = goal[0], goal[1]
        ends = {}
        for i, j in _corners(gx, gy, 2):
            at = self._point(world, i, j)
            if at and (self.clear(world, at, goal, dry) or math.dist(at, goal[:3]) <= TOUCH):
                ends[i, j] = math.dist(at[:2], (gx, gy))
        if not ends:
            return None
        cost: dict[tuple[int, int], float] = {}
        back: dict[tuple[int, int], tuple[int, int] | None] = {}
        origin: dict[tuple[int, int], int] = {}
        heap: list[tuple[float, float, tuple[int, int]]] = []
        for n, (p, spent) in enumerate(starts):
            for spot in _corners(p[0], p[1], 1):
                at = self._point(world, *spot)
                if at is None or not (self.clear(world, p, at, dry) or math.dist(at[:2], p[:2]) <= STEP / 2):
                    continue
                g = spent + math.dist(p[:2], at[:2])
                if g < cost.get(spot, math.inf):
                    cost[spot], back[spot], origin[spot] = g, None, n
                    heapq.heappush(heap, (g + math.hypot(at[0] - gx, at[1] - gy), g, spot))
        shut = {spot for p in avoid or () for spot in _corners(p[0], p[1], 1)
                if math.dist((spot[0] * STEP, spot[1] * STEP), p[:2]) <= AVOID}
        seen = 0
        while heap and seen < MOST:
            _, g, spot = heapq.heappop(heap)
            if g > cost[spot]:
                continue
            seen += 1
            if spot == END:
                break
            if spot in ends and (total := g + ends[spot]) < cost.get(END, math.inf):
                cost[END], back[END] = total, spot
                heapq.heappush(heap, (total, total, END))
            here = self.corner(world, *spot)
            for (di, dj), run in MOVES:
                there = spot[0] + di, spot[1] + dj
                h = self.corner(world, *there)
                if h is None or there in shut or dry and h < DEEP or not _passable(here, h, run):
                    continue
                if (steep := self._faced(world, spot, OVER[di, dj], h > here)) is None:
                    continue
                ng = g + run * (SWIM if h < DEEP else 1.0 + steep * steep)
                if ng < cost.get(there, math.inf):
                    cost[there], back[there] = ng, spot
                    x, y = there[0] * STEP, there[1] * STEP
                    heapq.heappush(heap, (ng + math.hypot(x - gx, y - gy), ng, there))
        if END not in back:
            return None
        spot, path = back[END], []
        while spot is not None:
            path.append(self._point(world, *spot))
            first, spot = spot, back[spot]
        path.reverse()
        n = origin[first]
        return n, [*self._pull(world, [list(starts[n][0]), *path, list(goal)], dry)[1:]]

    def _point(self, world: int, i: int, j: int) -> list[float] | None:
        h = self.corner(world, i, j)
        return None if h is None else [i * STEP, j * STEP, h]

    def _pull(self, world: int, path: list[list[float]], dry: bool = False) -> list[list[float]]:
        """The same way with fewer corners."""
        out, k = [path[0]], 0
        while k < len(path) - 1:
            far = k + 1
            while far + 1 < len(path) and math.dist(path[k][:2], path[far + 1][:2]) <= LEG and self.clear(
                    world, path[k], path[far + 1], dry):
                far += 1
            out.append(path[far])
            k = far
        return out


STEEP = math.tan(math.radians(47.0))  # rise per unit of ground: a steeper face holds her
DOWN = 1.25  # 51 degrees down, a slide at worst
SAMPLE = 32.0
HAIR = 0.01  # of a square
DEEP = -70.0  # she swims where the bottom is lower than this. The water of Tamriel stands at 0
AFLOAT = -102.0  # the feet of a swimmer: she climbs a shore from there, not from the bottom
SWIM = 3.0  # what a unit of it costs
TOUCH = 140.0  # near enough to the goal to use it
AVOID = 110.0  # round a place where a walk got stuck
LEG = 1400.0  # the longest straight leg over open ground
MOST = 40000  # corners looked at
PATHS = 0.5  # what a unit of the path network costs, where one of open ground is 1
END = (1 << 30, 0)  # no corner of the land, but it sorts like one: two ways can cost the same (AI-754)
MOVES = [((i, j), math.hypot(i, j) * STEP) for i in range(-2, 3) for j in range(-2, 3)
         if math.gcd(i, j) == 1 and abs(i) + abs(j) <= 3]


def _passable(a: float, b: float, run: float) -> bool:
    if max(a, b) < DEEP:
        return True
    a, b = max(a, AFLOAT), max(b, AFLOAT)
    return b - a <= STEEP * run if b > a else a - b <= DOWN * run


def steepness(heights: np.ndarray) -> np.ndarray:
    """How steep every square between these corners is, `[north][east]`: its south-east and its north-west
    face."""
    a, b, c, d = heights[:-1, :-1], heights[:-1, 1:], heights[1:, :-1], heights[1:, 1:]
    return np.stack([np.hypot(b - a, d - b), np.hypot(d - c, c - a)], axis=-1) / STEP


def _faces_along(di: int, dj: int) -> tuple:
    """The faces a straight way from a corner to another leads over, a hair to its left and to its right: when
    it runs along the line between two, she can take either."""
    return tuple(tuple({_face(di * k / 40 - dj * side, dj * k / 40 + di * side) for k in range(1, 40)})
                 for side in (HAIR, -HAIR))


def _face(x: float, y: float) -> tuple[int, int, bool]:
    """The face this spot lies on, with squares for units."""
    i, j = math.floor(x), math.floor(y)
    return i, j, y - j > x - i


OVER = {move: _faces_along(*move) for move, _ in MOVES}


def _corners(x: float, y: float, reach: int) -> list[tuple[int, int]]:
    i, j = math.floor(x / STEP), math.floor(y / STEP)
    return [(a, b) for a in range(i - reach + 1, i + reach + 1) for b in range(j - reach + 1, j + reach + 1)]


def _leaves(land: Ground, space: int, points: list[list[float]]) -> list[tuple[list[float], float]]:
    """The points of a way over the network that stand on the land, each with what it costs to be there. The
    network goes round what the land does not know of, so its units count for less.

    rt_life_16 ran to its end nearest to Farwil Indarys, a ledge high over the lava, and the way over land led
    all the way back. Stuck on that, it began with the ledge again: two minutes in circles."""
    out, far = [], 0.0
    for k, p in enumerate(points):
        far += PATHS * math.dist(p[:2], points[k - 1][:2]) if k else 0.0
        h = land.height(space, *p[:2])
        if h is not None and abs(p[2] - h) < ON_LAND:
            out.append((p, far))
    return out


def round_cliffs(session: Any, obs: dict[str, Any], way: list[list[float]], goal: list[float],
                 avoid: list[list[float]] | None = None) -> list[list[float]]:
    """The points she walks by, with more of them where the straight line to the network, from its end to the
    goal, or all the way without it, leads over a cliff. Unchanged where the land knows no way either."""
    land, world, pos = getattr(session, "ground", None), getattr(session, "world", None), obs.get("pos")
    if not (ON and pos and isinstance(land, Ground) and hasattr(world, "worldspace")) or P.is_interior(obs):
        return way
    space = P.parse_hex_id(world.worldspace(P.fmt_id(P.parse_hex_id(obs.get("cell_id")))))
    dry = hasattr(world, "lava") and world.lava(obs["cell_id"]) is not None
    if space != WORLD and not dry:
        return way
    points = [list(pos[:3]), *way, list(goal[:3])]
    legs = [(points[0], points[1])] if len(points) == 2 else [points[:2], points[-2:]]
    rows = []
    for a, b in legs:
        floors = [land.height(space, *p[:2]) for p in (a, b)]
        on_it = None not in floors and all(
            abs(p[2] - h) < ON_LAND for p, h in zip((a, b), floors, strict=True))
        if not on_it or land.clear(space, a, b, dry):
            rows.append([])
        elif not rows or len(way) < 2:
            more = land.way(space, [(a, 0.0)], b, avoid, dry)
            rows.append(more[1][:-1] if more else [])
        elif more := land.way(space, (starts := _leaves(land, space, points[:-1])), b, avoid, dry):
            # Off the network where that is best, and not always at its end: that may be a dead end.
            at = next(k for k, p in enumerate(points) if p is starts[more[0]][0])
            if at == 0:
                return more[1][:-1]
            way = way[:at]
            rows.append(more[1][:-1])
        else:
            rows.append([])
    return [*rows[0], *way, *(rows[1] if len(rows) > 1 else [])]
