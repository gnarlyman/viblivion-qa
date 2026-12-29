"""Which map of the world a land uses, from its record in the game data (AI-906)."""

from __future__ import annotations

import struct
import zlib
from functools import lru_cache
from pathlib import Path
from typing import Any

from vibqa.play import esm_names as E
from vibqa.play import protocol as P


@lru_cache(maxsize=2)
def _load(path: Path, _size: int, _mtime: int) -> dict[str, str]:
    """Only the worldspaces are read, and what lies in them is passed over."""
    out: dict[str, str] = {}
    with path.open("rb") as f:
        def head(at: int) -> tuple[bytes, int]:
            f.seek(at)
            h = f.read(20)
            return h, struct.unpack_from("<I", h, 4)[0] if len(h) == 20 else 0

        end = f.seek(0, 2)
        at = 20 + head(0)[1]
        while at < end:
            group, size = head(at)
            if size < 20:
                break
            row, stop = at + 20, at + size if group[8:12] == b"WRLD" else 0
            while row < stop:
                h, n = head(row)
                if h[:4] == b"GRUP":
                    row += max(n, 20)
                    continue
                flags, ref = struct.unpack_from("<II", h, 8)
                f.seek(row + 20)
                raw = f.read(n)
                if flags & 0x40000:
                    raw = zlib.decompress(raw[4:])
                parent = next((d for tag, d in E._subrecords(raw) if tag == b"WNAM" and len(d) == 4), None)
                if parent:
                    out[P.fmt_id(ref)] = P.fmt_id(struct.unpack("<I", parent)[0])
                row += 20 + n
            at += size
    return out


def load(esm: Path) -> dict[str, str]:
    """The land whose map each other one uses: every walled city that of Tamriel, and The Fringe that of the
    Shivering Isles."""
    st = esm.stat()
    return _load(esm, st.st_size, st.st_mtime_ns)


def of(session: Any) -> str | None:
    """The land whose map she opens here. None where that is not known, as inside a house."""
    world = getattr(session, "world", None)
    if not hasattr(world, "worldspace"):
        return None
    here = world.worldspace(session.cur.get("cell_id"))
    return (getattr(session, "lands", None) or {}).get(here, here)
