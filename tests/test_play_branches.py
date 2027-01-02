"""What she answered to the questions of a talk is remembered, as in two recorded ones (AI-1225)."""

from types import SimpleNamespace as NS

import pytest

from vibqa.play import curiosity, dialogue_gates, talk, v3
from vibqa.play.quests.branches import REST, TIRED, Branches

ROLAND, ERIDOR = "0001DB1D", "000039A7"
LIST = ["Rumors", "Seridur", "Vampire", "Persuasion", "Goodbye"]
CHAIN = ["Calm down and explain, Roland.", "What happened that night?", "Why didn't you tell someone?"]
ASKS = ["I have some questions.", "Nevermind."]
MORE = ["Why are you here?", "Where are you looking?", "Nevermind."]


def _menu(labels):
    return {"kind": "dialogue", "text": ["x"], "options": [
        {"i": i, "label": label} for i, label in enumerate(labels)]}


@pytest.fixture
def s(monkeypatch):
    monkeypatch.setattr(talk.loot, "_hours", lambda session: session.hours)
    return NS(_stash={}, hours=0.0, cur={"mode": 2, "nearby": []}, saved_journal=None, quest_catalog={},
              completed_quests=[], name_of=lambda ref, base: "Eridor",
              progress=NS(curiosity=curiosity.Memory()), quest_updates=NS(pending=set(), moves=0))


def _asks(s, ref, topic, *turns):
    """She asks `topic`, and then says each of `turns`: (what she says, what is on the screen after it)."""
    first, *rest = turns
    s.progress.curiosity._speaker = ref
    before = _menu(first)
    talk.follow(s, {}, before, {"action": "ask", "result": {
        "outcome": "choice", "speaker": {"ref": ref}, "asked": [{"topic": topic}] if topic else []}})
    for said, labels in rest:
        menu = _menu(labels) if labels else {}
        talk.follow(s, before, menu, {"action": "menu_select", "clicked_label": said, "result": {}})
        before = menu
    return before


def test_a_topic_whose_questions_are_all_answered_is_heard(s):
    """Mograsha went through the same three questions five times. "Vampire", which the quest waited for, was
    next to them in the list (vanilla_new_knight_055)."""
    menu = _asks(s, ROLAND, "Seridur", CHAIN[:1],
                 (CHAIN[0], CHAIN[1:2]), (CHAIN[1], CHAIN[2:]), (CHAIN[2], LIST))
    assert [r["label"] for r in menu["options"] if r.get("already_heard")] == ["Seridur"]
    s.progress.curiosity.choices.add((ROLAND, "Seridur"))
    assert [r["label"] for r in talk.topics(s, menu, ROLAND, set())] == ["Rumors", "Vampire"]


def test_with_an_answer_left_to_try_the_topic_stays_open(s):
    menu = _asks(s, ROLAND, "Vampire", ["I'm not going to kill you.", "Yes. Prepare yourself."],
                 ("I'm not going to kill you.", LIST))
    assert not any(r.get("already_heard") for r in menu["options"])
    again = _menu(["Yes. Prepare yourself.", "I'm not going to kill you."])
    talk.follow(s, menu, again, {"action": "menu_select", "clicked_label": "Vampire", "result": {}})
    assert [r["label"] for r in again["options"] if r.get("tried_before")] == ["I'm not going to kill you."]


def test_a_question_that_is_looked_at_twice_came_of_the_same_topic(s):
    """After each step the view is made with the decision, and once more for the next one. That one booked the
    questions of "Seridur" under the greeting, and Roland was left alone for good (vanilla_new_good_066)."""
    s.progress.curiosity._speaker = ROLAND
    said = {"action": "ask", "result": {"outcome": "choice", "speaker": {"ref": ROLAND},
                                        "asked": [{"topic": "Seridur"}]}}
    before = {}
    for _ in range(TIRED):
        for last, labels in zip((said, *CHAIN), (CHAIN[:1], CHAIN[1:2], CHAIN[2:], LIST), strict=True):
            last = last if last is said else {"action": "menu_select", "clicked_label": last, "result": {}}
            menu = _menu(labels)
            talk.follow(s, before, menu, last)
            talk.follow(s, {}, menu, last)  # as the next view does
            before = menu
    assert list(s._stash["talks"]) == [f"{ROLAND}|seridur"]
    assert s._stash["talks"][f"{ROLAND}|seridur"]["vain"] == TIRED
    assert talk._branches(s).tired(ROLAND, "GREETING", 0.0, talk._quests_at(s)) == 0


@pytest.fixture
def roland(s, monkeypatch):
    """She has heard "Vampire" from Roland at stage 60. At 80 it has him ask whether she would kill him."""
    at = [60]
    monkeypatch.setattr(talk.quest_log, "stages_now", lambda session: {0x1D21C: at[0]})
    s.name_of = lambda ref, base: "Roland Jenseric"
    s.dialogue_gates = dialogue_gates.Gates(staged={("roland jenseric", "vampire"): (
        ((0x1D21C, 3, 100.0),), ((0x1D21C, 3, 80.0),), ((0x1D21C, 3, 50.0),))})
    s.progress.curiosity._speaker = ROLAND
    for topic in LIST[:3]:
        s.progress.curiosity._answers[ROLAND, topic] = curiosity._Answer("Heard.", False, 1)
    talk._branches(s).note(ROLAND, "Vampire", 2)
    s.stage = at
    return s


def _offered(s):
    return [row["label"] for row in talk.topics(s, _menu(LIST), ROLAND, set())]


def test_a_topic_with_another_answer_since_the_quest_moved_is_news(roland):
    s = roland
    assert _offered(s) == []
    s.stage[0] = 80
    talk.spoken(s, ROLAND)  # her own talk with him moved it: nothing has happened since
    assert _offered(s) == ["Vampire"]
    menu = _menu(LIST)
    menu["options"][2]["already_heard"] = True
    talk.follow(s, {}, menu, {"action": "menu_select", "clicked_label": CHAIN[2], "result": {}})
    assert "already_heard" not in menu["options"][2] and menu["options"][2]["new_answer"]
    talk._branches(s).note(ROLAND, "Vampire", 1)
    assert _offered(s) == []  # once
    s.stage[0] = 100
    assert _offered(s) == ["Vampire"]
    s.quest_updates = NS(pending=set(), moves=0, complete=True, quests={0x1D21C: NS(completed=True)})
    assert _offered(s) == []  # a word of thanks is no news


def test_that_holds_for_what_ended_in_a_question_too(roland):
    """A notice of a quest clears what she has heard. "Seridur" stood only among the questions then, and she
    left without Roland's word about Phintias (lab_rol1)."""
    s = roland
    s.progress.curiosity._answers.clear()
    s.progress.curiosity.choices.update((ROLAND, topic) for topic in LIST[:3])
    talk.quest_memory(s).asked_at.update({(ROLAND, topic.casefold()): s.hours for topic in LIST[:3]})
    assert _offered(s) == []
    s.stage[0] = 80
    assert _offered(s) == ["Vampire"]


def test_whoever_has_another_answer_is_asked_though_they_only_repeated_themselves(roland, monkeypatch):
    s = roland
    monkeypatch.setattr(talk.skills, "go_to", lambda *_: {"outcome": "stuck", "steps": 0, "frames": 0})
    monkeypatch.setattr(Branches, "tired", lambda *_: TIRED)

    def asks():
        s.cur = {"mode": 1, "pos": [0, 0, 0], "nearby": []}
        return talk.ask(s, ROLAND)["outcome"]

    assert asks() == "nothing_new"
    s.stage[0] = 80
    assert asks() == "stuck"  # she sets out
    assert asks() == "nothing_new"  # one look for each state of her quests
    s.stage[0] = 100
    s.progress.curiosity._answers.clear()  # as in the next session
    assert asks() == "stuck"


def _through(s):
    _asks(s, ERIDOR, None, ASKS, (ASKS[0], MORE), (MORE[0], MORE), (MORE[1], MORE), (MORE[2], None))
    _asks(s, ERIDOR, None, ASKS, (ASKS[1], None))


def test_whoever_only_asks_the_same_is_left_alone_for_a_day(s, monkeypatch):
    """Eridor asked Urzara the same two questions sixty times (batch1_knight_229)."""
    def asks():
        s.cur = {"mode": 1, "pos": [0, 0, 0], "nearby": []}
        return talk.ask(s, ERIDOR)["outcome"]

    monkeypatch.setattr(talk.skills, "go_to", lambda *_: {"outcome": "stuck", "steps": 0, "frames": 0})
    _through(s)
    assert asks() == "stuck"  # she sets out for him
    for _ in range(TIRED):
        _through(s)
    assert asks() == "nothing_new"
    s.hours += REST
    assert asks() == "stuck"
    s.hours -= REST
    monkeypatch.setattr(talk.quest_log, "stages_now", lambda session: {0x3960: 40})
    assert asks() == "stuck"  # a quest has moved on


def test_the_book_is_plain_data_and_does_not_grow_for_ever():
    import json

    book = {}
    branches = Branches(book)
    for n in range(300):
        branches.turn(ROLAND, None, ["Yes", "No"], f"topic {n}")
    assert json.loads(json.dumps(book)) == book and len(book["talks"]) == 200
    assert not branches.heard(ROLAND, "topic 0") and not branches.tired(ROLAND, "topic 299", 0.0, 0)


def test_what_the_game_shows_as_new_is_asked_about(s):
    s.progress.curiosity._answers[ROLAND, "Rumors"] = curiosity._Answer("Heard.", False, 1)
    s.progress.curiosity._answers[ROLAND, "Seridur"] = curiosity._Answer("Heard.", False, 1)
    menu = _menu(LIST)
    menu["options"][1]["topic_is_new"] = True
    menu["options"][0]["topic_is_new"] = False  # this alone rules nothing out
    assert [r["label"] for r in talk.topics(s, menu, ROLAND, set())] == ["Seridur", "Vampire"]
    assert [o.get("topic_is_new") for o in v3.public_menu(menu)["options"]] == [False, True, None, None, None]
    talk.quest_memory(s).asked_at[ROLAND, "seridur"] = s.hours  # once in a talk is enough
    assert [r["label"] for r in talk.topics(s, menu, ROLAND, set())] == ["Vampire"]
