"""AI-495: things a quest waits for her to have, read from the scripts of the quests and of the things."""

import struct
from types import SimpleNamespace

import pytest
from test_play_quest_spots import _group, _rec, _sub

from vibqa.play import alignment, levers, locks, quest_log, quest_things, tracker, vision, whereabouts
from vibqa.play import world as W
from vibqa.play.combat.memory import combat_memory
from vibqa.rt_play import moves

QUEST, GEM, DRAWERS, ORE, BOSS, GUILD = 0x2D410, 0x3C7FC, 0x884D, 0x4000, 0x5000, 0x22296
HALL, CAVE = 0x6917, 0x7000
FIRST = 0x224E1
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


def _master(path, talk="setstage Other 5", conditions=(), flags=0, stages="", hall=(), script="",
            misc=(), marks=()):
    path.write_bytes(
        _rec(b"TES4", 0)
        + _group(b"SCPT", 0, _rec(b"SCPT", 0x10, _text(b"SCTX", ALTER)),
                 _rec(b"SCPT", 0x11, _text(b"SCTX", ON_ADD)), _rec(b"SCPT", 0x12, _text(b"SCTX", script)))
        + _group(b"SLGM", 0, _rec(b"SLGM", GEM, _text(b"EDID", "BlackSoulGem"),
                                  _text(b"FULL", "Black Soul Gem")))
        + _group(b"MISC", 0, _rec(b"MISC", ORE, _text(b"EDID", "Ore"), _text(b"FULL", "Madness Ore"),
                                  _sub(b"SCRI", _id(0x11))), *misc)
        + _group(b"CONT", 0, _rec(b"CONT", 0x100, _text(b"FULL", "Drawers"),
                                  _sub(b"CNTO", _id(GEM) + _id(1))),
                 _rec(b"CONT", 0x102, _text(b"FULL", "Desk")))
        + _group(b"CREA", 0, _rec(b"CREA", 0x101, _text(b"FULL", "Ogre Chief"),
                                  _sub(b"CNTO", _id(ORE) + _id(1))),
                 _rec(b"CREA", 0x103, _text(b"FULL", "Old Ogre Chief"), _sub(b"CNTO", _id(ORE) + _id(1))),
                 _rec(b"CREA", 0x104, _text(b"FULL", "Rat")))
        + _group(b"LVLC", 0, *(_rec(b"LVLC", form, *(
            _sub(b"LVLO", struct.pack("<IIHH", 1, kind, 1, 0)) for kind in kinds))
            for form, kinds in ((0x105, (0x101, 0x103)), (0x106, (0x101, 0x104)))))
        + _group(b"QUST", 0, _rec(b"QUST", QUEST, _text(b"EDID", "MG02"), _sub(b"SCRI", _id(0x10)),
                                  _text(b"FULL", TITLE), _text(b"SCTX", stages), *marks),
                 _rec(b"QUST", FIRST, _text(b"EDID", "MG01"), _text(b"FULL", "Fingers of the Mountain")))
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


def test_a_thing_that_only_the_map_marks_is_known_by_its_own_name(tmp_path):
    """The journal wants the Totem Head, and no script says that this is a Goblin Totem Staff (AI-1176)."""
    def mark(ref, *stages):
        return (_sub(b"QSTA", _id(ref) + bytes(4)), *(_sub(b"CTDA", bytes(4) + struct.pack(
            "<fHHIII", n, 58, 0, QUEST, 0, 0)) for n in stages))

    staff, other = 0x6000, 0x6001
    needs = quest_things.load(_master(
        tmp_path / "a.esm", misc=[_rec(b"MISC", form, _text(b"EDID", name), _text(b"FULL", name))
                                  for form, name in ((staff, "Goblin Totem Staff"), (other, "Clue"))],
        hall=[_placed(b"REFR", ref, base, (float(ref), 0.0, 0.0))
              for ref, base in ((0x900, staff), (0x901, staff), (0x902, other), (0x903, other))],
        marks=[*mark(0x901, 70), *mark(0x902, 80), *mark(0x903)]))
    thing, = (t for t in needs[QUEST].things if t.name not in ("Black Soul Gem", "Madness Ore"))
    # Not the clue: at stage 80 a script asks for the gem. Nor what is marked at no stage in particular.
    assert (thing.name, thing.stage, thing.asks) == ("Goblin Totem Staff", 71, (("==", 70),))
    assert [p.ref for p in thing.places] == ["00000901"]  # that one, and no other of its kind
    s = _session(needs, stage=70)
    assert "Goblin Totem Staff" in quest_things.how(s, TITLE)
    assert vision.where_it_goes_on(s, TITLE.casefold())[0]["take"] == "Goblin Totem Staff"


def test_what_she_can_get_to_is_looked_up_once_for_each_floor(tmp_path, monkeypatch):
    """Each step and each chest asked for it anew, for all open quests: 12 of 100 seconds."""
    s, asked = _session(quest_things.load(_master(tmp_path / "a.esm"))), []
    spots = s.world.spots
    monkeypatch.setattr(s.world, "spots", lambda *a: asked.append(a) or spots(*a))
    first = quest_things._known(s, TITLE)
    assert first and len(asked) == 1
    s.cur["pos"] = [5.0, 0.0, 0.0]
    assert quest_things._known(s, TITLE) == first and len(asked) == 1  # a step on the same floor
    s.world.barred = frozenset({0xA1})
    quest_things._known(s, TITLE)
    assert len(asked) == 2  # a way has shut
    s.cur["cell_id"] = f"0x{CAVE:08X}"
    quest_things._known(s, TITLE)
    assert len(asked) == 3


def test_only_what_having_it_is_enough_for():
    def read(condition):
        return quest_things.read(f"begin gamemode\nif {condition}\nsetstage MQ 20\nendif\nend", "mq")

    assert read("player.getitemcount Gem >= 3 && getstage MQ == 10") == [("mq", "gem", 3, 20, (("==", 10),))]
    assert read("player.getitemcount Gem > 0")[0][2] == 1
    for more in ("player.getitemcount Gem == 0", "player.getitemcount Gem >= 1 && BobRef.getdead == 1"):
        assert not read(more), more


def test_who_has_two_does_not_have_exactly_one():
    """vanilla_new_knight_065: after the first Enchanted Bezoar nothing was known to lead on (AI-1267)."""
    def read(first, then="player.getitemcount Gem >= 2"):
        script = f"if {first}\nsetstage MQ 40\nelse\nif {then}\nsetstage MQ 50\nendif\nendif"
        return [row[1:4] for row in quest_things.read(f"begin gamemode\n{script}\nend", "mq")]

    one = "player.getitemcount Gem == 1"
    assert read(one) == [("gem", 1, 40), ("gem", 2, 50)]
    assert read(f"{one} && getstage MQ == 10")[-1] == ("gem", 2, 50)
    # What else would have to hold is not known for these.
    for first in (one.replace("== 1", ">= 1"), one.replace("== 1", "== 2"), one.replace("Gem", "Ring"),
                  "BobRef.getdead == 1", f"{one} || BobRef.getdead == 1"):
        assert ("gem", 2, 50) not in read(first), first
    assert ("gem", 1, 50) not in read(one, one)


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
    # Shara keeps to the law and is good: for a quest that serves evil she would not take it (AI-553).
    session = _serving("evil", quest_things.load(_master(tmp_path / "a.esm")))
    why = ("It goes on only with the Black Soul Gem in the Drawers (Mages Guild Basement), and that belongs "
           "to somebody else: taking it is theft. Leave this quest in the log.")
    assert quest_things.theft(session, TITLE) == quest_things.how(session, TITLE) == why
    assert quest_things.rows(session, TITLE) == []
    # It comes last in the list of what to do, and the list says why.
    assert why in tracker._told(session, {"title": TITLE, "entry": "Search Falcar's quarters."})


def test_a_chest_that_stays_shut_does_not_hide_the_other_thing(tmp_path):
    """"The Coming Storm" wants an amulet from a chest that is frozen shut, and a ring that belongs to a
    museum. The chest is nobody's, so only the chest was named, again and again."""
    needs = quest_things.load(_master(tmp_path / "a.esm", **PUT))
    good, plain = _serving("good", needs), _serving("evil", needs)
    for session in (good, plain):
        assert [row["ref"] for row in quest_things.rows(session, TITLE)] == [f"{DESK:08X}"]
        said = locks.refused(session, f"{DESK:08X}", "It's frozen shut.")
    row, = quest_things.rows(good, TITLE)
    assert (row["ref"], row["theft"]) == (f"{DRAWERS:08X}", quest_things.UNSEEN)
    # Who would not steal for it hears why there is no point in going.
    assert [row["ref"] for row in quest_things.rows(plain, TITLE)] == [f"{DESK:08X}"]
    assert quest_things.locked_away(plain, TITLE) == said


def test_what_lies_behind_a_wall_that_stays_shut_ends_the_quest(tmp_path, monkeypatch):
    """Brienne heard that the helm of Vahtacen is lost, and came for it again for 120 turns."""
    her = _serving("good", quest_things.load(_master(tmp_path / "a.esm")))
    wall = {"behind": []}
    her._stash = {"gates": {"WALL": wall}}
    monkeypatch.setattr(levers, "lost", lambda session, ref: (
        "by the wall there, and nothing opens it" if ref in wall["behind"] else None))
    assert quest_things.locked_away(her, TITLE) is None
    wall["behind"] = [place.ref for thing in quest_things.waiting(her, TITLE) for place in thing.places]
    assert quest_things.rows(her, TITLE) and quest_things.locked_away(her, TITLE) == (
        "It is shut off by the wall there, and nothing opens it. "
        "Leave this quest in the log, and do another.")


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


def test_who_was_given_the_key_takes_what_the_quest_waits_for(tmp_path, monkeypatch):
    # Arnora gave Urzara, lawful good, the key to her chest, and the amulet in it was left as somebody else's.
    needs, held = quest_things.load(_master(tmp_path / "a.esm")), []
    her = _serving("evil", needs)
    monkeypatch.setattr(locks, "has_key", lambda session, ref: ref in held)
    assert quest_things.to_take(her, f"{DRAWERS:08X}") is None and quest_things.theft(her, TITLE)
    held.append(f"{DRAWERS:08X}")
    assert quest_things.to_take(her, f"{DRAWERS:08X}") == ("Black Soul Gem", TITLE)
    assert quest_things.theft(her, TITLE) is None
    row, = quest_things.rows(her, TITLE)
    assert row["theft"] == quest_things.UNSEEN  # the game does not know of her leave
    assert quest_things.to_take(her, "00000BAD") is None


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
    assert quest_things.theft(_serving("evil", other), TITLE)
    assert quest_things.theft(_session(other), TITLE) is None  # of no side, and there is no other way


def test_what_a_quest_puts_there_for_her_is_no_theft(tmp_path):
    # The Imperial Dragon Armor is switched off in the Legion's armory until her quest has it ready.
    session = _session(quest_things.load(_master(tmp_path / "a.esm", flags=0x800)))
    assert quest_things.theft(session, TITLE) is None
    row = quest_things.rows(session, TITLE)[0]
    assert row["there"] == "only once its quest has got that far"
    session.cur["nearby"] = [{"ref": row["ref"], "ft": 21, "pos": row["pos"]}]
    assert "there" not in quest_things.rows(session, TITLE)[0]  # it has come: she sees it


def test_to_what_is_there_now_before_what_the_quest_has_yet_to_bring(tmp_path, monkeypatch):
    """Elara looked for "No Stone Unturned" and was led to the inn where the notes lie once they are found.
    They lay in a cave far away."""
    session = _session(quest_things.load(_master(tmp_path / "a.esm")))
    row = quest_things.rows(session, TITLE)[0]
    monkeypatch.setattr(quest_things, "_look", lambda *_: [{**row, "there": "later"}, {**row, "i": 1}])
    assert ["there" in r for r in quest_things.rows(session, TITLE)] == [False, True]


def test_the_body_that_has_it_comes_before_the_place_the_quest_leads_to(tmp_path, monkeypatch):
    """batch1_knight_192 killed the goblin boss with the Jade Amulet, went on to where the quest had led, and
    left the mine without it (AI-1074)."""
    lists = [_placed(b"REFR", ref, base, (0.0, 0.0, 0.0)) for ref, base in ((0x8860, 0x105), (0x8861, 0x106))]
    needs = quest_things.load(_master(tmp_path / "a.esm", hall=lists))
    ore = next(t for t in needs[QUEST].things if t.name == "Madness Ore")
    # One of a list has it when each on the list does. A rat has none.
    assert ore.carriers == ("00000101", "00000103")
    assert {p.ref: p.holder for p in ore.places} == {f"{BOSS:08X}": "Ogre Chief", "00008860": "Ogre Chief"}
    session = _session(needs, stage=50, cell=CAVE)
    session.name_of = lambda ref, base: "Old Ogre Chief"
    rows = [{"ref": f"0xFF00000{n}", "base": f"0x{base:08X}", "ft": 36, "pos": [900.0, n, 0.0], "dead": dead}
            for n, base, dead in ((1, 0x103, 0), (2, 0x103, 1), (3, 0x104, 1))]
    session.cur["nearby"] = rows
    hit, = quest_things.bodies(session, TITLE)
    assert (hit["ref"], hit["take"], hit["from"]) == ("FF000002", "Madness Ore", "Old Ogre Chief")
    for query in (TITLE, "Madness Ore"):
        assert vision.survey(session, query)[0]["ref"] == "FF000002"
    view = {"nearby": [{"ref": f"FF00000{n}", "type": "CREA", "name": "Chief", "dist": 900, "dead": n > 1}
                       for n in (1, 2, 3)]}
    quest_things.mark(session, view)
    assert [row.get("has") for row in view["nearby"]] == [
        None, f'the Madness Ore, which "{TITLE}" waits for', None]
    move, = moves._thing(view["nearby"][1], None)
    assert move.text.endswith(f': it has the Madness Ore, which "{TITLE}" waits for')
    combat_memory(session).opened_bodies.add("FF000002")
    assert quest_things.bodies(session, TITLE) == []


def test_what_somebody_carries_is_named_and_is_no_place(tmp_path):
    session = _session(quest_things.load(_master(tmp_path / "a.esm")), stage=50, cell=CAVE)
    assert quest_things.rows(session, TITLE) == []
    assert quest_things.how(session, TITLE) == (
        "It goes on once you have the Madness Ore. By the game data Ogre Chief has it.")


# --- a thing the quest puts into a chest (AI-569) ---

DESK = 0x8850
PUT = {"stages": "; at the start\nJeanneDesk.additem BlackSoulGem 1",
       "hall": [_placed(b"REFR", DESK, 0x102, (50.0, 0.0, 0.0), 0, _text(b"EDID", "JeanneDesk"))]}


def test_what_somebody_has_picked_up_is_looked_for_with_them(tmp_path, monkeypatch):
    """Mograsha killed the chief who had the staff, did not search him, and went back to where it had stood
    in three sessions (vanilla_new_knight_052 to 057)."""
    loose = _placed(b"REFR", 0xB0, GEM, (5.0, 5.0, 5.0))
    session = _session(quest_things.load(_master(tmp_path / "a.esm", hall=(loose,))), rank=1)
    session.name_of = lambda ref, base: "War Chief"
    thing = next(t for t in quest_things.waiting(session, TITLE))
    only = thing._replace(places=tuple(p for p in thing.places if not p.holder))
    assert [p.ref for p in only.places] == ["000000B0"]
    monkeypatch.setattr(quest_things, "waiting", lambda s, title: [only])

    def by_the_save(place):
        monkeypatch.setattr(whereabouts, "thing", lambda s, ref: place if ref == 0xB0 else None)

    by_the_save(whereabouts.Place(HALL, (9.0, 9.0, 9.0), None, False, holder=BOSS))
    assert "By the last save War Chief (" in quest_things.how(session, TITLE)
    assert not quest_things.rows(session, TITLE)  # people walk about
    session.cur["nearby"] = [dict(ref=f"0x{BOSS:08X}", base="0x00000104", ft=36, pos=[9.0, 9.0, 9.0], dead=1)]
    body, = quest_things.bodies(session, TITLE)
    assert (body["ref"], body["take"]) == (f"{BOSS:08X}", "Black Soul Gem")
    by_the_save(whereabouts.Place(HALL, (9.0, 9.0, 9.0), None, False))  # moved
    assert quest_things.rows(session, TITLE)[0]["pos"] == [9.0, 9.0, 9.0]
    by_the_save(whereabouts.Place(0, (0.0, 0.0, 0.0), 0x820, False))
    for other, lost in ((True, False), (False, True)):
        monkeypatch.setattr(quest_things, "_other_way", lambda s, title, other=other: other)
        assert "gone for good" in quest_things.how(session, TITLE) and not quest_things.rows(session, TITLE)
        assert bool(quest_things.locked_away(session, TITLE)) is lost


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


def test_what_a_script_has_put_into_a_chest_since_is_there_and_nowhere_else(tmp_path):
    """Teekeeus or Earana locks the book away, whoever was given it. vanilla_new_evil_026 was sent for it to
    the burnt body on Cloud Top, where it had been once (AI-1071)."""
    script = ("begin gamemode\nif getstage MG01 == 100\nJeanneDesk.additem BlackSoulGem 1\nendif\n"
              "if getstage MG01 == 200\nif box == 1\nHerBox.additem BlackSoulGem 1\nendif\nendif\nend")
    box = _placed(b"REFR", 0x8851, 0x102, (90.0, 0.0, 0.0), 0, _text(b"EDID", "HerBox"))
    needs = quest_things.load(_master(tmp_path / "a.esm", script=script, hall=[*PUT["hall"], box]))
    for before, at in ((None, DRAWERS), (50, DRAWERS), (100, DESK), (200, 0x8851)):
        session = _session(needs, rank=1)
        session.world._owners = {}
        rows = session.saved_journal.entries if before is None else (
            *session.saved_journal.entries, (FIRST, before, 0))
        session.saved_journal = quest_log.SavedJournal(rows, QUEST)
        assert [row["ref"] for row in quest_things.rows(session, TITLE)] == [f"{at:08X}"], before
        assert bool(quest_things.kept_in(session, f"{at:08X}"))
    # What it only puts back, or gives to her, says nothing of where the thing lies.
    back = "begin gamemode\nif player.getitemcount BlackSoulGem == 1\nJeanneDesk.additem BlackSoulGem 1\nend"
    needs = quest_things.load(_master(tmp_path / "b.esm", script=back, **PUT | {"stages": ""}))
    assert all(p.ref != f"{DESK:08X}" for t in needs[QUEST].things for p in t.places)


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


def test_who_has_chosen_the_way_without_the_thing_is_not_sent_for_it(tmp_path):
    """Umbra was told to keep her sword. From that stage the shrine ends the quest, and the next step was
    still to get "the Umbra" from her (AI-1273)."""
    sword = quest_things.Thing(f"{ORE:08X}", "Umbra", 1, 50, ((">", 0), ("<", 50)), (
        quest_things.Place(f"{BOSS:08X}", "Umbra", (1.0, 2.0, 3.0), CAVE, True),))
    shrine, met = quest_things.Way(105, (("==", 47),)), quest_things.Way(47, (("==", 45),))
    known = quest_things.load(_master(tmp_path / "a.esm"))[QUEST]

    def waits(stage, thing=sword, *ways):
        needs = known._replace(things=(thing,), ways=(met, *(ways or (shrine,))))
        return [t.name for t in quest_things.waiting(_session({QUEST: needs}, stage=stage), TITLE)]

    assert waits(47) == []
    assert waits(40) == ["Umbra"]  # nothing is settled yet
    # The thing of this very stage, another way to the same stage, and one that itself wants a thing.
    assert waits(47, sword._replace(asks=(("==", 47),))) == ["Umbra"]
    assert waits(47, sword, shrine._replace(stage=50)) == ["Umbra"]
    assert waits(47, sword, shrine._replace(form=f"{GEM:08X}")) == ["Umbra"]


def test_a_thing_with_a_version_for_each_level_lies_where_the_list_of_them_does(tmp_path):
    """batch1_neutral_232 was to get the Crown of Nenalata. Its cask has a list of six, and the data named
    only the rooms for tests (AI-1274)."""
    def crown(form, editor, label="Crown of Nenalata"):
        return _rec(b"ARMO", form, _text(b"EDID", editor), _text(b"FULL", label))

    def lot(form, *gives, nothing=0):
        return _rec(b"LVLI", form, _sub(b"LVLD", bytes([nothing])), *(
            _sub(b"LVLO", struct.pack("<h2xIh2x", level, thing, 1)) for level, thing in gives))

    def casks(name, chance, other):
        path = tmp_path / name
        path.write_bytes(
            _rec(b"TES4", 0)
            + _group(b"SCPT", 0, _rec(b"SCPT", 0x10, _text(
                b"SCTX", ALTER.replace("BlackSoulGem", "Crown05"))))
            + _group(b"ARMO", 0, crown(0x501, "Crown01"), crown(0x505, "Crown05"),
                     crown(0x506, "Helm", "Helm"))
            + _group(b"CONT", 0, _rec(b"CONT", 0x100, _text(b"FULL", "Ayleid Cask"),
                                      _sub(b"CNTO", _id(0x600) + _id(1))))
            + _group(b"QUST", 0, _rec(b"QUST", QUEST, _text(b"EDID", "MG02"), _sub(b"SCRI", _id(0x10)),
                                      _text(b"FULL", TITLE)))
            + _group(b"LVLI", 0, lot(0x600, (1, 0x501), (5, other), nothing=chance))
            + _group(_id(HALL), 6, _placed(b"REFR", DRAWERS, 0x100, (10.0, 20.0, 30.0), 0x800)))
        return [(t.name, [(p.ref, p.holder, p.later) for p in t.places])
                for t in quest_things.load(path)[QUEST].things]

    assert casks("a.esm", 0, 0x505) == [("Crown of Nenalata", [(f"{DRAWERS:08X}", "Ayleid Cask", True)])]
    # A list that may give nothing, or another thing, is no place to send her to.
    assert casks("b.esm", 50, 0x505) == [("Crown of Nenalata", [])]
    assert casks("c.esm", 0, 0x506) == [("Crown of Nenalata", [])]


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


def _expansion(path):
    """A quest with two item flags, a dialogue check and a stage-dependent target."""
    local = 1 << 24

    def item(n, key, name):
        body = bytearray(_rec(b"MISC", local + n, _text(b"EDID", key), _text(b"FULL", name),
                              _sub(b"SCRI", _id(local + n + 10))))
        body[8:12] = _id(quest_things.QUEST_ITEM)
        return bytes(body)

    def flag(n, key):
        script = (f"begin gamemode\nif player.getitemcount {key} >= 1\nif parts.{key} == 0\n"
                  f"set parts.{key} to 1\nendif\nendif\nend")
        return _rec(b"SCPT", local + n + 10, _text(b"SCTX", script))

    set_stage = ("begin gamemode\nif getstage parts == 20\nif cog == 1 && rod == 1\n"
                 "setstage parts 30\nendif\nendif\nend")
    quest = _rec(b"QUST", local + 5, _text(b"EDID", "parts"), _text(b"FULL", "Parts"),
                 _sub(b"SCRI", _id(local + 6)), _sub(b"QSTA", _id(local + 9) + bytes(4)),
                 _sub(b"CTDA", struct.pack("<B3xfIII", 0, 20, 58, local + 5, 0)))
    path.write_bytes(
        _rec(b"TES4", 0, _text(b"MAST", "Oblivion.esm"))
        + _group(b"QUST", 0, quest)
        + _group(b"SCPT", 0, flag(1, "cog"), flag(2, "rod"),
                 _rec(b"SCPT", local + 6, _text(b"SCTX", set_stage)))
        + _group(b"MISC", 0, item(1, "cog", "Dwarven Cog"), item(2, "rod", "Dwarven Coherer"))
        + _group(b"NPC_", 0, _rec(b"NPC_", local + 3, _text(b"FULL", "Carrier"),
                                  _sub(b"CNTO", _id(local + 1) + _id(1))))
        + _group(b"STAT", 0, _rec(b"STAT", local + 7))
        + _group(b"DIAL", 0, _rec(b"DIAL", local + 30), _group(_id(local + 30), 7,
                 _line(local + 31, "setstage parts 50", (58, 0, 40, local + 5, 0), (47, 0, 1, local + 2, 2))))
        + _group(_id(local + 4), 6, _placed(b"ACHR", local + 8, local + 3, (1, 2, 3)),
                 _placed(b"REFR", local + 9, local + 7, (4, 5, 6))))
    return path


def test_active_plugin_forms_conditions_carriers_and_loot_cache(tmp_path):
    from vibqa.play import loot, quest_spots

    esm, filler = tmp_path / "Oblivion.esm", tmp_path / "Other.esp"
    esm.write_bytes(_rec(b"TES4", 0))
    filler.write_bytes(_rec(b"TES4", 0, _text(b"MAST", esm.name)))
    plugin = _expansion(tmp_path / "Parts.esp")
    order = [filler, plugin]
    data = quest_things.index(esm, order, tmp_path)
    q = 0x02000005
    assert data.items == {"02000001", "02000002"}
    assert data.names == {"dwarven cog", "dwarven coherer"}
    assert data.locations.aims[q] == ((0x02000009, (("==", 20),)),)
    spot, = quest_spots.load(esm, order)[q]
    assert (spot.ref, spot.cell, spot.pos) == ("02000009", 0x02000004, (4, 5, 6))
    needs = data.needs[q]
    assert {(t.form, t.stage) for t in needs.things} == {
        ("02000001", 30), ("02000002", 30), ("02000002", 50)}
    place, = next(t.places for t in needs.things if t.form == "02000001")
    assert (place.ref, place.holder, place.cell) == ("02000008", "Carrier", 0x02000004)
    session = SimpleNamespace(cur={"active_quest": "02000005", "active_quest_stage": 20},
                              quest_catalog={q: quest_log.Quest("Parts", ())}, quest_things=data.needs,
                              quest_names=data.names)
    for label, room in (("Dwarven Cog", 58.9), ("Dwarven Coherer", 31.1)):
        row = {"label": label, "category": "Misc", "stats": {"weight": 0, "value": 0}}
        assert loot.wanted(session, row, SimpleNamespace(room=room), body=True) == "quest"
    session.cur["possessions"] = {"items": [{"id": "02000001", "count": 1}]}
    assert [t.form for t in quest_things.waiting(session, "Parts")] == ["02000002"]
    quest_things._index.cache_clear()
    assert quest_things.index(esm, order, tmp_path) == data
    cache, = tmp_path.glob("quest_data_*.json")
    cache.write_text("{")
    quest_things._index.cache_clear()
    assert quest_things.index(esm, order, tmp_path) == data
    assert not quest_things.index(esm, [], tmp_path).names
    assert 0x01000005 in quest_things.load(esm, [plugin, filler], tmp_path)
    assert len(list(tmp_path.glob("quest_data_*.json"))) == 3


def test_later_plugin_can_delete_a_quest_item_or_make_its_name_ambiguous(tmp_path):
    esm, filler, patch = tmp_path / "Oblivion.esm", tmp_path / "Other.esp", tmp_path / "Patch.esp"
    esm.write_bytes(_rec(b"TES4", 0))
    filler.write_bytes(_rec(b"TES4", 0, _text(b"MAST", esm.name)))
    plugin = _expansion(tmp_path / "Parts.esp")
    order = [filler, plugin, patch]
    # The patch's second master is runtime slot 2. Its own forms are in slot 3.
    deleted = bytearray(_rec(b"MISC", 0x01000002))
    deleted[8:12] = _id(0x20)
    patch.write_bytes(
        _rec(b"TES4", 0, _text(b"MAST", esm.name), _text(b"MAST", plugin.name))
        + _group(b"MISC", 0, bytes(deleted),
                 _rec(b"MISC", 0x02000004, _text(b"FULL", "Dwarven Cog"), _text(b"EDID", "ordinary"))))
    data = quest_things.index(esm, order, tmp_path)
    assert data.items == {"02000001"} and not data.names
    assert not data.needs


def test_what_a_quest_only_counts_is_known_by_name_and_by_who_sells_it(tmp_path):
    """Urzara had eight of nine rooms for Battlehorn Castle. The ninth was for sale, and nobody said so."""
    esm, hall = tmp_path / "Oblivion.esm", 1 << 24
    esm.write_bytes(_rec(b"TES4", 0))
    plugin = tmp_path / "Hall.esp"

    def deed(n, key, name, *more):
        return _rec(b"BOOK", hall + n, _text(b"EDID", key), _text(b"FULL", name), *more)

    def script(n, *lines):
        return _rec(b"SCPT", hall + n, _text(b"SCTX", "\n".join(lines)))

    def raises(name):
        return "begin onadd player", "if doonce == 0", f"set {name} to ( {name} + 1 )", "endif", "end"

    plugin.write_bytes(
        _rec(b"TES4", 0, _text(b"MAST", esm.name))
        + _group(b"QUST", 0, _rec(b"QUST", hall + 5, _text(b"EDID", "hall"), _text(b"FULL", "The Hall"),
                                  _sub(b"SCRI", _id(hall + 6))))
        + _group(b"SCPT", 0, script(
            6, "begin gamemode", "if player.getitemcount bed == 1 && once == 0",
            "set total to ( total + 1 )", "endif", "if candles == 2 && twice == 0", "set total to total + 1",
            "endif", "if total == 3", "setstage hall 50", "endif", "hallwares.setownership seller", "end"),
            script(7, *raises("hall.total")), script(8, *raises("hall.candles")))
        + _group(b"BOOK", 0, deed(1, "bed", "Hall Bedroom"),
                 deed(2, "cellar", "Hall Cellar", _sub(b"SCRI", _id(hall + 7))),
                 deed(3, "candle", "Hall Candles", _sub(b"SCRI", _id(hall + 8))))
        + _group(b"NPC_", 0, _rec(b"NPC_", hall + 10, _text(b"EDID", "seller"), _text(b"FULL", "Nilphas")))
        + _group(b"CONT", 0, _rec(b"CONT", hall + 11, _text(b"FULL", "Chest"), *(
            _sub(b"CNTO", _id(hall + n) + _id(1)) for n in (1, 2, 3))))
        + _group(_id(hall + 4), 6, _rec(b"REFR", hall + 12, _text(b"EDID", "hallwares"), _sub(
            b"NAME", _id(hall + 11)), _sub(b"DATA", struct.pack("<6f", *range(6))))))
    needs = quest_things.load(esm, [plugin])
    things = needs[hall + 5].things
    assert {(t.name, t.count, t.stage, t.collection, t.seller, t.places) for t in things} == {
        (name, count, 50, True, "Nilphas", ()) for name, count in (
            ("Hall Bedroom", 1), ("Hall Cellar", 1), ("Hall Candles", 2))}
    s = SimpleNamespace(cur={"active_quest": f"{hall + 5:08X}", "active_quest_stage": 40, "possessions": {
        "items": [{"id": f"{hall + 1:08X}", "count": 1}, {"id": f"{hall + 3:08X}", "count": 1}]}},
        quest_catalog={hall + 5: quest_log.Quest("The Hall", ())}, quest_things=needs)
    said = quest_things.how(s, "The Hall")
    assert "Hall Cellar" in said and "Hall Candles (2)" in said and "Nilphas sells" in said
    assert "Bedroom" not in said


LID, CHEESE = 0x500, 0x501
IN_POT = """Begin OnActivate
if isActionRef player == 1 && GetStage MG02 >= 80 && player.getitemcount BlackSoulGem == 1
    setstage MG02 85
endif
End"""


def test_what_is_to_be_used_somewhere_is_looked_for_first(tmp_path):
    """batch1_neutral_223 was never told that the way on is the cheese, as only the pot's script names it."""
    needs = quest_things.load(_master(tmp_path / "a.esm", script=IN_POT))
    thing = next(t for t in needs[QUEST].things if t.used)
    assert (thing.name, thing.stage, thing.asks) == ("Black Soul Gem", 85, ((">=", 80),))
    good = _serving("good", needs)
    assert quest_things.rows(good, TITLE)[0]["take"] == "Black Soul Gem"
    # The use of it is that same way, and no other: so the lawful may take it as well.
    assert [(w.asks, w.form) for w in needs[QUEST].ways if w.stage == 85] == [(((">=", 80),), f"{GEM:08X}")]


@pytest.mark.parametrize("change, serves, lifts", [
    ({}, "good", True), ({}, "evil", False),  # she steals for no such quest
    ({"link": "0x0000FFFF"}, "good", False),  # a door to another place
    ({"mid": [300.0, 0.0, 0.0]}, "good", False),  # a lid of something else
])
def test_the_lid_over_what_a_quest_waits_for_may_be_opened(change, serves, lifts):
    lid = {"ref": f"0x{LID:08X}", "base": "0x1", "ft": 24, "pos": [0.0, 0.0, 0.0], "mid": [0.0, 0.0, 10.0],
           "rad": 60.0, "open_state": 3, "locked": 1, "lock_level": 90, **change}
    lying = {"ref": f"0x{CHEESE:08X}", "base": "0x2", "ft": 27, "pos": [5.0, 0.0, 20.0]}
    place = quest_things.Place(f"{CHEESE:08X}", "", (5.0, 0.0, 20.0), HALL)
    thing = quest_things.Thing("00000002", "Olroy Cheese", 1, 85, ((">=", 80),), (place,), used=True)
    session = _serving(serves, {QUEST: quest_things.Needs((thing,), ())}, nearby=[lid, lying])
    assert quest_things.under(session, f"{LID:08X}") == (TITLE if lifts else None)
    assert bool(alignment.may_enter_or_pick(session, f"{LID:08X}")) is lifts
