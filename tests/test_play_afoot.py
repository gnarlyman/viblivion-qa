"""AI-388: a quest that moved out here comes before errands in town and the plan of a level."""

from types import SimpleNamespace

import pytest
from test_play_tracker import _session

from vibqa.play import afoot, quest_log, talk
from vibqa.play.nav import ask

HALL, YARD, CHORROL = "0x0002B53B", "0x000A", "0x000B"
CASTLE = "The Battle for Castle Kvatch"


class _World:
    def region(self, cell):
        return {HALL: "Kvatch", YARD: "Kvatch", CHORROL: "Chorrol"}.get(cell, "")


def _shara(monkeypatch, **kw):
    s = _session(monkeypatch, hammers=16, **kw)
    s.world, s.quest_updates = _World(), quest_log.Updates()
    s.saved_journal = s.quest_catalog = None
    s.opt = SimpleNamespace(goal="own_life", career={"losses": []})
    monkeypatch.setattr(talk, "open_quests", lambda session: [
        {"title": CASTLE, "entry": "Follow Savlian into the castle."},
        {"title": "Dagon Shrine", "entry": "."}])
    monkeypatch.setattr(talk, "leads", lambda session: [])
    s.cur = {"cell_id": YARD}
    return s


def _moved(s, line=f"Quest updated: {CASTLE}"):
    s.quest_updates.observe({"hud_since": [line]})
    s.quest_updates.observe({"hud_since": []})
    afoot.note(s, s.cur)


def _states(s, obs):
    from vibqa.play import tracker

    return {r["id"]: r for r in tracker.build(s, obs)}


def test_a_quest_under_way_comes_before_errands_and_the_level(monkeypatch):
    s = _shara(monkeypatch)
    before = _states(s, s.cur)
    assert before["strength"]["state"] == before["alchemy"]["state"] == "open"
    _moved(s)
    hall = {"cell_id": HALL}
    rows = _states(s, hall)
    assert next(iter(rows)) == "quests" and CASTLE in rows["quests"]["goal"]
    assert "Follow Savlian" in rows["quests"]["how"]
    assert rows["strength"]["state"] == rows["alchemy"]["state"] == "later"
    assert rows["strength"]["why"] == afoot.AFTER
    assert rows["condition"]["state"] == "open"  # sixteen hammers in the pack: that is no trip


def test_it_ends_in_a_city_and_begins_again_when_the_quest_moves_on(monkeypatch):
    s = _shara(monkeypatch)
    _moved(s)
    assert afoot.quest(s, s.cur)["title"] == CASTLE
    s.cur = {"cell_id": CHORROL}
    assert afoot.quest(s, s.cur) is None
    afoot.note(s, s.cur)
    s.cur = {"cell_id": YARD}  # back again, for whatever it is this time
    afoot.note(s, s.cur)
    assert afoot.quest(s, s.cur) is None
    _moved(s)
    assert afoot.quest(s, s.cur)["title"] == CASTLE


def test_a_quest_only_heard_of_out_here_is_not_under_way(monkeypatch):
    s = _shara(monkeypatch)
    afoot.note(s, s.cur)
    _moved(s, "Quest added: Dagon Shrine")
    assert afoot.quest(s, s.cur) is None


def test_a_quest_that_goes_on_in_this_cave_comes_before_errands_in_town(monkeypatch):
    """Behind the gate the goals still named a smith and a shop, as no journal had moved yet (AI-1099)."""
    s = _shara(monkeypatch)
    monkeypatch.setattr(afoot, "expedition", lambda session, obs: {
        "quest": "Dagon Shrine", "kind": "dungeon", "root_cell": HALL} if obs["cell_id"] == HALL else None)
    assert _states(s, s.cur)["alchemy"]["state"] == "open"
    rows = _states(s, {"cell_id": HALL})
    assert "Dagon Shrine" in rows["quests"]["goal"] and rows["alchemy"]["why"] == afoot.AFTER
    _moved(s)  # what the journal says goes before what lies around here
    assert afoot.quest(s, {"cell_id": HALL})["title"] == CASTLE
    monkeypatch.setattr(afoot.quest_spots, "silent", lambda session, title: "nothing came of it")
    assert afoot.quest(s, {"cell_id": HALL}) is None  # a quest at a standstill holds nobody (AI-1114)


def test_after_a_death_here_getting_stronger_is_the_better_idea(monkeypatch):
    s = _shara(monkeypatch)
    s.saved_stats["level"] = 6
    _moved(s)
    s.opt.career["losses"] = [{"cell": HALL, "level": 6, "reason": "dead"}]
    assert afoot.quest(s, s.cur) is None
    s.saved_stats["level"] = 7
    assert afoot.quest(s, s.cur)


@pytest.mark.parametrize("change", ["broken", "stalled"])
def test_errands_open_again_when_she_cannot_go_on(monkeypatch, change):
    from vibqa.play import tracker

    s = _shara(monkeypatch)
    _moved(s)
    if change == "stalled":
        tracker.memory(s).update(count=5, rest={"quests": 60})
    else:
        monkeypatch.setattr(tracker, "_missed", lambda session, items: ["Steel Shield"])
        s.broken_items = {"0001C6D2"}
        s.name_of = lambda ref, base: "Steel Shield"
        s.cur["possessions"] = {"items": [{"id": "0001C6D2"}]}
        from vibqa.play import readiness
        readiness.report(s, s.cur)["needs"]["hammers"]["have"] = 0
    assert _states(s, s.cur)["alchemy"]["state"] == "open"


@pytest.mark.parametrize("change", [None, "stalled", "died"])
def test_with_no_way_back_to_the_gate_the_stone_comes_before_any_errand(monkeypatch, change):
    """The goals sent Urzara to a smith in Anvil, from where no way led there (AI-864)."""
    from vibqa.play import tracker

    s = _shara(monkeypatch)
    monkeypatch.setattr(ask, "cut_off_from_home", lambda session, obs: True)
    if change == "stalled":
        tracker.memory(s).update(count=5, rest={"quests": 60})
    elif change == "died":
        s.saved_stats["level"] = 6
        s.opt.career["losses"] = [{"cell": YARD, "level": 6, "reason": "dead"}]
    rows = _states(s, s.cur)
    assert next(iter(rows)) == "quests" and "Sigil Stone" in rows["quests"]["goal"]
    assert rows["quests"]["state"] == "open" and rows["alchemy"]["state"] == "later"
