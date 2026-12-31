"""AI-364: what "ready for Kvatch" means, read from the game and never from the model."""

from types import SimpleNamespace

import pytest

from vibqa.play import apparel, readiness

ARMOR = {
    "00000001": apparel.Piece("Steel Cuirass", 1 << 2, 11.25, 35, False, True),
    "00000002": apparel.Piece("Steel Greaves", 1 << 3, 6.75, 21, False, True),
    "00000003": apparel.Piece("Steel Boots", 1 << 5, 4.5, 10.5, False, True),
    "00000004": apparel.Piece("Steel Gauntlets", 1 << 4, 4.5, 7, False, True),
    "00000005": apparel.Piece("Steel Helmet", 1 << 1, 4.5, 7, False, True),
    "00000006": apparel.Piece("Steel Shield", 1 << 13, 13.5, 14, False, True),
    "00000007": apparel.Piece("Fur Cuirass", 1 << 2, 12.0, 9, False, False),
}
WEAPONS = {
    "00000008": apparel.Weapon("Steel Longsword", "Blade", False, 12, 1.0, 200, 24, False),
    "00000009": apparel.Weapon("Steel Claymore", "Blade", True, 18, 0.8, 300, 32, False),
}


def _fx(effect, code, magnitude, duration=0):
    return dict(effect=effect, code=code, range="self", magnitude=magnitude, duration=duration,
                hostile=False, detrimental=False)


FORMS = {
    "FF000001": dict(name="Brew", kind="potion", effects=[_fx("Restore Health", "REHE", 3, 10)]),
    "00000021": dict(name="Bought", kind="potion", effects=[_fx("Restore Health", "REHE", 50)]),
    "000A9822": dict(name="Heal Major Wounds", kind="spell", effects=[_fx("Restore Health", "REHE", 25)]),
    "00000136": dict(name="Heal Minor Wounds", kind="spell", effects=[_fx("Restore Health", "REHE", 8)]),
    "000A97A7": dict(name="Protect", kind="spell", effects=[_fx("Shield", "SHLD", 5, 30)]),
}


def _ready(**change):
    """A character that meets every requirement, then `change`: items, spells, skills, wear, weight, hp."""
    worn = change.get("worn", ["00000001", "00000002", "00000003", "00000004", "00000005", "00000006",
                               "00000008"])
    items = [dict(id=f, ft=20, count=1, equipped=True) for f in worn]
    items += [dict(id=f, ft=40, count=n) for f, n in change.get("potions", {"FF000001": 20}).items()]
    items.append(dict(id="0000000C", ft=27, count=change.get("hammers", 10)))
    session = SimpleNamespace(
        apparel=apparel.Catalog(ARMOR, WEAPONS), magic=SimpleNamespace(describe=lambda f: FORMS.get(f, {})),
        saved_stats={"skills": change.get("skills", {"Restoration": 49, "Blade": 46, "Heavy Armor": 50,
                                                     "Alteration": 5})},
        saved_wear=change.get("wear", dict.fromkeys(worn, 95.0)), saved_whole=change.get("whole", set()),
        training=SimpleNamespace(durability={f: ("ARMO", "x", 100, False) for f in (*ARMOR, *WEAPONS)},
                                 schools={"REHE": "Restoration", "SHLD": "Alteration"},
                                 spell_min_skill={"000A9822": 25}),
        opt=SimpleNamespace(goal=change.get("goal", "prepare_kvatch")),
    )
    obs = {"possessions": dict(
        items=items, items_complete=change.get("complete", True), spells_complete=True,
        spells=[dict(id=f) for f in change.get("spells", ["000A9822", "000A97A7"])],
        max_hp=change.get("hp", 176.0), carry_weight=change.get("weight", 150.0), carry_capacity=275.0)}
    return readiness.report(session, obs)


def test_the_full_kit_is_ready():
    rep = _ready()
    assert rep["ready"] and rep["score"] == 100 and readiness.gaps(rep) == []


@pytest.mark.parametrize("change,missing", [
    (dict(hp=175.0), "health"),
    (dict(skills={"Restoration": 48, "Blade": 60, "Heavy Armor": 60}), "skills"),
    (dict(worn=["00000001", "00000002", "00000003", "00000004", "00000005", "00000008"]),
     "gear"),  # no shield
    (dict(worn=["00000007", "00000002", "00000003", "00000004", "00000005", "00000006", "00000008"]),
     "gear"),  # light armor for a heavy armor build
    (dict(worn=["00000001", "00000002", "00000003", "00000004", "00000005", "00000006", "00000009"]),
     "gear"),  # two hands on the sword leave none for the shield
    (dict(wear={"00000001": 60.0}), "condition"),
    (dict(potions={"FF000001": 19}), "potions"),
    (dict(potions={"00000021": 40}), "potions"),  # bought ones do not count
    (dict(hammers=9), "hammers"),
    (dict(weight=200.0), "weight"),
    (dict(spells=["00000136", "000A97A7"]), "heal_spell"),
    (dict(skills={"Restoration": 20, "Blade": 60, "Heavy Armor": 60}), "heal_spell"),  # known, not castable
    (dict(spells=["000A9822"]), "shield_spell"),
])
def test_each_gap_blocks_the_gate(change, missing):
    rep = _ready(**change)
    assert not rep["ready"] and rep["score"] < 100
    assert missing in readiness.gaps(rep)


@pytest.mark.parametrize("hammers, ready", [(9, True), (3, True), (2, False)])
def test_in_her_own_life_a_few_hammers_do(hammers, ready):
    # onward_try_036 left the story for a painting, for want of the tenth (AI-431).
    rep = _ready(goal="own_life", hammers=hammers, weight=200.0)
    assert rep["ready"] is ready and "hammers" in readiness.gaps(rep)  # still worth buying


def test_worn_gear_without_a_health_entry_is_whole():
    # nat_01_zzt repaired everything, and the next save had no entry: "?/85", and repair was tried again.
    assert _ready(wear={}, whole={"00000001"})["needs"]["condition"]["have"] == 100
    assert _ready(wear={"00000002": 70.0}, whole={"00000001"})["needs"]["condition"]["have"] == 70
    assert _ready(wear={})["needs"]["condition"]["have"] is None  # nothing read


def test_twenty_weak_potions_are_not_enough():
    weak = dict(FORMS["FF000001"], effects=[_fx("Restore Health", "REHE", 1, 5)])
    try:
        FORMS["FF000002"] = weak
        rep = _ready(potions={"FF000002": 30})
    finally:
        del FORMS["FF000002"]
    assert rep["needs"]["potions"]["have"] == {"count": 30, "health": 150}
    assert not rep["needs"]["potions"]["met"]


def test_an_unread_inventory_is_unknown_not_empty():
    rep = _ready(complete=False)
    for need in ("gear", "potions", "hammers"):
        assert rep["needs"][need]["have"] is None and not rep["needs"][need]["met"]
    assert not rep["ready"]


def _saved(*rows, used=5, **attributes):
    base = dict(Strength=45, Intelligence=40, Willpower=55, Agility=35, Speed=30, Endurance=65,
                Personality=25, Luck=50)
    return dict(ready_to_level_up=used >= 10, skill_advance_count=used, attributes={**base, **attributes},
                attribute_skill_counts=[{**dict.fromkeys(base, 0), **r} for r in rows])


def test_a_waiting_level_is_read_from_the_oldest_row_and_never_put_off():
    # Codex: PlayerCharacter.cpp:6064 starts a new row at the tenth major gain; the screen reads the oldest.
    earned = {"Endurance": 10, "Strength": 9, "Willpower": 6}
    plan = readiness.level_plan(_saved({"Willpower": 9}, earned, used=10))
    assert plan["state"] == "waiting"
    assert plan["bonuses"] == {"Endurance": 5, "Strength": 4, "Willpower": 3}
    assert plan["missed"] == {"Strength": 1, "Willpower": 4}  # what came later does not count


def test_nothing_read_is_unknown():
    assert readiness.level_plan({}) == {"state": "unknown"}


def test_own_life_counts_looted_healing_potions_and_marks_plenty():
    # AI-1087: prepare_kvatch insists on home-brewed 0xFF potions, whereas own_life counts looted bottles too.
    assert not _ready(goal="prepare_kvatch", potions={"00000021": 20})["ready"]
    rep = _ready(goal="own_life", potions={"00000021": 20})
    assert rep["ready"] and rep["needs"]["potions"]["met"]
    half = _ready(goal="own_life", potions={"00000021": 10})
    assert half["ready"]  # 10 bottles restoring 500 health meet LIFE_POTIONS / LIFE_POTION_HEALTH
    worn = ["00000001", "00000002", "00000003", "00000004", "00000005", "00000006", "00000008"]
    obs = {"possessions": dict(
        items=[dict(id=f, ft=20, count=1, equipped=True) for f in worn]
        + [dict(id="FF000001", ft=40, count=163), dict(id="0000000C", ft=27, count=25)],
        items_complete=True, spells_complete=True,
        spells=[dict(id="000A9822"), dict(id="000A97A7")],
        max_hp=435.0, carry_weight=210.0, carry_capacity=252.0)}
    s = SimpleNamespace(
        apparel=apparel.Catalog(ARMOR, WEAPONS), magic=SimpleNamespace(describe=lambda f: FORMS.get(f, {})),
        saved_stats={"skills": {"Restoration": 50, "Blade": 100, "Heavy Armor": 100, "Alteration": 25}},
        saved_wear=dict.fromkeys(worn, 95.0), saved_whole=set(),
        training=SimpleNamespace(durability={f: ("ARMO", "x", 100, False) for f in (*ARMOR, *WEAPONS)},
                                 schools={"REHE": "Restoration", "SHLD": "Alteration"},
                                 spell_min_skill={"000A9822": 25}),
        opt=SimpleNamespace(goal="own_life"))
    assert readiness.potions_plenty(s, obs)
    sig1 = readiness.need_signature(s, obs)
    obs["possessions"]["carry_weight"] = 211.0  # +/-1 weight or gold jitter does not change need_signature
    assert readiness.need_signature(s, obs) == sig1
