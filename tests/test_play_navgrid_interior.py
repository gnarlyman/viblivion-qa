"""Interior pathgrids for `go_to` (vibqa.play.navgrid interiors, skills.nav_for / go_to routing).

Each claim has a control: the same scene without the interior graph (or without the floor filter) shows
the failure the change removes.
"""

from __future__ import annotations

import math
import os
import struct
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest

from vibqa.play import navgrid, skills
from vibqa.play import protocol as P
from vibqa.play.nav import near
from vibqa.play.nav.walker import LADDER_RESET, Walker

INN = 0x00031349
CELL_HEX = "0x00031349"
NPC = "000BB9CC"

# ---- a synthetic master file ----


def _sub(typ: bytes, data: bytes) -> bytes:
    return typ + struct.pack("<H", len(data)) + data


def _rec(typ: bytes, fid: int, data: bytes) -> bytes:
    return struct.pack("<4sIII4x", typ, len(data), 0, fid) + data


def _grup(label: bytes | int, gtype: int, body: bytes) -> bytes:
    lab = label if isinstance(label, bytes) else struct.pack("<I", label)
    return struct.pack("<4sI4sI4x", b"GRUP", 20 + len(body), lab, gtype) + body


def _pgrd(fid: int, pts: list[tuple[float, float, float]], adj: list[list[int]]) -> bytes:
    pgrp = b"".join(struct.pack("<fffB3x", *p, len(a)) for p, a in zip(pts, adj, strict=True))
    pgrr = b"".join(struct.pack("<h", j) for a in adj for j in a)
    return _rec(
        b"PGRD", fid, _sub(b"DATA", struct.pack("<H", len(pts))) + _sub(b"PGRP", pgrp) + _sub(b"PGRR", pgrr)
    )


def _interior(cell: int, pts: list[tuple[float, float, float]], adj: list[list[int]]) -> bytes:
    kids = _grup(cell, 6, _grup(cell, 9, _pgrd(cell + 1, pts, adj)))
    return _rec(b"CELL", cell, b"") + kids


def _esm(tmp: Path) -> Path:
    ext_cell = 0x0000ABCD
    ext = _grup(
        b"WRLD",
        0,
        _rec(b"WRLD", navgrid.TAMRIEL, b"")
        + _grup(
            navgrid.TAMRIEL,
            1,
            _grup(
                0,
                4,
                _grup(
                    0,
                    5,
                    _rec(b"CELL", ext_cell, b"")
                    + _grup(
                        ext_cell,
                        6,
                        _grup(ext_cell, 9, _pgrd(0xABCE, [(0.0, 0.0, 0.0), (500.0, 0.0, 0.0)], [[1], [0]])),
                    ),
                ),
            ),
        ),
    )
    inn = _interior(INN, [(10.0, 10.0, 900.0), (10.0, 300.0, 900.0), (200.0, 300.0, 900.0)], [[1], [2], []])
    other = _interior(0x00099999, [(10.0, 10.0, 0.0), (40.0, 10.0, 0.0)], [[1], [0]])
    cells = _grup(b"CELL", 0, _grup(0, 2, _grup(0, 3, inn + other)))
    p = tmp / "Synthetic.esm"
    p.write_bytes(_rec(b"TES4", 0, b"") + ext + cells)
    return p


def test_build_parses_interior_pathgrids_per_cell(tmp_path: Path) -> None:
    g = navgrid.build((_esm(tmp_path),))
    # The worldspace graph holds only the exterior PGRD.
    assert g.pts == [(0.0, 0.0, 0.0), (500.0, 0.0, 0.0)]
    inn = g.for_cell(INN)
    assert inn is not None and len(inn.pts) == 3 and inn.z_tol == navgrid.START_Z_TOL
    assert [sorted(a) for a in inn.adj] == [[1], [0, 2], [1]]  # PGRR made two-way, local indexes
    other = g.for_cell(0x00099999)
    assert other is not None and len(other.pts) == 2
    assert g.for_cell(0x00012345) is None and g.for_cell(None) is None
    # Control: the exterior graph does not know the interior nodes (an interior in Tamriel's graph would
    # put node (10, 10) of two different houses into one graph).
    assert not any(p[2] == 900.0 for p in g.pts)


def test_cache_round_trip_keeps_interiors(tmp_path: Path) -> None:
    esm = _esm(tmp_path)
    first = navgrid.load(esm, tmp_path / "cache")
    files = list((tmp_path / "cache").glob("navgrid_*.json"))
    assert len(files) == 1 and files[0].name.endswith(f"_v{navgrid.NAV_VERSION}.json")
    assert navgrid.NAV_VERSION >= 2
    again = navgrid.load(esm, tmp_path / "cache")  # from the cache
    inn = again.for_cell(INN)
    assert inn is not None and inn.pts == first.for_cell(INN).pts and inn.adj == first.for_cell(INN).adj
    assert inn.z_tol == navgrid.START_Z_TOL and again.z_tol is None


def test_overlapping_worldspaces_join_only_their_own_cells(tmp_path: Path) -> None:
    esm = _esm(tmp_path)
    # Identical coordinates in Tamriel and a separate exterior. The second exterior
    # record must resolve its PGRI link inside that world, including on cache hits.
    one = _pgrd(43, [(0.0, 0.0, 0.0)], [[]])[20:]
    one += _sub(b"PGRI", struct.pack("<H2xfff", 0, 500.0, 0.0, 0.0))
    two = _pgrd(45, [(500.0, 2.0, 0.0)], [[]])
    kids = _grup(42, 6, _grup(42, 9, _rec(b"PGRD", 43, one))) + _grup(44, 6, _grup(44, 9, two))
    esm.write_bytes(esm.read_bytes() + _grup(b"WRLD", 0, _grup(99, 1, _grup(0, 4, kids))))
    for _ in range(2):
        root = navgrid.load(esm, tmp_path / "cache")
        session = SimpleNamespace(
            nav=root, world=SimpleNamespace(worldspace={"a": "00000063", "b": "3C"}.get)
        )
        second = skills.nav_for(session, {"cell_id": "a", "cflags": 0})
        assert second is not root and second.pts[1][1] == 2.0
        assert second.adj == [[1], [0]] and len(second.pts) == 2
        assert skills.nav_for(session, {"cell_id": "b", "cflags": 0}) is root
        assert len(root.pts) == 2 and root.pts[1][1] == 0.0
        assert skills.nav_for(session, {"cell_id": "missing", "cflags": 0}) is None
        assert root.for_world(100) is None
    other_root = navgrid.build((esm,), world=99)
    assert other_root.for_world(99) is other_root
    assert other_root.for_world(navgrid.TAMRIEL).pts == root.pts


# ---- floors ----


def _two_floor_grid(z_tol: float | None) -> navgrid.NavGrid:
    """A main floor (z 914) from the door round to the goal; upstairs (z 1100) a gallery whose node 4 is
    straight above the goal, reached by a stair from node 0."""
    pts = [
        (0.0, 0.0, 914.0),  # 0 by the door
        (0.0, 600.0, 914.0),  # 1
        (400.0, 600.0, 914.0),  # 2 next to the goal
        (0.0, 100.0, 1100.0),  # 3 top of the stair
        (380.0, 420.0, 1100.0),  # 4 gallery, above the goal
    ]
    adj = [[1, 3], [0, 2], [1], [0, 4], [3]]
    return navgrid.NavGrid(pts=pts, adj=adj, z_tol=z_tol)


def test_nearby_interior_anchors_keep_both_ends_on_the_connected_corridor() -> None:
    # Facing across a partition, reaching the other side requires walking away
    # first. Either a long start link or a cheap final leg can skip the corridor.
    pts = [(0, 0, 0), (0, 850, 0), (225, 850, 0), (225, 0, 0)]
    grid = navgrid.NavGrid(pts=pts, adj=[[1], [0, 2], [1, 3], [2]], z_tol=navgrid.START_Z_TOL)
    start, goal = [0, 5, 0], [225, 5, 0]
    expected = [list(p) for p in pts] + [goal]
    assert grid.route(start, goal, off_factor=near.OFF_GRID_LAND) == expected
    assert grid.route(goal, start, off_factor=near.OFF_GRID_LAND) == expected[-2::-1] + [start]
    assert grid.route(start, goal) != expected  # open water
    for options in ({"avoid": [[0, 850, 0]]}, {"max_expand": 1}):
        fallback = grid.route(start, goal, off_factor=near.OFF_GRID_LAND, **options)
        assert fallback[-1] == goal and [0, 850, 0] not in fallback


def test_interior_route_stays_on_the_goals_floor() -> None:
    start, goal = [0.0, -20.0, 914.0], [400.0, 420.0, 915.0]
    route = _two_floor_grid(navgrid.START_Z_TOL).route(start, goal, off_factor=6.0)
    assert [p[2] for p in route[:-1]] == [914.0, 914.0, 914.0]
    assert route[-2] == [400.0, 600.0, 914.0]
    # Control: without the floor filter the walk climbs the stair and leaves the gallery for the goal 185
    # units below it.
    naive = _two_floor_grid(None).route(start, goal, off_factor=6.0)
    assert [380.0, 420.0, 1100.0] in naive


def _sigillum(hangs: float = 113.0) -> tuple[navgrid.NavGrid, list[float]]:
    """A ramp up to a landing, the platform behind it, and the stone over the pit in the middle."""
    pts = [(-900.0, 0.0, -800.0), (-900.0, -700.0, 236.0), (-300.0, -540.0, 226.0), (0.0, -380.0, 226.0),
           (0.0, 0.0, -720.0), (-200.0, -200.0, -720.0), (-450.0, -350.0, -790.0)]
    adj = [[1, 6], [0, 2], [1, 3], [2], [5], [4, 6], [5, 0]]
    return navgrid.NavGrid(pts=pts, adj=adj, z_tol=navgrid.START_Z_TOL), [0.0, 30.0, 226.0 + hangs]


def test_the_way_to_a_sigil_stone_ends_on_the_walkway_beside_it():
    # rt_shara_08: the walkway is 113 below the stone, the landing 103. She left the way there and fell.
    grid, stone = _sigillum()
    assert grid.route([-900.0, 0.0, -800.0], stone, off_factor=6.0)[-2] == [0.0, -380.0, 226.0]
    grid, high = _sigillum(navgrid.ARM_UP + 10)
    assert [0.0, -380.0, 226.0] not in grid.route([-900.0, 0.0, -800.0], high, off_factor=6.0)


def test_what_hangs_over_a_platform_is_taken_from_the_platform():
    """The orb of Ceysel hangs 134 above its platform. Urzara had no way to it, and walked at the wall."""
    pts = [(-600.0, 0.0, -12.0), (0.0, -900.0, 6.0), (0.0, -400.0, 336.0), (0.0, -216.0, 344.0),
           (100.0, 0.0, 200.0), (150.0, -100.0, -12.0)]
    grid = navgrid.NavGrid(pts=pts, adj=[[1, 5], [0, 2], [1, 3], [2], [5], [0, 4]], z_tol=navgrid.START_Z_TOL)
    for hangs in (134.0, navgrid.ARM_UP - 10):  # not from the step beside it, which is lower and nearer
        orb = [0.0, 0.0, 344.0 + hangs]
        for start in ([-600.0, 0.0, -12.0], [150.0, -100.0, -12.0]):
            way = grid.route(start, orb, off_factor=6.0)
            assert way[-3:-1] == [[0.0, -400.0, 336.0], [0.0, -216.0, 344.0]]


def test_a_long_straight_walk_over_a_pit_is_refused():
    grid, stone = _sigillum()
    assert grid.over_pit([-900.0, -700.0, 236.0], stone)
    assert not grid.over_pit([0.0, -380.0, 226.0], stone)  # a short one, along the walkway
    assert not grid.over_pit([-900.0, 0.0, -800.0], [0.0, 0.0, -720.0])  # on the floor of the pit itself
    out = navgrid.NavGrid(pts=grid.pts, adj=grid.adj)
    assert not out.over_pit([-900.0, -700.0, 236.0], stone)  # outdoors the land itself is known


def test_interior_route_never_straight_to_another_floor() -> None:
    # Upstairs, the goal 20 units away in xy but on the floor below: the way is the stair, not a step off
    # the gallery.
    g = _two_floor_grid(navgrid.START_Z_TOL)
    start, goal = [385.0, 430.0, 1100.0], [400.0, 420.0, 915.0]
    route = g.route(start, goal, off_factor=6.0)
    assert [0.0, 100.0, 1100.0] in route and [0.0, 0.0, 914.0] in route
    # Control: an exterior-style graph (no floors) goes straight.
    assert _two_floor_grid(None).route(start, goal, off_factor=6.0) == [goal]


# ---- go_to round a bar ----

BAR = (-60.0, 60.0, 190.0, 230.0)  # x0, x1, y0, y1: a counter between the door and the innkeeper


def _blocked(a: list[float], b: list[float]) -> bool:
    x0, x1, y0, y1 = BAR
    for k in range(11):
        t = k / 10.0
        x, y = a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t
        if x0 - 10 <= x <= x1 + 10 and y0 - 10 <= y <= y1 + 10:
            return True
    return False


class _Room:
    """A player who turns by the mouse counts of a turn file and walks 30 units a step while forward is
    held, unless the step would enter the bar. The crosshair finds the innkeeper once aimed at."""

    def __init__(self, nav: Any, *, interior: bool = True) -> None:
        self.cur: dict[str, Any] = {
            "pos": [0.0, 0.0, 914.0],
            "rot": [0.0, 0.0, 0.0],
            "cell_id": CELL_HEX,
            "cflags": 1 if interior else 0,
            "mode": 1,
            "nearby": [{"ref": "0x" + NPC, "ft": 35, "pos": [0.0, 420.0, 915.0]}],
            "markers": [],
        }
        self.seq = 1
        self.nav = nav
        self.sent: list[str] = []
        self.path: list[list[float]] = [list(self.cur["pos"])]

    def step(self, tf: P.TurnFile, kind: str) -> dict[str, Any]:
        self.sent.append(kind)
        self.seq += 1
        obs = {**self.cur, "frames_run": tf.frames}
        dx = sum(int(ln.split()[2]) for ln in tf.lines if ln.split()[1] == "mouse_move")
        yaw = float(obs["rot"][1]) + dx / P.COUNTS_PER_RAD
        obs["rot"] = [0.0, yaw, 0.0]
        fwd = f"key_down 0x{P.KEY_DIK['forward']:02X}"
        if kind == "walk" and any(fwd in ln for ln in tf.lines):
            p = obs["pos"]
            q = [p[0] + 30.0 * math.sin(yaw), p[1] + 30.0 * math.cos(yaw), p[2]]
            if not _blocked(p, q):
                obs["pos"] = q
                self.path.append(q)
        if kind in ("aim", "sweep"):
            obs["target"] = {"ref": "0x" + NPC}
        self.cur = obs
        return obs


@pytest.mark.parametrize("route", ["go_to", "travel"])
@pytest.mark.parametrize("hazard", ["hp_drop", "entered_liquid", None])
def test_clean_walk_yields_after_hazardous_step(route: str, hazard: str | None) -> None:
    class Walk(_Room):
        new_game = True

        def step(self, tf: P.TurnFile, kind: str) -> dict[str, Any]:
            obs = super().step(tf, kind)
            obs["world_frame"] += tf.frames
            if hazard == "hp_drop":
                obs["hp"] -= 6
            elif hazard == "entered_liquid":
                obs["pos"][2] -= 60
                obs["body"] = {"in_water": 1, "swimming": 1}
            return obs

    room = Walk(None, interior=False)
    room.cur.update(hp=100, body={"in_water": 0, "swimming": 0}, world_frame=10)
    out = skills.go_to(room, NPC) if route == "go_to" else skills.travel(room, [0, 420, 914])
    if hazard:
        assert out["outcome"] == hazard and len(room.sent) == 1
    else:
        assert len(room.sent) > 1 and out["outcome"] not in ("hp_drop", "entered_liquid")


def _bar_grid() -> navgrid.NavGrid:
    pts = [(0.0, 40.0, 914.0), (-170.0, 100.0, 914.0), (-170.0, 330.0, 914.0), (-70.0, 390.0, 914.0)]
    inner = navgrid.NavGrid(pts=pts, adj=[[1], [0, 2], [1, 3], [2]], z_tol=navgrid.START_Z_TOL)
    # The worldspace graph: a line of nodes that a wrong (exterior) route would follow.
    ext = navgrid.NavGrid(pts=[(150.0, 0.0, 0.0), (150.0, 420.0, 0.0)], adj=[[1], [0]])
    ext.interiors[INN] = inner
    return ext


@pytest.mark.parametrize("blocked", [False, True])
def test_follow_moving_actor_measures_own_progress_before_strafing(blocked):
    # A faster companion runs ahead along a corridor, then stops. The route
    # length grows even though every forward step is taking us closer to the bend.
    class Chase(_Room):
        new_game = True

        def step(self, tf, kind):
            prev = self.cur["pos"]
            obs = super().step(tf, kind)
            if blocked:
                obs["pos"] = prev
            if self.seq <= 9:
                obs["nearby"][0]["pos"][1] += 54
            return obs

    room = Chase(_bar_grid())
    room.cur["pos"] = [-170, 100, 914]
    room.cur["nearby"][0]["pos"] = [-170, 420, 914]
    result = skills.go_to(room, NPC)
    if blocked:
        assert result["outcome"] == "stuck"
        assert "unstuck1" in room.sent
    else:
        assert result["outcome"] == "arrived"
        assert not any(kind.startswith("unstuck") for kind in room.sent)


@pytest.mark.parametrize("route", ["go_to", "travel"])
def test_a_walk_stuck_after_meeting_a_locked_door_says_locked_door(route):
    """AI-288: Haiku v17bl walked to inn beds behind locked room doors twelve times, each 'stuck'."""
    class Locked(_Room):
        def step(self, tf, kind):
            obs = super().step(tf, kind)
            if self.seq == 3:  # the lock prompt crosses the crosshair once, early in the walk
                obs["target"], obs["hud"] = {"ref": "0x0002EEE0", "form_type": 24}, ["Hard"]
            else:
                obs["target"], obs["hud"] = None, []
            return obs

    room = Locked(None)
    room.new_game = True
    goal = room.cur["nearby"][0]["pos"]
    res = skills.go_to(room, NPC) if route == "go_to" else skills.travel(room, goal)
    assert res["outcome"] == "locked_door", res
    assert res["blocked_by"] == "0002EEE0" and "rent it" in res["hint"]


def test_arriving_at_a_door_under_the_crosshair_says_to_activate_it(monkeypatch):
    """AI-289: Haiku v17bm took 'arrived' at the Chorrol gate for stopping short and never activated."""
    room = _Room(_bar_grid())
    room.new_game = True
    room.cur["nearby"][0]["ft"] = 24  # the target is a door
    out = skills.go_to(room, NPC)
    assert out["outcome"] == "arrived", out
    assert "activate it now" in out["next"]
    room = _Room(_bar_grid())
    room.new_game = True
    room.cur["nearby"][0]["ft"] = 24
    monkeypatch.setattr(skills, "locked_target", lambda obs: NPC)
    assert "it is locked" in skills.go_to(room, NPC)["next"]
    person = _Room(_bar_grid())
    person.new_game = True
    assert "next" not in skills.go_to(person, NPC)


def test_go_to_walks_round_the_bar_on_the_interior_graph() -> None:
    room = _Room(_bar_grid())
    out = skills.go_to(room, NPC)
    assert out["outcome"] == "arrived", out
    assert out["unstuck"] == 0 and out["replans"] >= 1
    assert min(p[0] for p in room.path) < -100  # went round the west end of the bar
    # Control: the same room without a pathgrid walks straight into the bar and ends stuck.
    blind = _Room(None)
    res = skills.go_to(blind, NPC)
    assert res["outcome"] == "stuck" and max(p[1] for p in blind.path) < BAR[2]


def test_go_to_outdoors_near_or_swimming_stays_a_straight_walk() -> None:
    # A ref within OUTDOOR_ROUTE_MIN (the innkeeper at 420), or any ref while swimming: no routing.
    calls: list[Any] = []

    class Nav:
        def route(self, *a: Any, **k: Any) -> list[list[float]]:
            calls.append(a)
            return [list(a[1])]

    skills.go_to(_Room(Nav(), interior=False), NPC)
    far = _Room(Nav(), interior=False)
    far.cur["nearby"] = [{"ref": "0x" + NPC, "ft": 35, "pos": [0.0, 900.0, 915.0]}]
    far.cur["body"] = {"swimming": 1}
    skills.go_to(far, NPC)
    assert calls == []


@pytest.mark.parametrize("known", [True, False])
def test_a_short_walk_outdoors_that_meets_a_wall_takes_the_street_round_it(known: bool) -> None:
    # shara_after_009: 330 from Luther Broad's door, at the wall beside it until the ladder ran out, twice.
    grid = _bar_grid().interiors[INN] if known else None
    room = _Room(grid, interior=False)
    room.new_game = True
    out = skills.go_to(room, NPC)
    if known:
        assert out["outcome"] == "arrived" and out["replans"] >= 1, out
        assert min(p[0] for p in room.path) < -100
    else:
        assert out["outcome"] == "stuck"


def test_the_way_to_somebody_on_a_wall_does_not_end_below_them() -> None:
    """lab_rise2: Althel stands on the wall of Vitharn. The way up passes below, and goes on by a ramp."""
    pts = [(1000.0, -900.0, 700.0), (1000.0, 0.0, 700.0), (1600.0, 0.0, 700.0), (1600.0, 600.0, 950.0),
           (1000.0, 600.0, 950.0), (1000.0, 200.0, 950.0)]
    grid = navgrid.NavGrid(pts=pts, adj=[[1], [0, 2], [1, 3], [2, 4], [3, 5], [4]])

    class Wall(_Room):
        new_game = True

        def step(self, tf, kind):
            obs = super().step(tf, kind)
            x, y = obs["pos"][:2]
            up = obs["pos"][2] > 900 or y > 590
            obs["pos"][2] = 950.0 if up else 700.0 + (250.0 * max(0.0, y) / 600.0 if x > 1500 else 0.0)
            obs["target"] = obs.get("target") if up else None
            return obs

    room = Wall(grid, interior=False)
    room.cur["pos"] = [1000.0, -900.0, 700.0]
    room.cur["nearby"] = [{"ref": "0x" + NPC, "ft": 35, "pos": [1000.0, 100.0, 950.0]}]
    out = skills.go_to(room, NPC)
    assert out["outcome"] == "arrived" and room.cur["pos"][2] == 950.0, out
    assert max(p[0] for p in room.path) > 1500  # by the ramp


def test_a_sack_on_the_floor_below_is_not_reached_from_above() -> None:
    """AI-384 life_01_011: a storage sack 179 below her feet counted as arrived, and eight aims missed."""
    pts = [(0.0, 0.0, 914.0), (-150.0, 0.0, 914.0), (-150.0, 200.0, 735.0), (0.0, 60.0, 735.0)]
    ext = navgrid.NavGrid(pts=[(5000.0, 0.0, 0.0)], adj=[[]])
    ext.interiors[INN] = navgrid.NavGrid(pts=pts, adj=[[1], [0, 2], [1, 3], [2]], z_tol=navgrid.START_Z_TOL)
    room = _Room(ext)
    room.new_game = True
    room.cur["nearby"] = [{"ref": "0x" + NPC, "ft": 23, "pos": [0.0, 60.0, 735.0]}]
    out = skills.go_to(room, NPC)
    assert room.sent[0] == "walk" and out["outcome"] != "arrived_no_target", out
    assert min(p[0] for p in room.path) < -60  # toward the stairs, not at the boards under her feet


@pytest.mark.parametrize("route", ["go_to", "travel"])
def test_shallow_water_keeps_the_walking_path_only_for_confirmed_wading(route):
    goal = [0.0, 900.0, 914.0]
    for sample, wading in [
        ({"swimming": 0, "underwater": 0}, True),
        ({"swimming": 1, "underwater": 0}, False),
        ({"swimming": 0, "underwater": 1}, False),
        ({}, False),
    ]:
        grid = _bar_grid().interiors[INN]
        grid.z_tol = None
        room = _Room(grid, interior=False)
        room.new_game = True
        room.cur["nearby"][0]["pos"] = goal
        room.cur["body"] = dict(in_water=1, **sample)
        out = skills.go_to(room, NPC) if route == "go_to" else skills.travel(room, goal)
        assert out["outcome"] == ("arrived" if wading else "stuck"), out
        assert skills.swimming(room.cur)  # Preserve conservative safety checks.


def test_go_to_outdoors_far_ref_routes_round_a_wall() -> None:
    """V1_sonnet_r1/r2: go_to the inn door from a Weye house walked straight and ended `stuck`. A ref on
    land beyond OUTDOOR_ROUTE_MIN now follows the worldspace graph round the wall."""
    pts = [(x, y, 914.0) for x, y in ((0.0, 40.0), (-170.0, 100.0), (-170.0, 330.0), (-70.0, 400.0))]
    ext = navgrid.NavGrid(pts=pts, adj=[[1], [0, 2], [1, 3], [2]])
    room = _Room(ext, interior=False)
    room.cur["nearby"] = [{"ref": "0x" + NPC, "ft": 35, "pos": [0.0, 900.0, 914.0]}]
    out = skills.go_to(room, NPC)
    assert out["outcome"] == "arrived" and out["unstuck"] == 0, out
    assert min(p[0] for p in room.path) < -100
    # Control: the same yard without a graph walks into the wall and ends stuck.
    blind = _Room(None, interior=False)
    blind.cur["nearby"] = [{"ref": "0x" + NPC, "ft": 35, "pos": [0.0, 900.0, 914.0]}]
    assert skills.go_to(blind, NPC)["outcome"] == "stuck"


def test_nav_for_never_hands_the_worldspace_graph_indoors() -> None:
    g = _bar_grid()
    room = _Room(g)
    assert skills.nav_for(room, room.cur) is g.interiors[INN]
    assert skills.nav_for(room, {**room.cur, "cflags": 0}) is g
    other = {**room.cur, "cell_id": "0x00012345"}
    assert skills.nav_for(room, other) is None  # an interior without a pathgrid: straight walking
    # Control: the session's graph as it is (what go_to_marker used before) is Tamriel's, indoors too, and
    # routes onto its nodes at (150, y). Their height alone would tell, so it is left out.
    assert any(p[0] == 150.0 for p in g.route([0.0, 0.0], [0.0, 420.0], off_factor=6.0))


def test_go_to_marker_indoors_routes_on_the_cells_graph_only() -> None:
    ext_calls: list[Any] = []
    int_calls: list[Any] = []

    g = _bar_grid()
    inner = g.interiors[INN]

    def ext_route(*a: Any, **k: Any) -> list[list[float]]:
        ext_calls.append(a)
        return [list(a[1])]

    def int_route(*a: Any, **k: Any) -> list[list[float]]:
        int_calls.append(a)
        return navgrid.NavGrid.route(inner, *a, **k)

    class Ext:
        route = staticmethod(ext_route)
        near = staticmethod(g.near)

        def for_cell(self, cell: int | None) -> Any:
            return In() if cell == INN else None

    class In:
        route = staticmethod(int_route)
        near = staticmethod(inner.near)
        pts = inner.pts

    room = _Room(Ext())
    room.cur["markers"] = [{"target": "0x" + NPC, "door": "0x00000000", "pos": [0.0, 420.0, 915.0]}]
    skills.go_to_marker(room, 0)
    assert int_calls and not ext_calls


# ---- the real inn ----


def _real_esm() -> Path | None:
    env = os.environ.get("VIBQA_OBLIVION_ESM")
    cands = [Path(env)] if env else []
    cands.append(Path(r"C:\Program Files (x86)\Steam\steamapps\common\Oblivion\Data\Oblivion.esm"))
    return next((p for p in cands if p.is_file()), None)


def test_real_wawnet_inn_route_goes_round_on_its_floors() -> None:
    esm = _real_esm()
    if esm is None:
        pytest.skip("Oblivion.esm not present")
    inn = navgrid.build((esm,)).for_cell(INN)
    assert inn is not None and len(inn.pts) >= 40
    start = [-434.0, 2300.0, 978.0]  # just inside the entry door 00031383 (-434, 2242, 1052)
    nerussa = [-215.7, 2708.7, 915.0]  # ref 000BB9CC
    route = inn.route(start, nerussa, off_factor=near.OFF_GRID_LAND)
    nodes = route[:-1]
    assert len(nodes) > 3, route
    assert all(900.0 <= p[2] <= 990.0 for p in nodes), route  # entry and main floor only
    length = sum(math.dist(a[:2], b[:2]) for a, b in zip([start, *nodes], route, strict=True))
    assert length > 1.5 * math.dist(start[:2], nerussa[:2])
    # Control: without the heights the route climbs to the gallery above her and steps off it.
    inn.z_tol = None
    naive = inn.route(start, nerussa[:2], off_factor=near.OFF_GRID_LAND)
    assert any(p[2] > 1050.0 for p in naive[:-1])


def test_travel_refuses_a_blind_walk_toward_a_goal_far_below():
    # DeepSeek v15be t2: portal 2071 below and 880 away, no grid route; the walk fell to its death.
    room = _Room(None, interior=False)
    room.cur["pos"] = [0, 0, 4382]
    out = skills.travel(room, [0, 880, 2311])
    assert out["outcome"] == "no_safe_route" and out["dz"] == -2071
    assert room.cur["pos"] == [0, 0, 4382]
    gentle = _Room(None, interior=False)
    gentle.cur["pos"] = [0, 0, 1214]
    assert skills.travel(gentle, [0, 420, 914])["outcome"] != "no_safe_route"


def test_a_stuck_waypoint_the_route_cannot_do_without_is_not_avoided():
    # AI-331: avoiding node 20 of Sideways Cave's chain left no route; the walker went straight at the exit.
    pts = [(0.0, 0.0, 0.0), (300.0, 0.0, 40.0), (600.0, 0.0, 80.0), (300.0, 400.0, 40.0)]
    chain = navgrid.NavGrid(pts=pts, adj=[[1], [0, 2], [1], []], z_tol=navgrid.START_Z_TOL)
    assert chain.splits([300.0, 0.0, 40.0], [600.0, 0.0, 80.0])
    way = [[300.0, 0.0, 40.0]], [600.0, 0.0, 80.0]

    def left_out(grid):
        w = Walker(SimpleNamespace(cur={"cflags": 1}), grid, None)
        w.points, goal = [list(p) for p in way[0]], way[1]
        w._leave_out(goal)
        return w.avoid

    assert left_out(chain) == []
    # A loop has another way round: that node can be avoided.
    loop = navgrid.NavGrid(pts=pts, adj=[[1, 3], [0, 2], [1, 3], [0, 2]], z_tol=navgrid.START_Z_TOL)
    assert not loop.splits([300.0, 0.0, 40.0], [600.0, 0.0, 80.0])
    assert left_out(loop) == [[300.0, 0.0, 40.0]]


def test_the_unstuck_ladder_is_given_back_at_a_waypoint_well_past_its_last_use():
    # AI-333: Haiku fe33 spent the ladder on one rock lip and met the next with nothing left.
    w = Walker(SimpleNamespace(cur={"cflags": 1}), None, None)
    w.rung, w._freed = 5, [[1920.0, 1200.0, 6342.0]]
    w._fresh([1958.0, 1223.0, 6397.0], LADDER_RESET)
    assert w.rung == 5  # still at the same lip
    w._fresh([2106.0, 1305.0, 6453.0], LADDER_RESET)
    assert w.rung == 0 and w._freed == []


def test_a_known_link_joins_a_platform_to_the_floor_below():
    # nat_01_c: the upper platform of the Imperial Subterrane is an island. Its stairs are not in the grid.
    platform, floor = (1725.0, 4478.0, -672.0), (1635.0, 4670.0, -864.0)
    nodes = [platform, (1853.0, 4476.0, -672.0), floor, (1557.0, 4657.0, -864.0), (1533.0, 4436.0, -864.0)]
    cell = navgrid.NavGrid(pts=nodes, adj=[[1], [0], [3], [2, 4], [3]], z_tol=navgrid.START_Z_TOL)
    other = navgrid.NavGrid(pts=[(0.0, 0.0, 0.0), (90.0, 0.0, 0.0)], adj=[[1], [0]])
    grid = navgrid._add_known_links(navgrid.NavGrid(pts=[], adj=[], interiors={0x22288: cell, 1: other}))
    path = grid.for_cell(0x22288).route([1853.0, 4476.0, -672.0], [1557.0, 4657.0, -864.0])
    assert [1762.0, 4752.0, -812.0] in [list(p) for p in path]
    assert len(cell.pts) == 5 and grid.for_cell(1) is other  # the source grid is left as it was
    elsewhere = navgrid.NavGrid(pts=[(0.0, 0.0, 0.0)], adj=[[]])  # another version of the cell: no link
    moved = navgrid._add_known_links(navgrid.NavGrid(pts=[], adj=[], interiors={0x22288: elsewhere}))
    assert len(moved.for_cell(0x22288).pts) == 1


def test_the_gate_of_fort_grief_joins_the_road_to_the_courtyard():
    # onward_try_052 turned the handle, and no path led through the open gate (AI-510).
    road, yard = (100579.0, -22809.0, 240.0), (101194.0, -22471.0, 360.0)
    nodes = [(100419.0, -22716.0, 236.0), road, yard, (101460.0, -22382.0, 382.0)]
    world = navgrid.NavGrid(pts=list(nodes), adj=[[1], [0], [3], [2]])
    path = navgrid._add_known_links(world).route(list(nodes[0]), list(nodes[3]), off_factor=8.0)
    assert [100702.0, -22526.0, 258.0] in [list(p) for p in path]
    elsewhere = navgrid.NavGrid(pts=[road], adj=[[]])  # without the courtyard: nothing to join
    assert len(navgrid._add_known_links(elsewhere).pts) == 1


@pytest.mark.parametrize(
    "case", ["load_door", "ordinary_gate", "actor", "no_landing", "swimming", "empty_route"])
def test_a_short_walk_that_meets_a_wall_asks_the_paths_once(case):
    # nat_01_zd m46-48: a load door less than 500 units away, and a second straight walk hit the same wall.
    # shara_after_009 met the next one, so it no longer takes a second walk, nor a door.
    door = "0003040A"
    goal = [0.0, 450.0, 0.0]
    calls = []

    class Nav:
        def route(self, a, b, *args, **kw):
            calls.append(b)
            return [list(b)] if case == "empty_route" else [[210.0, 100.0, 0.0], [210.0, 420.0, 0.0], list(b)]

    class Blocked(_Room):
        def step(self, tf, kind):
            self.seq += 1
            self.cur = dict(self.cur, frames_run=tf.frames)
            dx = sum(int(line.split()[2]) for line in tf.lines if line.split()[1] == "mouse_move")
            self.cur["rot"] = [0.0, self.cur["rot"][1] + dx / P.COUNTS_PER_RAD, 0.0]
            self.sent.append((kind, len(calls)))
            return self.cur

    s = Blocked(Nav(), interior=False)
    s.new_game = True
    s.names_index = SimpleNamespace(
        door_approach={} if case == "no_landing" else {door: goal},
        load_doors=set() if case == "ordinary_gate" else {door},
    )
    s.cur.update(pos=[0.0, 190.0, 0.0], nearby=[
        {"ref": "0x" + door, "ft": 35 if case == "actor" else 24, "pos": goal}])
    if case == "swimming":
        s.cur["body"] = {"swimming": 1}
    assert skills.go_to(s, door)["outcome"] == "stuck"
    assert ("walk", 0) in s.sent  # the ordinary short walk stays direct
    assert not calls if case == "swimming" else calls
    asked = len(calls)
    assert skills.go_to(s, door)["outcome"] == "same_blocked_route" and len(calls) == asked


def test_a_way_along_the_grid_comes_before_a_straight_line_through_rock():
    # AI-381: Undertow Cavern. The door she wanted was 2,465 units off through the rock and 6,252 by the path,
    # and those who come in through it land 77 under the nearest node.
    pts = [(0, 0, 0), (0, 1500, 0), (0, 3000, 0), (2400, 3000, 0), (2400, 1500, 0), (2400, 50, 0)]
    adj = [[1], [0, 2], [1, 3], [2, 4], [3, 5], [4]]
    grid = navgrid.NavGrid(pts=[tuple(map(float, p)) for p in pts], adj=adj, z_tol=100.0)
    for depth in (0.0, -77.0):
        way = grid.route([0, 0, 0], [2400, 0, depth], off_factor=6.0)
        assert [p[:2] for p in way[-3:]] == [[2400, 1500], [2400, 50], [2400, 0]], depth
    # Without a way there is only the straight line, and next door it is still the shortest.
    grid = navgrid.NavGrid(pts=grid.pts, adj=[[1], [0], [3], [2, 4], [3, 5], [4]], z_tol=100.0)
    assert len(grid.route([0, 0, 0], [2400, 0, 0], off_factor=6.0)) <= 2


def _pit_and_hall(turn=0.0, rise=0.0, gap=220.0):
    """A way that ends at a doorway, and one that goes on behind it: the pit in Scales of the Serpent."""
    x, y = 300.0 + gap, turn
    pts = [(0.0, 0.0, 0.0), (150.0, 0.0, 0.0), (300.0, 0.0, 0.0),
           (x, y, rise), (x + 200.0, y, rise), (x + 400.0, y, rise)]
    cell = navgrid.NavGrid(pts=pts, adj=[[1], [0, 2], [1], [4], [3, 5], [4]], z_tol=navgrid.START_Z_TOL)
    return navgrid._join_gaps(navgrid.NavGrid(pts=[], adj=[], interiors={1: cell})).for_cell(1)


@pytest.mark.parametrize("shape,joined", [
    ({}, True), ({"turn": 120.0}, False), ({"rise": 90.0}, False), ({"gap": 700.0}, False),
    ({"gap": 500.0}, True), ({"gap": 500.0, "turn": 200.0}, False)])
def test_a_way_that_ends_and_goes_on_straight_ahead_is_one_way(shape, joined):
    # shara_after_044 fell into a pit whose way out has such a gap, and no plan led out of it.
    grid = _pit_and_hall(**shape)
    assert bool(grid.gaps) is joined
    assert (3 in grid.adj[2]) is joined and (2 in grid.adj[3]) is joined


def test_a_supposed_passage_is_given_up_when_she_is_stopped_there():
    from vibqa.play import floorroute

    grid = _pit_and_hall()
    here, there = [0.0, 0.0, 0.0], [920.0, 0.0, 0.0]
    assert floorroute.part_at(grid, here) == floorroute.part_at(grid, there)
    assert grid.block(list(grid.pts[1]), list(grid.pts[2])) and grid.gaps  # a real link gets a price only
    assert grid.block(list(grid.pts[2]), list(grid.pts[3])) and not grid.gaps
    assert grid.adj[2] == [1] and grid.adj[3] == [4]
    assert floorroute.part_at(grid, here) != floorroute.part_at(grid, there)


@pytest.mark.parametrize("used", [18, 24, None])
def test_what_she_was_stopped_at_is_tried_again_once_a_handle_was_used(used):
    """Brienne ran into the secret wall of Fort Bulwark, then turned the four statues that open it."""
    from vibqa.play import floorroute, levers

    grid = _pit_and_hall()
    here, there, as_it_was = [0.0, 0.0, 0.0], [920.0, 0.0, 0.0], [sorted(a) for a in grid.adj]
    prices = dict(grid.risk)
    for a, b in ((1, 2), (1, 2), (2, 3)):
        assert grid.block(list(grid.pts[a]), list(grid.pts[b]))
    s = SimpleNamespace(nav=SimpleNamespace(for_cell=lambda cell: grid), levers=levers.Levers({}, {}), seq=1)
    target = {} if used is None else {"target": {"ref": "0x01001442", "form_type": used}}
    s.cur = {"mode": 1, "cell_id": "0x01001432", "cflags": 17, "pos": here, **target}
    levers.observe(s, s.cur, f"key_down 0x{P.KEY_DIK['activate']:02X}")
    moved = used == 18  # a door or nothing at all moves no wall
    assert ([sorted(a) for a in grid.adj] == as_it_was) is moved and bool(grid.gaps) is moved
    assert (floorroute.part_at(grid, here) == floorroute.part_at(grid, there)) is moved
    assert (grid.risk == prices) is moved


def test_a_way_found_on_the_floors_gets_dearer_before_it_is_given_up():
    # One stumble on a broken edge cost batch1_good_133 the only way out of the Shrine of the Crusader.
    from vibqa.play import floorroute

    pts = [(0.0, 0.0, 0.0), (200.0, 0.0, 0.0), (600.0, 0.0, 60.0), (900.0, 0.0, -200.0)]
    grid = navgrid.NavGrid(pts=list(pts), adj=[[1], [0], [], []], z_tol=navgrid.START_Z_TOL)
    floorroute.lay(grid, [[pts[1], pts[2], 500.0, []],
                          [pts[2], pts[3], 500.0, [[(800.0, 0.0, -200.0), True]]]])
    (edge, land), = grid.drops.items()
    for a, b in ((1, 2), (edge, land)):
        for there in (True, True, False):
            assert grid.block(list(grid.pts[a]), list(grid.pts[b]))
            assert (b in grid.adj[a] or grid.drops.get(a) == b) is there
    assert not grid.block(list(grid.pts[1]), list(grid.pts[2]))


def _ledge(out=274.0, down=221.0, turn=0.0):
    """The balcony in Scales of the Serpent, and the hall below that leads outside."""
    pts = [(-400.0, 0.0, 624.0), (-200.0, 0.0, 624.0), (0.0, 0.0, 624.0),
           (out, turn, 624.0 - down), (out + 300.0, turn, 624.0 - down), (out + 600.0, turn, 624.0 - down)]
    cell = navgrid.NavGrid(pts=pts, adj=[[1], [0, 2], [1], [4], [3, 5], [4]], z_tol=navgrid.START_Z_TOL)
    return navgrid._add_drops(navgrid.NavGrid(pts=[], adj=[], interiors={1: cell})).for_cell(1)


@pytest.mark.parametrize("shape,found", [
    ({}, {2: 3}), ({"down": 700.0}, {}), ({"out": 40.0}, {}), ({"out": 500.0}, {}), ({"turn": 200.0}, {})])
def test_a_way_that_ends_at_a_ledge_and_goes_on_below_is_a_drop(shape, found):
    # shara_after_046 came out on that balcony with the Madstone. No door leads on from there.
    assert _ledge(**shape).drops == found


def test_a_drop_leads_down_and_never_up():
    grid = _ledge()
    above, below = [-400.0, 0.0, 624.0], [874.0, 0.0, 403.0]
    assert [p[0] for p in grid.off_ledge(above, below, [])] == [-400.0, -200.0, 0.0, 274.0, 574.0, 874.0]
    assert grid.off_ledge(below, above, []) == [] and grid.descent(above, below, []) == []
    # The doors of the Hate Tunnels are more than 500 from the nearest points.
    assert len(grid.off_ledge([-930.0, 0.0, 624.0], [1400.0, 0.0, 460.0], [])) == 6
    assert grid.drops_here([30.0, 10.0, 620.0], [60.0, 10.0, 560.0])  # over the lip, on the way down
    assert not grid.drops_here([-400.0, 300.0, 620.0], [-400.0, 330.0, 560.0])  # another edge of it
    assert not grid.drops_here([30.0, 10.0, 620.0], [60.0, 10.0, 200.0])  # and deeper than it goes
    grid.block(list(grid.pts[2]), list(grid.pts[3]))
    grid.try_again()
    assert grid.drops == {2: 3}
    assert grid.block(list(grid.pts[2]), list(grid.pts[3])) and not grid.drops  # there is a rail
    assert grid.off_ledge(above, below, []) == []
