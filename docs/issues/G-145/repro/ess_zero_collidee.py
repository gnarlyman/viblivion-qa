"""Zero the stuck-arrow target ID in an Oblivion .ess change record.

Usage: python ess_zero_collidee.py <in.ess> <out.ess> <arrow_formid_hex> <collidee_formid_hex>

The arrow's target is saved as an index into the save's form ID array. Replacing it
with an index past the end of the array makes TESSaveLoadGame::GetNumericIDFromArray
return 0 on load: the same value the loader gives a reference whose plugin is gone.
"""
import struct
import sys


def main():
    src, dst, arrow_hex, coll_hex = sys.argv[1:5]
    arrow = int(arrow_hex, 16)
    coll = int(coll_hex, 16)
    b = bytearray(open(src, "rb").read())
    assert b[:12] == b"TES4SAVEGAME", "not an Oblivion save"
    hdr_size = struct.unpack_from("<I", b, 34)[0]
    p = 38 + hdr_size
    nplug = b[p]
    p += 1
    for _ in range(nplug):
        p += 1 + b[p]
    form_ids_off, nrecords = struct.unpack_from("<II", b, p)
    count = struct.unpack_from("<I", b, form_ids_off)[0]
    ids = struct.unpack_from("<%dI" % count, b, form_ids_off + 4)
    idx = ids.index(coll)
    print("form id array: %d entries at %#x; %08X is index %d" % (count, form_ids_off, coll, idx))
    # change record header: formID u32, type u8, flags u32, version u8, size u16
    needle = struct.pack("<I", arrow)
    hits = []
    start = 0
    while True:
        i = b.find(needle, start)
        if i < 0 or i >= form_ids_off:
            break
        start = i + 1
        size = struct.unpack_from("<H", b, i + 10)[0]
        if 0x40 < size < 0x400 and i + 12 + size <= form_ids_off:
            hits.append((i, size))
    print("candidate records:", [(hex(i), s) for i, s in hits])
    patched = 0
    target = struct.pack("<I", idx)
    for i, size in hits:
        data_start, data_end = i + 12, i + 12 + size
        # the collidee ID sits near the end of the record (then u16 count, s16 index, 2 flag bytes, maybe block tags)
        tail_from = max(data_start, data_end - 32)
        j = b.find(target, tail_from, data_end)
        if j >= 0:
            print("record at %#x: collidee index at %#x (record end - %d)" % (i, j, data_end - j))
            struct.pack_into("<I", b, j, 0x00FFFFFE)
            patched += 1
    if patched != 1:
        sys.exit("expected exactly one patch, made %d" % patched)
    open(dst, "wb").write(b)
    print("wrote", dst)


if __name__ == "__main__":
    main()
