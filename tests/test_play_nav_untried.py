"""What is left to try in a plane of Oblivion or a cave, and which quest has brought her there."""

from types import SimpleNamespace as NS

import pytest

from vibqa.play import afoot, levers, navgrid, onward, quest_log, quest_spots, revisits, skills, told, vision
from vibqa.play import world as W
from vibqa.play.nav import ask, untried

CITY, PLANE, TOWER, CAVE, DEEP, HOUSE = 1, 2, 3, 4, 5, 6
GATE, BACK = 0x10, 0x11
QUEST = "Allies for Bruma"


def _pair(ref, a, at, b, inner, name="Door"):
    """A door from the one place to the other and its partner."""
    return [W._Record(ref, a, "DOOR", name, at, ref + 1, (*at, 0.0)),
            W._Record(ref + 1, b, "DOOR", name, inner, ref, (*inner, 0.0))]


@pytest.fixture
def plan():
    """Behind the gate lie a cave with a deeper hall, and a tower: below two doors, above a third one that
    leads out onto a ledge of the plane."""
    cells = {CITY: W._Cell("", 0x3C, (0, 0)), PLANE: W._Cell("Wastes", 0x9E, (0, 0), burns=True),
             TOWER: W._Cell("Tower", None, None), CAVE: W._Cell("Cave", None, None),
             DEEP: W._Cell("Deep Hall", None, None), HOUSE: W._Cell("House", None, None)}
    world = W.World(cells, {0x3C: "Tamriel", 0x9E: "Oblivion"}, [
        *_pair(GATE, CITY, (0.0, 0.0, 0.0), PLANE, (0.0, 0.0, 0.0), "Oblivion Gate"),
        *_pair(0x20, PLANE, (500.0, 0.0, 0.0), CAVE, (0.0, 0.0, 0.0)),
        *_pair(0x30, CAVE, (900.0, 0.0, 0.0), DEEP, (0.0, 0.0, 0.0)),
        *_pair(0x40, PLANE, (2000.0, 0.0, 0.0), TOWER, (0.0, 0.0, 0.0)),
        *_pair(0x42, PLANE, (3000.0, 0.0, 0.0), TOWER, (300.0, 0.0, 0.0)),
        *_pair(0x44, PLANE, (2000.0, 0.0, 2000.0), TOWER, (0.0, 0.0, 2000.0)),
        *_pair(0x50, CITY, (900.0, 0.0, 0.0), HOUSE, (0.0, 0.0, 0.0))])

    def line(z, n, step):
        return [(step * k, 0.0, z) for k in range(n)]

    def grid(*lines):
        points, links = [], []
        for row in lines:
            first = len(points)
            points += row
            links += [[first + m for m in (k - 1, k + 1) if 0 <= m < len(row)] for k in range(len(row))]
        return navgrid.NavGrid(points, links)

    rooms = {TOWER: grid(line(0.0, 4, 100.0), line(2000.0, 4, 100.0)), CAVE: grid(line(0.0, 10, 100.0)),
             DEEP: grid(line(0.0, 3, 100.0)), HOUSE: grid(line(0.0, 3, 100.0))}
    lands = {0x9E: grid(line(0.0, 11, 300.0), [(2000.0, 0.0, 2000.0), (2300.0, 0.0, 2000.0)])}
    world.atlas.walk_on(NS(for_cell=rooms.get, for_world=lands.get))
    return world.atlas


def _left(plan, passed, cells=(PLANE,), here=(PLANE, (0.0, 0.0, 0.0)), shut=()):
    book = {}
    for ref in passed:
        untried.note(plan.world, book, f"{ref:08X}", None)
    found = untried.doors(plan, here, [f"{c:08X}" for c in cells], book, dict(shut))
    return [int(row.split()[-1], 16) for row in found.untried], found.later


def test_the_doors_she_has_not_been_through_the_nearest_first_and_one_for_each_floor(plan):
    assert _left(plan, [])[0] == [0x20, 0x40]  # not the gate back, not the ledge that only the tower leads to
    assert _left(plan, [0x21, 0x20], (PLANE, CAVE))[0] == [0x30, 0x40]
    assert _left(plan, [0x21, 0x31, 0x30, 0x20], (PLANE, CAVE, DEEP))[0] == [0x40]


def test_another_door_to_a_floor_she_knows_is_none_but_one_to_its_upper_floor_is(plan):
    known, cells = [0x21, 0x31, 0x30, 0x20, 0x41, 0x40], (PLANE, CAVE, DEEP, TOWER)
    assert _left(plan, known, cells)[0] == []
    assert _left(plan, [*known, 0x44], cells, (PLANE, (2000.0, 0.0, 2000.0)))[0] == []
    above = TOWER, (0.0, 0.0, 2000.0)  # by a lift
    assert _left(plan, known, cells, above)[0] == [0x45]


def test_a_door_that_does_not_open_now_is_told_apart_with_the_reason(plan):
    rows, later = _left(plan, [0x21, 0x31, 0x30, 0x20], (PLANE, CAVE, DEEP),
                        shut={"00000040": "it is locked", "00000042": "it is locked"})
    assert rows == [] and later == ["Door to Tower 00000040: it is locked",
                                    "Door to Tower 00000042: it is locked"]


def test_in_the_water_the_nearest_path_tells_her_floor(plan):
    assert _left(plan, [], here=(PLANE, (900.0, 9000.0, -400.0)))[0] == [0x20, 0x40]


def test_behind_another_gate_the_same_plane_is_a_new_one(plan):
    book = {}
    for ref, gate in ((0x51, None), (0x21, GATE), (0x20, GATE)):
        untried.note(plan.world, book, f"{ref:08X}", gate)
    assert book["passed"] == ["00000051", "00000021", "00000020"]
    untried.note(plan.world, book, "00000020", GATE)
    assert len(book["passed"]) == 3
    untried.note(plan.world, book, None, 0x99)
    assert book["passed"] == ["00000051"]


def test_all_that_hangs_together_without_the_open_land(plan):
    site = plan.world.site
    behind = {(True, 0x9E), (False, TOWER), (False, CAVE), (False, DEEP)}
    assert site("00000003") == site("00000002") == behind
    assert site("00000006") == {(False, HOUSE)} and site("00000001") == site(None) == frozenset()


@pytest.fixture
def her(plan, monkeypatch):
    s = NS(world=plan.world, nav=plan.nav, _stash={"gate_in": GATE}, came_by=None, area_history=[],
           cur={"cell_id": "00000004", "pos": [0.0, 0.0, 0.0], "cflags": 1, "nearby": []}, where=[],
           journal={QUEST: "I must close the gate near Bravil."}, moved=None, spots=[], visit=[])
    plan.world.gate_in = GATE
    monkeypatch.setattr(quest_log, "current", lambda s: s.journal)
    monkeypatch.setattr(quest_spots, "in_here", lambda s: s.spots)
    monkeypatch.setattr(vision, "where_it_goes_on", lambda s, term: s.where)
    monkeypatch.setattr(afoot, "_moved", lambda s: s.moved)
    monkeypatch.setattr(afoot, "in_city", lambda s, obs: s.city)
    monkeypatch.setattr(revisits, "began", lambda s: next(iter(s.visit), None))
    monkeypatch.setattr(levers, "doors_off", lambda s: {"00000040"})
    monkeypatch.setattr(told, "shut", lambda s: {"00000040": "it wants the War Gate open"})
    s.city = None
    return s


def test_behind_a_gate_the_journey_began_at_the_gate_wherever_she_stands(her):
    here = {"quest": QUEST, "kind": "oblivion", "root_cell": "00000002"}
    assert afoot.expedition(her, her.cur, QUEST) == here
    her.where = [{"cell": "00000006"}]
    assert afoot.expedition(her, her.cur, QUEST) == here  # the gate stands before that too
    assert afoot.expedition(her, her.cur) == here  # her only quest
    her.journal["Another"] = "."
    assert afoot.expedition(her, her.cur) is None
    her.moved = "Another"
    assert afoot.expedition(her, her.cur)["quest"] == "Another"


def test_a_house_or_cave_belongs_to_a_quest_only_when_that_goes_on_in_there(her):
    her.cur["cell_id"], her.city, her.visit = "00000006", False, ["00000006"]
    here = {"quest": QUEST, "kind": "dungeon", "root_cell": "00000006"}
    assert afoot.expedition(her, her.cur, QUEST) == here  # nobody knows where it goes on
    her.where = [{"cell": "00000001"}]
    assert afoot.expedition(her, her.cur, QUEST) is None
    her.where.append({"cell": "00000006"})
    her.city = True
    assert afoot.expedition(her, her.cur, QUEST) == {**here, "kind": "city_interior"}
    her.cur["cell_id"] = "00000001"
    assert afoot.expedition(her, her.cur, QUEST) is None  # under the open sky


def test_what_is_left_to_try_and_where_the_quest_goes_on(her):
    her.where = [{"name": "Sigil Stone", "ref": "000000AA", "cell": "00000005", "pos": [100.0, 0.0, 0.0]}]
    cells = ["00000002", "00000004"]
    out = onward.open_ways(her, cells, "I must close the gate near Bravil.")
    assert out["untried"] == ["Door to Deep Hall 00000030", "Door to Tower 00000042"]
    assert out["way_left"] == "00000030 to Deep Hall: the first of 1 doors to Sigil Stone 000000AA"
    assert out["way_back_later"] == "Door to Tower 00000040: it wants the War Gate open"
    assert onward.open_ways(her, cells)["way_left"] is None
    her.world = None
    assert onward.open_ways(her, cells) is None


def test_the_doors_she_comes_through_are_kept_with_the_save(her, monkeypatch):
    her.came_by, her.quest_updates = "00000021", NS(moves=0)
    monkeypatch.setattr(quest_spots, "_hours", lambda s: 5.0)
    revisits.observe(her, QUEST, {})
    assert her._stash["passed"] == ["00000021"]


def test_a_door_elsewhere_that_only_leads_back_to_her_is_known(her):
    her.cur = {"cell_id": "00000002", "pos": [0.0, 0.0, 0.0], "cflags": 0, "nearby": []}
    doors = 0x20, 0x21, 0x30, 0x31, 0x41, 0x45, 0x11
    back = {ref for ref in doors if ask.only_back(her, her.cur, f"{ref:08X}")}
    assert back == {0x21, 0x41}  # not 45: it comes out on the ledge above her
    her.cur = {"cell_id": "00000001", "pos": [0.0, 0.0, 0.0], "cflags": 0, "nearby": []}
    assert not ask.only_back(her, her.cur, "00000051")  # under the open sky she can walk anywhere


def test_a_door_no_walk_gets_to_is_left_out_while_another_leads_there_too(her, monkeypatch):
    monkeypatch.setattr(levers, "doors_off", lambda s: set())
    her.cur, tower = {"cell_id": "00000002", "pos": [0.0, 0.0, 0.0], "cflags": 0, "nearby": []}, (TOWER, None)

    def first():
        return ask.steps(her, ask.way(her, her.cur, *tower), her.cur["pos"])[0]["ref"]

    assert first() == "00000040" and ask.round_about(her, her.cur, "00000040", tower)
    assert ask.gave_out(her) == {"00000040"} and first() == "00000042"
    assert not ask.round_about(her, her.cur, "00000020", (CAVE, None))  # the only one
    her.came_by = "00000021"  # out of the cave: the walk is a new one
    assert not ask.gave_out(her) and first() == "00000040"


def test_the_walk_to_a_door_got_stuck_and_she_looks_for_another(her, monkeypatch):
    monkeypatch.setattr(levers, "doors_off", lambda s: set())
    her.cur = {"cell_id": "00000002", "pos": [0.0, 0.0, 0.0], "cflags": 0, "nearby": []}
    door = {"name": "Door to Tower", "ref": "00000040", "type": "DOOR", "cell": "00000002"}
    her.survey, plan = [door], {"door": "00000040", "to": dict(door), "floors": [], "beyond": False}
    assert onward._round_about(her, her.cur, plan)
    assert plan["to"] == {"query": "Tower"} and plan["beyond"] and plan["floors"] == ["00000040"]
    assert not onward._round_about(her, her.cur, plan)  # the same door again is no other one


def _came_back(her, monkeypatch, at=2):
    """She has been in the cave once more, for nothing, and stands before it again."""
    monkeypatch.setattr(levers, "doors_off", lambda s: set())
    monkeypatch.setattr(told, "shut", lambda s: {})
    monkeypatch.setattr(quest_spots, "_hours", lambda s: 5.0)
    her.cur = {"cell_id": f"{at:08X}", "pos": [0.0, 0.0, 0.0], "cflags": 0, "nearby": []}
    vain = {QUEST: {"entry": her.journal[QUEST], "cells": {"00000004": [4.0]}}}
    her._stash |= {"passed": ["00000021", "00000020"], "passed_behind": GATE,
                   "visits": {"quest": QUEST, "rooms": ["00000004"], "vain": vain}}
    return {"type": "CELL", "cell": "00000004"}


def test_behind_a_gate_one_visit_for_nothing_is_enough_while_other_doors_are_left(her, monkeypatch):
    row = _came_back(her, monkeypatch)
    said = revisits.in_vain(her, row)
    assert "Door to Deep Hall 00000030; Door to Tower 00000040" in said
    assert revisits.in_vain(her, {"type": "DOOR", "ref": "00000040", "cell": "00000002"}) is None
    assert not revisits.holds_back(her, QUEST)  # that is no reason to turn to another quest
    her.where = [{"cell": "00000004"}]  # the quest goes on in there
    assert revisits.in_vain(her, row) is None


def test_with_nothing_else_to_try_or_under_the_open_sky_it_takes_two(her, monkeypatch):
    row = _came_back(her, monkeypatch, CITY)
    assert revisits.in_vain(her, row) is None
    row = _came_back(her, monkeypatch)
    her._stash["passed"] += ["00000031", "00000041", "00000045"]
    her._stash["visits"]["rooms"] += ["00000005", "00000003"]
    assert revisits.in_vain(her, row) is None


def test_a_door_that_its_switch_keeps_out_is_told_as_one_for_later(her, monkeypatch):
    """Xeddefen: rubble lies where the door 000106B1 to the Great Chamber will be. Urzara was told three times
    that it was untried, and stood on the stones."""
    monkeypatch.setattr(levers, "doors_off", lambda s: set())
    monkeypatch.setattr(told, "shut", lambda s: {})
    monkeypatch.setattr(quest_spots, "doors_to_come", lambda s: frozenset({0x30}))
    out = onward.open_ways(her, ["00000002", "00000004"])
    assert "Door to Deep Hall 00000030" not in out["untried"]
    assert out["way_back_later"] == f"Door to Deep Hall 00000030: {quest_spots.TO_COME}"


def test_who_looks_for_the_plane_she_stands_in_is_told_the_doors_left(her, monkeypatch):
    _came_back(her, monkeypatch)
    seen = {"00000030": {"ref": "00000030", "name": "Door to Deep Hall", "i": 0},
            "00000040": {"ref": "00000040", "name": "Door to Tower", "i": 0}}
    monkeypatch.setattr(vision, "_survey", lambda s, ref: [{"ref": "00000010"}, seen[ref]])
    assert vision.itself(her, "wastes ") and not vision.itself(her, "Tower")
    assert [(row["i"], row["ref"]) for row in vision.ways_instead(her, "Wastes")] == [
        (0, "00000030"), (1, "00000040")]
    assert [row["ref"] for row in vision.survey(her, "Wastes")] == ["00000030", "00000040"]  # and again later
    assert vision.is_here(her, "Wastes") == vision.HERE != vision.is_here(her, "Tower")
    _came_back(her, monkeypatch, CITY)
    assert vision.ways_instead(her, "Tamriel") == [] and not vision.itself(her, "")


@pytest.mark.parametrize("ends, why", [
    ([[1.0, 2.0, 3.0, "00000040"]], "it is behind Door to Tower 00000040, and that is locked"),
    ([[1.0, 2.0, 3.0]] * 2, "2 walks did not get to it"), ([[1.0, 2.0, 3.0]], None)])
def test_a_door_that_no_walk_got_to_is_not_told_as_untried(her, monkeypatch, ends, why):
    """The Mages Guild Portal 000411D1 behind the Root Door 00018D71 (batch1_neutral_208)."""
    monkeypatch.setattr(levers, "doors_off", lambda s: set())
    monkeypatch.setattr(told, "shut", lambda s: {})
    monkeypatch.setattr(skills, "_lets_by", lambda s, door, pos: False)
    her.stuck_targets, her.stuck_where = {"00000030": len(ends)}, {"00000030": ends}
    out = onward.open_ways(her, ["00000002", "00000004"])
    assert ("Door to Deep Hall 00000030" in out["untried"]) == (why is None)
    assert out["way_back_later"] == (why and f"Door to Deep Hall 00000030: {why}")
    monkeypatch.setattr(skills, "_lets_by", lambda s, door, pos: True)  # that door is open now
    if len(ends[0]) > 3:
        assert "Door to Deep Hall 00000030" in onward.open_ways(her, ["00000002", "00000004"])["untried"]
