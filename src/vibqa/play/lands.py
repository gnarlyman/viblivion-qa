"""Which map of the world a land uses, from its record in the game data (AI-906)."""

from __future__ import annotations

import struct
from functools import lru_cache
from pathlib import Path
from typing import Any

from vibqa.play import esm_names as E
from vibqa.play import protocol as P


@lru_cache(maxsize=2)
def _load(paths: E.Files, signature: str) -> dict[str, str]:
    out: dict[str, str] = {}
    for _, form, record in E.records(paths, {b"WRLD"}):
        parent = next((d for tag, d in E._subrecords(record) if tag == b"WNAM" and len(d) == 4), None)
        if parent:
            out[P.fmt_id(form)] = P.fmt_id(struct.unpack("<I", parent)[0])
    return out


def load(esm: Path, plugins: E.Plugins = None) -> dict[str, str]:
    """The land whose map each other one uses: every walled city that of Tamriel, and The Fringe that of the
    Shivering Isles."""
    return _load(*E.active(esm, plugins))


def of(session: Any) -> str | None:
    """The land whose map she opens here. None where that is not known, as inside a house."""
    world = getattr(session, "world", None)
    if not hasattr(world, "worldspace"):
        return None
    here = world.worldspace(session.cur.get("cell_id"))
    return (getattr(session, "lands", None) or {}).get(here, here)
