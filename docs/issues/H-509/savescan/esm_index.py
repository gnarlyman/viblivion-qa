"""Form-ID index of the master/plugin files (read-only). Cached as a pickle next to this script.

For each plugin: masters, and own records {local_fid: type}; for CELL: (world, gx, gy, interior);
for placed refs: (cell, persistent, base).
`load(plugins)` returns a SaveIndex remapped to the load order of a save's plugin list.
"""
from __future__ import annotations

import pickle
import struct
import zlib
from pathlib import Path

DATA = Path(r"C:\Program Files (x86)\Steam\steamapps\common\Oblivion\Data")
CACHE = Path(__file__).with_name("esm_cache")
_REC = struct.Struct("<4sIII4x")
_GRP = struct.Struct("<4sI4sI4x")


def _subs(data: bytes):
    i, n = 0, len(data)
    big = None
    while i + 6 <= n:
        typ = data[i:i + 4]
        size = struct.unpack_from("<H", data, i + 4)[0]
        i += 6
        if big is not None:
            size, big = big, None
        if typ == b"XXXX":
            big = struct.unpack_from("<I", data, i)[0]
            i += size
            continue
        yield typ, data[i:i + size]
        i += size


def index_plugin(path: Path) -> dict:
    buf = memoryview(path.read_bytes())
    typ, hsize, hflags, _ = _REC.unpack_from(buf, 0)
    hdr = bytes(buf[20:20 + hsize])
    masters = [v.split(b"\0", 1)[0].decode("latin-1") for k, v in _subs(hdr) if k == b"MAST"]
    forms: dict[int, str] = {}
    cells: dict[int, tuple] = {}
    refs: dict[int, tuple] = {}
    worlds: dict[int, int | None] = {}

    def walk(off: int, end: int, world, cell, gtype_parent):
        while off + 20 <= end:
            t = bytes(buf[off:off + 4])
            if t == b"GRUP":
                _, gsize, label, gtype = _GRP.unpack_from(buf, off)
                lab = struct.unpack("<I", label)[0]
                gend = off + gsize
                if gtype == 1:
                    walk(off + 20, gend, lab, None, gtype)
                elif gtype in (6, 8, 9, 10):
                    walk(off + 20, gend, world, lab, gtype)
                elif gtype in (2, 3):
                    walk(off + 20, gend, None, None, gtype)
                else:
                    walk(off + 20, gend, world, cell, gtype)
                off = gend
                continue
            rtype, size, flags, fid = _REC.unpack_from(buf, off)
            body = off + 20
            off = body + size
            ts = t.decode("latin-1")
            forms[fid] = ts
            if t in (b"CELL", b"REFR", b"ACHR", b"ACRE", b"WRLD"):
                raw = bytes(buf[body:body + size])
                if flags & 0x40000:
                    try:
                        raw = zlib.decompress(raw[4:])
                    except zlib.error:
                        raw = b""
                subs = list(_subs(raw))
                if t == b"CELL":
                    gx = gy = None
                    interior = False
                    for k, v in subs:
                        if k == b"XCLC" and len(v) >= 8:
                            gx, gy = struct.unpack_from("<ii", v)
                        elif k == b"DATA" and len(v) >= 1:
                            interior = bool(v[0] & 1)
                    cells[fid] = (world, gx, gy, interior)
                elif t == b"WRLD":
                    parent = None
                    for k, v in subs:
                        if k == b"WNAM" and len(v) >= 4:
                            parent = struct.unpack_from("<I", v)[0]
                    worlds[fid] = parent
                else:
                    base = None
                    pos = None
                    for k, v in subs:
                        if k == b"NAME" and len(v) >= 4:
                            base = struct.unpack_from("<I", v)[0]
                        elif k == b"DATA" and len(v) >= 12:
                            pos = struct.unpack_from("<3f", v)
                    refs[fid] = (cell, gtype_parent == 8 or bool(flags & 0x400), base, world, pos, bool(flags & 0x20))

    walk(20 + hsize, len(buf), None, None, 0)
    return {"masters": masters, "forms": forms, "cells": cells, "refs": refs, "worlds": worlds}


def plugin_index(name: str) -> dict:
    CACHE.mkdir(exist_ok=True)
    p = DATA / name
    st = p.stat()
    c = CACHE / f"{name}_{st.st_size}_{int(st.st_mtime)}.pkl"
    if c.is_file():
        return pickle.loads(c.read_bytes())
    d = index_plugin(p)
    c.write_bytes(pickle.dumps(d, protocol=pickle.HIGHEST_PROTOCOL))
    return d


class SaveIndex:
    """All forms of a load order, keyed by load-order form id."""

    def __init__(self, plugins: list[str]):
        self.plugins = plugins
        self.forms: dict[int, str] = {}
        self.cells: dict[int, tuple] = {}
        self.refs: dict[int, tuple] = {}
        self.worlds: dict[int, int | None] = {}
        order = {n.lower(): i for i, n in enumerate(plugins)}
        for i, name in enumerate(plugins):
            if not (DATA / name).is_file():
                continue
            d = plugin_index(name)
            mmap = [order.get(m.lower(), 0xFE) for m in d["masters"]] + [i]

            def remap(fid, mmap=mmap):
                if fid is None:
                    return None
                hi = fid >> 24
                if hi >= len(mmap):
                    hi = len(mmap) - 1
                return (mmap[hi] << 24) | (fid & 0xFFFFFF)

            for fid, t in d["forms"].items():
                self.forms[remap(fid)] = t
            for fid, (w, gx, gy, inter) in d["cells"].items():
                self.cells[remap(fid)] = (remap(w), gx, gy, inter)
            for fid, (c, pers, base, w, pos, deleted) in d["refs"].items():
                self.refs[remap(fid)] = (remap(c), pers, remap(base), remap(w), pos, deleted)
            for fid, parent in d["worlds"].items():
                self.worlds[remap(fid)] = remap(parent)


_CACHE: dict[tuple, SaveIndex] = {}


def load(plugins: list[str]) -> SaveIndex:
    k = tuple(p.lower() for p in plugins)
    if k not in _CACHE:
        _CACHE[k] = SaveIndex(plugins)
    return _CACHE[k]


if __name__ == "__main__":
    import sys, time
    t = time.time()
    for n in sys.argv[1:]:
        d = plugin_index(n)
        print(n, len(d["forms"]), len(d["cells"]), len(d["refs"]), d["masters"], round(time.time() - t, 1))
