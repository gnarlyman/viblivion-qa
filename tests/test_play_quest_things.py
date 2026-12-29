"""AI-495: things a quest waits for her to have, read from the scripts of the quests and of the things."""

import struct
from types import SimpleNamespace

from test_play_quest_spots import _group, _rec, _sub

from vibqa.play import alignment, quest_log, quest_things, tracker, vision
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


def _placed(tag, ref, base, at, flags=0, *more):
    row = bytearray(_rec(tag, ref, _sub(b"NAME", _id(base)), *more,
                         _sub(b"DATA", struct.pack("<6f", *at, 0, 0, 0))))
    row[8:12] = _id(flags)
    return bytes(row)


def _says(form, script, *conditions):
    rows = [_sub(b"CTDA", bytes([op << 5, 0, 0, 0]) + struct.pack("<fHHIII", value, function, 0, QUEST, 0, 0))
            for op, value, function in conditions]
    return _rec(b"INFO", form, *rows, _text(b"SCTX", script))


def _master(path, talk="setstage Other 5", conditions=(), flags=0, stages="", hall=()):
    path.write_bytes(
        _rec(b"TES4", 0)
        + _group(b"SCPT", 0, _rec(b"SCPT", 0x10, _text(b"SCTX", ALTER)),
                 _rec(b"SCPT", 0x11, _text(b"SCTX", ON_ADD)))
        + _group(b"SLGM", 0, _rec(b"SLGM", GEM, _text(b"EDID", "BlackSoulGem"),
                                  _text(b"FULL", "Black Soul Gem")))
        + _group(b"MISC", 0, _rec(b"MISC", ORE, _text(b"EDID", "Ore"), _text(b"FULL", "Madness Ore"),
                                  _sub(b"SCRI", _id(0x11))))
        + _group(b"CONT", 0, _rec(b"CONT", 0x100, _text(b"FULL", "Drawers"),
                                  _sub(b"CNTO", _id(GEM) + _id(1))),
                 _rec(b"CONT", 0x102, _text(b"FULL", "Desk")))
        + _group(b"CREA", 0, _rec(b"CREA", 0x101, _text(b"FULL", "Ogre Chief"),
                                  _sub(b"CNTO", _id(ORE) + _id(1))))
        + _group(b"QUST", 0, _rec(b"QUST", QUEST, _text(b"EDID", "MG02"), _sub(b"SCRI", _id(0x10)),
                                  _text(b"FULL", TITLE), _text(b"SCTX", stages)))
        + _group(b"DIAL", 0, _rec(b"DIAL", 0x200),
                 _group(_id(0x200), 7, _says(0x201, talk, *conditions)))
        + _group(_id(HALL), 6, _placed(b"REFR", DRAWERS, 0x100, (10.0, 20.0, 30.0), flags), *hall)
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
        f'travel with query "{TITLE}" goes there and takes it.')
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
    # Shara keeps to the law and is good: only for a quest that serves good would she take it (AI-553).
    session = _session(quest_things.load(_master(tmp_path / "a.esm")))
    why = ("It goes on only with the Black Soul Gem in the Drawers (Mages Guild Basement), and that belongs "
           "to somebody else: taking it is theft. Leave this quest in the log.")
    assert quest_things.theft(session, TITLE) == quest_things.how(session, TITLE) == why
    assert quest_things.rows(session, TITLE) == []
    # It comes last in the list of what to do, and the list says why.
    assert why in tracker._told(session, {"title": TITLE, "entry": "Search Falcar's quarters."})


def _serving(side, needs, **more):
    session = _session(needs, **more)
    session.quest_sides = {QUEST: side}
    return session


def test_a_quest_of_her_side_is_worth_the_theft(tmp_path):
    needs = quest_things.load(_master(tmp_path / "a.esm"))
    good = _serving("good", needs)
    assert quest_things.theft(good, TITLE) is None
    hit, = quest_things.rows(good, TITLE)
    assert (hit["ref"], hit["take"]) == (f"{DRAWERS:08X}", "Black Soul Gem")
    assert hit["theft"] == quest_things.UNSEEN
    assert quest_things.how(good, TITLE).endswith(f"takes it. {quest_things.UNSEEN}")
    assert quest_things.to_take(good, f"{DRAWERS:08X}") == ("Black Soul Gem", TITLE)
    assert quest_things.to_take(good, "00000BAD") is None
    # What the guild lets her have is no theft, whatever she is.
    assert "theft" not in quest_things.rows(_serving("good", needs, rank=1), TITLE)[0]
    # She does nothing for an evil one, and someone evil steals for either.
    evil = _serving("evil", needs)
    assert quest_things.theft(evil, TITLE) and quest_things.to_take(evil, f"{DRAWERS:08X}") is None
    evil.alignment = alignment.parse("neutral evil")
    assert quest_things.theft(evil, TITLE) is None and quest_things.rows(evil, TITLE)


def test_the_lawful_steal_only_when_nothing_else_is_left(tmp_path):
    needs = quest_things.load(_master(tmp_path / "a.esm", "setstage MG02 90", [(0, 80.0, 58)]))
    session = _serving("good", needs)
    assert quest_things.rows(session, TITLE) == []
    session.alignment = alignment.parse("chaotic good")
    assert quest_things.rows(session, TITLE)[0]["theft"]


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


# --- a thing the quest puts into a chest (AI-569) ---

DESK = 0x8850
PUT = {"stages": "; at the start\nJeanneDesk.additem BlackSoulGem 1",
       "hall": [_placed(b"REFR", DESK, 0x102, (50.0, 0.0, 0.0), 0, _text(b"EDID", "JeanneDesk"))]}


def test_what_its_quest_puts_into_a_chest_is_found_there(tmp_path):
    """rt_shara_09 went for Jeanne's manual to a copy of the book in another temple."""
    def places(name, **more):
        needs = quest_things.load(_master(tmp_path / f"{name}.esm", **more))[QUEST]
        return [(p.ref, p.holder) for t in needs.things if t.name == "Black Soul Gem" for p in t.places]

    drawers, desk = (f"{DRAWERS:08X}", "Drawers"), (f"{DESK:08X}", "Desk")
    assert sorted(places("a", **PUT)) == [drawers, desk]
    assert places("b", **{**PUT, "stages": "set x to 1"}) == [drawers]
    # A merchant's chest is out of reach, and what is in it is for sale.
    owner = _placed(b"ACHR", 0x8860, 0x101, (0.0, 0.0, 0.0), 0, _sub(b"XMRC", _id(DRAWERS)))
    assert places("c", **{**PUT, "hall": [*PUT["hall"], owner]}) == [desk]


def test_the_name_of_the_thing_leads_to_the_quests_own_copy(tmp_path):
    session = _session(quest_things.load(_master(tmp_path / "a.esm")), rank=1)
    assert quest_things.named(session, "black soul gem") == TITLE and not quest_things.named(session, "gem")
    hit = vision.survey(session, "Black Soul Gem")[0]
    assert (hit["ref"], hit["take"]) == (f"{DRAWERS:08X}", "Black Soul Gem")


def test_a_line_that_waits_for_what_only_a_script_knows_is_no_other_way(tmp_path):
    # J'skar shows himself without the manual too, to someone who has cast Dispel on him.
    for function, value, steals in ((53, 1.0, True), (79, 1.0, True), (53, 0.0, False), (14, 1.0, False)):
        needs = quest_things.load(_master(tmp_path / f"{function}{value}.esm", "setstage MG02 90",
                                          [(0, 80.0, 58), (0, value, function)]))
        assert bool(quest_things.rows(_serving("good", needs), TITLE)) is steals, (function, value)


def test_the_title_of_a_quest_is_no_place(monkeypatch):
    """rt_life_01 "followed the quest marker" of A Better Mousetrap three times (AI-570)."""
    monkeypatch.setattr(vision.quest_log, "current", lambda s: {TITLE: "I should search Falcar's quarters."})
    told = vision.not_a_place(None, "cheydinhal  recommendation")
    assert "is a quest, not a place" in told and "I should search Falcar's quarters." in told
    assert vision.not_a_place(None, "Cheydinhal") is None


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


# --- a thing that only a line of dialogue asks for (AI-823) ---

LETTER, DESK_TOP, ULRICH = 0x3C37E, 0x3C37F, 0x31C24
DIES = "scn UlrichScript\nbegin ondeath\nif getstage MS10 >= 90\nsetstage MS10 150\nendif\nend\n"
FIGHTS = DIES.replace("begin ondeath", "begin gamemode")
ASKS = (47, 0, 1.0, LETTER, 2)


def _line(form, script, *conditions, once=0):
    """(function, operator, value, what it is about, flags) for each condition."""
    return _rec(b"INFO", form, _sub(b"DATA", bytes([0, 0, once])), _sub(b"QSTI", _id(QUEST)),
                *(_sub(b"CTDA", bytes([op << 5 | flags, 0, 0, 0])
                       + struct.pack("<fHHIII", value, fn, 0, about, 0, 0))
                  for fn, op, value, about, flags in conditions), _text(b"SCTX", script))


def _at(stage):
    return 58, 3, float(stage), QUEST, 0


def _garrus(path, *lines, kept=0x400, script=DIES, aggression=5):
    letter = bytearray(_rec(b"BOOK", LETTER, _text(b"EDID", "MS10UlrichLetter"),
                            _text(b"FULL", "Suspicious Letter")))
    letter[8:12] = _id(kept)
    path.write_bytes(
        _rec(b"TES4", 0) + _group(b"SCPT", 0, _rec(b"SCPT", 0x12, _text(b"SCTX", script)))
        + _group(b"BOOK", 0, bytes(letter))
        + _group(b"NPC_", 0, _rec(b"NPC_", ULRICH, _text(b"FULL", "Ulrich"), _sub(b"SCRI", _id(0x12)),
                                  _sub(b"AIDT", bytes([aggression, 50, 50, 50]) + bytes(8))))
        + _group(b"QUST", 0, _rec(b"QUST", QUEST, _text(b"EDID", "MS10"), _text(b"FULL", TITLE)))
        + _group(b"DIAL", 0, _rec(b"DIAL", 0x200), _group(_id(0x200), 7, *lines))
        + _group(_id(HALL), 6, _placed(b"REFR", DESK_TOP, LETTER, (10.0, 20.0, 30.0), 0x800)))
    return quest_things.load(path)


GIVEN = _line(0x201, "player.removeitem MS10UlrichLetter 1\nsetstage MS10 95", _at(90), ASKS)
NOTHING = _line(0x202, "", _at(90))
EARLIER = _line(0x203, "setstage MS10 95", _at(80))


def test_a_line_of_dialogue_says_what_the_quest_waits_for(tmp_path):
    """batch1_knight_038 stood before the letter and was told that taking it is theft. Garrus sent her back
    for it three times."""
    session = _serving("either", _garrus(tmp_path / "a.esm", GIVEN, NOTHING, EARLIER), stage=90)
    session.world._owners = {f"{DESK_TOP:08X}": [ULRICH, None]}
    for who in ("lawful good", "chaotic good", "neutral"):
        session.alignment = alignment.parse(who)
        assert quest_things.to_take(session, f"{DESK_TOP:08X}") == ("Suspicious Letter", TITLE), who
    assert "Suspicious Letter" in quest_things.how(session, TITLE)
    # Before that stage nobody asks for it, and with it in the pack there is nothing left to get.
    assert not quest_things.waiting(_session(session.quest_things, stage=80), TITLE)
    held = {"items": [{"id": f"0x{LETTER:08X}", "count": 1}]}
    assert not quest_things.waiting(_session(session.quest_things, stage=90, possessions=held), TITLE)


def test_only_a_thing_of_the_quest_that_she_has_to_have_counts(tmp_path):
    def asked(name, *conditions, **more):
        needs = _garrus(tmp_path / f"{name}.esm", _line(0x201, "setstage MS10 95", *conditions), **more)
        return [(t.name, t.count, t.stage) for t in needs[QUEST].things] if QUEST in needs else []

    assert asked("a", _at(90), ASKS) == [("Suspicious Letter", 1, 95)]
    assert asked("more", _at(90), (47, 2, 1.0, LETTER, 2)) == [("Suspicious Letter", 2, 95)]
    assert not asked("goods", _at(90), ASKS, kept=0)  # gold, or a bear pelt
    assert not asked("any", ASKS)  # nobody knows when
    assert not asked("without", _at(90), (47, 0, 0.0, LETTER, 2))
    assert not asked("theirs", _at(90), (47, 0, 1.0, LETTER, 0))  # the one who speaks has it
    either = (47, 0, 1.0, LETTER, 3)
    assert not asked("or", _at(90), either, (14, 0, 1.0, 0, 0))
    assert not asked("or then", _at(90), (14, 0, 1.0, 0, 1), ASKS)


def test_what_the_lawful_may_count_on_instead(tmp_path):
    def other(name, *lines, **more):
        needs = _garrus(tmp_path / f"{name}.esm", *lines, **more)
        return quest_things._other_way(_session(needs, stage=90), TITLE)

    assert not other("a", GIVEN, NOTHING, EARLIER)
    # The line for 80 and up is heard when no other comes before it, or only now and then.
    assert other("alone", GIVEN, EARLIER)
    assert other("first", GIVEN, EARLIER, NOTHING)
    assert other("once", GIVEN, _line(0x202, "", _at(90), once=4), EARLIER)
    assert other("elsewhere", GIVEN, _line(0x202, "", _at(90), (72, 0, 1.0, ULRICH, 0)), EARLIER)
    # To kill someone who starts no fight is no better than a theft. A bandit is another matter.
    assert other("bandit", GIVEN, NOTHING, aggression=50)
    assert other("script", GIVEN, NOTHING, script=FIGHTS)


def test_the_thing_before_her_is_taken_and_not_only_read(tmp_path):
    from vibqa.rt_play import moves

    def offered(stage=90, who="lawful good", side="either", **more):
        session = _serving(side, _garrus(tmp_path / "a.esm", GIVEN, NOTHING), stage=stage, **more)
        session.alignment = alignment.parse(who)
        row = {"ref": f"{DESK_TOP:08X}", "type": "BOOK", "name": "Suspicious Letter", "dist": 53,
               "quest_item": "not in your pack"}
        quest_things.mark(session, {"nearby": [row, {"ref": "00000001", "type": "BOOK"}]})
        return moves._thing(row, None, at_hand=row["ref"])[0].action

    assert offered() == {"type": "loot", "ref": f"{DESK_TOP:08X}"}
    # Before the quest asks for it she reads it, which is what takes the quest to that stage.
    assert offered(stage=70) == {"type": "activate"}
    # And she does not steal for a quest that serves the other side.
    assert offered(side="evil") == {"type": "activate"}


def test_what_the_quest_has_taken_from_her_is_not_missing_again(tmp_path):
    """AI-844: the stage is read from a save, and between a talk and the next save it is the old one."""
    held = {"items": [{"id": f"0x{GEM:08X}", "count": 1}]}
    session = _session(quest_things.load(_master(tmp_path / "a.esm")), rank=1)
    assert quest_things.waiting(session, TITLE)  # she never had one
    session.cur["possessions"] = held
    assert quest_things.waiting(session, TITLE) == []
    session.cur["possessions"] = {"items": []}
    assert quest_things.waiting(session, TITLE) == [] and quest_things.how(session, TITLE) is None
    # A stage that a save tells later speaks for itself.
    session.saved_journal = quest_log.SavedJournal(((QUEST, 81, 0),), QUEST)
    session.quest_memory.had_for[(TITLE.casefold(), 81)] = set()
    assert (TITLE.casefold(), 80) in session.quest_memory.had_for
