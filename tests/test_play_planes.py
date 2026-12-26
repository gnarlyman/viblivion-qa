"""The planes of Oblivion: which gate a quest means, and the way over terraces and through caves drawn by lot
(AI-567, AI-568)."""

import math
import struct
from types import SimpleNamespace

import pytest
from test_play_onward import GATE, HALL, SHOP, player, quiet, seen, smith  # noqa: F401
from test_play_onward import world as at
from test_play_world import _cell, _full, _group, _placed, _rec, _sub

from vibqa.play import floorroute, navgrid, onward, quest_log, quest_spots, skills, vision, world

TAMRIEL, PLANE, OTHER = 0x3C, 0x99, 0x98
FIELD, LOW, HIGH, ELSEWHERE = 0x01, 0x10, 0x11, 0x12
CAVE, TWIN, DEEP, KEEP, SPIRE = 0x20, 0x21, 0x22, 0x30, 0x31
OUT, TUNNEL, MOUTH, PORTAL = 0xA1, 0xA2, 0xA3, 0xA4
AT_GATE = [0.0, 0.0, 0.0]


def _atlas():
    """A gate on the lower terrace, a tunnel to one of two caves, a deeper one behind both, and from there to
    the upper terrace, where the portal leads to one of two towers. Another plane has the same caves."""
    cells = {FIELD: world._Cell("", TAMRIEL, (0, 0)), LOW: world._Cell("", PLANE, (0, 0)),
             HIGH: world._Cell("", PLANE, (1, 0)), ELSEWHERE: world._Cell("", OTHER, (0, 0)),
             CAVE: world._Cell("Hate Tunnels", None, None), TWIN: world._Cell("Hate Tunnels", None, None),
             DEEP: world._Cell("Mire of Ash", None, None), KEEP: world._Cell("The Lust Keep", None, None),
             SPIRE: world._Cell("The Flesh Spire", None, None), 0x02: world._Cell("House", None, None)}

    def door(ref, cell, name, pos, *leads):
        return world._Record(ref, cell, "DOOR", name, pos, leads=leads)

    caves, lands, towers = (CAVE, TWIN), (PLANE, OTHER), (KEEP, SPIRE)
    records = [
        world._Record(0x91, FIELD, "DOOR", "Door", (9.0, 9.0, 0.0), 0x92),
        world._Record(0x92, 0x02, "DOOR", "Door", (0.0, 0.0, 0.0), 0x91),
        door(0xA0, FIELD, "Oblivion Gate", (0.0, 0.0, 0.0), PLANE),
        door(OUT, LOW, "Oblivion Gate", (0.0, 0.0, 0.0), TAMRIEL),
        door(TUNNEL, LOW, "Nether Tunnels", (1000.0, 0.0, 0.0), *caves),
        door(MOUTH, HIGH, "Nether Tunnels", (5000.0, 0.0, 2000.0), DEEP),
        door(PORTAL, HIGH, "The Tower Portal", (6000.0, 0.0, 2000.0), *towers),
        door(0xF1, ELSEWHERE, "Nether Tunnels", (0.0, 0.0, 0.0), *caves),
        *(door(ref, cell, "Oblivion Cave", (x, 0.0, 0.0), *leads) for ref, cell, x, leads in (
            (0xB1, CAVE, 0.0, lands), (0xB2, CAVE, 3000.0, (DEEP,)), (0xC1, TWIN, 0.0, lands),
            (0xC2, TWIN, 200.0, (DEEP,)), (0xD3, DEEP, 0.0, caves), (0xD4, DEEP, 500.0, lands))),
        # The middle of the door, high above the floor she comes out on.
        *(door(ref, cell, "Door", (0.0, 0.0, 290.0), *lands) for ref, cell in ((0xD1, KEEP), (0xD2, SPIRE))),
        *(world._Record(ref, cell, "ACTI", "Sigil Stone", (400.0, 0.0, 0.0))
          for ref, cell in ((0xE1, KEEP), (0xE2, SPIRE))),
    ]
    return world.World(cells, {TAMRIEL: "Tamriel", PLANE: "Wastes of Oblivion", OTHER: ""}, records)


def _path(*points):
    return navgrid.NavGrid(list(points), [[j for j in (i - 1, i + 1) if 0 <= j < len(points)]
                                          for i in range(len(points))])


def _nav():
    low, high = [(0, 0, 0), (500, 0, 0), (1000, 0, 0)], [(5000, 0, 2000), (6000, 0, 2000)]
    land = navgrid.NavGrid([*low, *high], [[1], [0, 2], [1], [4], [3]])
    rooms = {CAVE: _path((0, 0, 0), (1500, 0, 0), (3000, 0, 0)), TWIN: _path((0, 0, 0), (200, 0, 0)),
             DEEP: _path((0, 0, 0), (500, 0, 0)), KEEP: _path((0, 0, 0), (400, 0, 0)),
             SPIRE: _path((0, 0, 0), (400, 0, 0))}
    lands = {PLANE: land, OTHER: _path((0, 0, 0), (300, 0, 0))}
    return SimpleNamespace(for_cell=rooms.get, for_world=lands.get)


def _way(cell, pos, goal_cell, goal, plane=None):
    steps = floorroute.chain(_nav(), _atlas(), cell, pos, goal_cell, goal, plane)
    return steps and [(int(s["ref"], 16), s["leads_to"]) for s in steps]


def test_which_land_is_a_plane_of_oblivion():
    atlas = _atlas()
    assert [atlas.plane(cell) for cell in (FIELD, LOW, HIGH, CAVE, None)] == [None, PLANE, PLANE, None, None]
    assert atlas.drawn_by_lot(f"{PORTAL:08X}") and not atlas.drawn_by_lot("00000BAD")


def test_the_way_to_the_upper_terrace_leads_through_the_caves():
    # rt_shara_09 walked straight at a cave door on the terrace above, and got stuck below it.
    lot = floorroute.BY_CHANCE
    portal = (6000.0, 0.0, 2000.0)
    assert _way(LOW, AT_GATE, HIGH, portal) == [(TUNNEL, lot)]  # what lies behind it, she sees there
    assert _way(CAVE, AT_GATE, HIGH, portal) == [(0xB2, lot)]
    assert _way(TWIN, AT_GATE, HIGH, portal) == [(0xC2, lot)]
    assert _way(DEEP, AT_GATE, HIGH, portal) == [(0xD4, lot)]
    assert _way(HIGH, [5000.0, 0.0, 2000.0], HIGH, portal) is None  # she stands on it
    # The other cave is shorter, but the lot has fallen: back through the door she came by is the same cave.
    assert _way(CAVE, [100.0, 0.0, 0.0], HIGH, portal) == [(0xB2, lot)]


def test_a_tower_and_its_stone_are_behind_the_portal_and_the_gate_is_behind_the_tower():
    stone = (400.0, 0.0, 0.0)
    assert _way(HIGH, [5000.0, 0.0, 2000.0], KEEP, stone)[0][0] == PORTAL
    assert _way(LOW, AT_GATE, SPIRE, stone)[0][0] == TUNNEL
    assert _way(KEEP, AT_GATE, LOW, (0.0, 0.0, 0.0))[0][0] == 0xD1
    # From a cave to a tower the way leads over the land she came by. Without one, nobody can tell.
    assert _way(CAVE, AT_GATE, KEEP, stone, PLANE)[0][0] == 0xB2
    assert _way(CAVE, AT_GATE, KEEP, stone) is None


@pytest.mark.parametrize("gap, rise, one", [(700, 100, True), (700, 600, False), (1000, 0, False)])
def test_a_short_and_gentle_gap_does_not_part_the_land(gap, rise, one):
    grid = navgrid.NavGrid([(0, 0, 0), (300, 0, 0), (300 + gap, 0, rise), (600 + gap, 0, rise)],
                           [[1], [0], [3], [2]])
    assert (len(set(floorroute._terraces(grid))) == 1) == one


def _shara(cell=LOW, pos=AT_GATE, **more):
    return SimpleNamespace(
        world=_atlas(), nav=_nav(), name_of=lambda *_: None, new_game=True, area_history=[], quest_spots={},
        quest_things={}, saved_stats={}, _stash={}, completed_quests=[], saved_journal=None, quest_catalog={},
        cur={"cell_id": f"{cell:08X}", "pos": list(pos), "mode": 1, "nearby": [],
             "cflags": int(cell >= CAVE)}, **more)


def test_a_search_leads_to_the_first_door_of_that_way():
    s = _shara()
    hits = vision.survey(s, "sigil stone")
    assert {hit["getting_there"]["ref"] for hit in hits} == {f"{TUNNEL:08X}"} and len(hits) == 2
    assert not any("leads_to" in vision.compact([hit])[0] for hit in hits)  # that nobody knows
    portal, = vision.survey(s, "tower portal")
    assert portal["getting_there"]["ref"] == f"{TUNNEL:08X}"
    # In the cave she still knows which land it leads back to.
    s.area_history = [f"{LOW:08X}", f"{CAVE:08X}"]
    s.cur.update(cell_id=f"{CAVE:08X}", cflags=1)
    assert vision.survey(s, "sigil stone")[0]["getting_there"]["ref"] == "000000B2"


def test_in_the_tower_the_stones_of_other_towers_do_not_count():
    """rt_shara_39 had the way up, and went out through the portal for a nearer one (AI-653)."""
    s = _shara(KEEP)
    s.area_history = [f"{HIGH:08X}", f"{KEEP:08X}"]
    assert [hit["ref"] for hit in vision.survey(s, "sigil stone")] == ["000000E1"]
    assert s.world.came_by == PLANE
    # And the portal leads back to the land she came by, not to the caves of another one.
    assert {hit["cell"] for hit in vision.survey(s, "nether tunnels")} == {f"{LOW:08X}", f"{HIGH:08X}"}


def test_the_known_way_comes_before_a_shorter_one_by_lot():
    atlas = _atlas()
    room, beyond = 0x40, 0x41
    for cell in (room, beyond):
        atlas._cells[cell] = world._Cell("Room", None, None)

    def link(a, cell, b, other):
        for ref, c, to in ((a, cell, b), (b, other, a)):
            atlas._by_ref[ref] = world._Record(ref, c, "DOOR", "Door", (900.0, 0.0, 0.0), to)
        atlas._edges[atlas._space(cell)].append((atlas._space(other), atlas._by_ref[a]))

    link(0xE8, KEEP, 0xE9, room)
    link(0xEA, room, 0xEB, SPIRE)  # to the other tower, which the portal could lead to as well
    way, = atlas._routes(KEEP, AT_GATE, {(False, SPIRE)})[False, SPIRE]
    assert (way.first.ref, way.transitions, way.by_lot) == (0xE8, 2, False)
    way, *_ = atlas._routes(KEEP, AT_GATE, {(False, TWIN)})[False, TWIN]
    assert way.first.ref == 0xD1 and way.by_lot


def test_a_door_drawn_by_lot_is_one_way_out_and_not_two():
    refs = [row["ref"] for row in _atlas().exits(f"{LOW:08X}", AT_GATE, None, 8)]
    assert sorted(refs) == [f"{ref:08X}" for ref in (OUT, TUNNEL, MOUTH, PORTAL)]


def test_she_does_not_walk_at_a_door_on_another_terrace():
    s = _shara()
    door = {"ref": f"{PORTAL:08X}", "type": "DOOR", "pos": [6000.0, 0.0, 2000.0]}
    way = floorroute.for_target(s, s.cur, door)
    assert way["via_ref"] == f"{TUNNEL:08X}" and floorroute.apart(s, s.cur)
    assert floorroute.pending(s, s.cur) == [{"ref": f"{TUNNEL:08X}", "leads_to": floorroute.BY_CHANCE}]
    hit = {"can_approach": True, "static": True, **door, "cell": f"{HIGH:08X}"}
    out = vision.approach(s, hit)
    assert (out["outcome"], out["via_ref"]) == ("wrong_floor", f"{TUNNEL:08X}")
    assert not floorroute.apart(s, {"cell_id": f"{FIELD:08X}", "cflags": 0})
    assert skills.floorroute is floorroute


@pytest.mark.parametrize("lot, kind, kept", [(True, "interior", False), (True, "separate exterior", True),
                                             (False, "interior", True)])
def test_behind_a_drawn_door_she_looks_for_any_of_that_name(lot, kind, kept):
    s = player([smith(via=GATE)])
    s.world = SimpleNamespace(drawn_by_lot=lambda _: lot, area_kind=lambda _: kind)
    onward.asked(s, {"type": "travel", "option": 0}, s.cur)
    s.cur = at(HALL, GATE)
    assert onward.decide(s, seen(), "")[0]["action"] == {"type": "activate"}
    s.cur = at(SHOP)
    assert onward.decide(s, seen("cell_changed"), "")[0]["action"] == {"type": "survey", "query": "Rasheda"}
    assert ("ref" in s._onward["to"]) == kept


def test_of_five_stones_the_one_in_this_tower_is_meant():
    def stone(ref, cell, **more):
        return {"name": "Sigil Stone", "type": "ACTI", "ref": ref, "cell": cell, "can_approach": True, **more}

    away = [stone("000000E2", "00000031", getting_there={"ref": "000000D1", "type": "DOOR"})]
    here = stone("000000E1", "00000030")
    assert onward._found([*away, here], {"query": "sigil stone"}, "00000030") == 1
    assert onward._found([*away, here], {"query": "sigil stone"}, "00000020") is None


# --- The gate a quest is about ---

ALLIES, GATE_BASE = 0x1E72D, 0x500


def _condition(value, op=0):
    return _sub(b"CTDA", bytes([op << 5, 0, 0, 0]) + struct.pack("<fHHIII", value, 58, 0, ALLIES, 0, 0))


def _master(path):
    town = _sub(b"XMRK", b"") + _full("Chorrol North Gate") + _sub(b"TNAM", struct.pack("<H", 2))
    gates = [_placed(0x701, GATE_BASE, (2000, 100, 0)), _placed(0x702, GATE_BASE, (9000, 100, 0)),
             _placed(0x703, GATE_BASE, (6000, 100, 0), flags=0x800),
             _placed(0x704, GATE_BASE, (6100, 100, 0), flags=0x800)]
    path.write_bytes(
        _rec(b"TES4", 0)
        + _group(0, b"DOOR", _rec(b"DOOR", GATE_BASE, _full("Oblivion Gate")
                                  + _sub(b"TNAM", struct.pack("<I", PLANE))))
        + _group(0, b"STAT", _rec(b"STAT", 0x10, b""))
        + _group(0, b"WRLD", _rec(b"WRLD", TAMRIEL, _full("Tamriel")), _group(
            1, TAMRIEL,
            _cell(FIELD, "", *gates, _placed(0x720, 0x10, (5000, 200, 0), extra=town), grid=(0, 0)),
            _cell(2, "", grid=(1, 0)), _cell(3, "", grid=(2, 0))))
        + _group(0, b"QUST", _rec(b"QUST", ALLIES, _full("Allies for Bruma")
                                  + _sub(b"QSTA", struct.pack("<II", 0x703, 0)) + _condition(20.0))))
    return path


def _search(tmp_path, stage, query):
    esm = _master(tmp_path / "a.esm")
    s = _shara(FIELD, (0.0, 0.0, 0.0))
    s.world, s.nav = world.load(esm, tmp_path), None
    s.quest_aims = quest_spots.aims(esm)
    s.quest_catalog = {ALLIES: quest_log.Quest("Allies for Bruma", ())}
    s.saved_journal = quest_log.SavedJournal(((ALLIES, stage, 0),), ALLIES)
    return s, vision.survey(s, query)


def test_the_gate_her_quest_is_about_comes_first(tmp_path):
    # It is switched off until the quest turns it on. rt_shara_09 was shown the others and took the nearest.
    s, hits = _search(tmp_path, 20, "Oblivion Gate")
    assert (hits[0]["ref"], hits[0]["for_quest"]) == ("00000703", "Allies for Bruma")
    assert "there" not in hits[0] and not any("for_quest" in hit for hit in hits[1:])
    assert onward._found(hits, {"query": "Oblivion Gate"}) == 0
    # 0x704 is switched off too, and no quest of hers is about it.
    assert {hit["ref"] for hit in hits} == {"00000701", "00000702", "00000703"}
    assert quest_spots.aimed_at(s) == {0x703: "Allies for Bruma"}


def test_at_another_stage_the_quest_is_not_about_it(tmp_path):
    s, hits = _search(tmp_path, 40, "Oblivion Gate")
    assert quest_spots.aimed_at(s) == {} and not any("for_quest" in hit for hit in hits)


def test_the_gate_near_a_town_is_the_nearest_to_that_town(tmp_path):
    _, hits = _search(tmp_path, 40, "Oblivion Gate near Chorrol")
    town = (5000, 200)
    assert math.dist(hits[0]["pos"][:2], town) == min(math.dist(hit["pos"][:2], town) for hit in hits)


def test_a_tower_of_a_burning_plane_is_behind_a_gate():
    atlas = _atlas()
    atlas._cells = {**atlas._cells, LOW: atlas._cells[LOW]._replace(burns=True)}
    assert all(atlas.behind_gate(f"{c:08X}") for c in (LOW, HIGH, CAVE, KEEP))
    assert not any(atlas.behind_gate(c) for c in (f"{FIELD:08X}", "00000002", "00000FFF", None))
    assert not _atlas().behind_gate(f"{KEEP:08X}")  # a land without lava: a paradise or a dream
