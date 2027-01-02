"""The planes of Oblivion: which gate a quest means, and the way over terraces and through caves drawn by lot
(AI-567, AI-568)."""

import math
import struct
from dataclasses import replace
from types import SimpleNamespace

import pytest
from test_play_nav_plan import doors
from test_play_onward import GATE, HALL, SHOP, player, quiet, seen, smith  # noqa: F401
from test_play_onward import world as at
from test_play_world import _cell, _full, _group, _placed, _rec, _sub

from vibqa.play import floorroute, navgrid, onward, quest_log, quest_spots, skills, switches, vision, world
from vibqa.play.nav import ask, plan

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
    atlas = _atlas()
    atlas.came_by = plane
    steps = doors(_nav(), atlas, cell, pos, goal_cell, goal)
    return [(int(s["ref"], 16), s["leads_to"]) for s in steps]


def test_which_land_is_a_plane_of_oblivion():
    atlas = _atlas()
    assert [atlas.plane(cell) for cell in (FIELD, LOW, HIGH, CAVE, None)] == [None, PLANE, PLANE, None, None]
    assert atlas.drawn_by_lot(f"{PORTAL:08X}") and not atlas.drawn_by_lot("00000BAD")


def test_the_way_to_the_upper_terrace_leads_through_the_caves():
    # rt_shara_09 walked straight at a cave door on the terrace above, and got stuck below it.
    lot = ask.BY_CHANCE
    portal = (6000.0, 0.0, 2000.0)
    assert _way(LOW, AT_GATE, HIGH, portal) == [(TUNNEL, lot)]  # what lies behind it, she sees there
    assert _way(CAVE, AT_GATE, HIGH, portal) == [(0xB2, lot)]
    assert _way(TWIN, AT_GATE, HIGH, portal) == [(0xC2, lot)]
    assert _way(DEEP, AT_GATE, HIGH, portal) == [(0xD4, lot)]
    assert _way(HIGH, [5000.0, 0.0, 2000.0], HIGH, portal) == []  # she stands on it
    # The other cave is shorter, but the lot has fallen: back through the door she came by is the same cave.
    assert _way(CAVE, [100.0, 0.0, 0.0], HIGH, portal) == [(0xB2, lot)]


def test_a_tower_and_its_stone_are_behind_the_portal_and_the_gate_is_behind_the_tower():
    stone = (400.0, 0.0, 0.0)
    assert _way(HIGH, [5000.0, 0.0, 2000.0], KEEP, stone)[0][0] == PORTAL
    assert _way(LOW, AT_GATE, SPIRE, stone)[0][0] == TUNNEL
    assert _way(KEEP, AT_GATE, LOW, (0.0, 0.0, 0.0))[0][0] == 0xD1
    # From a cave to a tower the way leads over the land she came by.
    assert _way(CAVE, AT_GATE, KEEP, stone, PLANE)[0][0] == 0xB2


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
    atlas.__dict__.pop("atlas", None)  # these doors are new
    way = atlas.atlas.plan((KEEP, AT_GATE), (SPIRE, None))
    assert [rec.ref for rec, _ in way.steps] == [0xE8, 0xEA] and not way.unsure
    way = atlas.atlas.plan((KEEP, AT_GATE), (TWIN, None))
    assert way.steps[0][0].ref == 0xD1 and way.unsure == 1


def test_a_door_drawn_by_lot_is_one_way_out_and_not_two():
    refs = [row["ref"] for row in _atlas().exits(f"{LOW:08X}", AT_GATE, None, 8)]
    assert sorted(refs) == [f"{ref:08X}" for ref in (OUT, TUNNEL, MOUTH, PORTAL)]


def test_she_does_not_walk_at_a_door_on_another_terrace():
    s = _shara()
    door = {"ref": f"{PORTAL:08X}", "type": "DOOR", "pos": [6000.0, 0.0, 2000.0]}
    way = ask.by_doors(s, s.cur, door)
    assert way["via_ref"] == f"{TUNNEL:08X}" and ask.apart(s, s.cur)
    assert ask.pending(s, s.cur) == [{"ref": f"{TUNNEL:08X}", "leads_to": ask.BY_CHANCE}]
    hit = {"can_approach": True, "static": True, **door, "cell": f"{HIGH:08X}"}
    out = vision.approach(s, hit)
    assert (out["outcome"], out["via_ref"]) == ("wrong_floor", f"{TUNNEL:08X}")
    assert not ask.apart(s, {"cell_id": f"{FIELD:08X}", "cflags": 0})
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


def test_the_gate_of_her_quest_comes_first_in_sight_too_and_a_closed_one_not_at_all(tmp_path, monkeypatch):
    """rt_shara_55 stood before the gate of Skingrad and took the map to a closed one at Bruma (AI-728)."""
    s, _ = _search(tmp_path, 20, "Oblivion Gate")

    def gate(ref, x):
        return {"ref": f"{ref:08X}", "type": "DOOR", "name": "Oblivion Gate", "static": False,
                "pos": [x, 100.0, 0.0], "dist": x}

    live = [gate(0x701, 2000.0), gate(0x703, 6000.0)]
    monkeypatch.setattr(vision, "_live", lambda session, term: [
        dict(hit) for hit in live if term == "oblivion gate"])
    s.quest_aims = {ALLIES: ((0x703, ()), (0x702, ()))}

    def found(what):
        return list(dict.fromkeys((h["ref"], h.get(what)) for h in vision.survey(s, "Oblivion Gate")))

    assert found("for_quest") == [
        ("00000703", "Allies for Bruma"), ("00000702", "Allies for Bruma"), ("00000701", None)]
    s.world._town_at = lambda name: (9000.0, 200.0)
    assert vision.survey(s, "Oblivion Gate near Chorrol")[0]["ref"] == "00000702"
    s.world._town_at = lambda name: (5000.0, 200.0)
    assert vision.survey(s, "Oblivion Gate near Chorrol")[0]["ref"] == "00000703"
    s.saved_journal = replace(s.saved_journal, closed=frozenset({0x702, 0x703}))
    assert found("note") == [("00000701", None), ("00000703", vision.GATE_OVER)]


@pytest.mark.parametrize("wanted", [False, True])
def test_a_door_that_is_not_there_yet_is_said_to_be_so_when_it_is_all_there_is(tmp_path, monkeypatch, wanted):
    """Urzara asked for a door of Xeddefen by its number, and was offered the walk to the rubble there."""
    s, _ = _search(tmp_path, 20 if wanted else 40, "Oblivion Gate")
    monkeypatch.setattr(quest_spots, "doors_to_come", lambda session: frozenset({0x703}))
    row = next(hit for hit in vision.survey(s, "00000703") if hit["ref"] == "00000703")
    assert row.get("no_way") == (None if wanted else quest_spots.TO_COME)
    if not wanted:
        assert not row["can_approach"] and onward._found([row], {"query": "00000703"}) is None


def test_the_way_back_from_a_plane_ends_at_the_gate_she_went_in_by():
    """rt_shara_56 went in at Skingrad and was sent to the smith of Cheydinhal (AI-729)."""
    s = _shara(FIELD, (0.0, 0.0, 0.0))
    s.world, s._stash = _atlas(), {}
    vision.went_in(s, s.cur, {"cell_id": f"{CAVE:08X}"})
    assert s._stash == {}  # a cave of this world
    vision.went_in(s, {**s.cur, "pos": [5000.0, 0.0, 0.0]}, {"cell_id": f"{LOW:08X}"})
    assert s._stash == {}  # no gate where she was
    vision.went_in(s, s.cur, {"cell_id": f"{LOW:08X}"})

    def home():
        return s.world.atlas.plan((LOW, AT_GATE), (FIELD, None))

    assert s._stash == {"gate_in": 0xA0} and home().steps[0][0].ref == OUT and home().out == 0xA0
    vision.went_in(s, {"cell_id": f"{LOW:08X}", "pos": [0.0, 0.0, 0.0]}, {"cell_id": f"{HIGH:08X}"})
    assert s._stash == {"gate_in": 0xA0}
    s.world = _atlas()  # the next session starts from the save
    ask.came_by(s)
    assert home().out == 0xA0


def test_the_next_search_from_a_spot_goes_on_where_the_last_one_stopped():
    """The list of goals asked the way anew for each quest in the log (AI-751)."""
    asked, src = _atlas(), (FIELD, AT_GATE)
    for cell in asked._cells:
        assert asked.atlas.plan(src, (cell, None)) == _atlas().atlas.plan(src, (cell, None))
    first = asked.atlas.reach(*src)
    assert asked.atlas.reach(*src) is first
    asked.came_by = PLANE  # another way in: what was found before may not hold
    assert asked.atlas.reach(*src) is not first
    for x in range(2 * plan.KEPT):
        asked.atlas.reach(FIELD, [float(x), 0.0, 0.0])
    assert len(asked.atlas._reach) == plan.KEPT


def test_a_merchant_of_an_evil_guild_serves_its_members_only():
    """The card named M'raaj-Dar, in the hideout of the Dark Brotherhood, for hammers (AI-729)."""
    atlas = _atlas()
    atlas._owners = {f"{KEEP:08X}": [0x2F872, 0], f"{CAVE:08X}": [0x22296, 0]}
    his = world._Record(0x700, KEEP, "NPC_", "M'raaj-Dar", (0.0, 0.0, 0.0))
    others = [his._replace(ref=ref, cell=cell) for ref, cell in ((0x701, CAVE), (0x702, FIELD))]
    atlas._providers = [his, *others]
    atlas.evil = frozenset({0x2F872})
    assert [atlas._serves_her(r) for r in atlas._providers] == [False, True, True]
    atlas.ranks = lambda: {"0002F872": 0}
    assert atlas._serves_her(his)


def test_the_save_tells_which_gates_are_closed(tmp_path):
    script, other = 0x26EAF, 0x77
    esm = tmp_path / "b.esm"
    esm.write_bytes(_rec(b"TES4", 0) + _group(0, b"SCPT", *(
        _rec(b"SCPT", form, b"".join(
            _sub(b"SLSD", struct.pack("<I", i) + bytes(20)) + _sub(b"SCVR", name)
            for i, name in ((1, b"timer\0"), (6, b"Closed\0")))) for form in (script, other)))
        + _group(0, b"DOOR", _rec(b"DOOR", GATE_BASE, _full("Oblivion Gate")
                                  + _sub(b"SCRI", struct.pack("<I", script)))))
    ends = quest_spots.gate_ends(esm)
    assert ends == {script: 6}

    def rec(ref, var, value, kind=49, of=1):
        return SimpleNamespace(form_id=ref, form_type=kind, data=bytes(9) + b"\x12" + struct.pack(
            "<IHId", of, 1, var, value) + b"\0" + bytes(4))

    save = SimpleNamespace(form_ids=(0x14, script, other), change_records=[
        rec(0x701, 6, 1.0), rec(0x702, 6, 0.0), rec(0x703, 1, 1.0), rec(0x704, 6, 1.0, kind=50),
        rec(0x705, 6, 1.0, of=2)])
    assert quest_log._closed(save, ends) == {0x701}
    assert quest_log._closed(save, {}) == quest_log._closed(SimpleNamespace(
        form_ids=(0x14,), change_records=save.change_records), ends) == frozenset()


def test_the_save_marks_a_closed_gate_whatever_its_script_counts():
    """The gates of Kvatch and of the first siege of Bruma have scripts without such a variable (AI-886)."""
    def rec(ref, flags, form_flags, kind=49, before=28):
        return SimpleNamespace(form_id=ref, form_type=kind, flags=flags,
                               data=bytes(before) + struct.pack("<I", form_flags) + bytes(8))

    save = SimpleNamespace(change_records=[
        rec(0xA0, 0x47000005, 0x2409), rec(0x702, 0x47000005, 0x0409), rec(0x703, 0x1, 0x2009, before=0),
        rec(0x704, 0x4, 0x2409), rec(0x705, 0x5, 0x2409, kind=50),
        SimpleNamespace(form_id=0x706, form_type=49, flags=0x5, data=b"")])
    marked = quest_log._destroyed(quest_log._marked(save))
    assert marked == {0xA0, 0x703}
    s = SimpleNamespace(world=_atlas(), saved_journal=quest_log.SavedJournal((), 0, destroyed=marked))
    assert quest_spots.closed_gates(s) == {0xA0}  # the other one is a plant she has picked
    s.saved_journal = quest_log.SavedJournal((), 0, closed=frozenset({0x9}), destroyed=marked)
    assert quest_spots.closed_gates(s) == {0x9, 0xA0}
    assert quest_spots.closed_gates(SimpleNamespace()) == frozenset()


def test_no_way_leads_through_a_closed_gate():
    """Two characters took the map to a gate they had closed, for the stone behind it (AI-886)."""
    s = _shara(FIELD)
    s.world = world.World(s.world._cells, {TAMRIEL: "Tamriel", PLANE: "Wastes of Oblivion"}, [
        world._Record(0xA0, FIELD, "DOOR", "Oblivion Gate", (500.0, 0.0, 0.0), OUT),
        world._Record(OUT, LOW, "DOOR", "Oblivion Gate", (0.0, 0.0, 0.0), 0xA0),
        world._Record(0xE1, LOW, "ACTI", "Sigil Stone", (400.0, 0.0, 0.0))])
    s.saved_journal = quest_log.SavedJournal((), 0)
    hit, = vision.survey(s, "sigil stone")
    assert hit["getting_there"]["ref"] == "000000A0"
    s.saved_journal = quest_log.SavedJournal((), 0, destroyed=frozenset({0xA0}))
    assert not [h for h in vision.survey(s, "sigil stone") if h.get("getting_there")]


def test_a_gate_that_its_quest_has_not_brought_yet_is_no_way():
    """Urzara walked 1.6 km to the Great Gate of Bruma, long before it opens, and stood in the snow."""
    s = _shara(FIELD)
    s.world = world.World(s.world._cells, {TAMRIEL: "Tamriel", PLANE: "Wastes of Oblivion"}, [
        world._Record(0xA0, FIELD, "DOOR", "Great Gate", (500.0, 0.0, 0.0), later=True, opens_to=OUT),
        world._Record(OUT, LOW, "DOOR", "Great Gate", (0.0, 0.0, 0.0), 0xA0),
        world._Record(0xE1, LOW, "ACTI", "Great Sigil Stone", (400.0, 0.0, 0.0))])

    def ways():
        return [h["getting_there"]["ref"] for h in vision.survey(s, "great sigil stone")
                if h.get("getting_there")]

    assert s.world.quest_doors == {0xA0}
    s.saved_journal = quest_log.SavedJournal((), 0)
    assert ways() == ["000000A0"]  # nobody knows
    s.saved_journal = quest_log.SavedJournal((), 0, there=frozenset({0x77}))
    assert not ways()
    s.saved_journal = quest_log.SavedJournal((), 0, there=frozenset({0xA0}))
    assert ways() == ["000000A0"]
    # It has come since the last save, and she stands before it.
    s.saved_journal = quest_log.SavedJournal((), 0, there=frozenset())
    s.cur["nearby"] = [{"ref": "0x000000A0", "base": "0x00000001", "ft": 24, "pos": [500.0, 0.0, 0.0]}]
    assert not quest_spots.doors_to_come(s)


def test_a_gate_whose_switch_is_still_off_is_no_way():
    """Veyrala never began the quest of Cheydinhal. In three sessions the way led to its Oblivion Gate, and a
    rock lay there."""
    gate, switch = 0xA0, 0x70
    s = _shara(FIELD)
    s.world = world.World(s.world._cells, {TAMRIEL: "Tamriel", PLANE: "Wastes of Oblivion"}, [
        world._Record(gate, FIELD, "DOOR", "Oblivion Gate", (500.0, 0.0, 0.0), OUT),
        world._Record(OUT, LOW, "DOOR", "Oblivion Gate", (0.0, 0.0, 0.0), gate),
        world._Record(0xE1, LOW, "ACTI", "Sigil Stone", (400.0, 0.0, 0.0))])
    s.switches = switches.Switches({gate: (switch, False)}, frozenset({switch}), frozenset({gate}))

    def ways():
        return [h["getting_there"]["ref"] for h in vision.survey(s, "sigil stone") if h.get("getting_there")]

    s.saved_journal = quest_log.SavedJournal((), 0, there=frozenset({0x77}))
    assert not ways()
    for known in (switch, gate):  # the save knows of its switch, or of the gate itself
        s.saved_journal = quest_log.SavedJournal((), 0, there=frozenset({known}))
        assert ways() == ["000000A0"]
    s.saved_journal = quest_log.SavedJournal((), 0, there=frozenset())
    s.cur["nearby"] = [{"ref": "0x000000A0", "base": "0x00000001", "ft": 24, "pos": [500.0, 0.0, 0.0]}]
    assert not quest_spots.doors_to_come(s)


def test_a_tower_of_a_burning_plane_is_behind_a_gate():
    atlas = _atlas()
    atlas._cells = {**atlas._cells, LOW: atlas._cells[LOW]._replace(burns=True)}
    assert all(atlas.behind_gate(f"{c:08X}") for c in (LOW, HIGH, CAVE, KEEP))
    assert not any(atlas.behind_gate(c) for c in (f"{FIELD:08X}", "00000002", "00000FFF", None))
    assert not _atlas().behind_gate(f"{KEEP:08X}")  # a land without lava: a paradise or a dream


def test_a_gate_into_oblivion_is_no_refuge():
    """batch1_neutral_033 fled from two of its creatures into the gate, to two more (AI-800)."""
    atlas = _atlas()
    atlas._cells = {**atlas._cells, LOW: atlas._cells[LOW]._replace(burns=True)}
    refs = {name: f"{ref:08X}" for name, ref in (
        ("gate", 0xA0), ("house", 0x91), ("out", OUT), ("up", PORTAL))}
    # Out of it again, or from one of its places to another, a door is as good as any.
    assert {name for name, ref in refs.items() if atlas.into_oblivion(ref)} == {"gate"}
    assert not atlas.into_oblivion("00000BAD") and not atlas.into_oblivion(None)
    s = SimpleNamespace(world=atlas, names_index=SimpleNamespace(load_doors={*refs.values()}))
    assert {name for name, ref in refs.items() if skills.refuge(s, ref)} == {"house", "out", "up"}
    assert not skills.refuge(s, "000000FF")  # leads nowhere else
    assert vision.door_context(atlas, [], refs["gate"]) == {
        "leads_to": "a plane of Oblivion", "into_oblivion": True}
    assert "into_oblivion" not in vision.door_context(atlas, [], refs["house"])


# --- Where the lot has fallen, and no way back (AI-864) ---


def _urzara(cell, pos=AT_GATE, split=False):
    """Behind a gate whose land has lava. With `split` nobody gets back up the ledge in the first cave."""
    s = _shara(cell, pos)
    s.world._cells[LOW] = s.world._cells[LOW]._replace(burns=True)
    s.area_history = [f"{LOW:08X}", f"{cell:08X}"]
    if split:
        rooms = {CAVE: navgrid.NavGrid([(0, 0, 0), (500, 0, 0), (2500, 0, -900), (3000, 0, 0)],
                                       [[1], [0], [3], [2]])}
        whole = s.nav.for_cell
        s.nav = SimpleNamespace(for_cell=lambda c: rooms.get(c) or whole(c), for_world=s.nav.for_world)
    return s


def _through(s, cell, pos, to, at):
    vision.went_in(s, {"cell_id": f"{cell:08X}", "pos": pos}, {"cell_id": f"{to:08X}", "pos": at})


def test_a_door_drawn_by_lot_is_known_once_she_has_been_through():
    s = _urzara(LOW)
    _through(s, LOW, [1000.0, 50.0, 0.0], CAVE, [0.0, 90.0, 0.0])
    assert s._stash == {"lots": {f"{TUNNEL:08X}": "000000B1", "000000B1": f"{TUNNEL:08X}"}}
    portal = (6000.0, 0.0, 2000.0)

    def way(atlas):
        atlas.came_by = PLANE
        return [(int(step["ref"], 16), step["leads_to"])
                for step in doors(_nav(), atlas, LOW, AT_GATE, HIGH, portal)]

    assert way(s.world) == [(TUNNEL, "Hate Tunnels"), (0xB2, ask.BY_CHANCE)]
    s.world = _atlas()  # the next session starts from the save
    ask.came_by(s)
    assert way(s.world)[0] == (TUNNEL, "Hate Tunnels")
    by_ref = {(door.ref, door.link): door for door in s.world.by_chance}
    assert s.world.may_lead(by_ref[TUNNEL, 0xB1]) and not s.world.may_lead(by_ref[TUNNEL, 0xC1])
    assert not s.world.may_lead(by_ref[0xF1, 0xB1])  # that one has its other end
    assert s.world.may_lead(by_ref[MOUTH, 0xD4])
    assert [d["ref"] for d in doors(_nav(), s.world, LOW, AT_GATE, CAVE, None)] == [f"{TUNNEL:08X}"]
    assert len(doors(_nav(), s.world, LOW, AT_GATE, TWIN, None) or "no") > 1


def test_a_door_drawn_by_lot_says_where_it_led():
    """vanilla_new_good_051 went back to "explore the untried Nether Tunnels" and came out where it had been
    before. Both times the door was shown as a local gate (AI-1170)."""
    s = _urzara(LOW)
    tunnel = f"{TUNNEL:08X}"
    assert vision.door_context(s.world, [], tunnel) == {"passage": ask.BY_CHANCE}
    _through(s, LOW, [1000.0, 50.0, 0.0], CAVE, [0.0, 90.0, 0.0])
    seen = vision.door_context(s.world, [], tunnel)
    assert seen["leads_to"] == "Hate Tunnels" and seen["visited"] and "passage" not in seen
    back = vision.door_context(s.world, [f"{CAVE:08X}", f"{LOW:08X}"], tunnel)
    assert back["leads_to"] == "Hate Tunnels" and back["back_to_previous"]


def test_what_is_no_passage_of_a_drawn_door_is_not_taken_for_one():
    s = _urzara(LOW)
    _through(s, LOW, [3000.0, 0.0, 0.0], CAVE, [0.0, 0.0, 0.0])  # far from the door: a spell, or a script
    _through(s, FIELD, [9.0, 9.0, 0.0], 0x02, [0.0, 0.0, 0.0])
    assert s._stash == {}


def test_another_gate_leads_to_a_plane_drawn_anew():
    s = _urzara(LOW)
    s._stash.update(gate_in=0xA0, lots={"000000A2": "000000B1", "000000B1": "000000A2"})
    _through(s, FIELD, [0.0, 0.0, 0.0], LOW, AT_GATE)
    assert s._stash["lots"] and s.world.fallen[TUNNEL] == 0xB1
    s._stash["gate_in"] = 0xAF
    _through(s, FIELD, [0.0, 0.0, 0.0], LOW, AT_GATE)
    assert s._stash == {"gate_in": 0xA0} and s.world.fallen == {}


def test_from_a_cave_the_way_home_leads_to_the_gate_and_not_to_any_door_to_the_wastes():
    s = _urzara(DEEP, [500.0, 0.0, 0.0])  # beside the door to the upper terrace
    house = vision.survey(s, "house")[0]
    assert house["getting_there"]["ref"] == "000000D3" and "no_way" not in house


def test_when_no_way_back_to_the_gate_is_known_the_search_says_so():
    s = _urzara(DEEP, [500.0, 0.0, 0.0], split=True)
    s._stash["lots"] = {"000000D3": "000000B2", "000000B2": "000000D3", "000000B1": f"{TUNNEL:08X}",
                        f"{TUNNEL:08X}": "000000B1"}
    house = vision.survey(s, "house")[0]
    assert house["no_way"] == vision.NO_WAY_BACK and not house["can_approach"]
    gate = next(hit for hit in vision.survey(s, "oblivion gate") if hit.get("ref") == f"{OUT:08X}")
    assert gate["no_way"] == vision.NO_WAY_BACK and not gate["can_approach"]
    # With an end of the caves that she has not seen yet, there is still something to try.
    s._stash["lots"] = {}
    s.world.fallen = {}
    house = vision.survey(s, "house")[0]
    assert "no_way" not in house and house["can_approach"]


def test_a_dream_is_no_plane_behind_a_gate():
    s = _shara(DEEP, [500.0, 0.0, 0.0])  # no lava in its land
    assert s.world.gate_out(DEEP, 0x02, PLANE) is None
    assert _urzara(DEEP).world.gate_out(DEEP, 0x02, PLANE).ref == OUT


def test_cut_off_from_home_is_known_and_stays_so_off_the_paths():
    lots = {"000000D3": "000000B2", "000000B2": "000000D3", "000000B1": f"{TUNNEL:08X}",
            f"{TUNNEL:08X}": "000000B1"}
    s = _urzara(DEEP, [500.0, 0.0, 0.0], split=True)
    assert not ask.cut_off_from_home(s, s.cur)  # there are ends she has not seen
    s._stash["lots"] = lots
    assert ask.cut_off_from_home(s, s.cur)
    assert ask.cut_off_from_home(s, {**s.cur, "pos": [500.0, 0.0, 5000.0]})  # in a leap
    whole = _urzara(DEEP, [500.0, 0.0, 0.0])
    whole._stash["lots"] = lots
    assert not ask.cut_off_from_home(whole, whole.cur)
    at_gate = _urzara(LOW)
    assert not ask.cut_off_from_home(at_gate, at_gate.cur)
    home = _shara(FIELD)
    assert not ask.cut_off_from_home(home, home.cur)
