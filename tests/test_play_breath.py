"""AI-493: what lets her breathe is used before a walk ends for want of air."""

from types import SimpleNamespace

import pytest

from vibqa.play import breath, combat_magic, danger, skills

SEA = {"name": "Weak Potion of the Sea", "kind": "potion", "effects": [
    {"effect": "Water Breathing", "range": "self", "hostile": False, "detrimental": False, "magnitude": 0}]}
BUOYANCY = {"name": "Buoyancy", "kind": "spell", "effects": [
    *SEA["effects"], {"effect": "Feather", "range": "self", "hostile": False, "detrimental": True}]}
POISON = {"name": "Odd Brew", "kind": "potion", "effects": [
    *SEA["effects"], {"effect": "Damage Health", "range": "self", "hostile": True, "detrimental": True}]}
WORKING = {"code": "WABR", "active": 1, "state": "timed", "remaining_s": 30}
KNOWN = {"00000001": SEA, "00000002": BUOYANCY, "00000003": POISON}


def _diver(monkeypatch, *, air=9.0, items=(), spells=(), works=True):
    magic = SimpleNamespace(describe=lambda i: KNOWN.get(i, {}))
    s = SimpleNamespace(new_game=True, seq=0, log=[], magic=magic)
    s.cur = {"mode": 1, "hp": 200, "pos": [0, 0, 0], "cell_id": "000704CF",
             "body": {"underwater": 1, "breath": air, "breath_max": 33.7},
             "possessions": {"items": [{"id": i, "ft": 40, "count": 1} for i in items],
                             "spells": [{"id": i} for i in spells]}}

    def helped(what):
        s.log.append(what)
        if works:
            s.cur["possessions"]["effects"] = [WORKING]

    def drink(session, effect, *, fits, stock):
        assert effect == "Water Breathing" and stock() == 1
        assert fits({"category": "Potions", "label": "Weak Potion of the Sea"})
        assert not fits({"category": "Potions", "label": "Odd Brew"})
        helped("drink")

    monkeypatch.setattr(combat_magic, "drink", drink)
    monkeypatch.setattr(combat_magic, "select", lambda session, name: (True, 3, 40))
    s.step = lambda tf, kind: helped("cast") if kind == "breath_cast" else None
    return s


@pytest.mark.parametrize("items,spells,used", [
    (["00000001"], ["00000002"], ["drink"]), (["00000003"], ["00000002"], ["cast"]), ([], [], [])])
def test_a_potion_goes_before_a_spell_and_a_poison_is_left_alone(monkeypatch, items, spells, used):
    s = _diver(monkeypatch, items=items, spells=spells)
    assert breath.ends(s, s.cur) is (not used) and s.log == used
    assert breath.ends(s, s.cur) is (not used) and s.log == used  # it works: nothing more is used


def test_with_air_enough_nothing_is_used(monkeypatch):
    s = _diver(monkeypatch, air=20.0, items=["00000001"])
    assert not breath.ends(s, s.cur) and not s.log


@pytest.mark.parametrize("left,ends", [(135.0, False), (870.0, True), (None, True)])
def test_a_walk_that_is_nearly_there_goes_on(monkeypatch, left, ends):
    # onward_try_054 had 9.8 seconds of air left, and 870 to go.
    s = _diver(monkeypatch, air=9.8)
    assert breath.ends(s, s.cur, left=left) is ends


def test_a_spell_that_fails_is_tried_twice(monkeypatch):
    s = _diver(monkeypatch, spells=["00000002"], works=False)
    assert breath.ends(s, s.cur) and s.log == ["cast", "cast"]


@pytest.mark.parametrize("air,hazard", [(0.0, None), (5.0, "hp_drop")])
def test_drowning_ends_no_walk(air, hazard):
    before = {"mode": 1, "hp": 200, "cell_id": "000704CF", "pos": [0, 0, 0], "body": {}}
    after = {**before, "hp": 180, "body": {"underwater": 1, "breath": air, "breath_max": 33.7}}
    assert danger.travel_hazard(before, after) == hazard


def test_she_rises_as_long_as_it_takes():
    assert skills.SURFACE_MAX_FRAMES >= 1300 / breath.PACE * 60
