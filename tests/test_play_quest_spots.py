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
