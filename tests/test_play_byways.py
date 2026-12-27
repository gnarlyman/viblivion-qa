"""AI-799: a door that stands off the paths of its room is joined to them over the ground there really is, and
a door that she found locked for good is no way."""

from types import SimpleNamespace

import pytest

from tests.test_play_levers import _Hall
from tests.test_play_solid import _box, _ground
from vibqa.play import byways, floorroute, levers, navgrid, solid
from vibqa.play import world as W

DOOR, OUT = (-792.0, 8.0, 0.0), (792.0, 8.0, 0.0)
WALL = _box(-60, -900, -20, 900, -10, 300)
HANDLE = levers.Switch("00000B01", "Turn Handle", (-300.0, 60.0, 90.0))
ROCK = levers.Gate("00000A01", "Rock Wall", 1, (), (HANDLE,), marked=False, at=(-40.0, 8.0, 0.0))


def _cave(*gates):
    """Paths from x = 392 to a door into the open, and a door of the shrine far off them."""
    grid = navgrid.NavGrid(pts=[(392.0, 8.0, 0.0), (592.0, 8.0, 0.0), OUT], adj=[[1], [0, 2], [1]],
                           z_tol=navgrid.START_Z_TOL, gates=gates)
    nav = SimpleNamespace(interiors={1: grid}, for_cell=lambda cell: grid if cell == 1 else None,
                          for_world=lambda land: None, told=grid.told)
    doors = [W._Record(0xA1, 1, "DOOR", "Door", DOOR, 0xB1, (*DOOR, 0.0)),
             W._Record(0xB1, 2, "DOOR", "Door", (0.0, 0.0, 0.0), 0xA1, (0.0, 0.0, 0.0, 0.0)),
             W._Record(0xA2, 1, "DOOR", "Door", OUT, 0xB2, (*OUT, 0.0)),
             W._Record(0xB2, 3, "DOOR", "Door", (0.0, 0.0, 0.0), 0xA2, (0.0, 0.0, 0.0, 0.0))]
    world = W.World({1: W._Cell("Caverns", None, None), 2: W._Cell("Shrine", None, None),
                     3: W._Cell("Heartlands", 0x3C, None)}, {}, doors)
    known = levers.Levers({1: gates} if gates else {}, {s.ref: (g,) for g in gates for s in g.switches})
    return grid, nav, world, known


def _found(monkeypatch, nav, world, still, moved=None):
    """`still`: the ground with what can move at its place, `moved`: without it."""
    monkeypatch.setattr(solid, "surfaces", lambda *_, rest=False: still if rest or moved is None else moved)
    (cell, fronts), = byways.off(nav, world).items()
    return {cell: byways.search(None, cell, fronts, nav.for_cell(cell).pts)}


def _exits(nav, world):
    return [[step["ref"] for step in steps] for _, steps, _ in floorroute.ways_out(nav, world, 1, list(DOOR))]


def test_only_a_door_off_the_paths_is_looked_at():
    _, nav, world, _ = _cave()
    assert byways.off(nav, world) == {1: [DOOR]} and _exits(nav, world) == []


def test_the_ground_joins_the_door_to_the_paths(monkeypatch):
    _, nav, world, known = _cave()
    found = _found(monkeypatch, nav, world, _ground())
    assert len(found[1]) == 1 and not found[1][0][4]
    assert byways.add(nav, known, found) == known
    assert _exits(nav, world) == [["000000A2"]] and not byways.off(nav, world)


def test_a_wall_with_a_known_handle_becomes_a_gate_on_the_new_way(monkeypatch):
    grid, nav, world, known = _cave(ROCK)
    found = _found(monkeypatch, nav, world, _ground(WALL), _ground())
    assert found[1][0][4]
    now = byways.add(nav, known, found)
    gate, = now.cells[1]
    assert gate.first and gate.at is None and len(gate.points) == 2 and now.works[HANDLE.ref] == (gate,)
    assert grid.gates == (gate,) and known.cells[1] == (ROCK,)  # what others share stays as it was
    assert _exits(nav, world) == [["000000A2"]]  # the handle is on her side
    hall = _Hall(x=0.0)
    hall.nav, hall.world, hall.levers = nav, world, now
    hall.cur["pos"] = list(DOOR)
    assert levers.known_shut(hall, OUT) == gate and levers.in_reach(hall, gate) == [HANDLE]
    hall.cur["pos"] = list(OUT)
    assert levers.barred(hall, DOOR) == gate and levers.doors_off(hall) == {"000000A1"}


def test_a_wall_that_nobody_knows_how_to_move_is_no_way(monkeypatch):
    grid, nav, world, known = _cave()
    assert byways.add(nav, known, _found(monkeypatch, nav, world, _ground(WALL), _ground())) == known
    assert _exits(nav, world) == [] and len(grid.pts) == 3


@pytest.mark.parametrize("x, joined", [(-1000.0, False), (-500.0, True)])
def test_a_way_down_only_does_not_part_what_counts_as_joined(x, joined):
    grid, nav, _, known = _cave()
    row = [[x, 8.0, 0.0], [392.0, 8.0, 0.0], 1500.0, [[[-100.0, 8.0, 0.0], True]], False]
    byways.add(nav, known, {1: [row]})
    assert len(grid.pts) == (3 if joined else 5)


def test_the_search_is_made_once(tmp_path, monkeypatch):
    _, nav, world, _ = _cave()
    master = tmp_path / "game.esm"
    master.write_bytes(b"x")
    jobs = []

    class Pool:
        def __init__(self, *_):
            pass

        def __enter__(self):
            return self

        def __exit__(self, *_):
            return False

        def map(self, _, rows):
            jobs.extend(row[2] for row in rows)
            return [[[list(DOOR), list(OUT), 1.0, [], False]] for _ in rows]

    monkeypatch.setattr(byways, "ProcessPoolExecutor", Pool)
    monkeypatch.setattr(solid, "load", lambda *_: None)
    first, again = (byways.load(nav, world, master, tmp_path / "cache") for _ in range(2))
    assert jobs == [1] and first == again and list(again) == [1]


# --- A door to another place that is locked ---

def _at_door(hud, monkeypatch, *, inside=1, opens=False, load_doors=("000000A1",)):
    _, nav, world, known = _cave()
    hall = _Hall(x=0.0)
    hall.nav, hall.world, hall.levers = nav, world, known
    hall.names_index = SimpleNamespace(load_doors=set(load_doors), lock_keys={})
    hall.cur.update(hud=[hud], cflags=inside)
    monkeypatch.setattr(levers, "_unlocks", lambda *_: opens)
    levers.no_passage(hall, "000000A1")
    return hall


def test_a_door_she_cannot_open_is_left_out_of_every_way(monkeypatch):
    hall = _at_door("Needs a key", monkeypatch)
    assert levers.doors_off(hall) == {"000000A1"} and levers.shut_passage(hall, "000000A1")
    hall.cur["cell_id"] = "00000002"
    assert levers.doors_off(hall) == {"000000A1"}  # from the next room too
    monkeypatch.setattr(levers, "_unlocks", lambda *_: True)  # she has the key now
    assert levers.doors_off(hall) == set()


@pytest.mark.parametrize("more", [{"opens": True}, {"inside": 0}, {"load_doors": ()}])
def test_other_doors_stay_ways(more, monkeypatch):
    assert levers.doors_off(_at_door("Hard", monkeypatch, **more)) == set()
    assert levers.doors_off(_at_door("Door to Skingrad", monkeypatch)) == set()


def test_the_door_is_worth_another_look_later(monkeypatch):
    from vibqa.play import loot

    hours = [10.0]
    monkeypatch.setattr(loot, "_hours", lambda session: hours[0])
    hall = _at_door("Needs a key", monkeypatch)
    hours[0] += levers.AGAIN + 0.1
    assert levers.doors_off(hall) == set()
    levers.no_passage(hall, "000000A1")  # still locked: she waits twice as long
    hours[0] += levers.AGAIN + 0.1
    assert levers.doors_off(hall) == {"000000A1"}
    monkeypatch.setattr(levers, "_quests", lambda session: -1)  # its quest has moved on
    assert levers.doors_off(hall) == set()


def test_a_door_that_opened_is_a_way_again(monkeypatch):
    hall = _at_door("Needs a key", monkeypatch)
    levers.unlocked(hall, "000000A1")
    assert levers.doors_off(hall) == set() and "000000A1" not in levers._known(hall)
