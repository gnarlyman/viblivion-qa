"""What is left to try in a plane of Oblivion or a cave, and which quest has brought her there."""

from types import SimpleNamespace as NS

import pytest

from vibqa.play import afoot, levers, navgrid, onward, quest_log, quest_spots, revisits, told, vision
from vibqa.play import world as W
from vibqa.play.nav import untried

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
