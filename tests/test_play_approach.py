"""An enemy the fight knows no way to is walked to by the walker (approach.py)."""

from types import SimpleNamespace as NS

import pytest

from vibqa.play import approach, care, duel, skills

TROLL = "0004D079"


class Grid:
    def __init__(self, joined):
        self.joined = joined

    def anchored_route(self, start, goal, off_factor=None):
        return [start, goal] if self.joined else []


def scene(monkeypatch, *, joined=False, far=2400.0, **foe):
    row = {"ref": f"0x{TROLL}", "ft": 36, "hostile": 1, "dead": 0, "pos": [far, 0.0, 0.0], **foe}
    session = NS(cur={"pos": [0.0, 0.0, 0.0], "mode": 1, "nearby": [row]}, seq=1)
    monkeypatch.setattr(skills, "nav_for", lambda *_: Grid(joined))
    monkeypatch.setattr(skills, "swims", lambda *_: False)
    return session, row


def test_a_foe_beyond_the_paths_and_out_of_sight_is_lost(monkeypatch):
    session, row = scene(monkeypatch)
    assert approach.lost(session, row)


@pytest.mark.parametrize("change", [{"joined": True}, {"far": 500.0}, {"los": 1}, {"dead": 1}])
def test_one_the_fight_finds_itself_is_not(monkeypatch, change):
    session, row = scene(monkeypatch, **change)
    assert not approach.lost(session, row)
    monkeypatch.setattr(skills, "go_to", lambda *_: pytest.fail("no walk is needed"))
    assert approach.to(session, TROLL) is None


def test_she_goes_on_when_the_very_foe_ends_the_walk_from_below_a_drop(monkeypatch):
    session, row = scene(monkeypatch)
    past = []

    def go_to(s, ref):
        past.append(s._past_enemies)
        if len(past) == 1:
            s.cur["pos"] = [1600.0, 0.0, 300.0]
            return {"outcome": "hostile_near", "hostile": TROLL, "steps": 3, "frames": 30}
        s.cur["pos"] = [2300.0, 0.0, 0.0]
        return {"outcome": "arrived", "steps": 2, "frames": 20}

    monkeypatch.setattr(skills, "go_to", go_to)
    assert approach.to(session, TROLL) == {"outcome": "arrived", "steps": 5, "frames": 50}
    assert past == [False, True]


def test_another_enemy_beside_it_is_not_run_past(monkeypatch):
    session, row = scene(monkeypatch)
    session.cur["nearby"].append({**row, "ref": "0x0004D07A", "pos": [300.0, 0.0, 0.0]})
    walks = []
    monkeypatch.setattr(skills, "go_to", lambda *_: walks.append(1) or {
        "outcome": "hostile_near", "hostile": TROLL, "steps": 1, "frames": 1})
    assert approach.to(session, TROLL)["outcome"] == "hostile_near"
    assert len(walks) == 1


@pytest.mark.parametrize("there", [True, False])
def test_the_fight_begins_only_where_there_is_a_way(monkeypatch, there):
    session, row = scene(monkeypatch)

    def go_to(*_):
        if there:
            session.cur["pos"] = [2300.0, 0.0, 0.0]
        return {"outcome": "arrived" if there else "stuck", "steps": 4, "frames": 40}

    monkeypatch.setattr(skills, "go_to", go_to)
    monkeypatch.setattr(duel, "pull", lambda *_: None)
    monkeypatch.setattr(duel, "duel", lambda *_: {"outcome": "killed", "steps": 1, "frames": 10})
    monkeypatch.setattr(care, "_after_kill", lambda *_: None)
    monkeypatch.setattr(care, "_check_equipment", lambda *_: None)
    got = care._strike(session, TROLL, "duel")
    assert (got["outcome"], got["steps"], got["frames"]) == (("killed", 5, 50) if there else ("stuck", 4, 40))
    assert got["approach"] == ("arrived" if there else "stuck")
