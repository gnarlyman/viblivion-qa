"""Generate W7S117LoadData.esp (MISC with XXXX=0x00010000 + DATA len=0 + 65,536 'A' bytes) for G-184."""
import struct
import sys
from pathlib import Path


def rec(rtype: bytes, fid: int, payload: bytes, flags: int = 0) -> bytes:
    return rtype + struct.pack("<IIII", len(payload), flags, fid, 0) + payload


def sub(stype: bytes, payload: bytes) -> bytes:
    return stype + struct.pack("<H", len(payload)) + payload


def grup(label: bytes, gtype: int, content: bytes) -> bytes:
    return b"GRUP" + struct.pack("<I", 20 + len(content)) + label + struct.pack("<iI", gtype, 0) + content


out = Path(sys.argv[1] if len(sys.argv) > 1 else "W7S117LoadData.esp")
tes4 = rec(
    b"TES4",
    0,
    sub(b"HEDR", struct.pack("<fiI", 1.0, 1, 0x801))
    + sub(b"CNAM", b"repro\0")
    + sub(b"MAST", b"Oblivion.esm\0")
    + sub(b"DATA", struct.pack("<Q", 0)),
)
misc_payload = (
    sub(b"EDID", b"W7S117Overflow\0")
    + sub(b"XXXX", struct.pack("<I", 0x00010000))
    + b"DATA"
    + struct.pack("<H", 0)
    + (b"A" * 0x10000)
)
out.write_bytes(tes4 + grup(b"MISC", 0, rec(b"MISC", 0x01000800, misc_payload)))
print(f"wrote {out} ({out.stat().st_size} bytes)")
