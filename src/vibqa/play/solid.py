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
from bisect import bisect_left
from collections.abc import Iterable, Iterator, Sequence
from functools import cached_property, lru_cache
from itertools import pairwise
from pathlib import Path
from typing import Any, NamedTuple

import numpy as np

from vibqa.play import esm_names as E
from vibqa.play import nif
from vibqa.play.esm_names import _subrecords, _zstr
from vibqa.play.ground import Ground
from vibqa.play.zones import Zone

VERSION = 5  # of the floors: what is worked out from them is kept under this number too
KINDS = (b"STAT", b"ACTI", b"CONT", b"FURN", DOOR := b"DOOR")  # a plant gives way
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
_HELD_PRICE = 300.0  # where she was held up a moment ago, or is as likely as not to be: see `_Net`
SLOW, _TOIL = 0.6, 3.0  # up a steeper hill she gets slower and slower: at 45 degrees 2 units a frame
_HOLDS = math.tan(math.radians(47.0))
_LEAP = 6  # columns from her feet to where a jump lands
_OUT = 4  # and to where she lands off an edge
_CARRY, _SINKS = 5.0, 6.0  # units a frame: a run takes her on as she falls, and how fast a fall is
LEDGE, _LANDING = 90.0, 5  # a jump brings her back up from there. Columns she may slide on after a fall
TOUCH = 40.0
_SLIDES = 400.0  # so far to each side over ground too steep to stand on, to a floor beside it
_CLIFF = 2.0  # down a slope steeper than that she would fall
SWIMS = 14.0  # over the feet of who floats: a bottom no higher than that she touches, and swims all the same


# The floor round the pit at the bottom of the towers of Oblivion. The pit is 328 wide and 76 below the piece,
# the rail round it reaches out to 400 and up to 91: 167 above the bottom, and a jump brings 88.
PIT_RING, PIT_WIDE, PIT_LOW, PIT_HIGH = "citadelinnerringfloor01.nif", 370.0, -80.0, 100.0


class Placed(NamedTuple):
    """Every solid object: where it is filed (`rooms`), its model, and x, y, z, three turns and the scale."""

    models: list[str]
    keys: np.ndarray  # (n, 3) world, x, y of the exterior cell, or (cell, NO, NO) indoors; sorted
    model: np.ndarray
    pose: np.ndarray  # (n, 7)
    folder: Path


NO = 1 << 20


_Row = tuple[tuple[int, int, int], int, tuple[float, ...], int]


def _rows(files: tuple[Path, ...]) -> tuple[dict[int, str], list[_Row]]:
    """The models by what is placed, and each placed thing: where it is filed, what, its pose, and which."""
    models: dict[int, str] = {}
    doors: set[int] = set()
    placed: list[tuple[tuple[int, int, int], int, tuple[float, ...], int, bool]] = []
    groups = {*KINDS, b"CELL", b"WRLD"}
    for kind, flags, ref, space, cell, data in E.IndexRecords(files, groups).select(groups):
        if flags & E.DELETED:
            continue
        if kind in KINDS:
            if kind == DOOR:
                doors.add(ref)
            if model := next((raw for tag, raw in _subrecords(data) if tag == b"MODL"), None):
                models[ref] = _zstr(model).casefold()
        elif kind == b"REFR" and not flags & 0x800:
            base, at, scale, leads = 0, None, 1.0, False
            for tag, raw in _subrecords(data):
                if tag == b"NAME":
                    base = struct.unpack("<I", raw)[0]
                elif tag == b"XSCL":
                    scale = struct.unpack("<f", raw)[0]
                elif tag == b"DATA" and len(raw) >= 24:
                    at = struct.unpack_from("<6f", raw)
                elif tag == b"XTEL":
                    leads = True
            if at is not None:
                key = (cell, NO, NO) if space is None else (
                    space, math.floor(at[0] / CELL), math.floor(at[1] / CELL))
                placed.append((key, base, (*at, scale), ref, leads))
    # A door opens, but one that leads to another place stays as it is. The one of the World Breaker has the
    # stairs up to it in its model.
    return models, sorted(row[:4] for row in placed if row[1] in models and (row[4] or row[1] not in doors))


def build(files: tuple[Path, ...]) -> tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
    models, rows = _rows(files)
    names = sorted(set(models.values()))
    number = {name: i for i, name in enumerate(names)}
    return (np.array(names), np.array([r[0] for r in rows], np.int64).reshape(-1, 3),
            np.array([number[models[r[1]]] for r in rows], np.int32),
            np.array([r[2] for r in rows], np.float32).reshape(-1, 7))


def load(esm_path: Path, cache_dir: Path, plugins: Iterable[str | Path] | None = None) -> Placed:
    files = E.load_order(Path(esm_path), plugins)
    file = Path(cache_dir) / f"solid_{E.signature(files)}_v{VERSION}.npz"
    if not file.is_file():
        Path(cache_dir).mkdir(parents=True, exist_ok=True)
        tmp = file.with_suffix(f".{uuid.uuid4().hex}.tmp")
        try:
            with tmp.open("wb") as out:
                np.savez(out, **dict(zip(("names", "keys", "model", "pose"), build(files), strict=True)))
            try:
                tmp.replace(file)
            except PermissionError:
                if not file.is_file():
                    raise
        finally:
            tmp.unlink(missing_ok=True)
    with np.load(file) as z:
        return Placed(z["names"].tolist(), z["keys"], z["model"], z["pose"], files[0].parent)


def refs(esm_path: Path, cache_dir: Path, plugins: Iterable[str | Path] | None = None) -> np.ndarray:
    """Which thing each row of `Placed` is."""
    files = E.load_order(Path(esm_path), plugins)
    file = Path(cache_dir) / f"solid_refs_{E.signature(files)}_v{VERSION}.npy"
    if not file.is_file():
        found = np.array([row[3] for row in _rows(files)[1]], np.int64)
        Path(cache_dir).mkdir(parents=True, exist_ok=True)
        tmp = file.with_suffix(f".{uuid.uuid4().hex}.tmp")
        with tmp.open("wb") as out:
            np.save(out, found)
        try:
            tmp.replace(file)
        except PermissionError:  # another session reads the one it has just made
            tmp.unlink(missing_ok=True)
        return found
    return np.load(file)


def body(placed: Placed, row: int) -> np.ndarray:
    """(n, 3, 3) the corners of every solid face of the thing in this row, where it stands."""
    for rest in (False, True):
        mesh = nif.of(placed.folder, placed.models[int(placed.model[row])], rest)
        if mesh is not None and len(mesh.faces):
            return _posed(mesh, placed.pose[row])[mesh.faces]
    return np.zeros((0, 3, 3), np.float32)


def _posed(mesh: nif.Mesh, pose: np.ndarray) -> np.ndarray:
    return mesh.corners @ (_turn(*pose[3:6]).T * pose[6]).astype(np.float32) + pose[:3]


def without(placed: Placed, rows: np.ndarray) -> Placed:
    """The same place, but these rows of it are gone."""
    return placed._replace(**{name: np.delete(getattr(placed, name), rows, 0)
                              for name in ("keys", "model", "pose")})


def pits(placed: Placed, room: int) -> list[Zone]:
    """The pits in this room that nobody gets out of, rail and all. A way that leads down beside one counts
    the run that she still has when she lands, as it does beside what kills. batch1_good_079 and _080 meant to
    land on the rail after 475 units, behind one of its posts, and it took them in (AI-867)."""
    first, last = np.searchsorted(placed.keys[:, 0], [room, room + 1])
    at = {tuple(round(float(v)) for v in placed.pose[k][:3]) + (float(placed.pose[k][6]),)
          for k in range(first, last) if placed.models[placed.model[k]].endswith("\\" + PIT_RING)}
    return [Zone((x, y, z + (PIT_LOW + PIT_HIGH) / 2 * size),
                 (PIT_WIDE * size, PIT_WIDE * size, (PIT_HIGH - PIT_LOW) / 2 * size), 0.0, True)
            for x, y, z, size in sorted(at)]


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


@lru_cache(maxsize=4)
def _extents(placed_id: int) -> np.ndarray:
    placed = _KNOWN[placed_id]
    return np.full((len(placed.models), 2), -1.0, dtype=np.float32)


def around(placed: Placed, space: int | None, cell: int, x: float, y: float, reach: float, low: float,
           high: float, rest: bool = False) -> np.ndarray:
    """(n, 3, 3) the corners of every solid face near a spot. `space` is None indoors. `rest`: with what can
    move, where it stands as long as nobody has used it."""
    pid = id(placed)
    _KNOWN[pid] = placed
    filed = _filed(pid)
    extents = _extents(pid)
    r_idx = 1 if rest else 0
    if space is None:
        keys = [(cell, NO, NO)]
    else:
        wide = reach + FAR
        keys = [(space, i, j) for i in range(math.floor((x - wide) / CELL), math.floor((x + wide) / CELL) + 1)
                for j in range(math.floor((y - wide) / CELL), math.floor((y + wide) / CELL) + 1)]
    out = [np.zeros((0, 3, 3), np.float32)]
    lower, upper = np.array([x - reach, y - reach, low]), np.array([x + reach, y + reach, high])
    lower32, upper32 = lower.astype(np.float32), upper.astype(np.float32)
    slices = []
    for key in keys:
        a, b = filed.get(key, (0, 0))
        if b > a:
            slices.append(np.arange(a, b, dtype=np.int64))
    if not slices:
        return out[0]
    idx = np.concatenate(slices) if len(slices) > 1 else slices[0]
    m_idx = placed.model[idx]
    ext = extents[m_idx, r_idx]
    # Fast vectorized AABB cull for all models whose extent has already been cached.
    known_mask = ext > 0.0
    if np.any(known_mask):
        k_idx = idx[known_mask]
        k_pose = placed.pose[k_idx]
        k_wide = (ext[known_mask] * k_pose[:, 6])[:, None]
        k_hit = np.all(k_pose[:, :3] + k_wide >= lower32, axis=1) & np.all(
            k_pose[:, :3] - k_wide <= upper32, axis=1
        )
        known_surv = k_idx[k_hit]
    else:
        known_surv = np.zeros(0, dtype=np.int64)
    unknown_surv = idx[ext < 0.0]
    surv = np.concatenate((unknown_surv, known_surv)) if len(unknown_surv) and len(known_surv) else (
        unknown_surv if len(unknown_surv) else known_surv
    )
    for n in surv.tolist():
        mi = int(placed.model[n])
        mesh = nif.of(placed.folder, placed.models[mi], rest)
        if mesh is None or not mesh.whole or not len(mesh.faces):
            extents[mi, r_idx] = 0.0
            continue
        base_ext = float(extents[mi, r_idx])
        if base_ext < 0.0:
            base_ext = float(np.abs(mesh.corners).max()) * 1.74
            extents[mi, r_idx] = base_ext
        pose = placed.pose[n]
        wide = base_ext * float(pose[6])
        if np.any(pose[:3] + wide < lower) or np.any(pose[:3] - wide > upper):
            continue
        faces = _posed(mesh, pose)[mesh.faces]
        keep = np.all(faces.max(1) >= lower, 1) & np.all(faces.min(1) <= upper, 1)
        if keep.any():
            out.append(faces[keep])
    return np.concatenate(out)


def _land(ground: Ground, space: int, x0: float, y0: float, n: int) -> tuple[np.ndarray, np.ndarray]:
    """The height of the land in the middle of each column, NaN where there is none, and how steep it is: on
    the two faces the game lays each square with (AI-684)."""
    side = GRAIN * n
    i0, j0 = math.floor(x0 / 128.0), math.floor(y0 / 128.0)
    wide = math.ceil((x0 + side) / 128.0) - i0 + 1, math.ceil((y0 + side) / 128.0) - j0 + 1
    corner = np.array([[np.nan if (h := ground.corner(space, i0 + i, j0 + j)) is None else h
                        for j in range(wide[1])] for i in range(wide[0])])
    u = (x0 + GRAIN * (np.arange(n) + 0.5)) / 128.0 - i0
    v = (y0 + GRAIN * (np.arange(n) + 0.5)) / 128.0 - j0
    a, b = np.minimum(u.astype(int), wide[0] - 2), np.minimum(v.astype(int), wide[1] - 2)
    fu, fv = (u - a)[:, None], (v - b)[None, :]
    at, north = np.ix_, fv > fu
    sw, se, nw, ne = corner[at(a, b)], corner[at(a + 1, b)], corner[at(a, b + 1)], corner[at(a + 1, b + 1)]
    east, up = np.where(north, ne - nw, se - sw), np.where(north, nw - sw, ne - se)
    return sw + east * fu + up * fv, np.hypot(east, up) / 128.0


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
    # Not empty: a sliver between the middles is in none of them, and that ended a session (AI-814).
    columns, heights, stand = [np.zeros(0, np.int64)], [np.zeros(0)], [np.zeros(0, bool)]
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


class _Net:
    """Every spot of a map and where a step leads from it, worked out for all of them at once. One by one it
    took a search 4 seconds, up to 15 on a big map, and the game does not wait: batch1_knight_070 stood still
    for it with two enemies on her, and lost 72 health (AI-862)."""

    def __init__(self, ground: Surfaces) -> None:
        n = ground.n
        rows = [(c, h) for c in sorted(ground.floors) for h in dict.fromkeys(sorted(ground.floors[c]))]
        self.z = [h for _, h in rows]
        self.spots = [(*divmod(c, n), h) for c, h in rows]
        self.of = {spot: k for k, spot in enumerate(self.spots)}
        self.at: dict[int, list[int]] = {}
        for k, (c, _) in enumerate(rows):
            self.at.setdefault(c, []).append(k)
        column, z = np.array([c for c, _ in rows], np.int64), np.array(self.z, np.float64)
        i, j = np.divmod(column, n)
        tall = np.repeat(np.arange(n * n), np.diff(ground.first)) * _APART + ground.all
        key, count = column * _APART + z, len(rows)

        def blocked(a: int, b: int) -> np.ndarray:
            """`_blocked` in the column beside every spot, at the height of the spot."""
            there = (i + a >= 0) & (i + a < n) & (j + b >= 0) & (j + b < n)
            c = column + a * n + b
            low, high = z + STEP + 4.0, z + BODY - 8.0
            out = np.zeros(count, bool)
            at = c[there] * _APART
            out[there] = np.searchsorted(tall, at + low[there]) < np.searchsorted(tall, at + high[there])
            if ground._deadly:
                for k in np.flatnonzero(there & np.isin(c, list(ground._deadly))):
                    out[k] = out[k] or any(low[k] < top and high[k] > foot for foot, top in
                                           ground._deadly[int(c[k])])
            return out

        shut = blocked(0, 0)
        east, west, north, south = blocked(1, 0), blocked(-1, 0), blocked(0, 1), blocked(0, -1)
        tight = east | west | north | south
        # One column wide. Of 367 walks that led through such a passage 185 ended in it.
        pinched = east & west | north & south
        hill = np.array([row in ground._hill for row in rows], bool)
        even, steps = np.ones(count, bool), []
        for turn, (a, b) in enumerate(_ROUND):
            for k in (1, 2):
                there = (i + a * k >= 0) & (i + a * k < n) & (j + b * k >= 0) & (j + b * k < n)
                at = (column + (a * n + b) * k) * _APART + z
                first = np.searchsorted(key, at - STEP)
                last = np.searchsorted(key, at + STEP, side="right")
                even &= ~there | (last > first)
                if k > 1:
                    continue
                even &= ~there | (np.searchsorted(key, at + JUMP, side="right") == last)
                first = np.searchsorted(key, at - STEP - 4.0)
                many = np.where(there, last - first, 0)
                here = np.repeat(np.arange(count), many)
                to = np.arange(len(here)) - np.repeat(np.cumsum(many) - many, many) + np.repeat(first, many)
                rise = z[to] - z[here]
                far = GRAIN * (1.4142 if a and b else 1.0)
                price = np.hypot(far, rise) + np.where(hill[to] & (rise > SLOW * far), _TOIL * (
                    rise - SLOW * far), 0.0) + 40.0 * tight[to] + _HELD_PRICE * (
                        pinched[to] & ~pinched[here])  # tight: only where nothing else leads on
                ok = ~(tight[to] & shut[to]) & ~(tight[to] if a and b else np.zeros(len(to), bool))
                steps.append((here[ok], np.full(int(ok.sum()), turn), to[ok], price[ok]))
        self.even = even.tolist()
        here, turn, to, price = (np.concatenate(rows) for rows in zip(*steps, strict=True))
        order = np.lexsort((to, turn, here))
        self._first = np.searchsorted(here[order], np.arange(count + 1)).tolist()
        self._steps = list(zip(to[order].tolist(), price[order].tolist(), strict=True))

    def walks(self, k: int) -> list[tuple[int, float]]:
        """The spots one step away from this one, each with what the step costs."""
        return self._steps[self._first[k]:self._first[k + 1]]


class Surfaces:
    """The floors around (x, y), `reach` to each side."""

    def __init__(self, faces: np.ndarray, x: float, y: float, reach: float,
                 land: tuple[np.ndarray, np.ndarray] | None = None, dry_above: float = -math.inf,
                 swim: float | np.ndarray | None = None, deadly: Iterable[Zone] = ()) -> None:
        """`land`: its height and how steep it is, column by column. `swim`: how high a swimmer's feet are
        here, or in each column. Where she has room there, she can go too (AI-671), and nobody stands on what
        is deeper. `deadly`: areas that kill whoever touches them, like the column of fire in every tower of
        Oblivion. They count as solid (AI-788)."""
        self.n = n = 2 * math.ceil(reach / GRAIN)
        self.x0, self.y0 = x - GRAIN * n / 2, y - GRAIN * n / 2
        column, height, stand = _sampled(faces, self.x0, self.y0, n)
        self._hill: set[tuple[int, float]] = set()
        under = np.full(n * n, -np.inf)
        if land is not None:
            land, slope = land
            there = np.isfinite(land) & np.isfinite(slope)
            under[there.ravel()] = land[there] - SAME  # nobody gets under the land (AI-723)
            flat = slope[there] <= _HOLDS
            column = np.concatenate([column, np.flatnonzero(there)])
            height = np.concatenate([height, land[there]])
            stand = np.concatenate([stand, flat])
            slow = there & (slope > SLOW) & (slope <= _HOLDS)
            self._hill = set(zip(np.flatnonzero(slow).tolist(), land[slow].tolist(), strict=True))
        order = np.lexsort((height, column))
        column, height, stand = column[order], height[order], stand[order]
        self.first = np.searchsorted(column, np.arange(n * n + 1))
        self.all = height  # everything in the way, column by column, from below
        self._first, self._all = self.first.tolist(), height.tolist()  # for one look at a time
        # A floor has room above it, but for what is no higher than a step: the front of the next stair, or
        # another floor. That one counts instead.
        key = column * _APART + height
        after = np.searchsorted(key, key + STEP, side="right")
        ends = np.append(height, np.inf)[after]
        room = (np.append(column, -1)[after] != column) | (ends - height > BODY)
        higher = np.append(0, np.cumsum(stand))
        alone = higher[after] - higher[np.arange(len(height)) + 1] == 0
        floors: dict[int, list[float]] = {}
        raw_afloat = np.broadcast_to(np.ravel(-math.inf if swim is None else swim), n * n)
        self._afloat = afloat = np.where(
            np.isfinite(raw_afloat) & (np.abs(raw_afloat) < _APART / 2), raw_afloat, -math.inf
        )
        lowest = np.maximum(dry_above, afloat - SAME)
        mask = stand & (height > lowest[column]) & (height >= under[column]) & room & alone
        sel_c = column[mask]
        sel_h = height[mask]
        if len(sel_c):
            cuts = np.flatnonzero(np.diff(sel_c)) + 1
            starts = np.concatenate(([0], cuts)).tolist()
            ends = np.concatenate((cuts, [len(sel_c)])).tolist()
            h_list = sel_h.tolist()
            c_list = sel_c[starts].tolist()
            floors = {c: h_list[s:e] for c, s, e in zip(c_list, starts, ends, strict=True)}
        self.floors = floors
        wet = np.flatnonzero(np.isfinite(afloat) & (afloat >= under))
        low = wet * _APART + afloat[wet]
        over = np.searchsorted(key, low - SAME)
        # Under a rock she ducks as deep as a step.
        feet = np.minimum(low, np.append(key, np.inf)[over] - BODY)
        for k in np.flatnonzero((feet >= low - STEP) & (np.append(-np.inf, key)[over] <= feet)).tolist():
            floors.setdefault(c := int(wet[k]), []).insert(0, float(feet[k] - c * _APART))
        self._free: dict[tuple[int, float], bool] = {}
        self._deadly: dict[int, list[tuple[float, float]]] = {}
        for zone in deadly:
            low, high = zone.pos[2] - zone.half[2], zone.pos[2] + zone.half[2]
            wide = max(zone.half[:2]) * 1.5 + 2 * GRAIN
            near = [range(max(0, math.floor((mid - wide) / GRAIN)), min(n, math.ceil((mid + wide) / GRAIN)))
                    for mid in (zone.pos[0] - self.x0, zone.pos[1] - self.y0)]
            for i in near[0]:
                for j in near[1]:
                    if zone.over(self.x0 + (i + 0.5) * GRAIN, self.y0 + (j + 0.5) * GRAIN, 14.0 + GRAIN):
                        self._deadly.setdefault(c := i * n + j, []).append((low, high))
                        if c in floors:
                            floors[c] = [h for h in floors[c] if not low - BODY < h < high]

    def column(self, x: float, y: float) -> tuple[int, int] | None:
        i, j = math.floor((x - self.x0) / GRAIN), math.floor((y - self.y0) / GRAIN)
        return (i, j) if 0 <= i < self.n and 0 <= j < self.n else None

    def heights(self, x: float, y: float) -> list[float]:
        """All floors at a spot."""
        at = self.column(x, y)
        return self.floors.get(at[0] * self.n + at[1], []) if at else []

    def gap(self, x: float, y: float, z: float) -> tuple[float, float]:
        """From what is under this height to what is over it, at a spot."""
        if (at := self.column(x, y)) is None:
            return -math.inf, math.inf
        a, b = self._first[c := at[0] * self.n + at[1]], self._first[c + 1]
        k = bisect_left(self._all, z, a, b)
        return self._all[k - 1] if k > a else -math.inf, self._all[k] if k < b else math.inf

    def rooms(self, x: float, y: float) -> list[tuple[float, float]]:
        """All that is free at a spot, from what is under it to what is over it."""
        at = self.column(x, y)
        c = at and at[0] * self.n + at[1]
        faces = self._all[self._first[c]:self._first[c + 1]] if at else ()
        return list(pairwise([*faces, math.inf])) if len(faces) else [(-math.inf, math.inf)]

    def _between(self, i: int, j: int, low: float, high: float) -> bool:
        """Whether anything is in this column between two heights."""
        if not (0 <= i < self.n and 0 <= j < self.n):
            return False
        c = i * self.n + j
        if self._deadly and any(low < top and high > foot for foot, top in self._deadly.get(c, ())):
            return True
        b = self._first[c + 1]
        k = bisect_left(self._all, low, self._first[c], b)
        return k < b and self._all[k] < high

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
        if self._blocked(i, j, z + 40.0) or z < self._afloat[i * self.n + j] + SWIMS:
            return out
        for a, b in _ROUND:
            gates: list[tuple[tuple[int, int], ...]] = []  # columns on the way, one of each has to let her by
            for k in range(1, _LEAP + 1):
                u, v = i + a * k, j + b * k
                if not (0 <= u < self.n and 0 <= v < self.n):
                    break
                if a and b:  # the columns of a wall that runs aslant touch at a corner only
                    gates.append(((u - a, v), (u, v - b)))
                    if all(self._bars(*at, z) for at in gates[-1]):
                        break
                floors = self.floors.get(u * self.n + v, ())
                if any(-STEP <= h - z <= STEP for h in floors) and k > 1:
                    break  # she can walk that far first
                if (h := next((h for h in floors if STEP < h - z <= JUMP), None)) is not None:
                    if any(all(self._blocked(*at, h) for at in gate) for gate in gates):
                        break  # there is no room as high up as that in front of it
                    if self.free(u, v, h):
                        out.append((u, v, h, k))
                        break
                if self._bars(u, v, z):
                    break
                gates.append(((u, v),))
        return out

    def _bars(self, i: int, j: int, z: float) -> bool:
        """Whether something in this column is too high to jump over from `z`, or hangs too low over it. The
        rail round the pit of the Anguish Keep ends 156 above its floor, and the way led through it."""
        c = i * self.n + j
        a, b = self._first[c], self._first[c + 1]
        low = bisect_left(self._all, z - STEP, a, b)
        high = bisect_left(self._all, z + JUMP, low, b)
        feet = max(z, self._all[high - 1]) if high > low else z
        return high < b and self._all[high] < feet + BODY - 8.0

    def _drops(self, i: int, j: int, z: float, fall: float) -> list[tuple[int, int, float, int]]:
        """Where she lands when she walks off an edge there: a little way out, for the wall below the edge is
        in the first column."""
        out = []
        for a, b in _ROUND:
            for k in range(1, _OUT + 1):
                u, v = i + a * k, j + b * k
                if not (0 <= u < self.n and 0 <= v < self.n) or self._blocked(u, v, z) or (
                        a and b and self._blocked(u - a, v, z) and self._blocked(u, v - b, z)):
                    break
                floors = self.floors.get(u * self.n + v, ())
                if any(abs(h - z) <= STEP + 4.0 for h in floors):
                    break  # no edge
                h = max((h for h in floors if h < z), default=None)
                if h is not None and z - h <= fall and not self._between(u, v, h + STEP, z + BODY - 8.0):
                    if z - h > LEDGE and self._narrow(u, v, a, b, h):
                        continue  # she falls past it
                    if self._deadly and self._into_death(u, v, a, b, z, h):
                        break
                    out.append((u, v, h, k))
                    break
        return out

    def _into_death(self, i: int, j: int, a: int, b: int, z: float, h: float) -> bool:
        """Whether a run off an edge would carry her on into a deadly area before she lands. In The Blood
        Feast she meant to come down 386 from the middle, and touched the column at 248 (AI-788)."""
        far = math.ceil((z - h) / _SINKS * _CARRY / (GRAIN * math.hypot(a, b)))
        return any(low < z + BODY and high > h for k in range(far + 1)
                   if 0 <= i + a * k < self.n and 0 <= j + b * k < self.n
                   for low, high in self._deadly.get((i + a * k) * self.n + j + b * k, ()))

    def _narrow(self, i: int, j: int, a: int, b: int, z: float) -> bool:
        """Whether it goes on down right behind this spot. rt_shara_51 let itself down 470 units onto the rail
        round the pit of the Anguish Keep, and was in the pit."""
        for m in range(1, _LANDING + 1):
            u, v = i + a * m, j + b * m
            if self._blocked(u, v, z):
                return False
            if not any(h >= z - LEDGE for h in self.floors.get(u * self.n + v, ()) if h <= z + STEP):
                return 0 <= u < self.n and 0 <= v < self.n
        return False

    def spot(self, i: int, j: int, z: float) -> list[float]:
        return [self.x0 + (i + 0.5) * GRAIN, self.y0 + (j + 0.5) * GRAIN, z]

    def clear(self, start: list[float], to: list[float]) -> bool | None:
        """Whether she can walk straight there. None when no floor is known at one of the two ends."""
        begin, ends = self._near(start, 60.0, 80.0, 1), self._near(to, 60.0, 90.0, 1)
        if not begin or not ends:
            return None
        return any(self._line([a, b], 0, 1) for a in begin[:2] for b in ends[:4])

    def reached(self, start: list[float], fall: float = FALL) -> Iterator[list[float]]:
        """Every spot she can get to from there, the nearest first."""
        return (self.spot(*at) for _, at in self._paces(start, {}, fall))

    def way(self, start: list[float], goals: list[tuple[list[float], float]], fall: float = FALL,
            avoid: list[list[float]] | tuple = (), leaps: bool = True, slides: bool = False
            ) -> tuple[int, list[list[float]], float] | None:
        """The cheapest way from her feet to one of `goals`, each with what it still costs from there: which
        one, the points to walk by, and the whole cost. None when none can be reached here. `avoid`: spots
        she was held up at. `slides`: she may be on ground too steep to stand on, with no floor beside it."""
        ends: dict[tuple[int, int, float], tuple[float, int]] = {}
        for g, (p, rest) in enumerate(goals):
            for spot in self._near(p, 60.0, 90.0, 2)[:12]:
                price = rest + math.dist(self.spot(*spot)[:2], p[:2])
                if price < ends.get(spot, (math.inf, 0))[0]:
                    ends[spot] = price, g
        if not ends:
            return None
        back: dict[tuple[int, int, float], tuple[int, int, float] | None] = {}
        best: tuple[float, tuple[int, int, float]] | None = None
        steep = self.beside(start, avoid) if slides and not self._begin(start) else {}
        for spent, at in self._paces(start, back, fall, avoid, leaps,
                                     {spot: far for spot, (far, _) in steep.items()}):
            if best and spent >= best[0]:
                break
            if at in ends and (best is None or spent + ends[at][0] < best[0]):
                best = spent + ends[at][0], at
        if best is None:
            return None
        whole, at = best
        corners = self._corners(trace := _traced(at, back), avoid)
        if trace[0] in steep:
            return ends[at][1], [*steep[trace[0]][1], *(self.spot(*p) for p in corners[1:])], whole
        return ends[at][1], [self.spot(*p) for p in corners[1:] or corners], whole

    def ways(self, start: list[float], goals: list[list[float]], most: float, fall: float = FALL,
             leaps: bool = True) -> dict[int, tuple[float, list[tuple[list[float], bool]]]]:
        """To every one of `goals` that can be reached from there for no more than `most`: the cost, and the
        points to walk by from her feet on, each with whether she jumps or falls to it."""
        ends: dict[tuple[int, int, float], list[int]] = {}
        for g, p in enumerate(goals):
            for spot in self._near(p, 60.0, 90.0, 2)[:4]:
                ends.setdefault(spot, []).append(g)
        back: dict[tuple[int, int, float], tuple[int, int, float] | None] = {}
        found: dict[int, tuple[float, tuple[int, int, float]]] = {}
        for spent, at in self._paces(start, back, fall, leaps=leaps):
            if spent > most or len(found) == len(goals):
                break
            for g in ends.get(at, ()):
                found.setdefault(g, (spent, at))
        out = {}
        for g, (spent, at) in found.items():
            path = self._corners(_traced(at, back))
            hops = [k > 0 and max(abs(p[0] - path[k - 1][0]), abs(p[1] - path[k - 1][1])) <= _LEAP
                    and abs(p[2] - path[k - 1][2]) > STEP and not self._line(path, k - 1, k)
                    for k, p in enumerate(path)]
            out[g] = spent, [(self.spot(*p), hop) for p, hop in zip(path, hops, strict=True)]
        return out

    def _begin(self, start: list[float]) -> list[tuple[int, int, float]]:
        # On ground too steep to stand on she slides: from the floor beside it.
        return (self._near(start, 60.0, 80.0, 2) or self._near(start, 60.0, 120.0, 6))[:9]

    def beside(self, start: list[float], avoid: list[list[float]] | tuple = ()
               ) -> dict[tuple[int, int, float], tuple[float, list[list[float]]]]:
        """The floors round the steep ground she is on, each with how far it is and the points to walk by.
        Steep ground bears her level and down, never up. On the mountain of Boethia's Shrine a third of the
        looks made from such ground showed no way, and from the floor beside it there was one."""
        if (at := self.column(start[0], start[1])) is None:
            return {}
        under = self.gap(start[0], start[1], start[2] + STEP)[0]
        here = (*at, under if start[2] - under <= BODY else start[2])
        shut = self._shut(avoid)
        cost, back = {here: 0.0}, {here: None}
        heap, done, out = [(0.0, here)], set(), {}
        while heap:
            spent, spot = heapq.heappop(heap)
            if spot in done:
                continue
            done.add(spot)
            i, j, z = spot
            if floor := [h for h in self.floors.get(i * self.n + j, ()) if abs(h - z) <= GRAIN]:
                end = i, j, floor[0]
                out[end] = spent, [self.spot(*p) for p in (*_traced(spot, back)[4:-1:4], end)]
                continue
            for a, b in _ROUND:
                u, v, far = i + a, j + b, GRAIN * math.hypot(a, b)
                if not (0 <= u < self.n and 0 <= v < self.n) or max(
                        abs(u - at[0]), abs(v - at[1])) * GRAIN > _SLIDES:
                    continue
                faces = self._all[self._first[c := u * self.n + v]:self._first[c + 1]]
                level = max((h for h in faces if -_CLIFF * far <= h - z <= 0.0), default=None)
                if level is None or self._blocked(u, v, level):
                    continue
                to, price = (u, v, level), spent + math.hypot(far, level - z) + (
                    _HELD_PRICE if shut and _is_shut(shut, u, v, level) else 0.0)
                if price < cost.get(to, math.inf):
                    cost[to], back[to] = price, spot
                    heapq.heappush(heap, (price, to))
        return out

    def _paces(self, start: list[float], back: dict[Any, Any], fall: float = FALL,
               avoid: list[list[float]] | tuple = (), leaps: bool = True,
               begin: dict[tuple[int, int, float], float] | None = None) -> Iterator[
                   tuple[float, tuple[int, int, float]]]:
        """Every spot she can get to, the nearest first, each with what it costs. `back` is filled with the
        spot she comes from. `begin`: where she starts, when it is not at her feet."""
        begin = begin or {spot: math.dist(self.spot(*spot), start[:3]) for spot in self._begin(start)}
        if not begin:
            return
        shut = self._shut(avoid)

        def held(u: int, v: int, h: float) -> float:
            return _HELD_PRICE if shut and _is_shut(shut, u, v, h) else 0.0

        net = self._net
        dear = {k for u, v in shut for k in net.at.get(u * self.n + v, ()) if _is_shut(shut, u, v, net.z[k])}
        spots, even, walks = net.spots, net.even, net.walks
        cost = [math.inf] * len(spots)
        came: list[int] = [-1] * len(spots)
        done = bytearray(len(spots))
        heap: list[tuple[float, int]] = []
        for spot, far in begin.items():
            k = net.of[spot]
            cost[k] = far
            heapq.heappush(heap, (cost[k], k))
        while heap:
            spent, at = heapq.heappop(heap)
            if done[at]:
                continue
            done[at] = 1
            back[spots[at]] = spots[came[at]] if came[at] >= 0 else None
            yield spent, spots[at]
            if not even[at]:  # on even ground there is nothing to jump onto or to walk off
                i, j, z = spots[at]
                for u, v, h, far in [*(self._leaps(i, j, z) if leaps else ()), *self._drops(i, j, z, fall)]:
                    to = net.of[u, v, h]
                    price = spent + GRAIN * far + abs(h - z) + (_JUMP_PRICE if h > z else _FALL_PRICE) + held(
                        u, v, h)
                    if price < cost[to]:
                        cost[to], came[to] = price, at
                        heapq.heappush(heap, (price, to))
            for to, price in walks(at):
                price += spent + (_HELD_PRICE if to in dear else 0.0)
                if price < cost[to]:
                    cost[to], came[to] = price, at
                    heapq.heappush(heap, (price, to))

    @cached_property
    def _net(self) -> _Net:
        return _Net(self)

    def _shut(self, avoid: list[list[float]] | tuple) -> dict[tuple[int, int], list[float]]:
        """The columns round the spots she was held up at, each with their heights."""
        shut: dict[tuple[int, int], list[float]] = {}
        for p in avoid:
            if c := self.column(p[0], p[1]):
                for a, b in ((0, 0), *_ROUND):
                    shut.setdefault((c[0] + a, c[1] + b), []).append(p[2])
        return shut

    def _corners(self, path: list[tuple[int, int, float]], avoid: list[list[float]] | tuple = ()
                 ) -> list[tuple[int, int, float]]:
        """The corners of a way, from its start on: between two of them she can go straight. Where the way
        goes round a spot she was held up at, the straight line does not lead over it."""
        shut, own = self._shut(avoid), {p[:2] for p in path}
        shut = {at: heights for at, heights in shut.items() if at not in own}
        out, k = [path[0]], 0
        while k < len(path) - 1:
            far = k + 1
            for m in range(min(len(path) - 1, k + 24), k + 1, -1):
                if self._line(path, k, m, shut):
                    far = m
                    break
            out.append(path[far])
            k = far
        return out

    def along(self, start: list[float], to: list[float]) -> list[list[float]]:
        """The spots of the straight line from one point to another, each on the floor it leads over."""
        z = min(self.heights(*start[:2]), key=lambda h: abs(h - start[2]), default=start[2])
        n, out = max(1, math.ceil(math.dist(start[:2], to[:2]) / GRAIN)), []
        for s in range(n + 1):
            x, y = (start[k] + (to[k] - start[k]) * s / n for k in (0, 1))
            nearest = min(self.heights(x, y), key=lambda h: abs(h - z), default=z)
            z = nearest if abs(nearest - z) <= STEP else z
            out.append([x, y, float(z)])
        return out

    def _line(self, path: list[tuple[int, int, float]], k: int, m: int,
              shut: dict[tuple[int, int], list[float]] | None = None) -> bool:
        """Whether the straight line between two points of a way stays on floors as even as the way itself."""
        (i, j, z), (u, v, _) = path[k], path[m]
        n = 2 * max(abs(u - i), abs(v - j))
        for s in range(1, n + 1):
            a, b = round(i + (u - i) * s / n), round(j + (v - j) * s / n)
            nearest = min(self.floors.get(a * self.n + b, ()), key=lambda h: abs(h - z), default=None)
            if nearest is None or abs(nearest - z) > STEP or not self.free(a, b, nearest) or (
                    shut and _is_shut(shut, a, b, nearest)):
                return False
            z = nearest
        return abs(z - path[m][2]) < 1.0


def _is_shut(shut: dict[tuple[int, int], list[float]], i: int, j: int, z: float) -> bool:
    return any(abs(h - z) < BODY / 2 for h in shut.get((i, j), ()))


def _traced(at: tuple[int, int, float], back: dict[Any, Any]) -> list[tuple[int, int, float]]:
    """The way she came to this spot."""
    path = []
    step: tuple[int, int, float] | None = at
    while step is not None:
        path.append(step)
        step = back[step]
    return path[::-1]


_APART = 1e6  # more than any height, so that columns stay in order
_ROUND = tuple((a, b) for a in (-1, 0, 1) for b in (-1, 0, 1) if a or b)


def middles(pos: Sequence[float], reach: float) -> tuple[np.ndarray, np.ndarray]:
    """Where the columns of `surfaces` round there have their middle, to the east and to the north."""
    n = 2 * math.ceil(reach / GRAIN)
    x, y = (pos[k] - GRAIN * n / 2 + GRAIN * (np.arange(n) + 0.5) for k in (0, 1))
    return x, y


def surfaces(placed: Placed, ground: Ground | None, space: int | None, cell: int, pos: list[float],
             reach: float = 1200.0, dry_above: float = -math.inf, swim: float | np.ndarray | None = None,
             deadly: Iterable[Zone] = (), deep: float = 1500.0, rest: bool = False,
             high: float = 1500.0) -> Surfaces:
    """`deep`, `high`: how far below and above her it looks for floors. `rest`: see `around`."""
    faces = around(placed, space, cell, pos[0], pos[1], reach, pos[2] - deep, pos[2] + high, rest)
    n = 2 * math.ceil(reach / GRAIN)
    land = _land(ground, space, pos[0] - GRAIN * n / 2, pos[1] - GRAIN * n / 2, n) if (
        ground is not None and space is not None) else None
    return Surfaces(faces, pos[0], pos[1], reach, land, dry_above, swim, deadly)
