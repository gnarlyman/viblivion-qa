"""Generate unchecked W6S81SelfMaster.esm (master flag 0x01 + self-referential MAST) for G-179."""
import struct
import sys
from pathlib import Path

def rec(rtype: bytes, fid: int, payload: bytes, flags: int = 0) -> bytes:
    return rtype + struct.pack("<IIII", len(payload), flags, fid, 0) + payload

def sub(stype: bytes, payload: bytes) -> bytes:
    return stype + struct.pack("<H", len(payload)) + payload

out = Path(sys.argv[1] if len(sys.argv) > 1 else "W6S81SelfMaster.esm")
name = out.name.encode("ascii") + b"\0"
body = sub(b"HEDR", struct.pack("<fiI", 1.0, 0, 0x801)) + sub(b"CNAM", b"repro\0") + sub(b"MAST", name) + sub(b"DATA", struct.pack("<Q", 0))
out.write_bytes(rec(b"TES4", 0, body, flags=0x01))
print(f"wrote {out} ({out.stat().st_size} bytes)")
