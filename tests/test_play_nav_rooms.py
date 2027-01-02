"""The floors of a place as they really are: a door off the paths is joined to them over that ground (AI-799),
and a spot is on the floor below it. A door that she found locked for good is no way."""

from types import SimpleNamespace

import numpy as np
import pytest

from tests.test_play_levers import _Hall
from tests.test_play_solid import _box, _ground
from vibqa.play import floorroute, levers, navgrid, solid
from vibqa.play import world as W
from vibqa.play.nav import rooms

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


def _found(monkeypatch, grid, still, bare=None, fronts=(DOOR, OUT)):
    """`still`: the ground with what can move at its place, `bare`: without it."""
    monkeypatch.setattr(solid, "around", lambda *a: len(a) > 8 and a[8])
    monkeypatch.setattr(solid, "Surfaces", lambda rest, *_: still if rest or bare is None else bare)
    return {1: rooms.lay_out(None, 1, [tuple(p) for p in grid.pts], floorroute._whole(grid), list(fronts))}


def _exit(nav, world):
    world.atlas.walk_on(nav)
    return world.way_out("1", list(DOOR))


def test_the_ground_joins_the_door_to_the_paths(monkeypatch):
    grid, nav, world, known = _cave()
    found = _found(monkeypatch, grid, _ground(_box(-60, -900, -20, 100, -10, 300)))  # round the end of a wall
    (start, end, _, way, moves), = found[1].ways
    assert (tuple(start), tuple(end), moves) == (DOOR, (392.0, 8.0, 0.0), False) and way
    assert rooms.add(nav, known, found) == known
    assert _exit(nav, world) == "000000A2"


def test_where_nothing_is_between_the_door_and_the_paths_no_way_is_needed(monkeypatch):
    grid, nav, world, known = _cave()
    found = _found(monkeypatch, grid, _ground())
    assert found[1].ways == []
    rooms.add(nav, known, found)
    assert _exit(nav, world) == "000000A2" and len(grid.pts) == 3


def test_a_wall_with_a_known_handle_becomes_a_gate_on_the_new_way(monkeypatch):
    grid, nav, world, known = _cave(ROCK)
    found = _found(monkeypatch, grid, _ground(WALL), _ground())
    assert found[1].ways[0][4]
    now = rooms.add(nav, known, found)
    gate, = now.cells[1]
    assert gate.first and gate.at is None and len(gate.points) == 2 and now.works[HANDLE.ref] == (gate,)
    assert grid.gates == (gate,) and known.cells[1] == (ROCK,)  # what others share stays as it was
    assert _exit(nav, world) == "000000A2"  # the handle is on her side
    hall = _Hall(x=0.0)
    hall.nav, hall.world, hall.levers = nav, world, now
    hall.cur["pos"] = list(DOOR)
    assert levers.known_shut(hall, OUT) == gate and levers.in_reach(hall, gate) == [HANDLE]
    hall.cur["pos"] = list(OUT)
    assert levers.barred(hall, DOOR) == gate and levers.doors_off(hall) == {"000000A1"}


def test_behind_a_wall_is_another_floor(monkeypatch):
    grid, nav, world, known = _cave()
    assert rooms.add(nav, known, _found(monkeypatch, grid, _ground(WALL))) == known
    assert _exit(nav, world) is None and len(grid.pts) == 3
    near_the_wall = floorroute.part_at(grid, [-100.0, 8.0, 0.0])
    assert near_the_wall == floorroute.part_at(grid, DOOR) < 0 == floorroute.part_at(grid, [60.0, 8.0, 0.0])


def test_a_wall_that_nobody_knows_how_to_move_is_no_new_way(monkeypatch):
    grid, nav, _, known = _cave()
    found = _found(monkeypatch, grid, _ground(WALL), _ground())
    assert found[1].ways[0][4] and rooms.add(nav, known, found) == known and len(grid.pts) == 3


def test_pieces_of_the_paths_on_one_floor_are_joined(monkeypatch):
    pts = [(-592.0, 8.0, 0.0), (-392.0, 8.0, 0.0), (392.0, 8.0, 0.0), (592.0, 8.0, 0.0)]
    for ground, parts in ((_ground(), 1), (_ground(WALL), 2)):
        grid = navgrid.NavGrid(pts=list(pts), adj=[[1], [0], [3], [2]], z_tol=navgrid.START_Z_TOL)
        nav = SimpleNamespace(for_cell=lambda cell, grid=grid: grid)
        rooms.add(nav, levers.Levers({}, {}), _found(monkeypatch, grid, ground, fronts=()))
        assert len(set(floorroute._whole(grid))) == parts


@pytest.mark.parametrize("wall, round_it, supposed, price", [
    (False, True, True, 0.0),
    (True, True, False, navgrid.BLOCKED[-1]), (True, False, False, navgrid.BLOCKED[-1]),
    (True, True, True, None), (True, False, True, None)])
def test_a_line_of_the_paths_through_a_wall(monkeypatch, wall, round_it, supposed, price):
    """One that was only supposed is no way: behind the entrance of Lindai three careers ran into the wall.
    One that the game has costs more where the paths also lead round it, or the floor."""
    pts = [(-152.0, -600.0, 0.0), (104.0, -600.0, 0.0), (-152.0, 300.0, 0.0), (104.0, 300.0, 0.0)]
    adj = [[1, 2], [0, 3], [0, 3], [1, 2]] if round_it else [[1], [0], [3], [2]]
    grid = navgrid.NavGrid(pts=list(pts), adj=[list(row) for row in adj], z_tol=navgrid.START_Z_TOL)
    grid.gaps |= {(0, 1), (1, 0)} if supposed else set()
    ground = _ground(*([_box(-60, -900, -20, 100, -10, 300)] if wall else ()))
    monkeypatch.setattr(solid, "around", lambda *a: ())
    monkeypatch.setattr(solid, "Surfaces", lambda *_: ground)
    room = rooms.lay_out(None, 1, pts, [0] * 4, [], adj)
    assert room.walled == ([[0, 1]] if wall else [])
    rooms.add(SimpleNamespace(for_cell=lambda cell: grid), levers.Levers({}, {}), {1: room})
    assert (grid.risk.get((0, 1), 0.0) if 1 in grid.adj[0] else None) == price == (
        grid.risk.get((1, 0), 0.0) if 0 in grid.adj[1] else None)
    assert len(set(floorroute._whole(grid))) == 1  # round the end of the wall
    grid.try_again()  # something has moved there
    assert 1 in grid.adj[0]


@pytest.mark.parametrize("p, floor", [
    ((0.0, 0.0, 0.0), "low"), ((0.0, 0.0, 90.0), "low"), ((90.0, 0.0, 0.0), "low"),
    ((0.0, 0.0, 400.0), "high"), ((0.0, 0.0, 380.0), "high"), ((0.0, 0.0, 250.0), None),
    ((400.0, 0.0, 0.0), None)])
def test_a_spot_is_on_the_floor_that_it_stands_or_lies_over(p, floor):
    floors = rooms.Floors(np.array([[0, 0, 0.0, 0], [0, 0, 400.0, 1]]), {0: [], 1: []})
    assert floors.at(p) == {"low": 0, "high": 1, None: None}[floor]


def test_the_search_is_made_once(tmp_path, monkeypatch):
    master = tmp_path / "game.esm"
    master.write_bytes(b"x")
    way = [[0.0, 0.0, 0.0], [9.0, 0.0, 0.0], 9.0, [[[5.0, 0.0, 0.0], False]], False]
    made = {n: rooms.Room(np.full((n, 4), n, np.float32), {0: [n]}, [way] * n) for n in (1, 2)}
    monkeypatch.setattr(solid, "load", lambda *_: None)
    monkeypatch.setattr(rooms, "_bake", lambda *_: made)
    first = rooms.load(None, None, master, tmp_path / "cache")
    monkeypatch.setattr(rooms, "_bake", lambda *_: pytest.fail("made twice"))
    for got in (first, rooms.load(None, None, master, tmp_path / "cache")):
        assert list(got) == [1, 2] and all(
            (got[n].tiles == made[n].tiles).all() and got[n][1:] == made[n][1:] for n in got)


# --- A door to another place that is locked ---

def _at_door(hud, monkeypatch, *, inside=1, opens=False, load_doors=("000000A1",), opened=None):
    _, nav, world, known = _cave()
    hall = _Hall(x=0.0)
    hall.nav, hall.world, hall.levers = nav, world, known
    hall.names_index = SimpleNamespace(load_doors=set(load_doors), lock_keys={})
    hall.cur.update(hud=[hud], cflags=inside)
    if opened is not None:
        hall.world.opened_daily = opened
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


@pytest.mark.parametrize("lock, opened, shut", [
    ("Needs a key", (), True), ("Needs a key", {1, 2, 3}, False), ("Hard", (), False)])
def test_outdoors_a_door_without_a_lock_to_pick_is_left_out_too(lock, opened, shut, monkeypatch):
    """batch1_neutral_227 was inside Xaselm, and the search led out again to the secret door that she had just
    found locked. A shop is open in the morning."""
    hall = _at_door(lock, monkeypatch, inside=0, opened=opened)
    assert levers.doors_off(hall) == ({"000000A1"} if shut else set())


@pytest.mark.parametrize("owners, ranks, hers", [
    ({"000000A1": [0x2228F, 0]}, {"0002228F": 0}, True),  # a member of the guild
    ({"000000B1": [0x2228F, 0]}, {"0002228F": 3}, True),  # it stands with the other side of the door
    ({"000000A1": [0x2228F, 2]}, {"0002228F": 1}, False), ({"000000A1": [0x2228F, 0]}, {}, False),
    ({"000000A1": None}, {"0002228F": 9}, False), ({"00000001": [0x2228F, 0]}, {"0002228F": 9}, False)])
def test_the_lock_on_a_door_of_her_guild_does_not_count(owners, ranks, hers):
    world = SimpleNamespace(_owners=owners, ranks=lambda: ranks, _by_ref={
        0xA1: SimpleNamespace(link=0xB1), 0xB1: SimpleNamespace(link=0xA1)})
    assert levers._hers(SimpleNamespace(world=world), "000000A1") is hers


@pytest.mark.parametrize("shut, told", [({0xA1, 0xA2}, True), ({0xA1}, False), (set(), False)])
def test_she_is_told_that_the_building_is_locked(shut, told, monkeypatch):
    # batch1_good_140 in the Fighters Guild of Chorrol: a hall with two doors to the street, and its tower
    from vibqa.play import floorroute

    links = {0xA1: (1, 0xB1), 0xA2: (1, 0xB2), 0xB1: (9, 0xA1), 0xB2: (9, 0xA2),
             0xC1: (1, 0xD1), 0xD1: (2, 0xC1)}
    doors = {ref: SimpleNamespace(ref=ref, cell=cell, link=link, name="Wooden Door", approach=None)
             for ref, (cell, link) in links.items()}
    world = SimpleNamespace(_by_ref=doors, by_chance=(), _cells={
        1: SimpleNamespace(world=None), 2: SimpleNamespace(world=None), 9: SimpleNamespace(world=0x3C)})
    monkeypatch.setattr(floorroute, "_doors_by_cell", lambda w: {
        cell: [d for d in doors.values() if d.cell == cell] for cell in (1, 2, 9)})
    monkeypatch.setattr(levers, "shut_passage", lambda s, ref: int(ref, 16) in shut)
    monkeypatch.setattr(levers, "_known", lambda s: {f"{ref:08X}": {"passage": "very hard"} for ref in shut})
    for cell in ("00000001", "00000002"):  # from the tower too
        s = SimpleNamespace(world=world, cur={"cell_id": cell, "cflags": 1})
        why = levers.locked_in(s)
        assert bool(why) == told
        if told:
            assert "Wooden Door 000000A1 (very hard)" in why
    s.cur["cflags"] = 0
    assert levers.locked_in(s) is None


def test_the_door_is_worth_another_look_later(monkeypatch):
    from vibqa.play import loot

    hours = [10.0]
    monkeypatch.setattr(loot, "_hours", lambda session: hours[0])
    hall = _at_door("Needs a key", monkeypatch)
    hall.world._owners = {"00000001": [5, 0]}
    hours[0] += levers.AGAIN + 0.1
    assert levers.doors_off(hall) == set()
    levers.no_passage(hall, "000000A1")  # still locked: she waits twice as long
    hours[0] += levers.AGAIN + 0.1
    assert levers.doors_off(hall) == {"000000A1"}
    hall.levers = hall.levers._replace(opened_by={"000000A1": ("The Shrine",)})
    monkeypatch.setattr(levers, "_quests", lambda session, only=(): -1)  # its quest has moved on
    assert levers.doors_off(hall) == set()


@pytest.mark.parametrize("by, other, own, later", [
    (None, True, True, True), (("The Shrine",), True, False, True), ((), False, False, False)])
def test_a_locked_door_stays_shut_until_something_can_have_opened_it(monkeypatch, by, other, own, later):
    """Elara went into the Howling Halls five times for what lies behind a door that one quest opens: each
    line of any quest in the journal made them forget the lock. `other`: whether it still counts as locked
    when another quest moves on, `own`: when this one does, `later`: after a week."""
    from vibqa.play import loot, quest_log

    hours, journal = [10.0], {"The Shrine": "a", "Another": "a"}
    monkeypatch.setattr(loot, "_hours", lambda session: hours[0])
    monkeypatch.setattr(quest_log, "current", lambda session: dict(journal))
    hall = _at_door("Needs a key", monkeypatch)
    hall.levers = hall.levers._replace(opened_by={} if by is None else {"000000A1": by})
    hall.world._owners = {}
    levers.no_passage(hall, "000000A1")
    levers._known(hall)["000000A1"]["quests"] = levers._quests(hall, by or ())
    assert levers.shut_passage(hall, "000000A1")
    journal["Another"] = "b"
    assert levers.shut_passage(hall, "000000A1") is other
    journal.update({"Another": "a", "The Shrine": "b"})
    assert levers.shut_passage(hall, "000000A1") is own
    journal["The Shrine"] = "a"
    hours[0] += 200.0
    assert levers.shut_passage(hall, "000000A1") is later
    hall.world._owners = {"00000001": [5, 0]}  # somebody lives there, and may have unlocked it
    assert not levers.shut_passage(hall, "000000A1")


@pytest.mark.parametrize("by, words", [
    ({}, "you have nothing that opens it"), ({"00000F0D": ("Symbols of Office",)}, "only the quest Symbols")])
def test_what_lies_behind_a_locked_door_says_so_from_outside(monkeypatch, by, words):
    from vibqa.play import quest_log, vision

    monkeypatch.setattr(quest_log, "current", lambda session: {})
    monkeypatch.setattr(levers, "_unlocks", lambda *_: False)
    _, nav, world, known = _cave()
    world.atlas.walk_on(nav)
    hall = _Hall(x=0.0)
    hall.nav, hall.world, hall.levers = nav, world, known._replace(opened_by=by)
    hall.cur.update(cell_id="00000003", pos=[0.0, 0.0, 0.0])

    def found():
        hit = {"type": "MISC", "cell": "00000001", "pos": [392.0, 8.0, 0.0]}
        vision._lay_way(hall, hall.cur, hit, remember=False)
        return hit

    assert found()["getting_there"] and "shut_off" not in found()
    hall._stash["gates"] = {"00000F0D": {
        "open": False, "at": 5.0, "quests": levers._quests(hall), "lock": "needs a key", "cell": 1,
        "pos": [492.0, 8.0, 0.0], "name": "Metal Door"}}
    hit = found()
    assert "getting_there" not in hit and words in hit["shut_off"]
    assert "the locked Metal Door in Caverns" in hit["shut_off"] and nav.told == {"00000F0D": False}


def test_the_lock_on_the_short_way_is_named_with_its_key(monkeypatch):
    """Elara was led out of Vilverin Wendesel and up through the whole ruin, twice. The key to the locked gate
    on the short way lay in a chest near by."""
    from vibqa.play import locks, quest_log, vision
    from vibqa.play.nav import ask

    monkeypatch.setattr(quest_log, "current", lambda session: {})
    monkeypatch.setattr(levers, "_unlocks", lambda *_: False)
    _, nav, world, known = _cave()
    world.atlas.walk_on(nav)
    hall = _Hall(x=0.0)
    hall.nav, hall.world, hall.levers = nav, world, known
    hall.cur.update(cell_id="00000003", pos=[0.0, 0.0, 0.0])
    hall.names_index = SimpleNamespace(names={}, lock_keys={"00000F0D": "000000C1"})
    hall.name_of = lambda ref, base: "Chamber Key"
    monkeypatch.setattr(locks, "lying", lambda session, key: [
        {"ref": "000000C2", "take": "Chamber Key", "from": "Ayleid Chest", "cell": "00000001",
         "pos": [0, 0, 0]}])
    spot = 1, [392.0, 8.0, 0.0]
    way = ask.way(hall, hall.cur, *spot)
    hall._stash["gates"] = {"00000F0D": {
        "open": False, "at": 5.0, "quests": levers._quests(hall), "lock": "needs a key", "cell": 1,
        "pos": [492.0, 8.0, 0.0], "name": "Metal Door", "doors": [f"{way.steps[0][0].ref:08X}"]}}
    hit = {"type": "MISC", "cell": "00000001", "pos": spot[1]}
    told = []
    monkeypatch.setattr(levers, "lies_behind", lambda session, gate, ref: told.append((gate.ref, ref)))
    vision._lay_way(hall, hall.cur, {**hit, "ref": "000000C3"}, remember=False)
    assert told == [("00000F0D", "000000C3")]  # kept in mind, for when that gate stays shut for good
    vision._lay_way(hall, hall.cur, hit, remember=False)
    assert hit["shut_off"].startswith(
        "by the locked Metal Door in Caverns, and you have nothing that opens it. Its key is Chamber Key. "
        "One lies in the Ayleid Chest 000000C2 in ")
    assert ask.locked_out(hall, hall.cur, *spot, way) is None  # the way there goes through no more doors
    longer = way._replace(steps=way.steps * 3)
    assert ask.locked_out(hall, hall.cur, *spot, longer).ref == "00000F0D"
    monkeypatch.setattr(ask, "way", lambda *_: longer)
    hit = {"type": "MISC", "cell": "00000001", "pos": spot[1]}
    vision._lay_way(hall, hall.cur, hit, remember=False)
    assert "Its key is Chamber Key" in hit["nearer_way"] and hit["doors"] == 3


def test_a_door_that_opened_is_a_way_again(monkeypatch):
    hall = _at_door("Needs a key", monkeypatch)
    levers.unlocked(hall, "000000A1")
    assert levers.doors_off(hall) == set() and "000000A1" not in levers._known(hall)


def test_moving_stair_joins_only_one_unpathed_landing_inside_its_mesh():
    switch = levers.Switch(ROCK.ref, "Symbol", (400.0, 8.0, 0.0), needs=(10, "Ring"))
    gate = ROCK._replace(switches=(switch,), at=(400.0, 8.0, -250.0),
                         stairs=((300, -200, -250), (520, 200, 0)))
    grid, nav, _, known = _cave(gate)
    landing = [6, -2, -180, 1]
    extra = [6, 1, -120, 2]
    room = rooms.Room(np.array([landing, extra]), {0: [0, 1, 2]}, [])
    assert rooms._stairs(gate, grid, room) is None  # ambiguous
    assert rooms._stairs(gate, grid, room._replace(nodes={1: [0], 2: [1]})) is None
    room = room._replace(tiles=np.array([landing, [10, 1, -120, 2]]))
    now = rooms.add(nav, known, {1: room})
    upper, lower = now.cells[1][0].points
    assert upper == grid.pts[0] and lower == (416, -96, -180)
    assert floorroute.part_at(grid, lower) >= 0
    assert 0 in grid.adj[-1] and len(grid.pts) - 1 in grid.adj[0]
