"""Unit tests for byte-accurate Oblivion .ess binary parsing and semantic save diffs."""

from __future__ import annotations

import struct
from pathlib import Path

from vibqa.compare.ess_diff import compare_ess_files, parse_ess
from vibqa.config import DEFAULT_REPO_ROOT


def _mutate_ess_form_ids_order(src_bytes: bytes) -> bytes:
    """Reverse the formIDs lookup table and remap every global iref to prove iref-order invariance."""
    off = 12 + 2 + 16
    hdr_ver, hdr_size, _save_num = struct.unpack_from("<III", src_bytes, off)
    off += 12
    pc_name_len = src_bytes[off]
    off += 1 + pc_name_len + 2
    pc_loc_len = src_bytes[off]
    off += 1 + pc_loc_len + 8 + 16
    ss_size, ss_w, ss_h = struct.unpack_from("<III", src_bytes, off)
    off += 12 + (ss_size - 8 if ss_size >= 8 and ss_size == 8 + (3 * ss_w * ss_h) else ss_size)
    plugins_n = src_bytes[off]
    off += 1
    for _ in range(plugins_n):
        off += 1 + src_bytes[off]

    (fid_off,) = struct.unpack_from("<I", src_bytes, off)
    globals_off = off + 40
    (globals_n,) = struct.unpack_from("<H", src_bytes, globals_off)
    (fid_count,) = struct.unpack_from("<I", src_bytes, fid_off)
    fids = list(struct.unpack_from(f"<{fid_count}I", src_bytes, fid_off + 4))

    buf = bytearray(src_bytes)
    rev_fids = list(reversed(fids))
    struct.pack_into(f"<{fid_count}I", buf, fid_off + 4, *rev_fids)

    pos = globals_off + 2
    for _ in range(globals_n):
        iref, val = struct.unpack_from("<If", buf, pos)
        if iref < 0xFF000000 and iref < fid_count:
            new_iref = (fid_count - 1) - iref
            struct.pack_into("<If", buf, pos, new_iref, val)
        pos += 8
    return bytes(buf)


def test_parse_real_weye_ess_and_self_diff(tmp_path: Path) -> None:
    weye = DEFAULT_REPO_ROOT / "sandbox_config" / "Saves" / "weye.ess"
    parsed = parse_ess(weye)
    assert parsed.parse_complete is True
    assert parsed.bytes_parsed == parsed.size_bytes
    assert parsed.pc_cell_id == 0x000313B2
    assert "Oblivion.esm" in parsed.plugins
    assert len(parsed.change_records) == parsed.records_num > 1000
    assert 0x00000038 in parsed.globals  # GameHour

    self_cmp = compare_ess_files(weye, weye, checkpoint="qa_end")
    assert self_cmp["comparable"] is True
    assert self_cmp["save_match_pct"] == 100.0
    assert self_cmp["discrete_failures"] == 0
    assert self_cmp["globals_summary"]["matched"] == self_cmp["globals_summary"]["total"]
    assert self_cmp["records_summary"]["matched"] == self_cmp["records_summary"]["total"]


def test_ess_diff_excludes_metadata_and_iref_order_but_catches_real_mutations(tmp_path: Path) -> None:
    weye = DEFAULT_REPO_ROOT / "sandbox_config" / "Saves" / "weye.ess"
    raw = weye.read_bytes()

    # 1. Mutate exe_time (bytes 14..30), save_num (38..42), thumbnail RGB, and formIDs table order
    buf_meta = bytearray(_mutate_ess_form_ids_order(raw))
    buf_meta[14:30] = b"\x77" * 16  # SYSTEMTIME
    struct.pack_into("<I", buf_meta, 38, 99999)  # save_num
    # Corrupt inside thumbnail pixels (well inside 147456-byte RGB block starting around offset 120)
    for k in range(300, 600):
        buf_meta[k] ^= 0x55
    p_meta = tmp_path / "meta_mutated.ess"
    p_meta.write_bytes(bytes(buf_meta))

    meta_cmp = compare_ess_files(weye, p_meta, checkpoint="qa_end")
    assert meta_cmp["save_match_pct"] == 100.0
    assert meta_cmp["discrete_failures"] == 0

    # 2. Mutate player level AND a canonical non-time global -> must drop score and fail discrete gate
    buf_real = bytearray(raw)
    off = 12 + 2 + 16 + 12
    off += 1 + buf_real[off]  # pc_name
    old_lvl = struct.unpack_from("<H", buf_real, off)[0]
    struct.pack_into("<H", buf_real, off, old_lvl + 5)

    # Also locate first non-time global and bump its value by +25.0
    off += 2
    off += 1 + buf_real[off] + 8 + 16
    ss_sz, = struct.unpack_from("<I", buf_real, off)
    off += 12 + (ss_sz - 8)
    pn = buf_real[off]
    off += 1
    for _ in range(pn):
        off += 1 + buf_real[off]
    (fid_off,) = struct.unpack_from("<I", buf_real, off)
    (fid_cnt,) = struct.unpack_from("<I", buf_real, fid_off)
    fids = struct.unpack_from(f"<{fid_cnt}I", buf_real, fid_off + 4)
    g_off = off + 40
    (gn,) = struct.unpack_from("<H", buf_real, g_off)
    pos = g_off + 2
    for _ in range(gn):
        iref, val = struct.unpack_from("<If", buf_real, pos)
        canon = iref if iref >= 0xFF000000 else fids[iref]
        if canon not in (0x00000038, 0x00000039):
            struct.pack_into("<f", buf_real, pos + 4, val + 25.0)
            break
        pos += 8

    p_real = tmp_path / "state_mutated.ess"
    p_real.write_bytes(bytes(buf_real))
    bad_cmp = compare_ess_files(weye, p_real, checkpoint="qa_end")
    assert bad_cmp["save_match_pct"] < 100.0
    assert bad_cmp["discrete_failures"] >= 2
    assert any(g["reason"] == "value_mismatch" for g in bad_cmp["globals_summary"]["diffs"])
