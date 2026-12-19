"""Read first-sequence timing metadata for the two installed Oblivion mesh archives.

Limited to the BSA 103 and KF header variants in these fixtures. Emits aggregate
counts only. No extraction or modification of game data.
"""

import math
import struct
import zlib
from collections import Counter

from vibqa.config import load_config


def kfs(p):
    with p.open("rb") as f:
        sig, v, start, flags, nfolders, nfiles, foldlen, namelen, mask = struct.unpack("<4s8I", f.read(36))
        assert start == 36 and v == 103 and sig == b"BSA\0"
        folders = [struct.unpack("<QII", f.read(16)) for _ in range(nfolders)]
        files = []
        for _, num, ofs in folders:
            assert f.tell() == ofs - namelen
            folder = f.read(f.read(1)[0]).rstrip(b"\0")
            for _ in range(num):
                _, size, start = struct.unpack("<QII", f.read(16))
                files.append((folder, start, size))
        names = f.read(namelen).split(b"\0")
        assert len(files) == nfiles == len(names) - 1
        for (folder, off, size), name in zip(files, names[:-1], strict=True):
            if name.lower().endswith(b".kf"):
                f.seek(off)
                data = f.read(size & 0x3FFFFFFF)
                if bool(size & 0x40000000) != bool(flags & 4):
                    ulen = struct.unpack_from("<I", data)[0]
                    data = zlib.decompress(data[4:])
                    assert len(data) == ulen
                yield folder + b"\\" + name, data


def seq(d):
    pos = d.index(b"\n") + 1
    if struct.unpack_from("<I", d, pos)[0] <= 0x0A020000:
        v, uv, count, bs = struct.unpack_from("<IIII", d, pos)
        pos += 16
        endian = 1
    else:
        v, endian, uv, count, bs = struct.unpack_from("<IBIII", d, pos)
        pos += 17
    assert (
        endian == 1 and uv in (10, 11) and bs in (5, 6, 9, 11) and v in (0x0A01006A, 0x0A020000, 0x14000004)
    )
    for _ in range(3):
        pos += 1 + d[pos]
    n = struct.unpack_from("<H", d, pos)[0]
    pos += 2
    types = []
    for _ in range(n):
        size = struct.unpack_from("<I", d, pos)[0]
        pos += 4
        types.append(d[pos : pos + size])
        pos += size
    assert types[struct.unpack_from("<H", d, pos)[0]] == b"NiControllerSequence"
    pos += count * 2
    assert struct.unpack_from("<I", d, pos)[0] == 0
    pos += 4
    if v == 0x0A01006A:
        assert struct.unpack_from("<I", d, pos)[0] == 0
        pos += 4
    size = struct.unpack_from("<I", d, pos)[0]
    pos += 4
    name = d[pos : pos + size]
    pos += size
    num, grow = struct.unpack_from("<II", d, pos)
    pos += 8
    if v == 0x0A01006A:
        for _ in range(num):
            pos += 15
            for _ in range(5):
                pos += 4 + struct.unpack_from("<I", d, pos)[0]
    else:
        # Interpolator and controller links, priority byte, palette link and five offsets.
        pos += num * 33
    if v <= 0x0A020000:
        w, link, cycle, freq, phase, begin, end = struct.unpack_from("<fIIffff", d, pos)
    else:
        w, link, cycle, freq, begin, end = struct.unpack_from("<fIIfff", d, pos)
    return name, cycle, freq, begin, end


def main():
    print("archive,kf,loop,non_unit_loop,unit_loop_zero_to_two")
    for archive in ("Oblivion - Meshes.bsa", "DLCShiveringIsles - Meshes.bsa"):
        counts = Counter()
        for path, data in kfs(load_config().game_dir / "Data" / archive):
            name, cycle, freq, start, stop = seq(data)
            if (
                cycle not in (0, 1, 2)
                or not all(math.isfinite(v) for v in (freq, start, stop))
                or start > stop
                or not name
            ):
                raise ValueError(f"Unexpected KF sequence in {path}")
            counts["kf"] += 1
            if cycle == 0:
                counts["loop"] += 1
                counts["nonunit"] += freq != 1
                counts["two"] += (freq, start, stop) == (1, 0, 2)
        print(archive, counts["kf"], counts["loop"], counts["nonunit"], counts["two"], sep=",")


if __name__ == "__main__":
    main()
