"""AI-850: she wears one of two copies. The save says which, and how each of them is."""

from dataclasses import replace
from types import SimpleNamespace

import pytest

from vibqa import probe_saves
from vibqa.play import apparel, belongings, chores, field_repair, market, preparation
from vibqa.play.ui import holdings, menus

CUIRASS, BOOTS = "0003635B", "00036359"
NAMES = {CUIRASS: "Daedric Cuirass", BOOTS: "Daedric Boots"}
ON = (0x1B, True)


def stacks(*health):
    """The worn copy first. None: at full health, and the save says nothing of it."""
    return [tuple(v for v in (ON if i == 0 else None, h is not None and (0x2B, h)) if v)
            for i, h in enumerate(health)]


@pytest.mark.parametrize("count, health, worn, spare", [
    (2, (0.0,), 0.0, None),  # batch1_good_061: the sound copy has no entry
    (2, (52.9, 1286.5), 52.9, 1286.5),
    (4, (0.0, 30.0, 60.0), 0.0, None),
    (3, (0.0, 30.0, 60.0), 0.0, 60.0),
    (1, (50.0,), 50.0, "none"),
])
def test_the_save_tells_the_worn_copy_from_the_others(tmp_path, monkeypatch, count, health, worn, spare):
    monkeypatch.setattr(probe_saves, "_read_record", lambda *_: (None, None))
    monkeypatch.setattr(probe_saves, "_player_contents",
                        lambda *_, **__: ([(0x3635B, count, stacks(*health))], ()))
    assert probe_saves.worn_health(tmp_path) == {CUIRASS: worn}
    assert probe_saves.spare_health(tmp_path) == ({} if spare == "none" else {CUIRASS: spare})


def wearer(worn, spare, count=2):
    cuirass = apparel.Piece("Daedric Cuirass", 1 << 2, 18.8, 60.0, False, True)
    return SimpleNamespace(
        apparel=apparel.Catalog({CUIRASS: cuirass}, {}), magic=None, quest_items=set(), broken_items=set(),
        commerce={CUIRASS: dict(base_value=4800, weight=60.0, enchanted=False, scripted=False)},
        training=SimpleNamespace(durability={CUIRASS: ("ARMO", "Daedric Cuirass", 1000, False)}),
        name_of=lambda ref, base: NAMES.get(base),
        saved_wear={} if worn is None else {CUIRASS: worn}, saved_whole={CUIRASS} if worn is None else set(),
        saved_spare={CUIRASS: spare}, cur={"mode": 1, "possessions": {"items_complete": True, "items": [
            dict(id=CUIRASS, ft=20, count=count, equipped=True)]}})


def test_the_sound_copy_goes_on_and_is_known_from_then_on():
    s = wearer(0.0, None)
    assert chores.better_carried(s) == ["Daedric Cuirass"] and field_repair.worst(s) == 0
    field_repair.swapped(s, "Daedric Cuirass")
    assert field_repair.worst(s) == 100 and chores.better_carried(s) == []
    assert s.saved_spare == {CUIRASS: 0.0}
    # Not for a few points of difference, or she would change with every blow.
    assert chores.better_carried(wearer(800.0, 900.0)) == []


def test_wear_is_seen_with_a_second_copy_in_the_pack():
    s = wearer(300.0, 200.0)
    told = belongings.maintenance(s.saved_wear, s.training, s.cur["possessions"])
    assert told["worn_at_save"][0]["condition_pct"] == 30
    assert field_repair._worn_gear(s) == {"Daedric Cuirass": "ARMO"}
    # Hers is whole: only the worn-out one is on the list, and it is not worth a hammer.
    assert field_repair._worn_gear(wearer(None, 200.0)) == {}


def test_only_the_worse_copies_are_for_sale(monkeypatch):
    monkeypatch.setattr(preparation, "useful_ingredients", lambda session: set())
    assert market.unused(wearer(None, 0.0, 3))["Daedric Cuirass"]["count"] == 2
    assert market.unused(wearer(0.0, None)) == {}  # the one in the pack goes on
    assert market.unused(wearer(None, None))["Daedric Cuirass"]["count"] == 1  # as good, and 60 to carry
    s = wearer(None, 0.0, 3)
    row = next(r for r, _, _ in holdings.leaving(holdings.Pack(s)))
    shown = [{"i": i, "label": "Daedric Cuirass", "stats": {"condition": c}} for i, c in enumerate((100, 0))]
    assert row.stack.health == 0 and menus.which(
        shown, "sell", row.stack, replace(row.record, max_health=1000))["i"] == 1
