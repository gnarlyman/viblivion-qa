"""Tests for ESM-driven player housing (`play.housing`) and multi-city home storage (`play.stash`)."""

from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace

import pytest

from vibqa.play import apparel, housing, market, stash
from vibqa.play import protocol as P
from vibqa.play.ui.memory import ledger

GAME_DIR = Path(r"C:\Program Files (x86)\Steam\steamapps\common\Oblivion")
ESM_PATH = GAME_DIR / "Data" / "Oblivion.esm"
DEFAULT_PLUGINS = (
    "DLCHorseArmor.esp",
    "DLCMehrunesRazor.esp",
    "Knights.esp",
    "DLCShiveringIsles.esp",
    "DLCVileLair.esp",
    "DLCFrostcrag.esp",
    "DLCBattlehornCastle.esp",
    "DLCSpellTomes.esp",
    "DLCThievesDen.esp",
    "DLCOrrery.esp",
)

pytestmark = pytest.mark.skipif(not ESM_PATH.is_file(), reason="Oblivion.esm not installed")


def _make_session(
    *,
    cell: str = "0002C165",
    stages: dict[int, int] | None = None,
    done_stages: dict[int, frozenset[int]] | None = None,
    closed: set[int] | None = None,
    items: list[dict] | None = None,
    regions: dict[str, str] | None = None,
    walks: dict[str, float] | None = None,
    stash_places: dict[str, stash.Place] | None = None,
    plugins: tuple[str, ...] = DEFAULT_PLUGINS,
):
    from vibqa.play import quest_log

    st_map = dict(stages or {})
    dn_map = {k: (v, {}) for k, v in (done_stages or {}).items()}
    cl_set = set(closed or ())
    region_map = dict(regions or {})
    walk_map = dict(walks or {})

    class _World:
        def region(self, cid: str) -> str:
            return region_map.get(P.fmt_id(P.parse_hex_id(cid) or 0), "")

        def walks_to(self, _src, _pos, dst, _spot, _stops):
            key = P.fmt_id(P.parse_hex_id(dst) or 0)
            if key in walk_map:
                return (walk_map[key], {})
            return None

        def location_label(self, cid: str, _pos):
            return region_map.get(cid, cid)

    session = SimpleNamespace(
        cfg=SimpleNamespace(game_dir=GAME_DIR),
        plugins=list(plugins),
        cur={
            "mode": 1,
            "cell_id": cell,
            "pos": [0.0, 0.0, 0.0],
            "crime_warning": False,
            "valid": {"target": False},
            "target": {},
            "possessions": {
                "items_complete": True,
                "carry_capacity": 300.0,
                "carry_weight": 260.0,
                "items": list(items or ()),
            },
        },
        world=_World(),
        apparel=apparel.Catalog({}),
        magic=None,
        saved_stats={"faction_ranks": {}},
        goal={"success": {"ready": True}},
        name_of=lambda _ref, base: {
            "0005319E": "My Imperial City House Key",
            "00092023": "House Storage Area",
            "00000D81": "Iron War Axe",
        }.get(base, base or ""),
        _stash_places=dict(stash_places or {}),
        _fake_stages=st_map,
        _fake_progress=dn_map,
        _fake_closed=cl_set,
    )
    stash.restore(session)
    orig_stages = quest_log.stages_now
    orig_prog = quest_log.progress_now
    orig_over = quest_log.over
    assert orig_stages and orig_prog and orig_over
    return session


def _patch_quests(monkeypatch, session) -> None:
    from vibqa.play import quest_log

    monkeypatch.setattr(quest_log, "stages_now", lambda s: getattr(s, "_fake_stages", {}))
    monkeypatch.setattr(quest_log, "progress_now", lambda s: getattr(s, "_fake_progress", {}))
    monkeypatch.setattr(quest_log, "over", lambda s: getattr(s, "_fake_closed", set()))


def test_catalog_discovers_all_12_homes_from_esm_and_dlcs():
    cat = housing.load(ESM_PATH, DEFAULT_PLUGINS)
    assert len(cat.homes) == 12
    by_edid = {h.quest_edid: h for h in cat.homes}

    ic = by_edid["HouseImperialCity"]
    assert ic.owned_name == "My Imperial City House"
    assert ic.cells == ("000477C8",)
    assert "0005319E" in ic.key_forms
    assert ic.merchant_name == "Sergius Verus"
    assert ic.merchant_cell == "0002C165"
    assert len(ic.receipts) == 5

    sk = by_edid["HouseSkingrad"]
    assert sk.owned_name == "Rosethorn Hall - My House"
    assert set(sk.cells) == {"00027D51", "00029075", "0002AD5A"}
    assert sk.merchant_name == "Gunder"
    assert sk.merchant_cell == "00027D5D"

    ch = by_edid["HouseChorrol"]
    assert ch.owned_name == "Arborwatch - My House"
    assert set(ch.cells) == {"00000823", "00026056", "00026057"}

    bm = by_edid["MS02"]
    assert bm.cells == ("0001D35F", "000147B1")
    assert "00003A97" in bm.key_forms
    assert "0000A1BC" in bm.deed_forms
    assert bm.receipts == ()

    fc = by_edid["DLCFrostcragSpire"]
    assert set(fc.cells) == {"0001540D", "00018093", "0001B836"}
    assert fc.merchant_cell == "0002C163"
    assert fc.merchant_cell not in fc.cells

    bh = by_edid["DLCBattlehornCastle"]
    assert "0700B0AD" not in bh.cells
    assert bh.merchant_name == "Nilphas Omellian"

    ds = by_edid["DLCDeepscorn"]
    assert ds.merchant_name == "Rowley Eardwulf"

    db = by_edid["DLC06ThievesDen"]
    assert db.cells[0] == "0005D36A"
    assert db.merchant_name == "Dahlia Rackham"


def test_benirus_manor_haunted_vs_restored_excludes_haunted_containers(monkeypatch):
    s = _make_session(cell="0001D35F", stages={0x0003636F: 30})
    _patch_quests(monkeypatch, s)
    assert housing.owns_cell(s, "0001D35F") is True
    assert housing.active_containers(s) == {}
    assert housing.active_beds(s) == set()
    rows = housing.status(s)
    assert rows[0]["stage_state"] == "haunted_until_cleared"
    assert "haunted" in (housing.unfurnished_reason(s) or "").casefold()

    s._fake_stages[0x0003636F] = 110
    conts = housing.active_containers(s)
    beds = housing.active_beds(s)
    assert "0001D3AE" in conts
    assert "0001D415" not in conts
    assert "0001D3A1" not in conts
    assert len(beds) == 1


def test_dlc_homes_respect_storage_receipts_and_non_respawning(monkeypatch):
    s = _make_session(stages={0x06000D53: 20, 0x0700B089: 30, 0x09003E84: 18})
    _patch_quests(monkeypatch, s)
    before = housing.active_containers(s)
    fc_before = {r for r, c in before.items() if c.home_id == "dlcfrostcragspire"}
    bh_before = {r for r, c in before.items() if c.home_id == "dlcbattlehorncastle"}
    db_before = {r for r, c in before.items() if c.home_id == "dlc06thievesden"}
    assert len(fc_before) == 1
    assert "07004E64" in bh_before
    assert "0900EEA7" not in db_before

    s.cur["possessions"]["items"] = [
        {"id": "06000D5D", "count": 1},
        {"id": "0900BF4F", "count": 1},
    ]
    after = housing.active_containers(s)
    fc_after = {r for r, c in after.items() if c.home_id == "dlcfrostcragspire"}
    assert len(fc_after) >= 20
    assert "0900EEA7" in after


def test_owns_cell_named_nearest_first_and_beds(monkeypatch):
    s = _make_session(
        cell="00027D5D",
        stages={0x00085485: 30, 0x00085484: 30},
        regions={"00027D5D": "Skingrad", "0002C165": "Imperial City, Market District"},
        walks={"000477C8": 4000.0, "00027D51": 500.0},
    )
    _patch_quests(monkeypatch, s)
    assert housing.owns_cell(s, "000477C8") is True
    assert housing.owns_cell(s, "00027D51") is True
    assert housing.owns_cell(s, "00029075") is True
    assert housing.owns_cell(s, "0002FF48") is False
    assert housing.named(s, "my house") == ["00027D51", "000477C8"]
    assert housing.named(s, "Rosethorn Hall") == ["00027D51"]
    assert housing.named(s, "My Imperial City House") == ["000477C8"]
    assert housing.named(s, "My Bravil House") == []
    for query, cells in (
            ("home", ["00027D51", "000477C8"]), ("House in Skingrad", ["00027D51"]),
            ("my house in the Imperial City", ["000477C8"]), ("Waterfront shack", ["000477C8"]),
            # A town, its castle and its halls are not her house there.
            ("Skingrad", []), ("Imperial City", []), ("Castle Skingrad", []),
            ("Skingrad Mages Guild Hall", []),
            ("House for Sale", []), ("my castle", []), ("Rosethorn Mead", [])):
        assert housing.named(s, query) == cells, query
    s.world.place = {"00027D51": "Rosethorn Hall - My House"}.get
    assert housing.meant(s, "path to my house") == "path to Rosethorn Hall - My House"
    assert all(housing.meant(s, name) == name for name in ("Skingrad", "My Bravil House"))
    beds = housing.active_beds(s)
    assert "00032F5F" in beds
    assert "0002B8C1" in beds
    assert len(beds) == 3
    assert all(not r["priority_upgrades"] for r in housing.status(s))

    s._fake_stages = {}
    assert housing.named(s, "my house") == []


def test_stash_unlocks_unseeded_home_persists_receipts_and_routes_nearest(monkeypatch):
    guild_ref = "00009E2E"
    guild_cell = "00000849"
    s = _make_session(
        cell="0002C165",
        stages={0x00085485: 20},
        items=[{"id": "00092023", "count": 1}, {"id": "0005319E", "count": 1}],
        regions={"0002C165": "Imperial City, Market District", guild_cell: "Chorrol"},
        walks={"000477C8": 900.0, guild_cell: 8000.0},
        stash_places={guild_ref: stash.Place("00159825", guild_cell, None, 0, "Guild Chest")},
    )
    _patch_quests(monkeypatch, s)
    monkeypatch.setattr(market, "to_store", lambda _s: [(18.0, "Iron War Axe", "00000D81", 1)])
    monkeypatch.setattr(market, "to_pack", lambda _s: {})

    # Existing Chorrol guild container holds an item.
    stash._state(s)["containers"][guild_ref] = {
        "state": "trusted",
        "cell": guild_cell,
        "base": "00159825",
        "place": "Chorrol Fighters Guild Tower",
        "items": {"00000D81": {"name": "Iron War Axe", "count": 1, "hour": 1.0}},
    }

    own = stash.own(s)
    assert "00032F60" in own
    assert guild_ref in own
    assert stash.allowed(s, "00032F60") is True
    assert ledger(s)["housing_receipts"] == ["00092023"]

    # Receipt and housing brief persist in checkpoint even after the receipt leaves inventory.
    cp = {"stash": stash.checkpoint(s)}
    assert cp["stash"]["homes"] == housing.brief(s)
    assert cp["stash"]["homes"][0]["name"] == "My Imperial City House"
    assert cp["stash"]["homes"][0]["has_storage"] is True
    s.cur["possessions"]["items"] = []
    stash.restore(s, cp)
    assert ledger(s)["housing_receipts"] == ["00092023"]
    assert stash.allowed(s, "00032F60") is True

    # Routing prefers same-city owned house over distant Chorrol guild container.
    step = stash.next_step(s, s.cur, {})
    assert step == {"type": "travel", "query": "My Imperial City House"}
    br = stash.brief(s)
    assert br is not None
    assert br["at"][0] == "My Imperial City House"
    assert "by_place" in br
    assert br["by_place"]["Chorrol Fighters Guild Tower"] == ["Iron War Axe"]
    assert br["by_place"]["My Imperial City House"] == []

    # Crime warning still blocks transfer even on a permitted owned home chest.
    s.cur["cell_id"] = "000477C8"
    s.cur["crime_warning"] = True
    s.cur["valid"] = {"target": True}
    s.cur["target"] = {"ref": "00032F60", "base": stash._place(s, "00032F60").base, "form_type": 23}
    res = stash.transfer(s, {"type": "stash", "direction": "deposit"})
    assert res["outcome"] == "refused"

    # Protected house keys and furnishing receipts cannot be deposited.
    monkeypatch.setattr(market, "stays", lambda _s: set())
    monkeypatch.setattr(stash, "_menu", lambda _s, o: o["view"])
    s.cur["mode"] = 2
    s.cur["menu_class"] = stash.MENU
    s._stash_open = {"ref": "00032F60", "base": stash._place(s, "00032F60").base, "cell": "000477C8"}
    s.cur["view"] = {
        "showing": "inventory",
        "options": [{"i": 0, "label": "My Imperial City House Key", "stats": {"count": 1}}],
    }
    with pytest.raises(P.ActionError, match="house key or furnishing receipt"):
        stash.check_action(s, s.cur, {}, {"type": "menu_select", "option": 0})


def test_dlc_mailed_teaser_key_at_stage_10_not_owned(monkeypatch):
    # Frostcrag Spire (slot 06) and Deepscorn Hollow (slot 05) mail keys at stage 10 before ownership at 20.
    s = _make_session(
        stages={0x06000D53: 10, 0x050041C4: 10},
        items=[{"id": "06000D50", "count": 1}, {"id": "050046AD", "count": 1}],
    )
    _patch_quests(monkeypatch, s)
    assert housing.status(s) == []
    assert housing.owns_cell(s, "0001540D") is False

    s._fake_stages[0x06000D53] = 20
    rows = housing.status(s)
    assert [r["home_id"] for r in rows] == ["dlcfrostcragspire"]
    assert housing.owns_cell(s, "0001540D") is True
