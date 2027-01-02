"""Once-a-day powers in a fight (AI-480)."""

from types import SimpleNamespace

import pytest

from vibqa.play import duel, powers

BERSERK = "00047AD3"
SPELLS = {
    BERSERK: {"kind": "power", "name": "Berserk", "effects": [
        {"effect": "Fortify Health", "range": "self", "magnitude": 20, "duration": 60},
        {"effect": "Drain Attribute", "attribute": "Agility", "range": "self", "magnitude": 100,
         "duration": 60},
        {"effect": "Fortify Attribute", "attribute": "Strength", "range": "self", "magnitude": 50,
         "duration": 60}]},
    "00014D23": {"kind": "power", "name": "Voice of the Emperor", "effects": [
        {"effect": "Charm", "range": "target", "magnitude": 50, "duration": 30}]},
    "000A97A7": {"kind": "spell", "name": "Protect", "effects": [
        {"effect": "Shield", "range": "self", "magnitude": 5, "duration": 30}]},
    "00022A40": {"kind": "ability", "name": "Lady's Blessing", "effects": [
        {"effect": "Fortify Attribute", "attribute": "Endurance", "range": "self", "magnitude": 10,
         "duration": 0}]},
}
MAGIC = SimpleNamespace(describe=lambda sid: SPELLS.get(sid, {}))


def _obs(*ids, effects=(), **more):
    return {"possessions": {"spells": [{"id": i} for i in ids], "effects": list(effects), **more}}


def _session():
    return SimpleNamespace(magic=MAGIC, _stash={"hours": 100.0}, saved_stats={})


def test_only_a_power_that_strengthens_her_is_for_a_fight():
    s = _session()
    assert powers.for_a_fight(s, _obs(*SPELLS)) == {"id": BERSERK, "name": "Berserk"}
    assert powers.for_a_fight(s, _obs("00014D23", "000A97A7", "00022A40")) is None
    assert powers.for_a_fight(SimpleNamespace(), _obs(BERSERK)) is None


def test_it_is_ready_again_after_a_day():
    s = _session()
    powers.used(s, BERSERK)
    s._stash["hours"] += 23
    assert powers.for_a_fight(s, _obs(BERSERK)) is None
    s._stash["hours"] += 1
    s.saved_stats = {"recharging_powers": [BERSERK]}  # an older save: the count knows better
    assert powers.for_a_fight(s, _obs(BERSERK))
    fresh = _session()
    fresh.saved_stats = {"recharging_powers": [BERSERK]}
    assert powers.for_a_fight(fresh, _obs(BERSERK)) is None


@pytest.mark.parametrize("foes, margin, yes", [
    ([(220.0, 512.0)], None, True), ([(120.0, 300.0), (120.0, 900.0)], None, True),
    ([(44.0, 200.0)], None, False), ([(220.0, 2000.0)], None, False), ([(None, 100.0)], -5.0, False),
    ([(80.0, 200.0)], -20.0, True), ([(80.0, 200.0)], 60.0, False)])
def test_it_is_for_a_strong_enemy_or_a_fight_going_badly(foes, margin, yes):
    assert powers.worth_it(foes, margin) is yes


def test_the_strength_of_a_minute_is_no_room_for_loot():
    s = _session()
    on = [{"code": "FOAT", "active": True, "magnitude": 50, "remaining_s": 41.0, "spell_id": BERSERK}]
    lady = [{"code": "FOAT", "active": True, "magnitude": 10, "remaining_s": None, "spell_id": "00022A40"}]
    for effects, cap in ((on, 280.0), (on + on, 280.0), (lady, 530.0), ((), 530.0)):
        obs = _obs(effects=effects, carry_capacity=530.0)
        powers.steady(s, obs)
        assert obs["possessions"]["carry_capacity"] == cap
    powers.steady(s, {})


@pytest.mark.parametrize("effect, full", [
    ({"source_id": "000CA117"}, 489.0),  # the cuirass she wears
    ({"source_id": "000CA117", "active": False}, 509.0),
    ({"source_id": "000CA117", "remaining_s": 12.0}, 509.0),  # an enemy's blade, and soon over
    ({}, 509.0)])  # Felldew Withdrawal: max_hp is lower by itself
def test_full_health_is_what_she_can_get_to_in_what_she_wears(effect, full):
    drain = {"code": "DRHE", "active": True, "magnitude": -20, "remaining_s": None, **effect}
    obs = _obs(effects=[drain], max_hp=509.0)
    powers.steady(SimpleNamespace(), obs)
    assert obs["possessions"]["max_hp"] == full


@pytest.mark.parametrize("health, cast", [(220, True), (44, False)])
def test_the_duel_uses_it_before_the_enemy_is_on_her(monkeypatch, tmp_path, health, cast):
    foe = dict(ref="0002AABD", base="0002AABC", ft=36, dead=0, hostile=1, act=duel.ACT_NONE,
               hp_base=health, hp=health, los=1)
    active = {"code": "FOHE", "active": True, "remaining_s": 59.0, "spell_id": BERSERK}
    kinds = []

    def obs(n):
        possessions = {"spells": [{"id": BERSERK}], "max_hp": 255,
                       "effects": [active] if "duel_power_up" in kinds else []}
        return dict(mode=1, pos=[0, 0, 0], rot=[0, 0], hp=255, mp=118, fatigue=279, frames_run=4,
                    body=dict(weapon_out=1, act=duel.ACT_NONE), possessions=possessions,
                    nearby=[dict(foe, pos=[0, 700 - 20 * n, 0])])

    s = SimpleNamespace(cur=obs(0), seq=0, dir=tmp_path, magic=MAGIC, _stash={"hours": 5.0}, saved_stats={})
    monkeypatch.setattr(duel, "_select_spell", lambda *a, power=False: power)

    def step(turn, kind):
        s.seq += 1
        kinds.append(kind)
        s.cur = obs(s.seq) if s.seq < 12 else dict(mode=2)
        return s.cur

    s.step = step
    out = duel.duel(s, foe["ref"])
    assert kinds.count("duel_power_up") == int(cast)
    assert out.get("power_used") == (["Berserk"] if cast else None)
    assert s._stash.get("powers") == ({BERSERK: 5.0} if cast else None)
