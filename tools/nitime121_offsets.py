"""Make private half-ULP controls from an aged Bravil qa_rb.ess checkpoint."""

import argparse
import hashlib
import struct
from pathlib import Path

from vibqa.compare.ess_diff import parse_ess

IDLES = {0x85AE6, 0x85AEA}
PREFIX = bytes.fromhex("00001d0001000449646c65")
RECORD = struct.Struct("<IBIBH")


def locate_offsets(source: Path, raw: bytes) -> dict[int, int]:
    offsets = {}
    for rec in parse_ess(source).change_records:
        if rec.form_id not in IDLES:
            continue
        if rec.data_size != 33 or not rec.data.startswith(PREFIX) or rec.form_id in offsets:
            raise ValueError(f"Unexpected Idle payload for {rec.form_id:08X}")
        header = RECORD.pack(rec.form_id, rec.form_type, rec.flags, rec.version, rec.data_size)
        pattern = header + rec.data
        if raw.count(pattern) != 1:
            raise ValueError("Expected exactly one matching record")
        offsets[rec.form_id] = raw.index(pattern) + RECORD.size + len(PREFIX)
    if offsets.keys() != IDLES:
        raise ValueError("Both Bravil Idle references are required")
    return offsets


def make_controls(source: Path, output: Path) -> None:
    raw = source.read_bytes()
    offsets = locate_offsets(source, raw)
    output.mkdir(parents=True, exist_ok=False)
    for label, seconds in (("below", 1.99999), ("tie", 2.0), ("above", 2.00001)):
        data = bytearray(raw)
        for offset in offsets.values():
            struct.pack_into("<f", data, offset, seconds)
        target = output / f"double_{label}.ess"
        with target.open("xb") as stream:
            stream.write(data)
        if locate_offsets(target, data) != offsets:
            raise ValueError("Record positions changed")
        print(target, hashlib.sha256(data).hexdigest())


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("output", type=Path, help="New directory for three test-only saves")
    args = parser.parse_args()
    make_controls(args.source, args.output)
