"""Generate W6S75Decomp.esp (compressed MISC record with length=0xFFFFFFFF + 64 bytes) for G-177."""
import struct
import sys
from pathlib import Path

def rec(rtype: bytes, fid: int, payload: bytes, flags: int = 0) -> bytes:
    return rtype + struct.pack("<IIII", len(payload), flags, fid, 0) + payload

def sub(stype: bytes, payload: bytes) -> bytes:
    return stype + struct.pack("<H", len(payload)) + payload

def grup(label: bytes, gtype: int, content: bytes) -> bytes:
    return b"GRUP" + struct.pack("<I", 20 + len(content)) + label + struct.pack("<iI", gtype, 0) + content

out = Path(sys.argv[1] if len(sys.argv) > 1 else "W6S75Decomp.esp")
tes4 = rec(b"TES4", 0, sub(b"HEDR", struct.pack("<fiI", 1.0, 1, 0x801)) + sub(b"CNAM", b"repro\0") + sub(b"MAST", b"Oblivion.esm\0") + sub(b"DATA", struct.pack("<Q", 0)))
bad_misc = b"MISC" + struct.pack("<IIII", 0xFFFFFFFF, 0x00040000, 0x01000800, 0) + (b"A" * 64)
out.write_bytes(tes4 + grup(b"MISC", 0, bad_misc))
print(f"wrote {out} ({out.stat().st_size} bytes)")
