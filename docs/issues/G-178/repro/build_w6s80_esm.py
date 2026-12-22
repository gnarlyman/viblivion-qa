"""Generate 77-byte W6S80ZeroGrup.esm (master flag 0x01 + GRUP length=0, groupType=9) for G-178."""
import struct
import sys
from pathlib import Path

def rec(rtype: bytes, fid: int, payload: bytes, flags: int = 0) -> bytes:
    return rtype + struct.pack("<IIII", len(payload), flags, fid, 0) + payload

def sub(stype: bytes, payload: bytes) -> bytes:
    return stype + struct.pack("<H", len(payload)) + payload

out = Path(sys.argv[1] if len(sys.argv) > 1 else "W6S80ZeroGrup.esm")
tes4 = rec(b"TES4", 0, sub(b"HEDR", struct.pack("<fiI", 1.0, 0, 0x801)) + sub(b"CNAM", b"repro\0"), flags=0x01)
zero_grup = b"GRUP" + struct.pack("<I", 0) + b"MISC" + struct.pack("<iI", 9, 0)
out.write_bytes(tes4 + zero_grup)
print(f"wrote {out} ({out.stat().st_size} bytes)")
