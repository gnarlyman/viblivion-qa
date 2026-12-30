"""How far one walks between two places of the open air, by its paths.

The straight line tells little: the door of a cave on the far side of a lake is near only for a bird. So
the walks between all doors of each land are measured along its paths once for each set of game files, and
kept.
From any other spot the paths are followed to the doors around it, and the measured walks lead on.
"""

from __future__ import annotations

import heapq
import math
import uuid
from collections import OrderedDict
from collections.abc import Callable
from concurrent.futures import ProcessPoolExecutor
from functools import cached_property
from pathlib import Path
from typing import Any

import numpy as np

VERSION = 2
WORKERS = 8
AROUND = 12000.0  # units of path that are followed from a spot that is no door, where the rest is measured
ENDS = 8  # and on, until so many doors are found: in the hills there may be none for much longer
ANCHOR = 1200.0  # so far from a path a place still belongs to it
RISE = 2.0  # what a unit of height to the nearest path counts
OFF = 2.0  # what a unit straight ahead counts where no path leads
KEPT = 48

Point = tuple[float, ...]
Table = tuple[np.ndarray, np.ndarray]  # the doors and map stops of a land, and the walks between them


def anchor(grid: Any, p: Any) -> tuple[int, float] | None:
    """The point of the paths that belongs to this place, and how far it is."""
    near = min(((math.hypot(d, RISE * (grid.pts[i][2] - p[2])), i) for d, i in grid.near(p[0], p[1], ANCHOR)),
               default=None)
    return None if near is None else (near[1], math.dist(grid.pts[near[1]], p[:3]))


def follow(pts: Any, adj: Any, start: int, most: float = math.inf, ends: Any = frozenset(),
           shut: Any = frozenset()) -> dict[int, float]:
    """The walks from a point of the paths to all others that are at most so far, and on from there until
    enough of the `ends` are found. `shut`: points that are left out."""
    far, todo, done, left = {start: 0.0}, [(0.0, start)], {}, ENDS if ends else 0
    while todo:
        d, i = heapq.heappop(todo)
        if i in done:
            continue
        if d > most and left <= 0:
            break
        done[i] = d
        left -= i in ends
        p = pts[i]
        for j in adj[i]:
            to = d + math.dist(p, pts[j])
            if to < far.get(j, math.inf) and j not in shut:
                far[j] = to
                heapq.heappush(todo, (to, j))
    return done


def back(pts: Any, adj: Any, far: dict[int, float], end: int) -> list[int]:
    """The points of the walk to `end` that `follow` has measured, the start first."""
    path = [end]
    while far[path[-1]] > 0:
        i = path[-1]
        path.append(min((j for j in far if far[j] < far[i] and i in adj[j]),
                        key=lambda j: far[j] + math.dist(pts[j], pts[i])))
    return path[::-1]


class Walks:
    """The walks in one land. `table` holds those between its doors and the `stops` of the map."""

    def __init__(self, grid: Any, doors: dict[int, Point], table: Table | None = None,
                 stops: dict[int, Point] | None = None) -> None:
        doors = {**(stops or {}), **doors}
        self.grid, self.refs = grid, sorted(doors)
        self._stops = np.array([ref in (stops or {}) for ref in self.refs], dtype=bool)
        self.index = {ref: n for n, ref in enumerate(self.refs)}
        self.at = np.array([doors[ref][:3] for ref in self.refs], dtype=float).reshape(-1, 3)
        self.anchors = [anchor(grid, doors[ref]) if grid is not None else None for ref in self.refs]
        self._ends = frozenset(a[0] for a in self.anchors if a)
        known = table is not None and [int(ref) for ref in table[0]] == self.refs
        self.table = table[1].astype(float) if known else np.full((len(self.refs),) * 2, np.inf)
        self.known = known
        self._rows: dict[int, np.ndarray] = {}
        self._spots: OrderedDict[Any, tuple[dict[int, float], np.ndarray]] = OrderedDict()

    def _straight(self, p: Any) -> np.ndarray:
        return np.sqrt(((self.at - np.asarray(p[:3], dtype=float)) ** 2).sum(axis=1))

    def _whole(self, p: Any, walks: np.ndarray) -> np.ndarray:
        """Where no path leads she has to find her own way."""
        straight = self._straight(p)
        return np.maximum(np.where(np.isfinite(walks), walks, straight * self.off), straight)

    @property
    def off(self) -> float:
        return OFF if self.grid is not None and self.grid.pts else 1.0

    def from_door(self, ref: int) -> np.ndarray:
        """The walks from this door to every door of the land, in the order of `refs`."""
        if (row := self._rows.get(ref)) is None:
            n = self.index[ref]
            row = self._rows[ref] = self._whole(self.at[n], self.table[n]) if self.known else (
                self.from_spot(self.at[n]))
        return row

    def _spot(self, p: Any) -> tuple[tuple[int, float] | None, dict[int, float], np.ndarray]:
        """The paths around this place, and the walks along them to the doors."""
        at = anchor(self.grid, p) if self.grid is not None else None
        if at is None:
            return None, {}, np.full(len(self.refs), np.inf)
        node, off = at
        kept = self._spots.pop(node, None)
        if kept is None:
            most = AROUND if self.known else math.inf
            around = follow(self.grid.pts, self.grid.adj, node, most, self._ends)
            walks = np.array([around.get(a[0], np.inf) + a[1] if a else np.inf for a in self.anchors])
            if self.known and (near := np.flatnonzero(np.isfinite(walks))).size:
                walks = np.minimum(walks, (walks[near, None] + self.table[near]).min(axis=0))
            kept = around, walks
        self._spots[node] = kept
        if len(self._spots) > KEPT:
            self._spots.popitem(last=False)
        return at, kept[0], kept[1] + off

    @cached_property
    def from_map(self) -> np.ndarray:
        """The walk to each door from the nearest place that the map can take her to."""
        if not self._stops.any():
            return np.full(len(self.refs), np.inf)
        stops = (ref for ref, stop in zip(self.refs, self._stops, strict=True) if stop)
        return np.array([self.from_door(ref) for ref in stops]).min(axis=0)

    def from_map_to(self, p: Any) -> float:
        return float(self.from_spot(p)[self._stops].min()) if self._stops.any() else math.inf

    def from_spot(self, p: Any) -> np.ndarray:
        return self._whole(p, self._spot(p)[2])

    def between(self, a: Any, b: Any) -> float:
        """The walk from one spot to another."""
        straight = math.dist(a[:3], b[:3])
        here, around, mine = self._spot(a)
        there, beyond, its = self._spot(b)
        if here is None or there is None or here[0] == there[0]:
            return straight * (1.0 if here and there else self.off)
        walk = around.get(there[0], math.inf) + here[1] + there[1]
        if math.isinf(walk):  # by a door in between, or where the two pieces of the paths meet
            walk = min((around[i] + beyond[i] for i in around.keys() & beyond.keys()), default=math.inf)
            walk += here[1] + there[1]
            if self.refs:
                walk = min(walk, float((mine + its).min()))
        return max(straight, walk if math.isfinite(walk) else straight * self.off)


_KNOWN: dict[str, Any] = {}  # of one worker


def _begin(grids: dict[int, tuple[Any, Any]]) -> None:
    _KNOWN.update(grids)


def _row(job: tuple[int, int, list[int]]) -> list[float]:
    space, start, ends = job
    pts, adj = _KNOWN[space]
    far = follow(pts, adj, start)
    return [far.get(end, math.inf) for end in ends]


def _bake(lands: dict[int, Walks]) -> dict[int, Table]:
    jobs, whose = [], []
    for space, land in lands.items():
        ends = [a[0] if a else -1 for a in land.anchors]
        for n, a in enumerate(land.anchors):
            if a:
                jobs.append((space, a[0], ends))
                whose.append((space, n))
    tables = {space: np.full((len(land.refs),) * 2, np.inf) for space, land in lands.items()}
    grids = {space: (land.grid.pts, land.grid.adj) for space, land in lands.items()}
    with ProcessPoolExecutor(WORKERS, initializer=_begin, initargs=(grids,)) as pool:
        for (space, n), row in zip(whose, pool.map(_row, jobs, chunksize=4), strict=True):
            anchors = lands[space].anchors
            tables[space][n] = [far + anchors[n][1] + (a[1] if a else 0.0)
                                for far, a in zip(row, anchors, strict=True)]
    for table in tables.values():
        np.fill_diagonal(table, 0.0)
    return {space: (np.array(lands[space].refs), table) for space, table in tables.items()}


def load(lands: Callable[[], dict[int, Walks]], files: str, cache_dir: Path, *versions: int
         ) -> dict[int, Table]:
    """The measured tables of these lands. `files` is the signature of all game files whose doors they have:
    a table with other doors is of no use, and each walk would be measured anew while the game waits.
    `versions` are those of what the doors and paths were made with."""
    made = "_".join(map(str, (VERSION, *versions)))
    cache = Path(cache_dir) / f"walks_{files}_v{made}.npz"
    if not cache.is_file():
        found = _bake(lands())
        cache.parent.mkdir(parents=True, exist_ok=True)
        new = cache.with_name(f"{cache.stem}.{uuid.uuid4().hex}.npz")  # another session may be reading
        np.savez_compressed(new, **{f"{kind}{space:X}": part.astype(np.float32 if n else np.int64)
                                    for space, table in found.items()
                                    for n, (kind, part) in enumerate(zip(("r", "t"), table, strict=True))})
        new.replace(cache)
    with np.load(cache) as data:
        return {int(name[1:], 16): (data[name], data["t" + name[1:]]) for name in data.files
                if name[0] == "r"}
