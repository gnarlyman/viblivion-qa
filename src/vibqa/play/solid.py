"""What stands where, and which ways lead over, under and round it (AI-648).

`Placed` knows every solid object of the game by its place, `Surfaces` is a map of the floors around one spot:
land, rocks, stairs and ledges, one above the other, with what is in the way. It is made in a fraction of a
second when a walk needs it. The rules are the engine's own (`bhkCharacterController`): up to 47 degrees
steep, up to 31 units at a step.
"""

from __future__ import annotations

import heapq
import math
import struct
import uuid
from functools import lru_cache
from pathlib import Path
from typing import NamedTuple

import numpy as np

from vibqa.play import nif
from vibqa.play.esm_names import _GRP, _REC, _record_data, _subrecords, _zstr
from vibqa.play.ground import Ground

VERSION = 1
KINDS = (b"STAT", b"ACTI", b"CONT", b"FURN")  # a door opens, a plant gives way
CELL = 4096.0
FAR = 3000.0  # the middle of a big rock may lie this far outside the map

GRAIN = 16.0  # width of one column of the map
STEEP = math.cos(math.radians(47.0))
STEP = 31.0  # she steps up so much, `fStepHeight`
BODY = 112.0  # room she needs above her feet
SAME = 6.0  # two surfaces nearer than this are one
FALL = 500.0  # hurts nobody
_FALL_PRICE = 300.0  # as if so many units longer: she may miss, or get stuck where she lands
JUMP = 112.0  # what a jump reaches, `climb.HIGH`, and a little hold
_JUMP_PRICE = 600.0
_HELD_PRICE = 300.0  # where she was held up a moment ago
_LEAP = 6  # columns from her feet to where a jump lands
_OUT = 4  # and to where she lands off an edge
TOUCH = 40.0


class Placed(NamedTuple):
    """Every solid object: where it is filed (`rooms`), its model, and x, y, z, three turns and the scale."""

    models: list[str]
    keys: np.ndarray  # (n, 3) world, x, y of the exterior cell, or (cell, NO, NO) indoors; sorted
    model: np.ndarray
    pose: np.ndarray  # (n, 7)
    folder: Path


NO = 1 << 20


def build(esm_path: Path) -> tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
    buf = memoryview(Path(esm_path).read_bytes())
    models: dict[int, str] = {}
    rows: list[tuple[tuple[int, int, int], int, tuple[float, ...]]] = []

    def walk(off: int, end: int, space: int | None, cell: int) -> None:
        while off + 20 <= end:
            if bytes(buf[off:off + 4]) == b"GRUP":
                _, size, label, kind = _GRP.unpack_from(buf, off)
                lab = struct.unpack("<I", label)[0]
                if kind != 0 or label in (*KINDS, b"CELL", b"WRLD"):
                    walk(off + 20, off + size, lab if kind == 1 else space,
                         lab if kind in (6, 8, 9, 10) else cell)
                off += size
                continue
            kind, size, flags, ref = _REC.unpack_from(buf, off)
            body, off = off + 20, off + 20 + size
            if flags & 0x20:
                continue
            if kind in KINDS:
                for tag, raw in _subrecords(_record_data(buf, body, size, flags)):
                    if tag == b"MODL":
                        models[ref] = _zstr(raw).casefold()
                        break
            elif kind == b"REFR" and not flags & 0x800:
                base, at, scale = 0, None, 1.0
                for tag, raw in _subrecords(_record_data(buf, body, size, flags)):
                    if tag == b"NAME":
                        base = struct.unpack("<I", raw)[0]
                    elif tag == b"XSCL":
                        scale = struct.unpack("<f", raw)[0]
                    elif tag == b"DATA" and len(raw) >= 24:
                        at = struct.unpack_from("<6f", raw)
                if at is None:
                    continue
                key = (cell, NO, NO) if space is None else (
                    space, math.floor(at[0] / CELL), math.floor(at[1] / CELL))
                rows.append((key, base, (*at, scale)))

    walk(20 + _REC.unpack_from(buf, 0)[1], len(buf), None, 0)
    rows = sorted(r for r in rows if r[1] in models)
    names = sorted(set(models.values()))
    number = {name: i for i, name in enumerate(names)}
    return (np.array(names), np.array([r[0] for r in rows], np.int64).reshape(-1, 3),
            np.array([number[models[r[1]]] for r in rows], np.int32),
            np.array([r[2] for r in rows], np.float32).reshape(-1, 7))


def load(esm_path: Path, cache_dir: Path) -> Placed:
    p = Path(esm_path)
    st = p.stat()
    file = Path(cache_dir) / f"solid_{p.name}_{st.st_size}_{int(st.st_mtime)}_v{VERSION}.npz"
    if not file.is_file():
        Path(cache_dir).mkdir(parents=True, exist_ok=True)
        tmp = file.with_suffix(f".{uuid.uuid4().hex}.tmp")
        try:
            with tmp.open("wb") as out:
                np.savez(out, **dict(zip(("names", "keys", "model", "pose"), build(p), strict=True)))
            try:
                tmp.replace(file)
            except PermissionError:
                if not file.is_file():
                    raise
        finally:
            tmp.unlink(missing_ok=True)
    with np.load(file) as z:
        return Placed(z["names"].tolist(), z["keys"], z["model"], z["pose"], p.parent)


def _turn(x: float, y: float, z: float) -> np.ndarray:
    """As `ModelLoader` turns a placed object: about x, then y, then z, each clockwise."""
    (sx, cx), (sy, cy), (sz, cz) = ((math.sin(a), math.cos(a)) for a in (x, y, z))
    about_x = np.array([[1, 0, 0], [0, cx, sx], [0, -sx, cx]])
    about_y = np.array([[cy, 0, -sy], [0, 1, 0], [sy, 0, cy]])
    return about_x @ about_y @ np.array([[cz, sz, 0], [-sz, cz, 0], [0, 0, 1]])


@lru_cache(maxsize=4)
def _filed(placed_id: int) -> dict[tuple[int, int, int], tuple[int, int]]:
    placed = _KNOWN[placed_id]
    keys = placed.keys
    edges = np.flatnonzero(np.any(np.diff(keys, axis=0) != 0, axis=1)) + 1
    starts = [0, *edges.tolist()] if len(keys) else []
    return {tuple(int(v) for v in keys[a]): (a, b)
            for a, b in zip(starts, [*starts[1:], len(keys)], strict=True)}


_KNOWN: dict[int, Placed] = {}


def around(placed: Placed, space: int | None, cell: int, x: float, y: float, reach: float, low: float,
           high: float) -> np.ndarray:
    """(n, 3, 3) the corners of every solid face near a spot. `space` is None indoors."""
    _KNOWN[id(placed)] = placed
    filed = _filed(id(placed))
    if space is None:
        keys = [(cell, NO, NO)]
    else:
        wide = reach + FAR
        keys = [(space, i, j) for i in range(math.floor((x - wide) / CELL), math.floor((x + wide) / CELL) + 1)
                for j in range(math.floor((y - wide) / CELL), math.floor((y + wide) / CELL) + 1)]
    out = [np.zeros((0, 3, 3), np.float32)]
    lower, upper = np.array([x - reach, y - reach, low]), np.array([x + reach, y + reach, high])
    for key in keys:
        a, b = filed.get(key, (0, 0))
        for n in range(a, b):
            mesh = nif.of(placed.folder, placed.models[placed.model[n]])
            if mesh is None or not mesh.whole or not len(mesh.faces):
                continue
            pose = placed.pose[n]
            wide = float(np.abs(mesh.corners).max()) * 1.74 * pose[6]
            if np.any(pose[:3] + wide < lower) or np.any(pose[:3] - wide > upper):
                continue
            spots = mesh.corners @ (_turn(*pose[3:6]).T * pose[6]).astype(np.float32) + pose[:3]
            faces = spots[mesh.faces]
            keep = np.all(faces.max(1) >= lower, 1) & np.all(faces.min(1) <= upper, 1)
            if keep.any():
                out.append(faces[keep])
    return np.concatenate(out)


def _land(ground: Ground, space: int, x0: float, y0: float, n: int) -> np.ndarray:
    """The height of the land in the middle of each column, NaN where there is none."""
    side = GRAIN * n
    i0, j0 = math.floor(x0 / 128.0), math.floor(y0 / 128.0)
    wide = math.ceil((x0 + side) / 128.0) - i0 + 1, math.ceil((y0 + side) / 128.0) - j0 + 1
    corner = np.array([[np.nan if (h := ground.corner(space, i0 + i, j0 + j)) is None else h
                        for j in range(wide[1])] for i in range(wide[0])])
    u = (x0 + GRAIN * (np.arange(n) + 0.5)) / 128.0 - i0
    v = (y0 + GRAIN * (np.arange(n) + 0.5)) / 128.0 - j0
    a, b = np.minimum(u.astype(int), wide[0] - 2), np.minimum(v.astype(int), wide[1] - 2)
    fu, fv = (u - a)[:, None], (v - b)[None, :]
    at = np.ix_
    return ((corner[at(a, b)] * (1 - fu) + corner[at(a + 1, b)] * fu) * (1 - fv)
            + (corner[at(a, b + 1)] * (1 - fu) + corner[at(a + 1, b + 1)] * fu) * fv)


def _sampled(faces: np.ndarray, x0: float, y0: float, n: int) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Where faces cross the middles of the columns, and points on the steep ones, which cross few:
    (column, height, whether one can stand there)."""
    if not len(faces):
        return np.zeros(0, np.int64), np.zeros(0), np.zeros(0, bool)
    a, ab, ac = faces[:, 0], faces[:, 1] - faces[:, 0], faces[:, 2] - faces[:, 0]
    normal = np.cross(ab, ac).astype(np.float64)
    size = np.linalg.norm(normal, axis=1)
    good = size > 1e-3
    flat = np.where(good, np.abs(normal[:, 2]) / np.maximum(size, 1e-9), 0.0) >= STEEP
    columns, heights, stand = [], [], []
    # Faces seen from above: every column middle inside.
    low = np.clip(np.ceil((faces[:, :, :2].min(1) - (x0, y0)) / GRAIN - 0.5), 0, n).astype(np.int64)
    high = np.clip(np.floor((faces[:, :, :2].max(1) - (x0, y0)) / GRAIN - 0.5) + 1, 0, n).astype(np.int64)
    span = np.maximum(high - low, 0)
    count = span[:, 0] * span[:, 1]
    count[np.abs(normal[:, 2]) < 1e-3] = 0
    which = np.repeat(np.arange(len(faces)), count)
    if len(which):
        k = np.arange(len(which)) - np.repeat(np.cumsum(count) - count, count)
        i, j = low[which, 0] + k // span[which, 1], low[which, 1] + k % span[which, 1]
        px = x0 + (i + 0.5) * GRAIN - a[which, 0]
        py = y0 + (j + 0.5) * GRAIN - a[which, 1]
        d = ab[which, 0] * ac[which, 1] - ab[which, 1] * ac[which, 0]
        u = (px * ac[which, 1] - py * ac[which, 0]) / d
        v = (ab[which, 0] * py - ab[which, 1] * px) / d
        hit = (u >= -1e-4) & (v >= -1e-4) & (u + v <= 1.0001)
        columns.append((i * n + j)[hit])
        heights.append((a[which, 2] + u * ab[which, 2] + v * ac[which, 2])[hit])
        stand.append(flat[which][hit])
    # Steep ones, by points on them.
    steep = np.flatnonzero(~flat & good)
    if len(steep):
        long = np.maximum(np.linalg.norm(ab[steep], axis=1), np.linalg.norm(ac[steep], axis=1))
        parts = np.clip(np.ceil(long / 12.0), 1, 120).astype(np.int64)
        for m in np.unique(parts):
            rows = steep[parts == m]
            s, t = np.meshgrid(np.arange(m + 1) / m, np.arange(m + 1) / m, indexing="ij")
            inside = s + t <= 1.0001
            s, t = s[inside], t[inside]
            p = a[rows, None] + s[None, :, None] * ab[rows, None] + t[None, :, None] * ac[rows, None]
            i = np.floor((p[..., 0] - x0) / GRAIN).astype(np.int64)
            j = np.floor((p[..., 1] - y0) / GRAIN).astype(np.int64)
            ok = (i >= 0) & (i < n) & (j >= 0) & (j < n)
            columns.append((i * n + j)[ok])
            heights.append(p[..., 2][ok])
            stand.append(np.zeros(int(ok.sum()), bool))
    return np.concatenate(columns), np.concatenate(heights), np.concatenate(stand)


class Surfaces:
    """The floors around (x, y), `reach` to each side."""

    def __init__(self, faces: np.ndarray, x: float, y: float, reach: float, land: np.ndarray | None = None,
                 dry_above: float = -math.inf) -> None:
        self.n = n = 2 * math.ceil(reach / GRAIN)
        self.x0, self.y0 = x - GRAIN * n / 2, y - GRAIN * n / 2
        column, height, stand = _sampled(faces, self.x0, self.y0, n)
        if land is not None:
            there = np.isfinite(land)
            slope = np.hypot(*np.gradient(np.where(there, land, 0.0), GRAIN))
            flat = there & (slope <= math.tan(math.radians(47.0)))
            column = np.concatenate([column, np.flatnonzero(there)])
            height = np.concatenate([height, land[there]])
            stand = np.concatenate([stand, flat[there]])
        order = np.lexsort((height, column))
        column, height, stand = column[order], height[order], stand[order]
        self.first = np.searchsorted(column, np.arange(n * n + 1))
        self.all = height  # everything in the way, column by column, from below
        # A floor has room above it, but for what lies on it: the edge of its own side, or another floor. That
        # one counts instead.
        key = column * _APART + height
        after = np.searchsorted(key, key + SAME, side="right")
        ends = np.append(height, np.inf)[after]
        room = (np.append(column, -1)[after] != column) | (ends - height > BODY)
        higher = np.append(0, np.cumsum(stand))
        alone = higher[after] - higher[np.arange(len(height)) + 1] == 0
        floors: dict[int, list[float]] = {}
        for k in np.flatnonzero(stand & (height > dry_above) & room & alone):
            floors.setdefault(int(column[k]), []).append(float(height[k]))
        self.floors = floors
        self._free: dict[tuple[int, float], bool] = {}

    def column(self, x: float, y: float) -> tuple[int, int] | None:
        i, j = math.floor((x - self.x0) / GRAIN), math.floor((y - self.y0) / GRAIN)
        return (i, j) if 0 <= i < self.n and 0 <= j < self.n else None

    def heights(self, x: float, y: float) -> list[float]:
        """All floors at a spot."""
        at = self.column(x, y)
        return self.floors.get(at[0] * self.n + at[1], []) if at else []

    def _between(self, i: int, j: int, low: float, high: float) -> bool:
        """Whether anything is in this column between two heights."""
        if not (0 <= i < self.n and 0 <= j < self.n):
            return False
        c = i * self.n + j
        a, b = self.first[c], self.first[c + 1]
        k = a + np.searchsorted(self.all[a:b], low)
        return bool(k < b and self.all[k] < high)

    def _blocked(self, i: int, j: int, z: float) -> bool:
        """Something in this column would be in the way of somebody whose feet are at `z`."""
        return self._between(i, j, z + STEP + 4.0, z + BODY - 8.0)

    def free(self, i: int, j: int, z: float) -> bool:
        """Whether her body, 28 wide, has room there."""
        key = (i * self.n + j, z)
        if (known := self._free.get(key)) is None:
            known = self._free[key] = not any(
                self._blocked(i + a, j + b, z) for a, b in ((1, 0), (-1, 0), (0, 1), (0, -1)))
        return known

    def _near(self, p: list[float], up: float, down: float, wide: int) -> list[tuple[int, int, float]]:
        at = self.column(p[0], p[1])
        if at is None:
            return []
        found = [(max(abs(a), abs(b)), abs(z - p[2]), at[0] + a, at[1] + b, z)
                 for a in range(-wide, wide + 1) for b in range(-wide, wide + 1)
                 if 0 <= at[0] + a < self.n and 0 <= at[1] + b < self.n
                 for z in self.floors.get((at[0] + a) * self.n + at[1] + b, ()) if -down <= z - p[2] <= up]
        return [row[2:] for row in sorted(found)]

    def _leaps(self, i: int, j: int, z: float) -> list[tuple[int, int, float, int]]:
        """Ledges a jump reaches from there: the first floor each way that is too high to step on."""
        out = []
        if self._blocked(i, j, z + 40.0):
            return out
        for a, b in _ROUND:
            for k in range(1, _LEAP + 1):
                u, v = i + a * k, j + b * k
                if not (0 <= u < self.n and 0 <= v < self.n):
                    break
                floors = self.floors.get(u * self.n + v, ())
                if any(-STEP <= h - z <= STEP for h in floors) and k > 1:
                    break  # she can walk that far first
                if (h := next((h for h in floors if STEP < h - z <= JUMP), None)) is not None:
                    if self.free(u, v, h):
                        out.append((u, v, h, k))
                        break
        return out

    def _drops(self, i: int, j: int, z: float, fall: float) -> list[tuple[int, int, float, int]]:
        """Where she lands when she walks off an edge there: a little way out, for the wall below the edge is
        in the first column."""
        out = []
        for a, b in _ROUND:
            for k in range(1, _OUT + 1):
                u, v = i + a * k, j + b * k
                if not (0 <= u < self.n and 0 <= v < self.n) or self._blocked(u, v, z):
                    break
                floors = self.floors.get(u * self.n + v, ())
                if any(abs(h - z) <= STEP + 4.0 for h in floors):
                    break  # no edge
                h = max((h for h in floors if h < z), default=None)
                if h is not None and z - h <= fall and not self._between(u, v, h + STEP, z + BODY - 8.0):
                    out.append((u, v, h, k))
                    break
        return out

    def spot(self, i: int, j: int, z: float) -> list[float]:
        return [self.x0 + (i + 0.5) * GRAIN, self.y0 + (j + 0.5) * GRAIN, z]

    def clear(self, start: list[float], to: list[float]) -> bool | None:
        """Whether she can walk straight there. None when no floor is known at one of the two ends."""
        begin, ends = self._near(start, 60.0, 80.0, 1), self._near(to, 60.0, 90.0, 1)
        if not begin or not ends:
            return None
        return any(self._line([a, b], 0, 1) for a in begin[:2] for b in ends[:4])

    def way(self, start: list[float], goals: list[tuple[list[float], float]], fall: float = FALL,
            avoid: list[list[float]] | tuple = ()) -> tuple[int, list[list[float]], float] | None:
        """The cheapest way from her feet to one of `goals`, each with what it still costs from there: which
        one, the points to walk by, and the whole cost. None when none can be reached here. `avoid`: spots
        she was held up at."""
        # On ground too steep to stand on she slides: from the floor beside it.
        begin = self._near(start, 60.0, 80.0, 2) or self._near(start, 60.0, 120.0, 6)
        if not begin:
            return None
        shut = {(i + a, j + b): z for p in avoid if (c := self.column(p[0], p[1])) for i, j, z in [(*c, p[2])]
                for a in (-1, 0, 1) for b in (-1, 0, 1)}

        def held(u: int, v: int, h: float) -> float:
            return _HELD_PRICE if shut and abs(shut.get((u, v), math.inf) - h) < BODY / 2 else 0.0

        ends: dict[tuple[int, int, float], tuple[float, int]] = {}
        for g, (p, rest) in enumerate(goals):
            for spot in self._near(p, 60.0, 90.0, 2)[:12]:
                price = rest + math.dist(self.spot(*spot)[:2], p[:2])
                if price < ends.get(spot, (math.inf, 0))[0]:
                    ends[spot] = price, g
        if not ends:
            return None
        cost: dict[tuple[int, int, float], float] = {}
        back: dict[tuple[int, int, float], tuple[int, int, float] | None] = {}
        heap: list[tuple[float, tuple[int, int, float]]] = []
        for spot in begin[:9]:
            cost[spot] = math.dist(self.spot(*spot), start[:3])
            back[spot] = None
            heapq.heappush(heap, (cost[spot], spot))
        best: tuple[float, tuple[int, int, float]] | None = None
        done: set[tuple[int, int, float]] = set()
        while heap:
            spent, at = heapq.heappop(heap)
            if at in done:
                continue
            done.add(at)
            if best and spent >= best[0]:
                break
            if at in ends and (best is None or spent + ends[at][0] < best[0]):
                best = spent + ends[at][0], at
            i, j, z = at
            for u, v, h, k in [*self._leaps(i, j, z), *self._drops(i, j, z, fall)]:
                price = spent + GRAIN * k + abs(h - z) + (_JUMP_PRICE if h > z else _FALL_PRICE) + held(
                    u, v, h)
                if price < cost.get((u, v, h), math.inf):
                    cost[u, v, h], back[u, v, h] = price, at
                    heapq.heappush(heap, (price, (u, v, h)))
            for a, b in _ROUND:
                u, v = i + a, j + b
                if not (0 <= u < self.n and 0 <= v < self.n):
                    continue
                far = GRAIN * (1.4142 if a and b else 1.0)
                for h in self.floors.get(u * self.n + v, ()):
                    rise = h - z
                    if abs(rise) > STEP + (4.0 if rise < 0 else 0.0):
                        continue
                    price = spent + math.hypot(far, rise) + held(u, v, h)
                    if not self.free(u, v, h):
                        price += 40.0  # tight: only where nothing else leads on
                        if a and b or self._blocked(u, v, h):
                            continue
                    to = (u, v, h)
                    if price < cost.get(to, math.inf):
                        cost[to], back[to] = price, at
                        heapq.heappush(heap, (price, to))
        if best is None:
            return None
        whole, at = best
        goal = ends[at][1]
        path = []
        step: tuple[int, int, float] | None = at
        while step is not None:
            path.append(step)
            step = back[step]
        return goal, self._straight(path[::-1]), whole

    def _straight(self, path: list[tuple[int, int, float]]) -> list[list[float]]:
        """The corners of a way: between two of them she can go straight."""
        out, k = [path[0]], 0
        while k < len(path) - 1:
            far = k + 1
            for m in range(min(len(path) - 1, k + 24), k + 1, -1):
                if self._line(path, k, m):
                    far = m
                    break
            out.append(path[far])
            k = far
        return [self.spot(*p) for p in out[1:]] or [self.spot(*path[-1])]

    def _line(self, path: list[tuple[int, int, float]], k: int, m: int) -> bool:
        """Whether the straight line between two points of a way stays on floors as even as the way itself."""
        (i, j, z), (u, v, _) = path[k], path[m]
        n = 2 * max(abs(u - i), abs(v - j))
        for s in range(1, n + 1):
            a, b = round(i + (u - i) * s / n), round(j + (v - j) * s / n)
            nearest = min(self.floors.get(a * self.n + b, ()), key=lambda h: abs(h - z), default=None)
            if nearest is None or abs(nearest - z) > STEP or not self.free(a, b, nearest):
                return False
            z = nearest
        return abs(z - path[m][2]) < 1.0


_APART = 1e6  # more than any height, so that columns stay in order
_ROUND = tuple((a, b) for a in (-1, 0, 1) for b in (-1, 0, 1) if a or b)


def surfaces(placed: Placed, ground: Ground | None, space: int | None, cell: int, pos: list[float],
             reach: float = 1200.0, dry_above: float = -math.inf) -> Surfaces:
    faces = around(placed, space, cell, pos[0], pos[1], reach, pos[2] - 1500.0, pos[2] + 1500.0)
    n = 2 * math.ceil(reach / GRAIN)
    land = _land(ground, space, pos[0] - GRAIN * n / 2, pos[1] - GRAIN * n / 2, n) if (
        ground is not None and space is not None) else None
    return Surfaces(faces, pos[0], pos[1], reach, land, dry_above)
