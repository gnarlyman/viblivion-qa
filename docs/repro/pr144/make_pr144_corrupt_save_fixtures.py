"""Generate deterministic corrupt and edge-case .ess fixtures for viblivion PR #144.

Each fixture derives from a valid classic PC v0.125 TES4SAVEGAME ``.ess`` save
(defaulting to ``sandbox_config/Saves/weye.ess``) and isolates a single loader
guard added or tightened in ``new-coke/viblivion`` PR #144:

- ``zero_numeric_offset.ess``: ``inumericIDArrayOffset`` (``formIdsOffset``) = 0
  to exercise early abort in ``LoadGame`` before ``CleanupMaps()``.
- ``zero_plugin_count.ess``: ``pluginsNum`` (``savedCount``) = 0 to exercise
  ``LoadPluginList`` ``!savedCount`` rejection.
- ``empty_plugin_name.ess``: first plugin string length byte = 0 to exercise
  ``!ilength`` rejection.
- ``truncated_plugin_name.ess``: file truncated mid-way through the first plugin
  name to exercise short-read rejection in ``LoadPluginList``.
- ``embedded_null_plugin_name.ess``: embedded ``\\x00`` inside the first plugin
  string to exercise ``memchr(pfileName, 0, ilength)`` rejection.
- ``missing_plugin_warning.ess``: appends ``"MissingQA.esp"`` to the plugin list
  and shifts ``formIdsOffset`` by +14 bytes while keeping the save structurally
  valid (exercises F9 ``bDisplayMissingContentDialogue`` behavior).
- ``oob_index_eq_table_size.ess``: patches (or synthesizes) a ``CHANGE_REFR_MOVE``
  record whose location index equals ``formIdsNum`` (``ids.m_uiSize``) to test
  the ``index < ids.m_uiSize`` off-by-one bounds guard.
- ``truncated_header_10b.ess``: first 10 bytes (``b"TES4SAVEGA"``) to exercise
  ``LoadHeader`` ``Read(pheaderString, 12) != 12``.
- ``truncated_header_before_isize.ess``: first 34 bytes truncated right before
  the 4-byte ``isize`` field to exercise ``LoadHeader``
  ``ReadFile(apFile, &isize, 4) != 4``.
- ``truncated_player_data.ess``: valid 38-byte header with original ``isize``,
  truncated mid-way through the player summary/screenshot payload to exercise
  ``LoadGame`` ``isize > fileSize - pNewFile->Tell()`` and ``ReadSaveGameData``
  ``ReadFile(...) != aiSize`` (plus Round-2 ``GetSaveGameData`` uninitialized
  stack string handling on early return).
- ``tiny_isize_heap_overread.ess``: full-length save with ``isize`` at offset
  34 patched to ``4`` to reproduce the Round-2 ``ReadSaveGameData``
  ``CreateBuffer(4)`` / ``LoadGameData`` heap over-read past the 4-byte buffer.
- ``overflow_form_count.ess``: ``records_num`` (``iformCount`` at
  ``form_header_offset + 4``) set to ``0x20000000`` with valid
  ``formIdsOffset`` to exercise the 64-bit
  ``tableStart < dataStart + uint64_t(iformCount) * 12`` overflow guard.
- ``oob_numeric_id_count.ess``: ``formIdsNum`` patched past EOF to exercise the
  numeric ID table bounds check in ``LoadGame``.
- ``oob_world_id_count.ess``: ``worldSpacesNum`` patched to ``0x00100000`` to
  exercise the worldspace ID table bounds check in ``LoadGame``.
"""

from __future__ import annotations

import argparse
import struct
from dataclasses import dataclass
from pathlib import Path

ESS_MAGIC = b"TES4SAVEGAME"
HEADER_SIZE_OFFSET = 34
HEADER_DATA_OFFSET = 38
TINY_HEADER_ISIZE = 4
OVERFLOW_FORM_COUNT = 0x20000000
OOB_NUMERIC_ID_PAD = 16
OOB_WORLD_ID_COUNT = 0x00100000
MISSING_PLUGIN_NAME = b"MissingQA.esp"
CHANGE_REFR_MOVE = 0x00000004
CHANGE_FORM_FLAGS = 0x00000001
MOVED_REF_FORM_TYPES = frozenset({49, 50, 51})  # REFR, ACHR, ACRE
SYNTHETIC_OBSE_HEADER = b"OBSE\x01\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00"


@dataclass(frozen=True, slots=True)
class PluginEntry:
    """Byte span of a single length-prefixed plugin name in an ``.ess`` header."""

    len_offset: int
    name_len: int
    name: bytes


@dataclass(frozen=True, slots=True)
class ChangeRecordSpan:
    """Byte span and header fields of a single change record."""

    offset: int
    body_offset: int
    form_id: int
    form_type: int
    flags: int
    version: int
    data_size: int


@dataclass(frozen=True, slots=True)
class EssLayout:
    """Offsets needed to perform surgical, deterministic ``.ess`` mutations."""

    header_size_offset: int
    header_data_offset: int
    header_size: int
    plugins_count_offset: int
    plugins_count: int
    plugins: tuple[PluginEntry, ...]
    form_header_offset: int
    form_ids_offset: int
    records_num: int
    form_ids_count: int
    world_ids_count_offset: int
    world_ids_count: int
    change_records_offset: int
    change_records_end: int
    change_records: tuple[ChangeRecordSpan, ...]


def _skip_bstr(data: bytes, offset: int) -> tuple[int, int, bytes, int]:
    """Return ``(len_offset, name_len, raw_bytes, next_offset)`` for a uint8 bstring."""
    if offset >= len(data):
        raise ValueError(f"Unexpected EOF reading bstring length at offset {offset}")
    name_len = data[offset]
    start = offset + 1
    end = start + name_len
    if end > len(data):
        raise ValueError(f"Truncated bstring (len={name_len}) at offset {offset}")
    return offset, name_len, data[start:end], end


def parse_ess_layout(data: bytes) -> EssLayout:
    """Parse structural byte offsets from a classic PC v0.125 ``.ess`` buffer."""
    total_len = len(data)
    if total_len < 64 or data[:12] != ESS_MAGIC:
        raise ValueError("Input data is not a valid TES4SAVEGAME .ess file")

    off = 12 + 2 + 16 + 12  # magic + major/minor + exe SYSTEMTIME + hdr_ver/hdr_size/save_num
    (header_size,) = struct.unpack_from("<I", data, HEADER_SIZE_OFFSET)
    _, _, _, off = _skip_bstr(data, off)  # pc_name
    off += 2  # pc_level
    _, _, _, off = _skip_bstr(data, off)  # pc_location
    off += 8 + 16  # game_days, game_ticks, game SYSTEMTIME

    if off + 12 > total_len:
        raise ValueError("Truncated screenshot header")
    ss_size, ss_w, ss_h = struct.unpack_from("<III", data, off)
    off += 12
    pixel_bytes = ss_size - 8 if ss_size >= 8 and ss_size == 8 + (3 * ss_w * ss_h) else ss_size
    off += max(0, pixel_bytes)

    if off >= total_len:
        raise ValueError("Unexpected EOF reading plugin count")
    plugins_count_offset = off
    plugins_count = data[off]
    off += 1

    plugins: list[PluginEntry] = []
    for _ in range(plugins_count):
        len_off, name_len, raw_name, off = _skip_bstr(data, off)
        plugins.append(PluginEntry(len_offset=len_off, name_len=name_len, name=raw_name))

    form_header_offset = off
    if off + 40 > total_len:
        raise ValueError("Truncated form header")
    form_ids_offset, records_num = struct.unpack_from("<II", data, off)
    off += 40

    if form_ids_offset == 0 or form_ids_offset + 4 > total_len:
        raise ValueError(f"Invalid formIdsOffset={form_ids_offset} (file size={total_len})")
    (form_ids_count,) = struct.unpack_from("<I", data, form_ids_offset)
    world_ids_count_offset = form_ids_offset + 4 + (4 * form_ids_count)
    if world_ids_count_offset > total_len:
        raise ValueError(f"Truncated formIds table at offset {form_ids_offset}")
    if world_ids_count_offset + 4 > total_len:
        raise ValueError(f"Truncated worldIds count at offset {world_ids_count_offset}")
    (world_ids_count,) = struct.unpack_from("<I", data, world_ids_count_offset)
    if world_ids_count_offset + 4 + (4 * world_ids_count) > total_len:
        raise ValueError(f"Truncated worldIds table at offset {world_ids_count_offset}")

    # Skip globals, 4 pre-created sections, pc_combat_count, created forms, and 4 post-created sections.
    (globals_n,) = struct.unpack_from("<H", data, off)
    off += 2 + (8 * globals_n)
    for _ in range(4):
        (sec_sz,) = struct.unpack_from("<H", data, off)
        off += 2 + sec_sz
    off += 4  # pc_combat_count
    (created_n,) = struct.unpack_from("<I", data, off)
    off += 4
    for _ in range(created_n):
        (dsize,) = struct.unpack_from("<I", data, off + 4)
        off += 20 + dsize
    for _ in range(4):
        (sec_sz,) = struct.unpack_from("<H", data, off)
        off += 2 + sec_sz

    change_records_offset = off
    if form_ids_offset < change_records_offset + (12 * records_num):
        raise ValueError(
            f"Invalid records_num={records_num}: headers end past formIdsOffset={form_ids_offset}"
        )
    records: list[ChangeRecordSpan] = []
    for _ in range(records_num):
        if off + 12 > total_len:
            raise ValueError(f"Truncated change record header at offset {off}")
        rfid, rtype, rflags, rver, rsize = struct.unpack_from("<IBIBH", data, off)
        body_off = off + 12
        if body_off + rsize > total_len:
            raise ValueError(f"Truncated change record body at offset {off}")
        records.append(
            ChangeRecordSpan(
                offset=off,
                body_offset=body_off,
                form_id=int(rfid),
                form_type=int(rtype),
                flags=int(rflags),
                version=int(rver),
                data_size=int(rsize),
            )
        )
        off = body_off + rsize

    return EssLayout(
        header_size_offset=HEADER_SIZE_OFFSET,
        header_data_offset=HEADER_DATA_OFFSET,
        header_size=header_size,
        plugins_count_offset=plugins_count_offset,
        plugins_count=plugins_count,
        plugins=tuple(plugins),
        form_header_offset=form_header_offset,
        form_ids_offset=form_ids_offset,
        records_num=records_num,
        form_ids_count=form_ids_count,
        world_ids_count_offset=world_ids_count_offset,
        world_ids_count=world_ids_count,
        change_records_offset=change_records_offset,
        change_records_end=off,
        change_records=tuple(records),
    )


def build_zero_numeric_offset(data: bytes, layout: EssLayout) -> bytes:
    """Set ``formIdsOffset`` (``inumericIDArrayOffset``) to 0."""
    buf = bytearray(data)
    struct.pack_into("<I", buf, layout.form_header_offset, 0)
    return bytes(buf)


def build_zero_plugin_count(data: bytes, layout: EssLayout) -> bytes:
    """Set ``pluginsNum`` (``savedCount``) to 0."""
    buf = bytearray(data)
    buf[layout.plugins_count_offset] = 0
    return bytes(buf)


def build_empty_plugin_name(data: bytes, layout: EssLayout) -> bytes:
    """Set the first plugin's uint8 length prefix to 0."""
    if not layout.plugins:
        raise ValueError("Source save has no plugins")
    buf = bytearray(data)
    buf[layout.plugins[0].len_offset] = 0
    return bytes(buf)


def build_truncated_plugin_name(data: bytes, layout: EssLayout) -> bytes:
    """Truncate the file mid-way through the first plugin name."""
    if not layout.plugins:
        raise ValueError("Source save has no plugins")
    first = layout.plugins[0]
    if first.name_len < 2:
        raise ValueError(f"First plugin name too short to truncate mid-string: {first.name!r}")
    keep_bytes = first.name_len // 2
    cut_at = first.len_offset + 1 + keep_bytes
    return data[:cut_at]


def build_embedded_null_plugin_name(data: bytes, layout: EssLayout) -> bytes:
    """Insert a NUL byte inside the first plugin string while keeping its length."""
    if not layout.plugins:
        raise ValueError("Source save has no plugins")
    first = layout.plugins[0]
    if first.name_len < 2:
        raise ValueError(f"First plugin name too short for embedded NUL: {first.name!r}")
    null_index = first.name_len // 2
    buf = bytearray(data)
    buf[first.len_offset + 1 + null_index] = 0
    return bytes(buf)


def build_missing_plugin_warning(data: bytes, layout: EssLayout) -> bytes:
    """Append ``MissingQA.esp`` to the plugin list and shift ``formIdsOffset`` by +14."""
    if layout.plugins_count >= 255:
        raise ValueError("Source save already has the maximum 255 plugins")
    addition = bytes([len(MISSING_PLUGIN_NAME)]) + MISSING_PLUGIN_NAME
    delta = len(addition)
    if delta != 14:
        raise AssertionError(f"Expected +14 byte plugin entry delta, got {delta}")

    buf = bytearray(data[: layout.form_header_offset])
    buf[layout.plugins_count_offset] = layout.plugins_count + 1
    buf.extend(addition)
    buf.extend(data[layout.form_header_offset :])
    struct.pack_into("<I", buf, layout.form_header_offset + delta, layout.form_ids_offset + delta)
    return bytes(buf)


def find_moved_ref_record(data: bytes, layout: EssLayout) -> ChangeRecordSpan | None:
    """Find a clean ``CHANGE_REFR_MOVE`` record whose cell iref is in ``(0, formIdsNum)``."""
    exact_match: ChangeRecordSpan | None = None
    fallback_match: ChangeRecordSpan | None = None
    for rec in layout.change_records:
        if rec.form_type not in MOVED_REF_FORM_TYPES:
            continue
        if (rec.flags & CHANGE_REFR_MOVE) == 0 or (rec.flags & CHANGE_FORM_FLAGS) != 0:
            continue
        if rec.data_size < 28:
            continue
        (cell_idx,) = struct.unpack_from("<I", data, rec.body_offset)
        if not (0 < cell_idx < layout.form_ids_count):
            continue
        if rec.flags == CHANGE_REFR_MOVE and rec.data_size == 28:
            exact_match = rec
            break
        if fallback_match is None:
            fallback_match = rec
    return exact_match if exact_match is not None else fallback_match


def build_oob_index_eq_table_size(data: bytes, layout: EssLayout) -> bytes:
    """Set a moved-ref cell location index equal to ``formIdsNum`` (``ids.m_uiSize``).

    Prefers patching an existing clean ``CHANGE_REFR_MOVE`` record in place; if the
    input save has none, appends a synthetic 28-byte ``REFR`` move record and shifts
    ``formIdsOffset`` accordingly.
    """
    target_idx = layout.form_ids_count
    rec = find_moved_ref_record(data, layout)
    if rec is not None:
        buf = bytearray(data)
        struct.pack_into("<I", buf, rec.body_offset, target_idx)
        return bytes(buf)

    # Synthesize a minimal REFR CHANGE_REFR_MOVE record appended after existing records.
    used_fids = {r.form_id for r in layout.change_records}
    synth_fid = 0x00001000
    while synth_fid in used_fids:
        synth_fid += 1
    body = struct.pack("<I6f", target_idx, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0)
    header = struct.pack("<IBIBH", synth_fid, 49, CHANGE_REFR_MOVE, 0x7D, len(body))
    synth_rec = header + body
    delta = len(synth_rec)

    buf = bytearray(data[: layout.change_records_end])
    buf.extend(synth_rec)
    buf.extend(data[layout.change_records_end :])
    struct.pack_into("<I", buf, layout.form_header_offset, layout.form_ids_offset + delta)
    struct.pack_into("<I", buf, layout.form_header_offset + 4, layout.records_num + 1)
    return bytes(buf)


def build_truncated_header_10b(data: bytes) -> bytes:
    """Keep only the first 10 bytes (``b'TES4SAVEGA'``)."""
    if len(data) < 10:
        raise ValueError("Source save is shorter than 10 bytes")
    return data[:10]


def build_truncated_header_before_isize(data: bytes) -> bytes:
    """Keep only the first 34 bytes, truncating right before ``isize``."""
    if len(data) < HEADER_SIZE_OFFSET:
        raise ValueError(f"Source save is shorter than {HEADER_SIZE_OFFSET} bytes")
    return data[:HEADER_SIZE_OFFSET]


def build_truncated_player_data(data: bytes, layout: EssLayout) -> bytes:
    """Keep the 38-byte header with original ``isize`` and cut mid-payload."""
    if layout.header_size < 2:
        raise ValueError(f"Source save header_size too small to truncate: {layout.header_size}")
    cut_at = layout.header_data_offset + (layout.header_size // 2)
    if cut_at > len(data):
        raise ValueError(f"Source save shorter than computed payload cut {cut_at}")
    return data[:cut_at]


def build_tiny_isize_heap_overread(data: bytes, layout: EssLayout) -> bytes:
    """Patch ``isize`` at offset 34 to ``4`` while keeping the full file intact."""
    buf = bytearray(data)
    struct.pack_into("<I", buf, layout.header_size_offset, TINY_HEADER_ISIZE)
    return bytes(buf)


def build_overflow_form_count(data: bytes, layout: EssLayout) -> bytes:
    """Patch ``records_num`` (``iformCount``) to ``0x20000000`` with valid ``formIdsOffset``."""
    buf = bytearray(data)
    struct.pack_into("<I", buf, layout.form_header_offset + 4, OVERFLOW_FORM_COUNT)
    return bytes(buf)


def build_oob_numeric_id_count(data: bytes, layout: EssLayout) -> bytes:
    """Patch ``formIdsNum`` so the numeric ID table extends past EOF."""
    oob_count = ((len(data) - layout.form_ids_offset) // 4) + OOB_NUMERIC_ID_PAD
    buf = bytearray(data)
    struct.pack_into("<I", buf, layout.form_ids_offset, oob_count)
    return bytes(buf)


def build_oob_world_id_count(data: bytes, layout: EssLayout) -> bytes:
    """Patch ``worldSpacesNum`` to ``0x00100000`` so the world ID table extends past EOF."""
    buf = bytearray(data)
    struct.pack_into("<I", buf, layout.world_ids_count_offset, OOB_WORLD_ID_COUNT)
    return bytes(buf)


def generate_pr144_fixtures(
    source_ess: Path,
    out_dir: Path,
    *,
    with_obse: bool = False,
) -> dict[str, Path]:
    """Generate all PR #144 corrupt/edge-case ``.ess`` fixtures into ``out_dir``."""
    data = source_ess.read_bytes()
    layout = parse_ess_layout(data)
    out_dir.mkdir(parents=True, exist_ok=True)

    builders = {
        "zero_numeric_offset.ess": build_zero_numeric_offset(data, layout),
        "zero_plugin_count.ess": build_zero_plugin_count(data, layout),
        "empty_plugin_name.ess": build_empty_plugin_name(data, layout),
        "truncated_plugin_name.ess": build_truncated_plugin_name(data, layout),
        "embedded_null_plugin_name.ess": build_embedded_null_plugin_name(data, layout),
        "missing_plugin_warning.ess": build_missing_plugin_warning(data, layout),
        "oob_index_eq_table_size.ess": build_oob_index_eq_table_size(data, layout),
        "truncated_header_10b.ess": build_truncated_header_10b(data),
        "truncated_header_before_isize.ess": build_truncated_header_before_isize(data),
        "truncated_player_data.ess": build_truncated_player_data(data, layout),
        "tiny_isize_heap_overread.ess": build_tiny_isize_heap_overread(data, layout),
        "overflow_form_count.ess": build_overflow_form_count(data, layout),
        "oob_numeric_id_count.ess": build_oob_numeric_id_count(data, layout),
        "oob_world_id_count.ess": build_oob_world_id_count(data, layout),
    }

    written: dict[str, Path] = {}
    for filename, payload in builders.items():
        dest = out_dir / filename
        dest.write_bytes(payload)
        written[filename] = dest
        if with_obse:
            obse_dest = dest.with_suffix(".obse")
            obse_dest.write_bytes(SYNTHETIC_OBSE_HEADER)
            written[obse_dest.name] = obse_dest
    return written


def _default_source_ess() -> Path:
    return Path(__file__).resolve().parents[3] / "sandbox_config" / "Saves" / "weye.ess"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--source",
        type=Path,
        default=_default_source_ess(),
        help="Path to a valid classic PC v0.125 .ess seed save (default: sandbox_config/Saves/weye.ess)",
    )
    parser.add_argument(
        "--out-dir",
        type=Path,
        required=True,
        help="Output directory for generated PR #144 fixtures",
    )
    parser.add_argument(
        "--with-obse",
        action="store_true",
        help="Also emit minimal matching .obse co-save files next to each fixture",
    )
    args = parser.parse_args(argv)
    written = generate_pr144_fixtures(args.source, args.out_dir, with_obse=args.with_obse)
    for name, path in sorted(written.items()):
        print(f"{name}: {path} ({path.stat().st_size} bytes)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
