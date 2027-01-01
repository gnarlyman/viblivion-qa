"""Door chains across disconnected floors of an interior (sig_p8: The Blood Feast)."""
from __future__ import annotations

from types import SimpleNamespace

import numpy as np
import pytest
from test_play_nav_plan import doors

from vibqa.play import floorroute, navgrid, quest_spots, session, skills, vision
from vibqa.play import world as atlas
from vibqa.play.nav import ask, near, outside, rooms


def _Grid(pts, edges):
    adj = [[] for _ in pts]
    for a, b in edges:
        adj[a].append(b)
        adj[b].append(a)
    return navgrid.NavGrid(pts=list(pts), adj=adj)


class _Nav:
    def __init__(self, cells):
        self.cells = cells

    def for_cell(self, cell):
        return self.cells.get(cell)


def _door(ref, cell, front, link):
    return atlas._Record(ref, cell, "DOOR", "Door", front, link, (*front, 0.0))


def _world(doors, names):
    return atlas.World({cell: atlas._Cell(name, None, None) for cell, name in names.items()}, {}, doors)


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


def test_out_and_back_in_higher():
    nav, world = _tower()
    steps = doors(nav, world, TOWER, [0, 0, 0], TOWER, (500, 0, 1000))
    assert [s["ref"] for s in steps] == ["000000A1", "000000B2"]
    assert steps[0]["leads_to"] == "Halls" and steps[0]["dist"] == 500


def test_on_the_same_floor_she_walks():
    nav, world = _tower()
    assert doors(nav, world, TOWER, [0, 0, 1000], TOWER, (500, 0, 1000)) == []


def test_any_floor_will_do_for_a_room_or_for_a_stone_that_hangs_in_the_air():
    # rt_shara_08: the way to the Sigil Stone, and to the Corridors of Dark Salvation, led out of the tower.
    nav, world = _tower()
    refs = [[s["ref"] for s in doors(nav, world, HALLS, [0, 0, 0], TOWER, goal)]
            for goal in (None, (0, 0, 5000), (0, 0, 1000))]
    assert refs == [["000000B1"], ["000000B2"], ["000000B2"]]  # to the stone from the floor nearest to it
    assert doors(nav, world, TOWER, [0, 0, 0], TOWER, None) == []  # she is in it
    s = SimpleNamespace(nav=nav, world=world)
    world.atlas.heading = TOWER, None
    assert ask.pending(s, {"cell_id": "00000020", "pos": [0, 0, 0], "cflags": 1})
    assert ask.pending(s, {"cell_id": "00000010", "pos": [0, 0, 0], "cflags": 1}) is None
    assert world.atlas.heading is None


def test_the_door_she_came_through_is_the_one_she_stands_at():
    world = atlas.World(
        {1: atlas._Cell("Tower", None, None), 2: atlas._Cell("Corridors", None, None)}, {},
        [atlas._Record(ref, cell, "DOOR", "Door", (0.0, 0.0, z), link, (0.0, 0.0, z, 0.0))
         for ref, cell, link, z in (
             (10, 1, 11, 0.0), (11, 2, 10, 0.0), (12, 1, 13, 900.0), (13, 2, 12, 900.0))])
    assert world.entered_by("1", "2", [5, 5, 890]) == "0000000D"
    assert world.entered_by("1", "2", [5, 5, 10]) == "0000000B"
    assert world.entered_by("2", "2", [5, 5, 10]) is None  # by a spell or from a save


def test_the_doors_ahead_follow_her_and_end_where_she_wanted_to_be():
    nav, world = _tower()
    session = SimpleNamespace(nav=nav, world=world)
    obs = {"cell_id": "00000010", "pos": [0, 0, 0], "cflags": 1}
    found = ask.by_doors(session, obs, {"ref": "000000A3", "pos": [500, 0, 1000]})
    assert found["via_ref"] == "000000A1"
    assert [d["ref"] for d in ask.pending(session, obs)] == ["000000A1", "000000B2"]
    in_halls = {"cell_id": "00000020", "pos": [10, 0, 0], "cflags": 1}
    assert [d["ref"] for d in ask.pending(session, in_halls)] == ["000000B2"]
    # Driven back into the halls, and down to the ground floor: the same way again (AI-623).
    assert [d["ref"] for d in ask.pending(session, obs)] == ["000000A1", "000000B2"]
    assert ask.pending(session, {"cell_id": "00000010", "pos": [0, 0, 1000], "cflags": 1}) is None
    assert world.atlas.heading is None


def _pool(second=True):
    """A hall whose paths end 1,000 units short of a pool, and catacombs with a door to each of the two."""
    nav = _Nav({TOWER: _Grid([(0, 0, 0), (500, 0, 0)], [(0, 1)]),
                HALLS: _Grid([(0, 0, 0), (900, 0, 0)], [(0, 1)])})
    doors = [_door(0xA1, TOWER, (1550, 0, 0), 0xB1), _door(0xB1, HALLS, (0, 0, 0), 0xA1)]
    if second:
        doors += [_door(0xA2, TOWER, (0, 0, 0), 0xB2), _door(0xB2, HALLS, (900, 0, 0), 0xA2)]
    s = SimpleNamespace(nav=nav, world=_world(doors, {TOWER: "Hall", HALLS: "Catacombs"}))
    return s, {"cell_id": f"{TOWER:08X}", "pos": [1500.0, 0.0, 0.0], "cflags": 1, "mode": 1}


def _pool_floors(*nodes):
    """The hall and the pool are two floors, with these points of the paths on them."""
    rows = [(i, 0, 0.0, 0) for i in range(-1, 10)] + [(i, 0, 0.0, 1) for i in range(20, 26)]
    return rooms.Floors(np.array(rows), dict(enumerate(nodes)))


def test_out_of_a_place_without_paths_by_the_doors():
    # AI-626
    goal, s_obs = [500.0, 0.0, 0.0], [_pool(), _pool(second=False)]
    for s, _ in s_obs:
        floorroute.on_floors(s.nav.for_cell(TOWER), _pool_floors([0, 1]))
    s, obs = s_obs[0]
    out = ask.off_the_paths(s, obs, None, goal)
    assert [d["ref"] for d in out["door_chain"]] == ["000000A1", "000000B2"] and out["via_ref"] == "000000A1"
    assert ask.cut_off(s, obs, goal) is False
    assert ask.off_the_paths(s, obs, None, [1550.0, 0.0, 0.0]) is None  # the door beside her
    catacombs = {**obs, "cell_id": f"{HALLS:08X}", "pos": [0.0, 0.0, 0.0]}
    assert [d["ref"] for d in ask.pending(s, catacombs)] == ["000000B2"]  # and not back to the pool
    assert ask.off_the_paths(s, {**obs, "pos": [600.0, 0.0, 0.0]}, None, goal) is None  # on a path
    s, obs = s_obs[1]
    assert ask.off_the_paths(s, obs, None, goal) is None and ask.cut_off(s, obs, goal)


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


def test_the_way_out_keeps_to_the_part_she_stands_on_and_out_of_private_rooms():
    nav, world = _sewer()
    world.atlas.walk_on(nav)
    way = world.atlas.reach(1, HERE).out(world._open_air)
    assert [rec.ref for rec, _ in way.steps] == [10, 12, 14] and way.out == 15
    assert world.way_out("1", HERE) == "0000000A"  # and not the door behind the wall, which is nearer
    assert world.way_out("1", HERE, {"0000000A"}) == "00000014"
    # The one to the street stands in the air (AI-917): then rather through somebody's rooms.
    for down in (True, False):
        nav, world = _sewer()
        world.part([outside.Island(0x3C, frozenset({15}), outside._tiles([(0.0, 0.0, 0.0)]), down)])
        world.atlas.walk_on(nav)
        assert world.way_out("1", HERE) == "00000014"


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
    # Under the open sky they failed from one side: Veyrala swam before the cave, and was sent away from it.
    skills.world_memory(s).stuck_outdoors["0000000A"] = [7, 7]
    assert not vision.no_go(s, s.cur) and vision.no_go(s, {**s.cur, "cell_id": "0x00000007"}) == {"0000000A"}
    skills.reached(s, "0000000A")
    assert not s.stuck_targets and not skills.world_memory(s).stuck_outdoors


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


def test_a_room_without_a_name_is_looked_for_where_the_quest_goes_on_in_here(monkeypatch):
    # batch1_neutral_152: "Torture Chamber", in the House of Dementia. She took the door to the Palace Grounds
    nav, world = _sewer()
    s = SimpleNamespace(nav=nav, world=world, new_game=True, stuck_targets={}, name_of=lambda *a: "",
                        saved_stats=None, cur={"cell_id": "0x00000001", "pos": HERE, "yaw": 0.0, "cflags": 1,
                                               "mode": 1, "nearby": []})
    here, there = ({"name": "The Lady of Paranoia", "type": "SPOT", "static": True, "ref": "00000099",
                    "cell": f"0000000{n}", "pos": HERE} for n in (1, 4))
    monkeypatch.setattr(quest_spots, "rows", lambda session, term="", among=quest_spots.waiting: (
        [here, there] if among is quest_spots.aiming and not term else []))
    monkeypatch.setattr(quest_spots, "silent", lambda session, title: None)
    out = session.PlaySession._skill_for(s, {"type": "survey", "query": "Torture Chamber"})()
    assert out["count"] == 0 and "The Lady of Paranoia goes on in this same building" in out["hint"]
    assert s.survey[0]["ref"] == "00000099" and len(s.survey) > 1
    # batch1_knight_156 ended with an error: in a fight the options are shown again as they are.
    assert all("can_approach" in h for h in s.survey) and len(vision.compact(s.survey)) == len(s.survey)
    assert [h["i"] for h in s.survey] == list(range(len(s.survey)))
    monkeypatch.setattr(quest_spots, "silent", lambda session, title: "leave it")
    out = session.PlaySession._skill_for(s, {"type": "survey", "query": "Torture Chamber"})()
    assert "ways out of this place instead" in out["hint"]


def test_the_doors_ahead_are_forgotten_outside():
    nav, world = _sewer()
    s = SimpleNamespace(nav=nav, world=world)
    world.atlas.heading = 4, None
    assert ask.pending(s, {"cell_id": "0x1", "pos": HERE, "cflags": 1})
    assert ask.pending(s, {"cell_id": "0x4", "pos": HERE, "cflags": 0}) is None
    assert world.atlas.heading is None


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


def test_a_drop_off_a_ledge_comes_after_every_way_through_doors():
    nav, world = _tower()
    nav.cells[TOWER].drops = {3: 1}  # from the upper floor down to the ground
    down = [0, 0, 1000], TOWER, (500, 0, 0)
    assert [s["ref"] for s in doors(nav, world, TOWER, *down)] == ["000000A2", "000000B1"]
    game = SimpleNamespace(new_game=True, nav=nav, world=world, cur={
        "cell_id": "00000010", "pos": down[0], "cflags": 1})
    grid = SimpleNamespace(drops={3: 1}, descent=lambda *_: [], off_ledge=lambda *_: ["over it"],
                           route=lambda *_, **__: [["paths"], down[2]])
    assert near.path(game, grid, game.cur, down[2]) == ([["paths"]], frozenset(), False)
    names = {TOWER: "Tower", HALLS: "Halls", 0x30: "Top"}
    world = game.world = _world([d for d in world._by_ref.values() if d.ref != 0xA2], names)
    assert doors(nav, world, TOWER, *down) == []  # the walk itself leads there
    assert near.path(game, grid, game.cur, down[2]) == (["over it"], frozenset(), True)
    assert doors(nav, world, TOWER, [0, 0, 0], TOWER, (500, 0, 1000)) is None  # and not back up


def test_a_thing_behind_the_wall_is_reached_through_the_door_to_its_room():
    """The Suspicious Letter lies in a room with one door, which leads into the same cell. In 24 sessions it
    was looked for at the wall, 70 units away, and given up (AI-821)."""
    paths = _Grid([(0, 0, 0), (0, 200, 0), (200, 0, 0), (200, 200, 0)], [(0, 1), (2, 3)])
    doors = [_door(0xF1, TOWER, (0, 200, 0), 0xF2), _door(0xF2, TOWER, (200, 200, 0), 0xF1)]
    s = SimpleNamespace(new_game=True, nav=_Nav({TOWER: paths}), world=_world(doors, {TOWER: "Barracks"}))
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


def test_out_by_the_door_that_has_a_path_to_the_goal():
    """batch1_knight_059 went out by the door beside her and into Lake Rumare (AI-852)."""
    assert vision.survey(_lake(), "Stone Chest")[0]["getting_there"]["ref"] == "00000016"


def _told(s, **more):
    """What the search says of the way to the chest, which the game lists already."""
    hit = {"ref": "00000063", "type": "CONT", "name": "Stone Chest", "pos": [12000.0, 0.0, 0.0],
           "static": False, **more}
    vision._lay_way(s, s.cur, hit, remember=True)
    return hit


def test_through_the_cave_to_a_chest_that_the_game_lists_already():
    s = _lake()
    s.cur.update(cell_id="0x0000000A", cflags=0)
    assert _told(s)["getting_there"]["ref"] == "00000015"
    # and inside, where the chest comes from the game data, on to the other door
    s.cur.update(cell_id="0x00000001", cflags=1)
    assert _told(s, static=True, cell="0000000C")["getting_there"]["ref"] == "00000016"


def test_round_by_the_cave_when_there_is_water_between():
    """The replay of AI-852 began 3,200 units from the cave, and she swam to the foot of a cliff."""
    for joined, door in ((False, "00000015"), (True, None)):
        s = _lake(joined)
        s.cur.update(cell_id="0x0000000A", cflags=0, pos=[500.0, 0.0, 0.0])
        assert _told(s).get("getting_there", {}).get("ref") == door


def test_of_things_with_one_name_the_one_with_a_way_comes_first():
    def door(ref, name, **more):
        return {"ref": ref, "type": "DOOR", "name": name, **more}

    hits = [door("1", "Portal", no_way="x"), door("2", "Shrine", no_way="x"), door("3", "Well"),
            door("4", "Shrine", route_length=900), door("5", "Shrine", route_length=300)]
    assert [h["ref"] for h in vision._best_first(hits)] == ["1", "5", "3", "4", "2"]
