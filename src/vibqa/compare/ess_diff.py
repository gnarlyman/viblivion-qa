"""Byte-accurate Oblivion (.ess) binary parser and cross-architecture semantic state differ."""

from __future__ import annotations

import hashlib
import math
import struct
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

ESS_MAGIC = b"TES4SAVEGAME"

FORM_TYPE_NAMES: dict[int, str] = {
    35: "NPC_",
    36: "CREA",
    48: "CELL",
    49: "REFR",
    50: "ACHR",
    51: "ACRE",
    57: "DIAL",
    58: "INFO",
    59: "QUST",
}

KNOWN_GLOBAL_NAMES: dict[int, str] = {
    0x00000035: "GameDay",
    0x00000036: "GameMonth",
    0x00000037: "GameYear",
    0x00000038: "GameHour",
    0x00000039: "GameDaysPassed",
    0x0000003A: "TimeScale",
}

TIME_ADVANCING_GLOBALS: set[int] = {0x00000038, 0x00000039}
PLAYER_FORM_IDS: set[int] = {0x00000007, 0x00000014, 0xFEFFFFFF}
CHANGE_QUEST_SCRIPT_ONLY = 0x08000000
CHANGE_REFR_INVENTORY_ONLY = 0x08000000
EXTRA_LEVELITEM_TAG = 0x36
UNLOADED_PROCESS_LEVELS = frozenset({0xFF, 0x03})
_SEED_ESS_CACHE: dict[str, tuple[int, int, EssSaveData]] = {}

EXCLUDED_ESS_METADATA: list[dict[str, str]] = [
    {
        "id": "ess_timestamps",
        "category": "SAVE_METADATA",
        "label": "Save wall-clock timestamps & save counter",
        "reason": "SYSTEMTIME (exe_time / game_time) and save_num increment independently in each run.",
    },
    {
        "id": "ess_thumbnail",
        "category": "SAVE_METADATA",
        "label": "Embedded savegame screenshot preview",
        "reason": "Evaluated separately by visual shot_png comparisons, not duplicated in save diff.",
    },
    {
        "id": "ess_iref_order",
        "category": "ARCH_ABI",
        "label": "Internal formIDs table index ordering",
        "reason": "All iref table indices are resolved to canonical 32-bit FormIDs before comparing.",
    },
    {
        "id": "ess_unloaded_lvli_acre",
        "category": "STOCHASTIC_SIM",
        "label": "Unloaded-cell ACRE LVLI startup rolls (0x08000000 + EXTRA_LEVELITEM)",
        "reason": (
            "Unvisited dungeon ACREs absent from seed save roll LVLI loot via srand(time(0)) on "
            "save load (frozen in Retail fixed-clock vs live epoch in viblivion)."
        ),
    },
]


@dataclass(slots=True)
class ChangeRecord:
    form_id: int
    form_type: int
    flags: int
    version: int
    data_size: int
    data: bytes

    @property
    def type_name(self) -> str:
        return FORM_TYPE_NAMES.get(self.form_type, f"T{self.form_type}")

    @property
    def is_dynamic(self) -> bool:
        return self.form_id >= 0xFF000000

    @property
    def sha256(self) -> str:
        return hashlib.sha256(self.data).hexdigest()


@dataclass(slots=True)
class EssSaveData:
    path: str
    size_bytes: int
    major_version: int
    minor_version: int
    header_version: int
    save_number: int
    pc_name: str
    pc_level: int
    pc_location: str
    game_days: float
    game_ticks: int
    screenshot_size: tuple[int, int]
    plugins: list[str]
    form_ids_offset: int
    records_num: int
    next_object_id: int
    world_id: int
    world_x: int
    world_y: int
    pc_cell_id: int
    pc_pos: tuple[float, float, float]
    globals: dict[int, float]
    section_sizes: dict[str, int]
    pc_combat_count: int
    created_forms: list[tuple[str, int, int, int, str]]
    change_records: list[ChangeRecord]
    temp_effects_size: int
    form_ids: tuple[int, ...]
    worldspaces: tuple[int, ...]
    se_in_se_world: bool | None = None
    se_crime_gold: float | None = None
    parse_complete: bool = True
    bytes_parsed: int = 0
    raw_extras: dict[str, Any] = field(default_factory=dict)


def resolve_iref(iref: int, form_ids: tuple[int, ...]) -> int:
    """Resolve an Oblivion .ess iref index to a canonical FormID."""
    if iref >= 0xFF000000:
        return int(iref)
    if 0 <= iref < len(form_ids):
        return int(form_ids[iref])
    return 0


def _read_bstr(data: bytes, offset: int) -> tuple[str, int]:
    if offset >= len(data):
        raise ValueError(f"Unexpected EOF reading bstring at offset {offset}")
    n = data[offset]
    offset += 1
    end = offset + n
    if end > len(data):
        raise ValueError(f"Truncated bstring len={n} at offset {offset}")
    text = data[offset:end].rstrip(b"\x00").decode("latin-1", errors="replace")
    return text, end


def parse_ess(path: Path) -> EssSaveData:
    """Parse an Oblivion TES4SAVEGAME .ess binary save file end-to-end."""
    data = path.read_bytes()
    total_len = len(data)
    if total_len < 64 or data[:12] != ESS_MAGIC:
        raise ValueError(f"Not a valid TES4SAVEGAME .ess file: {path}")

    off = 12
    major, minor = data[off], data[off + 1]
    off += 2
    off += 16  # SYSTEMTIME exe_time (wall-clock, non-comparable)
    hdr_ver, _hdr_size, save_num = struct.unpack_from("<III", data, off)
    off += 12

    pc_name, off = _read_bstr(data, off)
    (pc_level,) = struct.unpack_from("<H", data, off)
    off += 2
    pc_location, off = _read_bstr(data, off)
    game_days, game_ticks = struct.unpack_from("<fI", data, off)
    off += 8
    off += 16  # in-game SYSTEMTIME struct

    ss_size, ss_w, ss_h = struct.unpack_from("<III", data, off)
    off += 12
    pixel_bytes = ss_size - 8 if ss_size >= 8 and ss_size == 8 + (3 * ss_w * ss_h) else ss_size
    off += max(0, pixel_bytes)

    plugins_n = data[off]
    off += 1
    plugins: list[str] = []
    for _ in range(plugins_n):
        p_name, off = _read_bstr(data, off)
        plugins.append(p_name)

    # First read form_ids_offset so we can parse the FormID table and resolve global irefs cleanly.
    form_header_off = off
    (
        fid_off,
        records_num,
        next_oid,
        world_id,
        world_x,
        world_y,
        pc_cell_id,
        px,
        py,
        pz,
    ) = struct.unpack_from("<IIIIiiIfff", data, off)
    off += 40

    if fid_off + 4 > total_len:
        raise ValueError(f"Invalid formIDsOffset={fid_off} in {path} (size={total_len})")
    (fid_count,) = struct.unpack_from("<I", data, fid_off)
    fid_table_end = fid_off + 4 + (4 * fid_count)
    if fid_table_end > total_len:
        raise ValueError(f"Truncated formIDs table at {fid_off} in {path}")
    form_ids = struct.unpack_from(f"<{fid_count}I", data, fid_off + 4)

    ws_off = fid_table_end
    (ws_count,) = struct.unpack_from("<I", data, ws_off)
    ws_off += 4
    worldspaces = struct.unpack_from(f"<{ws_count}I", data, ws_off) if ws_count else ()
    final_off = ws_off + (4 * ws_count)

    # Parse Globals, global sections, created objects, and change records sequentially
    (globals_n,) = struct.unpack_from("<H", data, off)
    off += 2
    globals_resolved: dict[int, float] = {}
    for _ in range(globals_n):
        iref, val = struct.unpack_from("<If", data, off)
        off += 8
        canon = resolve_iref(iref, form_ids)
        key = canon if canon != 0 else iref
        globals_resolved[key] = float(val) if math.isfinite(val) else 0.0

    section_sizes: dict[str, int] = {}
    for sname in ("tes_class", "process_lists", "spectator_events", "sky_weather"):
        (sz,) = struct.unpack_from("<H", data, off)
        off += 2
        section_sizes[sname] = int(sz)
        off += sz

    (pc_combat_count,) = struct.unpack_from("<I", data, off)
    off += 4
    (created_n,) = struct.unpack_from("<I", data, off)
    off += 4

    created_forms: list[tuple[str, int, int, int, str]] = []
    for _ in range(created_n):
        rtype = data[off : off + 4].decode("ascii", errors="replace")
        dsize, rflags, rfid, _rvc = struct.unpack_from("<IIII", data, off + 4)
        body = data[off + 20 : off + 20 + dsize]
        off += 20 + dsize
        created_forms.append((rtype, int(rfid), int(rflags), int(dsize), hashlib.sha256(body).hexdigest()))

    for sname in ("quick_keys", "hud_reticle", "interface", "regions"):
        (sz,) = struct.unpack_from("<H", data, off)
        off += 2
        section_sizes[sname] = int(sz)
        off += sz

    change_records: list[ChangeRecord] = []
    se_in_world: bool | None = None
    se_crime_gold: float | None = None
    for _ in range(records_num):
        rfid, rtype, rflags, rver, rsize = struct.unpack_from("<IBIBH", data, off)
        body = data[off + 12 : off + 12 + rsize]
        off += 12 + rsize
        change_records.append(
            ChangeRecord(
                form_id=int(rfid),
                form_type=int(rtype),
                flags=int(rflags),
                version=int(rver),
                data_size=int(rsize),
                data=body,
            )
        )
        if rfid == 0xFEFFFFFF and len(body) >= 5:
            b_flag, f_gold = struct.unpack_from("<Bf", body, 0)
            se_in_world = bool(b_flag)
            se_crime_gold = float(f_gold) if math.isfinite(f_gold) else 0.0

    (temp_effects_size,) = struct.unpack_from("<I", data, off)
    off += 4 + temp_effects_size
    parse_complete = (off == fid_off) and (final_off == total_len)

    return EssSaveData(
        path=str(path),
        size_bytes=total_len,
        major_version=int(major),
        minor_version=int(minor),
        header_version=int(hdr_ver),
        save_number=int(save_num),
        pc_name=pc_name,
        pc_level=int(pc_level),
        pc_location=pc_location,
        game_days=float(game_days),
        game_ticks=int(game_ticks),
        screenshot_size=(int(ss_w), int(ss_h)),
        plugins=plugins,
        form_ids_offset=int(fid_off),
        records_num=int(records_num),
        next_object_id=int(next_oid),
        world_id=int(world_id),
        world_x=int(world_x),
        world_y=int(world_y),
        pc_cell_id=int(pc_cell_id),
        pc_pos=(float(px), float(py), float(pz)),
        globals=globals_resolved,
        section_sizes=section_sizes,
        pc_combat_count=int(pc_combat_count),
        created_forms=created_forms,
        change_records=change_records,
        temp_effects_size=int(temp_effects_size),
        form_ids=form_ids,
        worldspaces=worldspaces,
        se_in_se_world=se_in_world,
        se_crime_gold=se_crime_gold,
        parse_complete=parse_complete,
        bytes_parsed=final_off,
        raw_extras={"form_header_offset": form_header_off, "offset_at_fid_table": off},
    )


def _banded_score(delta: float, pass_tol: float, fail_tol: float) -> float:
    if delta <= pass_tol:
        return 1.0
    if delta >= fail_tol:
        return 0.0
    return 1.0 - (delta - pass_tol) / max(1e-12, fail_tol - pass_tol)


def _fmt_hex(fid: int) -> str:
    return f"0x{fid:08X}"


def _rec_category(fid: int, ftype: int) -> str:
    if fid in PLAYER_FORM_IDS:
        return "Player"
    if ftype == 59:
        return "Quest"
    if ftype == 48:
        return "Cell"
    if ftype in (35, 36, 50, 51):
        return "Actor"
    return "Other"


def _valid_quest_script_locals(data: bytes) -> bool:
    """Validate Oblivion CHANGE_QUEST_SCRIPT payload framing: u16 var_count + 12B slots + tail byte."""
    if len(data) < 3 or (len(data) - 3) % 12 != 0:
        return False
    (var_count,) = struct.unpack_from("<H", data, 0)
    return var_count == (len(data) - 3) // 12


def _is_unloaded_lvli_acre_roll(rec: ChangeRecord) -> bool:
    """Detect unloaded-cell ACRE leveled-loot startup rolls (0x08000000 + EXTRA_LEVELITEM 0x36)."""
    if rec.form_type != 51 or rec.is_dynamic or rec.flags != CHANGE_REFR_INVENTORY_ONLY:
        return False
    data = rec.data
    if len(data) < 23 or data[0] not in UNLOADED_PROCESS_LEVELS:
        return False
    (inv_count,) = struct.unpack_from("<H", data, 1)
    if not (1 <= inv_count <= 16):
        return False
    off = 3
    for _ in range(inv_count):
        if off + 20 > len(data):
            return False
        (xlist_array_cnt,) = struct.unpack_from("<I", data, off + 8)
        (xlist_entry_cnt,) = struct.unpack_from("<H", data, off + 12)
        if xlist_array_cnt != 1 or xlist_entry_cnt != 1 or data[off + 14] != EXTRA_LEVELITEM_TAG:
            return False
        off += 20
    return True


def _load_seed_ess(seed_path: Path | None) -> EssSaveData | None:
    if seed_path is None:
        return None
    try:
        st = seed_path.stat()
    except OSError:
        return None
    cache_key = str(seed_path.resolve())
    cached = _SEED_ESS_CACHE.get(cache_key)
    if cached and cached[0] == st.st_mtime_ns and cached[1] == st.st_size:
        return cached[2]
    try:
        parsed = parse_ess(seed_path)
    except Exception:
        return None
    if not parsed.parse_complete:
        return None
    _SEED_ESS_CACHE[cache_key] = (st.st_mtime_ns, st.st_size, parsed)
    return parsed


def _compute_delta_summary(
    seed: EssSaveData,
    ref: EssSaveData,
    cand: EssSaveData,
) -> dict[str, Any]:
    """Compare only globals and records that mutated vs seed in Retail or viblivion."""
    all_gids = sorted(set(seed.globals) | set(ref.globals) | set(cand.globals))
    delta_global_scores: list[float] = []
    delta_global_items: list[dict[str, Any]] = []
    dg_matched = 0

    for gid in all_gids:
        s_v = seed.globals.get(gid)
        r_v = ref.globals.get(gid)
        c_v = cand.globals.get(gid)
        mutated_vs_seed = (
            (r_v is None) != (s_v is None)
            or (c_v is None) != (s_v is None)
            or (s_v is not None and r_v is not None and abs(r_v - s_v) > 1e-4)
            or (s_v is not None and c_v is not None and abs(c_v - s_v) > 1e-4)
        )
        if not mutated_vs_seed:
            continue

        is_time = gid in TIME_ADVANCING_GLOBALS
        p_tol, f_tol = (0.02, 0.25) if is_time else (1e-3, 1.0)
        if r_v is None or c_v is None:
            sc = 0.0
            delta = None
            ok = False
        else:
            delta = abs(r_v - c_v)
            sc = _banded_score(delta, p_tol, f_tol)
            ok = delta <= p_tol
        if ok:
            dg_matched += 1
        delta_global_scores.append(sc)
        delta_global_items.append(
            {
                "form_id": _fmt_hex(gid),
                "name": KNOWN_GLOBAL_NAMES.get(gid, f"Global_{gid:08X}"),
                "seed": round(s_v, 4) if s_v is not None else None,
                "ref": round(r_v, 4) if r_v is not None else None,
                "cand": round(c_v, 4) if c_v is not None else None,
                "delta": round(delta, 4) if delta is not None else None,
                "matched": ok,
            }
        )

    seed_static = {rec.form_id: rec for rec in seed.change_records if not rec.is_dynamic}
    ref_static = {rec.form_id: rec for rec in ref.change_records if not rec.is_dynamic}
    cand_static = {rec.form_id: rec for rec in cand.change_records if not rec.is_dynamic}

    seed_dyn = sum(1 for rec in seed.change_records if rec.is_dynamic)
    ref_dyn = sum(1 for rec in ref.change_records if rec.is_dynamic)
    cand_dyn = sum(1 for rec in cand.change_records if rec.is_dynamic)

    def _rec_mutated(cur: ChangeRecord | None, base_r: ChangeRecord | None) -> bool:
        if (cur is None) != (base_r is None):
            return True
        if cur is None or base_r is None:
            return False
        return (
            cur.form_type != base_r.form_type
            or cur.flags != base_r.flags
            or cur.data_size != base_r.data_size
            or cur.data != base_r.data
        )

    delta_rec_scores: list[float] = []
    dr_matched = 0
    by_category: dict[str, dict[str, int]] = {
        "Player": {"matched": 0, "total": 0},
        "Quest": {"matched": 0, "total": 0},
        "Cell": {"matched": 0, "total": 0},
        "Actor": {"matched": 0, "total": 0},
        "Other": {"matched": 0, "total": 0},
    }
    mutated_quests: list[dict[str, Any]] = []
    priority_entries: list[dict[str, Any]] = []
    other_entries: list[dict[str, Any]] = []
    lvli_rng_excluded = 0

    for fid in sorted(set(seed_static) | set(ref_static) | set(cand_static)):
        s_rec = seed_static.get(fid)
        r_rec = ref_static.get(fid)
        c_rec = cand_static.get(fid)
        if not (_rec_mutated(r_rec, s_rec) or _rec_mutated(c_rec, s_rec)):
            continue
        if s_rec is None and (r_rec is None) != (c_rec is None):
            present = r_rec or c_rec
            if present is not None and _is_unloaded_lvli_acre_roll(present):
                lvli_rng_excluded += 1
                continue

        rep_rec = r_rec or c_rec or s_rec
        assert rep_rec is not None
        cat = _rec_category(fid, rep_rec.form_type)
        tname = FORM_TYPE_NAMES.get(rep_rec.form_type, f"T{rep_rec.form_type}")
        by_category[cat]["total"] += 1
        is_critical = cat in ("Player", "Quest")

        if r_rec is None or c_rec is None:
            sc = 0.0
            ok = False
            reason = "missing_in_cand" if c_rec is None else "extra_in_cand"
            bytes_identical = False
        else:
            type_ok = r_rec.form_type == c_rec.form_type
            flags_ok = r_rec.flags == c_rec.flags
            script_only_quest = (
                cat == "Quest"
                and r_rec.flags == CHANGE_QUEST_SCRIPT_ONLY
                and c_rec.flags == CHANGE_QUEST_SCRIPT_ONLY
                and _valid_quest_script_locals(r_rec.data)
                and _valid_quest_script_locals(c_rec.data)
            )
            size_ok = (
                (r_rec.data_size == c_rec.data_size)
                if (is_critical and not script_only_quest)
                else True
            )
            bytes_identical = r_rec.data == c_rec.data
            ok = type_ok and flags_ok and size_ok
            sc = 1.0 if ok else (0.5 if (type_ok and not flags_ok and size_ok) else 0.0)
            reason = (
                "matched"
                if ok
                else (
                    "type_mismatch"
                    if not type_ok
                    else ("size_mismatch" if not size_ok else "flag_mismatch")
                )
            )

        if ok:
            dr_matched += 1
            by_category[cat]["matched"] += 1
        delta_rec_scores.append(sc)

        entry = {
            "form_id": _fmt_hex(fid),
            "type": tname,
            "category": cat,
            "matched": ok,
            "reason": reason,
            "ref_flags": f"0x{r_rec.flags:08X}" if r_rec else None,
            "cand_flags": f"0x{c_rec.flags:08X}" if c_rec else None,
            "ref_size": r_rec.data_size if r_rec else None,
            "cand_size": c_rec.data_size if c_rec else None,
            "bytes_identical": bytes_identical,
        }
        if cat == "Quest":
            mutated_quests.append(entry)
        if not ok or cat in ("Quest", "Player"):
            priority_entries.append(entry)
        elif len(other_entries) < 40:
            other_entries.append(entry)

    all_scores = delta_global_scores + delta_rec_scores
    delta_match_pct = (
        round(100.0 * sum(all_scores) / len(all_scores), 2) if all_scores else 100.0
    )
    sample_records = (priority_entries + other_entries)[:40]
    return {
        "seed_name": Path(seed.path).name,
        "delta_match_pct": delta_match_pct,
        "total_mutated": len(all_scores),
        "delta_globals": {
            "matched": dg_matched,
            "total": len(delta_global_scores),
            "score_pct": (
                round(100.0 * sum(delta_global_scores) / len(delta_global_scores), 2)
                if delta_global_scores
                else 100.0
            ),
            "items": delta_global_items[:30],
        },
        "delta_records": {
            "matched": dr_matched,
            "total": len(delta_rec_scores),
            "score_pct": (
                round(100.0 * sum(delta_rec_scores) / len(delta_rec_scores), 2)
                if delta_rec_scores
                else 100.0
            ),
            "lvli_rng_excluded": lvli_rng_excluded,
            "by_category": by_category,
            "mutated_quests": mutated_quests,
            "mutated_records_sample": sample_records,
        },
        "dynamic_ref_delta": {
            "seed": seed_dyn,
            "ref": ref_dyn,
            "cand": cand_dyn,
            "ref_added": ref_dyn - seed_dyn,
            "cand_added": cand_dyn - seed_dyn,
            "matched": (ref_dyn - seed_dyn) == (cand_dyn - seed_dyn),
        },
    }


def compare_ess_files(
    ref_path: Path,
    cand_path: Path,
    *,
    checkpoint: str = "qa_end",
    seed_path: Path | None = None,
) -> dict[str, Any]:
    """Semantically diff two Oblivion .ess saves across core, globals, and records."""
    if not ref_path.is_file() or not cand_path.is_file():
        return {
            "checkpoint": checkpoint,
            "comparable": False,
            "reason": "missing_save_file",
            "save_match_pct": 0.0,
            "discrete_failures": 1,
            "core_checks": [],
            "globals_summary": {"matched": 0, "total": 0, "diffs": []},
            "records_summary": {},
            "excluded_metadata": EXCLUDED_ESS_METADATA,
        }

    try:
        ref = parse_ess(ref_path)
        cand = parse_ess(cand_path)
    except Exception as exc:
        return {
            "checkpoint": checkpoint,
            "comparable": False,
            "reason": f"parse_error: {exc}",
            "save_match_pct": 0.0,
            "discrete_failures": 1,
            "core_checks": [],
            "globals_summary": {"matched": 0, "total": 0, "diffs": []},
            "records_summary": {},
            "excluded_metadata": EXCLUDED_ESS_METADATA,
        }

    discrete_failures = 0
    core_checks: list[dict[str, Any]] = []

    def _add_discrete(name: str, r_val: Any, c_val: Any, ok: bool) -> None:
        nonlocal discrete_failures
        if not ok:
            discrete_failures += 1
        core_checks.append(
            {
                "name": name,
                "kind": "discrete",
                "ref": r_val,
                "cand": c_val,
                "passed": bool(ok),
                "score": 1.0 if ok else 0.0,
            }
        )

    _add_discrete(
        "parse_complete",
        ref.parse_complete,
        cand.parse_complete,
        ref.parse_complete and cand.parse_complete,
    )
    _add_discrete("pc_name", ref.pc_name, cand.pc_name, ref.pc_name == cand.pc_name)
    _add_discrete("pc_level", ref.pc_level, cand.pc_level, ref.pc_level == cand.pc_level)
    _add_discrete("pc_location", ref.pc_location, cand.pc_location, ref.pc_location == cand.pc_location)
    _add_discrete("plugins", ref.plugins, cand.plugins, ref.plugins == cand.plugins)
    _add_discrete("world_id", _fmt_hex(ref.world_id), _fmt_hex(cand.world_id), ref.world_id == cand.world_id)
    _add_discrete(
        "world_grid",
        [ref.world_x, ref.world_y],
        [cand.world_x, cand.world_y],
        (ref.world_x, ref.world_y) == (cand.world_x, cand.world_y),
    )
    _add_discrete(
        "pc_cell_id",
        _fmt_hex(ref.pc_cell_id),
        _fmt_hex(cand.pc_cell_id),
        ref.pc_cell_id == cand.pc_cell_id,
    )
    _add_discrete(
        "pc_combat_count",
        ref.pc_combat_count,
        cand.pc_combat_count,
        ref.pc_combat_count == cand.pc_combat_count,
    )
    ref_ws = sorted(_fmt_hex(w) for w in set(ref.worldspaces))
    cand_ws = sorted(_fmt_hex(w) for w in set(cand.worldspaces))
    _add_discrete("worldspaces", ref_ws, cand_ws, set(ref.worldspaces) == set(cand.worldspaces))

    ref_cf = sorted((r[0], _fmt_hex(r[1])) for r in ref.created_forms)
    cand_cf = sorted((r[0], _fmt_hex(r[1])) for r in cand.created_forms)
    _add_discrete("created_forms", len(ref_cf), len(cand_cf), ref_cf == cand_cf)

    _add_discrete(
        "se_in_se_world",
        ref.se_in_se_world,
        cand.se_in_se_world,
        ref.se_in_se_world == cand.se_in_se_world,
    )

    pos_drift = math.sqrt(sum((a - b) ** 2 for a, b in zip(ref.pc_pos, cand.pc_pos, strict=True)))
    pos_score = _banded_score(pos_drift, pass_tol=1.0, fail_tol=10.0)
    core_checks.append(
        {
            "name": "pc_pos",
            "kind": "continuous",
            "ref": [round(v, 3) for v in ref.pc_pos],
            "cand": [round(v, 3) for v in cand.pc_pos],
            "delta": round(pos_drift, 4),
            "passed": pos_drift <= 1.0,
            "score": round(pos_score, 4),
        }
    )

    if ref.se_crime_gold is not None or cand.se_crime_gold is not None:
        rg = float(ref.se_crime_gold or 0.0)
        cg = float(cand.se_crime_gold or 0.0)
        g_delta = abs(rg - cg)
        g_score = _banded_score(g_delta, pass_tol=0.01, fail_tol=1.0)
        if g_score == 0.0:
            discrete_failures += 1
        core_checks.append(
            {
                "name": "se_crime_gold",
                "kind": "continuous",
                "ref": round(rg, 3),
                "cand": round(cg, 3),
                "delta": round(g_delta, 4),
                "passed": g_delta <= 0.01,
                "score": round(g_score, 4),
            }
        )

    core_mean = sum(c["score"] for c in core_checks) / max(1, len(core_checks))

    # Canonical Globals diff
    all_global_ids = sorted(set(ref.globals) | set(cand.globals))
    global_scores: list[float] = []
    global_diffs: list[dict[str, Any]] = []
    globals_matched = 0
    for gid in all_global_ids:
        r_v = ref.globals.get(gid)
        c_v = cand.globals.get(gid)
        gname = KNOWN_GLOBAL_NAMES.get(gid, f"Global_{gid:08X}")
        if r_v is None or c_v is None:
            discrete_failures += 1
            global_scores.append(0.0)
            global_diffs.append(
                {
                    "form_id": _fmt_hex(gid),
                    "name": gname,
                    "ref": r_v,
                    "cand": c_v,
                    "delta": None,
                    "reason": "missing" if c_v is None else "extra",
                }
            )
            continue
        is_time = gid in TIME_ADVANCING_GLOBALS
        p_tol, f_tol = (0.02, 0.25) if is_time else (1e-3, 1.0)
        delta = abs(r_v - c_v)
        sc = _banded_score(delta, p_tol, f_tol)
        global_scores.append(sc)
        if delta <= p_tol:
            globals_matched += 1
        else:
            if not is_time and delta >= f_tol:
                discrete_failures += 1
            global_diffs.append(
                {
                    "form_id": _fmt_hex(gid),
                    "name": gname,
                    "ref": round(r_v, 5),
                    "cand": round(c_v, 5),
                    "delta": round(delta, 5),
                    "reason": "time_phase" if is_time and sc > 0.0 else "value_mismatch",
                }
            )

    globals_mean = (sum(global_scores) / len(global_scores)) if global_scores else 1.0

    # Change Records semantic parity (static FormIDs 1:1 + dynamic 0xFFxxxxxx count check)
    ref_static: dict[int, ChangeRecord] = {}
    cand_static: dict[int, ChangeRecord] = {}
    ref_dyn = 0
    cand_dyn = 0
    for rec in ref.change_records:
        if rec.is_dynamic:
            ref_dyn += 1
        else:
            ref_static[rec.form_id] = rec
    for rec in cand.change_records:
        if rec.is_dynamic:
            cand_dyn += 1
        else:
            cand_static[rec.form_id] = rec

    seed_obj = _load_seed_ess(seed_path)
    seed_static_fids = (
        {rec.form_id for rec in seed_obj.change_records if not rec.is_dynamic}
        if seed_obj is not None
        else None
    )

    all_static_fids = sorted(set(ref_static) | set(cand_static))
    rec_scores: list[float] = []
    missing_in_cand = 0
    extra_in_cand = 0
    flag_diffs = 0
    matched_records = 0
    lvli_rng_excluded = 0
    by_category: dict[str, dict[str, int]] = {
        "Player": {"matched": 0, "total": 0},
        "Quest": {"matched": 0, "total": 0},
        "Cell": {"matched": 0, "total": 0},
        "Actor": {"matched": 0, "total": 0},
        "Other": {"matched": 0, "total": 0},
    }
    player_checks: list[dict[str, Any]] = []
    quest_diffs: list[dict[str, Any]] = []
    sample_diffs: list[dict[str, Any]] = []

    for fid in all_static_fids:
        r_rec = ref_static.get(fid)
        c_rec = cand_static.get(fid)
        if (r_rec is None) != (c_rec is None):
            present = r_rec or c_rec
            absent_from_seed = (seed_static_fids is None) or (fid not in seed_static_fids)
            if present is not None and absent_from_seed and _is_unloaded_lvli_acre_roll(present):
                lvli_rng_excluded += 1
                continue
        ftype = (r_rec or c_rec).form_type  # type: ignore[union-attr]
        tname = FORM_TYPE_NAMES.get(ftype, f"T{ftype}")
        cat = _rec_category(fid, ftype)
        by_category[cat]["total"] += 1

        is_critical = cat in ("Player", "Quest")
        if r_rec is None or c_rec is None:
            if r_rec is not None:
                missing_in_cand += 1
            else:
                extra_in_cand += 1
            if is_critical:
                discrete_failures += 1
            rec_scores.append(0.0)
            entry = {
                "form_id": _fmt_hex(fid),
                "type": tname,
                "category": cat,
                "reason": "missing_in_cand" if c_rec is None else "extra_in_cand",
                "ref_flags": f"0x{r_rec.flags:08X}" if r_rec else None,
                "cand_flags": f"0x{c_rec.flags:08X}" if c_rec else None,
                "ref_size": r_rec.data_size if r_rec else None,
                "cand_size": c_rec.data_size if c_rec else None,
            }
            if cat == "Player":
                player_checks.append({**entry, "matched": False})
            elif cat == "Quest" and len(quest_diffs) < 30:
                quest_diffs.append(entry)
            if len(sample_diffs) < 30:
                sample_diffs.append(entry)
            continue

        type_ok = r_rec.form_type == c_rec.form_type
        flags_ok = r_rec.flags == c_rec.flags
        script_only_quest = (
            cat == "Quest"
            and r_rec.flags == CHANGE_QUEST_SCRIPT_ONLY
            and c_rec.flags == CHANGE_QUEST_SCRIPT_ONLY
            and _valid_quest_script_locals(r_rec.data)
            and _valid_quest_script_locals(c_rec.data)
        )
        size_ok = (r_rec.data_size == c_rec.data_size) if (is_critical and not script_only_quest) else True
        bytes_identical = r_rec.data == c_rec.data

        if not flags_ok:
            flag_diffs += 1

        ok = type_ok and flags_ok and size_ok
        if ok:
            matched_records += 1
            by_category[cat]["matched"] += 1
            rec_scores.append(1.0)
        else:
            if is_critical:
                discrete_failures += 1
            rec_scores.append(0.5 if (type_ok and not flags_ok and size_ok) else 0.0)

        if cat == "Player":
            player_checks.append(
                {
                    "form_id": _fmt_hex(fid),
                    "type": tname,
                    "matched": ok,
                    "ref_flags": f"0x{r_rec.flags:08X}",
                    "cand_flags": f"0x{c_rec.flags:08X}",
                    "ref_size": r_rec.data_size,
                    "cand_size": c_rec.data_size,
                    "bytes_identical": bytes_identical,
                }
            )
        if not ok:
            diff_item = {
                "form_id": _fmt_hex(fid),
                "type": tname,
                "category": cat,
                "reason": (
                    "type_mismatch"
                    if not type_ok
                    else ("size_mismatch" if not size_ok else "flag_mismatch")
                ),
                "ref_flags": f"0x{r_rec.flags:08X}",
                "cand_flags": f"0x{c_rec.flags:08X}",
                "ref_size": r_rec.data_size,
                "cand_size": c_rec.data_size,
                "bytes_identical": bytes_identical,
            }
            if cat == "Quest" and len(quest_diffs) < 30:
                quest_diffs.append(diff_item)
            if len(sample_diffs) < 30:
                sample_diffs.append(diff_item)

    dyn_ok = ref_dyn == cand_dyn
    if not dyn_ok:
        discrete_failures += 1
    rec_scores.append(1.0 if dyn_ok else 0.0)

    records_mean = (sum(rec_scores) / len(rec_scores)) if rec_scores else 1.0
    save_match_pct = round(100.0 * (0.30 * core_mean + 0.35 * globals_mean + 0.35 * records_mean), 2)

    delta_summary = _compute_delta_summary(seed_obj, ref, cand) if seed_obj is not None else None
    compared_static_total = len(all_static_fids) - lvli_rng_excluded

    return {
        "checkpoint": checkpoint,
        "comparable": True,
        "save_match_pct": save_match_pct,
        "discrete_failures": discrete_failures,
        "ref_size_bytes": ref.size_bytes,
        "cand_size_bytes": cand.size_bytes,
        "core_checks": core_checks,
        "globals_summary": {
            "matched": globals_matched,
            "total": len(all_global_ids),
            "score_pct": round(globals_mean * 100.0, 2),
            "diffs": global_diffs[:30],
        },
        "records_summary": {
            "ref_count": len(ref.change_records),
            "cand_count": len(cand.change_records),
            "ref_static_count": len(ref_static),
            "cand_static_count": len(cand_static),
            "matched": matched_records,
            "total": compared_static_total,
            "score_pct": round(records_mean * 100.0, 2),
            "missing_in_cand": missing_in_cand,
            "extra_in_cand": extra_in_cand,
            "flag_diffs": flag_diffs,
            "lvli_rng_excluded": lvli_rng_excluded,
            "dynamic_ref_count": {"ref": ref_dyn, "cand": cand_dyn, "matched": dyn_ok},
            "by_category": by_category,
            "player_checks": player_checks,
            "quest_diffs": quest_diffs,
            "sample_diffs": sample_diffs,
        },
        "delta_summary": delta_summary,
        "excluded_metadata": EXCLUDED_ESS_METADATA,
    }
