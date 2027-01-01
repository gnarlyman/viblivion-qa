"""Mesh files with something that moves in them, and the doors among the solid things (AI-688)."""

import struct
from pathlib import Path

import numpy as np
import pytest

from tests.test_play_navgrid_interior import _grup, _rec, _sub
from tests.test_play_solid import _mesh, _text
from vibqa.play import nif, nifmoves, solid

WORDS = b"Leaf\0NiTransformController\0"


def _file(*blocks):
    kinds = sorted({kind for kind, _ in blocks})
    head = b"Gamebryo File Format, Version 20.0.0.5\n" + struct.pack("<IBII", 0x14000005, 1, 11, len(blocks))
    head += struct.pack("<I", 11) + b"\x01\x00" * 3
    head += struct.pack("<H", len(kinds)) + b"".join(map(_text, kinds))
    head += struct.pack(f"<{len(blocks)}HI", *(kinds.index(kind) for kind, _ in blocks), 0)
    return head + b"".join(data for _, data in blocks) + struct.pack("<Ii", 1, 0)


def _node(name, x, solid_at=-1, children=(), controller=-1):
    turn = (1.0, 0, 0, 0, 1, 0, 0, 0, 1)
    own = struct.pack("<IiH3f9ffIi", 0, controller, 0, x, 0, 0, *turn, 1.0, 0, solid_at)
    return "NiNode", _text(name) + own + struct.pack(f"<I{len(children)}iI", len(children), *children, 0)


def _body(shape, mass=0.0):
    return "bhkRigidBody", struct.pack("<iB", shape, 1) + bytes(47) + struct.pack(
        "<8f", 0, 0, 0, 0, 0, 0, 0, 1) + bytes(96) + struct.pack("<f", mass) + bytes(44) + struct.pack(
            "<II", 0, 0)


def _gate(*, moves=True, mass=0.0):
    """A frame that stands still, and a leaf that goes up when the gate opens."""
    row = struct.pack("<iiBi5I", 10, -1, 0, 11, 0, 0, 5, 0, 0)
    return _file(
        _node("Root", 0, children=(1, 5), controller=8),
        _node("Frame", 0, 2), ("bhkCollisionObject", struct.pack("<iHi", 1, 1, 3)), _body(4),
        ("bhkBoxShape", struct.pack("<If8x3f4x", 0, 0.1, 1, 1, 1)),
        _node("Leaf", 500, 6), ("bhkCollisionObject", struct.pack("<iHi", 5, 1, 7)), _body(4, mass),
        ("NiControllerManager", bytes(22) + struct.pack("<iBIii", 0, 0, 1, 9, -1)),
        ("NiControllerSequence", _text("Open") + struct.pack("<II", 1, 1) + row + bytes(24)
         + struct.pack("<i", 8) + _text("Root") + struct.pack("<i", 11)),
        ("NiTransformInterpolator", bytes(32) + struct.pack("<i", 12 if moves else -1)),
        ("NiStringPalette", struct.pack("<I", len(WORDS)) + WORDS + struct.pack("<I", len(WORDS))),
        ("NiTransformData", struct.pack("<III4fI", 0, 1, 1, 0.0, 0, 0, 90, 0)))


@pytest.mark.parametrize("moves", [True, False])
def test_what_moves_in_a_mesh_is_not_solid_and_the_rest_is(moves):
    mesh = nif.solid(_gate(moves=moves))
    assert mesh.whole and mesh.corners[:, 0].min() == pytest.approx(-7)
    assert mesh.corners[:, 0].max() == pytest.approx(7 if moves else 507)


@pytest.mark.parametrize("moves", [True, False])
def test_a_gate_with_a_weight_stands_until_it_is_opened_and_loose_things_do_not_count(moves):
    """AI-1192: the Iron Gates of the Ayleids weigh 100, and had no shape at all."""
    at_rest = nif.solid(_gate(moves=moves, mass=100.0), rest=True)
    assert at_rest.corners[:, 0].max() == pytest.approx(507 if moves else 7)
    assert nif.solid(_gate(moves=moves, mass=100.0)).corners[:, 0].max() == pytest.approx(7)


@pytest.mark.parametrize("kind, data", [
    ("NiFloatData", struct.pack("<II", 2, 1) + bytes(16)),
    ("NiFloatData", struct.pack("<II", 1, 2) + bytes(16)),
    ("NiPosData", struct.pack("<II", 2, 3) + bytes(56)),
    ("NiBoolData", struct.pack("<II", 3, 1) + bytes(15)), ("NiColorData", struct.pack("<I", 0)),
    ("NiTransformData", struct.pack("<II", 1, 4) + struct.pack("<II", 1, 1) + bytes(8) + bytes(16)),
    ("NiPSysUpdateCtlr", bytes(26)), ("NiPSysSpawnModifier", _text("Spawn") + bytes(9 + 26)),
    ("NiPSysBoxEmitter", _text("Box") + bytes(9 + 56 + 16)),
    ("NiPSysEmitterCtlr", bytes(26 + 4) + _text("Box") + bytes(4)),
    ("bhkLimitedHingeConstraint", struct.pack("<I", 2) + bytes(8 + 4 + 124)),
])
def test_a_block_that_is_of_no_interest_is_passed_to_its_last_byte(kind, data):
    data = _mesh((70, 35, 14), last=data + struct.pack("<Ii", 1, 0)).replace(_text("NiStrange"), _text(kind))
    assert kind.encode() in nif._BLOCKS and nif.solid(data).whole


def test_every_kind_of_block_has_a_reader():
    assert all(callable(read) for read in nif._BLOCKS.values())
    assert not nifmoves.moving([(b"NiNode", {"scale": 1.0, "name": b""})])


def test_a_door_to_another_place_is_solid_and_one_that_opens_is_not(tmp_path):
    door, stone = 0x10, 0x11
    things = _grup(b"DOOR", 0, _rec(b"DOOR", door, _sub(b"MODL", b"Door.NIF\0"))) + _grup(
        b"STAT", 0, _rec(b"STAT", stone, _sub(b"MODL", b"Stone.NIF\0")))
    spots = [(door, 100.0, _sub(b"XTEL", bytes(28))), (door, 200.0, b""), (stone, 300.0, b"")]
    refs = b"".join(_rec(b"REFR", 0x20 + i, _sub(b"NAME", struct.pack("<I", base)) + leads + _sub(
        b"DATA", struct.pack("<6f", x, 0, 0, 0, 0, 0))) for i, (base, x, leads) in enumerate(spots))
    cell = _grup(b"CELL", 0, _rec(b"CELL", 0x30, b"") + _grup(0x30, 6, _grup(0x30, 9, refs)))
    master = tmp_path / "t.esm"
    master.write_bytes(_rec(b"TES4", 0, _sub(b"HEDR", bytes(12))) + things + cell)
    placed = solid.load(master, tmp_path)
    assert sorted(placed.pose[:, 0].tolist()) == [100.0, 300.0]


def _keyed(*rows, kind=1):
    """A list of keys as the file has it: how many, their kind, and each with its time."""
    head = struct.pack("<II", len(rows), kind) if rows else struct.pack("<I", 0)
    return head + b"".join(struct.pack("<2f", *row) for row in rows)


@pytest.mark.parametrize("rows, kind, goes", [
    ([(0.0, 0.0), (120.0, -0.785)], 1, False),  # the rings of floor in a tower of Oblivion
    ([(0.0, 0.0), (120.0, 0.0)], 1, False),
    ([(0.0, 0.0), (1.5, 1.57)], 1, True),  # a door
    ([(0.0, 0.0), (120.0, 40.0)], 5, True),  # it stands there until it is elsewhere at once
    ([], 1, False),
])
def test_what_turns_too_slowly_to_tell_is_still_the_floor(rows, kind, goes):
    """rt_shara_47 found no way off the ground of the Anguish Keep: its floor was not on the map (AI-698)."""
    data = struct.pack("<II", 1, 4) + _keyed() * 2 + _keyed(*rows, kind=kind) + _keyed() * 2
    reader = nif._Reader(data)
    reader.version = 0x14000005
    keys = nifmoves._turns(reader)
    assert reader.at == len(data) and keys == {"changes": goes}
    mesh = [(b"NiNode", {"name": b"Floor", "scale": 1.0}), (b"NiTransformController", {"moves": 0, "by": 2}),
            (b"NiTransformInterpolator", {"way": 3}), (b"NiTransformData", keys)]
    assert nifmoves.moving(mesh) == ({0} if goes else set())
    mesh[2] = (b"NiTransformInterpolator", {"way": -1})  # nothing that it could go by
    assert nifmoves.moving(mesh) == set()
    mesh[2] = (b"NiPathInterpolator", {})
    assert nifmoves.moving(mesh) == {0}


def test_a_mesh_that_bends_has_no_height_that_the_file_could_tell(monkeypatch):
    shape = {"name": b"Gate", "scale": 1.0, "move": np.zeros(3), "turn": np.eye(3), "data": 1}
    gate = [(b"NiTriShape", shape), (b"NiTriShapeData", {"bound": (0.0, 0.0, -131.0, 484.0)}),
            (b"NiTransformData", {"z_span": 131.0})]
    monkeypatch.setattr(nif, "_raw_bytes", lambda folder, model: b"mesh")
    monkeypatch.setattr(nif, "blocks", lambda data: (gate, None))
    nif.rest_bound.cache_clear()
    assert nif.rest_bound(Path(), "slides.nif") == ((0.0, 0.0, -131.0), 484.0, 131.0)
    gate.append((b"NiGeomMorpherController", {}))  # the game draws its middle elsewhere, shut or open
    assert nif.rest_bound(Path(), "bends.nif") is None
    nif.rest_bound.cache_clear()
    still = [(b"NiTriShape", shape), (b"NiTriShapeData", {"bound": (0.0, 0.0, -131.0, 484.0)})]
    monkeypatch.setattr(nif, "blocks", lambda data: (still, None))
    assert nif.rest_bound(Path(), "stands.nif") is None
    nif.rest_bound.cache_clear()
