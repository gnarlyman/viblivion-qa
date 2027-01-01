"""AI-391: spots a quest waits for her to come to, read from the quest scripts."""

import struct
from types import SimpleNamespace

from vibqa.play import quest_log, quest_spots, vision
from vibqa.play import world as W
from vibqa.play.quest_spots import Spot

LEGACY = """scriptname MS_16AScript
short foundWeatherleah
begin gamemode
;This triggers journal 20
if foundWeatherleah == 0
	if Player.GetDistance WeatherleahExteriorMarker <= 1000
		set foundWeatherleah to 1
	endif
endif
if getstagedone ms16A 20 == 0
	if ( GetStage MS16A >= 10 ) && ( foundWeatherleah == 1 )
		setstage mS16A 20
	endif
endif
end
"""
TAMRIEL, PERSISTENT, HILL, HOUSE = 0x3C, 0x23777, 0x7C15, 0x900
AT = (-75469.0, 51311.0, 9597.0)


def _sub(tag, data):
    return tag + struct.pack("<H", len(data)) + data


def _rec(tag, form, *subs):
    body = b"".join(subs)
    return tag + struct.pack("<IIII", len(body), 0, form, 0) + body


def _group(label, kind, *rows):
    body = b"".join(rows)
    return b"GRUP" + struct.pack("<I4sII", 20 + len(body), label, kind, 0) + body


def _master(path):
    cell = struct.pack("<I", PERSISTENT)
    path.write_bytes(
        _rec(b"TES4", 0)
        + _group(b"SCPT", 0, _rec(b"SCPT", 0x10, _sub(b"SCTX", LEGACY.encode() + b"\0")))
        + _group(b"QUST", 0, _rec(b"QUST", 0x2B8DB, _sub(b"EDID", b"MS16A\0"), _sub(b"SCRI", b"\x10\0\0\0"),
                                  _sub(b"FULL", b"Legacy Lost\0")))
        + _group(cell, 6, _rec(b"REFR", 0x3F27B, _sub(b"EDID", b"WeatherleahExteriorMarker\0"),
                               _sub(b"DATA", struct.pack("<6f", *AT, 0, 0, 0)))))
    return path


def _script(condition, line="setstage MQ 20"):
    return f"begin gamemode\nif {condition}\n{line}\nendif\nend\n"


def test_a_flag_that_her_coming_sets_leads_to_the_stage(tmp_path):
    known = quest_spots.load(_master(tmp_path / "a.esm"))
    spot, = known[0x2B8DB]
    assert (spot.ref, spot.cell, spot.radius, spot.stage) == ("0003F27B", PERSISTENT, 1000.0, 20)
    assert spot.pos == AT
    assert [spot.waits(n) for n in (None, 5, 10, 18, 20, 40)] == [False, False, True, True, False, False]


def test_only_a_spot_where_her_coming_is_enough():
    def read(condition):
        return quest_spots.read(_script(condition), "mq")

    assert read("( getstage MQ == 10 ) && ( player.getdistance Cave < 500 )") == [
        ("cave", 500.0, 20, (("==", 10),))]
    assert read("player.getdistance Cave <= 500 && once == 0 && getstage other >= 0")
    for more in ("BurdRef.GetDistance Cave < 500", "player.getitemcount Staff == 0", "stoneGone == 1",
                 "getstage other >= 30"):
        assert not read(f"player.getdistance Cave < 500 && {more}"), more
    assert not read("player.getdistance Cave < 500 || getstage MQ == 10")
    assert not read("player.getdistance Cave > 500")
    assert not quest_spots.read(_script("player.getdistance Cave < 500", "setstage other 20"), "mq")
    assert not quest_spots.read(
        "begin gamemode\nif player.getdistance Cave < 500\nelse\nsetstage mq 20\nendif\nend", "mq")


def _world():
    cells = {HILL: W._Cell("", TAMRIEL, (-19, 12)), PERSISTENT: W._Cell("", TAMRIEL, None),
             HOUSE: W._Cell("House", None, None)}
    outside = W._Record(0xA1, HILL, "DOOR", "Door", (-75000.0, 51000.0, 9597.0), link=0xA2)
    inside = W._Record(0xA2, HOUSE, "DOOR", "Door", (0.0, 0.0, 0.0), link=0xA1)
    map_marker = W._Record(0xA3, HILL, "PLACE", "Weatherleah", (-75400.0, 52400.0, 9597.0))
    return W.World(cells, {TAMRIEL: "Tamriel"}, [outside, inside, map_marker])


def _session(stage=18, *, pos=(-75400.0, 52400.0, 9597.0), cell=HILL, spots=None):
    quests = {0x2B8DB: quest_log.Quest("Legacy Lost", ())}
    spots = spots or (Spot("0003F27B", AT, PERSISTENT, 1000.0, 20, (("<", 20), (">=", 10))),)
    return SimpleNamespace(
        quest_spots={0x2B8DB: spots}, quest_catalog=quests, completed_quests=[], _stash={}, world=_world(),
        saved_journal=quest_log.SavedJournal(((0x2B8DB, stage, 0),), 0x2B8DB), nav=None, new_game=True,
        cur={"cell_id": f"0x{cell:08X}", "pos": list(pos), "mode": 1, "nearby": [],
             "cflags": int(cell == HOUSE)},
        name_of=lambda *_: None)


def test_the_title_of_the_quest_finds_the_spot():
    session = _session()
    hit, = vision.survey(session, "Legacy Lost")
    assert (hit["type"], hit["name"], hit["cell"], hit["can_approach"]) == (
        "SPOT", "Legacy Lost", "00007C15", True)
    assert tuple(hit["pos"]) == AT
    assert quest_spots.how(session, "Legacy Lost") == (
        'It goes on once you get to a spot (Near Weatherleah). travel with query "Legacy Lost" goes to that '
        "spot.")
    # From inside a house the door comes first.
    hit, = vision.survey(_session(cell=HOUSE, pos=(0.0, 0.0, 0.0)), "legacy lost")
    assert hit["getting_there"]["ref"] == "000000A2"


def test_close_by_she_is_told_and_once_there_no_longer():
    # Shara stood at 1,031 units, and the script waits for 1,000.
    session = _session(pos=(AT[0], AT[1] + 1031.0, AT[2]))
    note = quest_spots.told(session, session.cur)
    assert note.startswith("Legacy Lost goes on at a spot close by, about 1 m further on.")
    session.cur["pos"] = [AT[0], AT[1] + 900.0, AT[2]]
    assert quest_spots.told(session, session.cur) is None
    session.cur["pos"] = [AT[0], AT[1] + 1500.0, AT[2]]
    assert quest_spots.told(session, session.cur) is None and quest_spots.how(session, "Legacy Lost") is None


def test_a_spot_far_off_or_through_a_door_is_not_close():
    for far in (_session(pos=(AT[0], AT[1] + 9000.0, AT[2])), _session(cell=HOUSE, pos=(0.0, 0.0, 0.0))):
        assert quest_spots.told(far, far.cur) is None and quest_spots.waiting(far)


def test_ways_are_looked_for_only_to_quests_that_go_on_close_by(monkeypatch):
    """Of 319 health 233 were gone in the seconds that the ways to every quest of the land took."""
    asked = []
    session = _session(pos=(AT[0], AT[1] + 9000.0, AT[2]))
    monkeypatch.setattr(session.world, "spots", lambda places, *_: asked.append(places) or [])
    assert quest_spots.told(session, session.cur) is None and not asked
    session.cur["pos"] = [AT[0], AT[1] + 1500.0, AT[2]]
    quest_spots.told(session, session.cur)
    assert [name for (_, name, *_), in asked] == ["Legacy Lost"]


def test_the_next_spot_only_and_none_of_a_quest_that_is_over():
    spots = (Spot("00000001", AT, PERSISTENT, 500.0, 40, ((">=", 10),)),
             Spot("00000002", AT, PERSISTENT, 500.0, 30, ((">=", 10),)))
    session = _session(spots=spots)
    assert [spot.stage for _, spot in quest_spots.waiting(session)] == [30]
    session.cur.update(active_quest="0x0002B8DB", active_quest_stage=30)  # the screen is newer than the save
    assert [spot.stage for _, spot in quest_spots.waiting(session)] == [40]
    session.completed_quests = ["Legacy Lost"]
    assert quest_spots.waiting(session) == []
    assert quest_spots.waiting(SimpleNamespace()) == []


ZONE_SCRIPT = """scn SE03ZoneScript
begin onTrigger Player
	if getstage SE03 == 20
		GrommokRef.moveto RoomMarker
	endif
end
"""


def _zone(path, *floor):
    """A box that nobody sees stands on its edge, its middle 92 above the floor."""
    cell = struct.pack("<I", HOUSE)
    aim = struct.pack("<II", 0x749DE, 0)
    condition = struct.pack("<B3xfIII", 0, 20.0, quest_spots.GET_STAGE, 0x17D0F, 0)
    path.write_bytes(
        _rec(b"TES4", 0)
        + _group(b"SCPT", 0, _rec(b"SCPT", 0x11, _sub(b"SCTX", ZONE_SCRIPT.encode() + b"\0")))
        + _group(b"ACTI", 0, _rec(b"ACTI", 0x74928, _sub(b"MODL", b"Dungeons\\Misc\\TrigZone01.NIF\0"),
                                  _sub(b"MODB", struct.pack("<f", 309.2)), _sub(b"SCRI", b"\x11\0\0\0")))
        + _group(b"QUST", 0, _rec(b"QUST", 0x17D0F, _sub(b"EDID", b"SE03\0"),
                                  _sub(b"FULL", b"Baiting the Trap\0"), _sub(b"QSTA", aim),
                                  _sub(b"CTDA", condition)))
        + _group(cell, 6, _rec(b"REFR", 0x749DE, _sub(b"NAME", struct.pack("<I", 0x74928)),
                               _sub(b"XSCL", struct.pack("<f", 0.74)),
                               _sub(b"DATA", struct.pack("<6f", -754.0, 4244.0, 76.0, 0, 4.71, 0))),
                 _rec(b"PGRD", 0x30, _sub(b"PGRP", b"".join(struct.pack("<3f4x", *p) for p in floor)))))
    return path


def test_a_zone_that_a_quest_points_at_is_a_spot_to_stand_in(tmp_path):
    """The third room of "Baiting the Trap" waits for her in a box without a name between two dead switches.
    rt_life_04 looked for a button for six minutes (AI-584)."""
    room = [(-467.0, 4151.0, -272.0), (-1151.0, 4244.0, -16.0)]  # the room below is nearer
    spot, = quest_spots.load(_zone(tmp_path / "a.esm", *room))[0x17D0F]
    assert (spot.ref, spot.cell, spot.stage, spot.zone) == ("000749DE", HOUSE, 21, True)
    assert spot.pos == (-754.0, 4244.0, -16.0) and 71 < spot.radius < 73
    assert [spot.waits(n) for n in (15, 20, 25)] == [False, True, False]
    bare, = quest_spots.load(_zone(tmp_path / "b.esm"))[0x17D0F]
    assert bare.pos[2] == 76.0  # no path tells how high the floor is


def _marks(path, *asks, name=b"", kind=b"STAT"):
    """"Ulterior Motives": the quest points at a mark on the ground, and only at one stage."""
    aim, mark = struct.pack("<II", 0x3567E, 0), 0x34
    conditions = [_sub(b"CTDA", struct.pack("<B3xfIII", 0, n, quest_spots.GET_STAGE, 0x3564F, 0))
                  for n in asks]
    path.write_bytes(
        _rec(b"TES4", 0)
        + _group(kind, 0, _rec(kind, mark, _sub(b"EDID", b"XMarkerHeading\0"), *(
            [_sub(b"FULL", name + b"\0")] if name else [])))
        + _group(b"QUST", 0, _rec(b"QUST", 0x3564F, _sub(b"EDID", b"MG09Motives\0"),
                                  _sub(b"FULL", b"Ulterior Motives\0"), _sub(b"QSTA", aim), *conditions))
        + _group(struct.pack("<I", PERSISTENT), 6, _rec(
            b"REFR", 0x3567E, _sub(b"NAME", struct.pack("<I", mark)),
            _sub(b"DATA", struct.pack("<6f", *AT, 0, 0, 0)))))
    return path


def test_a_place_without_a_name_that_a_quest_points_at_is_found_by_its_title(tmp_path):
    """Mercator said "north of the Cursed Mine, after 2 AM". rt_shara_52 waited at its door (AI-705)."""
    spots = quest_spots.load(_marks(tmp_path / "a.esm", 30.0))[0x3564F]
    assert [(s.ref, s.pos, s.cell, s.aim, s.asks) for s in spots] == [
        ("0003567E", AT, PERSISTENT, True, (("==", 30),))]
    assert not quest_spots.load(_marks(tmp_path / "b.esm")).get(0x3564F)  # one of several: which is not known
    assert not quest_spots.load(_marks(tmp_path / "c.esm", 30.0, name=b"Statue")).get(0x3564F)
    s = _session(30, spots=spots)
    hit, = vision.survey(s, "Legacy Lost")
    assert tuple(hit["pos"]) == AT and hit["type"] == "SPOT"
    assert quest_spots.how(s, "Legacy Lost") is None and quest_spots.aim(s, "Legacy Lost") == (
        'It points at a spot now (Near Weatherleah). travel with query "Legacy Lost" goes to that spot.')
    s.cur["pos"] = list(AT)
    assert quest_spots.told(s, s.cur) is None and quest_spots.aiming(s)  # it stays: she comes back at 2 AM
    assert not quest_spots.aiming(_session(20, spots=spots))


def test_a_chest_or_door_that_only_the_quest_marks_is_named(tmp_path):
    """The journal speaks of "an old sack" under the Great Oak, and nothing else said which one (AI-1178)."""
    sack, = quest_spots.load(_marks(tmp_path / "a.esm", 30.0, name=b"Old Sack", kind=b"CONT"))[0x3564F]
    assert (sack.ref, sack.pos, sack.named) == ("0003567E", AT, "Old Sack")
    assert not quest_spots.load(_marks(tmp_path / "b.esm", name=b"Old Sack", kind=b"CONT")).get(0x3564F)
    s = _session(30, spots=(sack,))
    assert not quest_spots.aiming(s)  # no spot to stand on: people and places come first
    hit, = vision.survey(s, "Legacy Lost")
    assert (hit["name"], hit["ref"], hit["examine"]) == ("Old Sack", "0003567E", "Old Sack")
    assert quest_spots.mark(s, "Legacy Lost") == (
        'It points at this now: Old Sack (Near Weatherleah). travel with query "Legacy Lost" goes there.')
    later = _session(40, spots=(sack,))
    assert not vision.survey(later, "Legacy Lost") and quest_spots.mark(later, "Legacy Lost") is None


def test_a_spot_that_the_map_still_points_at_is_found_again():
    # batch1_knight_143: Urzara had failed Kynareth's trial, and found no way back to the Grove of Trials.
    failed = _session(30)
    assert not vision.survey(failed, "Legacy Lost")  # the script waited for her at stage 10 to 19 only
    failed.quest_aims = {0x2B8DB: ((0x3F27B, ((">=", 20),)),)}
    assert [(title, s.aim) for title, s in quest_spots.aiming(failed)] == [("Legacy Lost", True)]
    hit, = vision.survey(failed, "Legacy Lost")
    assert tuple(hit["pos"]) == AT
    failed.quest_aims = {0x2B8DB: ((0x3F27B, (("==", 20),)),)}
    assert not quest_spots.aiming(failed)
    first = _session(18)  # and while the script waits, that is the one way to say it
    first.quest_aims = {0x2B8DB: ((0x3F27B, ((">=", 10),)),)}
    assert quest_spots.waiting(first) and not quest_spots.aiming(first)


def test_a_name_that_stands_only_in_the_journal_leads_to_the_quest():
    def found(query, stage=18):
        s = _session(stage)
        s.quest_catalog = {
            0x2B8DB: quest_log.Quest(
                "Legacy Lost", ((10, "I must go to the Grove of Trials."), (30, "The Pit."))),
            0x2: quest_log.Quest("Another", ((10, "I must go to the city."),))}
        s.saved_journal = quest_log.SavedJournal(
            ((0x2B8DB, stage, 0), (0x2, 10, 0)), 0x2B8DB,
            progress={0x2B8DB: (frozenset({10}), {}), 0x2: (frozenset({10}), {})})
        return [hit["name"] for hit in vision.survey(s, query)]

    assert found("Grove of Trials") == ["Legacy Lost"]
    assert not found("The Pit")  # that is still to come
    assert not found("I must go")  # two quests say so
    assert not found("Grove")


def test_a_walk_to_a_zone_ends_inside_it(monkeypatch):
    zone = Spot("000749DE", (-754.0, 4244.0, -16.0), HOUSE, 72.0, 21, (("==", 20),), zone=True)
    trap = SimpleNamespace(title="Baiting the Trap")
    s = SimpleNamespace(quest_spots={7: (zone,)}, quest_catalog={7: trap},
                        cur={"active_quest": "00000007", "active_quest_stage": 20, "mode": 1,
                             "cell_id": f"0x{HOUSE:08X}", "pos": [-860.0, 4244.0, -18.0], "nearby": []},
                        saved_journal=None, world=_world(), _stash={}, nav=None)
    seen = {}
    monkeypatch.setattr(vision.skills, "travel", lambda session, pos, **kw: seen.update(kw) or {
        "outcome": "arrived"})
    hit = {"type": "SPOT", "ref": zone.ref, "pos": list(zone.pos), "static": True, "can_approach": True}
    vision.approach(s, hit)
    assert 40 <= seen["within"] < 72 and quest_spots.within(s, "00000001") is None
    # At 106 units, where a walk would have ended, she is not in it. The height of its floor is a guess.
    assert quest_spots.told(s, s.cur) and quest_spots.waiting(s)
    s.cur["pos"] = [-800.0, 4244.0, 60.0]
    assert quest_spots.told(s, s.cur) is None and not quest_spots.waiting(s)


ROAD = """begin gamemode
if getstage mg04 == 40
	if ( doonce == 2 ) && ( player.getdistance MarkOne < 400 )
		CaminaldaRef.moveto MarkTwo
		set doonce to 3
	endif
	if ( doonce == 3 ) && ( player.getdistance MarkTwo < 500 )
		set doonce to 4
	endif
	if player.getdistance MarkThree < 500
		set fquestdelaytime to 0
	endif
	if ( helped == 1 ) && ( player.getdistance MarkThree < 500 )
		set doonce to 9
	endif
endif
if ( getstage mg04 >= 10 ) && ( player.getdistance MarkFour < 90 )
	set greeted to 1
endif
end
"""


def test_a_scene_that_begins_when_she_comes_near_is_a_spot_too():
    """The ambush on the Gold Road sets a variable and no stage: she took the map past it (AI-557)."""
    assert quest_spots.read(ROAD, "mg04") == []
    assert quest_spots.scenes(ROAD, "mg04") == [
        ("markone", 400.0, 41, (("==", 40),)), ("marktwo", 500.0, 42, (("==", 40),))]


def test_scenes_come_in_order_and_after_what_moves_the_quest():
    near = (0.0, 0.0, 0.0)
    one, two = (Spot(ref, near, HILL, 400.0, stage, (("==", 40),), True)
                for ref, stage in (("0000000A", 41), ("0000000B", 42)))
    s = SimpleNamespace(quest_spots={7: (one, two)}, quest_catalog={7: SimpleNamespace(title="Anvil")},
                        cur={"active_quest": "00000007", "active_quest_stage": 40}, saved_journal=None)
    assert quest_spots.waiting(s) == [("Anvil", one)]
    quest_spots._been(s)[one.ref] = 41
    assert quest_spots.waiting(s) == [("Anvil", two)]
    quest_spots._been(s)[two.ref] = 42
    assert quest_spots.waiting(s) == []
    s.quest_spots = {7: (one, real := Spot("0000000C", near, HILL, 90.0, 50, (("==", 40),)))}
    s.quest_memory.spots_seen.clear()
    assert quest_spots.waiting(s) == [("Anvil", real)]


STAFF = """scn MS43Script
begin gamemode
if ( GetStage MS43 >= 60 ) && ( Player.GetItemCount MS43Staff == 0 ) && ( DropStaff == 0 )
	set DropStaff to 1
endif
if ( GetStage MS43 == 60 )
	if ( Player.GetDistance MS43ShrineMarker <= 400 ) && ( DropMe == 0 )
		set DropMe to 1
	endif
endif
if ( GetStage MS43 == 60 )
	if ( Player.GetDistance MS43ShrineMarker <= 400 ) && ( Player.GetItemCount MS43Staff == 0 )
		setstage MS43 70
	endif
endif
end
"""


def test_a_thing_to_be_left_at_a_spot_is_read_from_the_script(tmp_path):
    # AI-796: four Everscamps follow whoever carries the staff, until it lies at the altar.
    assert quest_spots.leaves(STAFF, "ms43") == [("ms43shrinemarker", 400.0, 70, (("==", 60),), "ms43staff")]
    assert quest_spots.leaves(LEGACY, "ms16a") == []
    path = tmp_path / "Oblivion.esm"
    path.write_bytes(
        _rec(b"TES4", 0)
        + _group(b"SCPT", 0, _rec(b"SCPT", 0x10, _sub(b"SCTX", STAFF.encode() + b"\0")))
        + _group(b"WEAP", 0, _rec(b"WEAP", 0x4F790, _sub(b"EDID", b"MS43Staff\0")))
        + _group(b"QUST", 0, _rec(b"QUST", 0x35A95, _sub(b"EDID", b"MS43\0"), _sub(b"SCRI", b"\x10\0\0\0"),
                                  _sub(b"FULL", b"Whom Gods Annoy\0")))
        + _group(struct.pack("<I", HOUSE), 6, _rec(b"REFR", 0x4F9D7, _sub(b"EDID", b"MS43ShrineMarker\0"),
                                                   _sub(b"DATA", struct.pack("<6f", *AT, 0, 0, 0)))))
    spots = quest_spots.load(path)[0x35A95]
    assert [(s.stage, s.scene, s.leave) for s in spots] == [(61, True, ""), (70, False, "0004F790")]


ARPENIA = """scn FGD05OreynScript
begin gamemode
if ( GetStage FGD05 == 35 )
	if ( Player.GetDistance ArpeniaInteriorMarkerREF < 100 )
		if ( markerVAR == 0 )
			set markerVAR to 1
		endif
	endif
endif
if ( Player.GetDistance ArpeniaMarkerREF <= 512 )
	if ( ModrynREF.GetIsCurrentPackage FGD05Follow == 1 )
		if ( arpeniaVAR == 0 )
			set arpeniaVAR to 1
			ModrynREF.StartConversation Player Greeting
		endif
	endif
endif
end
"""


def test_a_spot_to_come_to_with_somebody_is_read_from_the_script(tmp_path):
    """AI-907: only the spot at the entrance was known, and nothing happens there."""
    walks = {"fgd05follow": (("==", 35),)}
    row = ("arpeniamarkerref", 512.0, 36, (("==", 35),), True, "modrynref")
    assert quest_spots.company(ARPENIA, "fgd05", walks) == [row]
    assert quest_spots.company(ARPENIA, "fgd05", {}) == []  # it is not known when he walks with her
    council = """begin gamemode
if getstage mq16 >= 5 && getstage mq16 <= 9
if martinref.getdistance hall < 600 && player.getdistance hall < 600
setstage mq16 10
endif
endif
end"""
    assert quest_spots.company(council, "mq16", {}) == [
        ("hall", 600.0, 10, ((">=", 5), ("<=", 9)), False, "martinref")]
    # He waits somewhere else, or a talk has to come first: her coming alone does not do it.
    assert not quest_spots.company(council.replace("martinref.getdistance hall", "martinref.getdistance inn"),
                                   "mq16", {})
    assert not quest_spots.company(council.replace("getstage mq16 >= 5", "talked == 2"), "mq16", {})
    path = tmp_path / "Oblivion.esm"
    here = _sub(b"DATA", struct.pack("<6f", *AT, 0, 0, 0))
    path.write_bytes(
        _rec(b"TES4", 0)
        + _group(b"SCPT", 0, _rec(b"SCPT", 0x10, _sub(b"SCTX", ARPENIA.encode() + b"\0")))
        + _group(b"PACK", 0, _rec(b"PACK", 0x11, _sub(b"EDID", b"FGD05Follow\0"), _sub(
            b"CTDA", struct.pack("<IfIIII", 0, 35.0, quest_spots.GET_STAGE, 0x2D71B, 0, 0))))
        + _group(b"QUST", 0, _rec(b"QUST", 0x2D71B, _sub(b"EDID", b"FGD05\0"), _sub(b"SCRI", b"\x10\0\0\0"),
                                  _sub(b"FULL", b"Azani Blackheart\0")))
        + _group(struct.pack("<I", HOUSE), 6, b"".join((
            _rec(b"REFR", 0x165BFF, _sub(b"EDID", b"ArpeniaInteriorMarkerREF\0"), here),
            _rec(b"REFR", 0x2C606, _sub(b"EDID", b"ArpeniaMarkerREF\0"), here),
            _rec(b"ACHR", 0x23510, _sub(b"EDID", b"ModrynREF\0"), here)))))
    assert [(s.ref, s.stage, s.scene, s.who) for s in quest_spots.load(path)[0x2D71B]] == [
        ("00165BFF", 36, True, ""), ("0002C606", 37, True, "00023510")]


def test_a_spot_for_two_is_not_done_with_before_the_other_one_is_there():
    spot = Spot("0002C606", AT, PERSISTENT, 512.0, 37, (("==", 35),), scene=True, who="00023510")
    session = _session(35, pos=(AT[0], AT[1] + 100.0, AT[2]), spots=(spot,))
    session.name_of = lambda ref, form: {"00023510": "Modryn Oreyn"}.get(ref)
    assert "once you and Modryn Oreyn get to a spot" in quest_spots.how(session, "Legacy Lost")
    assert "once Modryn Oreyn is with you" in quest_spots.told(session, session.cur)
    assert quest_spots.waiting(session)
    session.cur["nearby"] = [
        dict(ref="0x00023510", ft=35, pos=[AT[0], AT[1] + 300.0, AT[2]], dead=0, hostile=0)]
    assert quest_spots.told(session, session.cur) is None and not quest_spots.waiting(session)


def test_she_is_led_back_to_where_a_thing_has_to_be_left_as_long_as_she_carries_it():
    from vibqa.play import onward

    spots = (Spot("0003F27B", AT, PERSISTENT, 400.0, 61, (("==", 60),), scene=True),
             Spot("0003F27B", AT, PERSISTENT, 400.0, 70, (("==", 60),), leave="0004F790"))
    session = _session(60, pos=(AT[0], AT[1] + 2000.0, AT[2]), spots=spots)
    session.name_of = lambda ref, form: {"0004F790": "Staff of the Everscamp"}.get(form)
    session._onward_told = {}
    staff = {"id": "0x0004F790", "ft": 33, "count": 1}
    session.cur["possessions"] = {"items": [staff], "items_complete": True}
    for _ in range(2):  # having stood there with it in the pack settles nothing
        session.cur["pos"] = [AT[0], AT[1] + 2000.0, AT[2]]
        assert 'drop with item "Staff of the Everscamp"' in quest_spots.how(session, "Legacy Lost")
        assert vision.survey(session, "Legacy Lost")[0]["ref"] == "0003F27B"
        assert onward._leave_it(session, {"mode": "game"}) is None
        session.cur["pos"] = [AT[0], AT[1] + 300.0, AT[2]]
        assert "right here" in quest_spots.told(session, session.cur)
    assert onward._leave_it(session, {"mode": "menu"}) is None
    assert onward._leave_it(session, {"mode": "game"})["action"] == {
        "type": "drop", "item": "Staff of the Everscamp"}
    assert onward._leave_it(session, {"mode": "game"}) is None  # once: it stayed in the pack
    session.cur["possessions"]["items"] = []
    assert quest_spots.to_leave(session, session.cur) is None
    session._stash = {}
    assert [s.leave for _, s in quest_spots.waiting(session)] == [""]


def test_a_quest_that_stays_silent_after_five_visits_is_left_alone_for_a_day():
    """The scene of "The Lady of Paranoia" did not begin, and Veyra came back for it 16 times."""
    s = _session(30, spots=(Spot("0003567E", AT, PERSISTENT, 300.0, 0, (("==", 30),), aim=True),))
    away, there = [AT[0], AT[1] + 2000.0, AT[2]], list(AT)

    def visit(hours):
        for pos in (away, there, there):  # she stays a while, and that is one visit
            s.cur["pos"], s._stash["hours"] = pos, hours
            quest_spots.told(s, s.cur)

    for n in range(quest_spots.CALLS - 1):
        visit(n + 1.0)
    visit(quest_spots.CALLS - 0.9)  # a step back into it is still the same visit
    assert quest_spots.silent(s, "Legacy Lost") is None and "goes to that spot" in quest_spots.aim(
        s, "Legacy Lost")
    visit(10.0)
    assert "in 24 hours" in quest_spots.silent(s, "Legacy Lost")
    assert "24 hours" in quest_spots.aim(s, "Legacy Lost")
    s._stash["hours"] = 10.0 + quest_spots.REST
    assert quest_spots.silent(s, "Legacy Lost") is None  # one look a day
    visit(40.0)
    assert "in 48 hours" in quest_spots.silent(s, "Legacy Lost")
    s._stash["quest_calls"]["Legacy Lost"].update(times=1)
    quest_spots.broken(s, "Legacy Lost")  # the planner says so on the spot
    quest_spots.broken(s, "Legacy Lost")
    assert "in 24 hours" in quest_spots.silent(s, "Legacy Lost")
    s._stash["quest_calls"]["Legacy Lost"].update(times=1, here=False)
    quest_spots.broken(s, "Legacy Lost")  # from afar it says nothing
    assert quest_spots.silent(s, "Legacy Lost") is None
    s._stash["quest_calls"]["Legacy Lost"].update(times=0, here=True)
    for n in range(4 * quest_spots.CALLS):  # she never leaves, and sets out for it again and again
        assert quest_spots.silent(s, "Legacy Lost") is None or n >= 2 * quest_spots.CALLS - 2
        s._stash["hours"] += quest_spots.VISIT / 2
        quest_spots.told(s, s.cur)
        quest_spots.again(s, "Legacy Lost")
    assert quest_spots.silent(s, "Legacy Lost")
    s.saved_journal = quest_log.SavedJournal(((0x2B8DB, 40, 0),), 0x2B8DB)  # it has moved after all
    quest_spots.told(s, s.cur)
    assert quest_spots.silent(s, "Legacy Lost") is None


def test_other_quests_advancing_do_not_clear_silent_or_broken_and_broken_backs_off(monkeypatch):
    """AI-1063: another quest advancing must not clear silent/broken state; only this quest's entry or stage
    may reset it, and broken=True backs off beyond 24 hours up to BROKEN_LONGEST."""
    s = _session(30, spots=(Spot("0003567E", AT, PERSISTENT, 300.0, 0, (("==", 30),), aim=True),))
    journal = {"Legacy Lost": "Go to the spot."}
    monkeypatch.setattr(quest_log, "current", lambda _s: dict(journal))
    away, there = [AT[0], AT[1] + 2000.0, AT[2]], list(AT)

    def visit(hours):
        for pos in (away, there, there):
            s.cur["pos"], s._stash["hours"] = pos, hours
            quest_spots.told(s, s.cur)

    s.quest_updates = SimpleNamespace(moves=1)
    visit(1.0)
    quest_spots.broken(s, "Legacy Lost")
    assert "in 24 hours" in quest_spots.silent(s, "Legacy Lost")

    # Advancing another quest (global moves counter) must not wipe the broken/silent state.
    s.quest_updates.moves = 5
    s.cur["pos"], s._stash["hours"] = away, 2.0
    quest_spots.told(s, s.cur)
    assert quest_spots.silent(s, "Legacy Lost") is not None
    assert s._stash["quest_calls"]["Legacy Lost"]["broken"] is True

    # Revisiting after the first 24h cooldown doubles the wait for broken=True quests (up to BROKEN_LONGEST).
    visit(26.0)
    assert "in 48 hours" in quest_spots.silent(s, "Legacy Lost")
    s._stash["quest_calls"]["Legacy Lost"]["times"] = quest_spots.CALLS + 10
    s._stash["hours"] = 26.0
    assert f"in {int(quest_spots.BROKEN_LONGEST)} hours" in quest_spots.silent(s, "Legacy Lost")

    # When this quest's own journal entry changes within the same stage, it resets cleanly.
    journal["Legacy Lost"] = "Meet the messenger now."
    quest_spots.told(s, s.cur)
    assert quest_spots.silent(s, "Legacy Lost") is None
    assert s._stash["quest_calls"]["Legacy Lost"]["broken"] is False

    # Unbroken silent quests are looked at again once a week at the least.
    s._stash["quest_calls"]["Legacy Lost"].update(times=quest_spots.CALLS + 4, at=26.0, broken=False)
    assert f"in {int(quest_spots.LONGEST)} hours" in quest_spots.silent(s, "Legacy Lost")

    # reset_calls requires an explicit title and leaves other quests alone.
    s._stash["quest_calls"]["Other"] = {"stage": 10, "times": quest_spots.CALLS, "at": 26.0, "here": False,
                                        "broken": True}
    quest_spots.reset_calls(s, "Legacy Lost")
    assert s._stash["quest_calls"]["Legacy Lost"]["times"] == 0
    assert s._stash["quest_calls"]["Other"]["times"] == quest_spots.CALLS


def _gate_talk(path, *more, people=((0x28A7A, 0x28007),), last=0x28007):
    """Savlian Matius before Castle Kvatch: at a mark he says that the gates are locked, then what to do."""
    def when(function, about, value=1.0, op=0):
        return _sub(b"CTDA", struct.pack("<IfIIII", op << 5, value, function, about, 0, 0))

    def topic(form, *lines):
        return _rec(b"DIAL", form) + _group(struct.pack("<I", form), 7, *lines)

    quest, him = 0x28C72, when(72, 0x28007)
    here = _sub(b"DATA", struct.pack("<6f", *AT, 0, 0, 0))
    path.write_bytes(
        _rec(b"TES4", 0)
        + _group(b"SCPT", 0, _rec(b"SCPT", 0x10, _sub(b"SCTX", b"begin gamemode\nend\n\0")))
        + _group(b"QUST", 0, _rec(b"QUST", quest, _sub(b"EDID", b"MS49\0"), _sub(b"SCRI", b"\x10\0\0\0"),
                                  _sub(b"FULL", b"The Battle for Castle Kvatch\0")))
        + _group(struct.pack("<I", HOUSE), 6, b"".join((
            _rec(b"REFR", 0x26153, _sub(b"EDID", b"MS49Savlian1stMark\0"), here),
            *(_rec(b"ACHR", ref, _sub(b"NAME", struct.pack("<I", base)), here)
              for ref, base in people))))
        + _group(b"DIAL", 0,
                 topic(0xC8, _rec(b"INFO", 0x2AD77, him, when(1, 0x26153, 200.0, 4), when(58, quest, 20.0),
                                  *more, _sub(b"NAME", struct.pack("<I", 0x31D20))),
                       _rec(b"INFO", 0x2AD78, him, when(58, quest, 20.0))),
                 topic(0x31D20, _rec(b"INFO", 0x31D28, when(72, last), when(58, quest, 20.0),
                                     _sub(b"SCTX", b"SetStage MS49 30\0")))))
    return quest_spots.load(path).get(quest, ())


def test_a_spot_where_somebody_has_to_stand_to_speak_is_read_from_the_dialogue(tmp_path):
    """Mograsha asked Savlian for his orders eight times, everywhere but before the gates of the castle."""
    path = tmp_path / "Oblivion.esm"
    spot, = _gate_talk(path)
    assert spot == Spot("00026153", AT, HOUSE, 200.0, 30, (("==", 20),), who="00028A7A", speaks=True)
    # At another hour nobody may be there. Two with one name: which of them is not known.
    assert not _gate_talk(path, _sub(b"CTDA", struct.pack("<IfIIII", 0, 18.0, 74, 0x38, 0, 0)))
    assert not _gate_talk(path, people=((0x28A7A, 0x28007), (0x28A7B, 0x28007)))
    assert not _gate_talk(path, last=0x28035)  # what somebody else says does not come after it


def test_who_speaks_only_at_a_spot_is_met_there():
    title = "Legacy Lost"
    session = _session(20, pos=(AT[0], AT[1] + 1500.0, AT[2]), spots=(
        Spot("00026153", AT, PERSISTENT, 200.0, 30, (("==", 20),), who="00028A7A", speaks=True),))
    session.name_of = lambda ref, form: {"00028A7A": "Savlian Matius"}.get(ref)
    assert "Savlian Matius says what comes next only while standing" in quest_spots.how(session, title)
    assert "close by" in quest_spots.told(session, session.cur)
    him = dict(ref="0x00028A7A", ft=35, pos=[AT[0], AT[1] + 150.0, AT[2]], dead=0, hostile=0)
    session.cur["nearby"] = [him]
    assert "ask them now" in quest_spots.told(session, session.cur)
    him["pos"] = [AT[0], AT[1] + 700.0, AT[2]]
    assert "Let them go there first" in quest_spots.told(session, session.cur)
    him.update(after="0x000CD4D8", can_reach=0)
    assert "a house is not far enough" in quest_spots.told(session, session.cur)
    # To have stood there without him, or beside him before he spoke, settles nothing.
    for session.cur["nearby"] in ([], [{**him, "pos": list(AT)}]):
        session.cur["pos"] = list(AT)
        assert quest_spots.told(session, session.cur)
        assert quest_spots.waiting(session)
