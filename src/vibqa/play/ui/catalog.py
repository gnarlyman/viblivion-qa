"""The game's own list of things, read once for each folder of game data."""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path
from typing import Any

from vibqa.play.state import ItemCatalog, ItemRecord


@lru_cache(maxsize=2)
def _load(data_dir: Path, stamp: int) -> ItemCatalog:
    return ItemCatalog.load_data_dir(data_dir)


@lru_cache(maxsize=2)
def _kinds(data_dir: Path, stamp: int) -> dict[str, tuple[ItemRecord, ...]]:
    out: dict[str, dict[Any, ItemRecord]] = {}
    for r in _load(data_dir, stamp).records.values():
        if r.slot:
            alike = r.rating, r.slot, r.skill, r.enchanted, r.weight
            out.setdefault(r.name.casefold(), {}).setdefault(alike, r)
    return {name: tuple(kinds.values()) for name, kinds in out.items()}


def _master(game_dir: Path | None) -> tuple[Path, int] | None:
    data = Path(game_dir) / "Data" if game_dir else None
    master = data / "Oblivion.esm" if data else None
    return (data, master.stat().st_mtime_ns) if master and master.is_file() else None


def official(game_dir: Path | None) -> ItemCatalog | None:
    """What `game_dir` has in its Data folder, or None without a master file there."""
    found = _master(game_dir)
    return _load(*found) if found else None


def by_name(game_dir: Path | None) -> dict[str, tuple[ItemRecord, ...]]:
    """Name to the kinds of gear and tools that bear it, one for each that differs."""
    found = _master(game_dir)
    return _kinds(*found) if found else {}
