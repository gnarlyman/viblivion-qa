"""Report whether an .ess holds a stuck arrow whose target is a given form ID (index lookup as in ess_zero_collidee.py)."""
import struct, sys
b = open(sys.argv[1], "rb").read()
coll = int(sys.argv[2], 16)
hdr_size = struct.unpack_from("<I", b, 34)[0]
p = 38 + hdr_size
nplug = b[p]; p += 1
plugins = []
for _ in range(nplug):
    n = b[p]; plugins.append(b[p+1:p+1+n].decode("latin-1")); p += 1 + n
form_ids_off, nrecords = struct.unpack_from("<II", b, p)
count = struct.unpack_from("<I", b, form_ids_off)[0]
ids = struct.unpack_from("<%dI" % count, b, form_ids_off + 4)
print("plugins:", plugins)
print("form ids:", count, "target present:", coll in ids)
if coll in ids:
    idx = ids.index(coll)
    # scan change records for created refs (FF......) whose tail holds idx
    needle = struct.pack("<I", idx)
    hits = []
    i = 0
    area_end = form_ids_off
    j = b.find(needle, 0, area_end)
    while j >= 0:
        hits.append(j); j = b.find(needle, j + 1, area_end)
    print("index", idx, "u32 occurrences before the form-id array:", len(hits))
    # find created arrow refs: records with formid FF0008xx type?
    k = 0; arrows = []
    while True:
        k = b.find(b"\xff", k + 1, area_end)
        if k < 0: break
        if k >= 3 and b[k-3:k+1][3] == 0xFF:
            fid = struct.unpack_from("<I", b, k - 3)[0]
            if (fid >> 24) == 0xFF and 0 < (fid & 0xFFFFFF) < 0x100000:
                size = struct.unpack_from("<H", b, k - 3 + 10)[0] if k - 3 + 12 <= area_end else 0
                if 0x40 < size < 0x400 and b.find(needle, k - 3 + 12, k - 3 + 12 + size) >= 0:
                    arrows.append((hex(fid), size))
    print("created refs whose record holds the target index:", sorted(set(arrows))[:10])
