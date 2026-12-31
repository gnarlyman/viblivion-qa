"""AI-553: a moral compass for life, and what it lets a character do."""

import json
import re
from types import SimpleNamespace

import pytest
from test_play_loot import _row, _world
from test_play_quest_spots import _group, _rec, _sub

from vibqa.play import alignment, career, loot, quest_log, quest_things, skills, talk, tracker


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
    rows = ((b"EDID", editor_id), (b"FULL", title), *((b"SCTX", s) for s in scripts))
    return _rec(b"QUST", form, *(_sub(tag, text.encode() + b"\0") for tag, text in rows))


SIDES = {"Cheydinhal Recommendation": "good", "Next of Kin": "evil", "The Lonely Wanderer": "evil",
         "Untaxing the Poor": "thieves", "Corruption and Conscience": "either", "Molag Bal": None,
         "Go Fish": None}


def _master(path):
    path.write_bytes(_rec(b"TES4", 0) + _group(
        b"QUST", 0,
        _quest(1, "MG02Alter", "Cheydinhal Recommendation", "ModPCFame 1", "player.additem gold001 5"),
        _quest(2, "Dark11Kin", "Next of Kin", "ModPCInfamy 1"),
        _quest(3, "Dark06Wanderer", "The Lonely Wanderer", "set x to 1"),
        _quest(4, "TG02taxes", "Untaxing the Poor", "ModPCInfamy 2"),
        _quest(5, "MS10", "Corruption and Conscience", "ModPCFame 1", "ModPCInfamy 2"),
        _quest(6, "DAMolagBal", "Molag Bal", "ModPCFame 1"),
        _quest(7, "SQ09", "Go Fish", "; ModPCFame 1")))
    return path


def _knows(path, **more):
    return SimpleNamespace(quest_sides=alignment.load(_master(path / "a.esm")),
                           quest_catalog={n: quest_log.Quest(title, ()) for n, title in enumerate(SIDES, 1)},
                           **more)


def test_fame_and_infamy_say_what_a_quest_serves(tmp_path):
    session = _knows(tmp_path)
    assert {title: alignment.quest_side(session, title) for title in SIDES} == SIDES


@pytest.mark.parametrize(("key", "refused"), [
    ("lawful_good", {"Next of Kin", "The Lonely Wanderer", "Untaxing the Poor"}),
    ("chaotic_good", {"Next of Kin", "The Lonely Wanderer"}),
    ("true_neutral", {"Next of Kin", "The Lonely Wanderer"}),
    ("lawful_evil", {"Untaxing the Poor"}),
    ("chaotic_evil", set()),
])
def test_who_refuses_what(tmp_path, key, refused):
    session = _knows(tmp_path, alignment=alignment.parse(key))
    assert {title for title in SIDES if alignment.refuses(session, title)} == refused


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
    (None, "not_carried", False, "not_carried"), ("00053025", "drunk", False, "door_shut")])
def test_what_is_guarded_is_taken_invisible_or_not_approached(monkeypatch, door, potion, active, outcome):
    # Upright and crouched Veyra was thrown out of the armory of Vitharn. Invisible the arrows were taken.
    s, log = _room(monkeypatch, wants="")
    s.cur["crime_warning"], drunk = False, []
    s.cur.setdefault("possessions", {})["effects"] = [{"code": "INVI", "active": 1}] if active else []
    walk = loot.skills.go_to
    monkeypatch.setattr(loot.quest_guide, "unseen", lambda ref: ref == "00000A01")
    monkeypatch.setattr(loot.skills, "shut_door_on_the_way", lambda session, obs, goal: door)
    monkeypatch.setattr(loot.skills, "go_to", lambda session, ref: log.append(("went", bool(
        session.cur["body"]["sneaking"]))) or walk(session, ref))
    monkeypatch.setattr(loot.potions, "drink", lambda session, query: drunk.append(query) or {
        "outcome": potion, "steps": 5, "frames": 100})
    out = loot.loot(s, "00000A01")
    assert out["outcome"] == outcome and drunk == ([] if active or door else ["Invisibility"])
    walks = [row[1] for row in log if row[0] == "went"]
    assert walks == ([True] if outcome == "done" else []) and s.cur["body"]["sneaking"] == 0
    assert outcome == "done" or out["hint"]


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
