"""Paths, floors and land are read from every active game file, as the names and places are."""

import struct

import numpy as np

from tests.test_play_world import _cell, _group, _placed, _rec, _sub
from vibqa.play import esm_names, ground, navgrid, nif, solid

LAND = 0x3C
HOUSE = 0x01000100


def _paths(ref, *points):
    raw = b"".join(struct.pack("<fffB3x", *p, 1) for p in points)
    links = struct.pack("<2h", 1, 0)
    return _rec(b"PGRD", ref, _sub(b"DATA", struct.pack("<H", len(points))) + _sub(b"PGRP", raw)
                + _sub(b"PGRR", links))


def _heights(ref, base):
    return _rec(b"LAND", ref, _sub(b"VHGT", struct.pack("<f", base) + bytes(33 * 33) + b"\0\0\0"))


def _model(kind, ref, name):
    return _rec(kind, ref, _sub(b"MODL", name.encode() + b"\0"))


def _files(folder):
    master, castle = folder / "Oblivion.esm", folder / "Castle.esp"
    master.write_bytes(
        _rec(b"TES4", 0) + _group(0, b"STAT", _model(b"STAT", 0x10, "Stone.nif"))
        + _group(0, b"CELL", _cell(0x50, "Cave", _paths(0x51, (0, 0, 0), (64, 0, 0)),
                                   _placed(0x52, 0x10, (10, 0, 0)), _placed(0x53, 0x10, (20, 0, 0))))
        + _group(0, b"WRLD", _rec(b"WRLD", LAND), _group(1, LAND, _cell(
            0x60, "", _heights(0x61, 10.0), _paths(0x62, (0, 0, 80), (128, 0, 80)), grid=(0, 0)))))
    castle.write_bytes(
        _rec(b"TES4", 0, _sub(b"MAST", master.name.encode() + b"\0"))
        + _group(0, b"DOOR", _model(b"DOOR", 0x01000011, "Castle\\Gate.nif"))
        + _group(0, b"CELL",
                 _group(6, 0x50, _group(9, 0x50, _placed(0x52, 0x10, (99, 0, 0)),
                                        _placed(0x53, 0x10, (20, 0, 0), flags=0x20))),
                 _cell(HOUSE, "Hall", _paths(0x01000101, (5, 0, 0), (69, 0, 0)),
                       _placed(0x01000102, 0x01000011, (7, 0, 0)),
                       _placed(0x01000103, 0x01000011, (8, 0, 0), link=0x01000102)))
        + _group(0, b"WRLD", _group(1, LAND, _group(6, 0x60, _group(9, 0x60, _heights(0x61, 30.0))))))
    return master, castle


def test_an_add_on_changes_the_paths_the_floors_and_the_land(tmp_path):
    master, castle = _files(tmp_path)
    cache = tmp_path / "cache"
    for plugins, rooms, stones, height in (
            ([], [0x50], [10.0, 20.0], 80.0), ([castle], [0x50, HOUSE], [8.0, 99.0], 240.0)):
        for _ in range(2):  # made, and read again
            files = master, cache, plugins
            nav, placed = navgrid.load(*files), solid.load(*files)
            assert sorted(nav.interiors) == rooms and len(nav.pts) == 2
            assert sorted(placed.pose[:, 0].tolist()) == stones
            assert ground.load(*files).height(LAND, 100.0, 100.0) == height
    assert nav.for_cell(HOUSE).pts == [(5.0, 0.0, 0.0), (69.0, 0.0, 0.0)]
    assert np.array_equal(placed.keys[-1], [HOUSE, solid.NO, solid.NO])
    assert placed.models == ["castle\\gate.nif", "stone.nif"] and placed.folder == tmp_path
    # Each set of files has tables of its own.
    sets = {esm_names.source(master, plugins) for plugins in ([], [castle])}
    assert len(sets) == 2 and all(any(key in f.name for key in sets) for f in cache.iterdir())


def test_the_meshes_of_an_add_on_are_in_an_archive_of_its_own(tmp_path):
    for name, holds in (("Knights.bsa", 0x1B), ("DLCShiveringIsles - Sounds.bsa", 8),
                        ("Oblivion - Meshes.bsa", 0x41), ("DLCFrostcrag.bsa", 1)):
        (tmp_path / name).write_bytes(struct.pack("<4s8I", b"BSA\0", 103, 36, 0, 0, 0, 0, 0, holds))
    (tmp_path / "short.bsa").write_bytes(b"BSA\0")
    assert [p.name for p in nif._archives(tmp_path)] == [*nif.ARCHIVES, "DLCFrostcrag.bsa", "Knights.bsa"]
