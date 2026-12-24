"""H.264 in fragmented MP4, one fragment per frame.

Written here because muxers hold a fragment back until the next frame arrives, which costs a frame of
latency. The init segment has no duration, so browsers treat the stream as live and do not buffer ahead.
"""

from __future__ import annotations

import struct

TIMESCALE = 90000
_MATRIX = struct.pack(">9I", 0x10000, 0, 0, 0, 0x10000, 0, 0, 0, 0x40000000)


def nal_units(data: bytes) -> list[bytes]:
    """Split an Annex B buffer at its start codes."""
    out, start = [], data.find(b"\0\0\1")
    while start >= 0:
        nxt = data.find(b"\0\0\1", start + 3)
        out.append((data[start + 3 :] if nxt < 0 else data[start + 3 : nxt]).rstrip(b"\0"))
        start = nxt
    return [n for n in out if n]


def parameter_sets(extradata: bytes) -> tuple[bytes, bytes]:
    units = nal_units(extradata)
    sps = next((n for n in units if n[0] & 31 == 7), b"")
    pps = next((n for n in units if n[0] & 31 == 8), b"")
    if len(sps) < 4 or not pps:
        raise ValueError("the encoder gave no H.264 parameter sets")
    return sps, pps


def codec_string(sps: bytes) -> str:
    return f"avc1.{sps[1:4].hex()}"


def _box(kind: bytes, *parts: bytes) -> bytes:
    body = b"".join(parts)
    return struct.pack(">I4s", len(body) + 8, kind) + body


def _full(kind: bytes, version: int, flags: int, *parts: bytes) -> bytes:
    return _box(kind, struct.pack(">I", version << 24 | flags), *parts)


def init_segment(sps: bytes, pps: bytes, width: int, height: int) -> bytes:
    avcc = _box(
        b"avcC",
        b"\x01" + sps[1:4] + b"\xff\xe1" + struct.pack(">H", len(sps)) + sps
        + b"\x01" + struct.pack(">H", len(pps)) + pps,
    )
    avc1 = _box(
        b"avc1", bytes(6), struct.pack(">H", 1), bytes(16), struct.pack(">HH", width, height),
        struct.pack(">IIIH", 0x480000, 0x480000, 0, 1), bytes(32), struct.pack(">Hh", 24, -1), avcc,
    )
    empty = struct.pack(">I", 0)
    stbl = _box(
        b"stbl", _full(b"stsd", 0, 0, struct.pack(">I", 1), avc1), _full(b"stts", 0, 0, empty),
        _full(b"stsc", 0, 0, empty), _full(b"stsz", 0, 0, empty, empty), _full(b"stco", 0, 0, empty),
    )
    dinf = _box(b"dinf", _full(b"dref", 0, 0, struct.pack(">I", 1), _full(b"url ", 0, 1)))
    minf = _box(b"minf", _full(b"vmhd", 0, 1, bytes(8)), dinf, stbl)
    mdia = _box(
        b"mdia", _full(b"mdhd", 0, 0, struct.pack(">4IHH", 0, 0, TIMESCALE, 0, 0x55C4, 0)),
        _full(b"hdlr", 0, 0, bytes(4), b"vide", bytes(12), b"video\0"), minf,
    )
    tkhd = _full(
        b"tkhd", 0, 3, struct.pack(">5I", 0, 0, 1, 0, 0), bytes(16), _MATRIX,
        struct.pack(">II", width << 16, height << 16),
    )
    mvhd = _full(
        b"mvhd", 0, 0, struct.pack(">4IIH", 0, 0, TIMESCALE, 0, 0x10000, 0x100), bytes(10), _MATRIX,
        bytes(24), struct.pack(">I", 2),
    )
    trex = _full(b"trex", 0, 0, struct.pack(">5I", 1, 1, 0, 0, 0))
    return _box(b"ftyp", b"iso5", struct.pack(">I", 512), b"iso5iso6mp41avc1") + _box(
        b"moov", mvhd, _box(b"trak", tkhd, mdia), _box(b"mvex", trex)
    )


def sample(annexb: bytes) -> bytes:
    """An encoder's packet as MP4 stores it: lengths instead of start codes, parameter sets left out."""
    return b"".join(struct.pack(">I", len(n)) + n for n in nal_units(annexb) if n[0] & 31 not in (7, 8, 9))


def fragment(sequence: int, start: int, duration: int, annexb: bytes, key: bool) -> bytes:
    """One frame, `start` and `duration` in TIMESCALE units."""
    data = sample(annexb)
    flags = 0x02000000 if key else 0x01010000
    traf = _box(
        b"traf", _full(b"tfhd", 0, 0x020000, struct.pack(">I", 1)),
        _full(b"tfdt", 1, 0, struct.pack(">Q", start)),
        # data offset, sample duration, size and flags present
        _full(b"trun", 0, 0x000701, struct.pack(">Ii3I", 1, 0, duration, len(data), flags)),
    )
    moof = _box(b"moof", _full(b"mfhd", 0, 0, struct.pack(">I", sequence)), traf)
    at = len(moof) - 16  # the trun's data offset: it is followed by three values
    moof = moof[:at] + struct.pack(">i", len(moof) + 8) + moof[at + 4 :]
    return moof + _box(b"mdat", data)
