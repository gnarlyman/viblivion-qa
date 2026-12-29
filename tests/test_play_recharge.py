"""A filled soul gem for an enchanted weapon that runs out (AI-898)."""

from __future__ import annotations

from dataclasses import replace
from types import SimpleNamespace

import pytest

from vibqa.play import apparel, chores, field_repair, recharge

DAGGER, PLAIN, GRAND, COMMON, HOLLOW = (f"0000000{n}" for n in range(1, 6))
ARMS = {DAGGER: apparel.Weapon("Dagger of Frost", "Blade", False, 15, 1.4, 400, 8, True, 0.6, True, 3150),
        PLAIN: apparel.Weapon("Iron Dagger", "Blade", False, 5, 1.4, 70, 3, False, 0.6)}
NAMES = {DAGGER: "Dagger of Frost", PLAIN: "Iron Dagger", GRAND: "Grand Soul Gem", COMMON: "Common Soul Gem",
         HOLLOW: "Grand Soul Gem"}


def _her(left, gems=(GRAND, COMMON), hand=DAGGER, **more):
    items = [dict(id=f, ft=33, count=1, equipped=f == hand) for f in (DAGGER, PLAIN)]
    items += [dict(id=f, ft=38, count=1, equipped=False) for f in (HOLLOW, *gems)]
    return SimpleNamespace(
        cur={"mode": 1, "possessions": {"items_complete": True, "items": items}}, new_game=True,
        soul_gems={GRAND: 1600, COMMON: 800}, saved_charge={} if left is None else {DAGGER: left},
        apparel=apparel.Catalog({}, dict(ARMS)), broken_items=set(), saved_stats={"skills": {"Blade": 90}},
        name_of=lambda ref, base: NAMES.get(base), **more)


@pytest.mark.parametrize("left, gems, names", [
    (540.0, (GRAND, COMMON), ["Grand Soul Gem", "Common Soul Gem"]),  # both fit, the great one first
    (2000.0, (GRAND, COMMON), ["Common Soul Gem"]),  # of the great soul a third would be lost
    (2000.0, (GRAND,), None),
    (700.0, (GRAND,), ["Grand Soul Gem"]),
    (None, (GRAND, COMMON), None),  # full, for the save says nothing
    (0.0, (), None),  # the empty gem in the pack helps nobody
])
def test_a_soul_is_used_when_it_fits(left, gems, names):
    now = recharge.need(_her(left, gems))
    assert (now and now.gems) == names


def test_a_weapon_that_is_nearly_empty_takes_any_soul():
    s = _her(100.0)
    s.apparel.weapons[DAGGER] = replace(ARMS[DAGGER], charge=500)
    assert recharge.need(s).gems == ["Common Soul Gem"]


def test_it_is_for_the_weapon_she_fights_with_whatever_is_in_hand():
    assert recharge.need(_her(0.0, hand=PLAIN)).weapon == DAGGER


def test_the_game_says_when_it_is_empty():
    s = _her(None)
    recharge.observe(s, {**s.cur, "hud_since": ["The enchanted item does not have enough charge."]})
    assert s.saved_charge == {DAGGER: 0.0}
    recharge.observe(s, {**s.cur, "hud_since": ["Quicksaving..."]})
    assert recharge.need(s)


@pytest.fixture
def calm(monkeypatch):
    monkeypatch.setattr(recharge.foes, "hint", lambda session: None)


def test_only_in_peace_and_no_more_after_two_failures(monkeypatch, calm):
    s = _her(0.0)
    assert recharge.ready(s)
    s.cur["mode"] = 2
    assert not recharge.ready(s)
    s.cur["mode"] = 1
    monkeypatch.setattr(recharge, "work", lambda run: ([], "gem_not_opened"))
    assert recharge.tend(s)["failed"] and recharge.ready(s)
    assert recharge.tend(s) and recharge.tend(s) is None
    s = _her(0.0)
    monkeypatch.setattr(recharge.foes, "hint", lambda session: "someone is after you")
    assert recharge.tend(s) is None


def test_soul_after_soul_until_none_fits(monkeypatch, calm):
    s = _her(540.0)
    monkeypatch.setattr(recharge._Work, "open_pack", lambda self: True)
    monkeypatch.setattr(recharge._Work, "leave", lambda self: True)
    monkeypatch.setattr(recharge._Work, "another", lambda self, name, tried, kind: True)
    monkeypatch.setattr(recharge._Work, "scroll_to", lambda self, kind, name: {"i": 1})
    monkeypatch.setattr(recharge._Work, "row", lambda self, kind, *names: None)
    monkeypatch.setattr(recharge._Work, "wait_for", lambda self, kind: kind)
    used = []

    def pick(self, i):
        items = s.cur["possessions"]["items"]
        gem = next(x for x in items if x["id"] == (GRAND, COMMON)[len(used)])
        used.append(gem["id"])
        items.remove(gem)
        return "clicked"

    monkeypatch.setattr(recharge._Work, "pick", pick)
    assert recharge.tend(s)["recharged"] == ["Dagger of Frost"] * 2 and used == [GRAND, COMMON]
    assert s.saved_charge == {DAGGER: 2940.0}


def test_behind_an_empty_gem_the_filled_one_is_found(monkeypatch):
    """Both are called Grand Soul Gem. The empty one brings a notice, and the pack stays open."""
    run, opened, notices = recharge._Work(_her(0.0)), [], [{"kind": "message"}]

    def another(name, tried, kind):
        tried.add(len(tried))
        opened.append(name)
        return len(opened) == 2

    monkeypatch.setattr(run, "another", another)
    monkeypatch.setattr(run, "past", lambda menu: bool(notices and notices.pop()))
    monkeypatch.setattr(recharge.sigil.loot, "_menu", lambda session: {"kind": "inventory"})
    assert run.gem("Grand Soul Gem") and len(opened) == 2 and not notices


def test_it_comes_before_going_on_and_with_a_repair(monkeypatch, calm):
    s = _her(0.0)
    monkeypatch.setattr(recharge.foes, "blockers", lambda session, obs: [])
    assert "magic of her weapon" in field_repair.due(s)
    monkeypatch.setattr(recharge, "tend", lambda session: {"steps": 9, "frames": 30, "recharged": ["Dagger"]})
    monkeypatch.setattr(chores, "blade_to_mend", lambda session: None)
    monkeypatch.setattr(chores, "better_carried", lambda session: [])
    monkeypatch.setattr(chores, "_mend_round", lambda session, limit: {
        "outcome": "no_eligible_gear", "steps": 4, "frames": 100, "repairs": []})
    out = chores.repair(s)
    assert out["outcome"] == "complete" and out["recharged"] == ["Dagger"] and out["steps"] == 13
    assert "hint" not in out
