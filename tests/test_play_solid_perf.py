"""Parity tests for NIF static/moving deduplication and solid.around vectorized culling."""

from __future__ import annotations

import math
import struct
from pathlib import Path

import numpy as np

from vibqa.play import nif, solid


def _text(s: str) -> bytes:
    return struct.pack("<I", len(s)) + s.encode()


def _box_nif(size: tuple[float, float, float], *, layer: int = 1, mass: float = 0.0,
             named: str = "Rock") -> bytes:
    kinds = ["NiNode", "bhkCollisionObject", "bhkRigidBody", "bhkBoxShape"]
    head = b"Gamebryo File Format, Version 20.0.0.5\n" + struct.pack("<IBII", 0x14000005, 1, 11, len(kinds))
    head += struct.pack("<I", 11) + b"\x01\x00" * 3 + struct.pack("<H", len(kinds))
    head += b"".join(map(_text, kinds)) + struct.pack(f"<{len(kinds)}HI", *range(len(kinds)), 0)
    turn = (1.0, 0, 0, 0, 1, 0, 0, 0, 1)
    node = _text(named) + struct.pack("<IiH3f9ffIiII", 0, -1, 0, 0, 0, 10.0, *turn, 1.0, 0, 1, 0, 0)
    body = struct.pack("<iB", 3, layer) + bytes(47) + struct.pack("<8f", 0, 0, 0, 0, 0, 0, 0, 1) + bytes(96)
    body += struct.pack("<f", mass) + bytes(44) + struct.pack("<II", 0, 0)
    box = struct.pack("<If8x3f4x", 0, 0.1, *(v / 7.0 for v in size))
    return head + node + struct.pack("<iHi", 0, 1, 2) + body + box + struct.pack("<Ii", 1, 0)


def _reference_around(placed: solid.Placed, space: int | None, cell: int, x: float, y: float, reach: float,
                      low: float, high: float, rest: bool = False) -> np.ndarray:
    solid._KNOWN[id(placed)] = placed
    filed = solid._filed(id(placed))
    if space is None:
        keys = [(cell, solid.NO, solid.NO)]
    else:
        wide = reach + solid.FAR
        keys = [(space, i, j)
                for i in range(math.floor((x - wide) / solid.CELL), math.floor((x + wide) / solid.CELL) + 1)
                for j in range(math.floor((y - wide) / solid.CELL), math.floor((y + wide) / solid.CELL) + 1)]
    out = [np.zeros((0, 3, 3), np.float32)]
    lower, upper = np.array([x - reach, y - reach, low]), np.array([x + reach, y + reach, high])
    for key in keys:
        a, b = filed.get(key, (0, 0))
        for n in range(a, b):
            mesh = nif.of(placed.folder, placed.models[placed.model[n]], rest)
            if mesh is None or not mesh.whole or not len(mesh.faces):
                continue
            pose = placed.pose[n]
            wide = float(np.abs(mesh.corners).max()) * 1.74 * pose[6]
            if np.any(pose[:3] + wide < lower) or np.any(pose[:3] - wide > upper):
                continue
            spots = mesh.corners @ (solid._turn(*pose[3:6]).T * pose[6]).astype(np.float32) + pose[:3]
            faces = spots[mesh.faces]
            keep = np.all(faces.max(1) >= lower, 1) & np.all(faces.min(1) <= upper, 1)
            if keep.any():
                out.append(faces[keep])
    return np.concatenate(out)


def test_nif_of_shares_static_mesh_and_separates_moving_mesh(monkeypatch, tmp_path: Path):
    static_bytes = _box_nif((70, 35, 14))
    moving_bytes = _box_nif((50, 25, 10), named="DoorLeaf")
    payloads = {
        "static/rock.nif": static_bytes,
        "moving/gate.nif": moving_bytes,
    }
    calls: list[str] = []

    def fake_raw(_folder: Path, model: str) -> bytes | None:
        calls.append(model)
        return payloads.get(model)

    def fake_moving(all_of):
        return (
            {0}
            if any(kind == b"NiNode" and b"DoorLeaf" in body.get("raw", b"") for kind, body in all_of)
            else set()
        )

    monkeypatch.setattr(nif, "_raw_bytes", fake_raw)
    monkeypatch.setattr(
        nif.nifmoves,
        "moving",
        lambda _all_of: {0} if calls and calls[-1] == "moving/gate.nif" else set(),
    )
    nif._mesh_pair.cache_clear()
    try:
        live_static = nif.of(tmp_path, "static/rock.nif", rest=False)
        rest_static = nif.of(tmp_path, "static/rock.nif", rest=True)
        assert live_static is not None and live_static is rest_static
        assert calls == ["static/rock.nif"]

        live_moving = nif.of(tmp_path, "moving/gate.nif", rest=False)
        rest_moving = nif.of(tmp_path, "moving/gate.nif", rest=True)
        assert live_moving is not None and rest_moving is not None
        assert live_moving is not rest_moving
        assert len(live_moving.faces) == 0 and len(rest_moving.faces) == 12
        assert calls == ["static/rock.nif", "moving/gate.nif"]
    finally:
        nif._mesh_pair.cache_clear()


def test_solid_around_extents_cull_matches_reference_cold_and_warm(monkeypatch, tmp_path: Path):
    static_mesh = nif.solid(_box_nif((70, 35, 14)))
    empty_mesh = nif.solid(_box_nif((50, 50, 50), mass=10.0))
    meshes = {"rock.nif": static_mesh, "crate.nif": empty_mesh}
    monkeypatch.setattr(nif, "of", lambda _folder, model, _rest=False: meshes.get(model))

    # Mix hit, miss, missing, and empty-slice (ext==0) models across two exterior grid cells.
    models = ["rock.nif", "crate.nif", "missing.nif"]
    keys = np.array([
        [0x3C, 0, 0],
        [0x3C, 0, 0],
        [0x3C, 0, 0],
        [0x3C, 0, 0],
        [0x3C, 1, 1],
    ], dtype=np.int64)
    model_idx = np.array([0, 0, 1, 2, 0], dtype=np.int32)
    poses = np.array([
        [0.0, 0.0, 0.0, 0.0, 0.0, 0.25, 1.0],
        [400.0, 400.0, 10.0, 0.1, 0.2, 0.5, 1.5],
        [50.0, 20.0, 0.0, 0.0, 0.0, 0.0, 1.0],
        [10.0, 10.0, 0.0, 0.0, 0.0, 0.0, 1.0],
        [5000.0, 5000.0, 0.0, 0.0, 0.0, 0.0, 1.0],
    ], dtype=np.float32)
    placed = solid.Placed(models, keys, model_idx, poses, tmp_path)

    solid._filed.cache_clear()
    solid._extents.cache_clear()
    try:
        ref = _reference_around(placed, 0x3C, 0x3C, 0.0, 0.0, 600.0, -500.0, 500.0, rest=False)
        cold = solid.around(placed, 0x3C, 0x3C, 0.0, 0.0, 600.0, -500.0, 500.0, rest=False)
        warm = solid.around(placed, 0x3C, 0x3C, 0.0, 0.0, 600.0, -500.0, 500.0, rest=False)
        assert np.array_equal(cold, ref)
        assert np.array_equal(warm, ref)
        ext = solid._extents(id(placed))
        assert ext[0, 0] > 0.0
        assert ext[1, 0] == 0.0
        assert ext[2, 0] == 0.0
        # Calling with rest=True still populates slot 1 independently.
        warm_rest = solid.around(placed, 0x3C, 0x3C, 0.0, 0.0, 600.0, -500.0, 500.0, rest=True)
        assert np.array_equal(warm_rest, ref)
        assert ext[0, 1] > 0.0
    finally:
        solid._KNOWN.pop(id(placed), None)
        solid._filed.cache_clear()
        solid._extents.cache_clear()


def test_surfaces_floors_vectorized_grouping_matches_loop_across_multi_story_columns():
    def quad(z: float) -> list[list[list[float]]]:
        pts = [(-120.0, -120.0, z), (120.0, -120.0, z), (120.0, 120.0, z), (-120.0, 120.0, z)]
        return [[pts[0], pts[1], pts[2]], [pts[0], pts[2], pts[3]]]

    faces = np.array(quad(0.0) + quad(260.0) + quad(540.0), dtype=float)
    surf = solid.Surfaces(faces, 0.0, 0.0, 100.0)
    assert surf.floors
    for _col, hs in surf.floors.items():
        assert len(hs) == 3
        assert hs == sorted(hs)
        assert np.allclose(hs, [0.0, 260.0, 540.0], atol=1e-3)
    assert np.allclose(surf.heights(0.0, 0.0), [0.0, 260.0, 540.0], atol=1e-3)
