"""Actor tables follow the session load order, including links within plugin records."""

import struct
from types import SimpleNamespace

import pytest
from test_play_active_files import MASTER, _group, _id, _rec

from vibqa.play import affiliations, bestiary, bodies, foes, immunity, keeper, partner, poisons
from vibqa.play import esm_names as E
from vibqa.play.session import PlaySession


@pytest.fixture
def active(tmp_path):
    data = tmp_path / "Data"
    data.mkdir()
    master = data / "Oblivion.esm"
    master.write_bytes(_rec(b"TES4", 0) + _group(b"NPC_", _rec(b"NPC_", 1, (b"FULL", b"Old"))))
    header = _rec(b"TES4", 0, (b"MAST", b"Oblivion.esm\0"))
    (data / "First.esp").write_bytes(header)
    # Local 01 becomes runtime 02. The faction reaction still points to a master form.
    (data / "Actors.esp").write_bytes(
        header
        + _group(b"FACT", _rec(b"FACT", 0x01000001, (b"DATA", b"\x02"),
                               (b"XNAM", struct.pack("<Ii", foes._PLAYER_FACTION, -20))))
        + _group(b"NPC_", _rec(b"NPC_", 1, (b"FULL", b"New")),
                 _rec(b"NPC_", 0x01000002, (b"EDID", b"CampBandit"), (b"SNAM", _id(0x01000001) + bytes(4)),
                      (b"RNAM", _id(0x01000003)), (b"AIDT", bytes([90, 50])), (b"DATA", bytes(31) + b"\x28"),
                      (b"SPLO", _id(0x01000004)), (b"INAM", _id(0x01000008))))
        + _group(b"RACE", _rec(b"RACE", 0x01000003, (b"SPLO", _id(0x01000005)),
                               (b"DATA", struct.pack("<16xff", 1., 1.1))))
        + _group(b"SPEL", _rec(b"SPEL", 0x01000004, (b"SPIT", _id(4)),
                               (b"EFIT", b"RSNW" + _id(100) + bytes(12)),
                               (b"EFIT", b"RSPO" + _id(100) + bytes(12))),
                 _rec(b"SPEL", 0x01000006, (b"FULL", b"Summon pet"), (b"SPIT", struct.pack("<III", 0, 7, 1)),
                      (b"EFIT", b"ZPET" + bytes(8) + _id(30) + bytes(4))))
        + _group(b"LVSP", _rec(b"LVSP", 0x01000005, (b"LVLO", struct.pack("<HIH", 1, 0x01000006, 1))))
        + _group(b"MGEF", _rec(b"MGEF", 0x01000007, (b"EDID", b"ZPET"),
                               (b"DATA", bytes(8) + _id(0x01000008))))
        + _group(b"CREA", _rec(b"CREA", 0x01000008, (b"FULL", b"Pet"), (b"MODL", b"Pet\\skeleton.nif"),
                               (b"DATA", struct.pack("<6xHHH", 20, 0, 2)), (b"ZNAM", _id(0x01000002))))
        + _group(b"LVLC", _rec(b"LVLC", 0x01000009, (b"LVLO", struct.pack("<H2xI", 1, 0x01000002))))
        + _group(b"CELL", _group(_id(0x0100000A), _rec(
            b"REFR", 0x0100000B, (b"NAME", _id(0x01000009))), kind=9)))
    return master, ["First.esp", "Actors.esp"]


def test_actor_tables_use_runtime_forms(active, monkeypatch):
    master, plugins = active
    assert affiliations.evil(*active) == {0x02000001}
    assert keeper.outlaws(*active) == {"02000002": {0x02000001}}
    assert foes.tempers(*active) == {"02000002": (90, 10, 50)}
    assert foes.enemies(*active) == {"02000002"}
    assert foes.load(*active) == {0x0200000A: {"Bandit": 1}}
    assert immunity.load(*active) == poisons.load(*active).proof == {"02000002"}
    book = bestiary.load(*active)
    assert book.actors[1][0] == "New"
    assert book.actors[0x02000002][3] == (0x02000004, 0x02000005)
    assert book.known(0x02000005, 1) == {0x02000006}
    assert book.lasting == {"02000008": 30}
    assert partner.load(*active)["02000006"].creature == "Pet"
    monkeypatch.setattr(bodies, "boxes", lambda _: {r"meshes\pet": (30, 20)})
    assert bodies.load(*active) == {"02000008": (30, 20)}
    session = SimpleNamespace(cfg=SimpleNamespace(game_dir=master.parent.parent), plugins=plugins)
    monkeypatch.setattr(affiliations, "_identity", lambda _: ("02000003", "female"))
    assert PlaySession._eyes(session, master) == round(1.1 * bodies.CAMERA, 1)
    assert bodies.eyes(master, "02000003", "female") is None


def test_order_and_file_changes_invalidate_actor_tables(active):
    master, plugins = active
    assert bestiary.load(master).actors[1][0] == "Old"
    assert not foes.load(master)
    assert foes.enemies(master, plugins) == {"02000002"}
    assert foes.enemies(master, plugins[::-1]) == {"01000002"}
    addon = master.with_name("Actors.esp")
    addon.write_bytes(_rec(b"TES4", 0, (b"MAST", b"Oblivion.esm\0"))
                      + _group(b"NPC_", _rec(b"NPC_", 1, flags=E.DELETED)))
    assert not foes.enemies(*active)
    assert not bestiary.load(*active).actors


@pytest.mark.parametrize(("kind", "tag"), [
    (b"NPC_", b"SNAM"), (b"CREA", b"SNAM"), (b"FACT", b"XNAM"), (b"NPC_", b"RNAM"),
    (b"NPC_", b"INAM"), (b"CREA", b"INAM"), (b"CREA", b"ZNAM"),
])
def test_actor_links_are_specific_to_their_record_type(kind, tag):
    source = _rec(kind, 1, (tag, _id(0x01000011) + _id(0x01000022)))[20:]
    assert E._remap_body(kind, source, (0, 3))[6:] == _id(0x03000011) + _id(0x01000022)
    assert E._remap_body(b"BOOK", source, (0, 3)) == source


def test_other_magic_effect_values_are_not_creature_ids():
    raw = _rec(b"MGEF", 1, (b"EDID", b"DGHE"), (b"DATA", bytes(8) + _id(0xFFFFFFFF)))[20:]
    assert E._remap_body(b"MGEF", raw, (0, 3)) == raw


@pytest.mark.skipif(not MASTER.with_name("Knights.esp").is_file(), reason="needs Knights of the Nine")
def test_knights_of_the_nine_resistances():
    files = MASTER, ["Knights.esp"]
    book = bestiary.load(*files)
    assert book.actors[0x01000F96][0] == "Lord Berich Vlindrel"
    assert "01000F96" in immunity.load(*files)
    assert "01000F7C" in poisons.load(*files).proof
    assert 0x01000F96 not in bestiary.load(MASTER).actors
