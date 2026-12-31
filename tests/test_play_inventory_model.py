import struct
import zlib
from dataclasses import FrozenInstanceError, replace
from types import SimpleNamespace

import pytest

from vibqa.play.state import ItemCatalog, ItemRecord, WorldSnapshot
from vibqa.play.ui import InventoryModel, Wants, holdings, value_for_me


def field(tag, data):
    return struct.pack("<4sH", tag, len(data)) + data


def record(tag, fid, data, extra=b"", flags=0):
    body = field(b"FULL", b"Caf\xe9\0") + field(b"DATA", data) + extra
    if flags & 0x40000:
        body = struct.pack("<I", len(body)) + zlib.compress(body)
    return struct.pack("<4sIII4x", tag, len(body), flags, fid) + body


def test_master_records(tmp_path):
    path = tmp_path / "Oblivion.esm"
    weapon = struct.pack("<IffIIIfH", 2, 1.5, 1, 0, 250, 400, 8.5, 12)
    magic = field(b"ANAM", struct.pack("<H", 600)) + field(b"ENAM", struct.pack("<I", 7))
    group = record(b"WEAP", 1, weapon, magic + field(b"FULL", b"Effect"), 0x40400)
    group += record(b"WEAP", 2, weapon[:12] + b"\x01" + weapon[13:])
    group += record(b"WEAP", 3, weapon, flags=0x20)
    group = struct.pack("<4sI4s8x", b"GRUP", 20 + len(group), b"WEAP") + group
    armor = struct.pack("<HIIf", 525, 77, 300, 6)
    path.write_bytes(group + record(b"ARMO", 4, armor, field(b"BMDT", b"\x04\x00\x80\x00")))
    c = ItemCatalog.load(path)
    w = c.get("00000001")
    assert (w.name, w.form_type, w.skill, w.slot) == ("Café", "WEAP", "Blunt", "melee")
    assert (w.rating, w.weight, w.gold_value, w.max_health, w.max_charge) == (13.0, 8.5, 250, 400, 600)
    assert w.quest_item and w.ghost_capable and w.enchanted and not w.ignores_resistance
    silver = c.get("00000002")
    assert silver.ghost_capable and silver.ignores_resistance and not silver.enchanted
    assert c.get("00000003") is None
    a = c.get("00000004")
    assert (a.rating, a.skill, a.slot, a.max_health) == (5.25, "Heavy Armor", "torso", 300)
    with pytest.raises(FrozenInstanceError):
        w.name = "changed"
    with pytest.raises(TypeError):
        c.records[w.form_id] = a
    path.write_bytes(group[:-1])
    with pytest.raises(ValueError):
        ItemCatalog.load(path)


def test_supply_kinds_use_form_and_flags(tmp_path):
    path = tmp_path / "Oblivion.esm"
    misc = struct.pack("<If", 9, 0.25)
    path.write_bytes(
        record(b"MISC", 10, misc)
        + record(b"MISC", 12, misc)
        + record(b"SLGM", 0x193, misc)
        + record(b"SLGM", 16, misc)
        + record(b"KEYM", 17, misc)
        + record(b"BOOK", 18, b"\0\0" + misc)
        + record(b"BOOK", 19, b"\1\0" + misc)
        + record(b"INGR", 20, misc[4:], field(b"ENIT", misc[:4]))
        + record(b"ALCH", 21, misc[4:], field(b"ENIT", misc[:4]))
        + record(b"AMMO", 22, bytes(8) + misc + b"\x04\0")
    )
    records = list(ItemCatalog.load(path).records.values())
    assert [r.kind for r in records] == [
        "lockpick",
        "hammer",
        "azuras_star",
        "soul_gem",
        "key",
        "book",
        "scroll",
        "ingredient",
        "potion",
        "ammo",
    ]
    assert all((r.gold_value, r.weight) == (9, 0.25) for r in records)


BLADE = ItemRecord(
    "000000AD",
    "Same name",
    "WEAP",
    weight=4,
    gold_value=20,
    rating=20,
    slot="melee",
    skill="Blade",
    max_health=100,
    kind="weapon",
)
BLUNT = replace(BLADE, form_id="000000BE", skill="Blunt", rating=8)
MAGIC = replace(BLADE, form_id="000000CF", rating=9, enchanted=True, ghost_capable=True, max_charge=50)


def evaluate(*pieces, **options):
    catalog = ItemCatalog({r.form_id: r for r, _ in pieces})
    rows = [dict(id=r.form_id, count=1) | extras for r, extras in pieces]
    state = WorldSnapshot.from_obs({"possessions": dict(stacks=rows, stacks_complete=True)})
    return InventoryModel.view(state, catalog=catalog, **options)


def test_stack_identity_and_maintenance():
    worn, best, broken, spare = evaluate(
        (MAGIC, dict(worn=True, health=20, charge=4)),
        (MAGIC, {}),
        (MAGIC, dict(health=0)),
        (MAGIC, dict(health=50, charge=0)),
    )
    assert [(r.stack_index, r.role) for r in (worn, best, broken, spare)] == [
        (0, "worn"),
        (1, "best(Blade)"),
        (2, "sell"),
        (3, "sell"),
    ]
    assert worn.to_repair and worn.to_recharge and not worn.to_sell
    assert not best.to_repair and not best.to_recharge
    assert broken.leaving == 1 and not broken.to_store
    assert spare.to_sell and not spare.to_recharge and not spare.to_repair
    assert best.value > spare.value > broken.value == 0
    assert value_for_me(best.stack, MAGIC, {"Blade": 100}) > best.value
    assert value_for_me(replace(best.stack, charge=0), MAGIC, {}) < best.value


def test_ghost_backup_needs_charge_or_intrinsic_bypass():
    silver = replace(BLUNT, ghost_capable=True, ignores_resistance=True)
    assert [r.role for r in evaluate((BLADE, {}), (MAGIC, {}), (silver, {}))] == [
        "best(Blade)",
        "ghosts",
        "sell",
    ]
    assert [r.role for r in evaluate((BLADE, {}), (MAGIC, {"charge": 0}), (silver, {}))] == [
        "best(Blade)",
        "sell",
        "ghosts",
    ]
    assert [r.role for r in evaluate((MAGIC, {}), (silver, {}))] == ["best(Blade)", "sell"]


@pytest.mark.parametrize(
    ("skills", "expected"), [({"Blunt": 99}, "practice"), ({"Blunt": 100}, "sell"), ({}, "sell")]
)
def test_training_requires_known_advancing_rank(skills, expected):
    primary, trainer, duplicate = evaluate((BLADE, {}), (BLUNT, {}), (BLUNT, {}), skills=skills)
    assert (primary.role, trainer.role, duplicate.role) == ("best(Blade)", expected, "sell")


@pytest.mark.parametrize("trains, roles", [
    (None, ["best(Blade)", "practice", "practice"]),
    (frozenset({"Blade"}), ["best(Blade)", "practice", "sell"]),
    (frozenset(), ["best(Blade)", "best(second)", "sell"])])
def test_a_trainer_is_kept_only_while_it_is_worth_something(trains, roles):
    dagger = replace(BLADE, form_id="000000DA", rating=BLADE.rating * 0.7, weight=3)
    rows = evaluate((BLADE, {}), (dagger, {}), (BLUNT, {}), skills={"Blade": 60, "Blunt": 30},
                    wants=Wants(arm="Blade", trains=trains))
    assert [r.role for r in rows] == roles
    assert rows[2].to_repair is False


def test_protected_supplies_and_disposal():
    junk = ItemRecord("000000AB", "Same name", "MISC", weight=10, gold_value=1)
    protected = replace(junk, form_id="000000CD")
    quest = replace(junk, form_id="000000DC", quest_item=True)
    potion = replace(junk, form_id="000000EF", kind="potion")
    rows = evaluate(
        (junk, {}),
        (protected, {}),
        (quest, {}),
        (potion, {"count": 4}),
        protected_forms=frozenset({protected.form_id}),
    )
    assert [r.role for r in rows] == ["drop", "quest", "quest", "consumable(4)"]
    assert rows[0].to_drop and not any(r.to_sell or r.to_drop for r in rows[1:])
    state = WorldSnapshot.from_obs({"possessions": {"items": [{"id": "FF000001"}], "items_complete": True}})
    assert InventoryModel.view(state, catalog=ItemCatalog({}))[0].role == "quest"


def test_rank_changes_primary_and_tie_prefers_worn():
    blunt = replace(BLUNT, rating=BLADE.rating)
    rows = evaluate((BLADE, {}), (blunt, {}), (blunt, {"worn": True}), skills={"Blade": 50, "Blunt": 100})
    assert [r.role for r in rows] == ["practice", "sell", "worn"]
    rows = evaluate((BLADE, {}), (blunt, {}), skills={"Blade": 100, "Blunt": 50})
    assert [r.role for r in rows] == ["best(Blade)", "practice"]


def test_armor_uses_slot_and_condition():
    helm = ItemRecord(
        "00000001", "Helm", "ARMO", slot="head", skill="Heavy Armor", rating=4, gold_value=20, max_health=100
    )
    shoes = replace(helm, form_id="00000002", slot="feet")
    rows = evaluate((helm, {"health": 25}), (helm, {"health": 95}), (shoes, {}))
    assert [r.role for r in rows] == ["sell", "best(head)", "best(feet)"]
    assert [r.to_repair for r in rows] == [False, True, False]


def plugin(*masters):
    header = b"".join(field(b"MAST", name.encode("ascii") + b"\0") for name in masters)
    return struct.pack("<4sIII4x", b"TES4", len(header), 0, 0) + header


def test_runtime_slots_and_master_overrides(tmp_path):
    def item(fid, value):
        return record(b"MISC", fid, struct.pack("<If", value, 1))

    esm = tmp_path / "Oblivion.esm"
    esm.write_bytes(plugin() + item(0x123, 1) + item(0x234, 2))
    (tmp_path / "Other.esp").write_bytes(plugin())
    (tmp_path / "Knights.esp").write_bytes(plugin(esm.name) + item(0x01000123, 20))
    (tmp_path / "DLCOrrery.esp").write_bytes(
        plugin("OBLIVION.esm", "Knights.esp")
        + item(0x01000123, 22)
        + item(0x02000123, 33)
        + record(b"MISC", 0x234, b"", flags=0x20)
    )
    order = [esm.name, "Other.esp", "Knights.esp", "knights.ESP", "DLCOrrery.esp"]
    c = ItemCatalog.load_data_dir(tmp_path, order)
    assert {k: r.gold_value for k, r in c.records.items()} == {"00000123": 1, "02000123": 22, "03000123": 33}
    assert ItemCatalog.load(esm).get("00000234")
    assert len(ItemCatalog.load_data_dir(tmp_path, []).records) == 2
    with pytest.raises(ValueError, match="master"):
        ItemCatalog.load_data_dir(tmp_path, ["DLCOrrery.esp"])
    with pytest.raises(ValueError, match="missing plugin"):
        ItemCatalog.load_data_dir(tmp_path, ["missing.esp"])


def test_active_membership_timestamp_order_and_disabled_plugin(tmp_path):
    import os

    (tmp_path / "Oblivion.esm").write_bytes(plugin())
    for name, stamp in [("Knights", 1), ("DLCSpellTomes", 2), ("DLCMehrunesRazor", 2), ("DLCOrrery", 3)]:
        path = tmp_path / (name + ".esp")
        path.write_bytes(plugin("Oblivion.esm"))
        os.utime(path, (stamp, stamp))
    (tmp_path / "Plugins.txt").write_text("# active\nDLCMehrunesRazor.esp\nKnights.esp\nDLCSpellTomes.esp\n")
    assert [p.name for p in ItemCatalog.load_order(tmp_path)] == [
        "Oblivion.esm",
        "Knights.esp",
        "DLCSpellTomes.esp",
        "DLCMehrunesRazor.esp",
    ]


def test_dynamic_type_is_per_observation_and_other_gear_stays_safe():
    catalog = ItemCatalog({})

    def view(ft):
        state = WorldSnapshot.from_obs(
            {
                "possessions": {
                    "items": [{"id": "FF000001", "count": 3, "ft": ft}],
                    "items_complete": True,
                }
            }
        )
        return InventoryModel.view(state, catalog=catalog)[0]

    potion = view(40)
    assert potion.role == "consumable(3)" and potion.record.form_type == "ALCH"
    for ft in (20, 22, 33, None):
        assert view(ft).role == "quest" and view(ft).record is None
    assert not catalog.records


def runtime(*items):
    state = WorldSnapshot.from_obs({"possessions": dict(stacks_complete=True, stacks=list(items))})
    return InventoryModel.view(state, catalog=ItemCatalog({BLADE.form_id: BLADE}))


GEAR = dict(
    id="FF000012",
    ft=33,
    slot="weapon",
    name="Moonlight",
    weight=3,
    gold_value=100,
    skill="Blade",
    rating=10,
    enchanted=True,
    max_health=100,
    max_charge=50,
    count=1,
)


def test_player_enchantment_competes_by_stack_and_charge():
    equipped = dict(id=BLADE.form_id, count=1)
    main, ghost, empty, broken = runtime(equipped, GEAR, dict(GEAR, charge=0), dict(GEAR, health=0))
    assert main.role == "best(Blade)" and ghost.role == "ghosts"
    assert ghost.record.ghost_capable and ghost.record.form_type == "WEAP"
    assert ghost.record.name == "Moonlight" and ghost.value > empty.value
    assert empty.to_sell and broken.to_sell  # nor would they be the best once filled or mended
    assert (ghost.stack_index, empty.stack_index, broken.stack_index) == (0, 1, 2)
    best, other = runtime(dict(GEAR, rating=40, charge=20, health=80), equipped)
    assert best.role == "best(Blade)" and best.to_repair and best.to_recharge
    assert other.to_sell


@pytest.mark.parametrize("missing", ["slot", "weight", "gold_value", "rating"])
def test_partial_dynamic_traits_cannot_authorize_disposal(missing):
    incomplete = GEAR.copy()
    del incomplete[missing]
    row = runtime(incomplete)[0]
    assert row.record is None and row.role == "quest" and not row.to_sell and not row.to_drop


def test_runtime_armor_protection_and_catalog_priority():
    armor = dict(GEAR, ft=20, slot="torso", skill="Light Armor")
    best, spare = runtime(armor, dict(armor, rating=1))
    assert best.record.form_type == "ARMO" and best.role == "best(torso)"
    assert spare.to_sell
    protected, unknown, potion, master = runtime(
        dict(armor, quest_item=True),
        dict(GEAR, id="01000002"),
        dict(GEAR, ft=40),
        dict(GEAR, id=BLADE.form_id, rating=10000),
    )
    assert protected.role == unknown.role == "quest"
    assert potion.role == "consumable(1)"
    assert master.record is BLADE
    assert runtime(dict(GEAR, worn=True))[0].role == "worn"
    assert runtime(dict(id=GEAR["id"], ft=33))[0].record is None


def test_a_thing_is_judged_by_the_name_a_menu_shows(tmp_path):
    """The labels of a chest or a shop are all there is. The game's own list tells what they are."""
    data = tmp_path / "Data"
    data.mkdir()
    arm = struct.pack("<IffIIIfH", 0, 1.0, 1, 0, 25, 100, 8, 9)
    (data / "Oblivion.esm").write_bytes(plugin() + record(b"WEAP", 0x51, arm))
    session = SimpleNamespace(
        cfg=SimpleNamespace(game_dir=tmp_path), cur={"possessions": {"items_complete": True}})
    pack = holdings.Pack(session)
    found = pack.judge("CAFÉ", 100)
    assert (found.role, found.record.form_id) == ("best(Blade)", "00000051")
    assert pack.judge("Café", 0).role != "best(Blade)" and pack.judge("Clay Pot") is None
    assert pack.judge("Novice Alembic").role == "best(apparatus_alembic)"
