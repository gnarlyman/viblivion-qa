"""Build x64ArrowTarget.esp: one new actor reference (form 01000800 in the plugin) in the vanilla test cell
WarehouseLock (0002B578), using Aelwin Merowald's vanilla base NPC.

The plugin carries an unchanged copy of the vanilla WarehouseLock CELL record (needed as the parent of the
new reference) and nothing else. Oblivion.esm is only read.

Usage: build_esp.py <Oblivion.esm> <out.esp>
"""
import struct
import sys

ESM_CELL_OFF = 0x1F7DA39   # CELL 0002B578 WarehouseLock (found with esm_find.py)
ESM_AELWIN_OFF = 0xDEB28A  # ACHR 00185FE1 AelwinMerowaldRef
CELL_ID = 0x0002B578
NEW_REF_ID = 0x01000800


def rec(rtype, fid, payload, flags=0):
    return rtype + struct.pack("<IIII", len(payload), flags, fid, 0) + payload


def sub(stype, payload):
    return stype + struct.pack("<H", len(payload)) + payload


def grup(label_bytes, gtype, content):
    return b"GRUP" + struct.pack("<I", 20 + len(content)) + label_bytes + struct.pack("<iI", gtype, 0) + content


def main():
    esm, out = sys.argv[1], sys.argv[2]
    d = open(esm, "rb").read()
    assert d[ESM_CELL_OFF:ESM_CELL_OFF + 4] == b"CELL"
    csize, cflags, cfid = struct.unpack_from("<III", d, ESM_CELL_OFF + 4)
    assert cfid == CELL_ID and not (cflags & 0x40000)
    cell_raw = d[ESM_CELL_OFF:ESM_CELL_OFF + 20 + csize]
    assert d[ESM_AELWIN_OFF:ESM_AELWIN_OFF + 4] == b"ACHR"
    asize = struct.unpack_from("<I", d, ESM_AELWIN_OFF + 4)[0]
    abody = d[ESM_AELWIN_OFF + 20:ESM_AELWIN_OFF + 20 + asize]
    base = None
    p = 0
    while p < len(abody):
        t, n = abody[p:p + 4], struct.unpack_from("<H", abody, p + 4)[0]
        if t == b"NAME":
            base = struct.unpack_from("<I", abody, p + 6)[0]
        p += 6 + n
    print("Aelwin base NPC %08X" % base)

    achr = rec(b"ACHR", NEW_REF_ID,
               sub(b"EDID", b"x64ArrowTargetRef\0")
               + sub(b"NAME", struct.pack("<I", base))
               + sub(b"DATA", struct.pack("<6f", 0.0, 0.0, 0.0, 0.0, 0.0, 0.0)),
               flags=0x400)  # persistent, like the vanilla actor references
    children = grup(struct.pack("<I", CELL_ID), 6, grup(struct.pack("<I", CELL_ID), 8, achr))
    cells = grup(b"CELL", 0, grup(struct.pack("<I", 8), 2, grup(struct.pack("<I", 2), 3, cell_raw + children)))
    hedr = sub(b"HEDR", struct.pack("<fiI", 1.0, 2, 0x801))
    tes4 = rec(b"TES4", 0, hedr + sub(b"CNAM", b"x64audit\0") + sub(b"MAST", b"Oblivion.esm\0")
               + sub(b"DATA", struct.pack("<Q", 0)))
    open(out, "wb").write(tes4 + cells)
    print("wrote", out, len(tes4 + cells), "bytes")


if __name__ == "__main__":
    main()
