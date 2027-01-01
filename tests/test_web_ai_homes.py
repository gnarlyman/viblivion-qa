"""Storage is a read-only summary of the selected character save."""

from copy import deepcopy
from types import SimpleNamespace

from vibqa.play import quest_log
from vibqa.web import ai


def _chest(cell, items, *, state="trusted", place="Guild Hall"):
    return dict(cell=cell, place=place, state=state, items={
        form: dict(name=name, count=n) for form, (name, n) in items.items()
    })


def test_multiple_rooms_and_cities_do_not_merge_or_inflate_the_ledger():
    homes = [dict(name="House", cells=["ABCDEF01", "00000002"], stage_state="ready",
                  has_storage=True, has_bed=True),
             dict(name="Manor", cells=["00000003"], stage_state="haunted_until_cleared",
                  has_storage=False, has_bed=False)]
    ledger = {"containers": {
        "a": _chest("0xabcdef01", {"1": ("Axe", 4), "2": ("Axe", 1)}),
        "b": _chest("00000002", {"1": ("Axe", 2), "3": ("Pelt", 7), "4": ("Ore", 3)}),
        "c": _chest("00000003", {"3": ("Pelt", 99)}),
        "d": _chest("00000004", {"1": ("Axe", 8)}),
        "e": _chest("00000004", {"1": ("Axe", 9)}, state="lost"),
        "f": _chest("00000005", {"5": ("Ore", 0)}),
    }}
    before = deepcopy(ledger)
    house, manor, guild = ai._storage_rows(homes, ledger)
    assert house["count"] == 17 and house["kinds"] == 4
    assert house["items"] == [{"name": "Pelt", "count": 7}, {"name": "Axe", "count": 6},
                              {"name": "Ore", "count": 3}]
    assert manor["state"] == "haunted_until_cleared" and "items" not in manor
    assert guild["name"] == "Guild Hall" and "state" not in guild and guild["count"] == 8
    assert ledger == before


def test_verified_save_uses_its_own_receipts_and_active_plugins(monkeypatch):
    info = SimpleNamespace(parse_complete=True, plugins=["Oblivion.esm"])
    monkeypatch.setattr(quest_log, "_progress", lambda save: {0x85485: (frozenset({10, 20}), {})})
    (empty,) = ai._saved_homes(info, {}, {})
    assert empty["estimated"] and empty["storage"] is None
    (upgraded,) = ai._saved_homes(info, {}, {"housing_receipts": ["00092023"]})
    assert upgraded["storage"] and upgraded["name"] == "My Imperial City House"
    (carried,) = ai._saved_homes(info, {"00092023": 1}, {})
    assert carried == upgraded
    info.parse_complete = False
    assert ai._saved_homes(info, {"00092023": 1}, {}) == []


def test_no_receipt_on_missing_or_corrupt_old_ledger():
    assert ai._storage_rows([], {}) == []
    assert ai._storage_rows([], {"containers": {"bad": {}, "missing": None}}) == []


def test_checkpoint_snapshot_precedes_legacy_inference():
    record = dict(name="Hollow", cells=["03000001"], stage_state="ready", has_storage=True,
                  has_bed=False, entrance_query="Private planner detail")
    ledger = {"homes": [record, None], "containers": {"a": _chest("03000001", {"1": ("Ore", 2)})}}
    (home,) = ai._saved_homes(SimpleNamespace(parse_complete=True), {}, ledger)
    assert home["storage"] and home["count"] == 2 and "entrance_query" not in home
    assert "estimated" not in home
