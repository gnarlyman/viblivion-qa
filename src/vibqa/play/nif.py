"""The solid shapes in the game's mesh files: what a character walks on and bumps into (AI-648).

The path data knows where people walk and `ground` knows the land. Neither knows the rocks on it. The shapes
are read as the engine's collision has them, not as they look: a bush has none.

These files name the type of each block but not its size, so every type in between has to be known.
`Mesh.whole` says that the reader came out exactly at the end of the file.
"""

from __future__ import annotations

import mmap
import struct
import zlib
from collections.abc import Callable, Container
from functools import cache, lru_cache
from pathlib import Path
from typing import Any, NamedTuple

import numpy as np

from vibqa.play import nifmoves

ARCHIVES = ("Oblivion - Meshes.bsa", "DLCShiveringIsles - Meshes.bsa")  # those of the add-ons come after them
_MESHES = 1  # what is in an archive
HAVOK = 7.0  # units of the game in one of the physics engine
_PACKED = 0x40000000
# Layers that stop nobody: triggers, what is not collidable, clouds, water, stars and the like.
THROUGH = frozenset({12, 15, 19, 20, 22, 23, 24, 25, 26, 27})


class Mesh(NamedTuple):
    corners: np.ndarray  # (n, 3)
    faces: np.ndarray  # (m, 3) of corners
    whole: bool


NOTHING = Mesh(np.zeros((0, 3), np.float32), np.zeros((0, 3), np.int32), True)


class _Reader:
    def __init__(self, data: bytes) -> None:
        self.data, self.at = data, 0
        self.version = self.user2 = 0

    def take(self, form: str) -> tuple[Any, ...]:
        out = struct.unpack_from("<" + form, self.data, self.at)
        self.at += struct.calcsize("<" + form)
        return out

    def one(self, form: str) -> Any:
        return self.take(form)[0]

    def skip(self, n: int) -> None:
        if n < 0 or self.at + n > len(self.data):
            raise ValueError("past the end")
        self.at += n

    def array(self, kind: Any, n: int, wide: int = 1) -> np.ndarray:
        kind = np.dtype(kind)
        start = self.at
        self.skip(kind.itemsize * n * wide)
        out = np.frombuffer(self.data, kind, n * wide, start)
        return out.reshape(n, wide) if wide > 1 else out

    def text(self) -> bytes:
        n = self.one("I")
        self.skip(n)
        return self.data[self.at - n:self.at]

    def refs(self) -> list[int]:
        n = self.one("I")
        if n > 100_000:
            raise ValueError("not a list")
        return list(self.take(f"{n}i"))


def _named(r: _Reader) -> dict[str, Any]:
    name = r.text()
    extra = r.refs()
    return {"name": name, "extra": extra, "controller": r.one("i")}


def _placed(r: _Reader) -> dict[str, Any]:
    out = _named(r)
    r.skip(2)
    out["move"] = np.array(r.take("3f"))
    out["turn"] = np.array(r.take("9f")).reshape(3, 3)
    out["scale"] = r.one("f")
    r.refs()
    out["solid"] = r.one("i")
    return out


def _node(r: _Reader) -> dict[str, Any]:
    out = _placed(r)
    out["children"] = r.refs()
    r.refs()
    return out


def _geometry(r: _Reader) -> dict[str, Any]:
    out = _placed(r)
    out["data"], _ = r.take("ii")
    if r.one("B"):
        r.text()
        r.skip(4)
    return out


def _points(r: _Reader, tail: bool = True) -> tuple[np.ndarray, int, tuple[float, float, float, float]]:
    if r.version >= 0x0A010072:
        r.skip(4)
    n = r.one("H")
    if r.version >= 0x0A010000:
        r.skip(2)
    corners = r.array("<f4", n, 3) if r.one("B") else np.zeros((0, 3), "<f4")
    flags = r.one("H")
    if r.one("B"):
        r.skip(12 * n)
        if flags & 0xF000 and r.version >= 0x0A010000:
            r.skip(24 * n)
    bound = r.take("4f")
    if r.one("B"):
        r.skip(16 * n)
    r.skip(8 * n * (flags & 63) + 2)
    if r.version >= 0x14000004:
        r.skip(4)
    return corners, r.one("H") if tail else 0, bound


def _grains(r: _Reader) -> int:
    """The points of a cloud of sparks: how many it has room for."""
    at = r.at + (4 if r.version >= 0x0A010072 else 0)
    r.at, (n,) = r.at, struct.unpack_from("<H", r.data, at)
    _points(r, tail=False)
    return n


def _shape_data(r: _Reader) -> dict[str, Any]:
    corners, n, bound = _points(r)
    r.skip(4)
    faces = r.array("<u2", n, 3) if r.version < 0x0A000103 or r.one("B") else np.zeros((0, 3), "<u2")
    for _ in range(r.one("H")):
        r.skip(2 * r.one("H"))
    return {"corners": corners, "faces": faces, "bound": bound}


def _strips_data(r: _Reader) -> dict[str, Any]:
    corners, _, bound = _points(r)
    lengths = r.take(f"{r.one('H')}H")
    faces = [np.zeros((0, 3), "<u2")]
    if r.version < 0x0A000103 or r.one("B"):
        for n in lengths:
            strip = r.array("<u2", n)
            if n >= 3:
                rows = np.stack([strip[:-2], strip[1:-1], strip[2:]], 1)
                faces.append(rows[(rows[:, 0] != rows[:, 1]) & (rows[:, 1] != rows[:, 2])
                                  & (rows[:, 0] != rows[:, 2])])
    return {"corners": corners, "faces": np.concatenate(faces), "bound": bound}


def _picture(r: _Reader) -> None:
    r.skip(16)
    if r.version <= 0x0A040001:
        r.skip(4)
    if r.version >= 0x0A010000 and r.one("B"):
        r.skip(32)


def _texturing(r: _Reader) -> dict[str, Any]:
    _named(r)
    if r.version <= 0x0A000102:
        r.skip(2)
    r.skip(4)
    count = r.one("I")
    for i in range(count):
        if r.one("B"):
            _picture(r)
            if i == 5:
                r.skip(24)
    for _ in range(r.one("I")):
        if r.one("B"):
            _picture(r)
            r.skip(4)
    return {}


def _source(r: _Reader) -> dict[str, Any]:
    _named(r)
    outside = r.one("B")
    if outside or r.version >= 0x0A010000:
        r.text()
    if not outside or r.version >= 0x0A010000:
        r.skip(4)
    r.skip(13)
    if r.version >= 0x0A010067:
        r.skip(1)
    return {}


def _property(size: int, old: int = 0) -> Callable[[_Reader], dict[str, Any]]:
    """`old` bytes more in the oldest files."""
    def read(r: _Reader) -> dict[str, Any]:
        _named(r)
        r.skip(size + (old if r.version <= 0x0A000102 else 0))
        return {}
    return read


def _extra(rest: Callable[[_Reader], Any]) -> Callable[[_Reader], dict[str, Any]]:
    def read(r: _Reader) -> dict[str, Any]:
        r.text()
        rest(r)
        return {}
    return read


def _keys(r: _Reader) -> None:
    for _ in range(r.one("I")):
        r.skip(4)
        r.text()


def _seats(r: _Reader) -> None:
    r.skip(16 * r.one("I"))


def _collision(r: _Reader) -> dict[str, Any]:
    r.skip(6)
    return {"body": r.one("i")}


def _body(r: _Reader) -> dict[str, Any]:
    shape = r.one("i")
    if r.version <= 0x0A000102:
        r.skip(4)
    layer = r.one("B")
    r.skip(3 + 20 + 4 + 20)
    move, turn = r.take("4f"), r.take("4f")
    r.skip(32 + 48 + 16)
    mass = r.one("f")
    r.skip(28 + 4 + 12)
    r.refs()
    r.skip(4)
    return {"shape": shape, "layer": layer, "move": np.array(move[:3]) * HAVOK, "quat": turn, "mass": mass}


def _mopp(r: _Reader) -> dict[str, Any]:
    shape = r.one("i")
    r.skip(16)
    n = r.one("I")
    if r.version >= 0x0A010000:
        r.skip(16)
    r.skip(n)
    return {"shapes": [shape]}


def _packed(r: _Reader) -> dict[str, Any]:
    r.skip((12 if r.version > 0x0A000102 else 16) * r.one("H"))
    r.skip(16)
    scale = r.take("4f")
    r.skip(20)
    return {"shapes": [r.one("i")], "stretch": np.array(scale[:3])}


def _packed_data(r: _Reader) -> dict[str, Any]:
    rows = r.array(np.dtype([("i", "<u2", 3), ("w", "<u2"), ("n", "<f4", 3)]), r.one("I"))
    corners = r.array("<f4", r.one("I"), 3)
    return {"corners": corners * HAVOK, "faces": rows["i"].reshape(-1, 3)}


def _strips_shape(r: _Reader) -> dict[str, Any]:
    r.skip(32)
    if r.version >= 0x0A010000:
        r.skip(16)
    out = {"shapes": r.refs()}
    r.skip(4 * r.one("I"))
    return out


def _convex(r: _Reader) -> dict[str, Any]:
    r.skip(32)
    corners = r.array("<f4", r.one("I"), 4)[:, :3]
    planes = r.array("<f4", r.one("I"), 4)
    return {"corners": corners * HAVOK, "faces": _hull(corners, planes)}


def _hull(corners: np.ndarray, planes: np.ndarray) -> np.ndarray:
    """The faces of a convex body, from its planes: around the middle of the corners on each."""
    faces = []
    for plane in planes:
        on = np.flatnonzero(np.abs(corners @ plane[:3] + plane[3]) < 0.02)
        if len(on) < 3:
            continue
        spots = corners[on] - corners[on].mean(0)
        aside = np.cross(plane[:3], spots[0])
        turn = np.argsort(np.arctan2(spots @ aside, (spots @ spots[0]) * (np.linalg.norm(aside) or 1.0)
                                     / (np.linalg.norm(spots[0]) or 1.0)))
        faces += [(on[turn[0]], on[turn[k]], on[turn[k + 1]]) for k in range(1, len(on) - 1)]
    return np.array(faces, np.int32).reshape(-1, 3)


def _list(r: _Reader) -> dict[str, Any]:
    out = {"shapes": r.refs()}
    r.skip(28)
    r.skip(4 * r.one("I"))
    return out


_CUBE = np.array([(x, y, z) for x in (-1, 1) for y in (-1, 1) for z in (-1, 1)], np.float32)
_CUBE_FACES = np.array([(0, 1, 3), (0, 3, 2), (4, 6, 7), (4, 7, 5), (0, 4, 5), (0, 5, 1), (2, 3, 7),
                        (2, 7, 6), (0, 2, 6), (0, 6, 4), (1, 5, 7), (1, 7, 3)], np.int32)


def _box(r: _Reader) -> dict[str, Any]:
    r.skip(16)
    size = np.array(r.take("3f"))
    r.skip(4)
    return {"corners": _CUBE * size * HAVOK, "faces": _CUBE_FACES}


def _ball(r: _Reader) -> dict[str, Any]:
    r.skip(4)
    return {"corners": _CUBE * r.one("f") * 0.8 * HAVOK, "faces": _CUBE_FACES}


def _capsule(r: _Reader) -> dict[str, Any]:
    """As a box about both ends."""
    r.skip(16)
    a, wide, b, _ = np.array(r.take("3f")), r.one("f"), np.array(r.take("3f")), r.one("f")
    low, high = np.minimum(a, b) - 0.85 * wide, np.maximum(a, b) + 0.85 * wide
    return {"corners": ((low + high) / 2 + _CUBE * (high - low) / 2) * HAVOK, "faces": _CUBE_FACES}


def _moved(r: _Reader) -> dict[str, Any]:
    shape = r.one("i")
    r.skip(16)
    by = np.array(r.take("16f")).reshape(4, 4)
    return {"shapes": [shape], "turn": by[:3, :3], "move": by[3, :3] * HAVOK}


_BLOCKS: dict[bytes, Callable[[_Reader], dict[str, Any]]] = {
    b"NiNode": _node, b"BSFadeNode": _node, b"NiTriStrips": _geometry, b"NiTriShape": _geometry,
    b"NiTriShapeData": _shape_data, b"NiTriStripsData": _strips_data,
    b"NiTexturingProperty": _texturing, b"NiSourceTexture": _source,
    b"NiMaterialProperty": _property(56, 2), b"NiAlphaProperty": _property(3),
    b"NiStencilProperty": _property(29, 2), b"NiSpecularProperty": _property(2),
    b"NiZBufferProperty": _property(6), b"NiVertexColorProperty": _property(10),
    b"NiWireframeProperty": _property(2), b"NiShadeProperty": _property(2), b"NiDitherProperty": _property(2),
    b"BSXFlags": _extra(lambda r: r.skip(4)), b"NiIntegerExtraData": _extra(lambda r: r.skip(4)),
    b"NiFloatExtraData": _extra(lambda r: r.skip(4)), b"NiStringExtraData": _extra(lambda r: r.text()),
    b"NiBinaryExtraData": _extra(lambda r: r.text()), b"BSBound": _extra(lambda r: r.skip(24)),
    b"NiTextKeyExtraData": _extra(_keys), b"BSFurnitureMarker": _extra(_seats),
    b"NiExtraData": _extra(lambda r: None), b"NiBooleanExtraData": _extra(lambda r: r.skip(1)),
    b"bhkCollisionObject": _collision, b"bhkSPCollisionObject": _collision,
    b"bhkPCollisionObject": _collision,
    b"bhkRigidBody": _body, b"bhkRigidBodyT": _body, b"bhkMoppBvTreeShape": _mopp,
    b"bhkPackedNiTriStripsShape": _packed, b"hkPackedNiTriStripsData": _packed_data,
    b"bhkNiTriStripsShape": _strips_shape, b"bhkConvexVerticesShape": _convex, b"bhkListShape": _list,
    b"bhkBoxShape": _box, b"bhkSphereShape": _ball, b"bhkCapsuleShape": _capsule,
    b"bhkTransformShape": _moved, b"bhkConvexTransformShape": _moved,
    **nifmoves.readers(_node, _placed, _geometry, _named, lambda r: _grains(r)),
}


def blocks(data: bytes) -> tuple[list[tuple[bytes, dict[str, Any]]], bytes]:
    """Every block up to the first of an unknown type, and that type (b"" after the whole file)."""
    r = _Reader(data)
    r.at = data.index(b"\n", 0, 80) + 1
    r.version = r.one("I")
    if r.version >= 0x14000004:
        r.skip(1)
    user = r.one("I") if r.version >= 0x0A010000 else 0
    count = r.one("I")
    if user >= 3 or r.version == 0x0A000102:
        r.user2 = r.one("I")
        for _ in range(3):
            r.skip(r.one("B"))
    kinds = [r.text() for _ in range(r.one("H"))]
    order = r.take(f"{count}H")
    r.skip(4 * r.one("I"))
    out = []
    for i in order:
        kind = kinds[i & 0x7FFF]
        if r.version <= 0x0A01006A:
            r.skip(4)
        if (read := _BLOCKS.get(kind)) is None:
            return out, kind
        out.append((kind, read(r)))
    roots = r.refs()
    if r.at != len(data) or any(not 0 <= x < count for x in roots):
        raise ValueError(f"{len(data) - r.at} bytes left")
    return out, b""


def _turned(q: tuple[float, ...]) -> np.ndarray:
    x, y, z, w = q
    return np.array([[1 - 2 * (y * y + z * z), 2 * (x * y - z * w), 2 * (x * z + y * w)],
                     [2 * (x * y + z * w), 1 - 2 * (x * x + z * z), 2 * (y * z - x * w)],
                     [2 * (x * z - y * w), 2 * (y * z + x * w), 1 - 2 * (x * x + y * y)]])


def _solid_from_blocks(all_of: list[tuple[bytes, dict[str, Any]]], unknown: bytes,
                       loose: set[int], driven: Container[int] = ()) -> Mesh:
    """Build a Mesh from pre-parsed NIF blocks, excluding node indices in `loose`. What has a mass lies about
    and can be pushed away, unless it hangs on a node in `driven`: the gates of the Ayleids weigh 100 and go
    only where their animation takes them (AI-1192)."""
    corners: list[np.ndarray] = []
    faces: list[np.ndarray] = []

    def get(i: int) -> tuple[bytes, dict[str, Any]]:
        return all_of[i] if 0 <= i < len(all_of) else (b"", {})

    def shape(i: int, turn: np.ndarray, move: np.ndarray, depth: int = 0) -> None:
        _, block = get(i)
        if depth > 8:
            return
        if "faces" in block and len(block["faces"]):
            got = block["corners"]
            if block["faces"].max() < len(got):
                faces.append(block["faces"].astype(np.int32) + sum(map(len, corners)))
                corners.append((got @ turn.T + move).astype(np.float32))
        if "turn" in block:  # a shape within, moved: by rows
            turn, move = turn @ block["turn"].T, turn @ block["move"] + move
        if "stretch" in block:
            turn = turn * block["stretch"]
        for x in block.get("shapes", ()):
            shape(x, turn, move, depth + 1)

    def node(i: int, turn: np.ndarray, move: np.ndarray, depth: int = 0, held: bool = False) -> None:
        _, block = get(i)
        if "scale" not in block or depth > 40 or i in loose:
            return
        held = held or i in driven
        move = turn @ block["move"] + move
        turn = turn @ block["turn"] * block["scale"]
        kind, body = get(get(block["solid"])[1].get("body", -1))
        if body and body["layer"] not in THROUGH and (held or body["mass"] == 0):
            t, m = turn, move
            if kind == b"bhkRigidBodyT":
                t, m = turn @ _turned(body["quat"]), turn @ body["move"] + move
            shape(body["shape"], t, m)
        for x in block.get("children", ()):
            node(x, turn, move, depth + 1, held)

    node(0, np.eye(3), np.zeros(3))
    if not corners:
        return NOTHING._replace(whole=not unknown)
    return Mesh(np.concatenate(corners), np.concatenate(faces), not unknown)


def solid(data: bytes, rest: bool = False) -> Mesh:
    """What of this mesh stops or carries a character, about its own origin. Without what moves in it: the
    leaves of a gate and a wall that slides stand elsewhere when somebody has used the switch. `rest`: with
    that, where it stands until then."""
    all_of, unknown = blocks(data)
    moving = nifmoves.moving(all_of)
    return _solid_from_blocks(all_of, unknown, set(), moving) if rest else _solid_from_blocks(
        all_of, unknown, moving)


class Archive:
    """The mesh files by name, read one at a time."""

    def __init__(self, path: Path) -> None:
        with path.open("rb") as f:
            self.data = mmap.mmap(f.fileno(), 0, access=mmap.ACCESS_READ)
        head = struct.unpack_from("<4s8I", self.data)
        if head[0] != b"BSA\x00" or head[1] != 103:
            raise ValueError("expected an Oblivion archive")
        offset, self.flags, folders, _, _, names_size = head[2:8]
        counts = [struct.unpack_from("<QII", self.data, offset + 16 * i)[1] for i in range(folders)]
        at, rows = offset + 16 * folders, []
        for count in counts:
            n = self.data[at]
            folder = self.data[at + 1:at + n].decode("latin1").casefold()
            at += 1 + n
            rows += [(folder, *struct.unpack_from("<II", self.data, at + 16 * i + 8)) for i in range(count)]
            at += 16 * count
        names = self.data[at:at + names_size].split(b"\0")
        self.files = {f"{folder}\\{name.decode('latin1').casefold()}": (size, start)
                      for (folder, size, start), name in zip(rows, names, strict=False)}

    def read(self, name: str) -> bytes | None:
        if (row := self.files.get(name)) is None:
            return None
        size, start = row
        data = self.data[start:start + (size & (_PACKED - 1))]
        return zlib.decompress(data[4:]) if bool(self.flags & 4) != bool(size & _PACKED) else data


@lru_cache(maxsize=2)
def _archives(folder: Path) -> tuple[Path, ...]:
    """Every archive with meshes in it."""
    def has_meshes(path: Path) -> bool:
        with path.open("rb") as f:
            head = f.read(36)
        return len(head) == 36 and bool(struct.unpack_from("<I", head, 32)[0] & _MESHES)

    base = [folder / name for name in ARCHIVES]
    return (*base, *(p for p in sorted(folder.glob("*.bsa")) if p not in base and has_meshes(p)))


@cache
def archive(path: Path) -> Archive | None:
    try:
        return Archive(path)
    except (OSError, ValueError, IndexError, struct.error):
        return None


def _raw_bytes(data_folder: Path, model: str) -> bytes | None:
    name = "meshes\\" + model.casefold().replace("/", "\\")
    found = (files.read(name) for path in _archives(data_folder) if (files := archive(path)))
    return next(filter(None, found), None)


@lru_cache(maxsize=2000)
def has_moving_parts(data_folder: Path, model: str) -> bool:
    """Whether this NIF has animated parts. Fails open (True) when missing or unreadable."""
    data = _raw_bytes(data_folder, model)
    if data is None:
        return True
    try:
        all_of, unknown = blocks(data)
    except (ValueError, IndexError, struct.error, KeyError, zlib.error):
        return True
    return True if unknown else bool(nifmoves.moving(all_of))


def _merge_bound(
    b1: tuple[np.ndarray, float] | None, b2: tuple[np.ndarray, float] | None
) -> tuple[np.ndarray, float] | None:
    if b1 is None or b1[1] <= 0.0:
        return b2 if (b2 is not None and b2[1] > 0.0) else None
    if b2 is None or b2[1] <= 0.0:
        return b1
    c1, r1 = b1
    c2, r2 = b2
    d = c2 - c1
    dist = float(np.linalg.norm(d))
    if dist + r2 <= r1:
        return c1, r1
    if dist + r1 <= r2:
        return c2, r2
    new_r = 0.5 * (dist + r1 + r2)
    new_c = c1 + (d / dist) * (new_r - r1) if dist > 1e-6 else c1
    return new_c, new_r


@lru_cache(maxsize=512)
def rest_bound(data_folder: Path, model: str) -> tuple[tuple[float, float, float], float, float] | None:
    """Where the middle of a mesh with a moving part is while it rests, its radius, and how far some part
    slides up or down. None for a mesh that stands still, and for one that bends: the game works out anew
    where the middle of a bent shape is, and what the file says of it is never drawn. The 23 root gates of the
    Shivering Isles all passed for open."""
    data = _raw_bytes(data_folder, model)
    if data is None:
        return None
    try:
        all_of, unknown = blocks(data)
    except (ValueError, IndexError, struct.error, KeyError, zlib.error):
        return None
    if unknown or not ((slides := nifmoves.vertical_span(all_of)) or nifmoves.moving(all_of)):
        return None
    if any(kind == b"NiGeomMorpherController" for kind, _ in all_of):
        return None

    def walk(idx: int, turn: np.ndarray, move: np.ndarray, scale: float, depth: int = 0
             ) -> tuple[np.ndarray, float] | None:
        if not (0 <= idx < len(all_of)) or depth > 40:
            return None
        _, block = all_of[idx]
        if "scale" not in block:
            return None
        nm = bytes(block.get("name") or b"").lower()
        if b"editor" in nm or b"marker" in nm:
            return None
        s_here = float(block["scale"])
        m2 = turn @ block["move"] + move
        t2 = turn @ block["turn"] * s_here
        s2 = scale * s_here
        own: tuple[np.ndarray, float] | None = None
        if "data" in block and 0 <= block["data"] < len(all_of):
            bnd = all_of[block["data"]][1].get("bound")
            if bnd is not None and bnd[3] > 0.0 and np.isfinite(bnd).all():
                c = t2 @ np.array(bnd[:3], dtype=float) + m2
                own = (c, float(bnd[3]) * s2)
        for ch in block.get("children", ()):
            own = _merge_bound(own, walk(ch, t2, m2, s2, depth + 1))
        return own

    merged = walk(0, np.eye(3), np.zeros(3), 1.0)
    if merged is None or not np.isfinite(merged[0]).all():
        return None
    x, y, z = map(float, merged[0])
    return (x, y, z), merged[1], slides


@lru_cache(maxsize=8192)
def _mesh_pair(data_folder: Path, model: str) -> tuple[Mesh | None, Mesh | None]:
    """Parse one NIF once and share the resulting Mesh across rest=False/True for static meshes."""
    data = _raw_bytes(data_folder, model)
    if data is None:
        return None, None
    try:
        all_of, unknown = blocks(data)
        moving = nifmoves.moving(all_of)
        rest_mesh = _solid_from_blocks(all_of, unknown, set(), moving)
        rest_ok = rest_mesh if np.isfinite(rest_mesh.corners).all() else None
        if not moving:
            return rest_ok, rest_ok
        live_mesh = _solid_from_blocks(all_of, unknown, moving)
        live_ok = live_mesh if np.isfinite(live_mesh.corners).all() else None
        return live_ok, rest_ok
    except (ValueError, IndexError, struct.error, KeyError, zlib.error):
        return None, None


def of(data_folder: Path, model: str, rest: bool = False) -> Mesh | None:
    """The solid shape of a model as records name it (Rocks/RockMoss01.NIF). None when it cannot be read."""
    live_mesh, rest_mesh = _mesh_pair(data_folder, model)
    return rest_mesh if rest else live_mesh
