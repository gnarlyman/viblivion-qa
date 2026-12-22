"""Generate S3MissingPoison.esp: one ALCH poison record (01000800) cloned from vanilla TestPoison (000008AC).

Phase 1 applies this plugin poison to an equipped weapon and saves; Phase 2 drops the .esp and loads/saves
to trigger ExtraDataList::InitLoadGame omitting RemovePoison() (S-3).

Usage: build_s3_esp.py <Oblivion.esm> <out.esp>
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
        if rt == b"ALCH" and fid == 0x000008AC:
            src_body = body
            break
    if src_body is None:
        raise RuntimeError("ALCH 000008AC TestPoison not found in Oblivion.esm")

    parts = [sub(b"EDID", b"S3MissingPoison\0")]
    for st, sb in iter_subs(src_body):
        if st == b"EDID":
            continue
        if st == b"FULL":
            parts.append(sub(b"FULL", b"S3 Missing Poison\0"))
            continue
        parts.append(sub(st, sb))
    alch_rec = rec(b"ALCH", 0x01000800, b"".join(parts))
    alch_grup = grup(b"ALCH", 0, alch_rec)
    hedr = sub(b"HEDR", struct.pack("<fiI", 1.0, 1, 0x801))
    tes4 = rec(
        b"TES4",
        0,
        hedr + sub(b"CNAM", b"static_audit\0") + sub(b"MAST", b"Oblivion.esm\0") + sub(b"DATA", struct.pack("<Q", 0)),
    )
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_bytes(tes4 + alch_grup)
    print(f"wrote {out_path} ({out_path.stat().st_size} bytes)")


if __name__ == "__main__":
    main()
