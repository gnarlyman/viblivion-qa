"""Cyrodiil's in-game world map, served from the local Oblivion installation."""

from __future__ import annotations

import io
import mmap
import struct
import zlib
from functools import lru_cache
from pathlib import Path

from PIL import Image

from vibqa.play import esm_names
from vibqa.web.ai import _sig

_ARCHIVE = "Oblivion - Textures - Compressed.bsa"
_ICON = r"menus\map\world\cyrodiil_resized.dds"


@lru_cache(maxsize=2)
def _bounds(master: Path, signature: tuple[int, int]) -> dict | None:
    """MapMenu uses the outside edges of the inclusive NW and SE cells in the WRLD record."""
    try:
        with master.open("rb") as file, mmap.mmap(file.fileno(), 0, access=mmap.ACCESS_READ) as data:
            with memoryview(data) as buf:
                for _, form, record in esm_names.group_records({b"WRLD"}, buf, 0, len(buf)):
                    if form != 0x3C:
                        continue
                    fields = dict(esm_names._subrecords(record))
                    if esm_names._zstr(fields[b"ICON"]).casefold() != _ICON:
                        return None
                    width, height, west, north, east, south = struct.unpack("<II4h", fields[b"MNAM"])
                    if width and height and west <= east and north >= south:
                        return dict(
                            width=width,
                            height=height,
                            west=west,
                            north=north + 1,
                            columns=east - west + 1,
                            rows=north - south + 1,
                        )
    except (OSError, ValueError, IndexError, KeyError, struct.error):
        pass
    return None


def bounds(master: Path | None) -> dict | None:
    if master and (stamp := _sig(master.with_name(_ARCHIVE))) != (0, 0):
        if area := _bounds(master, _sig(master)):
            return dict(area, url=f"/api/ai/hall/cyrodiil.jpg?v={stamp[0]}-{stamp[1]}")
    return None


def backdrop(master: Path | None) -> bytes | None:
    if master and bounds(master):
        archive = master.with_name(_ARCHIVE)
        return texture(archive, _sig(archive))
    return None


@lru_cache(maxsize=1)
def texture(archive: Path, signature: tuple[int, int]) -> bytes | None:
    """Decode just the full-resolution menu texture. Browsers cannot display DDS directly."""
    from vibqa.play import nif

    try:
        files = nif.Archive(archive)
        try:
            raw = files.read("textures\\" + _ICON)
        finally:
            files.data.close()
        if raw:
            with Image.open(io.BytesIO(raw), formats=["DDS"]) as image:
                if image.size != (2048, 2048):
                    return None
                out = io.BytesIO()
                image.convert("RGB").save(out, format="JPEG", quality=93)
                return out.getvalue()
    except (OSError, ValueError, IndexError, struct.error, zlib.error, NotImplementedError):
        pass
    return None
