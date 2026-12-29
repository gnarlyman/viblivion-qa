"""The weapon that a blow knocked out of her hand (AI-807): batch1_good_038, turns 408 to 1061."""

from __future__ import annotations

from types import SimpleNamespace

import pytest

from vibqa.play import apparel, chores, disarmed, duel, immunity, loot, preparation

OWN, SWORD, MACE, BOW = "0006B1C2", "0018ABF7", "000229BD", "0018ABF9"
LYING, FOE = "FF002D6C", "FF002D5D"
ARMS = {OWN: apparel.Weapon("Witsplinter", "Blade", False, 15, 1.4, 400, 8, True, 0.6, True),
        SWORD: apparel.Weapon("Steel Longsword", "Blade", False, 12, 1.0, 100, 5, False),
        MACE: apparel.Weapon("Steel War Axe", "Blunt", False, 10, 1.1, 160, 16, False, 0.8),
        BOW: apparel.Weapon("Steel Bow", "Marksman", False, 40, 1.0, 100, 5, False)}


def _at(*pack, held=None, lies=None, foe=None, mode=1, hp=158.0, frame=0, act=-1):
    near = []
    if lies is not None:
        near.append(dict(ref=f"0x{LYING}", base=f"0x{OWN}", ft=33, pos=[lies, 0.0, 0.0], dead=0, hostile=0))
    if foe is not None:
        near.append(dict(ref=f"0x{FOE}", base="0x0003E9CC", ft=35, pos=[foe, 0.0, 0.0], dead=0, hostile=1,
                         hp=75.0, hp_base=75.0, act=duel.ACT_NONE, strat=0, los=1))
    return {"mode": mode, "hp": hp, "pos": [0.0, 0.0, 0.0], "rot": [0.0, 1.5708], "cell_id": "0x000230ED",
            "world_frame": frame, "frames_run": 6, "cflags": 1, "fatigue": 250.0,
            "body": {"weapon_out": 1, "act": act}, "nearby": near, "possessions": {
                "items_complete": True, "max_hp": 319.0,
                "items": [dict(id=f"0x{f}", ft=33, count=1, equipped=f == held) for f in pack]}}


def _her(obs, **more):
    return SimpleNamespace(cur=obs, seq=0, goal={}, new_game=True, nav=None,
                           apparel=apparel.Catalog({}, ARMS),
                           saved_stats={"skills": {"Blade": 64, "Marksman": 90}}, broken_items=set(),
                           peak_hp=319.0, opt=SimpleNamespace(width=640, height=480),
                           name_of=lambda ref, base=None: ARMS[base].name if base in ARMS else None, **more)


def _struck(s, **after):
    before = _at(OWN, SWORD, held=OWN)
    s.cur = _at(SWORD, **after)
    disarmed.observe(s, before, s.cur)
    return s


def test_a_weapon_struck_out_of_her_hand_is_hers_and_whole():
    s = _struck(_her(None), lies=85.0)
    assert disarmed.weapon(s) == OWN and disarmed.lying(s, s.cur)["ref"] == LYING
    disarmed.observe(s, s.cur, _at(OWN, SWORD, held=SWORD))  # picked up
    assert disarmed.weapon(s) is None


@pytest.mark.parametrize("after", [{"mode": 2, "lies": 85.0}, {"hp": 0.0, "lies": 85.0}, {"lies": 900.0}])
def test_put_down_by_her_or_dropped_by_the_dead_is_something_else(after):
    s = _struck(_her(None), **after)
    assert disarmed.weapon(s) is None


def test_it_may_show_a_moment_later_but_what_a_script_took_never_does():
    s = _struck(_her(None))
    disarmed.observe(s, s.cur, _at(SWORD, lies=200.0, frame=30))
    assert disarmed.weapon(s) == OWN
    s = _struck(_her(None))
    disarmed.observe(s, s.cur, _at(SWORD, frame=disarmed.SHOWS + 1))
    disarmed.observe(s, s.cur, _at(SWORD, lies=200.0, frame=disarmed.SHOWS + 2))
    assert disarmed.weapon(s) is None


@pytest.mark.parametrize("pack, foe, fetched", [
    ((SWORD,), None, True), ((SWORD,), 2000.0, True), ((SWORD,), 120.0, False), ((), 120.0, True),
    ((BOW,), 120.0, True)])
def test_it_is_fetched_at_once_or_after_the_fight(pack, foe, fetched):
    """Another weapon is drawn while the clock stands. Bending down with an enemy at her throat takes time."""
    s = _struck(_her(None), lies=85.0)
    s.cur = _at(*pack, lies=85.0, foe=foe)
    offers = preparation.arm_offers(s, s.cur)
    assert bool(offers) is fetched
    if fetched:
        assert offers[0]["action"] == {"type": "loot", "ref": LYING} and "Witsplinter" in offers[0]["summary"]
        assert loot._worth_the_risk(s, LYING)


def test_the_shield_goes_down_before_another_weapon_is_drawn(monkeypatch):
    """"You cannot change weapons while attacking." The shield was up from the time to think."""
    s, did = _her(_at(SWORD, act=6)), []

    def step(turn, kind):
        did.append((kind, list(turn.lines)))
        s.cur = _at(SWORD, act=6 if len(did) < 3 else -1)
        return s.cur

    s.step = step
    monkeypatch.setattr(loot._Search, "show", lambda self, name, tab, worn=False: None)
    monkeypatch.setattr(loot._Search, "close", lambda self: None)
    loot._Search(s).wear(["Steel Longsword"], blunt=True)
    assert [k for k, _ in did] == ["blow_over"] * 3 + ["loot_wear"] and not any(lines for _, lines in did[:3])


@pytest.mark.parametrize("refused, asked", [(0, 1), (2, 3), (99, duel.UNARMED_TRIES)])
def test_a_fight_that_begins_with_an_empty_hand_draws_a_weapon(monkeypatch, refused, asked):
    s, tries, looks = _her(_at(SWORD, foe=80.0)), [], iter(range(1200))

    def another(session, base, broke):
        tries.append(broke)
        if len(tries) <= refused:
            return None, 2, 12
        s.cur = _at(SWORD, held=SWORD, foe=80.0)
        return "Steel Longsword", 2, 12

    def step(turn, kind):
        n = next(looks)
        s.cur = _at(SWORD, held=SWORD if len(tries) > refused else None, foe=80.0)
        s.cur["nearby"][0].update(dead=int(n > (150 if refused else 5)), hp=75.0 - 2 * (n // 5))
        return s.cur

    monkeypatch.setattr(immunity, "another", another)
    s.step = step
    out = duel.duel(s, FOE)
    assert out["outcome"] == "killed" and tries == [None] * asked


def test_only_what_is_still_in_the_pack_broke(monkeypatch):
    monkeypatch.setattr(loot._Search, "wear", lambda self, names, blunt=False: names)
    s = _her(_at(SWORD))
    assert immunity.another(s, "0003E9CC", OWN)[0] == "Steel Longsword" and not s.broken_items
    s = _her(_at(OWN, SWORD))
    assert immunity.another(s, "0003E9CC", OWN)[0] == "Steel Longsword" and s.broken_items == {OWN}


def test_the_other_kind_of_weapon_is_better_than_fists_and_a_bow_is_not(monkeypatch):
    monkeypatch.setattr(loot._Search, "wear", lambda self, names, blunt=False: names)
    monkeypatch.setattr(preparation, "active", lambda goal: True)
    monkeypatch.setattr(chores.leveling, "current", lambda session: {})
    monkeypatch.setattr(chores.leveling, "plan", lambda saved: {})
    monkeypatch.setattr(chores, "practice_fight", lambda session, ref: False)
    assert chores.ready_weapon(_her(_at(MACE, BOW, foe=80.0)), FOE) == "Steel War Axe"
    assert chores.ready_weapon(_her(_at(BOW, foe=80.0)), FOE) is None


def test_with_nothing_left_to_draw_the_fight_ends_with_where_it_lies(monkeypatch):
    s, looks = _her(_at(OWN, held=OWN, foe=80.0)), iter(range(50))

    def step(turn, kind):
        n, before = next(looks), s.cur
        s.cur = _at(*((OWN,) if n < 3 else ()), held=OWN if n < 3 else None, foe=80.0,
                    lies=None if n < 3 else 60.0)
        disarmed.observe(s, before, s.cur)
        return s.cur

    s.step = step
    out = duel.duel(s, FOE)
    assert out["outcome"] == "disarmed" and "lies on the floor" in out["hint"] and not s.broken_items


@pytest.mark.parametrize("pack, draws", [((SWORD,), "Steel Longsword"), ((BOW,), None)])
def test_the_pack_is_not_opened_by_hand_for_what_an_attack_draws(pack, draws):
    from vibqa.play.situation_v1.dynamics import PriorRegistry
    from vibqa.play.situation_v1.tracking import SituationTracker

    s = _struck(_her(None), lies=85.0)
    s.cur = _at(*pack, lies=85.0, foe=120.0)
    view = {"gear_priorities": {"1_weapon": {"wielding": "nothing: you fight bare-handed"}}}
    disarmed.annotate(s, view)
    gear = view["gear_priorities"]["1_weapon"]
    assert gear.get("attack_draws") == draws and "Witsplinter" in gear["lies_on_the_floor"]
    state = SituationTracker(PriorRegistry().lookup).update(
        {**s.cur, "seq": 1}, {**view, "mode": "game", "nearby": [], "pos": [0, 0, 0], "yaw_deg": 0.0})
    assert any(u.key == "weapon_missing" for u in state.unknowns) is (draws is None)
