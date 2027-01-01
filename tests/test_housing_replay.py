"""Small, offline replays of the housing decisions. No game, ESM or live session directories."""

from types import SimpleNamespace

import pytest

from vibqa.play import housing, quest_log, stash
from vibqa.rt_play import housing_cues as cues

IC = 0x00085485
SHOP = "0002C165"
HOME = "000477C8"
KEY = "0005319E"
STORAGE = "00092023"


def _session(*, node=None, plugins=()):
    session = SimpleNamespace(plugins=("Oblivion.esm", *plugins), cur={})
    stash.restore(session, node)
    return session


def _observe(session, cell, stages, *forms):
    session.saved_journal = quest_log.SavedJournal(tuple((q, n, 0) for q, n in stages.items()), 0)
    session.cur = {
        "cell_id": cell,
        "possessions": {"items": [{"id": fid, "count": 1} for fid in forms]},
    }
    return {h["name"]: h for h in cues.homes_brief(session)}


def test_mograsha_shop_after_furnishing_is_not_home():
    # vanilla_new_knight_056 mt334 and 337 targeted the same private basement after shopping.
    s = _session()
    receipts = (STORAGE, "0009202C", "0009202E", "00092022", "00092027")
    for _ in (334, 337):
        homes = _observe(s, SHOP, {IC: 30}, KEY, *receipts)
        s.cur["target"] = {"ref": "0004BAA4", "type": "DOOR", "crime_warning": True}
        house = homes["My Imperial City House"]
        assert house["has_storage"] and house["stage_state"] == "ready"
        assert HOME in house["cells"] and SHOP not in house["cells"]
        note = cues.shop_note(s)
        assert "Three Brothers Trade Goods" in note and house["name"] in note
        assert "0004BAA4" not in note
    _observe(s, HOME, {IC: 30}, KEY, *receipts)
    assert not cues.shop_note(s)


def test_elara_visit_before_buy_and_renamed_shack():
    # batch1_good_224 mt40: not_for_sale. At mt117 the door still says Shack for Sale.
    s = _session()
    item = "Imperial City House Storage Area"
    house = _observe(s, SHOP, {IC: 10}, KEY)["My Imperial City House"]
    assert house["stage_state"] == "visit_first" and not house["has_storage"]
    assert "visit" in cues.premature_furnishing_reason(s, item).lower()
    assert not cues.premature_furnishing_reason(s, "Repair Hammer")
    _observe(s, HOME, {IC: 20}, KEY)
    s.cur["target"] = {"ref": "000477F1", "type": "DOOR", "name": "Door to Shack for Sale"}
    assert cues.homes_brief(s)[0]["entrance_query"] == "My Imperial City House"
    assert not cues.shop_note(s)
    _observe(s, SHOP, {IC: 20}, KEY)
    assert not cues.premature_furnishing_reason(s, item)
    assert not cues.homes_brief(s)[0]["has_storage"]
    assert _observe(s, SHOP, {IC: 20}, KEY, STORAGE)["My Imperial City House"]["has_storage"]


@pytest.mark.parametrize("stage, safe", [(20, False), (109, False), (110, True), (120, True)])
def test_benirus_requires_clearing_the_haunting(stage, safe):
    s = _session()
    house = _observe(s, "0001D35F", {0x0003636F: stage}, "00003A97", "0000A1BC")["Benirus Manor"]
    assert house["has_storage"] is safe and house["has_bed"] is safe
    assert house["stage_state"] == ("ready" if safe else "haunted_until_cleared")


def test_multi_city_receipts_and_withdrawals_follow_only_the_loaded_branch():
    s = _session()
    stages = {IC: 20, 0x00085480: 20}
    ledger = stash.checkpoint(s)
    ledger["housing_receipts"] = [STORAGE]
    for ref, cell in (("00000001", HOME), ("00000002", "0002FF48")):
        ledger["containers"][ref] = dict(cell=cell, state="trusted", items={})
    original = {"stash": ledger}
    stash.restore(s, original)
    first = _observe(s, HOME, stages)
    assert first["My Imperial City House"]["has_storage"]
    assert not first["My Bravil House"]["has_storage"]
    s._stash["housing_receipts"].append("00090EB4")
    for entry, count in zip(s._stash["containers"].values(), (6, 3), strict=True):
        stash._record(entry, "00033686", "Mutton", -count, 1, {})
    saved = {"stash": stash.checkpoint(s)}
    resumed = _session(node=saved)
    homes = _observe(resumed, "0002FF48", stages)
    assert homes["My Imperial City House"]["has_storage"] and homes["My Bravil House"]["has_storage"]
    stash._record(resumed._stash["containers"]["00000002"], "00033686", "Mutton", 2, 2, {})
    chests = stash.checkpoint(resumed)["containers"]
    remaining = {ref: c["items"]["00033686"]["count"] for ref, c in chests.items()}
    assert remaining == {"00000001": 6, "00000002": 1}
    assert saved["stash"]["containers"]["00000002"]["items"]["00033686"]["count"] == 3
    stash.restore(resumed, original)
    assert _observe(resumed, HOME, stages) == first
    assert all(not row["items"] for row in stash.checkpoint(resumed)["containers"].values())


@pytest.mark.parametrize(("quest", "cell", "shop"), [
    (IC, HOME, SHOP),
    (0x85480, "0002FF48", "0002FF54"),
    (0x8547F, "0003052C", "0003053A"),
    (0x85481, "000302EA", "000302F2"),
    (0x85483, "00030423", "0003042A"),
    (0x85482, "00026056", "00000807"),
    (0x85484, "0002AD5A", "00027D5D"),
])
def test_furnishing_merchant_cannot_become_home(quest, cell, shop):
    session = _session()
    assert not _observe(session, shop, {})
    (house,) = _observe(session, shop, {quest: 30}).values()
    assert cell in house["cells"] and shop not in house["cells"]
    assert house["has_storage"] and cues.shop_note(session)
    _observe(session, cell, {quest: 30})
    assert not cues.shop_note(session)


@pytest.mark.parametrize(("plugin", "quest", "stage", "local", "master", "name"), [
    ("DLCFrostcrag.esp", 0xD53, 20, None, "0001540D", "Frostcrag Spire"),
    ("DLCBattlehornCastle.esp", 0xB089, 30, 0x4E10, None, "Battlehorn Castle"),
    ("DLCVileLair.esp", 0x41C4, 20, 0x13C8, None, "Deepscorn Hollow"),
    ("DLCThievesDen.esp", 0x3E84, 18, 0xD94, "0005D36A", "Dunbarrow Cove"),
])
def test_dlc_storage_follows_actual_plugin_slot(plugin, quest, stage, local, master, name):
    for slot, plugins in [(1, [plugin]), (2, ["Knights.esp", plugin])]:
        s = _session(plugins=plugins)
        progress = {(slot << 24) | quest: stage}
        assert not _observe(s, SHOP, {((3 - slot) << 24) | quest: stage})
        house = _observe(s, SHOP, progress)[name]
        assert house["has_storage"]
        if master:
            assert master in house["cells"]
        if local:
            assert f"{slot:02X}{local:06X}" in house["cells"]
        assert not _observe(_session(), SHOP, progress)


def test_receipt_and_haunted_parent_swap_across_checkpoints(monkeypatch):
    # Minimal placed records from the two homes. Only the catalog lookup is substituted.
    def placed(ref, cell, parent, name="Chest"):
        return housing._PlacedInfo(ref, cell, 1, name, False, parent, False, 0, 1)

    def home(name, quest, cell, containers, **flags):
        return housing.HomeRecord(
            home_id=name, quest_edid=name, quest_form=quest, city=name, location=name, owned_name=name,
            owned_stage=10, visited_stage=20, cells=(f"{cell:08X}",), key_forms=frozenset(),
            deed_forms=frozenset(), player_factions=frozenset(), merchant_name="", merchant_shop="",
            merchant_cell=None, containers=containers, cell_entry_doors={},
            xesp_map={c.ref: (c.xesp_parent, False) for c in containers}, **flags,
        )

    receipt = housing.ReceiptSpec(0x92023, "House Storage Area", "storage", "storage", frozenset({0x32F62}))
    ic = home("Imperial City", IC, 0x477C8, (placed(0x82A4F, 0x477C8, 0x32F62),),
              safe_stage=10, furnished_stage=30, receipts=(receipt,), stage_enables={}, stage_disables={},
              disabled_refs=frozenset({0x32F62}), beds=())
    anvil = home("Benirus Manor", 0x3636F, 0x1D35F, (
        placed(0x1D415, 0x1D35F, 0x1D419), placed(0x1EE54, 0x1D35F, 0x1EEC8, "Drawers"),
    ), safe_stage=110, furnished_stage=110, receipts=(), stage_enables={110: {0x1EEC8}},
        stage_disables={110: {0x1D419}}, disabled_refs=frozenset({0x1EEC8}),
        beds=(placed(0x1D39E, 0x1D35F, 0, "Bed"),))
    catalog = housing.Catalog((ic, anvil), {}, {}, frozenset(), frozenset(), frozenset({STORAGE}))
    monkeypatch.setattr(housing, "_session_catalog", lambda _: catalog)
    s = _session()
    before = {IC: 20, 0x3636F: 109}
    _observe(s, SHOP, before, KEY)
    old = stash.checkpoint(s)
    assert not stash.own(s) and not housing.active_beds(s)
    _observe(s, SHOP, before, KEY, STORAGE)
    bought = stash.checkpoint(s)
    assert bought["housing_receipts"] == [STORAGE]
    resumed = _session(node={"stash": bought})
    # The book has gone from the pack. The branch still has its receipt.
    _observe(resumed, HOME, before, KEY)
    assert set(stash.own(resumed)) == {"00082A4F"}
    _observe(resumed, "0001D35F", {IC: 20, 0x3636F: 110})
    assert set(stash.own(resumed)) == {"00082A4F", "0001EE54"}
    assert housing.active_beds(resumed) == {"0001D39E"}
    assert all(h["has_storage"] for h in stash.checkpoint(resumed)["homes"])
    stash.restore(resumed, {"stash": old})
    _observe(resumed, HOME, before, KEY)
    assert not stash.own(resumed) and not housing.active_beds(resumed)
