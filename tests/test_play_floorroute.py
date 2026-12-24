"""Door chains across disconnected floors of an interior (sig_p8: The Blood Feast)."""
from __future__ import annotations

from types import SimpleNamespace

import pytest

from vibqa.play import floorroute, session, skills, vision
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
    assert floorroute.pending(session, upper) is None
    assert session._floor_route is None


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
