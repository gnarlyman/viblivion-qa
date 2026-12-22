"""Generate unchecked W6S76Xxxx.esp (TES4 with 256-byte 'XXXX' subrecord) for G-176."""
import struct
import sys
from pathlib import Path

def rec(rtype: bytes, fid: int, payload: bytes, flags: int = 0) -> bytes:
    return rtype + struct.pack("<IIII", len(payload), flags, fid, 0) + payload

def sub(stype: bytes, payload: bytes) -> bytes:
    return stype + struct.pack("<H", len(payload)) + payload

out = Path(sys.argv[1] if len(sys.argv) > 1 else "W6S76Xxxx.esp")
body = sub(b"HEDR", struct.pack("<fiI", 1.0, 0, 0x801)) + sub(b"CNAM", b"repro\0") + sub(b"XXXX", b"A" * 0x100)
out.write_bytes(rec(b"TES4", 0, body))
print(f"wrote {out} ({out.stat().st_size} bytes)")
