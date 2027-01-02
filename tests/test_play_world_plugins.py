"""TES4 plugin load order, reference resolution and save-aware actor search."""

import os
import struct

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


def test_what_a_container_surely_holds(tmp_path):
    """The wine of "A Venerable Vintage", with chests of an add-on. What a list gives, what a merchant
    sells and what is only there later is not sure."""
    def chest(ref, *holds, flags=0):
        body = _full("Wooden Chest") + _sub(b"DATA", struct.pack("<Bf", flags, 0.0))
        return _rec(b"CONT", ref, body + b"".join(_sub(b"CNTO", struct.pack("<Ii", *row)) for row in holds))

    def lot(ref, *gives, nothing=0):
        return _rec(b"LVLI", ref, _sub(b"LVLD", bytes([nothing])) + b"".join(
            _sub(b"LVLO", struct.pack("<h2xIh2x", level, thing, 1)) for level, thing in gives))

    master = tmp_path / "Oblivion.esm"
    master.write_bytes(
        header()
        + _group(0, b"ALCH", _rec(b"ALCH", 24, _full("Shadowbanish Wine")), _rec(b"ALCH", 21, _full("Ale")))
        + _group(0, b"ARMO", _rec(b"ARMO", 25, _full("Crown of Lindai")), _rec(
            b"ARMO", 26, _full("Crown of Lindai")), *(_rec(
                b"ARMO", form, _full("Crown of Nenalata"), flags=0x400) for form in (35, 36)))
        + _group(0, b"LVLI", lot(22, (1, 21), nothing=50), lot(27, (1, 25), (5, 26)), lot(28, (5, 24)),
                 lot(29, (1, 21), (5, 24)), lot(34, (1, 35), (5, 36)))
        + _group(0, b"NPC_", _rec(b"NPC_", 23, _full("Nerussa")))
        + _group(0, b"CONT", chest(30, (24, 2), (22, 1), flags=2), chest(31, (21, 5)),
                 chest(32, (27, 1), (28, 1), (29, 1)), chest(33, (34, 1), (21, 2)))
        + _group(0, b"CELL", _cell(
            100, "Fort Irony", _placed(40, 30, (100, 0, 0)), _placed(41, 31, (0, 0, 0)),
            _placed(42, 30, (0, 0, 0), flags=0x800), _placed(45, 32, (0, 0, 0)),
            _placed(46, 33, (0, 0, 0), flags=0x800),
            _placed(43, 23, (0, 0, 0), kind=b"ACHR", extra=_sub(b"XMRC", struct.pack("<I", 41)))),
            _cell(101, "Test Cell", _placed(44, 30, (0, 0, 0)))))
    plugin = tmp_path / "Castle.esp"
    plugin.write_bytes(
        header(master.name)
        + _group(0, b"ALCH", _rec(b"ALCH", 0x01000020, _full("Castle Brandy")))
        + _group(0, b"CONT", chest(0x01000030, (24, 1), (0x01000020, 3)))
        + _group(0, b"CELL", _group(6, 100, _group(
            8, 100, _placed(0x01000040, 0x01000030, (50, 0, 0))))))
    atlas = world.load(master, tmp_path, [plugin])
    here = "00000064", [0.0, 0.0, 0.0], 8
    wine = atlas.holding("shadowbanish wine", *here)
    # The test cell has no door.
    assert [(r["ref"], r["how_many"], r["has"]) for r in wine] == [
        ("01000040", 1, "Shadowbanish Wine"), ("00000028", 2, "Shadowbanish Wine")]
    assert wine[1]["cell_name"] == "Fort Irony" and atlas.holding("ale", *here) == []
    assert [r["how_many"] for r in atlas.holding("Castle Brandy", *here)] == [3]
    # Another crown for each range of levels, and always one of them.
    assert [(r["ref"], r["how_many"]) for r in atlas.holding("Crown of Lindai", *here)] == [("0000002D", 1)]
    # A chest that is switched off comes with a quest, when it has a quest's thing in it. Only that is sure.
    assert [(r["ref"], r["there"]) for r in atlas.holding("Crown of Nenalata", *here)] == [
        ("0000002E", "only once its quest has got that far")]
    assert "0000002E" not in {r["ref"] for r in atlas.search("Wooden Chest", *here) if "there" not in r}
    asked = []
    atlas.holding("shadowbanish wine", *here, lambda *about: asked.append(about))
    assert ("00000028", "00000064", True) in asked and ("01000040", "00000064", False) in asked
    alone = world.load(master, tmp_path, [])
    assert atlas.files == world.load(master, tmp_path, [plugin]).files != alone.files
    assert len(alone.holding("shadowbanish wine", *here)) == 1
