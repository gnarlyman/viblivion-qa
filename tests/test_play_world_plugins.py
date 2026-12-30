"""TES4 plugin load order, reference resolution and save-aware actor search."""

import os

import pytest

from tests.test_play_world import _cell, _full, _group, _placed, _rec, _sub
from vibqa.play import esm_names, whereabouts, world


def header(*masters):
    return _rec(b"TES4", 0, b"".join(_sub(b"MAST", m.encode() + b"\0") for m in masters))


def test_prophet_in_anvil_beats_the_book_only_when_enabled(tmp_path):
    master = tmp_path / "Oblivion.esm"
    master.write_bytes(
        header()
        + _group(0, b"BOOK", _rec(b"BOOK", 42, _full("The Prophet Arden-Sul")))
        + _group(0, b"WRLD", _rec(b"WRLD", 0x1C31A, _full("Anvil")),
                 _group(1, 0x1C31A, _cell(0x6104, "", _placed(43, 42, (0, 0, 0)), grid=(0, 0))))
    )
    prophet = 0x010028F5
    knight = tmp_path / "Knights.esp"
    knight.write_bytes(
        header(master.name)
        + _group(0, b"NPC_", _rec(b"NPC_", 0x01000F7D, _full("The Prophet"), flags=0x40000))
        + _group(0, b"WRLD", _group(1, 0x1C31A, _group(6, 0x6104, _group(
            8, 0x6104, _placed(prophet, 0x01000F7D, (555, 10, 0), kind=b"ACHR", flags=0xC00)))))
    )
    # Membership comes from the sandbox, even if a different plugin is enabled on the desktop.
    (tmp_path / "Plugins.txt").write_text("")
    sandbox = tmp_path / "sandbox.txt"
    sandbox.write_text("*KNIGHTS.esp\nKnights.esp\n")
    plugins = esm_names.sandbox_plugins(tmp_path, sandbox)
    assert plugins == [knight]
    assert esm_names.load_index(master, tmp_path).name_of("010028F5", None) is None
    names = esm_names.load_index(master, tmp_path, plugins)
    assert names.name_of("010028F5", None) == names.name_of(None, "01000F7D") == "The Prophet"
    assert names.name_of(None, "0001C31A") == "Anvil"
    atlas = world.load(master, tmp_path, plugins)
    query = ("The Prophet", "00006104", [0, 0, 0])
    assert [hit["type"] for hit in atlas.search(*query)] == ["BOOK"]
    enabled = whereabouts.Place(0x1C31A, (550, 10, 0), 0x408, False)
    hits = atlas.search(*query, where=lambda ref: enabled if ref == prophet else None)
    assert [h["name"] for h in hits] == ["The Prophet", "The Prophet Arden-Sul"]
    assert hits[0]["at_save"] == "010028F5"
    assert hits[0]["cell"] == "00006104"
    assert world.load(master, tmp_path, plugins).person(prophet) == ("The Prophet", "Anvil")
    assert world.load(master, tmp_path, []).person(prophet) is None


def test_cross_plugin_cells_teleport_overrides_and_cache_identity(tmp_path):
    master = tmp_path / "Oblivion.esm"
    master.write_bytes(header() + _group(0, b"DOOR", _rec(b"DOOR", 11, _full("Old Door"))))
    gap = tmp_path / "Other.esp"
    gap.write_bytes(header(master.name))
    rooms = tmp_path / "Rooms.esp"
    rooms.write_bytes(
        header(master.name)
        + _group(0, b"DOOR", _rec(b"DOOR", 11, _full("Orrery Door")))
        + _group(0, b"CELL", _cell(0x01000100, "Arcane University"),
                 _cell(0x01000200, "The Orrery"))
    )
    doors = tmp_path / "Doors.esp"
    doors.write_bytes(
        header(master.name, rooms.name)
        + _group(0, b"CELL",
                 _group(6, 0x01000100, _placed(0x02000021, 11, (2, 3, 4), link=0x02000022)),
                 _group(6, 0x01000200, _placed(0x02000022, 11, (5, 6, 7), link=0x02000021)))
    )
    order = [gap, rooms, doors]
    for plugins, ref, dest in [
        (order, "03000021", "02000200"), ([rooms, doors, gap], "02000021", "01000200")
    ]:
        index = esm_names.load_index(master, tmp_path, plugins)
        assert index.name_of(ref, None) == "Orrery Door to The Orrery"
        assert world.load(master, tmp_path, plugins).door_destination(ref) == dest
    old = rooms.stat().st_mtime_ns
    rooms.write_bytes(rooms.read_bytes().replace(b"Orrery Door", b"Golden Door"))
    os.utime(rooms, ns=(old, old + 2_000_000_000))
    assert esm_names.load_index(master, tmp_path, order).names["0000000B"] == "Golden Door"
    assert world.load(master, tmp_path, order).search("Golden Door", "02000100", [0, 0, 0])
    with pytest.raises(ValueError, match="master"):
        esm_names.load_index(master, tmp_path, [doors, rooms])
    removed = tmp_path / "Remove.esp"
    removed.write_bytes(header(master.name) + _group(0, b"DOOR", _rec(b"DOOR", 11, flags=0x20)))
    assert "0000000B" not in esm_names.load_index(master, tmp_path, [*order, removed]).names
    assert not world.load(master, tmp_path, [*order, removed]).search("Golden Door", "02000100", [0, 0, 0])
