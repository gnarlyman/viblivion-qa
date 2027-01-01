"""Unit tests for byte-accurate Oblivion .ess binary parsing and semantic save diffs."""

from __future__ import annotations

import struct
from pathlib import Path
from typing import Any

from vibqa.compare.ess_diff import compare_ess_files, parse_ess
from vibqa.config import DEFAULT_REPO_ROOT


def _mutate_ess_form_ids_order(src_bytes: bytes) -> bytes:
    """Reverse formIDs lookup table and remap irefs across sections/records."""
    off = 12 + 2 + 16
    hdr_ver, hdr_size, _save_num = struct.unpack_from("<III", src_bytes, off)
    off += 12
    pc_name_len = src_bytes[off]
    pc_name_bytes = src_bytes[off + 1 : off + 1 + pc_name_len]
    off += 1 + pc_name_len + 2
    pc_loc_len = src_bytes[off]
    off += 1 + pc_loc_len + 8 + 16
    ss_size, ss_w, ss_h = struct.unpack_from("<III", src_bytes, off)
    off += 12 + (ss_size - 8 if ss_size >= 8 and ss_size == 8 + (3 * ss_w * ss_h) else ss_size)
    plugins_n = src_bytes[off]
    off += 1
    for _ in range(plugins_n):
        off += 1 + src_bytes[off]

    (fid_off, records_num) = struct.unpack_from("<II", src_bytes, off)
    globals_off = off + 40
    (globals_n,) = struct.unpack_from("<H", src_bytes, globals_off)
    (fid_count,) = struct.unpack_from("<I", src_bytes, fid_off)
    fids = list(struct.unpack_from(f"<{fid_count}I", src_bytes, fid_off + 4))

    buf = bytearray(src_bytes)
    rev_fids = list(reversed(fids))
    struct.pack_into(f"<{fid_count}I", buf, fid_off + 4, *rev_fids)

    def _remap(iref: int, *, nullable: bool = False) -> int:
        if nullable and iref == 0:
            return 0
        if iref < 0xFF000000 and iref < fid_count:
            return (fid_count - 1) - iref
        return iref

    pos = globals_off + 2
    for _ in range(globals_n):
        iref, val = struct.unpack_from("<If", buf, pos)
        struct.pack_into("<If", buf, pos, _remap(iref), val)
        pos += 8

    # Remap non-zero irefs inside sky_weather (4th section after globals)
    for sec_idx in range(4):
        (sec_sz,) = struct.unpack_from("<H", buf, pos)
        pos += 2
        if sec_idx == 3 and sec_sz >= 16:
            for field_i in range(4):
                (w_iref,) = struct.unpack_from("<I", buf, pos + 4 * field_i)
                struct.pack_into("<I", buf, pos + 4 * field_i, _remap(w_iref, nullable=True))
        pos += sec_sz

    # Skip pc_combat_count, created_forms, and the 4 post-created sections to reach change_records
    pos += 4
    (created_n,) = struct.unpack_from("<I", buf, pos)
    pos += 4
    for _ in range(created_n):
        (dsize,) = struct.unpack_from("<I", buf, pos + 4)
        pos += 20 + dsize
    for _ in range(4):
        (sec_sz,) = struct.unpack_from("<H", buf, pos)
        pos += 2 + sec_sz

    for _ in range(records_num):
        rfid, rtype, rflags, rver, rsize = struct.unpack_from("<IBIBH", buf, pos)
        body_off = pos + 12
        if rfid == 0x00000007:
            ro = body_off
            if rver >= 0x6D and (rflags & 0x00000001):
                ro += 4
            if rflags & 0x00000008:
                ro += 8
            if rflags & 0x00000010:
                ro += 16
            if rflags & 0x00000040:
                (fcnt,) = struct.unpack_from("<H", buf, ro)
                ro += 2
                for _ in range(fcnt):
                    (fir,) = struct.unpack_from("<I", buf, ro)
                    struct.pack_into("<I", buf, ro, _remap(fir, nullable=True))
                    ro += 5
            if rflags & 0x00000020:
                (scnt,) = struct.unpack_from("<H", buf, ro)
                ro += 2
                for _ in range(scnt):
                    (sir,) = struct.unpack_from("<I", buf, ro)
                    struct.pack_into("<I", buf, ro, _remap(sir, nullable=True))
                    ro += 4
            if rflags & 0x00000100:
                ro += 4
            if rflags & 0x00000004:
                ro += 4
            if rflags & 0x10000000:
                (mcnt,) = struct.unpack_from("<H", buf, ro)
                ro += 2 + mcnt * (5 if rver >= 0x34 else 8)
            if rflags & 0x00000080:
                ro += 1 + buf[ro]
            if rflags & 0x00000200:
                ro += 21
            if rflags & 0x00000400:
                (cir,) = struct.unpack_from("<I", buf, ro)
                struct.pack_into("<I", buf, ro, _remap(cir, nullable=True))
        elif rfid == 0x00000014:
            body = bytes(buf[body_off : body_off + rsize])
            needle = bytes([len(pc_name_bytes)]) + pc_name_bytes
            name_off = body.rfind(needle, max(0, len(body) - 128))
            if name_off >= 550:
                facegen_off = name_off - 541
                ke_off = None
                for cnt in range(0, 256):
                    cand_off = facegen_off - 4 - cnt * 4
                    if cand_off < 0:
                        break
                    if struct.unpack_from("<I", body, cand_off)[0] == cnt and all(
                        32 <= b < 127 for b in body[cand_off + 4 : facegen_off]
                    ):
                        ke_off = cand_off
                        break
                if ke_off is not None:
                    qoff = None
                    for qcnt in range(0, 512):
                        cand_qoff = ke_off - 2 - qcnt * 6
                        if cand_qoff < 0:
                            break
                        if struct.unpack_from("<H", body, cand_qoff)[0] == qcnt:
                            qoff = cand_qoff
                            for qi in range(qcnt):
                                qir = struct.unpack_from("<I", body, cand_qoff + 2 + qi * 6)[0]
                                struct.pack_into(
                                    "<I", buf, body_off + cand_qoff + 2 + qi * 6, _remap(qir, nullable=True)
                                )
                            break
                    if qoff is not None:
                        max_tcnt = min(2048, (qoff - 98) // 4)
                        for tcnt in range(max_tcnt, -1, -1):
                            toff = qoff - 2 - tcnt * 4
                            if (
                                toff >= 96
                                and struct.unpack_from("<H", body, toff)[0] == tcnt
                                and body[toff - 5] in (0, 1)
                            ):
                                if all(
                                    (ir := struct.unpack_from("<I", body, toff + 2 + ti * 4)[0]) == 0
                                    or ir >= 0xFF000000
                                    or ir < fid_count
                                    for ti in range(tcnt)
                                ):
                                    for ti in range(tcnt):
                                        tir = struct.unpack_from("<I", body, toff + 2 + ti * 4)[0]
                                        remapped_tir = _remap(tir, nullable=True)
                                        struct.pack_into(
                                            "<I",
                                            buf,
                                            body_off + toff + 2 + ti * 4,
                                            remapped_tir,
                                        )
                                    aq_ir = struct.unpack_from("<I", body, toff - 4)[0]
                                    remapped_aq = _remap(aq_ir, nullable=True)
                                    struct.pack_into("<I", buf, body_off + toff - 4, remapped_aq)
                                    # Also remap embedded ActiveEffectList irefs right before fSkillUsage[21]
                                    spec_off = toff - 96
                                    if spec_off >= 88:
                                        for lvl_cnt in range(min(64, (spec_off - 88) // 8) + 1):
                                            cnt_off = spec_off - 4 - 8 * lvl_cnt
                                            if struct.unpack_from("<i", body, cnt_off)[0] == lvl_cnt:
                                                usage_off = cnt_off - 84
                                                for ae_off in range(max(0, usage_off - 1024), usage_off - 1):
                                                    (ae_cnt,) = struct.unpack_from("<H", body, ae_off)
                                                    if not (1 <= ae_cnt <= 16):
                                                        continue
                                                    p_ae = ae_off + 2
                                                    ae_spans: list[int] = []
                                                    ae_ok = True
                                                    for _ in range(ae_cnt):
                                                        if p_ae + 7 > usage_off:
                                                            ae_ok = False
                                                            break
                                                        (esize,) = struct.unpack_from("<H", body, p_ae)
                                                        if esize < 28 or p_ae + 7 + esize > usage_off:
                                                            ae_ok = False
                                                            break
                                                        ae_spans.append(p_ae + 2)
                                                        p_ae += 7 + esize
                                                    if ae_ok and p_ae == usage_off:
                                                        for sp_rel in ae_spans:
                                                            sp_ir = struct.unpack_from("<I", body, sp_rel)[0]
                                                            struct.pack_into(
                                                                "<I",
                                                                buf,
                                                                body_off + sp_rel,
                                                                _remap(sp_ir, nullable=True),
                                                            )
                                                            for ref_rel in (
                                                                sp_rel + 20,
                                                                sp_rel + 24,
                                                                sp_rel + 28,
                                                            ):
                                                                val_ir = struct.unpack_from(
                                                                    "<I", body, ref_rel
                                                                )[0]
                                                                struct.pack_into(
                                                                    "<I",
                                                                    buf,
                                                                    body_off + ref_rel,
                                                                    _remap(val_ir, nullable=True),
                                                                )
                                                        break
                                                break
                                    break
        elif rtype == 59 and rflags == 0x08000000 and rsize >= 3:
            (vcnt,) = struct.unpack_from("<H", buf, body_off)
            qpos = body_off + 2
            for _ in range(vcnt):
                if qpos + 4 > body_off + rsize:
                    break
                (vid,) = struct.unpack_from("<I", buf, qpos)
                qpos += 4
                if vid & 0xF0000000:
                    if qpos + 4 <= body_off + rsize:
                        (qir,) = struct.unpack_from("<I", buf, qpos)
                        struct.pack_into("<I", buf, qpos, _remap(qir, nullable=True))
                    qpos += 4
                else:
                    qpos += 8
        pos += 12 + rsize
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


def _locate_ess_extended(raw: bytes) -> dict[str, Any]:
    """Return extended offsets (globals, game_ticks, created_forms, change_records) for test mutations."""
    off = 12 + 2 + 16 + 12
    pc_name_len = raw[off]
    pc_name_bytes = raw[off + 1 : off + 1 + pc_name_len]
    off += 1 + pc_name_len + 2
    off += 1 + raw[off]
    game_ticks_off = off + 4
    off += 8 + 16
    ss_size, ss_w, ss_h = struct.unpack_from("<III", raw, off)
    off += 12 + (ss_size - 8 if ss_size >= 8 and ss_size == 8 + (3 * ss_w * ss_h) else ss_size)
    plugins_n = raw[off]
    off += 1
    for _ in range(plugins_n):
        off += 1 + raw[off]
    form_header_off = off
    fid_off, records_num = struct.unpack_from("<II", raw, form_header_off)
    (fid_count,) = struct.unpack_from("<I", raw, fid_off)
    fids = struct.unpack_from(f"<{fid_count}I", raw, fid_off + 4)
    off += 40
    (gn,) = struct.unpack_from("<H", raw, off)
    globals_offs: dict[int, int] = {}
    gpos = off + 2
    for _ in range(gn):
        iref = struct.unpack_from("<I", raw, gpos)[0]
        canon = iref if iref >= 0xFF000000 else fids[iref]
        globals_offs[canon] = gpos + 4
        gpos += 8
    off = gpos
    sky_weather_off = 0
    for sname in ("tes_class", "process_lists", "spectator_events", "sky_weather"):
        (sz,) = struct.unpack_from("<H", raw, off)
        if sname == "sky_weather":
            sky_weather_off = off + 2
        off += 2 + sz
    off += 4  # pc_combat_count
    created_count_off = off
    (created_n,) = struct.unpack_from("<I", raw, off)
    off += 4
    for _ in range(created_n):
        dsize = struct.unpack_from("<I", raw, off + 4)[0]
        off += 20 + dsize
    created_end_off = off
    for _ in range(4):
        (sz,) = struct.unpack_from("<H", raw, off)
        off += 2 + sz
    rec_offs: dict[int, tuple[int, int, int, int]] = {}
    for _ in range(records_num):
        rfid, rtype, rflags, _rver, rsize = struct.unpack_from("<IBIBH", raw, off)
        rec_offs[rfid] = (off + 12, rtype, rflags, rsize)
        off += 12 + rsize
    return {
        "pc_name_bytes": pc_name_bytes,
        "game_ticks_off": game_ticks_off,
        "form_header_off": form_header_off,
        "fid_off": fid_off,
        "globals_offs": globals_offs,
        "sky_weather_off": sky_weather_off,
        "created_count_off": created_count_off,
        "created_end_off": created_end_off,
        "rec_offs": rec_offs,
    }


def _find_player_skill_offsets(raw: bytes, loc: dict[str, Any]) -> tuple[int, int]:
    """Locate exact (fSkillUsage_off, fSkillLevels_off) inside player ACHR (0x00000014)."""
    body_off, _rtype, _rflags, rsize = loc["rec_offs"][0x00000014]
    d = raw[body_off : body_off + rsize]
    needle = bytes([len(loc["pc_name_bytes"])]) + loc["pc_name_bytes"]
    name_off = d.rfind(needle, max(0, len(d) - 128))
    assert name_off >= 550
    facegen_off = name_off - 541
    ke_off = next(
        facegen_off - 4 - cnt * 4
        for cnt in range(256)
        if struct.unpack_from("<I", d, facegen_off - 4 - cnt * 4)[0] == cnt
    )
    qoff = next(
        ke_off - 2 - qcnt * 6
        for qcnt in range(512)
        if struct.unpack_from("<H", d, ke_off - 2 - qcnt * 6)[0] == qcnt
    )
    toff = next(
        qoff - 2 - tcnt * 4
        for tcnt in range(min(2048, (qoff - 98) // 4), -1, -1)
        if struct.unpack_from("<H", d, qoff - 2 - tcnt * 4)[0] == tcnt
        and d[qoff - 2 - tcnt * 4 - 5] in (0, 1)
    )
    levels_off = body_off + toff - 93
    spec_off = toff - 96
    lvl_cnt = next(
        n
        for n in range(64)
        if struct.unpack_from("<i", d, spec_off - 4 - 8 * n)[0] == n
    )
    usage_off = body_off + spec_off - 4 - 8 * lvl_cnt - 84
    return usage_off, levels_off


def test_known_global_names_year_and_day_mapping(tmp_path: Path) -> None:
    from vibqa.compare.ess_diff import KNOWN_GLOBAL_NAMES

    assert KNOWN_GLOBAL_NAMES[0x00000035] == "GameYear"
    assert KNOWN_GLOBAL_NAMES[0x00000037] == "GameDay"

    weye = DEFAULT_REPO_ROOT / "sandbox_config" / "Saves" / "weye.ess"
    raw = weye.read_bytes()
    loc = _locate_ess_extended(raw)
    buf = bytearray(raw)
    for gid in (0x00000035, 0x00000037):
        off = loc["globals_offs"][gid]
        (val,) = struct.unpack_from("<f", buf, off)
        struct.pack_into("<f", buf, off, val + 5.0)
    p_cand = tmp_path / "year_day_mut.ess"
    p_cand.write_bytes(bytes(buf))
    res = compare_ess_files(weye, p_cand, checkpoint="qa_end")
    by_id = {d["form_id"]: d["name"] for d in res["globals_summary"]["diffs"]}
    assert by_id["0x00000035"] == "GameYear"
    assert by_id["0x00000037"] == "GameDay"


def test_equal_size_player_npc_0x07_payload_mutation_fails(tmp_path: Path) -> None:
    weye = DEFAULT_REPO_ROOT / "sandbox_config" / "Saves" / "weye.ess"
    raw = weye.read_bytes()
    loc = _locate_ess_extended(raw)
    body_off, _rtype, _rflags, rsize = loc["rec_offs"][0x00000007]

    # Mutate last skill byte (Speechcraft in TESNPC::cSkill[21]) with identical size & flags
    buf = bytearray(raw)
    buf[body_off + rsize - 1] ^= 0x03
    p_cand = tmp_path / "npc07_mut.ess"
    p_cand.write_bytes(bytes(buf))

    res = compare_ess_files(weye, p_cand, checkpoint="qa_end", seed_path=weye)
    assert res["discrete_failures"] >= 1
    assert res["records_summary"]["matched"] < res["records_summary"]["total"]
    assert res["records_summary"]["score_pct"] < 100.0
    p07 = next(p for p in res["records_summary"]["player_checks"] if p["form_id"] == "0x00000007")
    assert p07["matched"] is False
    assert any(
        d["form_id"] == "0x00000007" and d["reason"] == "payload_mismatch"
        for d in res["records_summary"]["sample_diffs"]
    )
    assert res["delta_summary"] is not None
    assert res["delta_summary"]["delta_match_pct"] < 100.0


def test_equal_size_player_achr_0x14_skill_usage_and_levels_diffs(tmp_path: Path) -> None:
    from vibqa.compare.ess_diff import SKILL_NAMES

    assert len(SKILL_NAMES) == 21
    assert SKILL_NAMES[0] == "Armorer"
    assert SKILL_NAMES[10] == "Destruction"
    assert SKILL_NAMES[-1] == "Speechcraft"

    weye = DEFAULT_REPO_ROOT / "sandbox_config" / "Saves" / "weye.ess"
    raw = weye.read_bytes()
    loc = _locate_ess_extended(raw)
    usage_off, levels_off = _find_player_skill_offsets(raw, loc)

    # 1. Sub-tolerance fSkillUsage drift (<= 1e-3) must pass
    buf_tol = bytearray(raw)
    (destr_u,) = struct.unpack_from("<f", buf_tol, usage_off + 10 * 4)
    struct.pack_into("<f", buf_tol, usage_off + 10 * 4, destr_u + 5e-4)
    p_tol = tmp_path / "achr_tol.ess"
    p_tol.write_bytes(bytes(buf_tol))
    res_tol = compare_ess_files(weye, p_tol, checkpoint="qa_end")
    assert res_tol["discrete_failures"] == 0
    assert res_tol["save_match_pct"] == 100.0
    assert res_tol["skill_usage_diffs"] == []
    assert res_tol["skill_level_diffs"] == []

    # 2. Equal-size fSkillUsage (> 1e-3) + fSkillLevels mutations must fail & populate diffs
    buf_bad = bytearray(raw)
    struct.pack_into("<f", buf_bad, usage_off + 10 * 4, destr_u + 0.5)
    (blade_lvl,) = struct.unpack_from("<i", buf_bad, levels_off + 2 * 4)
    struct.pack_into("<i", buf_bad, levels_off + 2 * 4, blade_lvl + 1)
    p_bad = tmp_path / "achr_bad.ess"
    p_bad.write_bytes(bytes(buf_bad))
    res_bad = compare_ess_files(weye, p_bad, checkpoint="qa_end", seed_path=weye)
    assert res_bad["discrete_failures"] >= 1
    assert res_bad["records_summary"]["matched"] < res_bad["records_summary"]["total"]
    assert res_bad["records_summary"]["score_pct"] < 100.0
    assert res_bad["delta_summary"] is not None
    assert res_bad["delta_summary"]["delta_match_pct"] < 100.0
    p14 = next(p for p in res_bad["records_summary"]["player_checks"] if p["form_id"] == "0x00000014")
    assert p14["matched"] is False
    assert p14["semantic_note"] == "player_tail_semantic_mismatch"
    assert any(
        d["form_id"] == "0x00000014" and d["reason"] == "payload_mismatch"
        for d in res_bad["records_summary"]["sample_diffs"]
    )
    assert len(res_bad["skill_usage_diffs"]) == 1
    udiff = res_bad["skill_usage_diffs"][0]
    assert udiff["skill_index"] == 10
    assert udiff["skill_name"] == "Destruction"
    assert abs(udiff["delta"] - 0.5) < 1e-4
    assert len(res_bad["skill_level_diffs"]) == 1
    assert res_bad["skill_level_diffs"][0] == {
        "skill_index": 2,
        "skill_name": "Blade",
        "ref_levels": blade_lvl,
        "cand_levels": blade_lvl + 1,
    }


def test_created_forms_masks_enit_padding_and_catches_efit_magnitude_diff(tmp_path: Path) -> None:
    weye = DEFAULT_REPO_ROOT / "sandbox_config" / "Saves" / "weye.ess"
    raw = weye.read_bytes()
    loc = _locate_ess_extended(raw)
    assert struct.unpack_from("<I", raw, loc["created_count_off"])[0] == 0

    def _sub(tag: str, payload: bytes) -> bytes:
        return tag.encode("ascii") + struct.pack("<H", len(payload)) + payload

    def _make_created_form_blob(
        enit_pad: bytes,
        efit_mag: int,
        *,
        ench_enit_pad: bytes = b"\x00\x00\x00",
    ) -> bytes:
        alch_body = (
            _sub("FULL", b"Test Potion\x00")
            + _sub("ENIT", struct.pack("<IB", 25, 1) + enit_pad)
            + _sub("EFID", b"REHE")
            + _sub("EFIT", struct.pack("<4s5I", b"REHE", efit_mag, 0, 10, 0, 8))
        )
        ench_body = (
            _sub("FULL", b"Test Ench\x00")
            + _sub("ENIT", struct.pack("<IIIb", 1, 500, 100, 1) + ench_enit_pad)
            + _sub("EFID", b"FIDG")
            + _sub("EFIT", struct.pack("<4s5I", b"FIDG", 15, 0, 5, 1, 8))
        )
        chunk = (
            b"ALCH"
            + struct.pack("<IIII", len(alch_body), 0, 0xFF000101, 0)
            + alch_body
            + b"ENCH"
            + struct.pack("<IIII", len(ench_body), 0, 0xFF000102, 0)
            + ench_body
        )
        buf = bytearray(raw[: loc["created_end_off"]] + chunk + raw[loc["created_end_off"] :])
        struct.pack_into("<I", buf, loc["created_count_off"], 2)
        struct.pack_into("<I", buf, loc["form_header_off"], loc["fid_off"] + len(chunk))
        return bytes(buf)

    p_ref = tmp_path / "cf_ref.ess"
    p_pad = tmp_path / "cf_pad.ess"
    p_bad = tmp_path / "cf_bad.ess"
    p_ref.write_bytes(_make_created_form_blob(b"\x11\x22\x33", 25, ench_enit_pad=b"\xAA\xBB\xCC"))
    # Different uninitialized 3B tail padding in both 8B ALCH ENIT and 16B ENCH ENIT -> must pass
    p_pad.write_bytes(_make_created_form_blob(b"\x99\x88\x77", 25, ench_enit_pad=b"\x01\x02\x03"))
    # Real EFIT magnitude change on ALCH -> must fail and populate created_form_diffs
    p_bad.write_bytes(_make_created_form_blob(b"\x11\x22\x33", 50, ench_enit_pad=b"\xAA\xBB\xCC"))

    res_pad = compare_ess_files(p_ref, p_pad, checkpoint="qa_end")
    assert res_pad["discrete_failures"] == 0
    assert res_pad["save_match_pct"] == 100.0
    assert res_pad["created_form_diffs"] == []

    res_bad = compare_ess_files(p_ref, p_bad, checkpoint="qa_end")
    assert res_bad["discrete_failures"] >= 1
    assert res_bad["save_match_pct"] < 100.0
    assert len(res_bad["created_form_diffs"]) == 1
    cf_diff = res_bad["created_form_diffs"][0]
    assert cf_diff["form_id"] == "0xFF000101"
    assert cf_diff["rec_type"] == "ALCH"
    assert cf_diff["reason"] == "subrecord_mismatch"
    assert any("EFIT" in s for s in cf_diff["subrecord_diffs"])


def test_environment_drift_and_quest_locals_value_check(tmp_path: Path) -> None:
    weye = DEFAULT_REPO_ROOT / "sandbox_config" / "Saves" / "weye.ess"
    raw = weye.read_bytes()
    parsed = parse_ess(weye)
    loc = _locate_ess_extended(raw)

    # 1. Environment drift check (weather_mismatch, game_hour_delta, game_ticks_delta_ms)
    iref_overcast = parsed.form_ids.index(0x00038EF0)
    buf_env = bytearray(raw)
    struct.pack_into("<I", buf_env, loc["sky_weather_off"], iref_overcast)
    gh_off = loc["globals_offs"][0x00000038]
    (gh_val,) = struct.unpack_from("<f", buf_env, gh_off)
    struct.pack_into("<f", buf_env, gh_off, gh_val + 0.25)
    (ticks_val,) = struct.unpack_from("<I", buf_env, loc["game_ticks_off"])
    struct.pack_into("<I", buf_env, loc["game_ticks_off"], ticks_val + 1500)
    p_env = tmp_path / "env_drift.ess"
    p_env.write_bytes(bytes(buf_env))

    res_env = compare_ess_files(weye, p_env, checkpoint="qa_end")
    env = res_env["environment_drift"]
    assert env["weather_mismatch"] is True
    assert env["ref_weather"] == "0x00038EEE"
    assert env["cand_weather"] == "0x00038EF0"
    assert env["game_hour_delta"] is not None and abs(env["game_hour_delta"] - 0.25) < 1e-4
    assert env["game_ticks_delta_ms"] == 1500

    # 2. Equal-size QUST CHANGE_QUEST_SCRIPT_ONLY local variable mismatch
    q_script = next(
        (fid, info)
        for fid, info in loc["rec_offs"].items()
        if info[1] == 59 and info[2] == 0x08000000 and info[3] == 15
    )
    q_fid, (q_body_off, _, _, _) = q_script
    buf_q = bytearray(raw)
    (old_f64,) = struct.unpack_from("<d", buf_q, q_body_off + 6)
    struct.pack_into("<d", buf_q, q_body_off + 6, old_f64 + 3.0)
    p_q = tmp_path / "quest_local_bad.ess"
    p_q.write_bytes(bytes(buf_q))

    res_q = compare_ess_files(weye, p_q, checkpoint="qa_end")
    assert res_q["discrete_failures"] >= 1
    assert any(
        d["form_id"] == f"0x{q_fid:08X}" and d["reason"] == "payload_mismatch"
        for d in res_q["records_summary"]["quest_diffs"]
    )


def _replace_change_record(
    raw: bytes,
    target_fid: int,
    new_data: bytes,
    *,
    new_flags: int | None = None,
) -> bytes:
    """Replace one existing ChangeRecord payload (and optionally flags), shifting form_ids_offset."""
    loc = _locate_ess_extended(raw)
    body_off, _rtype, old_flags, old_size = loc["rec_offs"][target_fid]
    rec_hdr_off = body_off - 12
    flags_val = old_flags if new_flags is None else new_flags
    delta = len(new_data) - old_size
    buf = bytearray()
    buf.extend(raw[:rec_hdr_off])
    buf.extend(
        struct.pack(
            "<IBIBH",
            target_fid,
            raw[rec_hdr_off + 4],
            flags_val,
            raw[rec_hdr_off + 9],
            len(new_data),
        )
    )
    buf.extend(new_data)
    buf.extend(raw[body_off + old_size :])
    if delta != 0:
        old_fid_off = loc["fid_off"]
        struct.pack_into("<I", buf, loc["form_header_off"], old_fid_off + delta)
    return bytes(buf)


def _find_player_deep_offsets(raw: bytes, loc: dict[str, Any]) -> dict[str, Any]:
    """Return byte offsets inside Player ACHR (0x14) for ActiveEffectList, usage, attr counts, ready."""
    body_off, _rtype, _rflags, rsize = loc["rec_offs"][0x00000014]
    d = raw[body_off : body_off + rsize]
    needle = bytes([len(loc["pc_name_bytes"])]) + loc["pc_name_bytes"]
    name_off = d.rfind(needle, max(0, len(d) - 128))
    assert name_off >= 550
    facegen_off = name_off - 541
    ke_off = next(
        facegen_off - 4 - cnt * 4
        for cnt in range(256)
        if struct.unpack_from("<I", d, facegen_off - 4 - cnt * 4)[0] == cnt
    )
    qoff = next(
        ke_off - 2 - qcnt * 6
        for qcnt in range(512)
        if struct.unpack_from("<H", d, ke_off - 2 - qcnt * 6)[0] == qcnt
    )
    toff = next(
        qoff - 2 - tcnt * 4
        for tcnt in range(min(2048, (qoff - 98) // 4), -1, -1)
        if struct.unpack_from("<H", d, qoff - 2 - tcnt * 4)[0] == tcnt
        and d[qoff - 2 - tcnt * 4 - 5] in (0, 1)
    )
    spec_off = toff - 96
    lvl_cnt = next(
        n
        for n in range(64)
        if struct.unpack_from("<i", d, spec_off - 4 - 8 * n)[0] == n
    )
    cnt_off = spec_off - 4 - 8 * lvl_cnt
    usage_off = cnt_off - 84
    ae_off = next(
        cand_off
        for cand_off in range(max(0, usage_off - 1024), usage_off - 1)
        if struct.unpack_from("<H", d, cand_off)[0] > 0
        and cand_off + 2 + sum(
            7 + struct.unpack_from("<H", d, cand_off + 2)[0]
            for _ in [0]
        )
        <= usage_off
    )
    # Locate exact ae_off by walking entries cleanly
    exact_ae_off = usage_off - 2
    for cand_off in range(max(0, usage_off - 1024), usage_off - 1):
        (acnt,) = struct.unpack_from("<H", d, cand_off)
        if not (1 <= acnt <= 16):
            continue
        pos = cand_off + 2
        ok = True
        for _ in range(acnt):
            if pos + 7 > usage_off:
                ok = False
                break
            (esize,) = struct.unpack_from("<H", d, pos)
            if esize < 28 or pos + 7 + esize > usage_off:
                ok = False
                break
            pos += 7 + esize
        if ok and pos == usage_off:
            exact_ae_off = cand_off
            break
    assert ae_off is not None
    return {
        "body_off": body_off,
        "ready_off": body_off + toff - 5,
        "spec_rel": spec_off,
        "cnt_rel": cnt_off,
        "lvl_cnt": lvl_cnt,
        "usage_rel": usage_off,
        "ae_rel": exact_ae_off,
    }


def _pack_quest_locals(vars_map: dict[int, tuple[str, Any]], *, has_sed: int = 0, sed: bytes = b"") -> bytes:
    """Serialize Quest ScriptLocals::SaveGame body."""
    parts = [struct.pack("<H", len(vars_map))]
    for vid in sorted(vars_map):
        vtype, val = vars_map[vid]
        if vtype == "ref":
            parts.append(struct.pack("<II", (vid & 0x0FFFFFFF) | 0xF0000000, int(val)))
        else:
            parts.append(struct.pack("<Id", vid, float(val)))
    parts.append(bytes([has_sed]))
    if has_sed:
        parts.append(sed)
    return b"".join(parts)


def test_player_level_up_attribute_bonus_counts_decode_and_diffs(tmp_path: Path) -> None:
    from vibqa.compare.ess_diff import _parse_player_achr_tail

    weye = DEFAULT_REPO_ROOT / "sandbox_config" / "Saves" / "weye.ess"
    ess = parse_ess(weye)
    rec14 = next(r for r in ess.change_records if r.form_id == 0x00000014)
    tail = _parse_player_achr_tail(rec14, ess)
    assert tail is not None
    assert tail["ready_to_level_up"] == 0
    assert tail["level_up_count"] == 1
    assert tail["attribute_skill_counts"] == ((0, 0, 2, 0, 5, 0, 0, 0),)

    raw = weye.read_bytes()
    loc = _locate_ess_extended(raw)
    po = _find_player_deep_offsets(raw, loc)

    # 1. Flip bReadyToLevelUp (0 -> 1)
    buf_ready = bytearray(raw)
    buf_ready[po["ready_off"]] = 1
    p_ready = tmp_path / "ready_lvl.ess"
    p_ready.write_bytes(bytes(buf_ready))
    res_ready = compare_ess_files(weye, p_ready, checkpoint="qa_end")
    assert res_ready["discrete_failures"] >= 1
    assert res_ready["records_summary"]["player_checks"][1]["matched"] is False
    assert any(
        d["attribute"] == "__ready_to_level_up__" and d["ref_count"] == 0 and d["cand_count"] == 1
        for d in res_ready["attribute_bonus_diffs"]
    )

    # 2. Equal-size AttributeSkillCounts counter mutation (Endurance 0 -> 5 => bonus +1 vs +3)
    buf_attr = bytearray(raw)
    attr_base = po["body_off"] + po["cnt_rel"] + 4
    buf_attr[attr_base + 5] = 5  # Endurance index 5
    p_attr = tmp_path / "attr_bonus.ess"
    p_attr.write_bytes(bytes(buf_attr))
    res_attr = compare_ess_files(weye, p_attr, checkpoint="qa_end")
    assert res_attr["discrete_failures"] >= 1
    assert res_attr["attribute_bonus_diffs"] == [
        {
            "level_index": 0,
            "attribute": "Endurance",
            "ref_count": 0,
            "cand_count": 5,
            "ref_bonus": 1,
            "cand_bonus": 3,
        }
    ]

    # 3. Expand iLevelUpCount from 1 -> 2 (+8B second pending AttributeSkillCounts row)
    old_body = rec14.data
    new_body = (
        old_body[: po["cnt_rel"]]
        + struct.pack("<i", 2)
        + old_body[po["cnt_rel"] + 4 : po["spec_rel"]]
        + struct.pack("<8b", 0, 0, 0, 0, 0, 8, 0, 0)
        + old_body[po["spec_rel"] :]
    )
    p_multi = tmp_path / "multi_lvlup.ess"
    p_multi.write_bytes(_replace_change_record(raw, 0x00000014, new_body))
    res_multi = compare_ess_files(weye, p_multi, checkpoint="qa_end")
    assert res_multi["discrete_failures"] >= 1
    assert any(d["attribute"] == "__level_up_count__" for d in res_multi["attribute_bonus_diffs"])
    assert any(
        d["level_index"] == 1 and d["attribute"] == "Endurance" and d["cand_bonus"] == 4
        for d in res_multi["attribute_bonus_diffs"]
    )


def test_player_active_effect_list_decode_and_semantic_tolerance(tmp_path: Path) -> None:
    from vibqa.compare.ess_diff import _parse_player_achr_tail

    weye = DEFAULT_REPO_ROOT / "sandbox_config" / "Saves" / "weye.ess"
    ess = parse_ess(weye)
    rec14 = next(r for r in ess.change_records if r.form_id == 0x00000014)
    tail = _parse_player_achr_tail(rec14, ess)
    assert tail is not None
    assert tail["active_effects_anchored"] is True
    assert tail["active_effects"] is not None
    assert len(tail["active_effects"]) == 2
    assert {e["spell_id"] for e in tail["active_effects"]} == {0x00047AD1, 0x00047AD2}
    assert all(e["magnitude"] == 50.0 and e["duration"] == 0.0 for e in tail["active_effects"])

    raw = weye.read_bytes()
    loc = _locate_ess_extended(raw)
    po = _find_player_deep_offsets(raw, loc)
    ae_abs = po["body_off"] + po["ae_rel"]
    first_data_abs = ae_abs + 2 + 7  # skip u16 cnt + u16 esize + u32 spellID + u8 effectIdx

    # 1. Small elapsed drift (+2.5s) AND bWornEnchantment garbage diff -> benign, must pass 100%
    buf_drift = bytearray(raw)
    (orig_el,) = struct.unpack_from("<f", buf_drift, first_data_abs)
    struct.pack_into("<f", buf_drift, first_data_abs, orig_el + 2.5)
    buf_drift[first_data_abs + 6] ^= 0x5A  # bWornEnchantment padding when source_id == 0
    p_drift = tmp_path / "ae_benign_drift.ess"
    p_drift.write_bytes(bytes(buf_drift))
    res_drift = compare_ess_files(weye, p_drift, checkpoint="qa_end")
    assert res_drift["discrete_failures"] == 0
    assert res_drift["active_effect_diffs"] == []
    assert res_drift["save_match_pct"] == 100.0

    # 2. Magnitude mutation (50.0 -> 25.0) -> semantic failure & active_effect_diffs entry
    buf_mag = bytearray(raw)
    struct.pack_into("<f", buf_mag, first_data_abs + 7, 25.0)
    p_mag = tmp_path / "ae_mag_bad.ess"
    p_mag.write_bytes(bytes(buf_mag))
    res_mag = compare_ess_files(weye, p_mag, checkpoint="qa_end")
    assert res_mag["discrete_failures"] >= 1
    assert len(res_mag["active_effect_diffs"]) == 1
    assert "magnitude" in res_mag["active_effect_diffs"][0]["reason"]

    # 3. Frozen timer (27194.7 -> 0.0) -> MUST FAIL strictly
    buf_frz = bytearray(raw)
    struct.pack_into("<f", buf_frz, first_data_abs, 0.0)
    p_frz = tmp_path / "ae_frozen.ess"
    p_frz.write_bytes(bytes(buf_frz))
    res_frz = compare_ess_files(weye, p_frz, checkpoint="qa_end")
    assert res_frz["discrete_failures"] >= 1
    assert len(res_frz["active_effect_diffs"]) == 1
    assert "elapsed" in res_frz["active_effect_diffs"][0]["reason"]

    # 4. Dropped second ActiveEffect (2 effects -> 1 effect) -> caught via missing_in_cand
    esize1 = struct.unpack_from("<H", rec14.data, po["ae_rel"] + 2)[0]
    after_eff1_rel = po["ae_rel"] + 2 + 7 + esize1
    body_drop = (
        rec14.data[: po["ae_rel"]]
        + struct.pack("<H", 1)
        + rec14.data[po["ae_rel"] + 2 : after_eff1_rel]
        + rec14.data[po["usage_rel"] :]
    )
    p_drop = tmp_path / "ae_dropped.ess"
    p_drop.write_bytes(_replace_change_record(raw, 0x00000014, body_drop))
    res_drop = compare_ess_files(weye, p_drop, checkpoint="qa_end")
    assert res_drop["discrete_failures"] >= 1
    assert any(d["reason"] == "missing_in_cand" for d in res_drop["active_effect_diffs"])


def test_quest_se07b_patrol_phase_exemption_and_strict_guards(tmp_path: Path) -> None:
    from vibqa.compare.ess_diff import CHANGE_QUEST_SCRIPT_ONLY, QUEST_SE07B_FORM_ID

    weye = DEFAULT_REPO_ROOT / "sandbox_config" / "Saves" / "weye.ess"
    raw = weye.read_bytes()

    base_vars = {
        31: ("num", 0.0),
        32: ("num", 0.0),
        33: ("num", 1.0),
        34: ("num", 0.0),
        35: ("num", 1.0),
        36: ("num", 0.0),
    }
    phase_vars = {
        31: ("num", 4.0),
        32: ("num", 3.0),
        33: ("num", 0.0),
        34: ("num", 1.0),
        35: ("num", 0.0),
        36: ("num", 1.0),
    }
    # Omitted zero vars in ref vs explicit non-zero vars in cand (size diff 27B vs 75B)
    ref_omitted = _pack_quest_locals({33: ("num", 1.0), 35: ("num", 1.0)})
    cand_phase = _pack_quest_locals(phase_vars)

    p_ref = tmp_path / "se07b_ref.ess"
    p_ok = tmp_path / "se07b_ok.ess"
    p_ref.write_bytes(
        _append_records_and_worldspaces(
            raw, [(QUEST_SE07B_FORM_ID, 59, CHANGE_QUEST_SCRIPT_ONLY, 125, ref_omitted)]
        )
    )
    p_ok.write_bytes(
        _append_records_and_worldspaces(
            raw, [(QUEST_SE07B_FORM_ID, 59, CHANGE_QUEST_SCRIPT_ONLY, 125, cand_phase)]
        )
    )
    res_ok = compare_ess_files(p_ref, p_ok, checkpoint="qa_end", seed_path=weye)
    assert res_ok["discrete_failures"] == 0
    assert res_ok["records_summary"]["quest_diffs"] == []

    # Full-save identical base_vars vs out-of-range / wrong-var / wrong-flags / has_sed failures
    p_ref2 = tmp_path / "se07b_ref2.ess"
    p_ref2.write_bytes(
        _append_records_and_worldspaces(
            raw, [(QUEST_SE07B_FORM_ID, 59, CHANGE_QUEST_SCRIPT_ONLY, 125, _pack_quest_locals(base_vars))]
        )
    )

    bad_cases = [
        ("out_of_range_guard", {**phase_vars, 31: ("num", 6.0)}, CHANGE_QUEST_SCRIPT_ONLY, 0, b""),
        ("out_of_range_silo", {**phase_vars, 34: ("num", 2.0)}, CHANGE_QUEST_SCRIPT_ONLY, 0, b""),
        ("non_int_guard", {**phase_vars, 32: ("num", 2.5)}, CHANGE_QUEST_SCRIPT_ONLY, 0, b""),
        ("non_patrol_var", {**phase_vars, 30: ("num", 1.0)}, CHANGE_QUEST_SCRIPT_ONLY, 0, b""),
        ("ref_typed_var", {**phase_vars, 31: ("ref", 0x14)}, CHANGE_QUEST_SCRIPT_ONLY, 0, b""),
        ("has_sed_diff", phase_vars, CHANGE_QUEST_SCRIPT_ONLY, 1, b"\x00" * 8),
        ("wrong_flags", phase_vars, 0x18000000, 0, b""),
    ]
    for cname, cvars, cflags, csed, csed_bytes in bad_cases:
        p_bad = tmp_path / f"se07b_{cname}.ess"
        p_bad.write_bytes(
            _append_records_and_worldspaces(
                raw,
                [
                    (
                        QUEST_SE07B_FORM_ID,
                        59,
                        cflags,
                        125,
                        _pack_quest_locals(cvars, has_sed=csed, sed=csed_bytes),
                    )
                ],
            )
        )
        res_bad = compare_ess_files(p_ref2, p_bad, checkpoint="qa_end")
        assert res_bad["discrete_failures"] >= 1, cname
        assert any(
            q["form_id"] == f"0x{QUEST_SE07B_FORM_ID:08X}"
            for q in res_bad["records_summary"]["quest_diffs"]
        ), cname


def test_world_record_payload_diffs_catches_real_and_filters_noise(tmp_path: Path) -> None:
    from vibqa.compare.ess_diff import CHANGE_QUEST_SCRIPT_ONLY, EXTRA_LEVELITEM_TAG, QUEST_SE07B_FORM_ID

    weye = DEFAULT_REPO_ROOT / "sandbox_config" / "Saves" / "weye.ess"
    ess = parse_ess(weye)
    raw = weye.read_bytes()

    cell_iref = 0
    for idx, cfid in enumerate(ess.form_ids):
        if cfid == 0x000313B2:
            cell_iref = idx
            break
    other_cell_iref = next(i for i, f in enumerate(ess.form_ids) if f != 0x000313B2 and f != 0)
    base_item_iref = 1

    def _inv_blob(tag: int, val_bytes: bytes) -> bytes:
        # u16 inv_cnt=1, iref=base_item_iref, s32 num=1, s32 xlist_cnt=1, u16 extra_cnt=1, tag + val
        return struct.pack("<HIiiHB", 1, base_item_iref, 1, 1, 1, tag) + val_bytes

    # Construct real world mutations across CELL, REFR(Lock), REFR(Move), CREA, NPC_, ACHR
    def _refr_move_blob(c_ir: int, x: float, hk_extra: bytes = b"") -> bytes:
        return struct.pack("<I6fH", c_ir, x, 10.0, 20.0, 0.0, 0.0, 0.0, len(hk_extra)) + hk_extra

    def _refr_anim_blob(ftime: float, seq_name: bytes, estate: int = 1) -> bytes:
        seq = (
            struct.pack("<HB", 1, len(seq_name))
            + seq_name
            + struct.pack("<fIfff", ftime, estate, 0.0, 0.0, 0.0)
        )
        cm2 = struct.pack("<H", 0)
        total_anim = len(seq) + len(cm2)
        return struct.pack("<HH", 0, total_anim) + seq + cm2

    def _actor_low_blob(
        c_ir: int,
        x: float,
        *,
        pkg_iref: int = 0,
        f_pkg_start: float = 0.0,
        f_hour_proc: float = 12.0,
        f_last_upd: float = -1.0,
        inv_tag: int | None = None,
        inv_val: bytes = b"",
    ) -> bytes:
        parts = [struct.pack("<I6fB", c_ir, x, 0.0, 0.0, 0.0, 0.0, 0.0, 3)]
        if inv_tag is not None:
            parts.append(_inv_blob(inv_tag, inv_val))
        parts.append(struct.pack("<H", 0))  # empty ExtraDataList
        # BaseProcess
        if pkg_iref:
            parts.append(struct.pack("<Ii", pkg_iref, 0))
        else:
            parts.append(struct.pack("<I", 0))
        parts.append(struct.pack("<ff", f_pkg_start, 5.0))
        # LowProcess (ver 125 >= 0x76)
        low_bytes = struct.pack(
            "<fiBBBBBffIiIIfb",
            f_hour_proc,
            10,
            0,
            0,
            0,
            0,
            0,
            0.0,
            0.0,
            0,
            0,
            0,
            0,
            0.0,
            0,
        )
        parts.append(low_bytes)
        # Actor tail (ver 125 >= 0x7B)
        actor_bytes = struct.pack(
            "<fBBBHIIBIIffBBffBB",
            f_last_upd,
            0,
            0,
            1,
            0,
            0,
            0,
            0,
            0,
            0,
            0.0,
            1.0,
            0,
            0,
            1.0,
            1.0,
            0,
            0,
        )
        parts.append(actor_bytes)
        return b"".join(parts)

    ref_extra = [
        # 1. Real CELL flag mutation (0x00 vs 0x40)
        (0x000158B2, 48, 0x00000008, 125, b"\x00"),
        # 2. Real REFR EXTRA_LOCK mutation (0x31: lock flags 1 vs 0)
        (0x00015EB3, 49, 0x00000040, 125, struct.pack("<HBBIB", 1, 0x31, 1, 0, 1)),
        # 3. Real REFR large Havok displacement (>1.0)
        (0x00900001, 49, 0x00000008, 125, _refr_move_blob(cell_iref, 100.0)),
        # 4. Real CREA skills mutation (flags 0x200)
        (0x00900002, 36, 0x00000200, 125, bytes([10, 20, 30])),
        # 5. Real non-player NPC_ attributes mutation (flags 0x8)
        (0x00900003, 35, 0x00000008, 125, bytes([50] * 8)),
        # 6. Real non-player ACHR cell+position+package mutation
        (0x00900004, 50, 0x00000004, 125, _actor_low_blob(cell_iref, 50.0)),
        # 7. Noise: REFR LVLI inventory difference (0x36 EXTRA_LEVELITEM)
        (0x00900010, 49, 0x08000000, 125, _inv_blob(EXTRA_LEVELITEM_TAG, struct.pack("<iB", 0, 0))),
        # 8. Noise: REFR same-cell Havok micro-jitter <=1.0 & active-vs-settled havok bytes
        (0x00900011, 49, 0x00000008, 125, _refr_move_blob(cell_iref, 10.0, b"\x01" * 16)),
        # 9. Noise: REFR Idle anim timestamp drift only
        (0x00900012, 49, 0x02000000, 125, _refr_anim_blob(12.5, b"Idle")),
        # 10. Noise: Non-player ACHR transient AI timer floats + LVLI only
        (
            0x00900013,
            50,
            0x08000004,
            125,
            _actor_low_blob(
                cell_iref,
                10.0,
                f_pkg_start=1.0,
                f_hour_proc=12.0,
                f_last_upd=2.0,
                inv_tag=EXTRA_LEVELITEM_TAG,
                inv_val=struct.pack("<iB", 0, 0),
            ),
        ),
        # 11. Noise: SE07B patrol guard (0x00056032) LowProcess phase while QUST 0x135ED unstarted
        (0x00056032, 50, 0x00000004, 125, _actor_low_blob(cell_iref, 100.0)),
        (QUEST_SE07B_FORM_ID, 59, CHANGE_QUEST_SCRIPT_ONLY, 125, _pack_quest_locals({31: ("num", 1.0)})),
    ]
    cand_extra = [
        (0x000158B2, 48, 0x00000008, 125, b"\x40"),
        (0x00015EB3, 49, 0x00000040, 125, struct.pack("<HBBIB", 1, 0x31, 1, 0, 0)),
        (0x00900001, 49, 0x00000008, 125, _refr_move_blob(cell_iref, 155.0)),
        (0x00900002, 36, 0x00000200, 125, bytes([99, 20, 30])),
        (0x00900003, 35, 0x00000008, 125, bytes([80] + [50] * 7)),
        (0x00900004, 50, 0x00000004, 125, _actor_low_blob(other_cell_iref, 500.0, pkg_iref=base_item_iref)),
        (0x00900010, 49, 0x08000000, 125, _inv_blob(EXTRA_LEVELITEM_TAG, struct.pack("<iB", 2, 1))),
        (0x00900011, 49, 0x00000008, 125, _refr_move_blob(cell_iref, 10.25, b"\x02" * 40)),
        (0x00900012, 49, 0x02000000, 125, _refr_anim_blob(99.25, b"Idle")),
        (
            0x00900013,
            50,
            0x08000004,
            125,
            _actor_low_blob(
                cell_iref,
                10.0,
                f_pkg_start=9.0,
                f_hour_proc=12.1,
                f_last_upd=9.0,
                inv_tag=EXTRA_LEVELITEM_TAG,
                inv_val=struct.pack("<iB", 5, 0),
            ),
        ),
        (0x00056032, 50, 0x00000004, 125, _actor_low_blob(cell_iref, 950.0, pkg_iref=base_item_iref)),
        (QUEST_SE07B_FORM_ID, 59, CHANGE_QUEST_SCRIPT_ONLY, 125, _pack_quest_locals({31: ("num", 4.0)})),
    ]

    p_ref = tmp_path / "world_ref.ess"
    p_cand = tmp_path / "world_cand.ess"
    p_ref.write_bytes(_append_records_and_worldspaces(raw, ref_extra))
    p_cand.write_bytes(_append_records_and_worldspaces(raw, cand_extra))

    res = compare_ess_files(p_ref, p_cand, checkpoint="qa_end", seed_path=weye)
    w_fids = {d["form_id"]: d for d in res["world_record_payload_diffs"]}
    assert set(w_fids) == {
        "0x000158B2",
        "0x00015EB3",
        "0x00900001",
        "0x00900002",
        "0x00900003",
        "0x00900004",
    }
    assert w_fids["0x000158B2"]["reasons"] == ["cell_cell_flags_mismatch"]
    assert w_fids["0x00015EB3"]["reasons"] == ["extra_data_mismatch"]
    assert w_fids["0x00900001"]["reasons"] == ["position_delta(55.0)"]
    assert w_fids["0x00900002"]["reasons"] == ["crea_state_mismatch"]
    assert w_fids["0x00900003"]["reasons"] == ["npc__state_mismatch"]
    assert "cell_mismatch" in w_fids["0x00900004"]["reasons"]
    assert "package_mismatch" in w_fids["0x00900004"]["reasons"]
    # Benign noise must stay completely clean and excluded from world_record_payload_diffs
    for clean_fid in ("0x00900010", "0x00900011", "0x00900012", "0x00900013", "0x00056032"):
        assert clean_fid not in w_fids
    assert res["discrete_failures"] == 0


def test_compare_ess_files_backward_compat_keys(tmp_path: Path) -> None:
    weye = DEFAULT_REPO_ROOT / "sandbox_config" / "Saves" / "weye.ess"
    expected_common = {
        "checkpoint",
        "comparable",
        "save_match_pct",
        "discrete_failures",
        "core_checks",
        "environment_drift",
        "skill_usage_diffs",
        "skill_level_diffs",
        "attribute_bonus_diffs",
        "active_effect_diffs",
        "world_record_payload_diffs",
        "created_form_diffs",
        "globals_summary",
        "records_summary",
        "excluded_metadata",
    }
    missing = compare_ess_files(tmp_path / "none1.ess", tmp_path / "none2.ess")
    assert expected_common <= set(missing)

    bad = tmp_path / "corrupt.ess"
    bad.write_bytes(b"NOT_AN_ESS")
    corrupt = compare_ess_files(weye, bad)
    assert expected_common <= set(corrupt)

    ok = compare_ess_files(weye, weye, seed_path=weye)
    assert expected_common <= set(ok)
    assert "delta_summary" in ok and "sky_weather" in ok
    assert ok["attribute_bonus_diffs"] == []
    assert ok["active_effect_diffs"] == []
    assert ok["world_record_payload_diffs"] == []


def test_a_long_journal_is_read_to_its_last_line() -> None:
    """batch1_neutral_118 had 509 lines, then 513, and from then on no journal, level or skills (AI-912)."""
    from dataclasses import replace

    from vibqa.compare.ess_diff import _parse_player_achr_tail

    ess = parse_ess(DEFAULT_REPO_ROOT / "sandbox_config" / "Saves" / "weye.ess")
    rec = next(r for r in ess.change_records if r.form_id == 0x00000014)
    tail = _parse_player_achr_tail(rec, ess)
    count = len(tail["quest_log"])
    known = b"".join(tag.encode("ascii") for tag in tail["known_effects"])
    end = rec.data.rfind(struct.pack("<I", len(tail["known_effects"])) + known)
    start = end - 6 * count
    assert struct.unpack_from("<H", rec.data, start - 2)[0] == count >= 1
    line = rec.data[start : start + 6]
    for lines in (511, 512, 2000):
        data = rec.data[: start - 2] + struct.pack("<H", lines) + line * (lines - count) + rec.data[start:]
        found = _parse_player_achr_tail(replace(rec, data=data, data_size=len(data)), ess)
        assert found is not None and len(found["quest_log"]) == lines
        assert found["skill_levels"] == tail["skill_levels"]
        assert found["quest_log"][-count:] == tail["quest_log"]
    # Stage 4 and item 1 of the 261st line from the end read as the number 260. Nothing newer than that was
    # in Urzara's journal any more, and the quest she worked at for 250 decisions was not in it (H-539).
    assert tail["topics_count"] > 0
    newer = struct.pack("<H", 400) + line * 139 + line[:4] + struct.pack("<H", 260)
    data = rec.data[: start - 2] + newer + line * (260 - count) + rec.data[start:]
    found = _parse_player_achr_tail(replace(rec, data=data, data_size=len(data)), ess)
    assert found is not None and len(found["quest_log"]) == 400
    for told in ("topics_count", "active_quest", "ready_to_level_up", "skill_levels"):
        assert found[told] == tail[told]
