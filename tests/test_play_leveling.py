"""AI-364: every level gives +5 in Endurance, Strength and Willpower, whatever order the gains come in."""

import random
from types import SimpleNamespace

import pytest

from vibqa.play import leveling

NAMES = ("Strength", "Intelligence", "Willpower", "Agility", "Speed", "Endurance", "Personality", "Luck")
BASE = dict(Strength=50, Intelligence=40, Willpower=55, Agility=35, Speed=30, Endurance=65, Personality=25,
            Luck=50)
MAJORS = {"Blade", "Heavy Armor", "Security", "Speechcraft", "Illusion", "Conjuration", "Mysticism"}


def _saved(*rows, used=0, waiting=None, base=None, **skills):
    return {"attribute_skill_counts": [{**dict.fromkeys(NAMES, 0), **r} for r in rows or ({},)],
            "attributes": {**BASE, **(base or {})}, "skill_advance_count": used, "level": 1,
            "ready_to_level_up": used >= 10 if waiting is None else waiting,
            "skills": {"Blade": 33, "Heavy Armor": 41, "Restoration": 16, "Blunt": 20, "Block": 31, **skills}}


def test_shara_at_level_one():
    # nat_01_n_t01603: Endurance and Willpower are full, Speed ran over, Strength is at 3 with 6 majors left.
    plan = leveling.plan(_saved({"Strength": 3, "Willpower": 11, "Speed": 16, "Endurance": 12}, used=4))
    assert plan["raise"] == ["Endurance", "Strength", "Willpower"]  # not Speed, however far on it is
    assert plan["need"] == {"Strength": 7} and plan["majors_left"] == 6
    assert plan["minors"] == 2 and plan["safe"] == 5 and plan["weapon"] == "Blunt"
    full = leveling.plan(_saved({"Strength": 10, "Willpower": 11, "Endurance": 12}, used=4))
    assert not full["need"] and full["safe"] == 6 and full["weapon"] == "Blade" and not full["hold"]


def test_with_endurance_and_willpower_full_no_level_waits_for_agility():
    # AI-416: Shara reached 99 Endurance and 90 Willpower at level 8. Nothing trains Agility on purpose. Speed
    # rises on the road (AI-641).
    near = leveling.plan(_saved({"Strength": 1}, used=2, base={"Endurance": 99}))
    assert near["raise"][0] == "Endurance" and "Endurance" not in near["need"]  # the last point costs nothing
    plan = leveling.plan(_saved({"Strength": 1}, used=2, base={"Endurance": 100, "Willpower": 100}))
    assert plan["raise"] == ["Strength", "Intelligence", "Speed"]
    assert plan["need"] == {"Strength": 9, "Intelligence": 10, "Speed": 10}
    done = leveling.plan(_saved({"Strength": 10, "Intelligence": 10, "Speed": 10, "Agility": 6}, used=2,
                                base={"Endurance": 100, "Willpower": 100}))
    assert done["raise"][2] == "Speed" and not done["need"]


def test_the_last_major_gains_wait_for_the_minor_ones():
    two = leveling.plan(_saved({"Strength": 10, "Endurance": 9, "Willpower": 10}, used=8))
    assert two["hold"]  # Codex: one fight can raise Blade and Heavy Armor before the next decision
    plan = leveling.plan(_saved({"Strength": 10, "Endurance": 9, "Willpower": 7}, used=9))
    assert plan["hold"] and plan["minors"] == 4
    # Heavy Armor could fill this one, but the last gain may just as well be Blade.
    assert leveling.plan(_saved({"Strength": 10, "Endurance": 9, "Willpower": 10}, used=9))["hold"]
    assert not leveling.plan(_saved({"Strength": 10, "Endurance": 10, "Willpower": 10}, used=9))["hold"]


@pytest.mark.parametrize("skill,row,used", [
    ("Blade", {"Strength": 1}, 1), ("Block", {"Endurance": 1}, 0), ("Restoration", {"Willpower": 1}, 0)])
def test_a_gain_is_counted_as_the_game_counts_it(skill, row, used):
    after = leveling.add_gain(_saved(), skill, MAJORS)
    assert {k: v for k, v in after["attribute_skill_counts"][0].items() if v} == row
    assert after["skill_advance_count"] == used


def test_the_tenth_major_gain_belongs_to_its_own_level_and_the_next_gain_does_not():
    after = leveling.add_gain(_saved({"Strength": 9}, used=9), "Blade", MAJORS)
    assert after["ready_to_level_up"] and after["attribute_skill_counts"][1]["Strength"] == 10
    later = leveling.add_gain(after, "Block", MAJORS)
    assert later["attribute_skill_counts"][0]["Endurance"] == 1
    assert leveling.plan(later)["bonuses"]["Strength"] == 5  # fixed: read from the finished row


def test_gains_since_the_save_count_at_once():
    s = SimpleNamespace(saved_stats=_saved({"Endurance": 9}, used=4), _unsaved_gains=["Block", "Blade"])
    now = leveling.current(s)
    assert now["attribute_skill_counts"][0]["Endurance"] == 10 and now["skill_advance_count"] == 5
    assert s.saved_stats["attribute_skill_counts"][0]["Endurance"] == 9  # the save itself is left alone


def _sleep(saved):
    plan = leveling.plan(saved)
    base = {**saved["attributes"]}
    for name in plan["raise"]:
        base[name] = min(100, base[name] + plan["bonuses"][name])
    rows = saved["attribute_skill_counts"][:-1]
    return plan, {**saved, "attributes": base, "attribute_skill_counts": rows, "level": saved["level"] + 1,
                  "skill_advance_count": saved["skill_advance_count"] - 10, "ready_to_level_up": False}


@pytest.mark.parametrize("seed", range(300))
def test_a_career_that_follows_the_plan_never_has_a_poor_level(seed):
    """Random play: a fight may raise one or both major skills while the plan calls it safe, running raises
    Speed, and otherwise a minor skill the level needs is trained."""
    rng, saved = random.Random(seed), _saved()
    levels = 0
    for _ in range(4000):
        plan = leveling.plan(saved)
        if plan["state"] == "waiting":
            assert plan["raise"][0] == "Endurance" and not plan["missed"]
            assert all(b == min(5, 100 - saved["attributes"][n]) for n, b in plan["bonuses"].items())
            _, saved = _sleep(saved)
            levels += 1
            if saved["attributes"]["Endurance"] >= 100:
                break
            continue
        if rng.random() < 0.2:
            skill = rng.choice(["Athletics", "Alchemy", "Sneak"])
        elif plan["safe"] > 0 and (not plan["need"] or rng.random() < 0.5):
            skill = rng.choice(["Blade", "Heavy Armor"])
            # With only Strength missing the heavy pieces are off (chores.ready_armor): one gain at most.
            if set(plan["need"]) != {"Strength"} and rng.random() < 0.4:
                saved = leveling.add_gain(saved, rng.choice(["Blade", "Heavy Armor"]), MAJORS)
        else:
            name = rng.choice([n for n in plan["need"]])
            skill = rng.choice(leveling.MINOR[name])
        saved = leveling.add_gain(saved, skill, MAJORS)
    assert levels == 7 and saved["attributes"]["Endurance"] == 100
    assert saved["attributes"]["Strength"] == 85 and saved["attributes"]["Willpower"] == 90


def test_the_forecast_says_when_she_is_strong_enough():
    seen = leveling.forecast(_saved({"Strength": 3, "Willpower": 11, "Endurance": 12}, used=4),
                             {"Restoration": 49, "Blade": 46, "Heavy Armor": 50}, 130)
    assert [r["health"] for r in seen["levels"][:3]] == [147, 164, 182]  # 2 x Endurance + a tenth a level
    assert seen["reached_at_level"]["Restoration"] == 5 and max(
        seen["reached_at_level"][n] for n in ("Blade", "Heavy Armor")) == 3
    assert seen["slowest"] == "Restoration"  # ten gains a level are all that Willpower can use


def test_a_waiting_level_still_plans_the_next_one():
    # Codex: 9 majors into the next row nothing said so, and the tenth would have fixed it at +1/+4/+1.
    full = {"Endurance": 10, "Strength": 10, "Willpower": 10}
    plan = leveling.plan(_saved({"Strength": 9}, full, used=19))
    assert plan["state"] == "waiting" and plan["queued"] == 1 and set(plan["bonuses"].values()) == {5}
    assert plan["open"]["hold"] and plan["open"]["majors_left"] == 1
    assert leveling.plan(_saved({}, {}, full, used=20))["queued"] == 2


def test_three_full_bonuses_beat_a_useful_poor_one():
    # Codex: Strength +2 was ranked above Speed +5.
    row = {"Endurance": 10, "Strength": 3, "Willpower": 10, "Speed": 10}
    assert leveling.plan(_saved({}, row, used=10))["raise"] == ["Endurance", "Willpower", "Speed"]
    assert leveling.plan(_saved({}, {**row, "Strength": 8}, used=10))["raise"] == [
        "Endurance", "Willpower", "Strength"]


def test_the_forecast_starts_from_a_level_that_fell_short():
    seen = leveling.forecast(_saved({}, {"Endurance": 5}, used=10), {"Blade": 46}, 130)
    assert seen["levels"][0]["health"] == 142  # Endurance +3, not +5


def test_forecast_applies_every_earned_level_oldest_first():
    full = {"Endurance": 10, "Strength": 10, "Willpower": 10}
    saved = _saved({}, {"Strength": 9, "Agility": 1}, full, used=20)
    # The first sleep gives +5 Endurance, the second only +1. The open row can still earn +5.
    seen = leveling.forecast(saved, {}, 130, levels=3)
    assert seen["levels"] == [
        {"level": 2, "Endurance": 70, "health": 147},
        {"level": 3, "Endurance": 71, "health": 156},
        {"level": 4, "Endurance": 76, "health": 173},
    ]
    assert leveling.forecast(saved, {}, 130, levels=1)["levels"] == seen["levels"][:1]


@pytest.mark.parametrize("gains,when", [(1, 3), (2, 4)])
def test_forecast_preserves_the_open_row_budget_after_two_sleeps(gains, when):
    # Nine majors and nine Willpower gains already spent in the open row. Both survive sleep.
    saved = _saved({"Strength": 9, "Willpower": 9}, {"Strength": 10}, {"Endurance": 10}, used=29)
    goals = {"Blade": 33 + gains, "Restoration": 16 + gains, "Heavy Armor": 41}
    seen = leveling.forecast(saved, goals, 130)
    assert seen["reached_at_level"] == {"Blade": when, "Restoration": when, "Heavy Armor": 1}


def test_nothing_read_is_unknown():
    assert leveling.plan({}) == {"state": "unknown"} and leveling.forecast({}, {}, None) == {}


def test_an_overdue_level_takes_four_points_instead_of_five():
    # nat_01_za: 19 and 14 gains where ten count, and 90 more blows for the last point of Strength.
    row = {"Strength": 7, "Willpower": 14, "Endurance": 19}
    assert leveling.plan(_saved(row, used=7))["need"] == {"Strength": 1}
    ready = leveling.plan(_saved({**row, "Strength": 8}, used=8))
    assert not ready["need"] and not ready["hold"] and ready["safe"] == 2
    done = leveling.plan(_saved({}, {**row, "Strength": 8}, used=10))
    assert done["bonuses"] == {"Endurance": 5, "Willpower": 5, "Strength": 4}
    fresh = {"Strength": 7, "Willpower": 10, "Endurance": 10}
    assert leveling.plan(_saved(fresh, used=7))["need"] == {"Strength": 3}  # nothing is being lost yet
    assert leveling.plan(_saved({**row, "Endurance": 9, "Willpower": 19}, used=7))["need"]["Endurance"] == 1


def _caster(*spells, row=None, used=8):
    known = {"000000S1": ("Starlight", "Light", "self"),
             "000000S2": ("Summon Skeleton", "Summon Skeleton", "self"),
             "000000S3": ("Soothing Touch", "Calm", "touch")}
    saved = _saved(row or {"Strength": 10, "Willpower": 10, "Endurance": 10}, used=used)
    saved["custom_class"] = {"major_skills": sorted(MAJORS)}
    return SimpleNamespace(saved_stats=saved, _unsaved_gains=[], magic=SimpleNamespace(
        describe=lambda fid: {"name": known[fid][0], "kind": "spell", "effects": [
            {"effect": known[fid][1], "range": known[fid][2]}]}),
        cur={"possessions": {"spells": [{"id": s} for s in spells]}})


def test_an_unused_major_ends_the_level_when_the_bonuses_are_ready():
    assert leveling.finisher(_caster("000000S3", "000000S2", "000000S1")) == ("Starlight", "Illusion")
    assert leveling.finisher(_caster("000000S2")) == ("Summon Skeleton", "Conjuration")
    assert leveling.finisher(_caster("000000S3")) is None  # it needs someone to touch
    assert leveling.finishing(_caster()) and not leveling.finishing(_caster(row={"Strength": 9}))
    s = _caster("000000S1")
    s._unsaved_gains = ["Illusion", "Illusion"]
    assert not leveling.finishing(s) and leveling.plan(leveling.current(s))["state"] == "waiting"


def test_willpower_comes_from_a_shield_spell_once_the_healing_is_good_enough():
    known = {"000000A1": ("Protect", [("Shield", "self")]),
             "000000A2": ("Flare", [("Fire Damage", "target")]),
             "000000A3": ("Buoyancy", [("Water Breathing", "self"), ("Feather", "self")]),
             "000000A4": ("Hero's Guard", [("Shield", "self"), ("Restore Health", "self")])}

    def spell(*spells, restoration=49, majors=MAJORS):
        saved = {**_saved({}), "custom_class": {"major_skills": sorted(majors)},
                 "skills": {"Restoration": restoration, "Alteration": 5}}
        return leveling.will_spell(SimpleNamespace(
            saved_stats=saved, _unsaved_gains=[],
            cur={"possessions": {"spells": [{"id": i} for i in spells]}},
            magic=SimpleNamespace(describe=lambda fid: {"name": known[fid][0], "kind": "spell", "effects": [
                {"effect": e, "range": r} for e, r in known[fid][1]]})))

    assert spell("000000A2", "000000A4", "000000A3", "000000A1") == ("Protect", "Alteration")
    assert spell("000000A3") == ("Buoyancy", "Alteration")
    assert spell("000000A2", "000000A4") is None
    assert spell("000000A1", restoration=48) is None  # Kvatch needs the healing first
    assert spell("000000A1", majors={*MAJORS, "Alteration"}) is None  # it would use up the level


def test_intelligence_is_the_third_attribute_for_a_caster_until_strength_leads():
    row = {"Endurance": 4, "Willpower": 10}
    assert leveling.plan(_saved(row))["raise"] == ["Endurance", "Strength", "Willpower"]
    caster = {**_saved(row), "caster": True}
    plan = leveling.plan(caster)
    assert plan["raise"] == ["Endurance", "Intelligence", "Willpower"]
    assert plan["need"] == {"Endurance": 6, "Intelligence": 10}
    strong = {**_saved({**row, "Strength": 5, "Intelligence": 2}), "caster": True}
    assert "Strength" in leveling.plan(strong)["raise"]
    done = {**_saved({}, {"Endurance": 10, "Willpower": 10, "Intelligence": 10, "Speed": 20}, used=10)}
    assert leveling.plan(done)["raise"] == ["Endurance", "Willpower", "Intelligence"]


@pytest.mark.parametrize("need,left,yes", [
    ({"Intelligence": 5}, 5, True), ({"Intelligence": 5}, 1, False), ({"Intelligence": 1}, 1, True),
    ({"Intelligence": 5, "Endurance": 2}, 2, False), ({"Intelligence": 5, "Endurance": 2}, 3, True),
    ({"Endurance": 2}, 9, False)])
def test_casting_leaves_room_for_the_fights_that_are_still_needed(need, left, yes):
    minors = max(0, sum(need.values()) - left)
    assert leveling.may_cast({"need": need, "majors_left": left, "minors": minors}) is yes


@pytest.mark.parametrize("seed", range(200))
def test_a_caster_never_has_a_poor_level(seed):
    """Fights for Endurance raise one or both major skills. The rest is cast, brewed and healed."""
    rng, saved = random.Random(seed), {**_saved(), "caster": True}
    saved["skills"].update({"Mysticism": 25, "Alchemy": 22})
    levels = 0
    for _ in range(4000):
        plan = leveling.plan(saved)
        if plan["state"] == "waiting":
            assert not plan["missed"]
            assert set(plan["bonuses"].values()) <= {5, 100 - saved["attributes"]["Endurance"]}
            _, saved = _sleep(saved)
            saved["caster"], levels = True, levels + 1
            if levels == 5:
                break
            continue
        need = plan["need"]
        if not need:
            skill = "Mysticism"
        elif "Endurance" in need and plan["safe"] > 0 and rng.random() < 0.6:
            skill = rng.choice(["Blade", "Heavy Armor"])
            if rng.random() < 0.4:
                saved = leveling.add_gain(saved, rng.choice(["Blade", "Heavy Armor"]), MAJORS)
        elif "Willpower" in need and rng.random() < 0.5:
            skill = "Restoration"
        elif "Endurance" in need and rng.random() < 0.5:
            skill = "Block"
        elif "Intelligence" in need:
            skill = "Mysticism" if leveling.may_cast(plan) else "Alchemy"
        elif "Strength" in need:
            skill = "Blunt"
        else:
            continue
        saved = leveling.add_gain(saved, skill, MAJORS)
    assert levels == 5 and saved["attributes"]["Endurance"] == 90


@pytest.mark.parametrize("blade,armor,weapon", [
    (19.8, 1.5, "Blade"), (19.8, 15.0, "Blunt"), (2.0, 1.5, "Blunt")])
def test_a_nearly_full_blade_may_end_the_level(blade, armor, weapon):
    # nat_01_zzzd: one major gain left, one Strength missing. A Blade rank is both, if Heavy Armor is far off.
    saved = _saved({"Strength": 9, "Endurance": 10, "Willpower": 10}, used=9)
    saved["skill_usage"] = {"Blade": blade, "Heavy Armor": armor}
    plan = leveling.plan(saved)
    assert plan["weapon"] == weapon and plan["hold"] is (weapon == "Blunt")


def test_healing_is_good_enough_once_practice_brings_no_more():
    """batch1_knight stood at Restoration 39 of 49 through fifteen sessions, ready but for that (AI-792)."""
    s = SimpleNamespace(_stash={}, saved_stats={"skills": {"Restoration": 39, "Alteration": 5}})
    assert not leveling.heals_enough(s, 39) and leveling.heals_enough(s, 49)
    leveling.slow(s).append("Restoration")
    assert leveling.heals_enough(s, 39) and s._stash == {"slow_practice": ["Restoration"]}
    assert not leveling.heals_enough(s, 24)  # too low for Heal Major Wounds
    assert not leveling.heals_enough(s, None)


def _fighter(saved, majors=("Blade", "Heavy Armor")):
    return SimpleNamespace(saved_stats={**saved, "custom_class": {"major_skills": list(majors)}})


FULL = {"Willpower": 10, "Endurance": 10}


@pytest.mark.parametrize("who, saved, worth, now", [
    ("Veyra: Strength and Blade are at 100", _saved(FULL, base={"Strength": 100}, Blade=100, Blunt=32),
     set(), None),
    ("Urzara: one Blade rank left, and it ends the level",
     _saved({**FULL, "Intelligence": 10}, base={"Strength": 100}, Blade=99, Blunt=52), {"Blade"}, "Blade"),
    ("the major gains are for Intelligence", _saved(FULL, base={"Strength": 100}, Blade=99), {"Blade"}, None),
    ("no major gain to spare",
     _saved({"Willpower": 10}, used=9, base={"Strength": 100}, Blade=99), {"Blade"}, None),
    ("a new one: the major gains cover Strength",
     _saved({**FULL, "Strength": 8}), {"Blade", "Blunt"}, "Blade"),
    ("they do not", _saved({**FULL, "Strength": 3}, used=5), {"Blade", "Blunt"}, "Blunt"),
    ("Blade is done and Strength is not",
     _saved({**FULL, "Strength": 3}, used=5, Blade=100), {"Blunt"}, "Blunt"),
    ("both are done and Strength is not", _saved(FULL, Blade=100, Blunt=100), set(), None),
    ("all bonuses are ready: a major gain ends the level", _saved({**FULL, "Strength": 10}, used=6),
     {"Blade", "Blunt"}, "Blade"),
    ("nothing was read", {}, {"Blade", "Blunt"}, "Blade"),
], ids=lambda v: v if isinstance(v, str) else "")
def test_a_weak_weapon_is_for_what_can_still_be_gained(who, saved, worth, now):
    s = _fighter(saved)
    assert leveling.trainable(s) == worth and leveling.arm_to_train(s) == now


def test_the_rule_holds_for_every_kind_of_fighter():
    short = _saved({**FULL, "Strength": 3}, used=5)
    mace = _fighter(short, ("Blunt", "Heavy Armor"))
    assert leveling.arm_to_train(mace) == "Blade"  # the skill that costs this one no major gain
    both = _fighter(short, ("Blade", "Blunt"))
    assert leveling.trainable(both) == {"Blade"} and leveling.arm_to_train(both) is None  # neither spares any
    mage = _fighter(short, ("Destruction", "Restoration"))
    assert leveling.arm_to_train(mage) == "Blade"  # no blow of hers uses a major gain up
    mage = _fighter(_saved({**FULL, "Strength": 10}), ("Destruction", "Restoration"))
    assert leveling.trainable(mage) and leveling.arm_to_train(mage) is None  # in a later level
