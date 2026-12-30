"""The game's data as the active files leave it (AI-959)."""

from __future__ import annotations

import struct
from pathlib import Path

import pytest

from vibqa.play import commerce, contents, magic
from vibqa.play import esm_names as E

MASTER = Path("C:/Program Files (x86)/Steam/steamapps/common/Oblivion/Data/Oblivion.esm")


def _sub(kind, raw):
    return struct.pack("<4sH", kind, len(raw)) + raw


def _rec(kind, fid, *subs, flags=0):
    data = b"".join(_sub(k, v) for k, v in subs)
    return struct.pack("<4sIII4x", kind, len(data), flags, fid) + data


def _group(label, *records, kind=0):
    data = b"".join(records)
    return struct.pack("<4sI4sI4x", b"GRUP", 20 + len(data), label, kind) + data


def _id(form):
    return struct.pack("<I", form)


@pytest.fixture
def files(tmp_path):
    (tmp_path / "Oblivion.esm").write_bytes(
        _rec(b"TES4", 0)
        + _group(b"MISC", _rec(b"MISC", 1, (b"FULL", b"Cup\0")), _rec(b"MISC", 2, (b"FULL", b"Old\0")),
                 _rec(b"MISC", 3, (b"FULL", b"Gone\0"))))
    (tmp_path / "First.esp").write_bytes(
        _rec(b"TES4", 0, (b"MAST", b"Oblivion.esm\0")) + _group(b"MISC", _rec(b"MISC", 0x01000009)))
    # Its own forms are 01 in the file, and 02 in the game, where First.esp comes before it.
    (tmp_path / "Second.esp").write_bytes(
        _rec(b"TES4", 0, (b"MAST", b"Oblivion.esm\0"))
        + _group(b"MISC", _rec(b"MISC", 2, (b"FULL", b"New\0")), _rec(b"MISC", 3, flags=E.DELETED),
                 _rec(b"MISC", 0x01000005, (b"FULL", b"Relic\0"), flags=commerce.QUEST_ITEM))
        + _group(b"ARMO", _rec(b"ARMO", 0x01000006, (b"ENAM", _id(0x01000007)), (b"SCRI", _id(4))))
        + _group(b"CREA", _rec(b"CREA", 0x01000010, (b"ENAM", _id(0x01000007))))
        + _group(b"FLOR", _rec(b"FLOR", 0x01000008, (b"PFIG", _id(0x01000005))))
        + _group(b"SPEL", _rec(b"SPEL", 0x0100000A, (b"SCIT", _id(0x0100000B) + bytes(12))))
        + _group(b"LVLI", _rec(
            b"LVLI", 0x0100000C, (b"LVLO", struct.pack("<h2xIh2x", 1, 0x01000005, 1)),
            (b"LVLO", struct.pack("<hIh", 1, 0x01000006, 1))))
        + _group(b"CONT", _rec(b"CONT", 0x0100000D, (b"CNTO", struct.pack("<Ii", 0x0100000C, 1))))
        + _group(b"CELL", _group(b"\0" * 4, _group(b"\0" * 4, _rec(b"CELL", 0x0100000E), _group(
            _id(0x0100000E), _group(_id(0x0100000E), _rec(
                b"REFR", 0x0100000F, (b"NAME", _id(0x0100000D)), (b"XGLB", _id(0x01000001))),
                kind=9), kind=6), kind=3), kind=2)))
    return tmp_path / "Oblivion.esm", ["First.esp", "Second.esp"]


def _read(files, *kinds, **more):
    paths, _ = E.active(*files)
    return {form: dict(E._subrecords(data)) for _, form, data in E.records(paths, set(kinds), **more)}


def test_a_form_is_what_the_last_file_makes_of_it(files):
    found = _read(files, b"MISC")
    assert {form: subs.get(b"FULL") for form, subs in found.items()} == {
        1: b"Cup\0", 2: b"New\0", 0x01000009: None, 0x02000005: b"Relic\0"}  # 3 is deleted
    assert set(_read(files, b"MISC", flag=commerce.QUEST_ITEM)) == {0x02000005}


def test_without_a_list_only_the_master_counts(files, monkeypatch):
    monkeypatch.setattr(E, "load_order", lambda *_: pytest.fail("looked for what is active on this machine"))
    assert E.active(files[0])[0] == (files[0],)
    assert set(_read((files[0], None), b"MISC")) == {1, 2, 3}


def test_the_ids_inside_are_those_of_the_running_game(files):
    armor = _read(files, b"ARMO")[0x02000006]
    assert armor[b"ENAM"] == _id(0x02000007) and armor[b"SCRI"] == _id(4)
    assert _read(files, b"CREA")[0x02000010][b"ENAM"] == _id(0x01000007)  # another field of that name
    assert _read(files, b"FLOR")[0x02000008][b"PFIG"] == _id(0x02000005)
    assert _read(files, b"SPEL")[0x0200000A][b"SCIT"][:4] == _id(0x0200000B)
    paths, _ = E.active(*files)
    (data,) = (data for _, _, data in E.records(paths, {b"LVLI"}))
    assert [raw for _, raw in E._subrecords(data)] == [
        struct.pack("<h2xIh2x", 1, 0x02000005, 1), struct.pack("<hIh", 1, 0x02000006, 1)]
    assert contents.load(*files)["0200000D"] == {"02000005"}  # through the list


def test_what_stands_in_the_cells_is_read_too(files):
    paths, _ = E.active(*files)
    rows = {ref: (kind, cell, dict(E._subrecords(read())))
            for kind, _, ref, _, cell, read in E.placed(paths, {b"CELL", b"REFR"})}
    assert rows[0x0200000E][0] == b"CELL"
    assert rows[0x0200000F] == (b"REFR", 0x0200000E, {b"NAME": _id(0x0200000D), b"XGLB": _id(0x02000001)})
    assert not list(E.placed(paths, {b"ACHR"}))


def test_a_kind_whose_ids_are_not_translated_is_refused(files):
    with pytest.raises(ValueError, match="QUST"):
        _read(files, b"QUST")


@pytest.mark.skipif(not MASTER.with_name("Knights.esp").is_file(), reason="needs the game")
def test_the_relics_of_the_crusader_are_known():
    files = MASTER, ["Knights.esp"]
    assert commerce.weights(*files)["01000EBB"] > 0 and "01000EBB" not in commerce.weights(MASTER)
    assert magic.catalog(*files).describe("01000E25")["name"] == "Lay Hands"
    old, new = contents.load(MASTER), contents.load(*files)
    assert old.keys() < new.keys()
