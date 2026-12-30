"""The blocks of a mesh file that say what moves, glows or smokes in it (AI-688).

Nothing of this is solid. But a file does not say how long a block is, so `nif` can only read on behind
one that it knows. Without them it knew no door, no gate, no secret wall and no tower with a lit window: the
stairs of the World Breaker were not on the map, nor the arches of the War Gates.
"""

from __future__ import annotations

import itertools
from collections.abc import Callable
from typing import Any

Read = Callable[[Any], dict[str, Any]]
_INNER = 0x0A010068  # from this version on a controller has an interpolator, before that the data itself
STIRS = 0.02  # radians or units a second. What goes slower stands still as far as she can tell
_STEPS = 5  # the kind of keys that hold their value until the next one


def _skip(size: int) -> Read:
    def read(r: Any) -> dict[str, Any]:
        r.skip(size)
        return {}
    return read


def _keys(r: Any, wide: int, size: int = 4) -> bool:
    """A list of keys, each with a time and a value of so many numbers. Whether that changes, and not too
    slowly to tell."""
    return _keys_span(r, wide, size)[0]


def _keys_span(r: Any, wide: int, size: int = 4) -> tuple[bool, float]:
    """Read a key list, returning `(changes, z_span)` (nonzero `z_span` for 3D float keys)."""
    if not (n := r.one("I")):
        return False, 0.0
    kind = r.one("I")
    rest = wide * size * (2 if kind == 2 else 0) + (12 if kind == 3 else 0)
    if size != 4:
        r.skip(n * (4 + wide * size + rest))
        return True, 0.0
    return _change_span(r, n, wide, rest, kind == _STEPS)


def _change(r: Any, n: int, wide: int, rest: int, steps: bool = False) -> bool:
    return _change_span(r, n, wide, rest, steps)[0]


def _change_span(r: Any, n: int, wide: int, rest: int, steps: bool = False) -> tuple[bool, float]:
    rows = []
    for _ in range(n):
        rows.append(r.take(f"{1 + wide}f"))
        r.skip(rest)
    changed = any(abs(a - b) > STIRS * (0.0 if steps else then[0] - now[0])
                  for now, then in itertools.pairwise(rows) for a, b in zip(now[1:], then[1:], strict=True))
    z_span = 0.0
    if wide == 3 and len(rows) >= 2:
        zs = [row[3] for row in rows]
        z_span = float(max(zs) - min(zs))
    return changed, z_span


def _listed(wide: int, size: int = 4) -> Read:
    def read(r: Any) -> dict[str, Any]:
        _, span = _keys_span(r, wide, size)
        return {"z_span": span} if wide == 3 and size == 4 else {}
    return read


def _turns(r: Any) -> dict[str, Any]:
    changes = []
    if n := r.one("I"):
        if (kind := r.one("I")) == 4:
            if r.version <= 0x0A010000:
                r.skip(4)
            changes += [_keys(r, 1) for _ in range(3)]
        else:
            changes.append(_change(r, n, 4, 12 if kind == 3 else 0, kind == _STEPS))
    moved, z_span = _keys_span(r, 3)
    changes += [moved, _keys(r, 1)]
    return {"changes": any(changes), **({"z_span": z_span} if z_span else {})}


def vertical_span(blocks: list[tuple[bytes, dict[str, Any]]]) -> float:
    """Maximum vertical translation span across animated transform/position data blocks."""
    return max((float(b.get("z_span") or 0.0) for _, b in blocks), default=0.0)


def _timed(r: Any) -> int:
    """What every controller begins with. The block it works on."""
    r.skip(22)
    return r.one("i")


def _controller(rest: Callable[[Any], Any] = lambda r: None, inner: bool = True) -> Read:
    def read(r: Any) -> dict[str, Any]:
        _timed(r)
        if inner:
            if _INNER <= r.version <= 0x0A01006C:
                r.skip(1)
            if r.version >= _INNER:
                r.skip(4)
        rest(r)
        return {}
    return read


def _data(r: Any) -> None:
    if r.version < _INNER:
        r.skip(4)


def _mover(r: Any) -> dict[str, Any]:
    """What puts a part of the mesh elsewhere, and by what: an interpolator, or the keys themselves."""
    of = _timed(r)
    if _INNER <= r.version <= 0x0A01006C:
        r.skip(1)
    return {"moves": of, "by": r.one("i")}


def _after(size: int) -> Callable[[Any], None]:
    def rest(r: Any) -> None:
        r.skip(size)
        _data(r)
    return rest


def _flip(r: Any) -> None:
    r.skip(4)
    if r.version < _INNER:
        r.skip(8)
    r.refs()


def _morpher(r: Any) -> dict[str, Any]:
    _timed(r)
    if _INNER <= r.version <= 0x0A01006C:
        r.skip(1)
    r.skip(2 + 4 + 1)
    if r.version >= 0x0A01006A:
        r.refs()
        if r.version >= 0x0A020000 and r.user2 > 9:
            r.refs()
    return {}


def _targets(r: Any) -> dict[str, Any]:
    first = _timed(r)
    if _INNER <= r.version <= 0x0A01006C:
        r.skip(1)
    n = r.one("H")
    return {"moves": first, "more": list(r.take(f"{n}i"))}


def _manager(r: Any) -> dict[str, Any]:
    _timed(r)
    r.skip(1)
    r.refs()
    r.skip(4)
    return {}


def _sequence(r: Any) -> dict[str, Any]:
    r.text()
    old = r.version < 0x0A01006A
    if old:
        r.text()
        r.skip(4)
    n = r.one("I")
    if not old:
        r.skip(4)
    rows = []
    for _ in range(n):
        whom = r.text() if old else r.one("i")
        r.skip(4)
        if 0x0A010068 <= r.version <= 0x0A01006E:
            r.skip(6)
        if not old and r.user2 > 0:
            r.skip(1)
        if 0x0A010068 <= r.version <= 0x0A010071:
            name, _, kind, _, _ = [r.text() for _ in range(5)]
            rows.append((whom, None, name, kind))
        elif r.version >= 0x0A010072:
            words, name, _, kind, _, _ = r.take("i5I")
            rows.append((whom, words, name, kind))
    if not old:
        r.skip(4 + 4 + 4 + 4)
        if r.version <= 0x0A040001:
            r.skip(4)
        r.skip(8)
        if r.version == 0x0A01006A:
            r.skip(1)
        r.skip(4)
        r.text()
        if r.version >= 0x0A010071:
            r.skip(4)
    return {"works": rows}


def _palette(r: Any) -> dict[str, Any]:
    out = {"words": r.text()}
    r.skip(4)
    return out


def _objects(r: Any) -> dict[str, Any]:
    r.skip(4)
    for _ in range(r.one("I")):
        r.text()
        r.skip(4)
    return {}


def _place(r: Any) -> dict[str, Any]:
    r.skip(32)
    if 0x0A01006D <= r.version <= 0x0A01006E:
        r.skip(3)
    return {"way": r.one("i")}


def _blend(rest: int) -> Read:
    def read(r: Any) -> dict[str, Any]:
        if r.version >= 0x0A010070:
            flags, n = r.take("BB")
            r.skip(4)
            if not flags & 1:
                r.skip(4 + 16 + 17 * n)
        else:
            n = r.one("H")
            r.skip(2 + n * (20 if r.version <= 0x0A01006D else 17))
            raise ValueError("a blend of the oldest kind")
        r.skip(rest)
        return {}
    return read


def _skin(r: Any) -> dict[str, Any]:
    r.skip(8 if r.version >= 0x0A010065 else 4)
    r.skip(4)
    r.refs()
    return {}


def _skin_data(r: Any) -> dict[str, Any]:
    r.skip(52)
    n = r.one("I")
    if r.version <= 0x0A010000:
        r.skip(4)
    weights = r.one("B")
    for _ in range(n):
        r.skip(68)
        many = r.one("H")
        r.skip(6 * many if weights else 0)
    return {}


def _skin_parts(r: Any) -> dict[str, Any]:
    for _ in range(r.one("I")):
        corners, faces, bones, strips, weights = r.take("5H")
        r.skip(2 * bones)
        old = r.version < 0x0A010000
        if old or r.one("B"):
            r.skip(2 * corners)
        if old or r.one("B"):
            r.skip(4 * corners * weights)
        lengths = r.take(f"{strips}H")
        if old or r.one("B"):
            r.skip(2 * sum(lengths) if strips else 6 * faces)
        if r.one("B"):
            r.skip(corners * weights)
    return {}


def _morphs(r: Any) -> dict[str, Any]:
    many, corners = r.take("II")
    r.skip(1)
    for _ in range(many):
        if r.version >= 0x0A01006A:
            r.text()
        else:
            n, kind = r.take("II")
            r.skip(n * (4 + 4 * (3 if kind == 2 else 1) + (12 if kind == 3 else 0)))
        if _INNER <= r.version <= 0x14010002 and r.user2 < 10:
            r.skip(4)
        r.skip(12 * corners)
    return {}


def _joint(size: int) -> Read:
    def read(r: Any) -> dict[str, Any]:
        r.refs()
        r.skip(4 + size)
        return {}
    return read


def _soft_joint(r: Any) -> dict[str, Any]:
    r.refs()
    r.skip(4)
    kind = r.one("I")
    r.refs()
    r.skip(4 + {0: 32, 1: 80, 2: 124, 7: 120, 8: 36}[kind] + 8)
    return {}


def _phantom(r: Any) -> dict[str, Any]:
    r.skip(100 if r.version > 0x0A000102 else 104)
    return {}


def moving(blocks: list[tuple[bytes, dict[str, Any]]]) -> set[int]:
    """The parts of the mesh that go somewhere else at times."""
    def get(i: Any) -> dict[str, Any]:
        return blocks[i][1] if isinstance(i, int) and 0 <= i < len(blocks) else {}

    def word(words: Any, at: Any) -> bytes:
        if words is None:
            return at
        text = get(words).get("words", b"")
        return text[at:text.find(b"\0", at)] if at < len(text) else b""

    def stirs(by: int) -> bool:
        """The rings of floor in the towers of Oblivion turn round the shaft by an eighth in two minutes, and
        their walls have a controller that does nothing. Taken for things that slide away they were not on the
        map, and rt_shara_47 found no way off the ground of the Anguish Keep (AI-698)."""
        inner = get(by)
        if "way" in inner:
            inner = get(inner["way"]) if inner["way"] >= 0 else {"changes": False}
        return inner.get("changes", by >= 0)

    out, names = set(), set()
    for kind, block in blocks:
        if kind in (b"NiTransformController", b"NiKeyframeController") and stirs(block["by"]):
            out.add(block["moves"])
        for whom, words, name, how in block.get("works", ()):
            if word(words, how) == b"NiTransformController" and get(whom).get("way", 0) >= 0:
                names.add(word(words, name))
    return out | {i for i, (_, block) in enumerate(blocks) if "scale" in block and block["name"] in names}


# --- smoke and sparks ---

def _modifier(rest: Callable[[Any], Any] | int = 0) -> Read:
    def read(r: Any) -> dict[str, Any]:
        r.text()
        r.skip(4 + 4 + 1)
        if isinstance(rest, int):
            r.skip(rest)
        else:
            rest(r)
        return {}
    return read


def _emitter(rest: Callable[[Any], Any] | int) -> Read:
    def read(r: Any) -> None:
        r.skip(56 if r.version >= 0x0A040001 else 52)
        if isinstance(rest, int):
            r.skip(4 + rest)
        else:
            rest(r)
    return _modifier(read)


def _from_meshes(r: Any) -> None:
    r.refs()
    r.skip(4 + 4 + 12)


def _spin(r: Any) -> None:
    r.skip(4)
    if r.version >= 0x14000002:
        r.skip(13)
    r.skip(13)


def _grain_data(points: Callable[[Any], Any], more: bool = False) -> Read:
    def read(r: Any) -> dict[str, Any]:
        n = points(r)
        if r.one("B"):
            r.skip(4 * n)
        r.skip(2)
        if r.one("B"):
            r.skip(4 * n)
        if r.one("B"):
            r.skip(16 * n)
        if r.version >= 0x14000004:
            if r.one("B"):
                r.skip(4 * n)
            if r.one("B"):
                r.skip(12 * n)
        r.skip(n * (40 if r.version <= 0x0A040001 else 28))
        if r.version >= 0x14000002 and r.one("B"):
            r.skip(4 * n)
        r.skip(4)
        if more:
            if r.version >= 0x0A020000:
                r.skip(4 + 1)
                r.refs()
            r.skip(4)
        return {}
    return read


def readers(node: Read, placed: Read, geometry: Read, named: Read, points: Callable[[Any], int]
            ) -> dict[bytes, Read]:
    """For each kind of block. The arguments are how `nif` reads the parts that these have in common."""
    def then(first: Callable[[Any], Any], rest: Callable[[Any], Any]) -> Read:
        def read(r: Any) -> dict[str, Any]:
            out = first(r)
            rest(r)
            return out if isinstance(out, dict) else {}
        return read

    def light(size: int) -> Read:
        def rest(r: Any) -> None:
            if r.version >= 0x0A01006A:
                r.skip(1)
            r.refs()
            r.skip(40 + size)
        return then(placed, rest)

    def grains(r: Any) -> None:
        r.skip(1)
        r.refs()

    by_name = _controller(lambda r: (r.text(), _data(r)))
    smoke = then(geometry, grains)
    return {
        b"NiBillboardNode": then(node, lambda r: r.skip(2 if r.version >= 0x0A010000 else 0)),
        b"NiFogProperty": then(named, lambda r: r.skip(18)),
        b"NiAmbientLight": light(0), b"NiDirectionalLight": light(0), b"NiPointLight": light(12),
        b"NiTransformController": _mover, b"NiKeyframeController": _mover,
        b"NiAlphaController": _controller(_data), b"NiVisController": _controller(_data),
        b"NiMaterialColorController": _controller(_after(2)),
        b"NiTextureTransformController": _controller(_after(9)),
        b"NiFlipController": _controller(_flip), b"NiGeomMorpherController": _morpher,
        b"NiMultiTargetTransformController": _targets, b"NiControllerManager": _manager,
        b"NiControllerSequence": _sequence, b"NiStringPalette": _palette,
        b"NiDefaultAVObjectPalette": _objects,
        b"NiTransformInterpolator": _place, b"NiFloatInterpolator": _skip(8), b"NiBoolInterpolator": _skip(5),
        b"NiBoolTimelineInterpolator": _skip(5), b"NiPoint3Interpolator": _skip(16),
        b"NiPathInterpolator": _skip(24),
        b"NiBlendTransformInterpolator": _blend(0), b"NiBlendFloatInterpolator": _blend(4),
        b"NiBlendBoolInterpolator": _blend(1), b"NiBlendPoint3Interpolator": _blend(12),
        b"NiTransformData": _turns, b"NiKeyframeData": _turns, b"NiFloatData": _listed(1),
        b"NiPosData": _listed(3), b"NiBoolData": _listed(1, 1), b"NiColorData": _listed(4),
        b"NiVisData": lambda r: r.skip(5 * r.one("I")) or {},
        b"NiSkinInstance": _skin, b"NiSkinData": _skin_data, b"NiSkinPartition": _skin_parts,
        b"NiMorphData": _morphs,
        b"bhkRagdollConstraint": _joint(120), b"bhkLimitedHingeConstraint": _joint(124),
        b"bhkHingeConstraint": _joint(80), b"bhkStiffSpringConstraint": _joint(36),
        b"bhkPrismaticConstraint": _joint(140), b"bhkBlendCollisionObject": _skip(18),
        b"bhkBallAndSocketConstraint": _joint(32), b"bhkMalleableConstraint": _soft_joint,
        b"bhkSimpleShapePhantom": _phantom,
        b"bhkBlendController": lambda r: (_timed(r), r.skip(4)) and {},
        b"NiParticleSystem": smoke, b"NiMeshParticleSystem": smoke,
        b"NiPSysData": _grain_data(points), b"NiMeshPSysData": _grain_data(points, True),
        b"NiPSysAgeDeathModifier": _modifier(5), b"NiPSysSpawnModifier": _modifier(26),
        b"NiPSysPositionModifier": _modifier(), b"NiPSysBoundUpdateModifier": _modifier(2),
        b"NiPSysGrowFadeModifier": _modifier(12), b"NiPSysGravityModifier": _modifier(36),
        b"NiPSysColorModifier": _modifier(4), b"NiPSysRotationModifier": _modifier(_spin),
        b"NiPSysDragModifier": _modifier(28), b"NiPSysColliderManager": _modifier(4),
        b"NiPSysMeshUpdateModifier": _modifier(lambda r: r.refs()),
        b"NiPSysBombModifier": _modifier(36), b"NiPSysPlanarCollider": _skip(22 + 32),
        b"NiPSysSphericalCollider": _skip(22 + 4),
        b"NiPSysBoxEmitter": _emitter(12), b"NiPSysCylinderEmitter": _emitter(8),
        b"NiPSysSphereEmitter": _emitter(4), b"NiPSysMeshEmitter": _emitter(_from_meshes),
        b"NiPSysUpdateCtlr": _controller(inner=False), b"NiPSysResetOnLoopCtlr": _controller(inner=False),
        b"NiPSysEmitterCtlr": _controller(lambda r: (r.text(), r.skip(4))),
        b"NiPSysModifierActiveCtlr": by_name, b"NiPSysEmitterSpeedCtlr": by_name,
        b"NiPSysGravityStrengthCtlr": by_name, b"NiPSysEmitterInitialRadiusCtlr": by_name,
        b"NiPSysEmitterLifeSpanCtlr": by_name, b"NiPSysEmitterDeclinationCtlr": by_name,
        b"NiPSysEmitterDeclinationVarCtlr": by_name, b"NiPSysEmitterPlanarAngleCtlr": by_name,
        b"NiPSysEmitterPlanarAngleVarCtlr": by_name, b"NiPSysInitialRotSpeedCtlr": by_name,
        b"NiPSysInitialRotAngleCtlr": by_name,
    }
