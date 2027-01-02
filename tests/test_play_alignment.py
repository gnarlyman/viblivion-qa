"""AI-553: a moral compass for life, and what it lets a character do."""

import json
import re
import struct
from types import SimpleNamespace

import pytest
from test_play_loot import _row, _world
from test_play_quest_spots import _group, _rec, _sub

from vibqa.play import (
    alignment,
    career,
    chores,
    locks,
    loot,
    onlookers,
    onward,
    quest_log,
    quest_spots,
    quest_things,
    quest_uses,
    skills,
    talk,
    tracker,
)
from vibqa.rt_play import moves


def test_there_are_nine_and_each_has_its_words():
    assert len(set(alignment.KEYS)) == 9
    creeds = {alignment.parse(key).creed() for key in alignment.KEYS}
    assert len(creeds) == 9 and all("for life" in c and "nobody sees" in c for c in creeds)
    assert alignment.parse("Chaotic Good").key == alignment.parse("chaotic_good").key == "chaotic_good"
    assert alignment.parse("neutral").name == "True Neutral"
    assert alignment.parse("random").key in alignment.KEYS
    for wrong in ("", "nice", "good lawful", "lawful"):
        with pytest.raises(ValueError, match="unknown alignment"):
            alignment.parse(wrong)


def test_shut_in_with_only_harm_ahead_the_good_and_the_neutral_spare_the_lives():
    """Elara refused both switches in Xedilian and looked for a way out of a sealed room, for good."""
    for key in alignment.KEYS:
        spares = "take the one in which nobody dies" in alignment.parse(key).creed()
        assert spares is not key.endswith("evil"), key
        assert ("no other way: look for a kinder one first" in alignment.parse(key).creed()) is spares


def test_it_is_given_once():
    assert alignment.given("", "").key == alignment.BEFORE  # a save from before there were any
    assert alignment.given("chaotic evil", "").key == "chaotic_evil"
    assert alignment.given("", "", "true_neutral").key == "true_neutral"
    assert alignment.given("", "neutral_evil").key == "neutral_evil"
    assert alignment.given("Neutral Evil", "neutral_evil").key == "neutral_evil"
    for other in ("lawful_good", "random"):
        with pytest.raises(ValueError, match="for life"):
            alignment.given(other, "neutral_evil")


def test_the_old_ban_on_theft_makes_room_for_it():
    said = "An Orc knight. Healing magic. Never steal. Majors: Blade."
    assert alignment.without_old_rule(said) == "An Orc knight. Healing magic. Majors: Blade."
    goal = "Make every level count. No theft. Stay alive."
    assert alignment.without_old_rule(goal) == "Make every level count. Stay alive."
    for path in career.CHARACTERS.with_name("goals").glob("*.json"):
        text = alignment.without_old_rule(json.loads(path.read_text(encoding="utf-8")).get("goal_text", ""))
        assert not re.search("steal|theft", text, re.IGNORECASE), path.name
    assert alignment.without_old_rule("No grinding, theft or quest arrows.") == "No grinding or quest arrows."


def _quest(form, editor_id, title, *scripts):
    """`scripts`: of its stages, with whether each one completes it."""
    rows = [_sub(b"EDID", editor_id.encode() + b"\0"), _sub(b"FULL", title.encode() + b"\0")]
    for ends, script in ((0, s) if isinstance(s, str) else s for s in scripts):
        rows += [_sub(b"QSDT", bytes([ends])), _sub(b"SCTX", script.encode() + b"\0")]
    return _rec(b"QUST", form, *rows)


SIDES = {"Cheydinhal Recommendation": "good", "Next of Kin": "murder", "The Lonely Wanderer": "murder",
         "Untaxing the Poor": "thieves", "Corruption and Conscience": "either", "Molag Bal": "evil",
         "Go Fish": None, "Azura": "good", "Unfriendly Competition": "either", "A Bad Bargain": "evil",
         "Mazoga the Orc": "good"}
MURDERS = {"Next of Kin", "The Lonely Wanderer"}


def _master(path):
    path.write_bytes(_rec(b"TES4", 0) + _group(
        b"QUST", 0,
        _quest(1, "MG02Alter", "Cheydinhal Recommendation", "ModPCFame 1", "player.additem gold001 5"),
        _quest(2, "Dark11Kin", "Next of Kin", "ModPCInfamy 1"),
        _quest(3, "Dark06Wanderer", "The Lonely Wanderer", "set x to 1"),
        _quest(4, "TG02taxes", "Untaxing the Poor", "ModPCInfamy 2"),
        _quest(5, "MS10", "Corruption and Conscience", "ModPCFame 1", "ModPCInfamy 2"),
        _quest(6, "DAMolagBal", "Molag Bal", "ModPCFame 1"),
        _quest(7, "SQ09", "Go Fish", "; ModPCFame 1"),
        _quest(8, "DAAzura", "Azura", "ModPCInfamy 1"),
        _quest(9, "MS29", "Unfriendly Competition", (1, "player.additem gold001 5"), (1, "ModPCInfamy 1")),
        _quest(10, "MSX", "A Bad Bargain", (0, "player.additem gold001 5"), (1, "ModPCInfamy 1")),
        _quest(11, "MS91", "Mazoga the Orc")) + _group(b"DIAL", 0, _rec(
            b"DIAL", 90, _sub(b"EDID", b"Mazoga\0")), _group(struct.pack("<I", 90), 7, _rec(
                b"INFO", 91, _sub(b"QSTI", struct.pack("<I", 11)), _sub(b"SCTX", b"ModPCFame 1\0")))))
    return path


def _knows(path, **more):
    return SimpleNamespace(quest_sides=alignment.load(_master(path / "a.esm")),
                           quest_catalog={n: quest_log.Quest(title, ()) for n, title in enumerate(SIDES, 1)},
                           **more)


def test_fame_and_infamy_say_what_a_quest_serves(tmp_path):
    session = _knows(tmp_path)
    assert {title: alignment.quest_side(session, title) for title in SIDES} == SIDES


@pytest.mark.parametrize(("key", "refused"), [
    ("lawful_good", {*MURDERS, "Molag Bal", "A Bad Bargain", "Untaxing the Poor"}),
    ("chaotic_good", {*MURDERS, "Molag Bal", "A Bad Bargain"}),
    ("lawful_neutral", {*MURDERS, "Molag Bal", "A Bad Bargain", "Untaxing the Poor"}),
    ("true_neutral", MURDERS),
    ("chaotic_neutral", MURDERS),
    ("lawful_evil", {"Untaxing the Poor"}),
    ("chaotic_evil", set()),
])
def test_who_refuses_what(tmp_path, key, refused):
    session = _knows(tmp_path, alignment=alignment.parse(key))
    assert {title for title in SIDES if alignment.refuses(session, title)} == refused


def test_what_she_has_begun_she_can_finish():
    """A good character took on a quest of no side, and would not take the one thing it goes on with."""
    for key in alignment.KEYS:
        hers = alignment.parse(key)
        for side in (None, *alignment.ASKED_FOR.values(), alignment.THIEVES):
            assert hers.may_steal_for(side, other_way=False) is (hers.refuses(side) is None), (key, side)
            assert not (hers.may_steal_for(side, other_way=True) and hers.law == "lawful")
    assert not alignment.parse("chaotic good").may_steal_for(None, other_way=True)


DOOR, INSIDE, OUTSIDE = "00000D00", "00000C01", "00000C02"


def _street(monkeypatch, key, *, quest=False, watched=False, side=None):
    monkeypatch.setattr(quest_spots, "open_stages", lambda s: [(1, "A Quest", 10)])
    monkeypatch.setattr(quest_spots, "rows", lambda s, title, among=None: [{"cell": INSIDE}] if quest else [])
    for module in (quest_uses, quest_things):
        monkeypatch.setattr(module, "rows", lambda s, title: [])
    guard = {"ref": "0x00000A11", "base": "0x00000A12", "ft": 35, "pos": [200, 0, 0], "hp": 100}
    return SimpleNamespace(
        alignment=alignment.parse(key), names={}, name_of=lambda ref, base: "Guard", quest_things={},
        quest_sides={1: side} if side else {}, quest_catalog={1: SimpleNamespace(title="A Quest")},
        world=SimpleNamespace(leads_into=lambda ref, cell: (ref, cell) == (DOOR, INSIDE)),
        cur={"mode": 1, "pos": [0, 0, 0], "cell_id": OUTSIDE, "nearby": [guard] if watched else [],
             "target": {"ref": f"0x{DOOR}", "form_type": 24}, "crime_warning": True,
             "possessions": {"items": [{"id": "0x0000000A", "count": 90}]}},
        saved_stats={"skills": {"Security": 40}})


@pytest.mark.parametrize("key,quest,side,opens", [
    ("chaotic_evil", False, None, True), ("lawful_evil", False, None, False),
    ("lawful_good", False, None, False), ("lawful_good", True, "good", True),
    ("chaotic_good", True, None, True), ("lawful_good", True, "thieves", False)])
def test_who_opens_a_door_against_the_law(monkeypatch, key, quest, side, opens):
    """The one who steals for gain stood before Agarmir's house, and only looked for another way."""
    s = _street(monkeypatch, key, quest=quest, side=side)
    assert bool(alignment.may_enter_or_pick(s, DOOR)) is opens
    assert onward._free(s, s.cur, DOOR) is opens
    target = {"type": "DOOR", "ref": DOOR, "name": "Door", "crime_warning": True, "lock_prompt": "Average"}
    note = locks.note(s, target)
    assert note.startswith(locks.UNSEEN) is opens
    assert bool(moves._lock({"target": {**target, "lock_note": note}})) is opens
    s = _street(monkeypatch, key, quest=quest, side=side, watched=True)
    note = locks.note(s, target)
    assert ("Guard would see it" in note) is opens and not onward._free(s, s.cur, DOOR)
    assert moves._lock({"target": {**target, "lock_note": note}}) == ""


@pytest.mark.parametrize("key, side, opens", [
    ("lawful_good", "good", True), ("neutral_evil", "good", True), ("lawful_good", "thieves", False),
    ("lawful_evil", "good", True)])
def test_a_door_that_the_quest_itself_points_at_may_be_opened(monkeypatch, key, side, opens):
    """Urzara stood before a cage of ogres whom Malacath wants set free, a quest for the good, and was told
    that to pick the lock is a crime. Nothing of the quest lies in another room behind it (AI-1197)."""
    s = _street(monkeypatch, key, side=side)
    s.quest_aims = {1: ((int(DOOR, 16), (("==", 10),)), (0xD01, (("==", 20),)))}
    assert bool(alignment.may_enter_or_pick(s, DOOR)) is opens
    later = alignment.may_enter_or_pick(s, "00000D01")  # the quest is not there yet
    assert later is None or alignment.of(s).for_gain


@pytest.mark.parametrize("stage, opens", [(10, True), (90, False)])
def test_a_thing_asked_for_later_is_no_other_way_in(monkeypatch, stage, opens):
    """batch1_knight_193, lawful good with 57 lockpicks, stalled at the house of Agarmir: his quest asks for a
    shovel at its end, and what sets the next stage counted as a way on without it."""
    s = _street(monkeypatch, "lawful_good", quest=True, side="either")
    monkeypatch.setattr(quest_spots, "open_stages", lambda s: [(1, "A Quest", stage)])
    shovel = quest_things.Thing("0001D0AF", "Shovel", 1, 100, ((">=", 90),), ())
    s.quest_things = {1: quest_things.Needs((shovel,), ways=(
        quest_things.Way(60, (("<", 60),), ""), quest_things.Way(150, ((">=", 90),), "")))}
    assert bool(alignment.may_enter_or_pick(s, DOOR)) is opens


def test_at_a_watched_door_she_crouches_until_nobody_looks(monkeypatch):
    """The Watch walks the street of Roland Jenseric day and night: nobody near was never true there."""
    s = _street(monkeypatch, "lawful_good", quest=True, side="good", watched=True)
    s.cur.update(hud=["average"], body={"sneaking": 0})
    monkeypatch.setattr(onward.companions, "fighting", lambda s, obs: False)
    seen = {"target": {"name": "Door", "lock_prompt": "Average"}}
    assert onward._only_watched(s, s.cur, seen, DOOR) and not onward._may_pick(s, s.cur, seen, DOOR)
    plan = {"door": DOOR, "next": "hide", "hid": 0}

    def turn(outcome=None, **body):
        s.cur["body"] = body
        out = onward._hide(s, s.cur, {**seen, "last": {"result": {"outcome": outcome}}}, plan)
        return out and out["action"]

    press, wait = {"type": "press", "key": "sneak"}, {"type": "wait", "ms": 500}
    # One action crouches and waits, whatever the eye says. And again if somebody comes.
    assert turn(sneaking=0) == wait and turn("unseen", sneaking=1, detected=3) == wait
    assert turn("unseen", sneaking=1, detected=1) == {"type": "activate"} and plan["next"] == "pick"
    # However it ends, she stands up before the next move is hers (vanilla_new_evil_021 fought crouched).
    monkeypatch.setattr(onward, "_step", lambda s, seen: None)
    s.cur["mode"] = 2
    assert onward.step(s, seen) is None  # the lock is still on the screen
    s.cur["mode"] = 1
    assert onward.step(s, seen)["action"] == press and onward.step(s, seen) is None
    # Somebody never looks away, or an enemy comes: she gives it up.
    for outcome in ("watched", "interrupted"):
        plan = {"door": DOOR, "next": "hide", "hid": 1}
        assert turn(outcome, sneaking=1, detected=3) is None
    plan = {"door": DOOR, "next": "hide", "hid": 0}
    assert [turn("unseen", sneaking=1, detected=3) for _ in range(4)] == [wait] * onward.HIDES + [None]
    monkeypatch.setattr(onward.vision, "shop_shut", lambda s, ref: "It opens at 9.")
    assert not onward._only_watched(s, s.cur, seen, DOOR)  # to wait costs nothing
    # And who has no reason to go in does not crouch there.
    s = _street(monkeypatch, "lawful_good", watched=True)
    assert not onward._only_watched(s, s.cur, seen, DOOR)


def test_the_wait_at_a_watched_door_is_one_action_with_an_end(monkeypatch):
    """vanilla_new_good_021 waited half a second at a time at Agarmir's house. The third wait counted as
    getting nowhere, she stood up, and with the tenth the session was over."""
    s = _street(monkeypatch, "lawful_good", quest=True, side="good", watched=True)
    s.seq, s._stash, s.onward_state = 0, {"hours": 50.0}, onward.onward_state(s)
    eyes: list[int] = []

    def step(turn, kind):
        if any("key_down" in line for line in turn.lines):
            s.cur["body"] = {"sneaking": 1 - s.cur["body"]["sneaking"]}
            return s.cur
        s.cur["body"] = {**s.cur["body"], "detected": eyes.pop(0) if eyes else 3}
        return {**s.cur, "frames_run": turn.frames}

    s.step, s.cur["body"], s.cur["mode"], s.cur["hp"] = step, {"sneaking": 0}, 1, 50.0
    assert onlookers.door(s) is None  # any other wait is what it says
    s.onward_state.plan = {"door": DOOR, "next": "hide"}
    assert onlookers.door(s) == DOOR
    eyes[:] = [3] * 40 + [1, 3, 2, 1, 2]
    assert onlookers.at_door(s, DOOR) == {"outcome": "unseen", "steps": 45, "frames": 45 * onlookers.LOOK}
    assert not onlookers.in_vain(s, DOOR) and s.cur["body"]["sneaking"] == 1
    out = onlookers.at_door(s, DOOR)
    assert out["outcome"] == "watched" and out["frames"] == onlookers.PATIENCE
    assert s.cur["body"]["sneaking"] == 0  # in vain: she stands up again, all in one action
    assert "another hour" in out["hint"]
    seen = {"target": {"name": "Door", "lock_prompt": "Average"}}
    target = {"type": "DOOR", "ref": DOOR, "name": "Door", "crime_warning": True, "lock_prompt": "Average"}
    monkeypatch.setattr(onward.companions, "fighting", lambda s, obs: False)
    assert "in vain" in locks.note(s, target) and not onward._only_watched(s, s.cur, seen, DOOR)
    s._stash["hours"] += 2.0
    assert "crouches there" in locks.note(s, target) and onward._only_watched(s, s.cur, seen, DOOR)
    # A wound ends it, and so does a menu.
    for change in ({"hp": 40.0}, {"mode": 2}):
        s.step = lambda turn, kind, change=change: {**s.cur, **change, "frames_run": turn.frames}
        assert onlookers.at_door(s, DOOR)["outcome"] == "interrupted"


def _met(monkeypatch, key, *, about=(), alone=True, stages=()):
    people = [{"ref": f"0x{n:08X}", "base": "0x00000A12", "ft": 35, "pos": [200, n, 0], "hp": 40}
              for n in (0xB1, 0xB2)[:1 if alone else 2]]
    monkeypatch.setattr(quest_spots, "aimed_at", lambda s: dict.fromkeys(about, "A Contract"))
    monkeypatch.setattr(quest_log, "stages_now", lambda s: dict.fromkeys(stages, 10))
    return SimpleNamespace(alignment=alignment.parse(key), cur={"pos": [0, 0, 0], "nearby": people},
                           name_of=lambda ref, base: "Rufio", quest_sides={2: "murder"}, saved_stats={})


def test_only_the_evil_attack_who_means_them_no_harm(monkeypatch):
    for key in alignment.KEYS:
        s = _met(monkeypatch, key, about=[0xB1], alone=False, stages=[2])
        assert bool(alignment.may_attack_person(s, "000000B1")) is key.endswith("evil"), key
        assert not alignment.may_attack_person(s, "000000B2")  # her contract is about the other one
    s = _met(monkeypatch, "neutral_evil")
    assert "Dark Brotherhood" in alignment.may_attack_person(s, "000000B1")
    assert not alignment.may_attack_person(_met(monkeypatch, "neutral_evil", alone=False), "000000B1")
    s.saved_stats = {"faction_ranks": {"0002F872": 0}}
    assert not alignment.may_attack_person(s, "000000B1")  # one murder was enough


def test_the_quests_of_her_side_come_first_and_refused_ones_last(tmp_path, monkeypatch):
    names = ["Go Fish", "Next of Kin", "Cheydinhal Recommendation"]
    monkeypatch.setattr(talk, "open_quests", lambda s: [{"title": t, "entry": t} for t in names])
    monkeypatch.setattr(talk, "leads", lambda s: [])
    monkeypatch.setattr(quest_things, "theft", lambda s, title: None)
    monkeypatch.setattr(tracker, "_told", lambda s, q: q["title"])
    session = _knows(tmp_path, alignment=alignment.parse("lawful_good"))

    def order():
        text = tracker._quests(session)
        return sorted(names, key=text.index)

    assert order() == ["Cheydinhal Recommendation", "Go Fish", "Next of Kin"]
    session.alignment = alignment.parse("neutral_evil")
    assert order() == ["Next of Kin", "Go Fish", "Cheydinhal Recommendation"]


def test_a_quest_at_a_standstill_is_told_last_with_the_reason(tmp_path, monkeypatch):
    """Garrus never came to the inn. Its entry stood in full at the head of the log, and Brienne went back
    there 42 times (AI-1114)."""
    names = ["Corruption and Conscience", "Go Fish"]
    monkeypatch.setattr(talk, "open_quests", lambda s: [{"title": t, "entry": t} for t in names])
    monkeypatch.setattr(talk, "leads", lambda s: [])
    monkeypatch.setattr(quest_things, "theft", lambda s, title: None)
    monkeypatch.setattr(tracker, "_told", lambda s, q: f"all of {q['title']}")
    session = _knows(tmp_path, alignment=alignment.parse("lawful_good"))
    held = {names[0]: "nothing came of it"}
    monkeypatch.setattr(quest_spots, "silent", lambda s, title: held.get(title))
    text = tracker._quests(session)
    assert "In your log: all of Go Fish. " in text and f"{names[0]} (nothing came of it)" in text
    held[names[1]] = "nothing came of it either"
    text = tracker._quests(session)
    assert "all of" not in text and "In your log, consult journal by title for those: " in text


GEM, VASE = ("0000AAAA", _row("Black Soul Gem", 1, 50, "Miscellaneous")), (
    "0000BBBB", _row("Gold", 0, 1, "Miscellaneous"))


def _room(monkeypatch, *, seen=1, wants="Black Soul Gem"):
    """A chest of somebody else's with a quest's thing and gold. `seen`: what the sneak eye shows."""
    s, log = _world(monkeypatch, {"00000A01": [GEM, VASE]}, owned=("00000A01",), kinds={"00000A01": "CONT"})
    monkeypatch.setattr(quest_things, "to_take", lambda session, ref: (wants, "A Quest") if wants else None)
    s.name_of = lambda ref, base: {"0000AAAA": "Black Soul Gem", "0000BBBB": "Gold"}.get(base)
    s.cur["body"] = {"sneaking": 0}
    real = s.step

    def step(turn, kind):
        body = s.cur["body"]
        if kind == "hide" and getattr(turn, "pressed", None):
            body["sneaking"] = 1 - body["sneaking"]
        if body["sneaking"]:
            body["detected"] = seen
        else:
            body.pop("detected", None)
        log.append((kind, body["sneaking"]))
        return real(turn, kind)

    s.step = step
    monkeypatch.setattr(loot._Search, "step", lambda self, action, kind, frames=6: s.step(
        SimpleNamespace(pressed=bool(action) and action.get("key") == "sneak"), kind))
    return s, log


def test_she_takes_the_quests_thing_unseen_and_nothing_else(monkeypatch):
    s, log = _room(monkeypatch)
    out = loot.loot(s, "00000A01")
    assert out["took"] == {"Black Soul Gem": 1} and out["searched"][0]["stolen"] is True
    assert ("loot_open", 1) in log and s.cur["body"]["sneaking"] == 0  # crouched for it, and up again


@pytest.mark.parametrize("door,potion,active,outcome", [
    (None, "drunk", False, "done"), (None, "not_carried", True, "done"),
    ("00053025", "drunk", False, "locked_door")])
def test_what_is_guarded_is_taken_invisible_or_not_approached(monkeypatch, door, potion, active, outcome):
    # Upright and crouched Veyra was thrown out of the armory of Vitharn. Invisible the arrows were taken.
    s, log = _room(monkeypatch, wants="")
    s.cur["crime_warning"], drunk = False, []
    s.cur.setdefault("possessions", {})["effects"] = [{"code": "INVI", "active": 1}] if active else []
    walk = loot.skills.go_to
    monkeypatch.setattr(loot.quest_guide, "unseen", lambda ref: ref == "00000A01")
    monkeypatch.setattr(loot.skills, "shut_door_on_the_way", lambda session, obs, goal: door)
    monkeypatch.setattr(loot, "_unbar", lambda run, ref: {"outcome": "locked_door", "blocked_by": ref})
    monkeypatch.setattr(loot.skills, "go_to", lambda session, ref: log.append(("went", bool(
        session.cur["body"]["sneaking"]))) or walk(session, ref))
    monkeypatch.setattr(loot.potions, "drink", lambda session, query: drunk.append(query) or {
        "outcome": potion, "steps": 5, "frames": 100})
    out = loot.loot(s, "00000A01")
    assert out["outcome"] == outcome and drunk == ([] if active or door else ["Invisibility"])
    walks = [row[1] for row in log if row[0] == "went"]
    assert walks == ([True] if outcome == "done" else []) and s.cur["body"]["sneaking"] == 0
    assert outcome == "done" or out["blocked_by"] == door


@pytest.mark.parametrize("can_brew,picked,outcome", [
    (True, True, "not_carried"), (False, True, "done"), (False, False, "not_taken")])
def test_without_a_potion_she_brews_one_or_runs_for_it(monkeypatch, can_brew, picked, outcome):
    # batch1_good_188 was shut in at Vitharn, had no potion, and was refused the arrows for good.
    s, _ = _room(monkeypatch)
    s.cur["crime_warning"] = False
    monkeypatch.setattr(loot, "someone_elses", lambda session, ref: False)
    monkeypatch.setattr(loot.quest_guide, "unseen", lambda ref: ref == "00000A01")
    monkeypatch.setattr(loot.skills, "shut_door_on_the_way", lambda session, obs, goal: None)
    monkeypatch.setattr(loot.potions, "drink", lambda session, query: {
        "outcome": "not_carried", "steps": 0, "frames": 0})
    monkeypatch.setattr(chores, "recipes", lambda session, query=None: [(6, {})] if can_brew else [])
    if not picked:
        monkeypatch.setattr(loot._Search, "open", lambda self, *_: False)
    out = loot.loot(s, "00000A01")
    assert out["outcome"] == outcome and bool(out["took"]) == (outcome == "done")
    assert ("brew" in out.get("hint", "")) == (outcome != "done")


@pytest.mark.parametrize("gets_there,tries", [(1, 1), (3, 3), (9, loot.DASHES)])
def test_thrown_out_by_the_guard_she_opens_the_door_and_runs_again(monkeypatch, gets_there, tries):
    # Brienne was put outside six times, each time heard "locked door", and spent five decisions on a run.
    s, _ = _room(monkeypatch)
    s.cur["crime_warning"] = False
    gate, runs, drunk = {"state": 3, "locked": True}, [], []
    monkeypatch.setattr(loot, "someone_elses", lambda session, ref: False)
    monkeypatch.setattr(loot.quest_guide, "unseen", lambda ref: ref == "00000A01")
    monkeypatch.setattr(loot.skills, "shut_door_on_the_way",
                        lambda session, obs, goal: "00053025" if gate["state"] == 3 else None)
    monkeypatch.setattr(loot.skills, "gate_seen",
                        lambda session, ref: "shut" if gate["state"] == 3 else "open")
    monkeypatch.setattr(loot.skills, "stands_open", lambda session, ref: gate["state"] == 1)
    monkeypatch.setattr(loot.skills, "locked_target", lambda obs: "00053025")
    monkeypatch.setattr(loot.locks, "has_key", lambda session, ref: True)
    monkeypatch.setattr(chores, "recipes", lambda session, query=None: [])
    monkeypatch.setattr(loot.potions, "drink", lambda session, query: drunk.append(query) or {
        "outcome": "not_carried", "steps": 0, "frames": 0})
    reach, real = loot.skills.go_to, loot._Search.step
    monkeypatch.setattr(loot.skills, "go_to", lambda session, ref, **_: {
        "outcome": "arrived", "steps": 1, "frames": 10})

    def step(self, action, kind, frames=6):
        if kind == "open_gate":
            gate["state"] = 2
        elif kind == "gate_swings":
            gate["state"] = 1
        return real(self, action, kind, frames)

    def walk(session, ref, risky):
        assert gate["state"] == 1  # she waited outside until the leaf had swung
        assert loot.world_memory(session).hurried  # no smooth turns with the guard's spell on its way
        runs.append(ref)
        if len(runs) < gets_there:
            gate["state"] = 3
            return {"outcome": "locked_door", "blocked_by": "00053025", "steps": 1, "frames": 10}
        return reach(session, ref)

    monkeypatch.setattr(loot._Search, "step", step)
    monkeypatch.setattr(loot, "_walk_to", walk)
    out = loot.loot(s, "00000A01")
    assert len(runs) == tries and drunk[:2] == ["Invisibility", "Chameleon"] and "thrown_out" not in out
    assert not loot.world_memory(s).hurried
    if gets_there > loot.DASHES:
        assert out["outcome"] == "not_taken" and f"{tries} times" in out["hint"] and "blocked_by" not in out
    else:
        assert out["outcome"] == "done" and out["took"]


def test_before_the_eyes_of_others_she_leaves_it(monkeypatch):
    s, log = _room(monkeypatch, seen=3)
    out = loot.loot(s, "00000A01")
    assert out["took"] == {} and out["skipped"] == {"watched": 1} and out["hint"] == loot.WATCHED_HINT
    assert not any(kind == "loot_open" for kind, *_ in (e for e in log if isinstance(e, tuple)))
    assert s.cur["body"]["sneaking"] == 0


def test_noticed_is_not_seen(monkeypatch):
    """The game calls nobody a witness below "seen" (AI-829)."""
    s, _ = _room(monkeypatch, seen=2)
    out = loot.loot(s, "00000A01")
    assert out["took"] == {"Black Soul Gem": 1} and not out.get("skipped")


@pytest.mark.parametrize("comes_back", [True, False])
def test_crouched_she_aims_again_before_she_takes_it(monkeypatch, comes_back):
    """Crouching lowers the view, and the crosshair lies on the thing beside it (AI-830)."""
    s, log = _room(monkeypatch)
    aimed, go_to, at = [], skills.go_to, skills._target_ref

    def walk(session, ref):
        aimed.append(s.cur["body"]["sneaking"])
        return go_to(session, ref)

    monkeypatch.setattr(skills, "go_to", walk)
    monkeypatch.setattr(skills, "_target_ref", lambda obs: "00000B0B" if obs["body"]["sneaking"] and not (
        comes_back and 1 in aimed) else at(obs))
    out = loot.loot(s, "00000A01")
    assert out["took"] == ({"Black Soul Gem": 1} if comes_back else {})
    assert 1 in aimed and any(e[0] == "loot_open" for e in log if isinstance(e, tuple)) is comes_back
    assert comes_back or out["skipped"] == {"out of reach": 1}
    assert s.cur["body"]["sneaking"] == 0


def test_what_no_quest_needs_only_the_evil_take(monkeypatch):
    s, _ = _room(monkeypatch, wants=None)
    assert loot.loot(s, "00000A01")["skipped"] == {"owned": 1}
    s, _ = _room(monkeypatch, wants=None)
    s.alignment = alignment.parse("chaotic_evil")
    assert loot.loot(s, "00000A01")["took"] == {"Gold": 1}  # no honest merchant buys a stolen gem


def test_a_career_gives_it_and_keeps_it(tmp_path):
    assert career._usual("knight") == "lawful_good"
    character = json.loads((career.CHARACTERS / "knight.json").read_text(encoding="utf-8"))
    assert "steal" not in json.dumps(character)
    state = career.fresh("mia", "knight", 1, "chaotic_evil")
    argv = career.command(state, character, "mia_001", tmp_path / "c.json")
    assert argv[argv.index("--alignment") + 1] == "chaotic_evil"
