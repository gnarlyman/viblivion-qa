"""Patch weye.ess first LoadFormHeader cFormType -> 0xFF (S-120) and load via viblivion_runner."""
from __future__ import annotations

import argparse
import json
import struct
import sys
from pathlib import Path

import vibqa.runners.viblivion_runner as vr
from vibqa.config import load_config
from vibqa.db import Database


def find_first_change_record(data: bytes) -> tuple[int, int]:
    """Locate the start offset of the Oblivion .ess change-record stream and verify count."""
    assert data[:12] == b"TES4SAVEGAME", "Not an Oblivion .ess file"
    pos = 12 + 2 + 16  # major, minor, SYSTEMTIME
    _hdr_ver, hdr_size = struct.unpack_from("<II", data, pos)
    pos += 8 + hdr_size
    num_plugins = data[pos]
    pos += 1
    for _ in range(num_plugins):
        plen = data[pos]
        pos += 1 + plen
    form_ids_off, records_num = struct.unpack_from("<II", data, pos)
    globals_num, = struct.unpack_from("<H", data, pos + 40)
    search_start = pos + 42 + globals_num * 8
    for start in range(search_start, min(search_start + 16384, form_ids_off)):
        p = start
        ok = True
        for _ in range(min(40, records_num)):
            if p + 12 > form_ids_off:
                ok = False
                break
            _fid, ctype, _cflags, cver, csize = struct.unpack_from("<IBIBH", data, p)
            if ctype < 1 or ctype > 68 or cver < 100 or cver > 125 or csize > 40000:
                ok = False
                break
            p += 12 + csize
        if not ok:
            continue
        p = start
        cnt = 0
        while p + 12 <= form_ids_off and cnt < records_num:
            _fid, _ctype, _cflags, _cver, csize = struct.unpack_from("<IBIBH", data, p)
            cnt += 1
            p += 12 + csize
        if cnt == records_num and abs(p - form_ids_off) <= 16:
            return start, records_num
    raise RuntimeError("Could not locate change-record stream in .ess")


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--guard-heap", type=int, default=0)
    ap.add_argument("--timeout", type=int, default=90)
    ap.add_argument("--build-id", type=int, default=1)
    ap.add_argument("--cformtype", type=lambda x: int(x, 0), default=0xFF)
    args = ap.parse_args()

    cfg = load_config()
    db = Database(cfg.db_path)

    src_ess = cfg.sandbox_config_dir / "Saves" / "weye.ess"
    raw = bytearray(src_ess.read_bytes())
    rec_off, records_num = find_first_change_record(bytes(raw))
    fid, old_ctype, cflags, cver, csize = struct.unpack_from("<IBIBH", raw, rec_off)
    print(
        f"S-120 patching first record @{rec_off} (of {records_num}): "
        f"fid={fid:#010x} cFormType {old_ctype} -> {args.cformtype} flags={cflags:#010x} ver={cver} size={csize}",
        flush=True,
    )
    raw[rec_off + 4] = args.cformtype & 0xFF
    out_dir = Path(r"D:\StaticAudit\mods\static_audit_w7_s120")
    out_dir.mkdir(parents=True, exist_ok=True)
    out_path = out_dir / "w7_s120.ess"
    out_path.write_bytes(bytes(raw))

    patched = bytes(raw)
    vr.load_probe = lambda scenarios_dir, name: (None, patched)

    repro_path = r"c:\Users\mschon\repos\viblivion-qa\docs\static_audit\runs\tier1_wave7\repro\s_noop.txt"
    result = vr.run_viblivion_scenario(
        cfg,
        db,
        "s_repro_idle_long",
        build_id=args.build_id,
        timeout_s=args.timeout,
        harness_mode="shim",
        guard_heap=args.guard_heap,
        ini_overrides=[
            ("General", "sHarnessConsole", f"0.5:repro {repro_path}"),
            ("General", "fHarnessQuitAfter", "6.0"),
        ],
    )
    print(json.dumps(result, indent=2))
    print(f"S-120 exit_code={result.get('exit_code')} status={result.get('status')}")
    return 0 if result.get("status") == "ok" else 1


if __name__ == "__main__":
    sys.exit(main())
