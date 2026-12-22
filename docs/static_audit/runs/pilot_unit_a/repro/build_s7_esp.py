"""Generate S7MissingSpell.esp: one SPEL ranged projectile record (01000800) cloned from LpScampFireball (0000950A).

Phase 1 casts this plugin spell and saves while the projectile is mid-flight; Phase 2 drops the .esp and loads
the save to trigger MagicProjectile::InitLoadGame dereferencing null pSpell (S-7).

Usage: build_s7_esp.py <Oblivion.esm> <out.esp>
"""
import struct
import sys
import zlib
from pathlib import Path


def rec(rtype: bytes, fid: int, payload: bytes, flags: int = 0) -> bytes:
    return rtype + struct.pack("<IIII", len(payload), flags, fid, 0) + payload


def sub(stype: bytes, payload: bytes) -> bytes:
    return stype + struct.pack("<H", len(payload)) + payload


def grup(label: bytes, gtype: int, content: bytes) -> bytes:
    return b"GRUP" + struct.pack("<I", 20 + len(content)) + label + struct.pack("<iI", gtype, 0) + content


def iter_recs(buf: bytes, start: int, end: int):
    p = start
    while p + 20 <= end:
        rt = buf[p : p + 4]
        rsz = struct.unpack_from("<I", buf, p + 4)[0]
        if rt == b"GRUP":
            yield from iter_recs(buf, p + 20, p + rsz)
            p += rsz
        else:
            flags, fid = struct.unpack_from("<II", buf, p + 8)
            body = buf[p + 20 : p + 20 + rsz]
            if flags & 0x40000:
                body = zlib.decompress(body[4:])
            yield rt, fid, flags, body
            p += 20 + rsz


def iter_subs(body: bytes):
    p = 0
    while p + 6 <= len(body):
        st = body[p : p + 4]
        ssz = struct.unpack_from("<H", body, p + 4)[0]
        yield st, body[p + 6 : p + 6 + ssz]
        p += 6 + ssz


def main() -> None:
    esm_path = Path(sys.argv[1])
    out_path = Path(sys.argv[2])
    esm = esm_path.read_bytes()
    pos = 20 + struct.unpack_from("<I", esm, 4)[0]
    src_body = None
    for rt, fid, _flags, body in iter_recs(esm, pos, len(esm)):
        if rt == b"SPEL" and fid == 0x0000950A:
            src_body = body
            break
    if src_body is None:
        raise RuntimeError("SPEL 0000950A LpScampFireball not found in Oblivion.esm")

    parts = [sub(b"EDID", b"S7MissingSpell\0")]
    for st, sb in iter_subs(src_body):
        if st == b"EDID":
            continue
        if st == b"FULL":
            parts.append(sub(b"FULL", b"S7 Missing Projectile Spell\0"))
            continue
        parts.append(sub(st, sb))
    spel_rec = rec(b"SPEL", 0x01000800, b"".join(parts))
    spel_grup = grup(b"SPEL", 0, spel_rec)
    hedr = sub(b"HEDR", struct.pack("<fiI", 1.0, 1, 0x801))
    tes4 = rec(
        b"TES4",
        0,
        hedr + sub(b"CNAM", b"static_audit\0") + sub(b"MAST", b"Oblivion.esm\0") + sub(b"DATA", struct.pack("<Q", 0)),
    )
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_bytes(tes4 + spel_grup)
    print(f"wrote {out_path} ({out_path.stat().st_size} bytes)")


if __name__ == "__main__":
    main()
