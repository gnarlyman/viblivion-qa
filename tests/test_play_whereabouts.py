"""AI-383: a person is where the last save has them, not where they stand when the game begins."""

import struct
from functools import partial
from types import SimpleNamespace

import pytest

from vibqa.compare.ess_diff import ChangeRecord
from vibqa.play import onward, switches, vision, whereabouts, world
from vibqa.play import protocol as P
from vibqa.play.state.memory import WorldMemory

HERO, LATE, GONE, UNSEEN, FALLEN, BROTHER = 0x30, 0x31, 0x32, 0x33, 0x34, 0x35


def _atlas():
    cells = {1: world._Cell("Camp", 60, (0, 0)), 2: world._Cell("Chapel", None, None),
             3: world._Cell("", 60, (3, 0))}

    def person(ref, name, cell=1, kind="NPC_"):
        return world._Record(ref, cell, kind, name, (10.0, 0.0, 5.0))

    return world.World(cells, {60: ""}, [
        person(HERO, "Savlian Matius"), person(GONE, "Valen Dreth"),
        person(LATE, "Antus Odiil", kind="ABSENT"), person(UNSEEN, "Rallus Odiil", kind="ABSENT"),
        person(FALLEN, "Captain Renault"),
        person(BROTHER, "Brother Martin", cell=2),
        world._Record(0x40, 1, "DOOR", "Savlian Matius's Tent", (20.0, 0.0, 5.0)),
        world._Record(0x48, 1, "DOOR", "Door to Chapel", (30.0, 0.0, 5.0), 0x49),
        world._Record(0x49, 2, "DOOR", "Door to Camp", (0.0, 0.0, 0.0), 0x48),
    ])


PLACES = {
    HERO: whereabouts.Place(2, (7.0, 8.0, 9.0), None, False),
    LATE: whereabouts.Place(60, (3 * 4096 + 5.0, 40.0, 0.0), 0x409, False),
    GONE: whereabouts.Place(2, (0.0, 0.0, 0.0), 0xC09, False),
    UNSEEN: whereabouts.Place(2, (0.0, 0.0, 0.0), None, False),  # in the save, and nothing says she is on
    FALLEN: whereabouts.Place(2, (1.0, 1.0, 1.0), None, True),
    BROTHER: whereabouts.Place(0x04000EC8, (1.0, 1.0, 1.0), None, False),  # a place of another plugin
}


def _names(hits):
    return [(h["name"], h["cell"], h["pos"]) for h in hits]


def test_the_save_tells_where_people_are() -> None:
    atlas, here = _atlas(), ("1", [0, 0, 0])
    old = atlas.search("Savlian Matius", *here)
    assert old[0]["cell"] == "00000001" and "at_save" not in old[0]
    hits = atlas.search("Savlian Matius", *here, where=PLACES.get)
    assert hits[0]["cell_name"] == "Chapel" and hits[0]["pos"] == [7.0, 8.0, 9.0] and hits[0]["at_save"]
    assert hits[1]["type"] == "DOOR" and "at_save" not in hits[1]
    # Brought on by a quest: never in the search without the save, and none for whom it says nothing.
    assert atlas.search("Odiil", *here) == []
    assert _names(atlas.search("Odiil", *here, where=PLACES.get)) == [
        ("Antus Odiil", "00000003", [3 * 4096 + 5.0, 40.0, 0.0])]
    assert atlas.search("Valen Dreth", *here) and not atlas.search("Valen Dreth", *here, where=PLACES.get)
    assert atlas.search("Captain Renault", *here, where=PLACES.get)[0]["dead"] is True
    martin = atlas.search("Brother Martin", *here, where=PLACES.get)[0]
    assert martin["cell_name"] == "Chapel" and "at_save" not in martin


def _record(ref, flags, data=b"", kind=50):
    return ChangeRecord(ref, kind, flags, 0, len(data), data)


def test_a_picked_plant_is_not_looked_for_again(monkeypatch, tmp_path) -> None:
    """batch1_knight_216 went to and fro between two Nirnroots that were picked long ago (AI-1165)."""
    cells = {1: world._Cell("Shore", 60, (0, 0))}
    atlas = world.World(cells, {60: ""}, [
        world._Record(ref, 1, kind, name, (10.0 * ref, 0.0, 5.0)) for ref, kind, name in (
            (1, "FLOR", "Nirnroot Plant"), (2, "FLOR", "Nirnroot Plant"), (3, "FLOR", "Nirnroot Plant"),
            (4, "FLOR", "Lady's Mantle"), (5, "ACTI", "Nirnroot Sign"))])
    flags = struct.pack("<I", 0xC09)
    kept = SimpleNamespace(form_ids=(), header_version=125, change_records=[
        _record(1, 0x1, flags, 49), _record(4, 0x10000, kind=49), _record(5, 0x1, flags, 49),
        _record(2, 0x1, struct.pack("<I", 0x409), 49)])
    monkeypatch.setattr(whereabouts.ess_diff, "parse_ess", lambda path: kept)
    (path := tmp_path / "save.ess").write_bytes(b"x")
    memory = WorldMemory()
    s = SimpleNamespace(
        world=atlas, world_memory=memory, gathered_plants=memory.gathered_plants, nav=None, seq=1,
        name_of=lambda *_: "Nirnroot Plant",
        cur={"cell_id": "00000001", "pos": [0.0, 0.0, 0.0], "ang": [0.0, 0.0, 0.0], "nearby": []})
    whereabouts.saved(s, path)
    # Off for good counts as gathered, wherever that is asked. One picked bare grows back.
    assert memory.gathered_plants == {"00000001"} and memory.bare_plants == {4}

    def found(query):
        return [hit["pos"][0] for hit in vision.survey(s, query) if hit["type"] == "FLOR"]

    assert found("nirnroot plant") == [20.0, 30.0] and found("lady's mantle") == []
    memory.gathered_plants.add("00000002")  # picked since
    assert found("nirnroot plant") == [30.0]
    # One that is loaded and still empty is none either.
    s.cur["nearby"] = [{"ref": "00000003", "base": "0000F001", "ft": 31, "pos": [30.0, 0.0, 5.0],
                        "destroyed": 1}]
    assert found("nirnroot plant") == []
    s.cur["nearby"][0]["destroyed"] = 0
    assert found("nirnroot plant") == [30.0]


def test_a_save_without_a_place_still_says_who_is_switched_off() -> None:
    """The body of Marz in the chapel of Bravil: off in the save, which says no more about it."""
    save = SimpleNamespace(form_ids=())
    place = whereabouts._place(save, _record(GONE, 0x68000001, struct.pack("<I", 0xC2AFF)))
    assert place.gone and place.cell == 0
    on = whereabouts._place(save, _record(LATE, 0x1, struct.pack("<I", 0x409)))
    assert on.brought_on and whereabouts._place(save, _record(HERO, 0x8000000)) is None
    atlas, here = _atlas(), ("1", [0, 0, 0])
    where = {GONE: place, LATE: on, HERO: on}.get
    assert atlas.search("Valen Dreth", *here, where=where) == []
    # Brought on, and never moved: where the files have them.
    assert _names(atlas.search("Antus Odiil", *here, where=where)) == [
        ("Antus Odiil", "00000001", [10.0, 0.0, 5.0])]
    assert "at_save" not in atlas.search("Savlian Matius", *here, where=where)[0]


def test_where_the_save_is_silent_the_switch_says_who_is_there() -> None:
    """Jak Silver is on the list of people from the start, and comes only when his lair is furnished."""
    marker, above = 0x70, 0x71
    hang = switches.Switches({GONE: (marker, False), HERO: (marker, True), BROTHER: (0x72, False),
                              marker: (above, False)}, frozenset({above}))
    s = SimpleNamespace(world=_atlas(), cur={}, switches=hang, saved_journal=None)
    assert [switches.keeps_out(s, ref) for ref in (GONE, HERO, BROTHER, LATE)] == [True, False, False, False]
    assert whereabouts.of(s)(GONE).gone and whereabouts.lost(s, GONE) and whereabouts.of(s)(HERO) is None
    s.saved_journal = SimpleNamespace(there=frozenset({marker}), off=frozenset())
    assert [switches.keeps_out(s, ref) for ref in (GONE, HERO)] == [False, True]
    s.saved_journal = SimpleNamespace(there=frozenset(), off=frozenset({marker}))
    assert [switches.keeps_out(s, ref) for ref in (GONE, HERO)] == [True, False]
    whereabouts.world_memory(s).met[GONE] = (1.0, whereabouts.Place(2, (1.0, 1.0, 1.0), 0, False))
    assert whereabouts.of(s)(GONE).gone  # a switch that is off now


def test_one_of_two_with_the_same_name_is_found_by_the_reference(monkeypatch) -> None:
    """The day jailor of Bruma was at work and could let batch1_knight_057 in. It was led to the night jailor,
    who was nearer, asleep, and has the same name (AI-839)."""
    day, night = 0x549B2, 0x549B3
    atlas = world.World({1: world._Cell("Barracks", None, None), 2: world._Cell("Dungeon", None, None)}, {}, [
        world._Record(night, 1, "NPC_", "Bruma Jailor", (10.0, 0.0, 0.0)),
        world._Record(day, 1, "NPC_", "Bruma Jailor", (900.0, 0.0, 0.0)),
        world._Record(0x41, 1, "DOOR", "Door to Dungeon", (50.0, 0.0, 0.0), 0x42),
        world._Record(0x42, 2, "DOOR", "Door to Barracks", (0.0, 0.0, 0.0), 0x41)])
    at_work = {day: whereabouts.Place(2, (70.0, 0.0, 0.0), None, False)}
    assert atlas.how_many("Bruma Jailor") == 2
    assert [h["pos"][0] for h in atlas.search("000549B2", "1", [0, 0, 0])] == [900.0]
    found = atlas.search("000549B2", "1", [0, 0, 0], where=at_work.get)
    assert _names(found) == [("Bruma Jailor", "00000002", [70.0, 0.0, 0.0])]
    assert atlas.search("000549B9", "1", [0, 0, 0], where=at_work.get) == []

    s = SimpleNamespace(world=atlas, nav=None, survey_query="", _stash={"hours": 4.0}, _onward_told={},
                        name_of=lambda ref, base: "Bruma Jailor", cur=dict(
                            cell_id="1", pos=[0, 0, 0], rot=[0, 0, 0], nearby=[], nearby_ok=True, cflags=1,
                            mode=1))
    monkeypatch.setattr(whereabouts, "read", lambda path: at_work.get)
    whereabouts.saved(s, "save.ess")
    rows = vision.survey(s, "000549B2")
    assert [(r["name"], r["cell_name"]) for r in rows] == [("Bruma Jailor", "Dungeon")]
    assert onward._found(rows, {"query": "000549B2"}) == 0
    to = {"query": "000549B2", "name": "Bruma Jailor", "type": "NPC_"}
    assert onward._look({"to": to})["why"] == "looking for Bruma Jailor from here"
    for ref, asks in ((night, None), (day, "000549B2")):
        s.cur.update(target={"ref": f"0x{ref:08X}"}, nearby=[
            dict(ref=f"0x{ref:08X}", ft=35, pos=[50.0, 0.0, 0.0], dead=0)])
        monkeypatch.setattr(onward.talk, "has_news", lambda session, ref: True)
        assert onward._to_ask(s, s.cur, {"to": to}) == asks


def test_the_news_says_how_old_it_is_and_puts_people_on_the_ground(monkeypatch) -> None:
    grid = SimpleNamespace(near=lambda x, y, r: [(90.0, 0), (40.0, 1)], pts=[(0, 0, 900.0), (0, 0, 77.0)],
                           adj=[[], []])
    s = SimpleNamespace(
        world=_atlas(), _stash={"hours": 4.0},
        nav=SimpleNamespace(for_world=lambda w: grid if w == 60 else None, for_cell=lambda _: None),
        cur=dict(cell_id="1", pos=[0, 0, 0], rot=[0, 0, 0], nearby=[], nearby_ok=True, cflags=0),
        name_of=lambda *_: None, survey_query="Odiil")
    monkeypatch.setattr(whereabouts, "read", lambda path: PLACES.get)
    assert vision.survey(s, "Odiil") == []  # no save yet
    whereabouts.saved(s, "save.ess")
    s._stash["hours"] = 9.0
    row = vision.compact(vision.survey(s, "Odiil"))[0]
    assert row["pos"][2] == 77 and row["seen"] == "here at the last save, 5 game hours ago"
    row = vision.compact(vision.survey(s, "Captain Renault"))[0]
    assert row["dead"] and row["seen"].startswith("dead here") and row["cell_name"] == "Chapel"


def test_a_newer_save_with_the_same_person_elsewhere_is_no_other_person() -> None:
    to = {"ref": None, "name": "Vilena Donton", "cell": "00000001"}
    hit = {"name": "Vilena Donton", "cell": "00000002"}
    assert not onward._same(hit, to, "3") and onward._same({**hit, "at_save": True}, to, "3")


def test_a_person_outdoors_far_away_is_placed_by_the_note_of_the_world(monkeypatch) -> None:
    def record(flags, data):
        return ChangeRecord(HERO, 50, flags, 0, len(data), data)

    save = SimpleNamespace(form_ids=(0, 0x1234), header_version=125)
    parsed = {"extras": ((79, 0), (0x11, 60)), "form_flags": 0x409, "actor_tail": {"life_state": 2}}
    monkeypatch.setattr(whereabouts.ess_diff, "_parse_world_actor_or_refr", lambda rec, ess: parsed)
    spot = struct.pack("<I3f", 0, 1.0, 2.0, 0.0)
    place = whereabouts._place(save, record(0x4, spot))
    assert place[:4] == (60, (1.0, 2.0, 0.0), 0x409, True) and place.brought_on and not place.gone
    inside = whereabouts._place(save, record(0x80000004, bytes(16) + struct.pack("<I3f", 1, 1.0, 2.0, 3.0)))
    assert inside.cell == 0x1234 and inside.pos == (1.0, 2.0, 3.0)
    assert whereabouts._place(save, record(0x4, spot[:5])) is None  # cut short
    assert whereabouts._place(save, record(0x40, spot)) is None  # never moved
    assert whereabouts.read(None) is None


def _chapel():
    """A chapel with a door to the camp, and Martin beside that door."""
    atlas = world.World(
        {1: world._Cell("Camp", 60, (0, 0)), 2: world._Cell("Chapel", None, None)}, {60: ""},
        [world._Record(BROTHER, 2, "NPC_", "Brother Martin", (900.0, 0.0, 0.0)),
         world._Record(0x41, 2, "DOOR", "Door to Camp", (1000.0, 0.0, 0.0), 0x42),
         world._Record(0x42, 1, "DOOR", "Door to Chapel", (50.0, 60.0, 5.0), 0x41)])
    s = SimpleNamespace(world=atlas, nav=None, survey_query="", _stash=None,
                        name_of=lambda ref, base: {0x35: "Brother Martin", 0x41: "Door to Camp"}.get(
                            int(ref or "0", 16)))
    martin = dict(ref="0x35", ft=35, pos=[900.0, 0.0, 0.0], dead=0)
    door = dict(ref="0x41", ft=24, pos=[1000.0, 0.0, 0.0])
    s.cur = dict(mode=1, cell_id="2", cflags=1, pos=[0.0, 0.0, 0.0], rot=[0, 0, 0], nearby_ok=True, hp=9.0,
                 nearby=[martin, door])
    return s, martin, door


def test_who_leaves_by_a_door_before_her_eyes_is_behind_it(monkeypatch) -> None:
    s, martin, door = _chapel()
    monkeypatch.setattr(whereabouts, "read", lambda path: {
        BROTHER: whereabouts.Place(2, (900.0, 0.0, 0.0), None, False)}.get)
    whereabouts.saved(s, "save.ess")
    before, s.cur = s.cur, {**s.cur, "nearby": [door]}
    # Not there, and nobody saw him go: the save is no help, for she would see him if he were still here.
    assert all(h["type"] not in ("NPC_", "SPAWN") for h in vision.survey(s, "Brother Martin"))
    whereabouts.observe(s, before, s.cur)
    row = vision.compact(vision.survey(s, "Brother Martin"))[0]
    assert row["cell_name"] == "Camp" and row["seen"] == "you saw them leave through Door to Camp"
    assert whereabouts.left(s, "00000035").door == "00000041"
    whereabouts.observe(s, s.cur, before)  # he is back
    assert whereabouts.left(s, "00000035") is None
    whereabouts.observe(s, before, s.cur)
    whereabouts.saved(s, "newer.ess")  # it knows where he went from there
    assert whereabouts.left(s, "00000035") is None


def test_the_next_of_many_with_one_name_is_found_past_the_dead(monkeypatch) -> None:
    """Ten fighters in the Tournament of Ten Bloods are called Boethia's Chosen. With three of them dead near
    her the search named nobody else, and Veyra went from body to body for ten minutes."""
    atlas = world.World(
        {1: world._Cell("Ring", 60, (0, 0)), 2: world._Cell("Ring", 60, (9, 0))}, {60: "Ring"},
        [world._Record(ref, 1, "NPC_", "Chosen", (5.0, 5.0, 0.0)) for ref in range(0x50, 0x5A)])
    at = {ref: whereabouts.Place(60, (36900.0 + ref, 5.0, 0.0), None, False) for ref in range(0x53, 0x5A)}
    monkeypatch.setattr(whereabouts, "read", lambda path: at.get)
    s = SimpleNamespace(world=atlas, nav=None, survey_query="", _stash={"hours": 4.0},
                        name_of=lambda ref, base: "Chosen", cur=dict(
                            cell_id="1", pos=[0, 0, 0], rot=[0, 0, 0], nearby_ok=True, cflags=0, mode=1,
                            nearby=[dict(ref=f"0x{ref:08X}", ft=35, pos=[50.0, 0.0, 0.0], dead=1)
                                    for ref in range(0x50, 0x53)]))
    whereabouts.saved(s, "save.ess")
    rows = vision.survey(s, "Chosen")
    assert len(rows) == 8 and [row.get("dead") for row in rows[-2:]] == [None, True]
    assert sorted(row["at_save"] for row in rows[:7]) == [f"{ref:08X}" for ref in range(0x53, 0x5A)]
    gone = whereabouts.Place(0, (1.0, 1.0, 0.0), None, True)  # a body in no known cell
    hits = atlas.search("Chosen", "1", [0, 0, 0], limit=99, where={0x55: gone}.get)
    hit, = [h for h in hits if h.get("at_save")]
    assert hit["dead"] and hit["at_save"] == "00000055"


def test_who_is_not_where_the_save_had_them_is_looked_for_elsewhere(monkeypatch) -> None:
    """AI-615: rt_life_12 went in and out of one wing of the temple four times, and then to a Martina."""
    s, martin, door = _chapel()
    s.world = world.World(
        {1: world._Cell("Camp", 60, (0, 0)), 2: world._Cell("Chapel", None, None),
         3: world._Cell("Hall", None, None), 4: world._Cell("Library", None, None)}, {60: ""},
        [world._Record(BROTHER, 2, "NPC_", "Brother Martin", (900.0, 0.0, 0.0)),
         world._Record(0x36, 2, "NPC_", "Martina Floria", (10.0, 0.0, 0.0)),
         world._Record(0x41, 2, "DOOR", "Door to Camp", (1000.0, 0.0, 0.0), 0x42),
         world._Record(0x42, 1, "DOOR", "Door to Chapel", (50.0, 60.0, 5.0), 0x41),
         world._Record(0x43, 4, "DOOR", "Door", (7.0, 7.0, 7.0))],
        schedules={"00000035": [[8, 4, 4, False, []], [8, 4, 3, True, [[0x99, 0, 50]]]]})
    monkeypatch.setattr(whereabouts, "read", lambda path: {
        BROTHER: whereabouts.Place(2, (900.0, 0.0, 0.0), None, False)}.get)

    def where(query="Martin"):
        return [(h["name"], h.get("cell_name") or h["cell"], h.get("seen"))
                for h in vision.survey(s, query) if h["type"] in ("NPC_", "SPAWN")]

    # She met him in the hall, slept, and the save of the morning has him in the chapel.
    hall = {**s.cur, "cell_id": "3", "game_hour": 9.0}
    whereabouts.observe(s, hall, hall)
    s._stash = {"hours": 8.0}
    whereabouts.saved(s, "save.ess")
    s.cur = {**s.cur, "cell_id": "1", "cflags": 0, "nearby": [], "game_hour": 9.0}
    assert where() == [("Brother Martin", "Chapel", "here at the last save, within the last hour or so")]
    s.cur = {**s.cur, "cell_id": "2", "cflags": 1, "nearby": [door]}
    assert where() == [("Brother Martin", "Hall", "where you last saw them")]
    s.cur = {**s.cur, "cell_id": "1", "cflags": 0, "nearby": []}
    assert where()[0][1] == "Hall"  # outside again she does not go back into the chapel
    s.cur = {**s.cur, "cell_id": "3", "cflags": 1}
    assert where() == [("Brother Martin", "Library", "where they spend this hour of the day")]
    s.cur = {**s.cur, "cell_id": "4"}
    assert where() == []  # and now nobody knows
    s._stash = {"hours": 8.0 + whereabouts._LOOK_AGAIN + 1}
    assert where()[0][1] == "Chapel"  # some hours later it is worth another look
    # What she saw after that save is newer than the save.
    whereabouts.observe(s, hall, hall)
    s.cur = {**s.cur, "cell_id": "1", "cflags": 0}
    assert where()[0][1:] == ("Hall", "where you last saw them")
    assert where("Martina")[0][0] == "Martina Floria"


def test_hours_later_a_person_is_where_their_day_has_taken_them(monkeypatch) -> None:
    """AI-632: rt_life_14 looked for the Countess of Anvil on her throne at half past six in the evening."""
    s, _, _ = _chapel()
    s.world = world.World(
        {1: world._Cell("Camp", 60, (0, 0)), 2: world._Cell("Hall", None, None),
         3: world._Cell("Royal Quarters", None, None)}, {60: ""},
        [world._Record(0x35, 2, "NPC_", "Countess", (900.0, 0.0, 0.0)),
         world._Record(0x41, 2, "DOOR", "Door", (1.0, 0.0, 0.0), 0x42),
         world._Record(0x42, 1, "DOOR", "Door", (50.0, 60.0, 5.0), 0x41),
         world._Record(0x43, 3, "DOOR", "Door", (7.0, 7.0, 7.0))],
        schedules={"00000035": [[8, 8, 2, False, []], [0, 24, 3, False, []]]})
    spot = [whereabouts.Place(2, (900.0, 0.0, 0.0), None, False)]
    monkeypatch.setattr(whereabouts, "read", lambda path: {0x35: spot[0]}.get)
    s._stash = {"hours": 9.0}
    whereabouts.saved(s, "save.ess")

    def at(hours):
        s._stash, s.cur = {"hours": hours}, {**s.cur, "game_hour": hours % 24, "cell_id": "1", "cflags": 0}
        return whereabouts.of(s)(0x35)

    assert at(9.4).cell == at(13.0).cell == 2 and not at(13.0).news
    assert at(18.5).cell == 3 and at(18.5).news == "where they spend this hour of the day"
    assert at(33.0).cell == 2  # the next morning
    spot[0] = spot[0]._replace(cell=1)  # at nine she was not where her day has her: nobody knows why
    assert at(18.5).cell == 1
    # With the sheep by day. Of people outdoors the save names only the land (AI-1191).
    s.world._schedules["00000035"] = [[8, 8, 1, False, [], [40.0, 50.0, 0.0]], [0, 24, 2, False, []]]
    spot[0] = whereabouts.Place(60, (45.0, 60.0, 0.0), None, False)
    assert at(12.0).pos == (45.0, 60.0, 0.0) and at(18.5).cell == 2
    spot[0] = whereabouts.Place(2, (900.0, 0.0, 0.0), None, False)
    s._stash = {"hours": 30.0}
    whereabouts.saved(s, "save.ess")
    assert at(33.0)[:2] == (1, (40.0, 50.0, 0.0))


def test_not_everyone_who_is_out_of_sight_has_left_by_a_door() -> None:
    s, martin, door = _chapel()
    before = s.cur
    for change, after in (({}, {"pos": [700.0, 0.0, 0.0]}),  # she was moved herself
                          ({}, {"cell_id": "1"}), ({}, {"mode": 2}), ({}, {"nearby_ok": 0}),
                          ({"nearby": [{**martin, "pos": [500.0, 0.0, 0.0]}, door]}, {}),  # far from it
                          ({"nearby": [{**martin, "dead": 1}, door]}, {}),
                          ({"cflags": 0, "pos": [-3000.0, 0.0, 0.0]}, {"pos": [-3000.0, 0.0, 0.0]})):
        whereabouts.observe(s, {**before, **change}, {**before, "nearby": [door], **after})
        assert whereabouts.left(s, "00000035") is None, (change, after)


def test_a_creature_that_the_quest_switches_on_is_found_too(monkeypatch) -> None:
    """The Gatekeeper stands there once for each range of levels, and life_01_050 was led to a skeleton."""
    records = [SimpleNamespace(form_id=r, form_type=kind) for r, kind in ((LATE, 50), (HERO, 51), (GONE, 49))]
    save = SimpleNamespace(change_records=records)
    monkeypatch.setattr(whereabouts.ess_diff, "parse_ess", lambda path: save)
    whereabouts._people.cache_clear()
    assert set(whereabouts._people("a.ess", 1, 1)[1]) == {LATE, HERO}
    whereabouts._people.cache_clear()


def test_the_dead_and_the_gone_serve_nobody(monkeypatch) -> None:
    """batch1_good_157 waited 33 hours at the shop of a dead smith, whom the list of merchants named first."""
    atlas = _atlas()
    trade = {"offers": ["Armor merchant", "Repair service"]}
    atlas.providers = {P.fmt_id(ref): trade for ref in (HERO, GONE, FALLEN)}
    atlas._providers = [r for r in atlas._persons.values() if r.ref in (HERO, GONE, FALLEN)]
    everyone = {"Savlian Matius", "Valen Dreth", "Captain Renault"}

    def listed():
        here, about = ("1", [0, 0, 0]), dict.fromkeys(atlas.providers, {})
        rows = atlas.service_locations("armor merchant", *here, set(), 8)
        assert rows and {r["name"] for r in atlas.provider_rows(about, *here, 8)} == {r["name"] for r in rows}
        assert {r["name"] for r in atlas.smiths(*here)} == {r["name"] for r in rows}
        return {r["name"] for r in rows}

    assert listed() == everyone
    s = SimpleNamespace(world=atlas, _stash={"hours": 1.0})
    atlas.lost = partial(whereabouts.lost, s)
    assert listed() == everyone  # no save yet
    monkeypatch.setattr(whereabouts, "read", lambda path: PLACES.get)
    whereabouts.saved(s, "save.ess")
    assert listed() == {"Savlian Matius"}
    assert whereabouts.all_dead(s, "Captain Renault") and not whereabouts.all_dead(s, "Savlian Matius")
    assert not whereabouts.all_dead(s, "Valen Dreth") and not whereabouts.all_dead(s, "Nobody")
    people = ("Captain Renault", "Savlian Matius", "Nobody")
    assert [whereabouts.not_in_world(s, name) for name in people] == [True, False, False]
    assert "Neither searching nor waiting" in vision.nobody_there(s, "living Captain Renault")
    assert vision.nobody_there(s, "Savlian Matius") is None
    off = vision.nobody_there(s, "Valen Dreth")
    assert "not come yet" in off and "is dead" not in off
    ref = atlas.people_called("Captain Renault")[0]
    whereabouts.world_memory(s).met[ref] = (2.0, None)  # met after that save
    assert not whereabouts.not_in_world(s, "Captain Renault")


def test_a_beast_is_where_the_save_has_it_and_dead_once_she_has_seen_it_so() -> None:
    """Of the trolls of two caves she had killed all but two. The search knew only where each began."""
    troll, other = 0x4D049, 0x4D04A
    cells = {1: world._Cell("Swampy Cave", None, None), 2: world._Cell("Dry Rock Run", None, None)}
    atlas = world.World(cells, {}, [
        world._Record(ref, 1, "CREA", "Swamp Troll", (float(ref), 0.0, 0.0)) for ref in (troll, other)])
    atlas.behind = lambda ref: None
    places = {ref: whereabouts.Place(1, (5.0, 6.0, 7.0), None, False) for ref in (troll, other)}
    body = {"ref": f"0x{troll:08X}", "ft": 36, "dead": 1, "pos": [0.0, 0.0, 0.0]}
    made = {**body, "ref": "0xFF000001"}
    session = SimpleNamespace(world=atlas, _stash={}, cur={
        "cell_id": "0x00000001", "mode": 1, "pos": [0.0, 0.0, 0.0], "nearby": [body, made]})
    for _ in range(2):
        whereabouts._meet(session, session.cur)
    assert session._stash["seen_dead"] == [troll]

    def where(ref):
        place = places.get(ref)
        return place and place._replace(dead=ref in session._stash["seen_dead"])

    hits = {h["at_save"]: h for h in atlas.search("Swamp Troll", "2", [0, 0, 0], where=where)}
    assert hits[P.fmt_id(troll)]["dead"] is True and "dead" not in hits[P.fmt_id(other)]
    assert hits[P.fmt_id(other)]["pos"] == [5.0, 6.0, 7.0] and hits[P.fmt_id(other)]["type"] == "SPAWN"
    body["dead"] = 0  # days later another one lives there
    whereabouts._meet(session, session.cur)
    assert session._stash["seen_dead"] == []


STAFF, CHIEF, CHEST = 0x51, 0x52, 0x53


@pytest.mark.parametrize("named", [True, False])
def test_a_taken_thing_that_nobody_has_any_more_is_gone(monkeypatch, tmp_path, named) -> None:
    """In the save of vanilla_new_knight_058 no record referred to it, and the session ended by an error."""
    forms = (0, STAFF if named else 0x99, CHIEF, 2)
    kept = SimpleNamespace(form_ids=forms, header_version=125, change_records=[
        _record(STAFF, 0x44000021, struct.pack("<IHBI", 0x4042B, 1, 0x22, 2), 49),
        _record(CHIEF, 0x4, struct.pack("<I6f", 3, 7.0, 8.0, 9.0, 0.0, 0.0, 0.0), 51)])
    monkeypatch.setattr(whereabouts.ess_diff, "parse_ess", lambda path: kept)
    (path := tmp_path / "save.ess").write_bytes(b"x")
    memory = WorldMemory()
    memory.last_save = (path, 0.0)
    assert whereabouts.thing(SimpleNamespace(world=None, world_memory=memory), STAFF).gone


@pytest.mark.parametrize("owner, keeps, where, says", [
    (CHIEF, True, (2, (7.0, 8.0, 9.0), CHIEF, False), True),  # with him, wherever he is by now
    (CHEST, True, (2, (30.0, 0.0, 5.0), CHEST, True), True),
    (CHIEF, False, None, True),  # risen again without it
    (P.PLAYER_REF, True, None, True),
    (CHIEF, True, (2, (7.0, 8.0, 9.0), CHIEF, False), False),  # only his record tells (vanilla_new_good_066)
    (CHEST, True, (2, (30.0, 0.0, 5.0), CHEST, True), False),
    (CHIEF, False, None, False),
])
def test_a_thing_that_somebody_picked_up_is_with_them(
        monkeypatch, tmp_path, owner, keeps, where, says) -> None:
    """Goblin chief 0002FEF1 took the staff that "Goblin Trouble" is about (vanilla_new_knight_052). `says`:
    whether the record of the staff names him."""
    atlas = world.World({1: world._Cell("Camp", 60, (0, 0)), 2: world._Cell("Hall", None, None)}, {60: ""}, [
        world._Record(STAFF, 1, "WEAP", "Totem Staff", (10.0, 0.0, 5.0)),
        world._Record(CHIEF, 1, "CREA", "War Chief", (20.0, 0.0, 5.0)),
        world._Record(CHEST, 2, "CONT", "Chest", (30.0, 0.0, 5.0))])
    forms = (0, STAFF, owner, 2)
    has = struct.pack("<BI", 0x22, 1) if keeps else b""
    kept = SimpleNamespace(form_ids=forms, header_version=125, change_records=[
        # The bytes of the staff's record in that save.
        _record(STAFF, 0x44000021, struct.pack("<IHBI", 0x4042B, 1, 0x22, 2) if says else struct.pack(
            "<IH", 0x4042B, 0), 49),
        _record(CHIEF, 0x4, struct.pack("<I6f", 3, 7.0, 8.0, 9.0, 0.0, 0.0, 0.0) + (
            has if owner == CHIEF else b""), 51),
        _record(CHEST, 0x08000000, has if owner == CHEST else b"", 49)])
    monkeypatch.setattr(whereabouts.ess_diff, "parse_ess", lambda path: kept)
    (path := tmp_path / "save.ess").write_bytes(b"x")
    memory = WorldMemory()
    memory.last_save = (path, 0.0)
    s = SimpleNamespace(world=atlas, world_memory=memory, nav=None, name_of=lambda ref, base: "War Chief",
                        cur={"cell_id": "1", "pos": [0.0, 0.0, 0.0], "nearby": []})
    place = whereabouts.thing(s, STAFF)
    assert place.gone if where is None else (place.cell, place.pos, place.holder, place.kept) == where
    for asked in ("totem staff", f"{STAFF:08x}"):
        hits = whereabouts.label(s, atlas.search(asked, "1", [0, 0, 0], where=whereabouts.of(s)))
        assert [(h["cell"], h["pos"], h["seen"]) for h in hits] == ([] if where is None else [
            ("00000002", list(where[1]), f"War Chief ({owner:08X}) has it by the last save")])
    assert whereabouts.thing(s, CHEST) is None and whereabouts.thing(s, 0x77) is None
