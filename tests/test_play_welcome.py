"""Whose home it is, and what a word to leave means (AI-1109). The scene of vanilla_new_good_041."""

import struct
from types import SimpleNamespace as NS

import pytest

from vibqa.play import alignment, companions, locks, onward, quest_spots, truce, welcome
from vibqa.play import protocol as P

HOUSE, CELLAR, TOWN = 0x30421, 0x1552C, 0x5E10
FRONT, DOWN = "0003046C", "000148DC"
RYTHE, OWNER = "0001BC27", 0x34D2
WORD = "I think you should leave."


def door(cell, link):
    return NS(cell=cell, link=link, name="Wooden Door", pos=(0, 0, 0))


def scene(hostile=0, hud=(), **more):
    rythe = {"ref": f"0x{RYTHE}", "base": P.fmt_id(OWNER), "ft": 35, "dead": 0, "hostile": hostile,
             "hp": 90.0, "hp_base": 90.0, "pos": [0.0, 150.0, 0.0]}
    return {"mode": 1, "cell_id": P.fmt_id(HOUSE), "pos": [0.0, 0.0, 0.0], "rot": [0.0, 0.0, 0.0],
            "hp": 326.0, "hud": list(hud), "world_frame": 1, "nearby": [rythe], **more}


@pytest.fixture
def brienne(monkeypatch):
    monkeypatch.setattr(P, "is_interior", lambda obs: True)
    monkeypatch.setattr(quest_spots, "open_stages", lambda session: [])
    by_ref = {0x3046C: door(HOUSE, 1), 1: door(TOWN, 0x3046C), 0x148DC: door(HOUSE, 2),
              2: door(CELLAR, 0x148DC)}
    world = NS(_by_ref=by_ref, evil=frozenset(), ranks=dict)
    homes = welcome.Homes(frozenset({WORD.casefold()}), {HOUSE: (OWNER, 0), CELLAR: (OWNER, 0)})
    return NS(world=world, homes=homes, outlaws=(), cur=scene(), new_game=True, survey=[], survey_query=None,
              driver=NS(name="codex-cli"), names_index=None, alignment=alignment.parse("neutral good"))


def look(s, **more):
    s.cur = scene(**more)
    companions.observe(s, s.cur)


def test_the_words_and_the_homes_come_from_the_game(monkeypatch):
    def sub(tag, raw):
        return tag + struct.pack("<H", len(raw)) + raw

    said = [(b"INFO", 1, 0xE0, sub(b"NAM1", b"Get  out!\0")), (b"INFO", 2, 0xC8, sub(b"NAM1", b"Hello.\0")),
            (b"DIAL", 0xE0, 0xE0, sub(b"EDID", b"Trespass\0"))]
    own = sub(b"XOWN", struct.pack("<I", OWNER))
    cells = {HOUSE: sub(b"DATA", b"\x01") + own, 2: sub(b"DATA", b"\x21") + own, 3: sub(b"DATA", b"\x01"),
             4: sub(b"DATA", b"\x01") + own + sub(b"XGLB", bytes(4)), 5: sub(b"DATA", b"\x00") + own}
    monkeypatch.setattr(welcome.E, "talk", lambda paths: said)
    monkeypatch.setattr(welcome.E, "placed", lambda paths, kinds: [
        (b"CELL", 0, cell, None, None, lambda raw=raw: raw) for cell, raw in cells.items()])
    welcome._load.cache_clear()
    assert welcome._load((), "") == welcome.Homes(frozenset({"get out!"}), {HOUSE: (OWNER, 0)})
    welcome._load.cache_clear()


def test_a_word_to_leave_counts_until_she_is_out(brienne):
    look(brienne, hud=["Quicksaving..."])
    assert not welcome.told(brienne)
    look(brienne, hud=[WORD])
    look(brienne)
    assert welcome.told(brienne)
    brienne.cur = {**scene(), "cell_id": P.fmt_id(TOWN)}
    companions.observe(brienne, brienne.cur)
    look(brienne)
    assert not welcome.told(brienne)


def test_whoever_attacks_because_she_stayed_is_no_enemy(brienne):
    look(brienne, hud=[WORD])
    look(brienne, hostile=1)
    assert truce.due(brienne, brienne.cur) == RYTHE
    out = onward._make_peace(brienne, {"mode": "game"})
    assert out["action"] == {"type": "yield", "ref": RYTHE} and "home" in out["why"]


def test_without_a_word_or_to_the_evil_it_is_an_enemy(brienne):
    look(brienne)
    look(brienne, hostile=1)
    assert truce.due(brienne, brienne.cur) is None
    brienne.alignment = alignment.parse("chaotic evil")
    look(brienne, hud=[WORD])
    look(brienne, hostile=1)
    assert truce.due(brienne, brienne.cur) is None


def test_an_outlaw_who_says_so_is_an_enemy(brienne):
    brienne.outlaws = {P.fmt_id(OWNER)}
    look(brienne, hud=[WORD])
    look(brienne, hostile=1)
    assert truce.due(brienne, brienne.cur) is None and not welcome.guest(brienne)


@pytest.mark.parametrize("action", [{"type": "wait_hour", "until": 16}, {"type": "wait_hour"}])
def test_she_waits_outside_and_not_in_their_home(brienne, monkeypatch, action):
    monkeypatch.setattr(onward, "_way_out", lambda session, obs, land=False: FRONT)
    look(brienne)
    assert onward.asked(brienne, action, brienne.cur) == {"type": "survey", "query": onward.EXITS}
    assert onward.onward_state(brienne).plan["then"] == action
    assert onward.asked(brienne, {"type": "wait", "ms": 500}, brienne.cur)["type"] == "wait"  # a moment


def test_she_may_wait_where_she_belongs_or_a_quest_goes_on(brienne, monkeypatch):
    monkeypatch.setattr(onward, "_way_out", lambda session, obs, land=False: FRONT)
    wait = {"type": "wait_hour", "until": 16}
    look(brienne)
    brienne.world.ranks = lambda: {P.fmt_id(OWNER): 0}
    assert onward.asked(brienne, wait, brienne.cur) == wait
    brienne.world.ranks = dict
    monkeypatch.setattr(quest_spots, "open_stages", lambda session: [(1, "A Brush with Death", 50)])
    monkeypatch.setattr(quest_spots, "rows", lambda session, title: [{"cell": P.fmt_id(HOUSE)}])
    assert onward.asked(brienne, wait, brienne.cur) == wait
    look(brienne, nearby=[])  # nobody is at home
    monkeypatch.setattr(quest_spots, "open_stages", lambda session: [])
    assert onward.asked(brienne, wait, brienne.cur) == wait


def test_told_to_leave_she_goes_once(brienne, monkeypatch):
    monkeypatch.setattr(onward, "_way_out", lambda session, obs, land=False: FRONT)
    look(brienne)
    assert onward._sent_away(brienne, {"mode": "game"}) is None
    look(brienne, hud=[WORD])
    assert onward._sent_away(brienne, {"mode": "game"})["action"] == {"type": "survey", "query": onward.EXITS}
    onward.onward_state(brienne).plan = None
    assert onward._sent_away(brienne, {"mode": "game"}) is None


def test_where_her_quest_wants_her_caught_she_tries_the_lock_before_everybody(brienne, monkeypatch):
    """Urzara stood at the gate of the dungeon of Bruma three times to be arrested, and was told to look for
    its key: to pick it is a crime."""
    monkeypatch.setattr(locks, "security", lambda session: 39)
    monkeypatch.setattr(locks, "picks_carried", lambda session: 3)
    monkeypatch.setattr(alignment, "_behind", lambda session, ref: None)
    monkeypatch.setattr(alignment, "watcher", lambda session: "Bruma Jailor")
    monkeypatch.setattr(alignment.quest_guide, "to_be_caught", lambda session, ref: ref == FRONT)
    look(brienne)
    at = {"type": "DOOR", "lock_prompt": "Hard", "crime_warning": True}
    said = locks.note(brienne, {"ref": FRONT, **at})
    assert said.startswith(f"{locks.IN_SIGHT}: your quest wants you caught")
    assert locks.door_worth(brienne, FRONT, "Hard", 39, 3)  # too few to open it: the try is what counts
    assert "Look for its key" in locks.note(brienne, {"ref": DOWN, **at})
    assert not locks.door_worth(brienne, DOWN, "Hard", 39, 3)
    assert locks.note(brienne, {"ref": FRONT, **at, "type": "CONT"}) == said  # a chest beside the jailor too


@pytest.mark.parametrize("gain", [False, True])
def test_a_lock_to_be_caught_at_is_left_shut_while_nobody_looks(brienne, monkeypatch, gain):
    """Elara picked the last locked cell of that dungeon on a walk past it, and nobody saw it."""
    monkeypatch.setattr(alignment, "watcher", lambda session: None)
    monkeypatch.setattr(alignment, "of", lambda session: NS(for_gain=gain))
    monkeypatch.setattr(alignment, "_behind", lambda session, ref: "Another Quest")
    monkeypatch.setattr(alignment.quest_guide, "to_be_caught", lambda session, ref: ref == FRONT)
    monkeypatch.setattr(alignment.welcome, "lets_out", lambda session, ref: False)
    assert alignment.may_enter_or_pick(brienne, FRONT) is None and alignment.may_enter_or_pick(brienne, DOWN)
    for kind in ("DOOR", "CONT"):
        row = {"ref": FRONT, "type": kind, "lock_prompt": "Very Easy", "crime_warning": True}
        assert locks.note(brienne, row) == locks.UNWATCHED


def test_locked_in_and_told_to_leave_every_pick_is_worth_it(brienne, monkeypatch):
    monkeypatch.setattr(locks, "security", lambda session: 5)
    monkeypatch.setattr(locks, "picks_carried", lambda session: 38)
    monkeypatch.setattr(alignment, "_behind", lambda session, ref: None)
    monkeypatch.setattr(alignment, "watcher", lambda session: "Rythe Lythandas")
    at = {"ref": FRONT, "type": "DOOR", "lock_prompt": "Hard", "crime_warning": True}
    look(brienne)
    assert "Look for its key" in locks.note(brienne, at)
    assert not locks.door_worth(brienne, FRONT, "Hard", 5, 38)
    look(brienne, hud=[WORD])
    assert locks.note(brienne, at).startswith(f"{locks.IN_SIGHT}: {welcome.WHY}")
    assert locks.door_worth(brienne, FRONT, "Hard", 5, 38)
    assert not locks.door_worth(brienne, FRONT, "Needs a key", 5, 38)
    assert not locks.door_worth(brienne, FRONT, "Hard", 5, 0)
    assert not locks.door_worth(brienne, DOWN, "Hard", 5, 38)  # to the cellar: no way out


@pytest.mark.parametrize("shut, out", [
    ((FRONT,), True), ((FRONT, DOWN), True), ((DOWN,), False), ((), False)])
def test_whoever_is_locked_in_by_a_friendly_host_picks_the_lock_unseen(brienne, monkeypatch, shut, out):
    # vanilla_new_knight_053 in the house of Gilen Norvalo: asked in, and no door let them out for a day
    from vibqa.play import levers

    brienne.alignment, brienne.name_of = alignment.parse("lawful good"), lambda ref, base: "Ralsa Norvalo"
    brienne.world._cells = {HOUSE: NS(world=None), CELLAR: NS(world=None), TOWN: NS(world=0x3C)}
    for ref, row in brienne.world._by_ref.items():
        row.ref = ref
    monkeypatch.setattr(locks, "security", lambda session: 5)
    monkeypatch.setattr(locks, "picks_carried", lambda session: 14)
    monkeypatch.setattr(alignment, "_behind", lambda session, ref: None)
    monkeypatch.setattr(levers, "_stale", lambda session, ref: False)
    monkeypatch.setattr(levers, "_lets_her", lambda session, ref: False)
    monkeypatch.setattr(levers, "_known", lambda session: {DOWN: {"passage": "hard"}} if DOWN in shut else {})
    at = {"ref": FRONT, "type": "DOOR", "lock_prompt": "Hard", "crime_warning": True}
    row = {"ref": f"0x{FRONT}", "base": "0x1", "ft": 24, "pos": [0.0, 90.0, 0.0], "open_state": 3,
           "lock_level": 42}
    look(brienne, nearby=[*scene()["nearby"], {**row, "locked": int(FRONT in shut)}])
    assert bool(alignment.may_enter_or_pick(brienne, FRONT)) is out
    assert not alignment.may_enter_or_pick(brienne, DOWN)  # to the cellar: no way out
    assert alignment.in_sight(brienne, FRONT) is None  # not while the host looks on
    assert locks.door_worth(brienne, FRONT, "Hard", 5, 14) is out
    if out:
        assert "picks it when nobody looks" in locks.note(brienne, at)
        monkeypatch.setattr(alignment, "watcher", lambda session: None)
        assert locks.note(brienne, at).startswith(f"{locks.UNSEEN}: {alignment.LOCKED_IN}")
        monkeypatch.setattr(levers, "_lets_her", lambda session, ref: True)  # she has found the key
        assert not alignment.may_enter_or_pick(brienne, FRONT)
