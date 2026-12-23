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
