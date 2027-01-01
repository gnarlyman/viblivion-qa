"""Integration at the observation, journal reader and menu input boundaries."""

from types import SimpleNamespace

import pytest

from vibqa.play import quest_log as log
from vibqa.play import quest_spots, talk, world_map
from vibqa.play.quests import QuestIndex, QuestRecord, QuestStage
from vibqa.play.quests.memory import QuestMemory, quest_memory
from vibqa.play.session import PlaySession

MAIN, DLC = 42, 0x01002D41


def session():
    index = QuestIndex(
        {
            "0000002A": QuestRecord(
                "0000002A",
                "MQ16",
                "Light",
                (
                    QuestStage(20, ("Approach.",), False),
                    QuestStage(50, ("Talk.", "Wait."), False),
                    QuestStage(100, (), True),
                ),
            ),
            "01002D41": QuestRecord(
                "01002D41",
                "NDPilgrim",
                "Pilgrimage",
                (
                    QuestStage(5, (), False),
                    QuestStage(6, ("Visit the shrine.",), False),
                ),
            ),
        }
    )
    updates = log.Updates(index)
    return SimpleNamespace(
        quest_index=index,
        quest_updates=updates,
        cur={},
        quest_catalog=log.SessionCatalog(
            {
                MAIN: log.Quest("Light", ((10, "Go."), (50, "Wait."))),
                DLC: log.Quest("Pilgrimage", ()),
            },
            updates,
        ),
        saved_journal=log.SavedJournal(((MAIN, 10, 0),), MAIN, progress={MAIN: (frozenset({10}), {1: 2.0})}),
    )


def quest(form, stage, *done, completed=0):
    return dict(id=f"{form:08X}", stage=stage, done_stages=list(done), completed=completed)


def test_live_journal_silent_completion_and_branch_progress_without_f4(monkeypatch):
    s = session()
    u = s.quest_updates
    monkeypatch.setattr(world_map, "read_quests", lambda _: pytest.fail("opened F4"))
    u.unread.add("light")
    s.cur = dict(active_quest="0x01002D41", active_quests=[quest(MAIN, 20, 10, 20), quest(DLC, 6, 5, 6)])
    PlaySession._read_moved_quests(s)
    assert not u.unread and not u.moves and u.newest == "pilgrimage"
    assert log.stages_now(s) == {MAIN: 20, DLC: 6}
    assert log.current(s) == {"Light": "Approach.", "Pilgrimage": "Visit the shrine."}
    assert log.standing(s.quest_catalog, None, u.newest, u)["entry"] == "Visit the shrine."
    assert log.query(s.quest_catalog, None, updates=u)["active_quest"] == "Pilgrimage"
    s.cur["active_quests"][0] = quest(MAIN, 20, 10, 15, 20)
    u.observe(s.cur)
    assert u.moves == 1 and log.progress_now(s)[MAIN] == (frozenset({10, 15, 20}), {})
    s.cur["active_quests"][0] = quest(MAIN, 100, 10, 15, 20, 100, completed=1)
    u.observe(s.cur)
    PlaySession._read_moved_quests(s)
    assert (u.moves, u.moved, u.newest) == (2, "light", "light")
    assert log.finished(s.quest_catalog, s.saved_journal, "Light")
    assert log.over(s) == {MAIN} and "Light" not in log.current(s)
    assert log.standing(s.quest_catalog, s.saved_journal, "Light", u) == {}
    assert quest_spots.open_stages(s) == [(DLC, "Pilgrimage", 6)]
    u.saved()
    assert log.over(s) == {MAIN} and log.stages_now(s)[MAIN] == 100


def test_partial_and_empty_scans_are_distinct_from_missing_telemetry():
    s = session()
    u = s.quest_updates
    u.observe(dict(active_quests=[quest(DLC, 6, 6)], active_quests_complete=False))
    assert log.stages_now(s) == {MAIN: 10, DLC: 6}
    u.observe(dict(active_quests=[], active_quests_complete=False))
    assert log.stages_now(s)[DLC] == 6
    u.observe(dict(active_quests=[]))
    assert log.stages_now(s) == {} and not log.current(s)
    u.observe({})
    assert log.stages_now(s) == {MAIN: 10} and log.current(s) == {"Light": "Go."}
    u.observe({"hud_since": ["Quest updated: Light"]})
    assert "light" in u.unread and MAIN not in log.stages_now(s)


def test_unproved_conditional_log_is_not_a_new_instruction():
    s = session()
    u = s.quest_updates
    u.observe(dict(active_quests=[quest(MAIN, 50, 10, 50)]))
    assert not log.current(s)
    s.saved_journal = log.SavedJournal(((MAIN, 50, 1),), MAIN)
    assert log.current(s) == {"Light": "Wait."}
    u.observe(dict(active_quests=[quest(MAIN, 100, 50, 100)]))
    assert not log.finished(s.quest_catalog, s.saved_journal, "Light")  # no live completion flag set


@pytest.mark.parametrize(
    "hijack, key",
    [
        # Tab closed each of 103 containers. Escape brought up the pause menu: batch1_good_124 t5101.
        ({"top_menu": 1002}, "0x0F"),
        ({"top_menu": 1008}, "0x0F"),
        ({"top_menu": 1008, "load_confirm": True}, "0x01"),
        ({"top_menu": 1034, "free_round": False}, "0x01"),
        ({"load_confirm": True}, "0x01"),
        ({"modal": True}, "0x01"),
        ({"menu_tiles": [{"n": "LoadMenu"}]}, "0x01"),
    ],
)
def test_talk_cancels_hijack_before_any_click(hijack, key):
    turns = []
    s = SimpleNamespace(
        cur={"mode": 2, "top_menu": 1009, **hijack},
        seq=3,
        step=lambda turn, tag: turns.append((turn.lines, tag)) or {"frames_run": 6},
    )
    out = talk.ask(s)
    assert (out["outcome"], out["cause"], out["retry"]) == ("interrupted", "menu", "now")
    assert turns == [([f"0 key_down {key}", f"3 key_up {key}"], "talk_cancel")]


def test_memory_on_slotted_session():
    class Stub:
        __slots__ = ("quest_memory",)

    s = Stub()
    assert isinstance(quest_memory(s), QuestMemory)
    talk.spoken(s, "abc")
    assert s.quest_memory.asked_moves == {"abc": 0}


def test_unambiguous_popup_disambiguates_only_its_own_stage():
    s = session()
    o = dict(
        active_quests=[quest(MAIN, 50, 50)],
        top_menu=1011,
        menu_tiles=[
            {"n": "qadd_quest_name", "s": "Light", "v": True},
            {"n": "map_item_body", "s": "Talk.", "v": True},
        ],
    )
    s.quest_updates.observe(o)
    assert log.current(s) == {"Light": "Talk."}
    s.quest_updates.observe(dict(active_quests=[quest(MAIN, 20, 20)]))
    assert log.current(s) == {"Light": "Approach."}


def test_after_topic_hijack_never_confirms_a_one_button_load(monkeypatch):
    from vibqa.play import loot, skills

    s = session()
    s.cur = {"top_menu": 1009, "mode": 2}
    s.seq = 10
    sent = []
    s.step = lambda turn, tag: sent.append(tag) or {}
    monkeypatch.setattr(skills, "waiting_for_dialogue", lambda _: False)
    monkeypatch.setattr(
        loot,
        "_menu",
        lambda _: {"kind": "message", "text": ["Load game?"], "options": [{"label": "OK", "i": 0}]},
    )
    monkeypatch.setattr(skills, "menu_select", lambda *_: pytest.fail("confirmed load"))
    assert talk.ask(s)["outcome"] == "interrupted"
    assert sent == ["talk_cancel"]


@pytest.mark.parametrize("gold, spell, held", [
    (25000, 12, True), (25000, 0, False), (2000, 12, False), (2000, 45, True)])
def test_after_the_free_rounds_and_the_charm_gold_decides(monkeypatch, gold, spell, held):
    """Kithlan as batch1_good_178 found him. Gold alone stops at 77, and with a Charm on top it is enough."""
    from vibqa.play import belongings, dialogue_gates
    from vibqa.play.quests import DialogueOwner

    s = session()
    s.dialogue_owner, s.cur = DialogueOwner(), {}
    s.dispositions_seen = {"kithlan": 50}
    s.dialogue_gates = dialogue_gates.Gates({"kithlan": {"Conspiracy": 80}})
    last = dict(free_round=False, bribe_gold=275, disposition=50, offered_bonus=9)
    s.progress = SimpleNamespace(curiosity=SimpleNamespace(contacts={"7": {"previous_persuasion": last}}))
    monkeypatch.setattr(talk.liking, "charm", lambda *_: {"magnitude": spell} if spell else None)
    monkeypatch.setattr(talk.liking, "share", lambda *_: 0.5)
    monkeypatch.setattr(belongings, "gold_count", lambda _: gold)
    rows = [{"topic": "Conspiracy", "needs_disposition": 80}]
    menu = {"text": ["Kithlan"], "options": [{"label": "Persuasion"}]}
    assert talk._winnable(s, menu, "7", rows) == (rows if held else [])


TROLLS, REPORT, LOOK, CORPSES = "Kill the rest.", "Report it.", "Look for proof.", "Found them. Report."


@pytest.mark.parametrize("seen, entries, now", [
    # In the order that Urzara did it: the corpses at 40, the last troll at 35. The highest stage is 40 and
    # its entry still asks for trolls. batch1_knight_195 went through an empty cave for 50 minutes.
    ([(30, 40), (30, 40, 35)], ((40, 1), (30, 0)), REPORT),
    ([(30, 35, 40)], ((35, 2), (40, 1), (30, 0)), REPORT),  # the same out of a save
    ([(30, 40)], ((40, 1), (30, 0)), TROLLS),
    ([(30, 35), (30, 35, 40)], ((40, 4), (35, 3), (30, 0)), CORPSES),  # in the order of the numbers
    ([(30, 35, 40)], ((30, 0),), None),  # both at once and none of it in the save: not known
])
def test_an_entry_of_an_earlier_stage_can_be_the_last_word(seen, entries, now):
    stages = QuestStage(30, ("Go in.",), False), QuestStage(35, (REPORT, LOOK), False), QuestStage(
        40, (TROLLS, CORPSES), False)
    updates = log.Updates(QuestIndex({"0000002A": QuestRecord("0000002A", "FGC10Swamp", "Swamp", stages)}))
    master = {MAIN: log.Quest(
        "Swamp", ((30, "Go in."), (40, TROLLS), (35, REPORT), (35, LOOK), (40, CORPSES)),
        asks={2: (frozenset({40}), frozenset()), 3: (frozenset(), frozenset({40}))})}
    for done in seen:
        updates.observe(dict(active_quests=[quest(MAIN, max(done), *done)]))
    saved = log.SavedJournal(tuple((MAIN, *entry) for entry in entries), MAIN)
    assert updates.entry(MAIN, master, saved) == now


@pytest.mark.parametrize("seen, entries, branches, now", [
    ([(21, 43), (21, 23, 43)], ((43, 2), (21, 0)), True, "Skingrad will help."),
    ([(21, 23, 43)], ((23, 1), (43, 2), (21, 0)), True, "Skingrad will help."),  # the same out of a save
    ([(21, 23), (21, 23, 43)], ((23, 1), (21, 0)), True, "Ask Bravil."),
    ([(21, 23, 43)], ((23, 1), (43, 2), (21, 0)), False, "Ask Bravil."),
])
def test_where_the_order_is_hers_the_newest_entry_counts(seen, entries, branches, now):
    """Mograsha had the word of Skingrad, and read on that the Count of Bravil was still to be asked."""
    texts = (21, "Anvil will help."), (23, "Skingrad will help."), (43, "Ask Bravil.")
    updates = log.Updates(QuestIndex({"0000002A": QuestRecord("0000002A", "MQ12", "Allies for Bruma", tuple(
        QuestStage(stage, (text,), False) for stage, text in texts))}))
    for done in seen:
        updates.observe(dict(active_quests=[quest(MAIN, max(done), *done)]))
    saved = log.SavedJournal(tuple((MAIN, *entry) for entry in entries), MAIN)
    assert updates.entry(MAIN, {MAIN: log.Quest("Allies for Bruma", texts, branches=branches)}, saved) == now


def test_the_journal_is_read_once_until_something_moves(monkeypatch):
    """Every lever and every door asks for it: that took a tenth of the time between two decisions."""
    stages = QuestStage(30, ("Go in.",), False), QuestStage(40, (TROLLS,), False)
    updates = log.Updates(QuestIndex({"0000002A": QuestRecord("0000002A", "FGC10Swamp", "Swamp", stages)}))
    s = SimpleNamespace(quest_updates=updates, quest_catalog={1: None},
                        saved_journal=log.SavedJournal((), 0))
    read, entry = [], log.Updates.entry
    monkeypatch.setattr(
        log.Updates, "entry", lambda self, form, *a: read.append(form) or entry(self, form, *a))
    look = dict(active_quests=[quest(MAIN, 30, 30)], active_quests_complete=1)
    for _ in range(3):
        updates.observe(look)
        assert log.current(s) == {"Swamp": "Go in."}
        log.current(s).clear()  # each gets its own
    assert len(read) == 1
    updates.observe(dict(look, active_quests=[quest(MAIN, 40, 30, 40)]))
    assert log.current(s) == {"Swamp": TROLLS}
    s.saved_journal = log.SavedJournal(((MAIN, 40, 0),), MAIN)  # a save was read
    log.current(s)
    assert len(read) == 3
