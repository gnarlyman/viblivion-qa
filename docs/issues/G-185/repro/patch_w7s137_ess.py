"""Patch PlayerCharacter (0x14) pchargenskilluses ccount from 0x15 to 0xFF in an Oblivion .ess save for G-185."""
import struct
import sys
from pathlib import Path


def find_save_layout(data: bytes) -> tuple[int, int, int]:
    assert data[:12] == b"TES4SAVEGAME", "Not an Oblivion .ess file"
    pos = 12 + 2 + 16
    _hdr_ver, hdr_size = struct.unpack_from("<II", data, pos)
    pos += 8 + hdr_size
    num_plugins = data[pos]
    pos += 1
    for _ in range(num_plugins):
        pos += 1 + data[pos]
    form_ids_off_pos = pos
    form_ids_off, records_num = struct.unpack_from("<II", data, pos)
    globals_num, = struct.unpack_from("<H", data, pos + 40)
    search_start = pos + 42 + globals_num * 8
    for start in range(search_start, min(search_start + 16384, form_ids_off)):
        p = start
        ok = True
        for _ in range(min(40, records_num)):
            if p + 12 > form_ids_off:
                ok = False
                break
            _fid, ctype, _cflags, cver, csize = struct.unpack_from("<IBIBH", data, p)
            if ctype < 1 or ctype > 68 or cver < 100 or cver > 125 or csize > 40000:
                ok = False
                break
            p += 12 + csize
        if not ok:
            continue
        p = start
        cnt = 0
        while p + 12 <= form_ids_off and cnt < records_num:
            _fid, _ctype, _cflags, _cver, csize = struct.unpack_from("<IBIBH", data, p)
            cnt += 1
            p += 12 + csize
        if cnt == records_num and abs(p - form_ids_off) <= 16:
            return form_ids_off_pos, start, records_num
    raise RuntimeError("Could not locate change-record stream in .ess")


def main() -> None:
    if len(sys.argv) != 3:
        raise SystemExit("Usage: python patch_w7s137_ess.py <input.ess> <output.ess>")
    src = Path(sys.argv[1]).read_bytes()
    buf = bytearray(src)
    fio_pos, first_rec, records_num = find_save_layout(src)
    form_ids_off, = struct.unpack_from("<I", src, fio_pos)
    p = first_rec
    rec_off = csize = None
    for _ in range(records_num):
        fid, _ctype, _cflags, _cver, sz = struct.unpack_from("<IBIBH", src, p)
        if fid == 0x14:
            rec_off, csize = p, sz
            break
        p += 12 + sz
    if rec_off is None or csize is None:
        raise RuntimeError("PlayerCharacter (0x14) change record not found")
    pay_off = rec_off + 12
    found = None
    for rel in range(csize - (1 + 21 * 4 + 2)):
        if buf[pay_off + rel] == 0x15 and buf[pay_off + rel + 85] == 0 and buf[pay_off + rel + 86] == 1:
            flts = struct.unpack_from("<21f", buf, pay_off + rel + 1)
            if sum(1 for f in flts if 0.0 < f < 1000.0) >= 2:
                found = rel
                break
    if found is None:
        raise RuntimeError("Could not locate pchargenskilluses ccount=0x15 in PlayerCharacter record")
    new_ccount = 0xFF
    extra = (new_ccount - 0x15) * 4
    buf[pay_off + found] = new_ccount
    struct.pack_into("<H", buf, rec_off + 10, csize + extra)
    struct.pack_into("<I", buf, fio_pos, form_ids_off + extra)
    insert_at = pay_off + found + 1 + 0x15 * 4
    buf[insert_at:insert_at] = b"AAAA" * (new_ccount - 0x15)
    Path(sys.argv[2]).write_bytes(bytes(buf))
    print(f"wrote {sys.argv[2]} ({len(buf)} bytes, +{extra} B overflow payload)")


if __name__ == "__main__":
    main()
