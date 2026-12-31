"""Saved quest history only exposes entries identified by the player journal."""

from __future__ import annotations

import hashlib
import struct
from dataclasses import replace
from types import SimpleNamespace

import pytest

from tests.test_play_magic import _group, _rec, _sub
from vibqa.compare.ess_diff import parse_ess
from vibqa.config import DEFAULT_REPO_ROOT
from vibqa.play import quest_log


def test_guide_history_requires_the_actual_current_entry_and_excludes_unrecorded_variants():
    entries = tuple((10, f"Person {i} reported " + "news " * 80) for i in range(8))
    master = {1: quest_log.Quest("Interview", entries)}
    saved = quest_log.SavedJournal(tuple((1, 10, i) for i in (7, 6, 6, 4, 3, 2, 1)), 1)
    row = quest_log.query(master, saved, "Interview")["quests"][0]
    summary = quest_log.earlier_entries(master, saved, row)
    assert summary["more_history"] and len(summary["earlier_saved_excerpts"]) == 4
    assert [s.split()[1] for s in summary["earlier_saved_excerpts"]] == ["6", "4", "3", "2"]
    assert all(len(s) <= 85 for s in summary["earlier_saved_excerpts"])
    assert not quest_log.earlier_entries(master, saved, dict(row, entry="wrong"))
    assert not quest_log.earlier_entries(master, replace(saved, entries=((20, 7, 7),)), row)
    assert not quest_log.earlier_entries({**master, 2: master[1]}, saved, row)


def test_order_free_findings_name_what_is_still_missing_then_move_to_the_next_set():
    # AI-257: Canvas the Castle repeats each witness account at stages 20-35 and each clue at 40-60.
    people = ["Ann", "Bo", "Cy"]
    clues = ["carpet", "lectern", "tower"]
    entries = [(10, "Find the painting.")]
    entries += [(s, f"{p} told me about that night.") for s in (20, 30) for p in people]
    entries += [(s, f"I found the {c}.") for s in (40, 50) for c in clues]
    entries += [(s, f"Alternative {n}.") for n in ("one", "two") for s in (60, 70)]
    master = {1: quest_log.Quest("Canvas", tuple(entries))}
    saved = quest_log.SavedJournal(((1, 20, 2), (1, 10, 0)), 1)
    row = quest_log.query(master, saved, "Canvas")["quests"][0]
    found = row["findings_set"]
    assert [s.split()[0] for s in found["done"]] == ["Bo"]
    assert [s.split()[0] for s in found["still_missing"]] == ["Ann", "Cy"]
    # All three accounts recorded at different stages: the clue set comes next.
    saved = quest_log.SavedJournal(((1, 30, 6), (1, 20, 1), (1, 20, 2)), 1)
    found = quest_log.query(master, saved, "Canvas")["quests"][0]["findings_set"]
    assert found["done"] == [] and len(found["still_missing"]) == 3 and "carpet" in found["still_missing"][0]
    # A pair is not a set (often alternatives), and the unfiltered journal view stays compact.
    saved = quest_log.SavedJournal(((1, 60, 13), (1, 50, 10), (1, 50, 11), (1, 50, 12)), 1)
    assert "findings_set" not in quest_log.query(master, saved, "Canvas")["quests"][0]
    unfiltered = quest_log.query(master, quest_log.SavedJournal(((1, 20, 2),), 1))
    assert "findings_set" not in unfiltered["quests"][0]


def _stage(number, *items):
    return _sub(b"INDX", struct.pack("<H", number)) + b"".join(items)


def _item(text=None, *, conditional=False):
    data = _sub(b"QSDT", b"\0")
    if conditional:
        data += _sub(b"CTDA", b"\0" * 24)
    return data + (_sub(b"CNAM", text.encode("ascii") + b"\0") if text else b"")


def _quest(form, title, *stages):
    return _rec(b"QUST", form, _sub(b"FULL", title.encode("ascii") + b"\0") + b"".join(stages))


@pytest.fixture
def master(tmp_path):
    path = tmp_path / "Oblivion.esm"
    path.write_bytes(_rec(b"TES4", 0) + _group(
        b"QUST",
        _quest(
            0x401, "Unfinished Business", _stage(5, _item("Check in at the guild.")),
            _stage(10, _item()),
            _stage(20, _item("First choice.", conditional=True), _item("Second choice.", conditional=True)),
            _stage(40, _item("A later outcome.")),
        ),
        _quest(0x402, "More Unfinished Business", _stage(10, _item("Another assignment."))),
        _quest(0x403, "Ambiguous entry", _stage(10, _item("First text.") + _sub(b"CNAM", b"Another text\0"))),
        _quest(0x404, "Duplicate quest", _stage(10, _item("One."))),
        _quest(0x404, "Duplicate quest", _stage(10, _item("Two."))),
        _quest(0x01000405, "Plugin quest", _stage(10, _item("Plugin text."))),
    ))
    return quest_log.catalog(path)


def test_item_ordinal_selects_the_saved_conditional_variant(master):
    saved = quest_log.SavedJournal(((0x401, 20, 3), (0x401, 5, 0), (0x402, 10, 0)), 0x401)
    out = quest_log.query(master, saved, " Unfinished  BUSINESS ")
    assert out["active_quest"] == "Unfinished Business"
    assert out["quests"] == [{"title": "Unfinished Business", "active": True, "entry": "Second choice."}]
    assert "stage" not in str(out) and "First choice" not in str(out) and "A later outcome" not in str(out)


def test_first_recorded_item_wins_even_when_an_older_stage_is_numerically_higher(master):
    saved = quest_log.SavedJournal(((0x401, 5, 0), (0x401, 40, 4)), 0x401)
    row, = quest_log.query(master, saved, "Unfinished Business")["quests"]
    assert row["entry"] == "Check in at the guild."


@pytest.mark.parametrize("stage,item", [(5, 3), (20, 9), (10, 1)])
def test_mismatched_or_empty_latest_item_does_not_reuse_earlier_text(master, stage, item):
    saved = quest_log.SavedJournal(((0x401, stage, item), (0x401, 5, 0)), 0)
    assert quest_log.query(master, saved, "unfinished")["quests"] == [
        {"title": "Unfinished Business", "active": False},
    ]


def test_partial_matches_do_not_choose_a_quest_and_absence_is_scoped(master):
    saved = quest_log.SavedJournal(((0x402, 10, 0), (0x401, 5, 0)), 0)
    out = quest_log.query(master, saved, "business", limit=1)
    assert out["outcome"] == "ambiguous" and out["more"]
    assert out["quests"] == [{"title": "More Unfinished Business", "active": False}]
    only = replace(saved, entries=((0x402, 10, 0),))
    assert quest_log.query(master, only, "Unfinished Business")["outcome"] == "not_in_saved_log"
    assert quest_log.query(master, only, "Another topic")["outcome"] == "not_in_saved_log"
    assert quest_log.query(master, None, "Unfinished Business")["outcome"] == "unavailable"


def test_plugin_and_ambiguous_records_do_not_supply_titles_or_text(master):
    saved = quest_log.SavedJournal(((0x01000405, 10, 0), (0x403, 10, 0), (0x404, 10, 0)), 0x01000405)
    out = quest_log.query(master, saved)
    assert out["quests"] == [{"title": "Ambiguous entry"}]
    assert "active_quest" not in out


def test_history_uses_saved_order_and_paginates_verified_entries(master):
    saved = quest_log.SavedJournal(
        ((0x401, 20, 3), (0x402, 10, 0), (0x401, 5, 0), (0x401, 40, 4), (0x401, 20, 2)), 0x401,
    )
    first = quest_log.query(master, saved, " HISTORY  Unfinished  Business ")
    assert first["page"] == 1 and first["more"] is True
    assert first["quests"] == [{
        "title": "Unfinished Business", "active": True,
        "entries": ["Second choice.", "Check in at the guild.", "A later outcome."],
    }]
    second = quest_log.query(master, saved, "history Unfinished Business", page=2)
    assert second["page"] == 2 and "more" not in second
    assert second["quests"][0]["entries"] == ["First choice."]
    assert quest_log.query(master, saved, "history Unfinished Business", page=3)["quests"][0]["entries"] == []
    latest = quest_log.query(master, saved, "Unfinished Business", page=2)
    assert latest["quests"][0]["entry"] == "Second choice."
    assert latest["quests"][0]["further_on"] == "A later outcome."


def test_history_requires_an_exact_saved_title_and_does_not_cross_a_pending_update(master):
    saved = quest_log.SavedJournal(((0x401, 20, 3), (0x401, 5, 0)), 0)
    for title in ("history Unfinished", "history More Unfinished Business", "history Plugin quest"):
        result = quest_log.query(master, saved, title)
        assert result["outcome"] == "not_in_saved_log" and not result["quests"]
    updates = quest_log.Updates()
    updates.observe({"hud_since": ["Quest updated: Unfinished Business"]})
    for page in (1, 2):
        pending = quest_log.query(master, saved, "history Unfinished Business", updates=updates, page=page)
        assert pending["outcome"] == "pending_checkpoint" and not pending["quests"]
        assert "warning" in pending
    updates.saved()
    cleared = quest_log.query(master, saved, "history Unfinished Business", updates=updates)
    assert cleared["quests"][0]["entries"] == ["Second choice.", "Check in at the guild."]


def test_a_quest_whose_notice_she_never_saw_has_moved_all_the_same(master):
    """AI-714: the notice of the closed gate came up while the game was saving."""
    old = quest_log.SavedJournal(((0x401, 5, 0),), 0)
    new = quest_log.SavedJournal(((0x401, 20, 3), (0x401, 5, 0)), 0)
    updates = quest_log.Updates()
    updates.saved(old, new, master)
    assert (updates.moves, updates.moved, updates.pending) == (1, "unfinished business", set())
    updates.saved(new, new, master)
    updates.saved(None, new, master)  # nothing to compare with
    updates.saved(quest_log.SavedJournal((), 0), new, master)  # new to her: that is no further step
    assert updates.moves == 1
    updates = quest_log.Updates()
    updates.observe({"hud_since": ["Quest updated: Unfinished Business"]})
    updates.saved(old, new, master)
    assert updates.moves == 1  # seen, and counted once


def test_history_omits_unproved_older_items_on_every_page(master):
    saved = quest_log.SavedJournal(
        ((0x401, 20, 3), (0x401, 5, 0), (0x401, 20, 2), (0x401, 15, 4), (0x401, 40, 500), (0x401, 10, 1)), 0,
    )
    result = quest_log.query(master, saved, "history Unfinished Business")
    assert result["quests"][0]["entries"] == ["Second choice.", "Check in at the guild.", "First choice."]
    assert "more" not in result
    assert quest_log.query(master, saved, "history Unfinished Business", page=2)["quests"][0]["entries"] == []


def test_history_does_not_render_two_quests_with_the_same_exact_title(master):
    saved = quest_log.SavedJournal(((0x401, 20, 3), (0x402, 10, 0)), 0)
    master[0x402] = replace(master[0x402], title=master[0x401].title)
    result = quest_log.query(master, saved, "history Unfinished Business")
    assert result["outcome"] == "ambiguous"
    assert all("entry" not in row and "entries" not in row for row in result["quests"])


def test_literal_history_prefix_in_a_quest_title_still_selects_its_latest_entry(master):
    master[0x402] = replace(master[0x402], title="History Unfinished Business")
    saved = quest_log.SavedJournal(((0x401, 20, 3), (0x402, 10, 0)), 0)
    row, = quest_log.query(master, saved, "History Unfinished Business")["quests"]
    assert row["entry"] == "Another assignment." and "entries" not in row


def test_checkpoint_digest_and_player_record_are_checked(monkeypatch):
    path = DEFAULT_REPO_ROOT / "docs" / "issues" / "G-108" / "sanctum.ess"
    digest = hashlib.sha256(path.read_bytes()).hexdigest()
    saved = quest_log.snapshot(path, expected_sha256=digest)
    assert saved is not None and saved.entries
    assert quest_log.snapshot(path, expected_sha256="0" * 64) is None
    ess = parse_ess(path)
    player = next(rec for rec in ess.change_records if rec.form_id == 0x14)
    # The first byte of a quest's record has the game's own "completed" (AI-435).
    quest = next(r for r in ess.change_records if r.form_type == 59 and r.flags & 0x4)
    over = replace(quest, data=bytes([quest.data[0] | 2]) + quest.data[1:])
    with monkeypatch.context() as m:
        m.setattr(quest_log, "parse_ess", lambda _: replace(
            ess, change_records=[over if r is quest else r for r in ess.change_records]))
        assert not saved.done and quest_log.snapshot(path).done == {quest.form_id}
    assert any(form in ess.form_ids for form, _, _ in saved.entries if form < 0xFF000000)
    for damaged in (
        replace(ess, parse_complete=False),
        replace(ess, plugins=["Other.esm"]),
        replace(ess, change_records=[player, player]),
        replace(ess, change_records=[replace(player, version=0x7C)]),
        replace(ess, change_records=[replace(player, data_size=player.data_size + 1)]),
    ):
        monkeypatch.setattr(quest_log, "parse_ess", lambda _, save=damaged: save)
        assert quest_log.snapshot(path) is None


def test_a_quest_without_a_last_entry_is_over_when_the_game_says_so():
    # "Now to deliver it to Martin" was all the log had. shara_after_047 went to him three times (AI-435).
    master = {1: quest_log.Quest("Dagon Shrine", ((70, "Now to deliver it to Martin."), (100, None)))}
    for done in (frozenset(), frozenset({1})):
        saved = quest_log.SavedJournal(((1, 70, 0),), 1, done=done)
        row, = quest_log.query(master, saved, "Dagon Shrine")["quests"]
        assert row.get("finished", False) is bool(done) and ("is over" in row.get("note", "")) is bool(done)
        assert quest_log.finished(master, saved, "Dagon Shrine") is bool(done)


def test_what_the_game_has_just_shown_replaces_the_saved_entry(monkeypatch):
    # shara_after_009 and 012: "pending_checkpoint", then map, tab, read and close by hand.
    title = "The Path of Dawn"
    master = {1: quest_log.Quest(title, ((10, "Find Baurus."),)),
              2: quest_log.Quest("Another", ((5, "Go."),))}
    saved = quest_log.SavedJournal(((1, 10, 0), (2, 5, 0)), 2)
    updates = quest_log.Updates()
    updates.observe({"hud_since": [f"Quest updated: {title}"]})
    assert quest_log.query(master, saved, title, updates=updates)["outcome"] == "pending_checkpoint"
    updates.shown({title.casefold(): "Follow the man.", "another": "Not news."})
    assert updates.live == {title.casefold(): "Follow the man."}
    out = quest_log.query(master, saved, title, updates=updates)
    assert out["outcome"] == "read" and out["quests"] == [{"title": title, "entry": "Follow the man."}]
    assert "warning" not in out
    assert quest_log.query(master, saved, updates=updates)["just_updated"] == out["quests"]
    updates.observe({"hud_since": []})
    updates.observe({"hud_since": [f"Quest updated: {title}"]})  # the next one retires it
    assert quest_log.query(master, saved, title, updates=updates)["outcome"] == "pending_checkpoint"
    monkeypatch.setattr(quest_log.v3, "quest_popup", lambda obs: obs.get("popup") or {})
    updates.observe({"popup": {"qadd_quest_name": title, "map_item_body": "He is dead."}})
    assert quest_log.query(master, saved, title, updates=updates)["quests"][0]["entry"] == "He is dead."
    updates.saved()
    assert not updates.live and quest_log.query(master, saved, title, updates=updates)["outcome"] == "read"


def test_a_line_that_was_cut_off_on_the_screen_is_completed():
    whole = "I must meet the gang at The Flowing Bowl. " * 10 + "Then I follow them."
    master = {1: quest_log.Quest("The Siren's Deception", ((10, whole), (20, "Done.")))}
    saved, updates = quest_log.SavedJournal(((1, 10, 0),), 1), quest_log.Updates()
    for text, reads in ((whole[:319], whole), ("I must meet", "I must meet"), ("x" * 319, "x" * 319)):
        updates.live = {"the siren's deception": text}
        updates.pending = {"the siren's deception"}
        assert quest_log.query(master, saved, "The Siren's Deception", updates=updates)[
            "quests"][0]["entry"] == reads


def test_the_quest_that_moved_last_stays_in_sight_with_its_whole_entry():
    # onward_try_011: Lelles had paid, the notice had taken the entry out of sight, and she left without
    # the pay that Azzan still owed her.
    title, long = "The Unfortunate Shopkeeper", "Lelles paid me. " + "Azzan owes me too. " * 25 + "Go."
    master = {1: quest_log.Quest(title, ((10, "Guard the shop."), (50, long), (100, "Azzan paid me.")),
                                 frozenset({2})),
              2: quest_log.Quest("Another", ((5, "Go."),))}
    updates = quest_log.Updates()

    def now(*log):
        return quest_log.standing(master, quest_log.SavedJournal(log, 2), updates.newest, updates)

    assert now((1, 10, 0), (2, 5, 0)) == {}
    updates.observe({"hud_since": [f"Quest updated: {title}"]})
    assert now((1, 10, 0), (2, 5, 0)) == {}  # the old entry is stale until the next save
    updates.saved()
    assert now((1, 50, 1), (1, 10, 0), (2, 5, 0)) == {"name": title, "entry": long}
    assert now((1, 100, 2), (1, 50, 1), (2, 5, 0)) == {}  # done: nothing left to do for it
    updates.observe({"hud_since": ["Quest added: Another"]})
    updates.saved()
    assert now((1, 50, 1), (2, 5, 0)) == {"name": "Another", "entry": "Go."}


def test_a_late_entry_of_an_early_part_does_not_hide_how_far_the_quest_is(master):
    # onward_try_037 had "enough clues to make an accusation", asked the Countess whom to question, and read
    # nothing but that from then on.
    entries = ((0x401, 5, 0), (0x401, 40, 4), (0x401, 20, 2))
    saved, updates = quest_log.SavedJournal(entries, 0x401), quest_log.Updates()

    def read(saved=saved):
        return quest_log.query(master, saved, "Unfinished Business", updates=updates)["quests"][0]

    row = read()
    assert (row["entry"], row["further_on"]) == ("Check in at the guild.", "A later outcome.")
    known = quest_log.standing(master, saved, "Unfinished Business", updates)
    assert known["further_on"] == "A later outcome."
    assert "further_on" not in read(quest_log.SavedJournal(entries[1:], 0x401))
    updates.live["unfinished business"] = "Check in at the guild."  # the box on the screen, before a save
    assert read()["further_on"] == "A later outcome."
    updates.live["unfinished business"] = "A later outcome."
    assert "further_on" not in read()


def test_a_late_entry_does_not_set_the_stage_back():
    log = ((18, "Only two were unaccounted for."), (60, "I now have enough clues."),
           (75, "She needs to trust me."))
    s = SimpleNamespace(
        quest_catalog={5: quest_log.Quest("Canvas the Castle", log), 6: quest_log.Quest("Other", log)},
        saved_journal=quest_log.SavedJournal(((5, 18, 0), (5, 60, 1), (6, 18, 0)), 0),
        quest_updates=quest_log.Updates())
    assert quest_log.stages_now(s) == {5: 60, 6: 18}
    s.quest_updates.live["canvas the castle"] = "She needs to"  # the popup is cut off
    s.quest_updates.pending.add("other")  # moved on, and not read yet
    assert quest_log.stages_now(s) == {5: 75}


@pytest.mark.parametrize("form, own", [(0x3571B, 0x3571B), (0x0203571B, 0x0103571B), (0x3571B, 0x3571C)])
def test_the_stages_that_an_entry_asks_for_are_read(form, own):
    def when(stage, value, *, op=0, function=59):
        return _sub(b"CTDA", struct.pack("<B3xfIIII", op << 5, value, function, own, stage, 0))

    record = b"".join([
        _sub(b"FULL", b"Swamp\0"),
        _stage(35, _item("Report.") + when(40, 1.0), _item("Look.") + when(40, 0.0)),
        _stage(40, _item("Kill.") + when(35, 1.0, op=1), _item("Other.") + when(7, 1.0, function=58))])
    asks = quest_log._read_quest(record, form).asks
    yes, no = (frozenset({40}), frozenset()), (frozenset(), frozenset({40}))
    assert asks == ({0: yes, 1: no, 2: (frozenset(), frozenset({35}))} if own & 0xFFFFFF == 0x3571B else {})
    assert quest_log._read_quest(record).asks == {}
