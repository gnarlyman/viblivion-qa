"""Wave 7 Batch D2: exact .ess probes for S-120 (cFormType=0xFF on fid=0x14) and S-137 (pchargenskilluses ccount=0xFF)."""
from __future__ import annotations

import argparse
import json
import struct
import sys
from pathlib import Path

import vibqa.runners.viblivion_runner as vr
from vibqa.config import load_config
from vibqa.db import Database


def find_save_layout(data: bytes) -> tuple[int, int, int]:
    """Return (form_ids_off_field_pos, first_change_rec_off, records_num)."""
    assert data[:12] == b"TES4SAVEGAME"
    pos = 12 + 2 + 16
    _hdr_ver, hdr_size = struct.unpack_from("<II", data, pos)
    pos += 8 + hdr_size
    num_plugins = data[pos]
    pos += 1
    for _ in range(num_plugins):
        pos += 1 + data[pos]
    form_ids_off_pos = pos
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
            return form_ids_off_pos, start, records_num
    raise RuntimeError("Could not locate change-record stream in .ess")


def find_record(data: bytes, first_rec: int, records_num: int, target_fid: int) -> tuple[int, int, int, int, int]:
    p = first_rec
    for _ in range(records_num):
        fid, ctype, cflags, cver, csize = struct.unpack_from("<IBIBH", data, p)
        if fid == target_fid:
            return p, ctype, cflags, cver, csize
        p += 12 + csize
    raise RuntimeError(f"FormID {target_fid:#x} not found in change records")


def patch_s120(src: bytes, cformtype: int = 0xFF) -> bytes:
    buf = bytearray(src)
    _fio_pos, first_rec, records_num = find_save_layout(src)
    rec_off, old_ctype, cflags, cver, csize = find_record(src, first_rec, records_num, 0x14)
    print(f"S-120 patching fid=0x14 @{rec_off}: cFormType {old_ctype} -> {cformtype} flags={cflags:#010x} size={csize}", flush=True)
    buf[rec_off + 4] = cformtype & 0xFF
    return bytes(buf)


def patch_s137(src: bytes, new_ccount: int = 0xFF) -> bytes:
    buf = bytearray(src)
    fio_pos, first_rec, records_num = find_save_layout(src)
    form_ids_off, = struct.unpack_from("<I", src, fio_pos)
    rec_off, ctype, cflags, cver, csize = find_record(src, first_rec, records_num, 0x14)
    pay_off = rec_off + 12
    # Locate exact ccount=0x15 + 21 floats + bTemp3rdPersonSwitchBack(0) + bCanFastTravel(1)
    found = None
    for rel in range(csize - (1 + 21 * 4 + 2)):
        if buf[pay_off + rel] == 0x15 and buf[pay_off + rel + 85] == 0 and buf[pay_off + rel + 86] == 1:
            flts = struct.unpack_from("<21f", buf, pay_off + rel + 1)
            if sum(1 for f in flts if 0.0 < f < 1000.0) >= 2:
                found = rel
                break
    assert found is not None, "Could not locate pchargenskilluses ccount=0x15 in fid=0x14"
    extra = (new_ccount - 0x15) * 4
    print(
        f"S-137 patching fid=0x14 @{rec_off} ccount rel={found}: 0x15 -> {new_ccount:#x}, "
        f"csize {csize} -> {csize + extra}, form_ids_off {form_ids_off} -> {form_ids_off + extra}",
        flush=True,
    )
    buf[pay_off + found] = new_ccount & 0xFF
    struct.pack_into("<H", buf, rec_off + 10, csize + extra)
    struct.pack_into("<I", buf, fio_pos, form_ids_off + extra)
    insert_at = pay_off + found + 1 + 0x15 * 4
    buf[insert_at:insert_at] = b"AAAA" * (new_ccount - 0x15)
    return bytes(buf)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("target", choices=["S-120", "S-137"])
    ap.add_argument("--guard-heap", type=int, default=0)
    ap.add_argument("--timeout", type=int, default=120)
    ap.add_argument("--build-id", type=int, default=1)
    args = ap.parse_args()

    cfg = load_config()
    db = Database(cfg.db_path)
    src = (cfg.sandbox_config_dir / "Saves" / "weye.ess").read_bytes()
    patched = patch_s120(src) if args.target == "S-120" else patch_s137(src)
    out_dir = Path(rf"D:\StaticAudit\mods\static_audit_w7_{args.target.lower()}")
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / f"w7_{args.target.lower()}.ess").write_bytes(patched)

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
    print(f"{args.target} exit_code={result.get('exit_code')} status={result.get('status')}")
    return 0 if result.get("status") == "ok" else 1


if __name__ == "__main__":
    sys.exit(main())
