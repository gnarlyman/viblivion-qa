"""Quest definitions from TES4 files. A completion flag describes a possible stage result."""

from __future__ import annotations

import mmap
import struct
import zlib
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from pathlib import Path
from types import MappingProxyType

from vibqa.play.state import ItemCatalog
from vibqa.play.state.catalog import _subrecords

_HEADER = struct.Struct("<4sIII4x")


@dataclass(frozen=True, slots=True)
class QuestStage:
    number: int
    logs: tuple[str, ...]
    completes: bool

    @property
    def has_log(self) -> bool:
        return bool(self.logs)


@dataclass(frozen=True, slots=True)
class QuestRecord:
    form_id: str
    editor_id: str
    name: str
    stages: tuple[QuestStage, ...]


@dataclass(frozen=True, slots=True)
class QuestIndex:
    records: Mapping[str, QuestRecord]

    def __post_init__(self):
        object.__setattr__(self, "records", MappingProxyType(dict(self.records)))

    def get(self, quest: str) -> QuestRecord | None:
        return self.records.get(quest.upper().removeprefix("0X").zfill(8))

    def stage(self, quest: str, number: int) -> QuestStage | None:
        record = self.get(quest)
        return next((s for s in record.stages if s.number == number), None) if record else None

    @classmethod
    def load(cls, path: Path) -> QuestIndex:
        records = {}
        _read(path, records, {})
        return cls(records)

    @classmethod
    def load_sandbox(cls, data_dir: Path, plugins_file: Path) -> QuestIndex:
        """Use the game's sandbox membership, independent of the desktop player's plugins."""
        if not plugins_file.is_file():
            return cls.load_data_dir(data_dir)
        names = {
            line.strip().lstrip("*").casefold()
            for line in plugins_file.read_text(encoding="utf-8-sig", errors="replace").splitlines()
        }
        files = sorted(
            (
                p
                for p in data_dir.iterdir()
                if p.name.casefold() in names and p.suffix.lower() in {".esm", ".esp"}
            ),
            key=lambda p: p.name.casefold(),
            reverse=True,
        )
        files.sort(key=lambda p: (p.suffix.lower() != ".esm", p.stat().st_mtime_ns))
        return cls.load_data_dir(data_dir, files)

    @classmethod
    def load_data_dir(cls, data_dir: Path, plugins: Iterable[str | Path] | None = None) -> QuestIndex:
        records = {}
        slots = {}
        for index, path in enumerate(ItemCatalog.load_order(data_dir, plugins)):
            _read(path, records, slots)
            slots[path.name.casefold()] = index
        return cls(records)


def _text(value):
    return value.split(b"\0", 1)[0].decode("cp1252", "replace").strip()


def _quest(form, body):
    editor = name = ""
    logs = {}
    completes = set()
    stage = None
    for tag, value in _subrecords(body):
        if tag == b"EDID":
            editor = _text(value)
        elif tag == b"FULL" and not name:
            name = _text(value)
        elif tag == b"INDX":
            if len(value) != 2:
                raise ValueError("Invalid QUST stage number")
            stage = int.from_bytes(value, "little")
            logs.setdefault(stage, [])
        elif stage is not None and tag == b"QSDT" and value and value[0] & 1:
            completes.add(stage)
        elif stage is not None and tag == b"CNAM" and (line := _text(value)):
            logs[stage].append(line)
    stages = tuple(QuestStage(n, tuple(lines), n in completes) for n, lines in sorted(logs.items()))
    return QuestRecord(form, editor, name or editor, stages)


def _records(data, pos, end, *, grouped=False):
    while pos < end:
        if pos + _HEADER.size > end:
            raise ValueError("Truncated TES4 record header")
        tag, size, flags, form = _HEADER.unpack_from(data, pos)
        start = pos + _HEADER.size
        pos = (pos if tag == b"GRUP" else start) + size
        if not start <= pos <= end:
            raise ValueError("Invalid TES4 record length")
        if tag == b"GRUP":
            if not grouped and flags.to_bytes(4, "little") == b"QUST" and form == 0:
                yield from _records(data, start, pos, grouped=True)
        elif tag in (b"TES4", b"QUST"):
            yield tag, flags, form, data[start:pos]


def _inflate(body):
    size = int.from_bytes(body[:4], "little")
    if not 0 < size <= 16 * 1024 * 1024:
        raise ValueError("Invalid compressed QUST size")
    decoder = zlib.decompressobj()
    try:
        raw = decoder.decompress(body[4:], size + 1)
    except zlib.error as exc:
        raise ValueError("Invalid compressed QUST") from exc
    if not decoder.eof or len(raw) != size:
        raise ValueError("Truncated compressed QUST")
    return raw


def _read(path, records, slots):
    with path.open("rb") as stream, mmap.mmap(stream.fileno(), 0, access=mmap.ACCESS_READ) as data:
        remap = None if slots else (0,)
        for tag, flags, fid, body in _records(data, 0, len(data)):
            if tag == b"TES4":
                masters = [_text(v).casefold() for k, v in _subrecords(body) if k == b"MAST"]
                if any(m not in slots for m in masters):
                    raise ValueError(f"Missing or out-of-order master in {path.name}")
                remap = tuple(slots[m] for m in masters) + (len(slots),)
                continue
            if remap is None or fid >> 24 >= len(remap):
                raise ValueError(f"Invalid quest master index in {path.name}")
            form = f"{(remap[fid >> 24] << 24) | (fid & 0xFFFFFF):08X}"
            if flags & 0x20:
                records.pop(form, None)
            else:
                records[form] = _quest(form, _inflate(body) if flags & 0x40000 else body)
        if remap is None:
            raise ValueError(f"Missing TES4 header in {path.name}")
