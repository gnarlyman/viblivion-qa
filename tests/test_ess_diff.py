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

    # Also remap non-zero irefs inside sky_weather (4th section after globals)
    for sec_idx in range(4):
        (sec_sz,) = struct.unpack_from("<H", buf, pos)
        pos += 2
        if sec_idx == 3 and sec_sz >= 16:
            for field_i in range(4):
                (w_iref,) = struct.unpack_from("<I", buf, pos + 4 * field_i)
                if 0 < w_iref < 0xFF000000 and w_iref < fid_count:
                    struct.pack_into("<I", buf, pos + 4 * field_i, (fid_count - 1) - w_iref)
        pos += sec_sz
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


def _locate_quest_records(raw: bytes) -> list[tuple[int, int, int, int]]:
    """Return (record_offset, form_id, flags, data_size) for QUST change records."""
    off = 12 + 2 + 16 + 12
    off += 1 + raw[off] + 2
    off += 1 + raw[off] + 8 + 16
    ss_size, ss_w, ss_h = struct.unpack_from("<III", raw, off)
    off += 12 + (ss_size - 8 if ss_size >= 8 and ss_size == 8 + (3 * ss_w * ss_h) else ss_size)
    plugins_n = raw[off]
    off += 1
    for _ in range(plugins_n):
        off += 1 + raw[off]
    (_, records_num) = struct.unpack_from("<II", raw, off)
    off += 40
    (gn,) = struct.unpack_from("<H", raw, off)
    off += 2 + gn * 8
    for _ in range(4):
        (sz,) = struct.unpack_from("<H", raw, off)
        off += 2 + sz
    (_, created_n) = struct.unpack_from("<II", raw, off)
    off += 8
    for _ in range(created_n):
        dsize = struct.unpack_from("<I", raw, off + 4)[0]
        off += 20 + dsize
    for _ in range(4):
        (sz,) = struct.unpack_from("<H", raw, off)
        off += 2 + sz
    out: list[tuple[int, int, int, int]] = []
    for _ in range(records_num):
        rec_off = off
        rfid, rtype, rflags, _rver, rsize = struct.unpack_from("<IBIBH", raw, off)
        if rtype == 59:
            out.append((rec_off, rfid, rflags, rsize))
        off += 12 + rsize
    return out


def test_ess_delta_summary_avoids_base_save_dilution(tmp_path: Path) -> None:
    weye = DEFAULT_REPO_ROOT / "sandbox_config" / "Saves" / "weye.ess"
    raw = weye.read_bytes()
    quests = _locate_quest_records(raw)
    assert len(quests) >= 2
    q1_off, q1_fid, q1_flags, _ = quests[0]
    q2_off, q2_fid, q2_flags, _ = quests[1]

    # Mutate both quests identically in Retail & viblivion vs seed weye.ess
    ref_buf = bytearray(raw)
    struct.pack_into("<I", ref_buf, q1_off + 5, q1_flags ^ 0x04)
    struct.pack_into("<I", ref_buf, q2_off + 5, q2_flags ^ 0x02)

    cand_ok = bytearray(ref_buf)
    p_ref = tmp_path / "ref_delta.ess"
    p_ok = tmp_path / "cand_ok.ess"
    p_ref.write_bytes(bytes(ref_buf))
    p_ok.write_bytes(bytes(cand_ok))

    res_ok = compare_ess_files(p_ref, p_ok, checkpoint="qa_end", seed_path=weye)
    ds_ok = res_ok["delta_summary"]
    assert ds_ok is not None
    assert ds_ok["delta_match_pct"] == 100.0
    assert ds_ok["delta_records"]["total"] == 2
    assert len(ds_ok["delta_records"]["mutated_quests"]) == 2
    assert all(q["bytes_identical"] for q in ds_ok["delta_records"]["mutated_quests"])

    # Now introduce a real flag mismatch on Q2 ONLY -> total save stays >99.9%, delta drops <=75%
    cand_bad = bytearray(ref_buf)
    struct.pack_into("<I", cand_bad, q2_off + 5, q2_flags ^ 0x08)
    p_bad = tmp_path / "cand_bad.ess"
    p_bad.write_bytes(bytes(cand_bad))

    res_bad = compare_ess_files(p_ref, p_bad, checkpoint="qa_end", seed_path=weye)
    assert res_bad["save_match_pct"] >= 99.9
    ds_bad = res_bad["delta_summary"]
    assert ds_bad is not None
    assert ds_bad["delta_match_pct"] <= 75.0
    assert res_bad["discrete_failures"] >= 1
    q2_hex = f"0x{q2_fid:08X}"
    bad_q = [q for q in ds_bad["delta_records"]["mutated_quests"] if q["form_id"] == q2_hex]
    assert len(bad_q) == 1
    assert bad_q[0]["matched"] is False
    assert bad_q[0]["reason"] == "flag_mismatch"
    assert q1_fid != q2_fid


def test_script_locals_framing_validator() -> None:
    import struct as _st

    from vibqa.compare.ess_diff import _valid_quest_script_locals

    valid_2 = _st.pack("<H", 2) + (b"\x01" * 24) + b"\x00"
    assert _valid_quest_script_locals(valid_2) is True
    assert _valid_quest_script_locals(b"") is False
    assert _valid_quest_script_locals(b"\x00\x00") is False
    # Wrong declared variable count (says 5 vars inside a 2-var 27B buffer)
    corrupt_hdr = _st.pack("<H", 5) + (b"\x01" * 24) + b"\x00"
    assert _valid_quest_script_locals(corrupt_hdr) is False


def test_unloaded_lvli_acre_roll_filter() -> None:
    from vibqa.compare.ess_diff import (
        CHANGE_REFR_INVENTORY_ONLY,
        EXTRA_LEVELITEM_TAG,
        ChangeRecord,
        _is_unloaded_lvli_acre_roll,
    )

    def _item(iref: int, extra_tag: int = EXTRA_LEVELITEM_TAG) -> bytes:
        return (
            struct.pack("<IIIHB", iref, 1, 1, 1, extra_tag)
            + struct.pack("<I", 0)
            + b"\x00"
        )

    rec_76 = ChangeRecord(
        form_id=0x00044EC2,
        form_type=51,
        flags=CHANGE_REFR_INVENTORY_ONLY,
        version=125,
        data_size=76,
        data=bytes([0xFF]) + struct.pack("<H", 1) + _item(0x0815) + b"\x00" * 53,
    )
    assert len(rec_76.data) == 76
    assert _is_unloaded_lvli_acre_roll(rec_76) is True

    rec_low_2 = ChangeRecord(
        form_id=0x0100159F,
        form_type=51,
        flags=CHANGE_REFR_INVENTORY_ONLY,
        version=125,
        data_size=150,
        data=bytes([0x03]) + struct.pack("<H", 2) + _item(0x059F) + _item(0x0816) + b"\x00" * 107,
    )
    assert _is_unloaded_lvli_acre_roll(rec_low_2) is True

    # Active actor (proc=0x00), extra change flags, or non-LEVELITEM entry must NOT match
    assert (
        _is_unloaded_lvli_acre_roll(
            ChangeRecord(
                form_id=0x00044EC2,
                form_type=51,
                flags=CHANGE_REFR_INVENTORY_ONLY,
                version=125,
                data_size=76,
                data=bytes([0x00]) + rec_76.data[1:],
            )
        )
        is False
    )
    assert (
        _is_unloaded_lvli_acre_roll(
            ChangeRecord(
                form_id=0x00044EC2,
                form_type=51,
                flags=0x08000004,
                version=125,
                data_size=76,
                data=rec_76.data,
            )
        )
        is False
    )
    assert (
        _is_unloaded_lvli_acre_roll(
            ChangeRecord(
                form_id=0x00044EC2,
                form_type=51,
                flags=CHANGE_REFR_INVENTORY_ONLY,
                version=125,
                data_size=76,
                data=bytes([0xFF])
                + struct.pack("<H", 1)
                + _item(0x0815, extra_tag=0x4F)
                + b"\x00" * 53,
            )
        )
        is False
    )


def test_player_achr_semantic_size_and_lvlc_dynamic_helpers() -> None:
    from vibqa.compare.ess_diff import (
        ChangeRecord,
        _check_player_achr_semantic_size,
        _is_dynamic_lvlc_acre,
        _parse_player_achr_tail,
    )

    weye = DEFAULT_REPO_ROOT / "sandbox_config" / "Saves" / "weye.ess"
    ess = parse_ess(weye)
    rec14 = next(r for r in ess.change_records if r.form_id == 0x00000014)
    tail = _parse_player_achr_tail(rec14, ess)
    assert tail is not None
    assert len(tail["known_effects"]) >= 1
    assert len(tail["quest_log"]) >= 1
    assert tail["ready_to_level_up"] in (0, 1)

    # 1. Transient SpecialIdle_HitEffect (+56B) before the tail -> semantically matched
    he_blob = b"\x05" + b"\x00" * 14 + b"SpecialIdle_HitEffect" + b"\x00" * 20
    assert len(he_blob) == 56
    rec_he = ChangeRecord(
        form_id=rec14.form_id,
        form_type=rec14.form_type,
        flags=rec14.flags,
        version=rec14.version,
        data_size=rec14.data_size + len(he_blob),
        data=rec14.data[:1000] + he_blob + rec14.data[1000:],
    )
    ok_he, note_he = _check_player_achr_semantic_size(rec14, rec_he, ess, ess)
    assert ok_he is True
    assert note_he == "transient_HitEffect(+56B)"

    # 2. Unexplained +56B without HitEffect or Animation -> MUST FAIL
    rec_bad = ChangeRecord(
        form_id=rec14.form_id,
        form_type=rec14.form_type,
        flags=rec14.flags,
        version=rec14.version,
        data_size=rec14.data_size + 56,
        data=rec14.data[:1000] + (b"\xAA" * 56) + rec14.data[1000:],
    )
    ok_bad, note_bad = _check_player_achr_semantic_size(rec14, rec_bad, ess, ess)
    assert ok_bad is False
    assert note_bad == "unexplained_delta(+56B)"

    # 3. Dynamic LVLC ACRE classifier
    lvlc_rec = ChangeRecord(0xFF0008FD, 51, 0x1A000012, 125, 733, b"")
    static_acre = ChangeRecord(0x00044EC2, 51, 0x1A000012, 125, 733, b"")
    dyn_refr = ChangeRecord(0xFF0008FE, 49, 0x0000000A, 125, 321, b"")
    assert _is_dynamic_lvlc_acre(lvlc_rec) is True
    assert _is_dynamic_lvlc_acre(static_acre) is False
    assert _is_dynamic_lvlc_acre(dyn_refr) is False


def _locate_ess_sections(raw: bytes) -> dict[str, int]:
    """Return byte offsets of key ESS binary regions for clean synthetic save mutations."""
    off = 12 + 2 + 16 + 12
    off += 1 + raw[off] + 2
    off += 1 + raw[off] + 8 + 16
    ss_size, ss_w, ss_h = struct.unpack_from("<III", raw, off)
    off += 12 + (ss_size - 8 if ss_size >= 8 and ss_size == 8 + (3 * ss_w * ss_h) else ss_size)
    plugins_n = raw[off]
    off += 1
    for _ in range(plugins_n):
        off += 1 + raw[off]
    form_header_off = off
    fid_off, records_num = struct.unpack_from("<II", raw, form_header_off)
    off += 40
    (gn,) = struct.unpack_from("<H", raw, off)
    off += 2 + gn * 8
    sec_offs: dict[str, int] = {}
    for sname in ("tes_class", "process_lists", "spectator_events", "sky_weather"):
        (sz,) = struct.unpack_from("<H", raw, off)
        sec_offs[sname] = off + 2
        off += 2 + sz
    pc_combat_off = off
    off += 4
    (created_n,) = struct.unpack_from("<I", raw, off)
    off += 4
    for _ in range(created_n):
        dsize = struct.unpack_from("<I", raw, off + 4)[0]
        off += 20 + dsize
    for _ in range(4):
        (sz,) = struct.unpack_from("<H", raw, off)
        off += 2 + sz
    for _ in range(records_num):
        rsize = struct.unpack_from("<H", raw, off + 10)[0]
        off += 12 + rsize
    change_records_end = off
    (fid_count,) = struct.unpack_from("<I", raw, fid_off)
    ws_count_off = fid_off + 4 + 4 * fid_count
    return {
        "form_header_off": form_header_off,
        "fid_off": fid_off,
        "records_num": records_num,
        "sky_weather_off": sec_offs["sky_weather"],
        "pc_combat_off": pc_combat_off,
        "change_records_end": change_records_end,
        "ws_count_off": ws_count_off,
    }


def _append_records_and_worldspaces(
    raw: bytes,
    extra_records: list[tuple[int, int, int, int, bytes]],
    *,
    extra_worldspaces: tuple[int, ...] = (),
    pc_combat_delta: int = 0,
) -> bytes:
    """Insert synthetic ChangeRecords and worldspaces into a real .ess blob."""
    loc = _locate_ess_sections(raw)
    chunk = b"".join(
        struct.pack("<IBIBH", fid, ftype, flags, ver, len(body)) + body
        for fid, ftype, flags, ver, body in extra_records
    )
    buf = bytearray(raw[: loc["change_records_end"]] + chunk + raw[loc["change_records_end"] :])
    struct.pack_into("<I", buf, loc["form_header_off"], loc["fid_off"] + len(chunk))
    struct.pack_into("<I", buf, loc["form_header_off"] + 4, loc["records_num"] + len(extra_records))
    if pc_combat_delta:
        (cur_c,) = struct.unpack_from("<I", buf, loc["pc_combat_off"])
        struct.pack_into("<I", buf, loc["pc_combat_off"], cur_c + pc_combat_delta)
    if extra_worldspaces:
        ws_off = loc["ws_count_off"] + len(chunk)
        (ws_count,) = struct.unpack_from("<I", buf, ws_off)
        struct.pack_into("<I", buf, ws_off, ws_count + len(extra_worldspaces))
        buf.extend(struct.pack(f"<{len(extra_worldspaces)}I", *extra_worldspaces))
    return bytes(buf)


def test_lvlc_multi_worldspace_tolerance_and_anti_masking(tmp_path: Path) -> None:
    weye = DEFAULT_REPO_ROOT / "sandbox_config" / "Saves" / "weye.ess"
    raw = weye.read_bytes()

    # 24 new exterior CELLs + 1 extra shared worldspace (4 total) -> tol = min(8, 2 + 24//8 + 2) = 7
    shared_cells = [(0x00090000 + i, 48, 0x00000001, 125, b"") for i in range(24)]
    shared_ws = (0x00028EEF,)

    def _lvlc_rec(idx: int) -> tuple[int, int, int, int, bytes]:
        return (0xFF010000 + idx, 51, 0x1A000012, 125, b"\x00" * 8)

    # 1. Valid multi-worldspace LVLC stochastic delta (+14 vs +9 -> diff=5 <= tol=7, other_dyn matches)
    ref_bytes = _append_records_and_worldspaces(
        raw,
        [*shared_cells, *(_lvlc_rec(i) for i in range(14))],
        extra_worldspaces=shared_ws,
    )
    cand_ok_bytes = _append_records_and_worldspaces(
        raw,
        [*shared_cells, *(_lvlc_rec(i) for i in range(9))],
        extra_worldspaces=shared_ws,
    )
    p_ref = tmp_path / "ref_ws.ess"
    p_cand_ok = tmp_path / "cand_ws_ok.ess"
    p_ref.write_bytes(ref_bytes)
    p_cand_ok.write_bytes(cand_ok_bytes)

    res_ok = compare_ess_files(p_ref, p_cand_ok, checkpoint="qa_end", seed_path=weye)
    dyn_ok = res_ok["records_summary"]["dynamic_ref_count"]
    assert res_ok["discrete_failures"] == 0
    assert dyn_ok["matched"] is True
    assert dyn_ok["lvlc_stochastic_exempt"] is True
    assert dyn_ok["lvlc_tolerance"] == 7
    assert dyn_ok["new_cells"] == 24
    assert dyn_ok["shared_worldspaces"] == 4
    assert res_ok["delta_summary"]["dynamic_ref_delta"]["matched"] is True
    assert res_ok["delta_summary"]["dynamic_ref_delta"]["lvlc_stochastic_exempt"] is True

    # 2. Broken spawner (+14 vs +0 LVLC) MUST NOT be masked even though cells/worldspaces give tol=7
    cand_zero_bytes = _append_records_and_worldspaces(
        raw,
        shared_cells,
        extra_worldspaces=shared_ws,
    )
    p_cand_zero = tmp_path / "cand_ws_zero.ess"
    p_cand_zero.write_bytes(cand_zero_bytes)
    res_zero = compare_ess_files(p_ref, p_cand_zero, checkpoint="qa_end", seed_path=weye)
    assert res_zero["records_summary"]["dynamic_ref_count"]["matched"] is False
    assert res_zero["records_summary"]["dynamic_ref_count"]["lvlc_stochastic_exempt"] is False
    assert res_zero["discrete_failures"] >= 1
    assert res_zero["delta_summary"]["dynamic_ref_delta"]["matched"] is False

    # 3. Non-LVLC dynamic REFR mismatch (+3 non-LVLC, within tol=7) MUST still fail
    cand_other_bytes = _append_records_and_worldspaces(
        raw,
        [
            *shared_cells,
            *(_lvlc_rec(i) for i in range(14)),
            *((0xFF020000 + i, 49, 0x0000000A, 125, b"\x00" * 4) for i in range(3)),
        ],
        extra_worldspaces=shared_ws,
    )
    p_cand_other = tmp_path / "cand_ws_other.ess"
    p_cand_other.write_bytes(cand_other_bytes)
    res_other = compare_ess_files(p_ref, p_cand_other, checkpoint="qa_end", seed_path=weye)
    assert res_other["records_summary"]["dynamic_ref_count"]["matched"] is False
    assert res_other["discrete_failures"] >= 1

    # 4. Combat divergence MUST still fail even when LVLC diff is inside tol
    cand_combat_bytes = _append_records_and_worldspaces(
        raw,
        [*shared_cells, *(_lvlc_rec(i) for i in range(9))],
        extra_worldspaces=shared_ws,
        pc_combat_delta=1,
    )
    p_cand_combat = tmp_path / "cand_ws_combat.ess"
    p_cand_combat.write_bytes(cand_combat_bytes)
    res_combat = compare_ess_files(p_ref, p_cand_combat, checkpoint="qa_end", seed_path=weye)
    assert res_combat["records_summary"]["dynamic_ref_count"]["matched"] is False
    assert res_combat["discrete_failures"] >= 2


def test_sky_weather_decoding_and_coc_vs_override_classification(tmp_path: Path) -> None:
    weye = DEFAULT_REPO_ROOT / "sandbox_config" / "Saves" / "weye.ess"
    raw = weye.read_bytes()
    parsed = parse_ess(weye)
    assert parsed.sky_weather is not None
    assert parsed.sky_weather["cur_weather"] == 0x00038EEE
    assert parsed.sky_weather["default_weather"] == 0x00038EEE
    assert parsed.sky_weather["override_weather"] == 0
    assert parsed.sky_weather["sky_mode"] == 1

    loc = _locate_ess_sections(raw)
    sky_off = loc["sky_weather_off"]
    iref_overcast = parsed.form_ids.index(0x00038EF0)

    # 1. Exterior/coc stochastic weather roll (pOverrideWeather == 0, default & sky_mode match)
    buf_coc = bytearray(raw)
    struct.pack_into("<I", buf_coc, sky_off + 0, iref_overcast)  # cur_weather = Overcast
    p_coc = tmp_path / "coc_weather.ess"
    p_coc.write_bytes(bytes(buf_coc))
    res_coc = compare_ess_files(weye, p_coc, checkpoint="qa_end")
    assert res_coc["discrete_failures"] == 0
    assert res_coc["save_match_pct"] == 100.0
    assert res_coc["sky_weather"]["status"] == "stochastic_coc_weather"
    assert res_coc["sky_weather"]["ref"]["cur_weather"] == "0x00038EEE"
    assert res_coc["sky_weather"]["cand"]["cur_weather"] == "0x00038EF0"

    # 2. ForceWeather / override weather mismatch MUST fail discrete gate
    buf_fw = bytearray(raw)
    struct.pack_into("<I", buf_fw, sky_off + 12, iref_overcast)  # override_weather != 0
    p_fw = tmp_path / "fw_weather.ess"
    p_fw.write_bytes(bytes(buf_fw))
    res_fw = compare_ess_files(weye, p_fw, checkpoint="qa_end")
    assert res_fw["sky_weather"]["status"] == "weather_mismatch"
    assert res_fw["discrete_failures"] >= 1
    assert any(c["name"] == "sky_weather" and not c["passed"] for c in res_fw["core_checks"])
