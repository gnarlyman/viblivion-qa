"""AI-495: things a quest waits for her to have, read from the scripts of the quests and of the things."""

import struct
from types import SimpleNamespace

from test_play_quest_spots import _group, _rec, _sub

from vibqa.play import quest_log, quest_things, tracker, vision
from vibqa.play import world as W

QUEST, GEM, DRAWERS, ORE, BOSS, GUILD = 0x2D410, 0x3C7FC, 0x884D, 0x4000, 0x5000, 0x22296
HALL, CAVE = 0x6917, 0x7000
ALTER = """scn MG02Script
begin gamemode
if getstage MG02 == 80
	if player.getitemcount BlackSoulGem >= 1
		setstage MG02 90
	endif
endif
end
"""
ON_ADD = "scn OreScript\nbegin onadd player\nsetstage MG02 60\nend\n"


TITLE = "Cheydinhal Recommendation"


def _text(tag, text):
    return _sub(tag, text.encode() + b"\0")


def _id(form):
    return struct.pack("<I", form)


def _placed(tag, ref, base, at, flags=0):
    row = bytearray(_rec(tag, ref, _sub(b"NAME", _id(base)), _sub(b"DATA", struct.pack("<6f", *at, 0, 0, 0))))
    row[8:12] = _id(flags)
    return bytes(row)


def _says(form, script, *conditions):
    rows = [_sub(b"CTDA", bytes([op << 5, 0, 0, 0]) + struct.pack("<fHHIII", value, function, 0, QUEST, 0, 0))
            for op, value, function in conditions]
    return _rec(b"INFO", form, *rows, _text(b"SCTX", script))


def _master(path, talk="setstage Other 5", conditions=(), flags=0):
    path.write_bytes(
        _rec(b"TES4", 0)
        + _group(b"SCPT", 0, _rec(b"SCPT", 0x10, _text(b"SCTX", ALTER)),
                 _rec(b"SCPT", 0x11, _text(b"SCTX", ON_ADD)))
        + _group(b"SLGM", 0, _rec(b"SLGM", GEM, _text(b"EDID", "BlackSoulGem"),
                                  _text(b"FULL", "Black Soul Gem")))
        + _group(b"MISC", 0, _rec(b"MISC", ORE, _text(b"EDID", "Ore"), _text(b"FULL", "Madness Ore"),
                                  _sub(b"SCRI", _id(0x11))))
        + _group(b"CONT", 0, _rec(b"CONT", 0x100, _text(b"FULL", "Drawers"),
                                  _sub(b"CNTO", _id(GEM) + _id(1))))
        + _group(b"CREA", 0, _rec(b"CREA", 0x101, _text(b"FULL", "Ogre Chief"),
                                  _sub(b"CNTO", _id(ORE) + _id(1))))
        + _group(b"QUST", 0, _rec(b"QUST", QUEST, _text(b"EDID", "MG02"), _sub(b"SCRI", _id(0x10)),
                                  _text(b"FULL", TITLE)))
        + _group(b"DIAL", 0, _rec(b"DIAL", 0x200),
                 _group(_id(0x200), 7, _says(0x201, talk, *conditions)))
        + _group(_id(HALL), 6, _placed(b"REFR", DRAWERS, 0x100, (10.0, 20.0, 30.0), flags))
        + _group(_id(CAVE), 6, _placed(b"ACRE", BOSS, 0x101, (1.0, 2.0, 3.0))))
    return path


def _session(needs, stage=80, rank=0, cell=HALL, **more):
    cells = {HALL: W._Cell("Mages Guild Basement", None, None), CAVE: W._Cell("Ogre Cave", None, None)}
    doors = [W._Record(0xA1, HALL, "DOOR", "Door", (0.0, 0.0, 0.0), link=0xA2),
             W._Record(0xA2, CAVE, "DOOR", "Door", (0.0, 0.0, 0.0), link=0xA1)]
    world = W.World(cells, {}, doors)
    world._owners = {f"{DRAWERS:08X}": [GUILD, 1]}
    return SimpleNamespace(
        quest_things=needs, quest_spots={}, quest_catalog={QUEST: quest_log.Quest(TITLE, ())},
        completed_quests=[], _stash={}, world=world, nav=None, new_game=True, name_of=lambda *_: None,
        saved_journal=quest_log.SavedJournal(((QUEST, stage, 0),), QUEST),
        saved_stats={"faction_ranks": {f"{GUILD:08X}": rank}},
        cur={"cell_id": f"0x{cell:08X}", "pos": [0.0, 0.0, 0.0], "mode": 1, "nearby": [], "cflags": 1,
             **more})


def test_the_scripts_say_which_thing_and_the_data_where_it_is(tmp_path):
    needs = quest_things.load(_master(tmp_path / "a.esm"))[QUEST]
    ore, gem = sorted(needs.things, key=lambda t: t.stage)
    assert (gem.name, gem.form, gem.count, gem.stage, gem.asks) == (
        "Black Soul Gem", f"{GEM:08X}", 1, 90, (("==", 80),))
    assert gem.places == (quest_things.Place(f"{DRAWERS:08X}", "Drawers", (10.0, 20.0, 30.0), HALL),)
    assert (ore.name, ore.stage) == ("Madness Ore", 60) and ore.places[0].person
    assert [w for w in needs.ways if w.waits(80)] == [quest_things.Way(90, (("==", 80),), f"{GEM:08X}")]


def test_only_what_having_it_is_enough_for():
    def read(condition):
        return quest_things.read(f"begin gamemode\nif {condition}\nsetstage MQ 20\nendif\nend", "mq")

    assert read("player.getitemcount Gem >= 3 && getstage MQ == 10") == [("mq", "gem", 3, 20, (("==", 10),))]
    assert read("player.getitemcount Gem > 0")[0][2] == 1
    for more in ("player.getitemcount Gem == 0", "player.getitemcount Gem >= 1 && BobRef.getdead == 1"):
        assert not read(more), more


def test_the_quest_leads_to_it_when_she_may_take_it(tmp_path):
    session = _session(quest_things.load(_master(tmp_path / "a.esm")), rank=1)
    assert quest_things.how(session, TITLE) == (
        "It goes on once you have the Black Soul Gem from the Drawers (Mages Guild Basement). "
        f'travel with query "{TITLE}" goes there.')
    hit, = vision.survey(session, TITLE)
    assert (hit["ref"], hit["take"], hit["from"]) == (f"{DRAWERS:08X}", "Black Soul Gem", "Drawers")
    # From the cave the door comes first.
    hit, = vision.survey(_session(session.quest_things, rank=1, cell=CAVE), TITLE)
    assert hit["getting_there"]["ref"] == "000000A2"


def test_with_it_in_the_pack_nothing_is_missing(tmp_path):
    session = _session(quest_things.load(_master(tmp_path / "a.esm")), rank=1,
                       possessions={"items": [{"id": f"0x{GEM:08X}", "count": 1}]})
    assert quest_things.waiting(session, TITLE) == [] and quest_things.how(session, TITLE) is None


def test_a_quest_that_goes_on_only_with_a_theft_is_left(tmp_path):
    # onward_try_047 searched seven chests in Falcar's rooms, went to pick flowers, came back and began again.
    session = _session(quest_things.load(_master(tmp_path / "a.esm")))
    why = ("It goes on only with the Black Soul Gem in the Drawers (Mages Guild Basement), and that belongs "
           "to somebody else: taking it is theft. Leave this quest in the log.")
    assert quest_things.theft(session, TITLE) == quest_things.how(session, TITLE) == why
    assert quest_things.rows(session, TITLE) == []
    # It comes last in the list of what to do, and the list says why.
    assert why in tracker._told(session, {"title": TITLE, "entry": "Search Falcar's quarters."})


def test_with_a_talk_that_takes_it_on_too_it_is_not_only_a_theft(tmp_path):
    # Bravil: the staff lies in somebody's drawers, and its owner can be talked round.
    needs = quest_things.load(_master(tmp_path / "a.esm", "setstage MG02 90", [(0, 80.0, 58)]))
    assert quest_things.theft(_session(needs), TITLE) is None
    assert quest_things.how(_session(needs), TITLE) == (
        "One way on is the Black Soul Gem in the Drawers (Mages Guild Basement), but taking it there is "
        "theft. Find another: ask the people it is about.")
    # A line that is said at another stage is no way on from here.
    other = quest_things.load(_master(tmp_path / "b.esm", "setstage MG02 90", [(0, 20.0, 58)]))
    assert quest_things.theft(_session(other), TITLE)


def test_what_a_quest_puts_there_for_her_is_no_theft(tmp_path):
    # The Imperial Dragon Armor is switched off in the Legion's armory until her quest has it ready.
    session = _session(quest_things.load(_master(tmp_path / "a.esm", flags=0x800)))
    assert quest_things.theft(session, TITLE) is None
    assert quest_things.rows(session, TITLE)[0]["there"] == "only once its quest has got that far"


def test_what_somebody_carries_is_named_and_is_no_place(tmp_path):
    session = _session(quest_things.load(_master(tmp_path / "a.esm")), stage=50, cell=CAVE)
    assert quest_things.rows(session, TITLE) == []
    assert quest_things.how(session, TITLE) == (
        "It goes on once you have the Madness Ore. By the game data Ogre Chief has it.")


def test_without_the_data_it_says_nothing():
    for session in (SimpleNamespace(), _session(None), _session({})):
        assert quest_things.how(session, TITLE) is None and quest_things.waiting(session, TITLE) == []


def test_a_later_thing_is_not_named_while_an_earlier_step_is_open(tmp_path):
    # Blood of the Divines: the armor takes the quest to 80, but the last of four cursed Blades comes first,
    # at 56. Shara was sent for the armor and walked out of Sancre Tor with one of them still to find.
    needs = quest_things.load(_master(tmp_path / "a.esm", "setstage MG02 85", [(0, 80.0, 58)]))
    assert quest_things.waiting(_session(needs, rank=1), TITLE) == []
    assert quest_things.how(_session(needs, rank=1), TITLE) is None
    # A step that comes later, or that is open at another stage, holds nothing back.
    for name, talk, at in (("b", "setstage MG02 95", 80.0), ("c", "setstage MG02 85", 20.0)):
        needs = quest_things.load(_master(tmp_path / f"{name}.esm", talk, [(0, at, 58)]))
        assert quest_things.waiting(_session(needs, rank=1), TITLE), name
