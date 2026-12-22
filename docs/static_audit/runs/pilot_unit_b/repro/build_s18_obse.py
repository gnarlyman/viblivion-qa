"""Build s18_arvr.{ess,obse}: clone s3_poison.obse + weye.ess with 1 ARVR v1 chunk (arrayID=0x04000000).

ArrayVarMap::Load (src/OBSE/ArrayVar.cpp:1314-1317) runs an uncapped gap-fill loop inserting
every integer 1..0x03FFFFFF into std::set<UInt32> availableVars (multi-GB OOM hang even with PR #71).

Usage: build_s18_obse.py <src_obse> <src_ess> <out_dir>
"""
import shutil
import struct
import sys
from pathlib import Path


def main() -> None:
    src_obse = Path(sys.argv[1])
    src_ess = Path(sys.argv[2])
    out_dir = Path(sys.argv[3])
    out_dir.mkdir(parents=True, exist_ok=True)

    b = bytearray(src_obse.read_bytes())
    sig, fmt, ov_maj, ov_min, obl_ver, nplug = struct.unpack_from("<4sIHHII", b, 0)
    assert sig == b"OBSE" and nplug >= 1
    op, nch, plen = struct.unpack_from("<III", b, 20)
    off = 32
    new_chunks = bytearray()
    inserted = False
    for _ in range(nch):
        ct, cv, cl = struct.unpack_from("<4sII", b, off)
        payload = bytes(b[off + 12 : off + 12 + cl])
        off += 12 + cl
        new_chunks += struct.pack("<4sII", ct, cv, len(payload)) + payload
        if ct == b"SVRA":  # 'ARVS' little-endian -> insert 'ARVR' right after it
            # modIndex(u8=0), arrayID(u32=0x04000000), keyType(u8=1 numeric), bPacked(u8=1),
            # numRefs(u32=1), refModIdx(u8=0), numElements(u32=0)
            arvr_payload = struct.pack("<BIBBIBI", 0, 0x04000000, 1, 1, 1, 0, 0)
            new_chunks += struct.pack("<4sII", b"RVRA", 1, len(arvr_payload)) + arvr_payload
            inserted = True
    assert inserted, "ARVS chunk not found in source .obse"

    out_obse = out_dir / "s18_arvr.obse"
    out_ess = out_dir / "s18_arvr.ess"
    hdr = bytes(b[:20]) + struct.pack("<III", op, nch + 1, len(new_chunks))
    out_obse.write_bytes(hdr + bytes(new_chunks) + bytes(b[off:]))
    shutil.copy2(src_ess, out_ess)
    print(f"wrote {out_obse} ({out_obse.stat().st_size} B) + {out_ess} ({out_ess.stat().st_size} B)")


if __name__ == "__main__":
    main()
