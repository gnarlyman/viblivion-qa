"""Winning people over for what they tell only to a friend: free rounds, a Charm, then gold (AI-791)."""

from types import SimpleNamespace

import pytest

from tests.test_play_onward import _olav, player
from tests.test_play_talk import REF, _session
from vibqa.play import (
    belongings,
    care,
    curiosity,
    dialogue_gates,
    liking,
    loot,
    onward,
    quest_log,
    skills,
    talk,
)

WHO, TOPIC, QUEST = "sabine laul", "Gather Clues", 7
SPELL = {"id": "000A97AC", "name": "Alluring Gaze", "kind": "spell", "range": "target", "magnitude": 12,
         "seconds": 30}


def _gates():
    return dialogue_gates.Gates({WHO: {TOPIC: 60}}, {TOPIC.casefold(): (
        dialogue_gates.Reply(WHO, needs=60, quest=QUEST),
        dialogue_gates.Reply(WHO, known=False, quest=QUEST, ends=True))})


@pytest.fixture
def quest(monkeypatch):
    monkeypatch.setattr(quest_log, "stages_now", lambda session: {QUEST: 22})
    monkeypatch.setattr(quest_log, "over", lambda session: set())


@pytest.fixture
def s(monkeypatch, quest):
    s = _session(monkeypatch, {
        TOPIC: ("Who are you to ask?", None, "closed"), "Accuse": ("Me?", None, "choice"),
        "Mice": ("Many.", None, "list"), "Persuasion": ("", None, "list")}, mode=1)
    s.dialogue_gates, s.dispositions_seen = _gates(), {}
    monkeypatch.setattr(belongings, "gold_count", lambda source: 1137)
    monkeypatch.setattr(liking, "teachers", lambda session: "")
    return s


def _menu(*labels):
    return {"kind": "dialogue", "text": ["Sabine Laul"],
            "options": [dict(i=i, label=t) for i, t in enumerate(labels)]}


def test_what_ends_the_talk_waits_until_she_is_liked(s):
    memory = s.progress.curiosity
    memory._answers[REF, TOPIC] = curiosity._Answer("Who are you to ask?", True, 3)  # refused before
    memory.choices.add((REF, "Accuse"))
    s._asked_at = {(REF, "accuse"): 0.0}
    out = talk.ask(s, REF)
    assert s.clicked == ["Mice"] and s.cur["mode"] == 2  # still talking
    assert out["held_back"] == [{"topic": TOPIC, "needs_disposition": 60}]
    menu = _menu(TOPIC, "Persuasion", "Goodbye")
    assert talk.topics(s, menu, REF, set()) == [] and talk.more(s, menu, REF)
    s.dispositions_seen[WHO] = 64
    assert talk.opened(s, menu, REF) == {TOPIC.casefold()}
    assert [r["label"] for r in talk.topics(s, menu, REF, set())] == [TOPIC]


def test_a_question_of_theirs_does_not_hide_that(s):
    """Orgnolf asks whether she accuses him. She said no, and was not told that he wants to be liked."""
    assert talk.ask(s, REF)["outcome"] == "choice"
    s.progress.curiosity.choices.add((REF, "Accuse"))
    s.progress.curiosity._answers[REF, "Mice"] = curiosity._Answer("Many.", False, 1)
    assert talk.on_with_it(s, _menu(TOPIC, "Accuse", "Mice", "Persuasion", "Goodbye"), REF)


@pytest.mark.parametrize("score, gold, charm, held", [
    (52, 1137, None, True),  # 3 payments of 60: a quest is worth that
    (52, 200, None, False), (52, 200, SPELL, True),
    (None, 200, None, True)])  # what they think of her now may be better than the last time
def test_a_talk_goes_on_while_something_can_be_done(monkeypatch, s, score, gold, charm, held):
    s.progress.curiosity.contacts[REF] = {"person": "Sabine Laul", "previous_persuasion": dict(
        disposition=52, free_round=False, bribe_gold=60, offered_bonus=4)}
    s.dispositions_seen = {} if score is None else {WHO: score}
    s.progress.curiosity.choices.add((REF, "Accuse"))
    s._asked_at = {(REF, "accuse"): 0.0}
    monkeypatch.setattr(belongings, "gold_count", lambda source: gold)
    monkeypatch.setattr(liking, "charm", lambda session, ref: charm)
    out = talk.ask(s, REF)
    assert TOPIC not in s.clicked and out["outcome"] == "done"
    assert bool(out.get("held_back")) is held and bool(out.get("not_asked")) is not held
    if not held:
        assert "like you better first" in out["hint"] and out["now_liked"] == 52


def test_free_rounds_then_a_charm_then_gold(monkeypatch, quest):
    s = player(progress=SimpleNamespace(curiosity=SimpleNamespace(_answers={}, _speaker="7")),
               dispositions_seen={"olav": 48}, dialogue_gates=dialogue_gates.Gates({"olav": {TOPIC: 60}}, {
                   TOPIC.casefold(): (dialogue_gates.Reply("olav", needs=60, quest=QUEST),)}))
    s._put_off = {("7", TOPIC.casefold())}
    known = [SPELL]
    monkeypatch.setattr(care, "_known_charm", lambda *a: known[0])

    def then(score, free, net, purse=1137):
        out = onward.decide(s, _olav("Bribe", "Start", "Done", kind="persuasion", last={
            "clicked_label": "Boast", "result": {"persuasion_round": {"net": net}}}, persuasion=dict(
                disposition=score, free_round=free, bribe=dict(
                    gold=60, disposition_bonus=4, disposition_if_paid=score + 4, gold_if_paid=purse - 60),
                opens_at_higher_disposition={"topics": [{"topic": TOPIC, "needs_disposition": 60}]})), "n")
        return out and ("Bribe", "Start", "Done")[out[0]["action"]["option"]]

    assert then(48, True, 5) == "Start" and not getattr(s, "_charm_next", None)
    assert then(52, False, 4) == "Done" and s._charm_next == "7"
    out = onward.decide(s, _olav(TOPIC, "Persuasion", "Goodbye", last={"clicked_label": "Done"}), "n")
    assert out[0]["action"] == {"type": "ask"}
    s._charm_next, s._charmed = None, {"7": 0.0}  # it has been tried
    assert then(52, False, 4) == "Bribe" and then(52, False, 4, purse=200) is None
    assert then(52, True, -3) == "Bribe"  # the free rounds do not help any more
    s._charmed, known[0] = {}, None
    assert then(52, False, 4) == "Bribe"


def test_a_charm_is_cast_between_two_talks(monkeypatch, s):
    s.cur, s._charm_next, cast = {"mode": 2, "top_menu": 1009, "nearby": []}, REF, []
    s.progress.curiosity._speaker = REF
    s.progress.curiosity.choices.add((REF, "Accuse"))
    s._asked_at, s.dispositions_seen = {(REF, "accuse"): 0.0}, {WHO: 52}
    monkeypatch.setattr(care, "charm", lambda session, ref: cast.append((ref, session.cur["mode"])) or {
        "spell": "Alluring Gaze", "outcome": "cast_unconfirmed", "steps": 4, "frames": 40})
    out = talk.ask(s, REF)
    assert cast == [(REF, 1)] and s.clicked[0] == "Goodbye" and out["charm"] == "Alluring Gaze"
    assert out["held_back"] and WHO not in s.dispositions_seen  # on to a look at what it did
    assert s._charm_next is None and liking.charm(s, REF) is None  # once in a while


def test_a_charm_is_bought_where_it_is_taught(monkeypatch):
    rows = [dict(name=n, effects=e, base_min_skill=k) for n, e, k in (
        ("Alluring Gaze", ["Charm"], 0), ("Seductive Charm", ["Charm"], 25), ("Voice", ["Charm"], 50),
        ("Protect", ["Shield"], 0))]
    size = {"Alluring Gaze": 12, "Seductive Charm": 24, "Voice": 36}
    effect = dict(code="CHRM", range="target", area=0, hostile=False, detrimental=False, duration=30)
    magic = SimpleNamespace(spell=lambda name: [dict(effect, magnitude=size[name])])
    s = SimpleNamespace(world=SimpleNamespace(providers={"5": {"spells": rows}}), magic=magic,
                        cur={"possessions": {"spells_complete": True, "spells": []}},
                        saved_stats={"skills": {"Illusion": 30}}, name_of=lambda ref, base: "Kud-Ei")
    monkeypatch.setattr(care, "_known_charm", lambda *a: None)
    assert liking.castable(s, "5") == ["Seductive Charm", "Alluring Gaze"]
    assert liking.to_learn(s, "5") == ["Seductive Charm"] and liking.to_learn(s, "6") == []
    s.saved_stats = {"skills": {"Illusion": 5}}
    assert liking.to_learn(s, "5") == ["Alluring Gaze"] and "Kud-Ei" in liking.teachers(s)
    monkeypatch.setattr(care, "_known_charm", lambda *a: SPELL)
    assert liking.to_learn(s, "5") == []


def test_hours_count(monkeypatch):
    s = SimpleNamespace(cur={}, magic=None, _charmed={"7": 1.0}, _stash={"hours": 2.0})
    monkeypatch.setattr(care, "_known_charm", lambda *a: SPELL)
    assert loot._hours(s) == 2.0 and liking.charm(s, "7") is None
    s._stash["hours"] = 3.5
    assert liking.charm(s, "7") == SPELL


@pytest.mark.parametrize("score, magnitude, purse, then", [
    (47, 12, 25000, "gold"), (68, 12, 25000, "gold"), (73, 12, 25000, "charm"),  # as lab_carry45 did it
    (47, 0, 25000, None),  # gold ends at 77
    (47, 12, 2000, None),  # five payments are more than half of it
    (47, 50, 0, "charm"), (69, 12, 0, "charm")])  # without armor it may just do
def test_gold_comes_before_a_charm_that_is_too_weak_alone(monkeypatch, quest, score, magnitude, purse, then):
    s = SimpleNamespace()
    monkeypatch.setattr(liking, "share", lambda *_: liking.QUEST_SHARE)
    bonus = {47: 9, 68: 3, 69: 3, 73: 2}[score]
    spell = dict(SPELL, magnitude=magnitude) if magnitude else None
    assert liking.way(s, {}, TOPIC, dict(gold=275, disposition_bonus=bonus), score, 80, spell, purse) == then


def test_what_nothing_gets_out_of_them_is_told_next_to_the_quest(monkeypatch, s):
    monkeypatch.setattr(liking.quest_spots, "open_stages", lambda session: [(QUEST, "A Quest", 22)])
    s.dialogue_gates = dialogue_gates.Gates({WHO: {"Mice": 60}}, {"mice": (
        dialogue_gates.Reply(WHO, needs=60, quest=QUEST), dialogue_gates.Reply(WHO, quest=QUEST))})
    s.progress.curiosity.contacts[REF] = {"person": "Sabine Laul", "previous_persuasion": dict(
        disposition=52, free_round=False, bribe_gold=60, offered_bonus=1)}
    s.dispositions_seen, s._stash = {WHO: 52}, {}
    monkeypatch.setattr(liking, "charm", lambda session, ref: None)
    out = talk.ask(s, REF, "Mice")
    assert "held_back" not in out and "find another way" in out["hint"]
    said = liking.refused(s, "A Quest")
    assert "Sabine Laul tells of 'Mice' only from a disposition of 60 on, and it is 52" in said
    assert liking.refused(s, "Another") == ""
    s.dispositions_seen[WHO] = 64
    liking.note(s, REF, "Sabine Laul", [{"topic": "Mice"}], [])  # they answered
    assert liking.refused(s, "A Quest") == ""


YES = "Yes, I accuse you of the crime."


@pytest.fixture
def accused(monkeypatch, s):
    """Chanel, with the evidence complete: "Accuse" is open to anybody, and she confesses at 70 (AI-794)."""
    s = _session(monkeypatch, {"Accuse": ("Me?", None, "choice"), "Mice": ("Many.", None, "list"),
                               "Persuasion": ("", None, "list")}, mode=1)
    s.dispositions_seen, reply = {}, dialogue_gates.Reply
    s.dialogue_gates = dialogue_gates.Gates({WHO: {YES: 70}}, {
        "accuse": (reply(WHO, quest=QUEST, choices=(YES.casefold(), "no, i'm not accusing you.")),),
        YES.casefold(): (reply(WHO, needs=70, quest=QUEST, moves=True, to=80),
                         reply(WHO, quest=QUEST, moves=True, to=75))})
    return s


def test_whoever_would_confess_to_a_friend_is_won_over_before_the_accusation(accused):
    menu = _menu("Accuse", "Mice", "Persuasion", "Goodbye")
    out = talk.ask(accused, REF)
    assert accused.clicked == ["Mice"] and accused.cur["mode"] == 2
    assert out["held_back"] == [{"topic": "Accuse", "needs_disposition": 70, "answer": YES}]
    assert onward._win_over({"menu": menu, "last": {"result": out}})["why"].endswith(f"70 for {YES}")
    accused.dispositions_seen[WHO] = 71
    assert talk.opened(accused, menu, REF) >= {"accuse"}
    assert [r["label"] for r in talk.topics(accused, menu, REF, set())][:1] == ["Accuse"]


def test_she_accuses_anyway_when_nothing_more_wins_them_over(accused, monkeypatch):
    monkeypatch.setattr(talk, "_winnable", lambda session, menu, ref, held: [])
    menu = _menu("Accuse", "Persuasion", "Goodbye")
    assert [r["label"] for r in talk.topics(accused, menu, REF, set())] == ["Accuse"]


def test_the_accusation_itself_is_a_decision(accused):
    accused._put_off = {(REF, "accuse"), (REF, YES.casefold())}
    accused.dispositions_seen[WHO] = 71
    accused._onward_told = {}
    accused.progress.curiosity._speaker = REF
    asked = onward._trusted(accused, {"menu": _menu("Accuse", "Goodbye")})
    assert asked["action"] == {"type": "menu_select", "option": 0}
    assert onward._trusted(accused, {"menu": _menu(YES, "No, I'm not accusing you.")}) is None


@pytest.mark.parametrize("stage, found", [(60, {"accuse": (70, YES)}), (80, {})])
def test_only_an_answer_that_still_moves_the_quest_counts(accused, stage, found):
    assert accused.dialogue_gates.leads("Sabine Laul", {QUEST: stage}) == found


def test_somebody_who_has_told_everything_else_gets_one_hint(accused):
    """canvas_6 came back to Chanel after the first accusation, and the session ended with an error."""
    accused.progress.curiosity._answers[REF, "Mice"] = curiosity._Answer("Many.", False, 1)
    accused._asked_at = {(REF, "mice"): 0.0}
    out = talk.ask(accused, REF)
    assert out["asked"] == [] and out["told_before"] == ["Mice"] and "Persuasion" in out["hint"]


@pytest.mark.parametrize("score, asks", [(None, True), (57, False)])
def test_after_a_charm_what_was_held_back_is_asked_again(monkeypatch, quest, score, asks):
    """Phintias tells of Seridur from 60. She charmed him for it and then left it out (AI-808)."""
    s = _session(monkeypatch, {"Seridur": ("He is a customer.", None, "list")}, mode=1)
    s.dialogue_gates = dialogue_gates.Gates({WHO: {"Seridur": 60}}, {"seridur": (
        dialogue_gates.Reply(WHO, needs=60, quest=QUEST), dialogue_gates.Reply(WHO, quest=QUEST))})
    s.progress.curiosity._answers[REF, "Seridur"] = curiosity._Answer("Not to strangers.", False, 4)
    s.dispositions_seen = {} if score is None else {WHO: score}
    s._ask_anew = {REF}
    monkeypatch.setattr(liking, "charm", lambda session, ref: None)
    out = talk.ask(s, REF)
    assert [a["topic"] for a in out["asked"]] == (["Seridur"] if asks else [])
    assert REF not in s._ask_anew  # once


def test_a_charm_that_was_not_cast_changes_nothing(monkeypatch):
    s = SimpleNamespace(cur={"target": {}, "nearby": [], "pos": [0, 0, 0]}, magic=None, saved_stats=None,
                        dispositions_seen={"olav": 48}, name_of=lambda ref, base: "Olav")
    monkeypatch.setattr(care, "charm", lambda *a: {"outcome": "unavailable", "steps": 0, "frames": 0})
    liking.cast(s, "7")
    assert s.dispositions_seen == {"olav": 48} and not getattr(s, "_ask_anew", None)
    assert "no Charm" in liking.cast_or_say_why(s, "7")["hint"]
    monkeypatch.setattr(care, "_known_charm", lambda *a: SPELL)
    assert "right before you" in liking.cast_or_say_why(s, "7")["hint"]


def test_a_charm_walks_up_to_them_first(monkeypatch, s):
    """batch1_good_214 stood by the door, was told to go up to Vinicia first, and left the house (AI-1174)."""
    near, s.magic = [], None
    walks = [dict(outcome="stuck", steps=1, frames=9), dict(outcome="arrived", steps=2, frames=20)]
    monkeypatch.setattr(care, "_known_charm", lambda *a: SPELL)
    monkeypatch.setattr(care, "charm", lambda *a: dict(
        outcome="observed_cast" if near else "unavailable", steps=1, frames=5))
    monkeypatch.setattr(skills, "_find", lambda obs, ref: {"ref": ref, "dead": 0})
    monkeypatch.setattr(skills, "_hostiles", lambda *a: set())

    def go_to(session, ref):
        walk = walks.pop(0)
        near.extend([ref] * (walk["outcome"] == "arrived"))
        return walk

    monkeypatch.setattr(skills, "go_to", go_to)
    assert liking.cast_or_say_why(s, REF)["outcome"] == "stuck"
    assert liking.cast_or_say_why(s, REF) == {"outcome": "observed_cast", "steps": 3, "frames": 25}


@pytest.fixture
def cold(monkeypatch, quest):
    """Somebody with nothing on the list, who greets a friend with more."""
    s = _session(monkeypatch, {"Persuasion": ("", None, "list")}, mode=1)
    s.dialogue_gates = dialogue_gates.Gates({WHO: {"GREETING": 70}}, {"greeting": (
        dialogue_gates.Reply(WHO, needs=70, known=False, quest=QUEST, choices=("who leads them?",)),
        dialogue_gates.Reply(WHO, known=False, quest=QUEST))})
    s.dispositions_seen = {WHO: 56}
    monkeypatch.setattr(belongings, "gold_count", lambda source: 2533)
    monkeypatch.setattr(liking, "teachers", lambda session: "")
    return s


@pytest.mark.parametrize("topic", [None, "Who is your leader?"])
def test_who_has_nothing_to_say_to_a_stranger_is_won_over(cold, topic):
    out = talk.ask(cold, REF, topic)
    assert out["outcome"] == "done" and out["held_back"][0]["needs_disposition"] == 70
    assert cold.cur["mode"] == 2 and "Persuasion" in out["hint"]
    seen = {"mode": "menu", "last": {"result": out}, "menu": _menu("Persuasion", "Goodbye")}
    assert onward._win_over(seen)["action"] == {"type": "menu_select", "option": 0}


def test_then_she_speaks_to_them_anew(cold):
    talk.ask(cold, REF)
    cold.progress.curiosity._speaker, menu = REF, _menu("Persuasion", "Goodbye")
    assert not talk.warmer(cold, menu, REF)
    cold.dispositions_seen[WHO] = 96
    assert talk.warmer(cold, menu, REF)
    cold._onward_told = {}
    assert onward._trusted(cold, {"menu": menu})["action"] == {"type": "ask"}
    cold.clicked.clear()
    out = talk.ask(cold)
    assert cold.clicked == ["Goodbye", "Goodbye"] and out["speaker"]["ref"] == REF  # once, and not for ever
    assert not out.get("held_back") and not talk.warmer(cold, menu, REF)


def test_who_cannot_be_won_over_is_named_with_the_reason(cold, monkeypatch):
    cold.progress.curiosity.contacts[REF] = {"person": "Sabine Laul", "previous_persuasion": dict(
        disposition=56, free_round=False, bribe_gold=900, offered_bonus=4)}
    monkeypatch.setattr(liking, "charm", lambda session, ref: None)
    out = talk.ask(cold, REF, "Who is your leader?")
    assert not out.get("held_back") and "talk only from a disposition of 70" in out["hint"]


@pytest.mark.parametrize("moves", [True, False])
def test_a_list_with_something_on_it_hides_only_what_moves_no_quest(cold, moves):
    cold.dialogue_gates = dialogue_gates.Gates({WHO: {"GREETING": 70}}, {"greeting": (
        dialogue_gates.Reply(WHO, needs=70, known=False, quest=QUEST, moves=moves, choices=("mice",)),)})
    assert bool(talk.coldly(cold, _menu("Mice", "Persuasion", "Goodbye"))) is moves
