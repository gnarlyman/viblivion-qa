"""Armor and weapons by the character's own class (AI-642)."""

from types import SimpleNamespace

import pytest

from vibqa.play import chores, immunity, kit, loot, market, readiness
from vibqa.play import protocol as P

TORSO, HAIR, HELM = 1 << 2, 1 << 1, 3


def _piece(name, base, mask, heavy):
    slots = {TORSO: ["torso"], HAIR: ["hair"], HELM: ["head", "hair"]}[mask]
    return SimpleNamespace(name=name, base=base, mask=mask, heavy=heavy, weight=5.0, enchanted=False,
                           slots=lambda: slots)


def _arm(name, skill, rating, weight=20.0):
    return SimpleNamespace(name=name, skill=skill, rating=rating, two_handed=False, weight=weight, pure=False,
                           gets_through=False, enchanted=False)


STEEL, CHAIN, DWARF, IRON = "00000A01", "00000A02", "00000A03", "00000A04"
SWORD, MACE = "00000B01", "00000B02"
ARMOR = {STEEL: _piece("Steel Cuirass", 11.25, TORSO, True),
         CHAIN: _piece("Chainmail Cuirass", 8.0, TORSO, False),
         DWARF: _piece("Dwarven Helmet", 5.0, HELM, True), IRON: _piece("Iron Helmet", 3.75, HAIR, True)}
ARMS = {SWORD: _arm("Steel Longsword", "Blade", 12.0, 30.0), MACE: _arm("Steel Mace", "Blunt", 11.0, 25.0)}


def _session(majors, *items, skills=None):
    names = {**ARMOR, **ARMS}
    rows = [{"id": i, "ft": 33 if i in ARMS else 20, "count": 1, "equipped": on} for i, on in items]
    return SimpleNamespace(
        saved_stats={"custom_class": {"major_skills": majors}, "skills": skills or {}}, broken_items=set(),
        apparel=SimpleNamespace(
            by_id=ARMOR, weapons=ARMS, by_name={p.name.casefold(): [p] for p in ARMOR.values()},
            weapons_by_name={w.name.casefold(): [w] for w in ARMS.values()}),
        name_of=lambda ref, fid: names[fid].name if fid in names else None, magic=None,
        cur={"mode": 1, "possessions": {"items": rows, "items_complete": True, "carry_weight": 50.0,
                                        "carry_capacity": 300.0}})


KNIGHT, SCOUT = ["Blade", "Heavy Armor"], ["Blunt", "Light Armor"]


def test_the_class_says_what_suits_and_else_the_ranks():
    assert (kit.armor(_session(KNIGHT)), kit.weapon(_session(KNIGHT))) == ("Heavy Armor", "Blade")
    assert (kit.armor(_session(SCOUT)), kit.weapon(_session(SCOUT))) == ("Light Armor", "Blunt")
    nobody = _session([], skills={"Heavy Armor": 5, "Light Armor": 30, "Blade": 20, "Blunt": 20})
    assert (kit.armor(nobody), kit.weapon(nobody)) == ("Light Armor", "Blade")
    assert kit.armor(SimpleNamespace()) == "Heavy Armor"  # nothing read yet


@pytest.mark.parametrize("majors, wears, sells", [
    (KNIGHT, "Steel Cuirass", CHAIN), (SCOUT, "Chainmail Cuirass", STEEL)])
def test_each_wears_its_own_kind(majors, wears, sells):
    s = _session(majors, (STEEL, False), (CHAIN, False))
    assert chores.better_carried(s) == [wears]
    pack = loot._Pack(_session(majors))
    row = {"label": wears, "category": "Apparel", "stats": {"weight": 5, "value": 10, "condition": 100}}
    assert loot.wanted(_session(majors), row, pack) == "better armor"
    for fid in (STEEL, CHAIN):
        on = _session(majors, (fid, True))
        assert readiness.gear(on, on.cur)["torso"]["ok"] is (fid != sells)


def test_one_set_goes_on_when_all_was_taken():
    """rt_shara_35: the Dwarven Helmet, and then the Iron one over it."""
    assert chores.better_carried(_session(KNIGHT, (IRON, False), (DWARF, False), (STEEL, False))) == [
        "Steel Cuirass", "Dwarven Helmet"]
    # The better one also goes on over the one that fills a slot less, and not the other way round.
    assert chores.better_carried(_session(KNIGHT, (IRON, True), (DWARF, False))) == ["Dwarven Helmet"]
    assert chores.better_carried(_session(KNIGHT, (IRON, False), (DWARF, True))) == []


def test_a_weapon_goes_into_an_empty_hand_only():
    s = _session(KNIGHT, (SWORD, False), (MACE, False), skills={"Blade": 60, "Blunt": 20})
    assert chores.empty_hand(s) == "Steel Longsword"
    assert chores.empty_hand(_session(SCOUT, (SWORD, False), (MACE, False), skills={"Blade": 5, "Blunt": 50})
                             ) == "Steel Mace"
    s.broken_items = {SWORD}
    assert chores.empty_hand(s) == "Steel Mace"
    assert chores.empty_hand(_session(KNIGHT, (SWORD, False), (MACE, True))) is None
    assert chores.empty_hand(_session(KNIGHT)) is None  # in a cell, with nothing
    assert immunity.in_hand(_session(KNIGHT, (MACE, True)).cur) == MACE


def test_dressing_puts_the_weapon_in_hand_too(monkeypatch):
    s = _session(KNIGHT, (SWORD, False), (STEEL, False))
    monkeypatch.setattr(loot.bonuses, "to_put_on", lambda session: [])
    put = []
    monkeypatch.setattr(loot._Search, "wear", lambda self, names, blunt=False, arm=None: (
        put.append((names, arm)) or []))
    loot._Search(s).dress()
    assert put == [(["Steel Cuirass"], "Steel Longsword")]


def test_the_best_weapon_of_her_own_skill_is_kept(monkeypatch):
    monkeypatch.setattr(market.staffs, "carried", lambda session: [])
    heavy = _arm("Heavy Mace", "Blunt", 20.0, 60.0)
    monkeypatch.setitem(ARMS, "00000B03", heavy)
    for majors, kept in ((KNIGHT, False), (SCOUT, True)):
        s = _session(majors, (SWORD, False), (MACE, False), ("00000B03", False))
        s.cur["possessions"]["items"] = [dict(i, id=P.fmt_id(P.parse_hex_id(i["id"])))
                                         for i in s.cur["possessions"]["items"]]
        assert ("00000B03" in market.kept(s)) is kept
