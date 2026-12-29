"""Door chains across disconnected floors of an interior (sig_p8: The Blood Feast)."""
from __future__ import annotations

import math
from types import SimpleNamespace

import pytest

from vibqa.play import floorroute, navgrid, session, skills, vision
from vibqa.play import world as atlas


class _Grid:
    def __init__(self, pts, edges):
        self.pts = pts
        self.adj = [[] for _ in pts]
        for a, b in edges:
            self.adj[a].append(b)
            self.adj[b].append(a)


class _Nav:
    def __init__(self, cells):
        self.cells = cells

    def for_cell(self, cell):
        return self.cells.get(cell)


def _door(ref, cell, front, link):
    return SimpleNamespace(ref=ref, cell=cell, pos=front, approach=(*front, 0.0), link=link, kind="DOOR")


def _world(doors, names):
    by_ref = {d.ref: d for d in doors}
    return SimpleNamespace(_by_ref=by_ref, _cell_name=lambda c: names.get(c, ""))


TOWER, HALLS = 0x10, 0x20


def _tower():
    # Tower: ground floor (nodes 0-1) and an upper floor (2-3) with no edge between them.
    tower = _Grid([(0, 0, 0), (500, 0, 0), (0, 0, 1000), (500, 0, 1000)], [(0, 1), (2, 3)])
    # Halls: one ramp from low to high.
    halls = _Grid([(0, 0, 0), (300, 0, 500), (600, 0, 1000)], [(0, 1), (1, 2)])
    doors = [
        _door(0xA1, TOWER, (500, 0, 0), 0xB1),  # tower ground -> halls low
        _door(0xB1, HALLS, (0, 0, 0), 0xA1),
        _door(0xB2, HALLS, (600, 0, 1000), 0xA2),  # halls high -> tower upper
        _door(0xA2, TOWER, (0, 0, 1000), 0xB2),
        _door(0xA3, TOWER, (500, 0, 1000), 0xC1),  # the goal door on the upper floor
        _door(0xC1, 0x30, (0, 0, 0), 0xA3),
    ]
    nav = _Nav({TOWER: tower, HALLS: halls})
    world = _world(doors, {TOWER: "Tower", HALLS: "Halls", 0x30: "Top"})
    return nav, world


def test_chain_goes_out_and_back_in_higher():
    nav, world = _tower()
    steps = floorroute.chain(nav, world, TOWER, [0, 0, 0], TOWER, (500, 0, 1000))
    assert [s["ref"] for s in steps] == ["000000A1", "000000B2"]
    assert steps[0]["leads_to"] == "Halls" and steps[0]["dist"] == 500


def test_same_floor_needs_no_chain():
    nav, world = _tower()
    assert floorroute.chain(nav, world, TOWER, [0, 0, 1000], TOWER, (500, 0, 1000)) is None


def test_any_floor_will_do_for_a_room_or_for_a_stone_that_hangs_in_the_air():
    # rt_shara_08: the way to the Sigil Stone, and to the Corridors of Dark Salvation, led out of the tower.
    nav, world = _tower()
    refs = [[s["ref"] for s in floorroute.chain(nav, world, HALLS, [0, 0, 0], TOWER, goal)]
            for goal in (None, (0, 0, 5000), (0, 0, 1000))]
    assert refs == [["000000B1"], ["000000B1"], ["000000B2"]]
    assert floorroute.chain(nav, world, TOWER, [0, 0, 0], TOWER, None) is None  # she is in it
    s = SimpleNamespace(nav=nav, world=world, _floor_route={
        "steps": [{"ref": "000000B1", "leads_to": "Tower"}], "at": 0, "goal": (TOWER, None)})
    assert floorroute.pending(s, {"cell_id": "00000020", "pos": [0, 0, 0]})
    assert floorroute.pending(s, {"cell_id": "00000010", "pos": [0, 0, 0]}) is None and not s._floor_route


def test_the_door_she_came_through_is_the_one_she_stands_at():
    world = atlas.World(
        {1: atlas._Cell("Tower", None, None), 2: atlas._Cell("Corridors", None, None)}, {},
        [atlas._Record(ref, cell, "DOOR", "Door", (0.0, 0.0, z), link, (0.0, 0.0, z, 0.0))
         for ref, cell, link, z in (
             (10, 1, 11, 0.0), (11, 2, 10, 0.0), (12, 1, 13, 900.0), (13, 2, 12, 900.0))])
    assert world.entered_by("1", "2", [5, 5, 890]) == "0000000D"
    assert world.entered_by("1", "2", [5, 5, 10]) == "0000000B"
    assert world.entered_by("2", "2", [5, 5, 10]) is None  # by a spell or from a save


def test_pending_follows_progress_and_clears_on_arrival():
    nav, world = _tower()
    session = SimpleNamespace(nav=nav, world=world)
    obs = {"cell_id": "00000010", "pos": [0, 0, 0]}
    found = floorroute.for_target(session, obs, {"ref": "000000A3", "pos": [500, 0, 1000]})
    assert found["via_ref"] == "000000A1"
    assert [d["ref"] for d in floorroute.pending(session, obs)] == ["000000A1", "000000B2"]
    in_halls = {"cell_id": "00000020", "pos": [10, 0, 0]}
    assert [d["ref"] for d in floorroute.pending(session, in_halls)] == ["000000B2"]
    upper = {"cell_id": "00000010", "pos": [0, 0, 1000]}
    # Driven back into the halls, and down to the ground floor: the same way again (AI-623).
    assert session._floor_route["at"] == 1
    assert [d["ref"] for d in floorroute.pending(session, obs)] == ["000000A1", "000000B2"]
    assert floorroute.pending(session, upper) is None
    assert session._floor_route is None


def _pool(second=True):
    """A hall whose paths end 1,000 units short of a pool, and catacombs with a door to each of the two."""
    nav = _Nav({TOWER: _Grid([(0, 0, 0), (500, 0, 0)], [(0, 1)]),
                HALLS: _Grid([(0, 0, 0), (900, 0, 0)], [(0, 1)])})
    doors = [_door(0xA1, TOWER, (1550, 0, 0), 0xB1), _door(0xB1, HALLS, (0, 0, 0), 0xA1)]
    if second:
        doors += [_door(0xA2, TOWER, (0, 0, 0), 0xB2), _door(0xB2, HALLS, (900, 0, 0), 0xA2)]
    s = SimpleNamespace(nav=nav, world=_world(doors, {TOWER: "Hall", HALLS: "Catacombs"}))
    return s, {"cell_id": f"{TOWER:08X}", "pos": [1500.0, 0.0, 0.0], "cflags": 1, "mode": 1}


def test_out_of_a_place_without_paths_by_the_doors_once_the_walk_has_failed():
    # AI-626
    goal = [500.0, 0.0, 0.0]
    s, obs = _pool()
    assert floorroute.pocket(s, obs, None, goal) is None  # nothing has failed yet
    out = floorroute.pocket(s, obs, None, goal, stuck=True)
    assert [d["ref"] for d in out["door_chain"]] == ["000000A1", "000000B2"] and out["via_ref"] == "000000A1"
    assert floorroute.pocket(s, obs, None, goal)["via_ref"] == "000000A1"  # asked before a walk
    assert floorroute.pocket(s, obs, None, [1550.0, 0.0, 0.0]) is None  # the door beside her
    catacombs = {**obs, "cell_id": f"{HALLS:08X}", "pos": [0.0, 0.0, 0.0]}
    assert [d["ref"] for d in floorroute.pending(s, catacombs)] == ["000000B2"]  # and not back to the pool

    s, obs = _pool()
    on_path = {**obs, "pos": [600.0, 0.0, 0.0]}
    assert floorroute.pocket(s, on_path, None, goal, stuck=True) is None
    s, obs = _pool(second=False)
    assert floorroute.pocket(s, obs, None, goal, stuck=True) is None  # no way round: she may walk again
    assert floorroute.pocket(s, obs, None, goal) is None and floorroute.cut_off(s, obs, goal) is False


def test_a_dead_end_that_one_has_found_is_known_to_all(tmp_path):
    goal = [500.0, 0.0, 0.0]
    finder, obs = _pool()
    finder.dir = tmp_path / "shara_01"
    assert floorroute.pocket(finder, obs, None, goal, stuck=True)["via_ref"] == "000000A1"
    other, obs = _pool()  # paths of her own: nothing is shared but the file
    other.dir = tmp_path / "mazgra_01"
    assert floorroute.pocket(other, obs, None, goal)["via_ref"] == "000000A1"
    rows = (tmp_path / "_places" / "dead_ends.jsonl").read_text(encoding="utf-8").splitlines()
    assert len(rows) == 1 and '"by": "shara_01"' in rows[0]


def _sewer():
    """The Elven Garden Sewers: two parts with a wall between them, and the public exit on the other one."""
    def door(ref, cell, link, x, y=0.0):
        return atlas._Record(ref, cell, "DOOR", "Door", (x, y, 0.0), link, (x, y, 0.0, 0.0))

    def paths(edges, *xs):
        return _Grid([(x, 0.0, 0.0) for x in xs], edges)

    cells = {1: atlas._Cell("Garden Sewers", None, None), 2: atlas._Cell("Waterworks", None, None),
             3: atlas._Cell("Ules' Basement", None, None), 4: atlas._Cell("Garden District", 0x3C, (0, 0)),
             5: atlas._Cell("Market District", 0x3D, (0, 0))}
    doors = [door(10, 1, 11, 2000.0), door(11, 2, 10, 0.0),  # south part and Waterworks
             door(12, 2, 13, 1000.0), door(13, 1, 12, 0.0),  # Waterworks and north part
             door(14, 1, 15, -900.0), door(15, 4, 14, 0.0),  # north part and the street
             door(20, 1, 21, 1100.0), door(21, 3, 20, 0.0),  # south part and somebody's basement
             door(22, 3, 23, 100.0), door(23, 4, 22, 500.0),
             door(30, 1, 31, 1500.0, 900.0), door(31, 5, 30, 0.0)]  # behind a wall, far from any path
    world = atlas.World(cells, {0x3C: "Garden", 0x3D: "Market"}, doors, owners={"00000003": [7, 0]})
    garden = paths([(0, 1), (2, 3)], -900.0, 0.0, 1000.0, 2000.0)
    return _Nav({1: garden, 2: paths([(0, 1)], 0.0, 1000.0), 3: paths([(0, 1)], 0.0, 100.0)}), world


HERE = [1000.0, 0.0, 0.0]


def _refs(ways):
    return [[int(s["ref"], 16) for s in steps] for _, steps, _ in ways]


def test_the_ways_out_keep_to_the_part_she_stands_on_and_out_of_private_rooms():
    nav, world = _sewer()
    ways = floorroute.ways_out(nav, world, 1, HERE)
    assert _refs(ways) == [[10, 12, 14], [20, 22]]  # and none through the door behind the wall
    assert ways[0][2].ref == 14
    assert _refs(floorroute.ways_out(nav, world, 1, HERE, {"0000000A"})) == [[20, 22]]
    assert floorroute.ways_out(nav, world, 1, [9000.0, 0.0, 0.0]) == []  # off every path: no answer
    # The one to the street stands in the air (AI-917): then rather through somebody's rooms.
    world._on_island, world._islands = {15: 0}, {0: SimpleNamespace(down=True)}
    assert _refs(floorroute.ways_out(nav, world, 1, HERE))[0] == [20, 22]
    world._islands[0].down = False  # and never where nothing leads down
    assert _refs(floorroute.ways_out(nav, world, 1, HERE)) == [[20, 22]]


@pytest.mark.parametrize("query,chain", [("street sign", ["0000000A", "0000000C", "0000000E"]),
                                         ("exits", ["0000000A", "0000000C"])])
def test_a_survey_leads_round_through_the_other_doors(monkeypatch, query, chain):
    """shara_after_012 walked into the wall before the exit three times."""
    nav, world = _sewer()
    world._by_name["street sign"].append(atlas._Record(99, 4, "ACTI", "Street Sign", (50.0, 0.0, 0.0)))
    s = SimpleNamespace(nav=nav, world=world, new_game=True, stuck_targets={}, name_of=lambda *a: "", cur={
        "cell_id": "0x00000001", "pos": HERE, "yaw": 0.0, "cflags": 1, "mode": 1, "nearby": []})
    row = next(h for h in vision.survey(s, query) if h["ref"] in ("00000063", "0000000E"))
    assert row["door_chain"] == chain and row["getting_there"]["ref"] == "0000000A"
    first = vision.survey(s, "exits")[0]
    assert first["ref"] == "0000000A" and "outside" in first["note"]  # 20 leads to private rooms
    s.stuck_targets = {"0000000A": 2}  # two walks there failed
    assert vision.no_go(s, s.cur) == {"0000000A"}


def test_the_way_outside_is_in_the_list_however_many_doors_are_nearer():
    """Castle Skingrad has eight nearer than that one, and rt_shara_52 stayed in there (AI-708)."""
    nav, world = _sewer()
    more = [r for n in range(40, 58, 2) for r in (
        atlas._Record(n, 1, "DOOR", "Door", (1000.0, n, 0.0), n + 1, (1000.0, 0.0, 0.0, 0.0)),
        atlas._Record(n + 1, 3, "DOOR", "Door", (0.0, 9.0, 0.0), n, (0.0, 0.0, 0.0, 0.0)))]
    rows = [r for rows in world._by_name.values() for r in rows]
    world = atlas.World(world._cells, world._worlds, [*rows, *more], owners={"00000003": [7, 0]})
    s = SimpleNamespace(nav=nav, world=world, new_game=True, stuck_targets={}, name_of=lambda *a: "", cur={
        "cell_id": "0x00000001", "pos": HERE, "yaw": 0.0, "cflags": 1, "mode": 1, "nearby": []})
    assert "0000000A" not in {d["ref"] for d in world.exits("1", HERE, None, 8)}
    found = vision.survey(s, "exits")
    assert found[0]["ref"] == "0000000A" and "outside" in found[0]["note"] and len(found) == 8


def test_a_search_indoors_that_finds_nothing_shows_the_ways_out():
    # shara_after_024 m14: "Castle Gatehouse", in the passage below it
    nav, world = _sewer()
    s = SimpleNamespace(nav=nav, world=world, new_game=True, stuck_targets={}, name_of=lambda *a: "",
                        saved_stats=None, cur={"cell_id": "0x00000001", "pos": HERE, "yaw": 0.0, "cflags": 1,
                                               "mode": 1, "nearby": []})
    out = session.PlaySession._skill_for(s, {"type": "survey", "query": "Castle Gatehouse"})()
    assert out["count"] == 0 and "ways out" in out["hint"] and s.survey_query == "exits"
    assert {"0000000A", "00000014"} <= {h["ref"] for h in s.survey}
    s.area_history = ["00000002", "00000001"]  # in through 10: that one comes last
    out = session.PlaySession._skill_for(s, {"type": "survey", "query": "Castle Gatehouse"})()
    assert s.survey[-1]["back_to_previous"] and [h["i"] for h in s.survey] == list(range(len(s.survey)))
    out = session.PlaySession._skill_for(s, {"type": "survey", "query": "enemy"})()
    assert not s.survey and "ways out" not in out["hint"]
    s.cur["cflags"] = 0
    assert vision.ways_instead(s, "Castle Gatehouse") == []


def test_the_doors_ahead_are_forgotten_outside():
    nav, world = _sewer()
    s = SimpleNamespace(nav=nav, world=world, _floor_route={
        "steps": [{"ref": "0000000A", "leads_to": "Waterworks"}], "at": 0, "goal": (4, None)})
    assert floorroute.pending(s, {"cell_id": "0x1", "pos": HERE, "cflags": 1})
    assert floorroute.pending(s, {"cell_id": "0x4", "pos": HERE, "cflags": 0}) is None
    assert s._floor_route is None


def test_a_door_named_before_a_fall_is_not_walked_to_from_below(monkeypatch):
    # shara_after_044 looked for the commander from the upper floor and fell into the pit. Three more walks to
    # the same door ended at the wall under it.
    nav, world = _tower()
    walks = []
    monkeypatch.setattr(vision.skills, "travel", lambda *a, **k: walks.append(a) or {"outcome": "arrived"})
    door = {"type": "DOOR", "ref": "000000A3", "pos": [500, 0, 1000]}
    hit = {"can_approach": True, "static": True, "type": "SPAWN", "name": "Commander", "getting_there": door}
    s = SimpleNamespace(nav=nav, world=world, cur={
        "cell_id": "00000010", "pos": [0, 0, 1000], "cflags": 1, "nearby": []})
    assert vision.approach(s, hit)["outcome"] == "arrived" and len(walks) == 1
    s.cur["pos"] = [0, 0, 0]
    out = vision.approach(s, hit)
    assert out["outcome"] == "wrong_floor" and out["via_ref"] == "000000A1" and len(walks) == 1


def test_a_drop_off_a_ledge_comes_after_every_way_through_doors(monkeypatch):
    nav, world = _tower()
    monkeypatch.setattr(world, "_cells", {}, raising=False)
    nav.cells[TOWER].drops = {3: 1}  # from the upper floor down to the ground
    down = [0, 0, 1000], TOWER, (500, 0, 0)
    assert [s["ref"] for s in floorroute.chain(nav, world, TOWER, *down)] == ["000000A2", "000000B1"]
    game = SimpleNamespace(new_game=True, nav=nav, world=world, cur={"cell_id": "00000010"})
    grid = SimpleNamespace(drops={3: 1}, descent=lambda *_: [], off_ledge=lambda *_: ["over it"])
    assert skills._descent(game, grid, down[0], down[2], []) == []
    del world._by_ref[0xA2]  # no door there any more
    world = game.world = SimpleNamespace(_by_ref=world._by_ref, _cell_name=world._cell_name)
    assert floorroute.chain(nav, world, TOWER, *down) == []  # the walk itself leads there
    assert skills._descent(game, grid, down[0], down[2], []) == ["over it"]
    assert floorroute.chain(nav, world, TOWER, [0, 0, 0], TOWER, (500, 0, 1000)) is None  # and not back up


def _two_paths(gap: float = 200.0, rise: float = 0.0, ends: bool = True) -> navgrid.NavGrid:
    far = 1000.0 + gap
    pts = [(0.0, 0.0, 0.0), (500.0, 0.0, 0.0), (1000.0, 0.0, 0.0),
           (far, 0.0, rise), (far + 500.0, 0.0, rise), (far, 900.0, rise)]
    adj = [[1], [0, 2], [1], [4], [3, 5], [4]] if ends else [[1, 2], [0, 2], [1, 0], [4, 5], [3, 5], [4, 3]]
    return navgrid.NavGrid(pts=pts, adj=adj)


def _land(clear: bool = True, floor: float = 0.0) -> SimpleNamespace:
    return SimpleNamespace(clear=lambda *_: clear, height=lambda *_: floor)


def test_paths_that_end_before_one_another_are_linked_and_the_link_can_go_again():
    grid = _two_paths()
    floorroute.close_gaps(grid, 1, _land())
    assert 3 in grid.adj[2] and 2 in grid.adj[3] and grid.risk[2, 3] == floorroute.GAP_PRICE
    assert len(set(floorroute._parts(grid))) == 1
    way = [p[0] for p in grid.route([0.0, 0.0, 0.0], [1700.0, 0.0, 0.0], off_factor=8.0)]
    assert way[:5] == [0.0, 500.0, 1000.0, 1200.0, 1700.0]
    assert grid.block([1000.0, 0.0, 0.0], [1200.0, 0.0, 0.0])  # she was stopped on it
    floorroute.close_gaps(grid, 1, _land())
    assert 3 not in grid.adj[2]


@pytest.mark.parametrize(("grid", "land"), [
    (_two_paths(), _land(clear=False)),  # a cliff between them
    (_two_paths(), _land(floor=500.0)),  # a bridge, or a cave under the land
    (_two_paths(gap=1500.0), _land()), (_two_paths(rise=190.0), _land()),
    (_two_paths(ends=False), _land()),  # two paths that pass each other by: left out on purpose
    (_two_paths(), None)])
def test_no_link_where_nobody_can_tell_that_one_can_walk(grid, land):
    floorroute.close_gaps(grid, 1, land)
    assert not grid.gaps


def test_no_link_through_a_great_gate(monkeypatch):
    grid = _two_paths()
    gate = SimpleNamespace(points=[(1100.0, 0.0, 0.0)], facing=math.radians(90))
    monkeypatch.setitem(floorroute._CACHE, ("walls", id(grid)), (grid, (gate,)))
    floorroute.close_gaps(grid, 1, _land())
    assert not grid.gaps


def test_a_thing_behind_the_wall_is_reached_through_the_door_to_its_room():
    """The Suspicious Letter lies in a room with one door, which leads into the same cell. In 24 sessions it
    was looked for at the wall, 70 units away, and given up (AI-821)."""
    rooms = _Grid([(0, 0, 0), (0, 200, 0), (200, 0, 0), (200, 200, 0)], [(0, 1), (2, 3)])
    doors = [_door(0xF1, TOWER, (0, 200, 0), 0xF2), _door(0xF2, TOWER, (200, 200, 0), 0xF1)]
    s = SimpleNamespace(new_game=True, nav=_Nav({TOWER: rooms}), world=_world(doors, {TOWER: "Barracks"}))
    letter = {"ref": "000000D1", "type": "BOOK", "pos": [130, 0, 80]}
    here = {"cell_id": "00000010", "pos": [60, 0, 0], "cflags": 1}
    assert skills._behind_the_wall(s, {**here, "pos": [190, 90, 0]}, letter["ref"], letter) is None  # in it
    found = [skills._behind_the_wall(s, here, letter["ref"], letter) for _ in range(3)]
    assert [f and f["via_ref"] for f in found] == ["000000F1", "000000F1", None]  # then it is given up
    s.new_game = False
    assert skills._behind_the_wall(s, here, "000000D2", letter) is None


def _lake(joined=False):
    """Wellspring Cave: a door on each side of a lake, and a chest near the far one."""
    def door(ref, cell, link, x):
        return atlas._Record(ref, cell, "DOOR", "Wood Door", (x, 0.0, 0.0), link, (x, 0.0, 0.0, 0.0))

    cells = {1: atlas._Cell("Cave", None, None), **{
        10 + n: atlas._Cell("", 0x3C, (n, 0)) for n in range(4)}}
    world = atlas.World(cells, {0x3C: "Tamriel"}, [
        door(20, 1, 21, 0.0), door(21, 10, 20, 0.0), door(22, 1, 23, 9000.0), door(23, 12, 22, 10000.0),
        atlas._Record(99, 12, "CONT", "Stone Chest", (12000.0, 0.0, 0.0))])
    cave = navgrid.NavGrid(pts=[(500.0 * n, 0.0, 0.0) for n in range(19)],
                           adj=[[m for m in (n - 1, n + 1) if 0 <= m < 19] for n in range(19)])
    land = [(0.0, 0.0, 0.0), (500.0, 0.0, 0.0), (10000.0, 0.0, 0.0), (11000.0, 0.0, 0.0), (12000.0, 0.0, 0.0)]
    nav = navgrid.NavGrid(pts=land, adj=[[1], [0, *[2] * joined], [3, *[1] * joined], [2, 4], [3]],
                          primary=0x3C, interiors={1: cave})
    return SimpleNamespace(nav=nav, world=world, new_game=True, stuck_targets={}, name_of=lambda *a: "", cur={
        "cell_id": "0x00000001", "pos": [0.0, 0.0, 0.0], "yaw": 0.0, "cflags": 1, "mode": 1, "nearby": []})


@pytest.mark.parametrize("joined,door", [(False, "00000016"), (True, "00000014")])
def test_out_by_the_door_that_has_a_path_to_the_goal(joined, door):
    """batch1_knight_059 went out by the door beside her and into Lake Rumare (AI-852)."""
    assert vision.survey(_lake(joined), "Stone Chest")[0]["getting_there"]["ref"] == door


@pytest.mark.parametrize("kind,through", [("CONT", True), ("NPC_", False)])
def test_through_the_cave_to_a_chest_that_the_game_lists_already(monkeypatch, kind, through):
    s = _lake()
    monkeypatch.setattr(vision.P, "nearby_raw", lambda obs: [{
        "ref": "00000015", "type": "DOOR", "name": "Wood Door", "pos": [0.0, 0.0, 0.0], "dist": 0.0}])
    s.cur.update(cell_id="0x0000000A", cflags=0)
    hit = {"ref": "00000063", "type": kind, "name": "Stone Chest", "pos": [12000.0, 0.0, 0.0],
           "static": False}
    vision._interior_detour(s, hit, "stone chest")
    assert (hit.get("getting_there", {}).get("ref") == "00000015") is through
    if through:  # and inside, where the chest comes from the game data, on to the other door
        s.survey = [hit]
        s.cur.update(cell_id="0x00000001", cflags=1)
        monkeypatch.setattr(vision.P, "nearby_raw", lambda obs: [])
        inside = {**hit, "static": True, "cell": "0000000C"}
        del inside["getting_there"], inside["_interior_detour"]
        vision._interior_detour(s, inside, "stone chest")
        assert inside["getting_there"]["ref"] == "00000016"


@pytest.mark.parametrize("floor,door", [(-900.0, "00000015"), (50.0, None)])
def test_round_by_the_cave_when_there_is_water_between(monkeypatch, floor, door):
    """The replay of AI-852 began 3,200 units from the cave, and she swam to the foot of a cliff."""
    s = _lake()
    monkeypatch.setattr(vision.P, "nearby_raw", lambda obs: [])
    s.ground = SimpleNamespace(height=lambda world, x, y: floor if 2000 < x < 8000 else 50.0)
    s.cur.update(cell_id="0x0000000A", cflags=0, pos=[500.0, 0.0, 0.0])
    hit = {"ref": "00000063", "type": "CONT", "name": "Stone Chest", "pos": [12000.0, 0.0, 0.0],
           "static": False}
    vision._interior_detour(s, hit, "stone chest")
    assert hit.get("getting_there", {}).get("ref") == door


@pytest.mark.parametrize("at, goal, plane, blocked", [
    (0.0, 10000.0, True, True), (0.0, 650.0, True, False),
    (0.0, 10000.0, False, False),  # in the open country many a door without a path was reached all the same
    (10900.0, 11000.0, True, False),  # it is right there
    (50000.0, 10000.0, True, False)])  # she stands off the map, which says nothing about the door
def test_a_door_beyond_a_broken_bridge(at, goal, plane, blocked):
    """batch1_good_065 went to the tower door over the gap, and fell into the lava (AI-854)."""
    s = _lake()
    space, doors = (True, 0x3C), [s.world._by_ref[ref] for ref in (21, 23)]
    s.world = SimpleNamespace(plane=lambda cell: 0x3C if plane else None, _space=lambda cell: space,
                              _edges={space: [((False, 1), door) for door in doors]})
    obs = {"cell_id": "0x0000000A", "pos": [at, 0.0, 0.0]}
    assert vision._no_path(s, obs, [goal, 0.0, 0.0]) is blocked


def test_of_doors_with_one_name_the_one_with_a_way_comes_first():
    def door(ref, name, **more):
        return {"ref": ref, "type": "DOOR", "name": name, **more}

    hits = [door("1", "Portal", no_way="x"), door("2", "Shrine", no_way="x"), door("3", "Well"),
            door("4", "Shrine")]
    assert [h["ref"] for h in vision._with_a_way_first(hits)] == ["1", "4", "3", "2"]
