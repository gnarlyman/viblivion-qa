"""Oblivion Mod Manager (`.omod`) archive inspection and unpacking.

An `.omod` file is a ZIP container with:
- `config`: binary metadata (version 0..4, name, version, author, description, compression type)
- `plugins.crc` + `plugins` (optional): concatenated plugin files (`.esp`/`.esm`)
- `data.crc` + `data` (optional): concatenated data files (`meshes/`, `textures/`, `menus/`, etc.)
- `script`, `readme`, `image` (optional): OBMM install wizard script, documentation, and preview image

Compression types inside `plugins` / `data`:
- `0` (`SevenZip`): 5-byte LZMA1 properties followed by a raw LZMA1 stream (total uncompressed size
  is the sum of sizes in the matching `*.crc` table).
- `1` (`Zip`): canonical OBMM wraps the concatenated stream in a nested ZIP containing a single
  entry named `"a"`; raw Deflate / zlib streams are also accepted as a fallback.

All streams are extracted sequentially in bounded chunks and every file's exact byte size and
IEEE CRC-32 are verified against `*.crc`.
"""

from __future__ import annotations

import io
import lzma
import re
import shutil
import stat
import struct
import tempfile
import zipfile
import zlib
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path
from typing import BinaryIO

from vibqa.mods.unpack import (
    KEEP_FREE,
    MAX_FILES,
    MAX_UNPACKED,
    Entry,
    UnpackError,
    _check_path,
    _verify_unpacked,
)

COMPRESSION_SEVENZIP = 0
COMPRESSION_ZIP = 1
_CHUNK = 64 * 1024
_SPOOL_MAX = 16 * 1024 * 1024
_MAX_LZMA_DICT = 256 * 1024 * 1024  # OBMM max is 64 MiB (1 << 26); guard against OOM headers
_CONTROL_ENTRIES = frozenset({"config", "plugins.crc", "plugins", "data.crc", "data"})
_SCRIPT_TYPES = {
    0x00: "obmm",
    0x01: "obmm",
    0x02: "csharp",
    0x03: "vb",
    0x04: "python",
}
_HINT_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("ini_edits", re.compile(r"(?:EditINI\s*\(|^\s*EditINI\b)", re.IGNORECASE)),
    ("install_folders", re.compile(r"(?:InstallDataFolder|CopyDataFolder)\b", re.IGNORECASE)),
    ("copy_files", re.compile(r"(?:InstallDataFile|CopyDataFile)\b", re.IGNORECASE)),
    ("exclusions", re.compile(r"(?:DontInstall|CancelDataFileCopy)\b", re.IGNORECASE)),
)


@dataclass(frozen=True, slots=True)
class OmodConfig:
    version: int
    name: str
    major: int
    minor: int
    build: int
    author: str
    email: str
    website: str
    description: str
    creation_time: int | str
    compression_type: int

    @property
    def version_text(self) -> str:
        if self.version >= 1 and self.build >= 0:
            return f"{self.major}.{self.minor}.{self.build}"
        return f"{self.major}.{self.minor}"

    @property
    def compression_name(self) -> str:
        if self.compression_type == COMPRESSION_SEVENZIP:
            return "LZMA"
        if self.compression_type == COMPRESSION_ZIP:
            return "Zip/Deflate"
        return f"unknown({self.compression_type})"


@dataclass(frozen=True, slots=True)
class OmodEntry:
    path: str  # validated forward-slash relative path
    crc32: int
    size: int
    stream_kind: str  # "plugins" or "data"


@dataclass(frozen=True, slots=True)
class OmodInfo:
    config: OmodConfig
    plugins: tuple[OmodEntry, ...]
    data: tuple[OmodEntry, ...]
    script_type: str | None = None
    script_text: str | None = None
    readme_text: str | None = None

    @property
    def all_entries(self) -> tuple[OmodEntry, ...]:
        return (*self.plugins, *self.data)


def _read_exact(bio: io.BytesIO, n: int, what: str) -> bytes:
    raw = bio.read(n)
    if len(raw) != n:
        raise UnpackError(f"Truncated OMOD {what}")
    return raw


def _read_7bit_int(bio: io.BytesIO, what: str) -> int:
    result = 0
    shift = 0
    while True:
        byte = _read_exact(bio, 1, what)[0]
        result |= (byte & 0x7F) << shift
        if not (byte & 0x80):
            return result
        shift += 7
        if shift >= 35:
            raise UnpackError(f"Malformed 7-bit integer in OMOD {what}")


def _read_dotnet_bytes(bio: io.BytesIO, what: str) -> bytes:
    length = _read_7bit_int(bio, what)
    if length < 0:
        raise UnpackError(f"Negative string length in OMOD {what}")
    return _read_exact(bio, length, what)


def _read_dotnet_str(bio: io.BytesIO, what: str) -> str:
    return _read_dotnet_bytes(bio, what).decode("utf-8", errors="replace")


def parse_config(raw: bytes) -> OmodConfig:
    """Parse an OMOD binary `config` stream (versions 0..4)."""
    bio = io.BytesIO(raw)
    version = _read_exact(bio, 1, "config")[0]
    name = _read_dotnet_str(bio, "config")
    major, minor = struct.unpack("<ii", _read_exact(bio, 8, "config"))
    author = _read_dotnet_str(bio, "config")
    email = _read_dotnet_str(bio, "config")
    website = _read_dotnet_str(bio, "config")
    description = _read_dotnet_str(bio, "config")
    creation_time: int | str
    if version >= 2:
        creation_time = struct.unpack("<q", _read_exact(bio, 8, "config"))[0]
    else:
        creation_time = _read_dotnet_str(bio, "config")
    compression_type = _read_exact(bio, 1, "config")[0]
    if compression_type not in (COMPRESSION_SEVENZIP, COMPRESSION_ZIP):
        raise UnpackError(f"Unsupported OMOD compression type: {compression_type}")
    build = struct.unpack("<i", _read_exact(bio, 4, "config"))[0] if version >= 1 else -1
    return OmodConfig(
        version=version,
        name=name,
        major=major,
        minor=minor,
        build=build,
        author=author,
        email=email,
        website=website,
        description=description,
        creation_time=creation_time,
        compression_type=compression_type,
    )


def parse_crc(raw: bytes, stream_kind: str) -> list[OmodEntry]:
    """Parse an OMOD `plugins.crc` or `data.crc` entry table and validate every path and size."""
    bio = io.BytesIO(raw)
    total_len = len(raw)
    entries: list[OmodEntry] = []
    while bio.tell() < total_len:
        raw_path = _read_dotnet_str(bio, f"{stream_kind}.crc")
        crc32, size = struct.unpack("<Iq", _read_exact(bio, 12, f"{stream_kind}.crc"))
        if size < 0:
            raise UnpackError(f"Negative file size in OMOD {stream_kind}.crc for {raw_path!r}")
        path = _check_path(raw_path)
        entries.append(OmodEntry(path=path, crc32=crc32, size=size, stream_kind=stream_kind))
        if len(entries) > MAX_FILES:
            raise UnpackError(f"The archive has more than {MAX_FILES:,} files")
    return entries


def _check_zip_info(info: zipfile.ZipInfo) -> None:
    if info.flag_bits & 0x1:
        raise UnpackError("The archive is password protected")
    if info.create_system == 3 and stat.S_ISLNK(info.external_attr >> 16):
        raise UnpackError(f"The archive contains a link: {info.filename!r}")


def _index_omod_members(zf: zipfile.ZipFile) -> dict[str, zipfile.ZipInfo]:
    members: dict[str, zipfile.ZipInfo] = {}
    for info in zf.infolist():
        _check_zip_info(info)
        key = info.filename.replace("\\", "/").strip("/").lower()
        if key in _CONTROL_ENTRIES and key in members:
            raise UnpackError(f"Duplicate OMOD control entry: {info.filename!r}")
        members.setdefault(key, info)
    return members


def _decode_script(raw: bytes, config_version: int) -> tuple[str, str]:
    """Decode an OBMM `script` member into (script_type, text)."""
    bio = io.BytesIO(raw)
    try:
        payload = _read_dotnet_bytes(bio, "script")
    except UnpackError:
        payload = raw
    if not payload:
        return "obmm", ""
    # OBMM config v3+ prefixes script text with a 1-byte ScriptType enum (0/1=OBMM, 2=C#, 3=VB, 4=Python).
    if config_version >= 3 and payload[0] in _SCRIPT_TYPES:
        return _SCRIPT_TYPES[payload[0]], payload[1:].decode("utf-8", errors="replace")
    if payload[0] < 0x09 and payload[0] in _SCRIPT_TYPES:
        return _SCRIPT_TYPES[payload[0]], payload[1:].decode("utf-8", errors="replace")
    return "obmm", payload.decode("utf-8", errors="replace")


def _decode_readme(raw: bytes) -> str:
    bio = io.BytesIO(raw)
    try:
        payload = _read_dotnet_bytes(bio, "readme")
    except UnpackError:
        payload = raw
    return payload.decode("utf-8", errors="replace")


def _validate_entries(
    plugins: list[OmodEntry], data: list[OmodEntry], members: dict[str, zipfile.ZipInfo]
) -> list[OmodEntry]:
    for kind, items in (("plugins", plugins), ("data", data)):
        has_stream = kind in members and members[kind].file_size > 0
        if items and kind not in members:
            raise UnpackError(f"OMOD archive has {kind}.crc without matching {kind} stream")
        if has_stream and f"{kind}.crc" not in members:
            raise UnpackError(f"OMOD archive has {kind} stream without matching {kind}.crc")

    combined = [*plugins, *data]
    if not combined:
        raise UnpackError("The archive is empty")
    if len(combined) > MAX_FILES:
        raise UnpackError(f"The archive has more than {MAX_FILES:,} files")

    seen: set[str] = set()
    dirs: set[str] = set()
    total_size = 0
    for item in combined:
        low = item.path.lower()
        if low in seen:
            raise UnpackError(f"The archive contains the same file twice: {item.path!r}")
        seen.add(low)
        parts = low.split("/")
        for depth in range(1, len(parts)):
            dirs.add("/".join(parts[:depth]))
        total_size += item.size
        if total_size > MAX_UNPACKED:
            raise UnpackError(f"The archive unpacks to more than {MAX_UNPACKED // 1024**3} GB")

    conflict = seen & dirs
    if conflict:
        raise UnpackError(f"OMOD archive has conflicting file and folder path: {next(iter(conflict))!r}")
    return combined


def _open_omod_zip(archive: Path) -> zipfile.ZipFile:
    try:
        return zipfile.ZipFile(archive, "r")
    except (OSError, zipfile.BadZipFile, zlib.error, RuntimeError) as exc:
        raise UnpackError(f"Invalid OMOD archive {archive.name!r}: {exc}") from None


def _parse_omod_zip(zf: zipfile.ZipFile, *, include_meta: bool = False) -> OmodInfo:
    try:
        members = _index_omod_members(zf)
        if "config" not in members:
            raise UnpackError("OMOD archive is missing its 'config' entry")
        config = parse_config(zf.read(members["config"]))
        plugins = parse_crc(zf.read(members["plugins.crc"]), "plugins") if "plugins.crc" in members else []
        data = parse_crc(zf.read(members["data.crc"]), "data") if "data.crc" in members else []
        _validate_entries(plugins, data, members)
        script_type: str | None = None
        script_text: str | None = None
        readme_text: str | None = None
        if include_meta:
            if "script" in members:
                script_type, script_text = _decode_script(zf.read(members["script"]), config.version)
            if "readme" in members:
                readme_text = _decode_readme(zf.read(members["readme"]))
    except UnpackError:
        raise
    except (OSError, zipfile.BadZipFile, zlib.error, RuntimeError) as exc:
        raise UnpackError(f"Failed to read OMOD archive: {exc}") from None
    return OmodInfo(
        config=config,
        plugins=tuple(plugins),
        data=tuple(data),
        script_type=script_type,
        script_text=script_text,
        readme_text=readme_text,
    )


def inspect_omod(archive: Path) -> OmodInfo:
    """Parse OMOD metadata, entry tables, and optional install script/readme."""
    with _open_omod_zip(archive) as zf:
        return _parse_omod_zip(zf, include_meta=True)


def list_omod(archive: Path) -> list[Entry]:
    """List every validated file entry in an `.omod` archive without decompressing payload streams."""
    with _open_omod_zip(archive) as zf:
        info = _parse_omod_zip(zf, include_meta=False)
    return [Entry(item.path, item.size) for item in info.all_entries]


class _LzmaStreamReader:
    """Streaming reader over OBMM's `5-byte props + raw LZMA1` payload."""

    def __init__(self, raw: BinaryIO, total_size: int) -> None:
        self._raw = raw
        self._total_size = total_size
        self._eof = total_size == 0
        self._buf = bytearray()
        self._dec: lzma.LZMADecompressor | None = None
        if total_size == 0:
            return
        props = raw.read(5)
        if len(props) != 5:
            raise UnpackError("OMOD LZMA stream is truncated before 5-byte properties header")
        if props[0] >= 225:
            raise UnpackError(f"Invalid OMOD LZMA property byte: {props[0]:#x}")
        dict_size = struct.unpack("<I", props[1:5])[0]
        if dict_size > _MAX_LZMA_DICT:
            raise UnpackError(f"OMOD LZMA dictionary size too large: {dict_size:,} bytes")
        self._dec = lzma.LZMADecompressor(format=lzma.FORMAT_ALONE)
        # Feed standard LZMA_ALONE 13-byte header (5-byte props + 8-byte little-endian total size).
        try:
            self._dec.decompress(props + struct.pack("<Q", total_size), max_length=0)
        except lzma.LZMAError as exc:
            raise UnpackError(f"Invalid OMOD LZMA stream header: {exc}") from None

    def read(self, size: int) -> bytes:
        if size <= 0:
            return b""
        if self._buf:
            out = bytes(self._buf[:size])
            del self._buf[:size]
            return out
        if self._eof or self._dec is None:
            return b""
        while not self._buf:
            if self._dec.eof:
                self._eof = True
                break
            try:
                if not self._dec.needs_input:
                    piece = self._dec.decompress(b"", max_length=size)
                else:
                    comp = self._raw.read(_CHUNK)
                    if not comp:
                        self._eof = True
                        break
                    piece = self._dec.decompress(comp, max_length=size)
            except lzma.LZMAError as exc:
                raise UnpackError(f"OMOD LZMA decompression failed: {exc}") from None
            if piece:
                self._buf.extend(piece)
            if self._dec.eof:
                self._eof = True
                if not self._buf:
                    break
        out = bytes(self._buf[:size])
        del self._buf[:size]
        return out


class _DeflateStreamReader:
    """Streaming reader over a raw Deflate (`wbits=-15`) or zlib (`wbits=15`) payload."""

    def __init__(self, raw: BinaryIO, prefix: bytes) -> None:
        self._raw = raw
        self._pending = prefix + raw.read(_CHUNK)
        self._dec = self._init_decompressor(self._pending)
        self._buf = bytearray()
        self._eof = False

    @staticmethod
    def _looks_like_zlib(sample: bytes) -> bool:
        if len(sample) < 2:
            return False
        cmf, flg = sample[0], sample[1]
        return (cmf & 0x0F) == 8 and (cmf >> 4) <= 7 and ((cmf << 8) | flg) % 31 == 0

    def _init_decompressor(self, sample: bytes) -> zlib._Decompress:
        order = (
            (zlib.MAX_WBITS, -zlib.MAX_WBITS)
            if self._looks_like_zlib(sample)
            else (-zlib.MAX_WBITS, zlib.MAX_WBITS)
        )
        last_err: Exception | None = None
        for wbits in order:
            probe = zlib.decompressobj(wbits)
            try:
                probe.decompress(sample, 1)
                return zlib.decompressobj(wbits)
            except zlib.error as exc:
                last_err = exc
        raise UnpackError(f"OMOD Deflate stream is corrupt: {last_err}") from None

    def read(self, size: int) -> bytes:
        if size <= 0:
            return b""
        if self._buf:
            out = bytes(self._buf[:size])
            del self._buf[:size]
            return out
        if self._eof:
            return b""
        while not self._buf:
            try:
                if self._dec.unconsumed_tail:
                    piece = self._dec.decompress(self._dec.unconsumed_tail, size)
                elif self._pending:
                    chunk = self._pending
                    self._pending = b""
                    piece = self._dec.decompress(chunk, size)
                else:
                    chunk = self._raw.read(_CHUNK)
                    if not chunk:
                        piece = self._dec.flush(size)
                        self._eof = True
                    else:
                        piece = self._dec.decompress(chunk, size)
            except zlib.error as exc:
                raise UnpackError(f"OMOD Deflate decompression failed: {exc}") from None
            if piece:
                self._buf.extend(piece)
            elif self._dec.eof or self._eof:
                self._eof = True
                break
        out = bytes(self._buf[:size])
        del self._buf[:size]
        return out


@contextmanager
def _open_omod_payload(
    zf: zipfile.ZipFile, member: zipfile.ZipInfo, compression_type: int, total_size: int
) -> Iterator[object]:
    """Open a streaming decompressed reader for an OMOD `plugins` or `data` member."""
    if total_size == 0:
        yield io.BytesIO(b"")
        return
    with zf.open(member, "r") as raw:
        if compression_type == COMPRESSION_SEVENZIP:
            yield _LzmaStreamReader(raw, total_size)
            return
        if compression_type != COMPRESSION_ZIP:
            raise UnpackError(f"Unsupported OMOD compression type: {compression_type}")
        prefix = raw.read(4)
        if prefix in (b"PK\x03\x04", b"PK\x05\x06"):
            # Canonical OBMM CompressionType.Zip: nested ZIP containing a single entry named "a".
            with tempfile.SpooledTemporaryFile(max_size=_SPOOL_MAX) as spool:
                spool.write(prefix)
                copied = len(prefix)
                while True:
                    chunk = raw.read(_CHUNK)
                    if not chunk:
                        break
                    copied += len(chunk)
                    if copied > MAX_UNPACKED:
                        raise UnpackError(
                            f"The archive unpacks to more than {MAX_UNPACKED // 1024**3} GB"
                        )
                    spool.write(chunk)
                spool.seek(0)
                try:
                    with zipfile.ZipFile(spool, "r") as inner_zf:
                        infolist = inner_zf.infolist()
                        if not infolist:
                            raise UnpackError("OMOD Zip stream is empty")
                        by_low = {i.filename.lower(): i for i in infolist}
                        inner_info = by_low.get("a") or (infolist[0] if len(infolist) == 1 else None)
                        if inner_info is None:
                            raise UnpackError("OMOD Zip stream is missing its 'a' payload entry")
                        _check_zip_info(inner_info)
                        with inner_zf.open(inner_info, "r") as inner_stream:
                            yield inner_stream
                except UnpackError:
                    raise
                except (OSError, zipfile.BadZipFile, zlib.error, RuntimeError) as exc:
                    raise UnpackError(f"Invalid OMOD Zip stream: {exc}") from None
            return
        yield _DeflateStreamReader(raw, prefix)


def _extract_stream(
    zf: zipfile.ZipFile,
    member: zipfile.ZipInfo,
    compression_type: int,
    items: tuple[OmodEntry, ...],
    dest: Path,
) -> None:
    total_size = sum(item.size for item in items)
    with _open_omod_payload(zf, member, compression_type, total_size) as reader:
        for item in items:
            target = dest / item.path
            try:
                target.parent.mkdir(parents=True, exist_ok=True)
            except OSError as exc:
                raise UnpackError(f"Cannot create folder for {item.path!r}: {exc}") from None
            remaining = item.size
            crc = 0
            try:
                with target.open("wb") as out:
                    while remaining > 0:
                        chunk = reader.read(min(_CHUNK, remaining))  # type: ignore[attr-defined]
                        if not chunk:
                            raise UnpackError(f"OMOD stream truncated while unpacking {item.path!r}")
                        out.write(chunk)
                        crc = zlib.crc32(chunk, crc)
                        remaining -= len(chunk)
            except UnpackError:
                raise
            except OSError as exc:
                raise UnpackError(f"Failed to write {item.path!r}: {exc}") from None
            actual_crc = crc & 0xFFFFFFFF
            if actual_crc != item.crc32:
                raise UnpackError(
                    f"CRC mismatch for {item.path!r}: expected {item.crc32:#010x}, got {actual_crc:#010x}"
                )
        trailing = reader.read(1)  # type: ignore[attr-defined]
        if trailing:
            raise UnpackError("OMOD stream contains unexpected trailing data")


def unpack_omod(archive: Path, entries: list[Entry], dest: Path) -> None:
    """Unpack an `.omod` archive into new folder `dest`, verifying sizes, CRC-32s, and file list."""
    dest.mkdir(parents=True)
    need = sum(e.size for e in entries)
    free = shutil.disk_usage(dest).free
    if free < need + KEEP_FREE:
        raise UnpackError(
            f"Not enough free space: needs {need / 1e9:.1f} GB plus 10 GB, has {free / 1e9:.1f} GB"
        )
    with _open_omod_zip(archive) as zf:
        info = _parse_omod_zip(zf, include_meta=False)
        members = _index_omod_members(zf)
        if info.plugins:
            _extract_stream(zf, members["plugins"], info.config.compression_type, info.plugins, dest)
        if info.data:
            _extract_stream(zf, members["data"], info.config.compression_type, info.data, dest)
    _verify_unpacked(dest, entries)


def extract_script_hints(script_text: str | None) -> dict[str, list[str]]:
    """Extract concise wizard hints (INI edits, folders, copies, exclusions) from an OBMM script."""
    if not script_text:
        return {}
    hints: dict[str, list[str]] = {}
    for raw_line in script_text.splitlines():
        line = raw_line.strip()
        if not line or line.startswith(("//", ";")):
            continue
        for bucket, pat in _HINT_PATTERNS:
            if pat.search(line):
                items = hints.setdefault(bucket, [])
                if line not in items:
                    items.append(line)
                break
    return hints
