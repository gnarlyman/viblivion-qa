"""What a container or creature can hold, from the master file: every item its lists can reach (AI-364).

A roll may still give nothing. This only rules places out: a wardrobe full of shirts is not worth opening for
a repair hammer."""

from __future__ import annotations

import mmap
import struct
from functools import lru_cache
from pathlib import Path

from vibqa.play import esm_names as E

_HOLDERS = {b"CONT", b"CREA", b"NPC_"}


def load(master: Path) -> dict[str, frozenset[str]]:
    """Holder base ID to the item IDs it can hold. A holder without a list is left out."""
    stat = master.stat()
    return _load(master, stat.st_size, stat.st_mtime_ns)


@lru_cache(maxsize=2)
def _load(master: Path, size: int, mtime_ns: int) -> dict[str, frozenset[str]]:
    lists: dict[int, list[int]] = {}
    holders: dict[int, list[int]] = {}
    with master.open("rb") as file, mmap.mmap(file.fileno(), 0, access=mmap.ACCESS_READ) as mapping:
        with memoryview(mapping) as buf:
            for kind, fid, data in E.group_records(_HOLDERS | {b"LVLI"}, buf, 0, len(buf)):
                refs = []
                for tag, raw in E._subrecords(data):
                    if tag == b"CNTO" and len(raw) == 8:
                        refs.append(struct.unpack_from("<I", raw)[0])
                    elif tag == b"LVLO" and len(raw) == 12:
                        refs.append(struct.unpack_from("<I", raw, 4)[0])
                (lists if kind == b"LVLI" else holders)[fid] = refs
    done: dict[int, frozenset[str]] = {}

    def leaves(ref: int, path: frozenset[int]) -> frozenset[str]:
        if ref not in lists:
            return frozenset({f"{ref:08X}"})
        if ref in done:
            return done[ref]
        if ref in path:
            return frozenset()
        found: set[str] = set()
        for child in lists[ref]:
            found |= leaves(child, path | {ref})
        if not path:
            done[ref] = frozenset(found)
        return frozenset(found)

    return {f"{fid:08X}": frozenset().union(*(leaves(r, frozenset()) for r in refs)) if refs else frozenset()
            for fid, refs in holders.items()}
