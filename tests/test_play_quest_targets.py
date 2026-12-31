"""Whom a quest points at, from the conditions of its targets and the stages in the save (AI-730)."""

import struct
from types import SimpleNamespace

import pytest
from test_play_world import _full, _group, _rec, _sub

from vibqa.play import errands, quest_guide, quest_log, quest_spots, quest_targets, tracker
from vibqa.rt_play import pilot

ALLIES, LINEAR = 0x1E72D, 0x222
COUNT, COUNTESS, GATE, CHEST = 0x701, 0x702, 0x703, 0x704
EQ, GE, OR = 0x00, 0x60, 0x01


def _ask(function, value, param=0, kind=EQ, quest=ALLIES):
    return _sub(b"CTDA", struct.pack("<B3xfIIII", kind, value, function, quest, param, 0))


def _target(ref, *asks):
    return _sub(b"QSTA", struct.pack("<II", ref, 0)) + b"".join(asks)


def _entry(stage, text):
    return b"".join((_sub(b"INDX", struct.pack("<H", stage)), _sub(b"QSDT", b"\0"),
                     _sub(b"CNAM", text.encode() + b"\0")))


def _session(tmp_path, done, variables=None, **more):
    asked = _ask(58, 10.0, kind=GE), _ask(79, 0.0, 2)
    esm = tmp_path / "a.esm"
    esm.write_bytes(_rec(b"TES4", 0) + _group(0, b"QUST", _rec(b"QUST", ALLIES, b"".join((
        _full("Allies for Bruma"), _entry(10, "Ask the other cities."), _entry(21, "The Countess promised."),
        _entry(23, "The Count promised."), _entry(40, "I closed the gate. I should speak to the Countess."),
        _target(COUNT, *asked, _ask(59, 0.0, 23)), _target(COUNTESS, *asked, _ask(59, 0.0, 21)),
        _target(GATE, _ask(53, 0.0, 2, quest=GATE), _ask(79, 22.0, 2)),
        _target(CHEST, _ask(58, 99.0, kind=EQ | OR), _ask(84, 0.0, kind=EQ | OR, quest=1), _ask(58, 98.0)))))
        + _rec(b"QUST", LINEAR, _full("Clues") + _entry(10, "A clue.") + _target(COUNT, _ask(
            59, 0.0, 20, quest=LINEAR)))))
    names = {COUNT: ("Janus Hassildor", "Skingrad"), COUNTESS: ("Millona Umbranox", "Anvil")}
    return SimpleNamespace(
        quest_catalog=quest_log.catalog(esm), quest_targets=quest_targets.load(esm),
        quest_aims=quest_spots.aims(esm), completed_quests=[], cur={},
        world=SimpleNamespace(person=names.get),
        saved_journal=quest_log.SavedJournal(((ALLIES, max(done), 0),), ALLIES, progress={
            ALLIES: (frozenset(done), variables or {})}), **more)


def test_who_has_promised_is_no_target_any_more(tmp_path):
    s = _session(tmp_path, {10})
    assert quest_targets.how(s, "allies for bruma") == (
        "It points at these people now, and at nobody else: Janus Hassildor (Skingrad), "
        "Millona Umbranox (Anvil).")
    s = _session(tmp_path, {10, 21, 40})
    assert quest_targets.how(s, "Allies for Bruma") == "It points at Janus Hassildor (Skingrad) now."
    assert set(quest_spots.aimed_at(s)) == {COUNT, GATE}  # what is not sure is still preferred
    s = _session(tmp_path, {10, 21, 40}, {2: 22.0})  # she is to close a gate first
    assert quest_targets.how(s, "Allies for Bruma") == "Nothing more is wanted of Millona Umbranox."
    assert quest_targets.how(s, "Unknown") is None


def test_a_quest_that_moved_since_the_save_knows_only_who_is_done_with_it(tmp_path):
    """AI-738: the Count of Kvatch had promised a moment ago, and rt_shara_59 set out to ask the Countess of
    Chorrol once more."""
    for updates in ({"pending": {"allies for bruma"}}, {"live": {"allies for bruma": "He promised."}}):
        s = _session(tmp_path, {10, 21}, quest_updates=SimpleNamespace(**updates))
        assert quest_targets.how(s, "Allies for Bruma") == "Nothing more is wanted of Millona Umbranox."
        assert set(quest_spots.aimed_at(s)) == {COUNT, GATE}
        s = _session(tmp_path, {10}, quest_updates=SimpleNamespace(**updates))
        assert quest_targets.how(s, "Allies for Bruma") is None


def test_the_walkthrough_says_who_is_done_with_the_quest(tmp_path, monkeypatch):
    entry = {"title": "Allies for Bruma", "form": "0001E72D", "steps": [
        {"at": [10, 90], "do": "Ask each ruler: Umbranox, Hassildor.", "parts": True}]}
    monkeypatch.setattr(quest_guide, "entries", lambda: [entry])
    monkeypatch.setattr(quest_guide, "titled", lambda query: [entry])
    s = _session(tmp_path, {10, 21})
    assert quest_guide.consult(s, "Allies for Bruma")["walkthrough_entry"]["over_with"] == (
        "Nothing more is wanted of Millona Umbranox.")
    assert quest_guide.brief(s)["Allies for Bruma"].startswith("Nothing more is wanted of Millona Umbranox.")
    assert "over_with" not in quest_guide.consult(_session(tmp_path, {10}), "Allies")["walkthrough_entry"]


def test_alternatives_and_what_the_save_does_not_know(tmp_path):
    s = _session(tmp_path, {98})
    asks = dict(s.quest_targets[ALLIES])[CHEST]
    progress = s.saved_journal.progress
    assert quest_targets._all_met(asks, progress) is True  # the last of three alternatives
    assert quest_targets._all_met(asks, {}) is None  # nobody knows whether that beast is dead
    assert quest_targets._all_met(asks[2:], {}) is False


def test_a_higher_stage_is_not_further_on_where_the_order_is_hers(tmp_path):
    """The goals read that she should speak to the Count of Leyawiin, who had promised his men already."""
    catalog = _session(tmp_path, {10}).quest_catalog
    assert catalog[ALLIES].branches and not catalog[LINEAR].branches
    recorded = [(21, 1), (40, 3)]
    assert quest_log.further_on(catalog[ALLIES], recorded) is None
    assert quest_log.further_on(quest_log.Quest("Clues", catalog[ALLIES].entries), recorded)


def test_the_goal_names_them(tmp_path):
    s = _session(tmp_path, {10, 21, 40})
    said = tracker._told(s, {"title": "Allies for Bruma", "entry": "The Countess promised."})
    assert said == "Allies for Bruma (The Countess promised.) It points at Janus Hassildor (Skingrad) now."


def test_the_stages_and_variables_of_a_quest_are_read_from_its_record():
    stage = struct.pack("<BBBBHH", 10, 1, 1, 2, 344, 433) + struct.pack("<BBB", 23, 0, 0)
    script = struct.pack("<HId", 1, 2, 22.0) + b"\0"
    whole, only_flags = 0x18000004, 0x4

    def record(flags, data, form=ALLIES, kind=59):
        return SimpleNamespace(form_type=kind, form_id=form, flags=flags, data=data)

    save = SimpleNamespace(form_ids=(), change_records=[
        record(whole, b"\1\2" + stage + script), record(only_flags, b"\3", 5),
        record(whole, b"\1", 6, kind=49),
        record(only_flags, b"\3\0", 7)])  # with a byte too many it is not what we take it for
    assert quest_log._progress(save) == {ALLIES: (frozenset({10}), {2: 22.0}), 5: (frozenset(), {})}


def test_an_errand_and_a_step_to_somebody_who_has_promised_are_over(tmp_path):
    """Her errand said "Seek Chorrol's aid", and rt_shara_57 went there. The Countess had promised her men
    long ago (AI-734)."""
    s = _session(tmp_path, {10, 21, 40}, _stash={"errand": {
        "text": "Ask Countess Umbranox for Aid for Bruma.", "decisions": 1}},
        name_of=lambda ref, base: "Millona Umbranox")
    assert quest_targets.settled(s) == {"Millona Umbranox": "Allies for Bruma"}
    assert errands.view(s)["hint"].startswith("Out of date: Millona Umbranox has given all")
    flying = SimpleNamespace(session=s)

    def over(action, why):
        return pilot.RtPilot._done_with(flying, pilot.Step(action, why))

    assert over({"type": "travel", "query": "Millona Umbranox"}, "Ask her for Aid for Bruma.")
    assert over({"type": "ask", "ref": "00000B0B"}, "She may send soldiers to Bruma.")
    assert not over({"type": "travel", "query": "Millona Umbranox"}, "Ask her about the pirates.")
    assert not over({"type": "travel", "query": "Janus Hassildor"}, "Ask him for Aid for Bruma.")
    s._stash["errand"]["text"] = "Ask Count Hassildor for Aid for Bruma."
    assert "hint" not in errands.view(s)
    s = _session(tmp_path, {10}, _stash={"errand": {"text": "Ask Umbranox.", "decisions": 1}})
    assert quest_targets.settled(s) == {} and "hint" not in errands.view(s)


@pytest.mark.parametrize("text, names", [
    ("Althel's Ghost", []), ("Desideratus Annius' Ghost", ["Desideratus Annius' Ghost"]),
    ("Bring the doll to Desideratus", ["Desideratus Annius' Ghost"]), ("Ask the Ghost", []),
    ("Hloval Dreth's Ghost", ["Hloval Dreth's Ghost"])])
def test_a_word_that_several_people_share_means_none_of_them(monkeypatch, text, names):
    people = {1: "Althel's Ghost", 2: "Desideratus Annius' Ghost", 3: "Hloval Dreth's Ghost"}
    s = SimpleNamespace(quest_catalog={9: SimpleNamespace(title="Ghosts of Vitharn")},
                        quest_targets={9: tuple((ref, ()) for ref in people)},
                        world=SimpleNamespace(person=lambda ref: (people[ref], "")))
    monkeypatch.setattr(quest_targets, "settled", lambda session: {
        people[2]: "Ghosts of Vitharn", people[3]: "Ghosts of Vitharn"})
    assert [name for name, _ in quest_targets.done_with(s, text)] == names


def test_a_target_that_the_quest_s_own_variable_rules_out_is_none(tmp_path):
    """Oreyn waits at the guild until he is spoken to (variable 2). Then he follows, the journal says the
    same, and Elara led him out of the ruin and back to the guild (AI-887)."""
    s = _session(tmp_path, {10, 40}, {2: 22.0})
    form, guild, ruin = 0x2D71B, 0x98179, 0x175AB
    ask = quest_targets.Ask
    stage = ask(58, form, 0, 0, 35.0, 2)
    s.quest_catalog = {form: quest_log.Quest("Azani Blackheart", ())}
    s.quest_targets = {form: ((guild, (ask(79, form, 2, 4, 2.0, 1), stage)),
                              (ruin, (ask(79, form, 2, 0, 2.0, 1), stage)))}
    s.quest_aims = {form: ((guild, (("==", 35),)), (ruin, (("==", 35),)))}
    spot = quest_spots.Spot("00098179", (51.0, -19.0, 290.0), 0x30535, 0.0, 0, (("==", 35),), aim=True)
    s.quest_spots = {form: (spot,)}

    def now(value, **more):
        s.saved_journal = quest_log.SavedJournal(
            ((form, 35, 0),), form, progress={form: (frozenset({20, 35}), {2: value})})
        s.quest_updates = SimpleNamespace(**more)
        return set(quest_spots.aimed_at(s)), [t for t, _ in quest_spots.aiming(s)]

    assert now(1.0) == ({guild}, ["Azani Blackheart"])
    assert now(2.0) == ({ruin}, [])
    # Moved on since the save: its variables are old, and nothing is ruled out.
    assert now(2.0, live={"azani blackheart": "We are off."})[0] == {guild, ruin}
