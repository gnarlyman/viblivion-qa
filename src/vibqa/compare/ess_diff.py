"""Byte-accurate Oblivion (.ess) binary parser and cross-architecture semantic state differ."""

from __future__ import annotations

import hashlib
import math
import struct
from contextlib import contextmanager
from contextvars import ContextVar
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
    0x00000035: "GameYear",
    0x00000036: "GameMonth",
    0x00000037: "GameDay",
    0x00000038: "GameHour",
    0x00000039: "GameDaysPassed",
    0x0000003A: "TimeScale",
}

SKILL_NAMES: tuple[str, ...] = (
    "Armorer",
    "Athletics",
    "Blade",
    "Block",
    "Blunt",
    "Hand To Hand",
    "Heavy Armor",
    "Alchemy",
    "Alteration",
    "Conjuration",
    "Destruction",
    "Illusion",
    "Mysticism",
    "Restoration",
    "Acrobatics",
    "Light Armor",
    "Marksman",
    "Mercantile",
    "Security",
    "Sneak",
    "Speechcraft",
)

ATTRIBUTE_NAMES: tuple[str, ...] = (
    "Strength",
    "Intelligence",
    "Willpower",
    "Agility",
    "Speed",
    "Endurance",
    "Personality",
    "Luck",
)

TIME_ADVANCING_GLOBALS: set[int] = {0x00000038, 0x00000039}
PLAYER_FORM_IDS: set[int] = {0x00000007, 0x00000014, 0xFEFFFFFF}
QUEST_SE07B_FORM_ID = 0x000135ED
SE07B_GUARD_PATROL_VAR_RANGES: dict[int, tuple[int, int]] = {
    31: (0, 5),
    32: (0, 5),
    33: (0, 1),
    34: (0, 1),
    35: (0, 1),
    36: (0, 1),
}
SE07B_PATROL_ACTOR_IDS: set[int] = {
    0x00056032,
    0x0007B14A,
    0x0007B3AA,
    0x0007B3AB,
    0x0007B3AC,
    0x0007B3AD,
}
WORLD_PAYLOAD_RECORD_TYPES: frozenset[str] = frozenset(
    {"ACHR", "ACRE", "NPC_", "CREA", "REFR", "CELL"}
)
CHANGE_QUEST_SCRIPT_ONLY = 0x08000000
CHANGE_REFR_INVENTORY_ONLY = 0x08000000
CHANGE_ACTOR_EXTRA_TRESPASS_PACKAGE = 0x00040000
CHANGE_REFR_EXTRA_MASK = 0x177577E0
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
    {
        "id": "ess_lvlc_dynamic_acre",
        "category": "STOCHASTIC_SIM",
        "label": "Exterior dynamic LVLC ACRE count (cell/worldspace-scaled when combat & non-LVLC match)",
        "reason": (
            "Exterior leveled-creature spawners (0xFFxxxxxx ACRE, flags & 0x12 == 0x12) roll "
            "ChanceNone/count via rand(); tolerance scales modestly with visited cells and shared "
            "worldspaces (2..8) only when pc_combat_count matches, non-LVLC dynamic refs match 1:1, "
            "and both runs actively spawned LVLC refs."
        ),
    },
    {
        "id": "ess_coc_sky_weather",
        "category": "STOCHASTIC_SIM",
        "label": "Exterior coc stochastic initial sky_weather roll (when pOverrideWeather == 0)",
        "reason": (
            "Exterior coc cell transitions roll initial pCurrentWeather via rand() unless locked "
            "by ForceWeather (fw); differences in pCurrentWeather with identical eMode, identical "
            "pDefaultWeather, and pOverrideWeather == 0 are classified as stochastic_coc_weather "
            "rather than engine weather bugs."
        ),
    },
    {
        "id": "ess_player_transient_sublists",
        "category": "STOCHASTIC_SIM",
        "label": "Player ACHR (0x14) transient HitEffect / Animation / overheard listTopics size deltas",
        "reason": (
            "When Player ACHR flags, known effects, listQuestLog, active quest, skill levels, and "
            "level-up state all match 100%, byte-length deltas fully explained by transient "
            "SpecialIdle_HitEffect timers, active Animation groups (+/-37B/74B), or overheard "
            "stochastic listTopics (+/-4B per topic) do not indicate player state divergence."
        ),
    },
    {
        "id": "ess_se07b_patrol_phase",
        "category": "STOCHASTIC_SIM",
        "label": "SE07B (0x000135ED) background patrol script phase & patrol guards",
        "reason": (
            "Unstarted SE07B (CHANGE_QUEST_SCRIPT_ONLY 0x08000000) ticks Guard01Go..Guard02Go "
            "(vars 31..32 in 0..5) and Silo01Go..Silo04Go (vars 33..36 in 0..1) via UpdateLowList; "
            "differences strictly inside those counters and matching LowProcess SE07B patrol guards "
            "reflect tick phase alignment rather than quest state divergence."
        ),
    },
    {
        "id": "ess_world_transient_noise",
        "category": "STOCHASTIC_SIM",
        "label": "Non-player world/actor LVLI rolls, Havok micro-jitter, Idle anim & AI float timers",
        "reason": (
            "Non-player equal-flag world records strip leveled LVLI inventory rolls (EXTRA_LEVELITEM "
            "0x36), sub-unit Havok settle jitter (<=1.0 within same cell), Idle controller sequence "
            "timestamps, and transient Actor/Process float timers while flagging all real state diffs."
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
    sky_weather: dict[str, Any] | None = None


def resolve_iref(iref: int, form_ids: tuple[int, ...]) -> int:
    """Resolve an Oblivion .ess iref index to a canonical FormID."""
    if iref >= 0xFF000000:
        return int(iref)
    if 0 <= iref < len(form_ids):
        return int(form_ids[iref])
    return 0


def _resolve_nullable_iref(iref: int, form_ids: tuple[int, ...]) -> int:
    """Resolve an iref where raw 0 represents a null pointer (Sky::SaveGame)."""
    if iref == 0:
        return 0
    return resolve_iref(iref, form_ids)


def _parse_sky_weather_section(raw_slice: bytes, form_ids: tuple[int, ...]) -> dict[str, Any] | None:
    """Decode Oblivion Sky::SaveGame binary section (28/32/40 bytes)."""
    sz = len(raw_slice)
    if sz >= 40:
        ci, li, di, oi, hr, lu, pct, mode, flags, acc = struct.unpack_from("<4I3fIIf", raw_slice, 0)
    elif sz >= 32:
        ci, li, di, oi, hr, lu, pct, mode = struct.unpack_from("<4I3fI", raw_slice, 0)
        flags, acc = 0, 0.0
    elif sz >= 28:
        ci, li, di, hr, lu, pct, mode = struct.unpack_from("<3I3fI", raw_slice, 0)
        oi, flags, acc = 0, 0, 0.0
    else:
        return None
    return {
        "size_bytes": sz,
        "cur_weather": _resolve_nullable_iref(ci, form_ids),
        "last_weather": _resolve_nullable_iref(li, form_ids),
        "default_weather": _resolve_nullable_iref(di, form_ids),
        "override_weather": _resolve_nullable_iref(oi, form_ids),
        "game_hour": float(hr) if math.isfinite(hr) else 0.0,
        "last_weather_update": float(lu) if math.isfinite(lu) else 0.0,
        "weather_pct": float(pct) if math.isfinite(pct) else 0.0,
        "sky_mode": int(mode),
        "flags": int(flags),
        "accel_begin_pct": float(acc) if math.isfinite(acc) else 0.0,
    }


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


_seed: ContextVar[dict[Path, EssSaveData | None] | None] = ContextVar("seed", default=None)


@contextmanager
def shared_seed(path: Path):
    """Share one immutable checkpoint parse only during the read-only seed probes."""
    token = _seed.set({path: None})
    try:
        yield
    finally:
        _seed.reset(token)


def parse_ess(path: Path) -> EssSaveData:
    cache = _seed.get()
    if cache is None or path not in cache:
        return _parse_ess(path)
    if cache[path] is None:
        cache[path] = _parse_ess(path)
    return cache[path]


def _parse_ess(path: Path) -> EssSaveData:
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
    sky_weather_data: dict[str, Any] | None = None
    for sname in ("tes_class", "process_lists", "spectator_events", "sky_weather"):
        (sz,) = struct.unpack_from("<H", data, off)
        off += 2
        section_sizes[sname] = int(sz)
        if sname == "sky_weather":
            sky_weather_data = _parse_sky_weather_section(data[off : off + sz], form_ids)
        off += sz

    (pc_combat_count,) = struct.unpack_from("<I", data, off)
    off += 4
    (created_n,) = struct.unpack_from("<I", data, off)
    off += 4

    created_forms: list[tuple[str, int, int, int, str]] = []
    created_form_bodies: list[tuple[str, int, int, bytes]] = []
    for _ in range(created_n):
        rtype = data[off : off + 4].decode("ascii", errors="replace")
        dsize, rflags, rfid, _rvc = struct.unpack_from("<IIII", data, off + 4)
        body = data[off + 20 : off + 20 + dsize]
        off += 20 + dsize
        created_forms.append((rtype, int(rfid), int(rflags), int(dsize), hashlib.sha256(body).hexdigest()))
        created_form_bodies.append((rtype, int(rfid), int(rflags), body))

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
        raw_extras={
            "form_header_offset": form_header_off,
            "offset_at_fid_table": off,
            "created_form_bodies": created_form_bodies,
        },
        sky_weather=sky_weather_data,
    )


def _eval_lvlc_dynamic_tolerance(
    ref: EssSaveData,
    cand: EssSaveData,
    ref_dyn: int,
    cand_dyn: int,
    ref_lvlc_dyn: int,
    cand_lvlc_dyn: int,
    seed_obj: EssSaveData | None,
) -> tuple[bool, bool, int, dict[str, Any]]:
    """Evaluate dynamic 0xFFxxxxxx ref parity with cell/worldspace-scaled LVLC ACRE tolerance."""
    shared_ws = set(ref.worldspaces) & set(cand.worldspaces)
    new_cells: int | None = None
    if seed_obj is not None:
        seed_cells = {rec.form_id for rec in seed_obj.change_records if rec.form_type == 48}
        ref_cells = {rec.form_id for rec in ref.change_records if rec.form_type == 48}
        cand_cells = {rec.form_id for rec in cand.change_records if rec.form_type == 48}
        new_cells = min(len(ref_cells - seed_cells), len(cand_cells - seed_cells))
        tol = min(8, 2 + (new_cells // 8) + max(0, len(shared_ws) - 3) * 2)
    else:
        tol = min(8, 2 + max(0, len(shared_ws) - 3) * 3)

    meta: dict[str, Any] = {
        "lvlc_tolerance": tol,
        "shared_worldspaces": len(shared_ws),
    }
    if new_cells is not None:
        meta["new_cells"] = new_cells

    if ref_dyn == cand_dyn:
        return True, False, tol, meta

    ref_other_dyn = ref_dyn - ref_lvlc_dyn
    cand_other_dyn = cand_dyn - cand_lvlc_dyn
    lvlc_diff = abs(ref_lvlc_dyn - cand_lvlc_dyn)
    if ref_other_dyn != cand_other_dyn or ref.pc_combat_count != cand.pc_combat_count or lvlc_diff > tol:
        return False, False, tol, meta

    # Anti-masking guard for >2 LVLC deltas: ensure both engines actively spawned LVLC refs
    # and the gap stays proportional rather than hiding a broken/disabled spawner (e.g. +14 vs 0).
    if lvlc_diff > 2 and seed_obj is not None:
        seed_lvlc_fids = {rec.form_id for rec in seed_obj.change_records if _is_dynamic_lvlc_acre(rec)}
        ref_added = sum(
            1
            for rec in ref.change_records
            if _is_dynamic_lvlc_acre(rec) and rec.form_id not in seed_lvlc_fids
        )
        cand_added = sum(
            1
            for rec in cand.change_records
            if _is_dynamic_lvlc_acre(rec) and rec.form_id not in seed_lvlc_fids
        )
        if ref_added <= 0 or cand_added <= 0 or lvlc_diff > max(2, max(ref_added, cand_added) // 2):
            return False, False, tol, meta

    return True, True, tol, meta


def _compare_sky_weather(ref: EssSaveData, cand: EssSaveData) -> dict[str, Any]:
    """Compare decoded Sky::SaveGame weather state and distinguish coc RNG vs override bugs."""
    rw = ref.sky_weather
    cw = cand.sky_weather
    if not rw or not cw:
        return {"available": False, "status": "unavailable"}

    same_cur = rw["cur_weather"] == cw["cur_weather"]
    same_last = rw["last_weather"] == cw["last_weather"]
    same_default = rw["default_weather"] == cw["default_weather"]
    same_override = rw["override_weather"] == cw["override_weather"]
    same_mode = rw["sky_mode"] == cw["sky_mode"]

    if same_cur and same_last and same_default and same_override and same_mode:
        status = "matched"
    elif (
        not same_cur
        and same_mode
        and same_default
        and same_last
        and rw["override_weather"] == 0
        and cw["override_weather"] == 0
        and rw["cur_weather"] != 0
        and cw["cur_weather"] != 0
    ):
        status = "stochastic_coc_weather"
    else:
        status = "weather_mismatch"

    return {
        "available": True,
        "status": status,
        "ref": {
            "cur_weather": _fmt_hex(rw["cur_weather"]),
            "last_weather": _fmt_hex(rw["last_weather"]),
            "default_weather": _fmt_hex(rw["default_weather"]),
            "override_weather": _fmt_hex(rw["override_weather"]),
            "sky_mode": rw["sky_mode"],
            "weather_pct": round(float(rw["weather_pct"]), 4),
        },
        "cand": {
            "cur_weather": _fmt_hex(cw["cur_weather"]),
            "last_weather": _fmt_hex(cw["last_weather"]),
            "default_weather": _fmt_hex(cw["default_weather"]),
            "override_weather": _fmt_hex(cw["override_weather"]),
            "sky_mode": cw["sky_mode"],
            "weather_pct": round(float(cw["weather_pct"]), 4),
        },
    }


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


def _parse_quest_script_locals(data: bytes, form_ids: tuple[int, ...]) -> dict[str, Any] | None:
    """Decode ScriptLocals::SaveGame payload (u16 count + 12B/8B slots + ScriptEffectData)."""
    if len(data) < 3:
        return None
    (var_count,) = struct.unpack_from("<H", data, 0)
    off = 2
    entries: dict[int, tuple[str, Any]] = {}
    for _ in range(var_count):
        if off + 4 > len(data):
            return None
        (var_id,) = struct.unpack_from("<I", data, off)
        off += 4
        if var_id & 0xF0000000:
            if off + 4 > len(data):
                return None
            (iref,) = struct.unpack_from("<I", data, off)
            off += 4
            resolved = _resolve_nullable_iref(iref, form_ids) if form_ids else int(iref)
            entries[int(var_id & 0x0FFFFFFF)] = ("ref", resolved)
        else:
            if off + 8 > len(data):
                return None
            (fval,) = struct.unpack_from("<d", data, off)
            off += 8
            entries[int(var_id)] = ("num", float(fval))
    if off >= len(data):
        return None
    has_sed = data[off]
    off += 1
    if has_sed not in (0, 1):
        return None
    if has_sed:
        if off + 8 != len(data):
            return None
        sed = data[off : off + 8]
    else:
        if off != len(data):
            return None
        sed = b""
    return {"vars": entries, "has_sed": int(has_sed), "sed": sed}


def _valid_quest_script_locals(data: bytes) -> bool:
    """Validate Oblivion CHANGE_QUEST_SCRIPT payload framing: u16 var_count + slots + tail."""
    return _parse_quest_script_locals(data, ()) is not None


def _is_int_within_range(val: Any, lo: int, hi: int, *, tol: float = 1e-4) -> bool:
    """Return True if float/int value represents an integer in [lo, hi]."""
    if not isinstance(val, (int, float)) or math.isnan(val) or math.isinf(val):
        return False
    rounded = round(float(val))
    return abs(float(val) - rounded) <= tol and lo <= rounded <= hi


def _is_se07b_patrol_var_diff(
    vid: int,
    rv: tuple[str, Any] | None,
    cv: tuple[str, Any] | None,
    *,
    tol: float = 1e-4,
) -> bool:
    """Return True iff `vid` is a stochastic SE07B guard/silo tick var with valid int range."""
    bounds = SE07B_GUARD_PATROL_VAR_RANGES.get(vid)
    if bounds is None:
        return False
    lo, hi = bounds
    r_type, r_val = rv if rv is not None else ("num", 0.0)
    c_type, c_val = cv if cv is not None else ("num", 0.0)
    if r_type != "num" or c_type != "num":
        return False
    return _is_int_within_range(r_val, lo, hi, tol=tol) and _is_int_within_range(
        c_val, lo, hi, tol=tol
    )


def _compare_quest_script_locals(
    r_parsed: dict[str, Any],
    c_parsed: dict[str, Any],
    *,
    form_id: int | None = None,
    r_flags: int | None = None,
    c_flags: int | None = None,
    tol: float = 1e-4,
) -> bool:
    """Compare decoded Quest ScriptLocals values (treating omitted zero locals as 0).

    For QUST 0x000135ED (SE07B 'Ritual of Mania') with flags == CHANGE_QUEST_SCRIPT_ONLY
    (0x08000000) on both sides and identical has_sed/sed, stochastic background patrol
    clock vars Guard01Go/Guard02Go (31..32 in 0..5) and Silo01Go..Silo04Go (33..36 in 0..1)
    are exempt as patrol phase drift; any other var or flag difference still fails strictly.
    """
    if r_parsed["has_sed"] != c_parsed["has_sed"] or r_parsed["sed"] != c_parsed["sed"]:
        return False
    se07b_script_only = (
        form_id == QUEST_SE07B_FORM_ID
        and r_flags == CHANGE_QUEST_SCRIPT_ONLY
        and c_flags == CHANGE_QUEST_SCRIPT_ONLY
    )
    r_vars: dict[int, tuple[str, Any]] = r_parsed["vars"]
    c_vars: dict[int, tuple[str, Any]] = c_parsed["vars"]
    for vid in set(r_vars) | set(c_vars):
        rv = r_vars.get(vid)
        cv = c_vars.get(vid)
        same = True
        if rv is None:
            assert cv is not None
            if cv[0] == "ref":
                same = cv[1] == 0
            else:
                same = not math.isnan(cv[1]) and abs(cv[1]) <= tol
        elif cv is None:
            if rv[0] == "ref":
                same = rv[1] == 0
            else:
                same = not math.isnan(rv[1]) and abs(rv[1]) <= tol
        elif rv[0] != cv[0]:
            same = False
        elif rv[0] == "ref":
            same = rv[1] == cv[1]
        else:
            same = (
                not math.isnan(rv[1])
                and not math.isnan(cv[1])
                and abs(rv[1] - cv[1]) <= tol
            )
        if not same:
            if se07b_script_only and _is_se07b_patrol_var_diff(vid, rv, cv, tol=tol):
                continue
            return False
    return True


def _parse_actor_base_change_record(
    rec: ChangeRecord,
    ess: EssSaveData,
    *,
    is_creature: bool = False,
) -> dict[str, Any] | None:
    """Decode TESActorBase + TESNPC/TESCreature SaveGame change record, resolving irefs."""
    d = rec.data
    f = rec.flags
    off = 0
    out: dict[str, Any] = {}
    try:
        if rec.version >= 0x6D and (f & 0x00000001):
            (out["form_flags"],) = struct.unpack_from("<I", d, off)
            off += 4
        if f & 0x00000008:
            if off + 8 > len(d):
                return None
            out["attributes"] = tuple(d[off : off + 8])
            off += 8
        if f & 0x00000010:
            if off + 16 > len(d):
                return None
            out["base_data"] = d[off : off + 16]
            off += 16
        if f & 0x00000040:
            (cnt,) = struct.unpack_from("<H", d, off)
            off += 2
            if off + cnt * 5 > len(d):
                return None
            facs: list[tuple[int, int]] = []
            for _ in range(cnt):
                ir, rank = struct.unpack_from("<Ib", d, off)
                off += 5
                facs.append((_resolve_nullable_iref(ir, ess.form_ids), int(rank)))
            out["factions"] = tuple(facs)
        if f & 0x00000020:
            (cnt,) = struct.unpack_from("<H", d, off)
            off += 2
            if off + cnt * 4 > len(d):
                return None
            spells: list[int] = []
            for _ in range(cnt):
                (ir,) = struct.unpack_from("<I", d, off)
                off += 4
                spells.append(_resolve_nullable_iref(ir, ess.form_ids))
            out["spells"] = tuple(spells)
        if f & 0x00000100:
            if off + 4 > len(d):
                return None
            out["ai_data"] = tuple(d[off : off + 4])
            off += 4
        if f & 0x00000004:
            (out["base_health"],) = struct.unpack_from("<I", d, off)
            off += 4
        if f & 0x10000000:
            (cnt,) = struct.unpack_from("<H", d, off)
            off += 2
            step = 5 if rec.version >= 0x34 else 8
            if off + cnt * step > len(d):
                return None
            mods: list[Any] = []
            for _ in range(cnt):
                if step == 5:
                    key, val = struct.unpack_from("<Bf", d, off)
                    mods.append((int(key), float(val)))
                else:
                    mods.append(d[off : off + 8])
                off += step
            out["modifiers"] = tuple(mods)
        if f & 0x00000080:
            if off >= len(d):
                return None
            clen = d[off]
            off += 1
            if off + clen > len(d):
                return None
            out["full_name"] = d[off : off + clen]
            off += clen
        if f & 0x00000200:
            skill_bytes = 3 if is_creature else 21
            if off + skill_bytes > len(d):
                return None
            out["skills"] = tuple(d[off : off + skill_bytes])
            off += skill_bytes
        if f & 0x00000400:
            (ir,) = struct.unpack_from("<I", d, off)
            off += 4
            out["combat_style"] = _resolve_nullable_iref(ir, ess.form_ids)
    except struct.error:
        return None
    if off != len(d):
        return None
    return out


def _parse_npc_change_record(rec: ChangeRecord, ess: EssSaveData) -> dict[str, Any] | None:
    """Decode TESNPC::SaveGame change record payload, resolving embedded irefs."""
    return _parse_actor_base_change_record(rec, ess, is_creature=False)


def _compare_npc_change_records(r_npc: dict[str, Any], c_npc: dict[str, Any]) -> bool:
    """Compare decoded TESNPC change records across flags, attributes, spells, skills, and modifiers."""
    if set(r_npc) != set(c_npc):
        return False
    for key, r_val in r_npc.items():
        c_val = c_npc[key]
        if key == "modifiers":
            if len(r_val) != len(c_val):
                return False
            for r_mod, c_mod in zip(r_val, c_val, strict=True):
                if isinstance(r_mod, tuple) and isinstance(c_mod, tuple):
                    if r_mod[0] != c_mod[0]:
                        return False
                    if math.isnan(r_mod[1]) or math.isnan(c_mod[1]) or abs(r_mod[1] - c_mod[1]) > 1e-4:
                        return False
                elif r_mod != c_mod:
                    return False
        elif r_val != c_val:
            return False
    return True


def _parse_cell_change_record(rec: ChangeRecord, ess: EssSaveData) -> dict[str, Any] | None:
    """Decode TESObjectCELL SaveGame payload (including optional exterior coords & SeenData)."""
    d = rec.data
    f = rec.flags
    off = 0
    out: dict[str, Any] = {}
    try:
        if f & 0x04000000:
            if off + 4 > len(d):
                return None
            ws_idx, cx, cy = struct.unpack_from("<Hbb", d, off)
            off += 4
            out["exterior_coord"] = (int(ws_idx), int(cx), int(cy))
        elif f & 0x02000000:
            if off + 6 > len(d):
                return None
            ws_idx, cx, cy = struct.unpack_from("<Hhh", d, off)
            off += 6
            out["exterior_coord"] = (int(ws_idx), int(cx), int(cy))
        if f & 0x08000000:
            (out["detach_time"],) = struct.unpack_from("<i", d, off)
            off += 4
        if f & 0x00000001:
            (out["form_flags"],) = struct.unpack_from("<I", d, off)
            off += 4
        if f & 0x00000008:
            out["cell_flags"] = int(d[off])
            off += 1
        if f & 0x10000000:
            rem = len(d) - off
            if rem == 32:
                out["seen_bits"] = d[off : off + 32]
                off += 32
            elif rem >= 36:
                bits0 = d[off : off + 32]
                (scnt,) = struct.unpack_from("<H", d, off + 32)
                off += 34
                secs: list[tuple[bytes, int, int]] = [(bits0, int(d[off]), int(d[off + 1]))]
                off += 2
                for _ in range(scnt - 1):
                    if off + 34 > len(d):
                        return None
                    sb = d[off : off + 32]
                    off += 32
                    secs.append((sb, int(d[off]), int(d[off + 1])))
                    off += 2
                out["int_seen_data"] = tuple(secs)
            else:
                return None
        if f & 0x00000010:
            clen = d[off]
            off += 1
            if off + clen > len(d):
                return None
            out["full_name"] = d[off : off + clen]
            off += clen
        if f & 0x00000020:
            (ir,) = struct.unpack_from("<I", d, off)
            off += 4
            out["ownership"] = _resolve_nullable_iref(ir, ess.form_ids)
        if f & 0x01000000:
            (pcnt,) = struct.unpack_from("<H", d, off)
            off += 2
            if off + pcnt * 2 > len(d):
                return None
            out["pathgrid_disabled"] = struct.unpack_from(f"<{pcnt}H", d, off)
            off += pcnt * 2
    except (struct.error, IndexError):
        return None
    if off != len(d):
        return None
    return out


def _read_iref(data: bytes, off: int, form_ids: tuple[int, ...]) -> tuple[int, int]:
    (ir,) = struct.unpack_from("<I", data, off)
    return _resolve_nullable_iref(ir, form_ids), off + 4


def _parse_script_locals_prefix(
    data: bytes,
    off: int,
    form_ids: tuple[int, ...],
) -> tuple[dict[str, Any], int] | None:
    """Decode ScriptLocals::SaveGame starting at `off`, returning (parsed_dict, next_off)."""
    if off + 3 > len(data):
        return None
    (var_count,) = struct.unpack_from("<H", data, off)
    off += 2
    entries: dict[int, tuple[str, Any]] = {}
    for _ in range(var_count):
        if off + 4 > len(data):
            return None
        (var_id,) = struct.unpack_from("<I", data, off)
        off += 4
        if var_id & 0xF0000000:
            if off + 4 > len(data):
                return None
            (iref,) = struct.unpack_from("<I", data, off)
            off += 4
            resolved = _resolve_nullable_iref(iref, form_ids) if form_ids else int(iref)
            entries[int(var_id & 0x0FFFFFFF)] = ("ref", resolved)
        else:
            if off + 8 > len(data):
                return None
            (fval,) = struct.unpack_from("<d", data, off)
            off += 8
            entries[int(var_id)] = ("num", float(fval))
    if off >= len(data):
        return None
    has_sed = data[off]
    off += 1
    if has_sed not in (0, 1):
        return None
    if has_sed:
        if off + 8 > len(data):
            return None
        sed = data[off : off + 8]
        off += 8
    else:
        sed = b""
    return {"vars": entries, "has_sed": int(has_sed), "sed": sed}, off


def _parse_package_prefix(
    data: bytes,
    off: int,
    form_ids: tuple[int, ...],
) -> tuple[tuple[Any, ...], int] | None:
    """Decode TESPackage::SaveGame starting at `off`, returning (tuple, next_off)."""
    if off + 9 > len(data):
        return None
    pack_flags = data[off : off + 8]
    off += 8
    cloc = data[off]
    off += 1
    loc: Any = None
    targ: Any = None
    if cloc & 1:
        if off + 5 > len(data):
            return None
        lt, irad = struct.unpack_from("<Bi", data, off)
        off += 5
        if lt <= 4:
            if off + 4 > len(data):
                return None
            lobj, off = _read_iref(data, off, form_ids)
        elif lt == 5:
            if off + 4 > len(data):
                return None
            (lobj,) = struct.unpack_from("<I", data, off)
            off += 4
        else:
            lobj = None
        loc = (int(lt), int(irad), lobj)
    if cloc & 2:
        if off + 5 > len(data):
            return None
        tt, ival = struct.unpack_from("<Bi", data, off)
        off += 5
        if tt in (0, 1):
            if off + 4 > len(data):
                return None
            tobj, off = _read_iref(data, off, form_ids)
        elif tt == 2:
            if off + 4 > len(data):
                return None
            (tobj,) = struct.unpack_from("<I", data, off)
            off += 4
        else:
            tobj = None
        targ = (int(tt), int(ival), tobj)
    if off + 4 > len(data):
        return None
    (proc_type,) = struct.unpack_from("<i", data, off)
    off += 4
    return (pack_flags, loc, targ, int(proc_type)), off


def _parse_active_effect_entry_prefix(
    data: bytes,
    off: int,
    form_ids: tuple[int, ...],
    version: int,
) -> tuple[dict[str, Any], int] | None:
    """Decode one ActiveEffect::SaveActiveEffect entry starting at `off`."""
    try:
        if version >= 0x2A:
            if off + 7 > len(data):
                return None
            (esize,) = struct.unpack_from("<H", data, off)
            off += 2
        else:
            return None
        (sp_ir,) = struct.unpack_from("<I", data, off)
        eff_idx = data[off + 4]
        off += 5
        if esize < 28 or off + esize > len(data):
            return None
        spell_id = _resolve_nullable_iref(sp_ir, form_ids)
        if sp_ir != 0 and spell_id == 0:
            return None
        (
            elapsed,
            b_started,
            b_finished,
            _b_worn_enchant,
            magnitude,
            duration,
            c_ir,
            t_ir,
            s_ir,
            b_done,
        ) = struct.unpack_from("<fBBBffIIIB", data, off)
        if not (math.isfinite(elapsed) and math.isfinite(magnitude) and math.isfinite(duration)):
            return None
        if b_started not in (0, 1) or b_finished not in (0, 1) or b_done not in (0, 1):
            return None
        if abs(elapsed) > 1e8 or abs(magnitude) > 1e7 or abs(duration) > 1e8:
            return None
        caster_id = _resolve_nullable_iref(c_ir, form_ids)
        target_id = _resolve_nullable_iref(t_ir, form_ids)
        source_id = _resolve_nullable_iref(s_ir, form_ids)
        if (
            (c_ir != 0 and caster_id == 0)
            or (t_ir != 0 and target_id == 0)
            or (s_ir != 0 and source_id == 0)
        ):
            return None
        return (
            {
                "spell_id": spell_id,
                "effect_index": int(eff_idx),
                "elapsed": float(elapsed),
                "started": int(b_started),
                "finished": int(b_finished),
                "magnitude": float(magnitude),
                "duration": float(duration),
                "caster_id": caster_id,
                "target_id": target_id,
                "source_id": source_id,
                "done": int(b_done),
                "esize": int(esize),
            },
            off + esize,
        )
    except struct.error:
        return None


def _parse_active_effect_list_prefix(
    data: bytes,
    off: int,
    form_ids: tuple[int, ...],
    version: int,
) -> tuple[tuple[dict[str, Any], ...], int] | None:
    """Decode ActiveEffect::SaveActiveEffectList starting at `off`."""
    if off + 2 > len(data):
        return None
    (cnt,) = struct.unpack_from("<H", data, off)
    off += 2
    if cnt > 256:
        return None
    out: list[dict[str, Any]] = []
    for _ in range(cnt):
        res = _parse_active_effect_entry_prefix(data, off, form_ids, version)
        if res is None:
            return None
        entry, off = res
        out.append(entry)
    return tuple(out), off


def _parse_extra_data_list(
    data: bytes,
    off: int,
    form_ids: tuple[int, ...],
    version: int,
) -> tuple[tuple[tuple[int, Any], ...], int] | None:
    """Decode ExtraDataList::SaveGame starting at `off`, returning (entries, next_off)."""
    if off + 2 > len(data):
        return None
    (cnt,) = struct.unpack_from("<H", data, off)
    off += 2
    extras: list[tuple[int, Any]] = []
    try:
        for _ in range(cnt):
            if off >= len(data):
                return None
            tag = int(data[off])
            off += 1
            if tag == 0x2A:
                (val,) = struct.unpack_from("<h", data, off)
                off += 2
                extras.append((tag, int(val)))
            elif tag == 0x46:
                extras.append((tag, struct.unpack_from("<ffbi", data, off)))
                off += 13
            elif tag == 0x52:
                (val,) = struct.unpack_from("<I", data, off)
                off += 4
                extras.append((tag, int(val)))
            elif tag in (0x2B, 0x2D, 0x2E, 0x37, 0x3D, 0x5C):
                (fval,) = struct.unpack_from("<f", data, off)
                off += 4
                extras.append((tag, float(fval)))
            elif tag in (0x2C, 0x2F, 0x33, 0x55, 0x5A):
                extras.append((tag, int(data[off])))
                off += 1
            elif tag in (0x1B, 0x1C, 0x25, 0x35, 0x47, 0x50):
                extras.append((tag, True))
            elif tag == 0x31:
                base_lvl = int(data[off])
                key_id, off = _read_iref(data, off + 1, form_ids)
                lock_flags = int(data[off])
                off += 1
                extras.append((tag, (base_lvl, key_id, lock_flags)))
            elif tag in (0x11, 0x22, 0x27, 0x28, 0x41, 0x48, 0x4F, 0x53):
                fid, off = _read_iref(data, off, form_ids)
                extras.append((tag, fid))
            elif tag == 0x29:
                (rank,) = struct.unpack_from("<i", data, off)
                off += 4
                extras.append((tag, int(rank)))
            elif tag == 0x12:
                sid, off = _read_iref(data, off, form_ids)
                ql_res = _parse_script_locals_prefix(data, off, form_ids)
                if ql_res is None:
                    return None
                ql, off = ql_res
                extras.append((tag, (sid, ql)))
            elif tag == 0x32:
                vals = struct.unpack_from("<6f", data, off)
                off += 24
                linked_door, off = _read_iref(data, off, form_ids)
                extras.append((tag, (vals, linked_door)))
            elif tag == 0x36:
                idx, bdef = struct.unpack_from("<iB", data, off)
                off += 5
                extras.append((tag, (int(idx), int(bdef))))
            elif tag == 0x39:
                sp, off = _read_iref(data, off, form_ids)
                tg, off = _read_iref(data, off, form_ids)
                st, off = _read_iref(data, off, form_ids)
                extras.append((tag, (sp, tg, st)))
            elif tag == 0x3A:
                tg, off = _read_iref(data, off, form_ids)
                ae_res = _parse_active_effect_list_prefix(data, off, form_ids, version)
                if ae_res is None:
                    return None
                effs, off = ae_res
                extras.append((tag, (tg, len(effs))))
            elif tag == 0x1E:
                loc, off = _read_iref(data, off, form_ids)
                vals = struct.unpack_from("<4f", data, off)
                off += 16
                extras.append((tag, (loc, vals)))
            elif tag == 0x1F:
                pid, off = _read_iref(data, off, form_ids)
                (idx,) = struct.unpack_from("<i", data, off)
                off += 4
                tid, off = _read_iref(data, off, form_ids)
                b1, b2 = int(data[off]), int(data[off + 1])
                off += 2
                created_pkg: Any = None
                if version >= 0x40 and pid >= 0xFF000000:
                    cpt = int(data[off])
                    off += 1
                    pkg_res = _parse_package_prefix(data, off, form_ids)
                    if pkg_res is None:
                        return None
                    created_pkg, off = pkg_res
                    created_pkg = (cpt, created_pkg)
                extras.append((tag, (pid, int(idx), tid, b1, b2, created_pkg)))
            elif tag == 0x20:
                pid, off = _read_iref(data, off, form_ids)
                pkg_val: Any = None
                if pid != 0:
                    pkg_res = _parse_package_prefix(data, off, form_ids)
                    if pkg_res is None:
                        return None
                    pkg_val, off = pkg_res
                extras.append((tag, (pid, pkg_val)))
            elif tag == 0x21:
                (pcnt,) = struct.unpack_from("<H", data, off)
                off += 2
                packs: list[tuple[int, int]] = []
                for _ in range(pcnt):
                    pid, off = _read_iref(data, off, form_ids)
                    packs.append((pid, int(data[off])))
                    off += 1
                extras.append((tag, tuple(packs)))
            elif tag == 0x23:
                (fcnt,) = struct.unpack_from("<H", data, off)
                off += 2
                followers: list[int] = []
                for _ in range(fcnt):
                    f_id, off = _read_iref(data, off, form_ids)
                    followers.append(f_id)
                extras.append((tag, tuple(followers)))
            elif tag == 0x3E:
                gid, off = _read_iref(data, off, form_ids)
                pos = struct.unpack_from("<3f", data, off)
                off += 12
                extras.append((tag, (gid, pos)))
            elif tag == 0x4A:
                slen = int(data[off])
                off += 1
                if off + slen > len(data):
                    return None
                extras.append((tag, data[off : off + slen]))
                off += slen
            elif tag == 0x4B:
                bufs: list[bytes] = []
                for _ in range(3):
                    (bsz,) = struct.unpack_from("<H", data, off)
                    off += 2
                    if off + bsz > len(data):
                        return None
                    bufs.append(data[off : off + bsz])
                    off += bsz
                extras.append((tag, tuple(bufs)))
            elif tag == 0x4E:
                (hcnt,) = struct.unpack_from("<H", data, off)
                off += 2
                hits: list[tuple[int, int]] = []
                for _ in range(hcnt):
                    hr, off = _read_iref(data, off, form_ids)
                    icnt, _ = struct.unpack_from("<hf", data, off)
                    off += 6
                    hits.append((hr, int(icnt)))
                extras.append((tag, tuple(hits)))
            elif tag == 0x59:
                slen = int(data[off])
                off += 1 + slen
                if off + 3 > len(data):
                    return None
                b_flags = tuple(data[off : off + 3])
                off += 3
                iq, off = _read_iref(data, off, form_ids)
                it, off = _read_iref(data, off, form_ids)
                ii, off = _read_iref(data, off, form_ids)
                extras.append((tag, (b_flags, iq, it, ii)))
            else:
                return None
    except (struct.error, IndexError):
        return None
    return tuple(extras), off


def _parse_inventory_changes(
    data: bytes,
    off: int,
    form_ids: tuple[int, ...],
    version: int,
) -> tuple[list[tuple[int, int, list[tuple[tuple[int, Any], ...]]]], int] | None:
    """Decode InventoryChanges::SaveGame starting at `off`."""
    if off + 2 > len(data):
        return None
    (cnt,) = struct.unpack_from("<H", data, off)
    off += 2
    items: list[tuple[int, int, list[tuple[tuple[int, Any], ...]]]] = []
    for _ in range(cnt):
        if off + 12 > len(data):
            return None
        base_id, off = _read_iref(data, off, form_ids)
        num, xcnt = struct.unpack_from("<ii", data, off)
        off += 8
        if xcnt < 0 or xcnt > 256:
            return None
        xlists: list[tuple[tuple[int, Any], ...]] = []
        for _ in range(xcnt):
            ex_res = _parse_extra_data_list(data, off, form_ids, version)
            if ex_res is None:
                return None
            ex, off = ex_res
            xlists.append(ex)
        items.append((base_id, int(num), xlists))
    return items, off


def _parse_attached_animation(data: bytes, off: int, version: int) -> tuple[tuple[Any, Any], int] | None:
    """Decode non-actor SaveAttachedAnimation (u16 isize + 2 NiControllerManagers)."""
    if off + 2 > len(data):
        return None
    (isize,) = struct.unpack_from("<H", data, off)
    off += 2
    if isize == 0:
        return ((), ()), off
    seq_tail_bytes = 24 if version < 0x71 else 20

    def _read_cm(pos: int) -> tuple[tuple[tuple[bytes, int], ...], int] | None:
        if pos + 2 > len(data):
            return None
        (sc,) = struct.unpack_from("<H", data, pos)
        pos += 2
        seqs: list[tuple[bytes, int]] = []
        for _ in range(sc):
            if pos >= len(data):
                return None
            nl = int(data[pos])
            pos += 1
            if pos + nl + seq_tail_bytes > len(data):
                return None
            name = data[pos : pos + nl]
            pos += nl
            _foffset, estate = struct.unpack_from("<fI", data, pos)
            pos += seq_tail_bytes
            seqs.append((name, int(estate)))
        return tuple(seqs), pos

    cm1 = _read_cm(off)
    if cm1 is None:
        return None
    cm2 = _read_cm(cm1[1])
    if cm2 is None or cm2[1] - off != isize:
        return None
    return (cm1[0], cm2[0]), cm2[1]


def _parse_modifier_list_skip(data: bytes, off: int, version: int) -> int | None:
    if off + 2 > len(data):
        return None
    (cnt,) = struct.unpack_from("<H", data, off)
    step = 5 if version >= 0x34 else 8
    end = off + 2 + cnt * step
    return end if end <= len(data) else None


def _parse_actor_tail_fields(
    data: bytes,
    off: int,
    flags: int,
    form_ids: tuple[int, ...],
    version: int,
    *,
    is_acre: bool,
) -> dict[str, Any] | None:
    """Decode Actor::SaveGame fields, trying horse rider fields for ACRE."""

    def _try(horse: bool) -> dict[str, Any] | None:
        p = off
        try:
            if p + 7 > len(data):
                return None
            _last_upd, force_run, force_sneak, proc_me = struct.unpack_from("<fBBB", data, p)
            p += 7
            life_state: int | None = None
            if flags & 0x00000040:
                if p >= len(data):
                    return None
                life_state = int(data[p])
                p += 1
            rider_id: int | None = None
            if horse:
                if p >= len(data):
                    return None
                has_rider = data[p]
                p += 1
                if has_rider not in (0, 1):
                    return None
                if has_rider:
                    if p + 4 > len(data):
                        return None
                    rider_id, p = _read_iref(data, p, form_ids)
            disp: tuple[tuple[int, int], ...] | None = None
            if flags & 0x00008000:
                if p + 2 > len(data):
                    return None
                (dcnt,) = struct.unpack_from("<H", data, p)
                p += 2
                dlist: list[tuple[int, int]] = []
                for _ in range(dcnt):
                    da, p = _read_iref(data, p, form_ids)
                    (dm,) = struct.unpack_from("<i", data, p)
                    p += 4
                    dlist.append((da, int(dm)))
                disp = tuple(dlist)
            armor_hash: int | None = None
            if flags & 0x20000000:
                (armor_hash,) = struct.unpack_from("<I", data, p)
                p += 4
            if p + 2 > len(data):
                return None
            (ccnt,) = struct.unpack_from("<H", data, p)
            p += 2
            if ccnt > 64 or p + ccnt * 8 > len(data):
                return None
            powers: list[int] = []
            for _ in range(ccnt):
                cp_id, p = _read_iref(data, p, form_ids)
                p += 4  # fTimeRemaining
                powers.append(cp_id)
            killer = _read_iref(data, p, form_ids) if version >= 0x32 else (0, p)
            p = killer[1]
            tmpl = _read_iref(data, p, form_ids) if version >= 0x3C else (0, p)
            p = tmpl[1]
            if version >= 0x44 and (flags & 0x00200000):
                p_next = _parse_modifier_list_skip(data, p, version)
                if p_next is None:
                    return None
                p = p_next
            murder_alarm = None
            add_mv_blk = None
            if version >= 0x45:
                if p + 5 > len(data):
                    return None
                murder_alarm = int(data[p])
                p += 1
                add_mv_blk, p = _read_iref(data, p, form_ids)
            dlg_item_targ = None
            if version >= 0x61:
                dlg_item_targ, p = _read_iref(data, p, form_ids)
            if version >= 0x65:
                p += 4  # fCheckMyDeadBodyTimer
            quest_targ = None
            in_water = None
            if version >= 0x71:
                if p + 14 > len(data):
                    return None
                _, quest_targ, in_water, _, _ = struct.unpack_from("<fBBff", data, p)
                p += 14
            set_on_death = int(data[p]) if version >= 0x73 else None
            if version >= 0x73:
                p += 1
            dead_flag = int(data[p]) if version >= 0x7B else None
            if version >= 0x7B:
                p += 1
            if p != len(data):
                return None
            return {
                "horse": horse,
                "rider": rider_id,
                "flags_bytes": (int(force_run), int(force_sneak), int(proc_me)),
                "life_state": life_state,
                "disp": disp,
                "armor_hash": armor_hash,
                "cast_powers": tuple(powers),
                "killer": killer[0],
                "template": tmpl[0],
                "murder_alarm": murder_alarm,
                "add_mv_blk": add_mv_blk,
                "dlg_item_targ": dlg_item_targ,
                "quest_targ": quest_targ,
                "in_water": in_water,
                "set_on_death": set_on_death,
                "dead_flag": dead_flag,
            }
        except (struct.error, IndexError):
            return None

    if is_acre:
        res = _try(True)
        if res is not None:
            return res
    return _try(False)


def _parse_world_actor_or_refr(rec: ChangeRecord, ess: EssSaveData) -> dict[str, Any] | None:
    """Decode TESObjectREFR / Actor change record into structured non-timer semantic state."""
    d = rec.data
    f = rec.flags
    fids = ess.form_ids
    ver = ess.header_version
    is_actor = rec.form_type in (50, 51)
    is_acre = rec.form_type == 51
    off = 0
    out: dict[str, Any] = {}
    try:
        if f & 0x00000002:
            if off + 0x24 > len(d):
                return None
            out["created_ref_data"] = d[off : off + 0x24]
            off += 0x24
        elif f & 0x0000000C:
            if f & 0x80000000:
                if off + 16 > len(d):
                    return None
                orig_loc, off = _read_iref(d, off, fids)
                orig_pos = struct.unpack_from("<3f", d, off)
                off += 12
                out["moved_orig"] = (orig_loc, orig_pos)
            if off + 28 > len(d):
                return None
            loc, off = _read_iref(d, off, fids)
            pos_ang = struct.unpack_from("<6f", d, off)
            off += 24
            out["cell"] = loc
            out["pos"] = pos_ang[:3]
            out["ang"] = pos_ang[3:]
        elif f & 0x00800000:
            if off + 4 > len(d):
                return None
            out["obliv_loc"], off = _read_iref(d, off, fids)

        if is_actor:
            if off >= len(d):
                return None
            out["proc_level"] = int(d[off])
            off += 1

        if f & 0x00000001:
            (out["form_flags"],) = struct.unpack_from("<I", d, off)
            off += 4

        if f & CHANGE_REFR_INVENTORY_ONLY:
            inv_res = _parse_inventory_changes(d, off, fids, ver)
            if inv_res is None:
                return None
            out["inv"], off = inv_res

        if is_actor or (f & CHANGE_REFR_EXTRA_MASK):
            ex_res = _parse_extra_data_list(d, off, fids, ver)
            if ex_res is None:
                return None
            out["extras"], off = ex_res

        if not is_actor:
            if f & 0x02000000:
                anim_res = _parse_attached_animation(d, off, ver)
                if anim_res is None:
                    return None
                out["anim_seqs"], off = anim_res
            if f & 0x00000008:
                if off + 2 > len(d):
                    return None
                (hk_sz,) = struct.unpack_from("<H", d, off)
                off += 2
                if off + hk_sz > len(d):
                    return None
                out["havok_size"] = int(hk_sz)
                off += hk_sz
            if ver >= 0x43 and (f & 0x00000010):
                if off + 4 > len(d):
                    return None
                (out["scale"],) = struct.unpack_from("<f", d, off)
                off += 4
            if off != len(d):
                return None
            return out

        pl = out["proc_level"]
        if pl == 0xFF:
            out["actor_tail"] = _parse_actor_tail_fields(
                d, off, f, fids, ver, is_acre=is_acre
            )
            return out if out["actor_tail"] is not None else None

        # BaseProcess -> LowProcess
        pkg_id, off = _read_iref(d, off, fids)
        pkg_proc_idx: int | None = None
        if pkg_id:
            if (f & 0x00020000) and pkg_id >= 0xFF000000:
                off += 1
                if not (f & 0x00010000):
                    pkg_res = _parse_package_prefix(d, off, fids)
                    if pkg_res is None:
                        return None
                    _, off = pkg_res
            (pkg_proc_idx,) = struct.unpack_from("<i", d, off)
            off += 4
        out["base_pkg"] = (pkg_id, pkg_proc_idx)
        off += 8  # fPackageStartTime, fSystemTimeClock

        # LowProcess
        off += 8  # fHourLastProcessed, iDateLastProcessed
        b1, b2, b3 = d[off], d[off + 1], d[off + 2]
        off += 3
        b4 = int(d[off]) if ver >= 0x34 else None
        if ver >= 0x34:
            off += 1
        b5 = int(d[off]) if ver >= 0x37 else None
        if ver >= 0x37:
            off += 1
        if ver >= 0x4B:
            off += 4  # fEssentialDownTimer
        item_used = None
        if ver >= 0x4F:
            off += 4  # fFadeDelayTimer
            item_used, off = _read_iref(d, off, fids)
        num_items_act = None
        if ver >= 0x56:
            (num_items_act,) = struct.unpack_from("<i", d, off)
            off += 4
        low_target, off = _read_iref(d, off, fids)
        low_loc, off = _read_iref(d, off, fids)
        if f & 0x00400000:
            p_next = _parse_modifier_list_skip(d, off, ver)
            if p_next is None:
                return None
            off = p_next
        if ver >= 0x74:
            off += 4  # fDeathTime
        combat_aggr = int(d[off]) if ver >= 0x76 else None
        if ver >= 0x76:
            off += 1
        out["low_state"] = (
            int(b1),
            int(b2),
            int(b3),
            b4,
            b5,
            item_used,
            num_items_act,
            low_target,
            low_loc,
            combat_aggr,
        )
        if pl <= 2:
            off += 4  # iHourPackageEvaluated
            if f & 0x00100000:
                p_next = _parse_modifier_list_skip(d, off, ver)
                if p_next is None:
                    return None
                off = p_next
        if pl in (2, 3):
            out["actor_tail"] = _parse_actor_tail_fields(
                d, off, f, fids, ver, is_acre=is_acre
            )
            return out if out["actor_tail"] is not None else None
        if pl not in (0, 1):
            return None

        # MiddleHighProcess
        want_wd, wd = int(d[off]), int(d[off + 1])
        off += 2
        if ver >= 0x34:
            off += 5  # bCheckMagicNode, fAlphaMult
        if ver >= 0x4D:
            off += 4  # fScriptRefractPower
        runonce_pkg = None
        if f & 0x00080000:
            rpid, off = _read_iref(d, off, fids)
            if rpid:
                cpt = int(d[off])
                off += 1
                rpkg = _parse_package_prefix(d, off, fids)
                if rpkg is None:
                    return None
                rpkg_data, off = rpkg
                (ridx,) = struct.unpack_from("<i", d, off)
                off += 4
                runonce_pkg = (rpid, cpt, rpkg_data, int(ridx))
            else:
                runonce_pkg = (0,)
        cmd_actor, off = _read_iref(d, off, fids)
        (e_use_item,) = struct.unpack_from("<i", d, off)
        off += 4
        been_attacked = int(d[off])
        off += 1
        off += 16  # lastSeenPostion(12), fEquippedWeight(4)
        (i_soul,) = struct.unpack_from("<h", d, off)
        off += 2
        sit_sleep, furn_idx = int(d[off]), int(d[off + 1])
        off += 2
        furn_id, off = _read_iref(d, off, fids)
        off += 17  # FurnitureMarker fheading(4), cnumber(1), position(12)
        knock_state = int(d[off])
        off += 1
        if f & 0x02000000:
            (anim_sz,) = struct.unpack_from("<H", d, off)
            off += 2
            if off + anim_sz > len(d):
                return None
            out["anim_blob_len"] = int(anim_sz)
            off += anim_sz
        cur_spell, off = _read_iref(d, off, fids)
        des_targ, off = _read_iref(d, off, fids)
        ae_res = _parse_active_effect_list_prefix(d, off, fids, ver)
        if ae_res is None:
            return None
        out["midhigh_effects"], off = ae_res
        if ver >= 0x45:
            off += 1
        if ver >= 0x49:
            off += 2
        if ver >= 0x65:
            off += 8  # fPursueTimer, fTorchEvalTimer
            (dcnt,) = struct.unpack_from("<H", d, off)
            off += 2
            dead_list: list[int] = []
            for _ in range(dcnt):
                did, off = _read_iref(d, off, fids)
                dead_list.append(did)
            out["dead_detect_list"] = tuple(dead_list)
        if ver >= 0x6D:
            off += 1
        if ver >= 0x71:
            pkg_spell, off = _read_iref(d, off, fids)
            out["pkg_spell"] = pkg_spell
        out["midhigh_state"] = (
            want_wd,
            wd,
            runonce_pkg,
            cmd_actor,
            int(e_use_item),
            been_attacked,
            int(i_soul),
            sit_sleep,
            furn_idx,
            furn_id,
            knock_state,
            cur_spell,
            des_targ,
        )
        if pl == 1:
            out["actor_tail"] = _parse_actor_tail_fields(
                d, off, f, fids, ver, is_acre=is_acre
            )
            return out if out["actor_tail"] is not None else None

        # HighProcess
        (
            b_greet,
            b_ht,
            b_cont_pc,
            b_act_anim,
            move_mode,
            anim_act,
            _last_det,
            bone_lod,
        ) = struct.unpack_from("<BBBBHhhI", d, off)
        off += 14
        off += 40 + (4 if ver >= 0x32 else 0)  # 10/11 HighProcess float timers
        (arrows_fired, wpn_alert) = struct.unpack_from("<iB", d, off)
        off += 5 + 12  # WeaponLastPos
        (speak_emo, fade_state) = struct.unpack_from("<ii", d, off)
        off += 8 + 20  # fFadeAlpha..fScriptPackageEndTime
        stop_flag = None
        guards_pursuing = None
        if ver >= 0x3F:
            stop_flag = int(d[off])
            (guards_pursuing,) = struct.unpack_from("<i", d, off + 1)
            off += 5
        if ver >= 0x42:
            off += 5  # bUnequippedArmorToSwim, fReEquipArmorTimer
        greet_actor, off = _read_iref(d, off, fids)
        last_det_actor, off = _read_iref(d, off, fids)
        tp_fade_ref, off = _read_iref(d, off, fids)
        (det_cnt,) = struct.unpack_from("<H", d, off)
        off += 2
        detected: list[tuple[int, int, int, int]] = []
        for _ in range(det_cnt):
            da, off = _read_iref(d, off, fids)
            dlvl, blos, ilvl = struct.unpack_from("<iBi", d, off)
            off += 9
            detected.append((da, int(dlvl), int(blos), int(ilvl)))
        seq_idx = int(d[off]) if (f & 0x02000000) else None
        if f & 0x02000000:
            off += 1
        (cc_sz,) = struct.unpack_from("<H", d, off)
        off += 2
        if off + cc_sz > len(d):
            return None
        off += cc_sz
        if ver >= 0x5A:
            off += 25 + 5  # 5x HeadTrackingTarget + lastTarget + bForceRotate
        if ver >= 0x5D:
            off += 8
        if ver >= 0x6A:
            _, off = _read_iref(d, off, fids)
        if ver >= 0x71:
            off += 24  # timers & turn bytes
        out["high_state"] = (
            int(b_greet),
            int(b_ht),
            int(b_cont_pc),
            int(b_act_anim),
            int(move_mode),
            int(anim_act),
            int(bone_lod),
            int(arrows_fired),
            int(wpn_alert),
            int(speak_emo),
            int(fade_state),
            stop_flag,
            guards_pursuing,
            greet_actor,
            last_det_actor,
            tp_fade_ref,
            tuple(detected),
            seq_idx,
        )
        out["actor_tail"] = _parse_actor_tail_fields(
            d, off, f, fids, ver, is_acre=is_acre
        )
        return out if out["actor_tail"] is not None else None
    except (struct.error, IndexError):
        return None


def _strip_lvli_inventory_items(
    inv: list[tuple[int, int, list[tuple[tuple[int, Any], ...]]]],
) -> list[tuple[int, int, list[tuple[tuple[int, Any], ...]]]]:
    return [
        entry
        for entry in inv
        if not any(any(tag == EXTRA_LEVELITEM_TAG for tag, _ in xlist) for xlist in entry[2])
    ]


def _compare_world_extras(
    r_extras: tuple[tuple[int, Any], ...],
    c_extras: tuple[tuple[int, Any], ...],
) -> bool:
    """Compare ExtraDataList entries strictly, tolerating <=0.02 numeric clock drift in EXTRA_SCRIPT."""
    if r_extras == c_extras:
        return True
    r_map = dict(r_extras)
    c_map = dict(c_extras)
    if len(r_extras) != len(c_extras) or set(r_map) != set(c_map):
        return False
    for tag, rv in r_map.items():
        cv = c_map[tag]
        if rv == cv:
            continue
        if tag == 0x12 and rv[0] == cv[0]:
            rql, cql = rv[1], cv[1]
            if rql["has_sed"] != cql["has_sed"] or rql["sed"] != cql["sed"]:
                return False
            rvs, cvs = rql["vars"], cql["vars"]
            if set(rvs) != set(cvs):
                return False
            for k in rvs:
                if rvs[k] != cvs[k]:
                    if (
                        rvs[k][0] != "num"
                        or cvs[k][0] != "num"
                        or math.isnan(rvs[k][1])
                        or math.isnan(cvs[k][1])
                        or abs(rvs[k][1] - cvs[k][1]) > 0.02
                    ):
                        return False
            continue
        return False
    return True


def _compare_world_record_payload(
    fid: int,
    tname: str,
    r_rec: ChangeRecord,
    c_rec: ChangeRecord,
    ref: EssSaveData,
    cand: EssSaveData,
    *,
    se07b_script_only: bool,
) -> list[str]:
    """Compare equal-flag non-player world/actor change record payloads, returning failure reasons."""
    if r_rec.data == c_rec.data:
        return []
    if tname in ("NPC_", "CREA"):
        rp = _parse_actor_base_change_record(r_rec, ref, is_creature=(tname == "CREA"))
        cp = _parse_actor_base_change_record(c_rec, cand, is_creature=(tname == "CREA"))
        if rp is not None and cp is not None:
            return [] if _compare_npc_change_records(rp, cp) else [f"{tname.lower()}_state_mismatch"]
        if r_rec.data_size != c_rec.data_size:
            return [f"size_mismatch({r_rec.data_size}v{c_rec.data_size})"]
        return [f"{tname.lower()}_payload_mismatch"]

    if tname == "CELL":
        rc = _parse_cell_change_record(r_rec, ref)
        cc = _parse_cell_change_record(c_rec, cand)
        if rc is None or cc is None:
            return ["cell_payload_mismatch"]
        reasons: list[str] = []
        for key in sorted(set(rc) | set(cc)):
            if rc.get(key) != cc.get(key):
                reasons.append(f"cell_{key}_mismatch")
        return reasons

    rp = _parse_world_actor_or_refr(r_rec, ref)
    cp = _parse_world_actor_or_refr(c_rec, cand)
    if rp is None or cp is None:
        if r_rec.data_size != c_rec.data_size:
            return [f"size_mismatch({r_rec.data_size}v{c_rec.data_size})"]
        return [f"{tname.lower()}_payload_mismatch"]

    reasons = []
    if rp.get("form_flags") != cp.get("form_flags"):
        reasons.append("form_flags_mismatch")
    if rp.get("created_ref_data") != cp.get("created_ref_data"):
        reasons.append("created_ref_data_mismatch")
    if rp.get("obliv_loc") != cp.get("obliv_loc"):
        reasons.append("oblivion_loc_mismatch")

    cell_ok = rp.get("cell") == cp.get("cell")
    if not cell_ok:
        reasons.append("cell_mismatch")
    if "pos" in rp and "pos" in cp:
        dist = math.dist(rp["pos"], cp["pos"])
        if dist > 1.0:
            reasons.append(f"position_delta({dist:.1f})")

    inv_ok = _strip_lvli_inventory_items(rp.get("inv", [])) == _strip_lvli_inventory_items(
        cp.get("inv", [])
    )
    if not inv_ok:
        reasons.append("inventory_mismatch")

    if (
        tname in ("ACHR", "ACRE")
        and fid in SE07B_PATROL_ACTOR_IDS
        and se07b_script_only
        and rp.get("proc_level") == 3
        and cp.get("proc_level") == 3
        and cell_ok
        and inv_ok
        and rp.get("actor_tail", {}).get("life_state")
        == cp.get("actor_tail", {}).get("life_state")
        and rp.get("actor_tail", {}).get("dead_flag")
        == cp.get("actor_tail", {}).get("dead_flag")
    ):
        return []

    if not _compare_world_extras(rp.get("extras", ()), cp.get("extras", ())):
        reasons.append("extra_data_mismatch")

    if tname == "REFR":
        if rp.get("anim_seqs") != cp.get("anim_seqs"):
            reasons.append("anim_sequence_mismatch")
        r_scale = rp.get("scale")
        c_scale = cp.get("scale")
        if (r_scale is None) != (c_scale is None) or (
            r_scale is not None and c_scale is not None and abs(r_scale - c_scale) > 1e-4
        ):
            reasons.append("scale_mismatch")
        return reasons

    if rp.get("proc_level") != cp.get("proc_level"):
        reasons.append(f"process_level({rp.get('proc_level')}v{cp.get('proc_level')})")
        return reasons
    if rp.get("base_pkg") != cp.get("base_pkg"):
        reasons.append("package_mismatch")
    if rp.get("low_state") != cp.get("low_state"):
        reasons.append("low_process_state_mismatch")
    if rp.get("midhigh_state") != cp.get("midhigh_state"):
        reasons.append("midhigh_state_mismatch")
    if rp.get("dead_detect_list") != cp.get("dead_detect_list"):
        reasons.append("dead_detect_mismatch")
    if rp.get("pkg_spell") != cp.get("pkg_spell"):
        reasons.append("package_spell_mismatch")
    if rp.get("high_state") != cp.get("high_state"):
        reasons.append("high_process_state_mismatch")
    if rp.get("anim_blob_len") != cp.get("anim_blob_len"):
        reasons.append(
            f"actor_anim_size({rp.get('anim_blob_len')}v{cp.get('anim_blob_len')})"
        )
    if rp.get("midhigh_effects") is not None or cp.get("midhigh_effects") is not None:
        r_me = rp.get("midhigh_effects", ())
        c_me = cp.get("midhigh_effects", ())
        r_sig = [(e["spell_id"], e["effect_index"], e["started"], e["done"]) for e in r_me]
        c_sig = [(e["spell_id"], e["effect_index"], e["started"], e["done"]) for e in c_me]
        if r_sig != c_sig:
            reasons.append("actor_active_effects_mismatch")
    if rp.get("actor_tail") != cp.get("actor_tail"):
        reasons.append("actor_state_mismatch")
    return reasons


def _parse_created_form_subrecords(body: bytes) -> list[tuple[str, bytes]] | None:
    """Parse TES4 created-form subrecord stream (4B type + u16 size + payload)."""
    subs: list[tuple[str, bytes]] = []
    pos = 0
    ext_size: int | None = None
    while pos + 6 <= len(body):
        stype = body[pos : pos + 4].decode("ascii", errors="replace")
        (ssz,) = struct.unpack_from("<H", body, pos + 4)
        pos += 6
        if stype == "XXXX" and ssz == 4:
            if pos + 4 > len(body):
                return None
            (ext_size,) = struct.unpack_from("<I", body, pos)
            pos += 4
            continue
        if ssz == 0 and ext_size is not None:
            ssz = ext_size
            ext_size = None
        if pos + ssz > len(body):
            return None
        subs.append((stype, body[pos : pos + ssz]))
        pos += ssz
    if pos != len(body):
        return None
    return subs


def _mask_created_form_subrecord(sub_type: str, payload: bytes) -> bytes:
    """Mask ONLY the 3 uninitialized struct tail-padding bytes after the last flag byte.

    ENIT (ENCH/ALCH: flags/bNoAutoCalc) and SPEL's 16-byte SPIT (type, cost, level, flags byte
    + 3 padding bytes; Retail writes stack garbage there, viblivion zeros).
    """
    if (sub_type == "ENIT" and len(payload) in (8, 16)) or (sub_type == "SPIT" and len(payload) == 16):
        return payload[:-3] + b"\x00\x00\x00"
    return payload


def _compare_created_forms(ref: EssSaveData, cand: EssSaveData) -> list[dict[str, Any]]:
    """Compare created_forms subrecord payloads while masking ENIT's 3-byte tail padding."""
    ref_bodies: list[tuple[str, int, int, bytes]] = ref.raw_extras.get("created_form_bodies", [])
    cand_bodies: list[tuple[str, int, int, bytes]] = cand.raw_extras.get("created_form_bodies", [])
    if not ref_bodies and ref.created_forms:
        ref_map: dict[tuple[str, int], tuple[int, bytes | str]] = {
            (r[0], r[1]): (r[2], r[4]) for r in ref.created_forms
        }
    else:
        ref_map = {(r[0], r[1]): (r[2], r[3]) for r in ref_bodies}
    if not cand_bodies and cand.created_forms:
        cand_map: dict[tuple[str, int], tuple[int, bytes | str]] = {
            (c[0], c[1]): (c[2], c[4]) for c in cand.created_forms
        }
    else:
        cand_map = {(c[0], c[1]): (c[2], c[3]) for c in cand_bodies}

    diffs: list[dict[str, Any]] = []
    for rtype, rfid in sorted(set(ref_map) | set(cand_map)):
        r_item = ref_map.get((rtype, rfid))
        c_item = cand_map.get((rtype, rfid))
        if r_item is None:
            diffs.append(
                {
                    "form_id": _fmt_hex(rfid),
                    "rec_type": rtype,
                    "reason": "extra_in_cand",
                    "subrecord_diffs": [],
                }
            )
            continue
        if c_item is None:
            diffs.append(
                {
                    "form_id": _fmt_hex(rfid),
                    "rec_type": rtype,
                    "reason": "missing_in_cand",
                    "subrecord_diffs": [],
                }
            )
            continue

        rflags, rbody = r_item
        cflags, cbody = c_item
        sub_diffs: list[str] = []
        if rflags != cflags:
            sub_diffs.append(f"flags: 0x{rflags:08X} != 0x{cflags:08X}")
        if isinstance(rbody, bytes) and isinstance(cbody, bytes):
            r_subs = _parse_created_form_subrecords(rbody)
            c_subs = _parse_created_form_subrecords(cbody)
            if r_subs is None or c_subs is None:
                if rbody != cbody:
                    sub_diffs.append("raw_body_mismatch")
            else:
                for idx, ((r_st, r_pl), (c_st, c_pl)) in enumerate(zip(r_subs, c_subs, strict=False)):
                    if r_st != c_st:
                        sub_diffs.append(f"{r_st}[{idx}] != {c_st}[{idx}]")
                    elif _mask_created_form_subrecord(r_st, r_pl) != _mask_created_form_subrecord(c_st, c_pl):
                        sub_diffs.append(f"{r_st}[{idx}]")
                if len(r_subs) != len(c_subs):
                    sub_diffs.append(f"subrecord_count: {len(r_subs)} != {len(c_subs)}")
        elif rbody != cbody:
            sub_diffs.append("body_hash_mismatch")

        if sub_diffs:
            reason = (
                "subrecord_mismatch"
                if any(not d.startswith("flags:") for d in sub_diffs)
                else "flag_mismatch"
            )
            diffs.append(
                {
                    "form_id": _fmt_hex(rfid),
                    "rec_type": rtype,
                    "reason": reason,
                    "subrecord_diffs": sub_diffs,
                }
            )
    return diffs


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


def _is_dynamic_lvlc_acre(rec: ChangeRecord) -> bool:
    """Detect dynamically spawned exterior leveled-creature ACREs (0xFFxxxxxx, flags & 0x12 == 0x12)."""
    return rec.is_dynamic and rec.form_type == 51 and (rec.flags & 0x00000012) == 0x00000012


def _attribute_bonus_mult(skill_count: int) -> int:
    """Return Oblivion's level-up attribute bonus multiplier for a pending count."""
    if skill_count >= 10:
        return 5
    if skill_count >= 8:
        return 4
    if skill_count >= 5:
        return 3
    if skill_count >= 1:
        return 2
    return 1


def _verify_player_pre_active_effects_anchor(
    d: bytes,
    ae_off: int,
    form_ids: tuple[int, ...],
) -> bool:
    """Validate ConflictingObjects/RandomDoorSpaceMap/weather/combat anchors before ae_off."""
    for cc in range(0, 64):
        co_off = ae_off - 2 - cc * 4
        if co_off < 8:
            break
        if struct.unpack_from("<H", d, co_off)[0] != cc:
            continue
        if any(
            (ir := struct.unpack_from("<I", d, co_off + 2 + i * 4)[0]) != 0
            and resolve_iref(ir, form_ids) == 0
            for i in range(cc)
        ):
            continue
        for rc in range(0, 64):
            ro_off = co_off - 2 - rc * 5
            if ro_off < 8:
                break
            if struct.unpack_from("<H", d, ro_off)[0] != rc:
                continue
            r_ok = True
            for i in range(rc):
                ir = struct.unpack_from("<I", d, ro_off + 2 + i * 5)[0]
                if ir != 0 and resolve_iref(ir, form_ids) == 0:
                    r_ok = False
                    break
            if not r_ok:
                continue
            if ro_off < 4:
                continue
            w_ir = struct.unpack_from("<I", d, ro_off - 4)[0]
            if w_ir != 0 and resolve_iref(w_ir, form_ids) == 0:
                continue
            for pc in range(0, 64):
                po_off = ro_off - 6 - pc * 4
                if po_off < 28:
                    break
                if struct.unpack_from("<H", d, po_off)[0] != pc:
                    continue
                if any(
                    (ir := struct.unpack_from("<I", d, po_off + 2 + i * 4)[0]) != 0
                    and resolve_iref(ir, form_ids) == 0
                    for i in range(pc)
                ):
                    continue
                if all(
                    (ir := struct.unpack_from("<I", d, po_off - 28 + k * 4)[0]) == 0
                    or resolve_iref(ir, form_ids) != 0
                    for k in range(7)
                ):
                    return True
    return False


def _parse_player_active_effect_list(
    d: bytes,
    usage_off: int,
    form_ids: tuple[int, ...],
    version: int,
) -> tuple[tuple[dict[str, Any], ...], bool] | None:
    """Back-scan and validate PlayerCharacter ActiveEffect::SaveActiveEffectList before fSkillUsage."""
    if usage_off < 2 or version < 0x2A:
        return None
    candidates: list[tuple[int, tuple[dict[str, Any], ...], bool]] = []
    min_off = max(0, usage_off - 4096)
    for ae_off in range(min_off, usage_off - 1):
        (cnt,) = struct.unpack_from("<H", d, ae_off)
        if cnt > 64:
            continue
        parsed = _parse_active_effect_list_prefix(d, ae_off, form_ids, version)
        if parsed is None:
            continue
        entries, end_off = parsed
        if end_off != usage_off:
            continue
        anchored = (
            _verify_player_pre_active_effects_anchor(d, ae_off, form_ids)
            if version >= 0x73
            else False
        )
        candidates.append((ae_off, entries, anchored))

    if not candidates:
        return None
    anchored_cands = [c for c in candidates if c[2]]
    if anchored_cands:
        chosen = max(anchored_cands, key=lambda c: len(c[1]))
        return chosen[1], True
    non_empty = [c for c in candidates if len(c[1]) > 0]
    chosen = max(non_empty, key=lambda c: len(c[1])) if non_empty else candidates[-1]
    return chosen[1], False


def _parse_player_achr_tail(rec: ChangeRecord, ess: EssSaveData) -> dict[str, Any] | None:
    """Decode the deterministic tail of PlayerCharacter::SaveGame (0x00000014).

    Extracts known effects, listQuestLog, listTopics, pActiveQuest, bReadyToLevelUp,
    iSkillAdvanceCount, fSkillLevels, iSpecializationCount, and fSkillUsage.
    """
    d = rec.data
    if len(d) < 700:
        return None
    name_bytes = ess.pc_name.encode("latin-1", errors="replace") + b"\x00"
    needle = bytes([len(name_bytes)]) + name_bytes
    # The class follows the name. A custom one adds its 52-byte data, name and texture (TESClass::SaveGame).
    name_off = d.rfind(needle, max(0, len(d) - 128 - 52 - 2 * 256))
    if name_off < 550:
        return None

    # TESNPC::SaveFaceGen is a fixed 541 bytes immediately before fullname
    facegen_off = name_off - 541
    known_eff: tuple[int, tuple[str, ...]] | None = None
    for cnt in range(0, 256):
        off = facegen_off - 4 - cnt * 4
        if off < 0:
            break
        if struct.unpack_from("<I", d, off)[0] == cnt:
            tags = d[off + 4 : facegen_off]
            if all(32 <= b < 127 for b in tags):
                known_eff = (off, tuple(tags[i : i + 4].decode("ascii") for i in range(0, len(tags), 4)))
                break
    if known_eff is None:
        return None
    ke_off, eff_tags = known_eff

    # Immediately before SaveKnownEffects is listQuestLog: u16 count + count * (u32 iref, u8 stage, u8 item)
    qlog: tuple[int, tuple[tuple[int, int, int], ...]] | None = None
    # A long career fills more than 511 lines, and then the whole journal read as nothing (AI-912).
    for qcnt in range(0x10000):
        qoff = ke_off - 2 - qcnt * 6
        if qoff < 0:
            break
        if struct.unpack_from("<H", d, qoff)[0] == qcnt:
            entries: list[tuple[int, int, int]] = []
            ok = True
            for i in range(qcnt):
                ir, st, it = struct.unpack_from("<IBB", d, qoff + 2 + i * 6)
                fid = resolve_iref(ir, ess.form_ids)
                if fid == 0 and ir != 0:
                    ok = False
                    break
                entries.append((fid, int(st), int(it)))
            if ok:
                qlog = (qoff, tuple(entries))
                break
    if qlog is None:
        return None
    qoff, qentries = qlog

    # Immediately before listQuestLog is listTopics: u16 count + count * u32 iref.
    topics: tuple[int, int] | None = None
    max_tcnt = min(2048, (qoff - 98) // 4)
    for tcnt in range(max_tcnt, -1, -1):
        toff = qoff - 2 - tcnt * 4
        if toff < 96:
            continue
        if struct.unpack_from("<H", d, toff)[0] != tcnt:
            continue
        ready_lvl = d[toff - 5]
        if ready_lvl not in (0, 1):
            continue
        ok = True
        for i in range(tcnt):
            ir = struct.unpack_from("<I", d, toff + 2 + i * 4)[0]
            if ir != 0 and resolve_iref(ir, ess.form_ids) == 0:
                ok = False
                break
        if ok:
            topics = (toff, tcnt)
            break
    if topics is None:
        return None
    toff, tcnt = topics

    active_q_iref = struct.unpack_from("<I", d, toff - 4)[0]
    active_q = resolve_iref(active_q_iref, ess.form_ids)
    ready_lvl = int(d[toff - 5])
    skill_adv = int(struct.unpack_from("<I", d, toff - 9)[0])
    skill_levels = tuple(int(v) for v in struct.unpack_from("<21i", d, toff - 93))
    spec_off = toff - 96
    spec_cnt = tuple(d[spec_off : toff - 93])

    # Before iSpecializationCount[3]:
    # save ver >= 0x58: fSkillUsage[21] (84B) + ilevelUpCount (4B) + N*8B AttributeSkillCounts
    # save ver <  0x58: fSkillUsage[21] (84B) + 8B AttributeSkillCounts
    skill_usage: tuple[float, ...] | None = None
    level_up_count: int | None = None
    attribute_skill_counts: tuple[tuple[int, ...], ...] | None = None
    usage_off: int | None = None
    if rec.version >= 0x58:
        max_lvl_cnt = min(256, max(0, (spec_off - 88) // 8))
        for lvl_cnt in range(max_lvl_cnt + 1):
            cnt_off = spec_off - 4 - 8 * lvl_cnt
            if cnt_off < 84:
                break
            if struct.unpack_from("<i", d, cnt_off)[0] != lvl_cnt:
                continue
            raw_usage = struct.unpack_from("<21f", d, cnt_off - 84)
            if all(math.isfinite(u) and (u == 0.0 or 1e-12 <= u <= 1e7) for u in raw_usage):
                skill_usage = tuple(float(u) for u in raw_usage)
                level_up_count = int(lvl_cnt)
                attribute_skill_counts = tuple(
                    tuple(int(x) for x in struct.unpack_from("<8b", d, cnt_off + 4 + idx * 8))
                    for idx in range(lvl_cnt)
                )
                usage_off = cnt_off - 84
                break
    elif spec_off >= 92:
        raw_usage = struct.unpack_from("<21f", d, spec_off - 92)
        if all(math.isfinite(u) and (u == 0.0 or 1e-12 <= u <= 1e7) for u in raw_usage):
            skill_usage = tuple(float(u) for u in raw_usage)
            level_up_count = 1
            attribute_skill_counts = (
                tuple(int(x) for x in struct.unpack_from("<8b", d, spec_off - 8)),
            )
            usage_off = spec_off - 92

    active_effects: tuple[dict[str, Any], ...] | None = None
    active_effects_anchored = False
    if usage_off is not None:
        ae_res = _parse_player_active_effect_list(d, usage_off, ess.form_ids, rec.version)
        if ae_res is not None:
            active_effects, active_effects_anchored = ae_res

    return {
        "known_effects": eff_tags,
        "quest_log": qentries,
        "topics_count": tcnt,
        "active_quest": active_q,
        "ready_to_level_up": ready_lvl,
        "skill_advance_count": skill_adv,
        "skill_levels": skill_levels,
        "spec_counts": spec_cnt,
        "skill_usage": skill_usage,
        "level_up_count": level_up_count,
        "attribute_skill_counts": attribute_skill_counts,
        "active_effects": active_effects,
        "active_effects_anchored": active_effects_anchored,
    }


def _compare_attribute_skill_counts(
    rt: dict[str, Any],
    ct: dict[str, Any],
) -> tuple[bool, list[dict[str, Any]]]:
    """Compare iLevelUpCount and per-level AttributeSkillCounts counters/bonus multipliers."""
    r_cnt = rt.get("level_up_count")
    c_cnt = ct.get("level_up_count")
    r_rows = rt.get("attribute_skill_counts")
    c_rows = ct.get("attribute_skill_counts")
    if (r_cnt is None) != (c_cnt is None) or (r_rows is None) != (c_rows is None):
        return False, [
            {
                "level_index": 0,
                "attribute": "__level_up_count__",
                "ref_count": r_cnt,
                "cand_count": c_cnt,
                "ref_bonus": None,
                "cand_bonus": None,
            }
        ]
    if r_cnt is None or c_cnt is None or r_rows is None or c_rows is None:
        return True, []

    diffs: list[dict[str, Any]] = []
    if rt.get("ready_to_level_up") != ct.get("ready_to_level_up"):
        diffs.append(
            {
                "level_index": -1,
                "attribute": "__ready_to_level_up__",
                "ref_count": rt.get("ready_to_level_up"),
                "cand_count": ct.get("ready_to_level_up"),
                "ref_bonus": None,
                "cand_bonus": None,
            }
        )
    if r_cnt != c_cnt:
        diffs.append(
            {
                "level_index": -1,
                "attribute": "__level_up_count__",
                "ref_count": int(r_cnt),
                "cand_count": int(c_cnt),
                "ref_bonus": None,
                "cand_bonus": None,
            }
        )
    max_levels = max(len(r_rows), len(c_rows))
    for lvl_idx in range(max_levels):
        r_row = r_rows[lvl_idx] if lvl_idx < len(r_rows) else (0,) * 8
        c_row = c_rows[lvl_idx] if lvl_idx < len(c_rows) else (0,) * 8
        for attr_idx, (rv, cv) in enumerate(zip(r_row, c_row, strict=True)):
            if rv != cv:
                diffs.append(
                    {
                        "level_index": lvl_idx,
                        "attribute": ATTRIBUTE_NAMES[attr_idx],
                        "ref_count": int(rv),
                        "cand_count": int(cv),
                        "ref_bonus": _attribute_bonus_mult(int(rv)),
                        "cand_bonus": _attribute_bonus_mult(int(cv)),
                    }
                )
    return len(diffs) == 0, diffs


def _active_effect_identity_key(eff: dict[str, Any]) -> tuple[int, int, int, int, int]:
    return (
        int(eff["spell_id"]),
        int(eff["effect_index"]),
        int(eff["caster_id"]),
        int(eff["target_id"]),
        int(eff["source_id"]),
    )


def _compare_active_effect_lists(
    rt: dict[str, Any],
    ct: dict[str, Any],
) -> tuple[bool, list[dict[str, Any]]]:
    """Compare PlayerCharacter ActiveEffectList semantically while tolerating small elapsed drift."""
    r_effs = rt.get("active_effects")
    c_effs = ct.get("active_effects")
    if r_effs is None and c_effs is None:
        return True, []
    if r_effs is None or c_effs is None:
        return False, [
            {
                "spell_id": None,
                "effect_index": None,
                "reason": "active_effects_unreadable",
                "ref_count": len(r_effs) if r_effs is not None else None,
                "cand_count": len(c_effs) if c_effs is not None else None,
            }
        ]

    from collections import defaultdict

    r_grouped: dict[tuple[int, int, int, int, int], list[dict[str, Any]]] = defaultdict(list)
    c_grouped: dict[tuple[int, int, int, int, int], list[dict[str, Any]]] = defaultdict(list)
    for eff in r_effs:
        r_grouped[_active_effect_identity_key(eff)].append(eff)
    for eff in c_effs:
        c_grouped[_active_effect_identity_key(eff)].append(eff)

    diffs: list[dict[str, Any]] = []
    for key in sorted(set(r_grouped) | set(c_grouped)):
        r_list = r_grouped.get(key, [])
        c_list = c_grouped.get(key, [])
        shared = min(len(r_list), len(c_list))
        for idx in range(shared):
            re_item = r_list[idx]
            ce_item = c_list[idx]
            item_reasons: list[str] = []
            if re_item["started"] != ce_item["started"]:
                item_reasons.append(f"started({re_item['started']}!={ce_item['started']})")
            if re_item["finished"] != ce_item["finished"]:
                item_reasons.append(f"finished({re_item['finished']}!={ce_item['finished']})")
            if re_item["done"] != ce_item["done"]:
                item_reasons.append(f"done({re_item['done']}!={ce_item['done']})")
            if abs(re_item["magnitude"] - ce_item["magnitude"]) > 1e-3:
                item_reasons.append(
                    f"magnitude({re_item['magnitude']:.3f}!={ce_item['magnitude']:.3f})"
                )
            r_dur, c_dur = re_item["duration"], ce_item["duration"]
            if (r_dur <= 0.0) != (c_dur <= 0.0) or abs(r_dur - c_dur) > 1e-2:
                item_reasons.append(f"duration({r_dur:.3f}!={c_dur:.3f})")
            r_el, c_el = re_item["elapsed"], ce_item["elapsed"]
            frozen_mismatch = (abs(r_el) < 1e-4 and abs(c_el) >= 1.0) or (
                abs(c_el) < 1e-4 and abs(r_el) >= 1.0
            )
            elapsed_tol = max(5.0, 0.15 * max(r_dur, c_dur)) if max(r_dur, c_dur) > 0.0 else 15.0
            if frozen_mismatch or abs(r_el - c_el) > elapsed_tol:
                item_reasons.append(f"elapsed({r_el:.2f}!={c_el:.2f})")
            if item_reasons:
                diffs.append(
                    {
                        "spell_id": _fmt_hex(key[0]),
                        "effect_index": key[1],
                        "caster_id": _fmt_hex(key[2]),
                        "target_id": _fmt_hex(key[3]),
                        "source_id": _fmt_hex(key[4]),
                        "reason": ",".join(item_reasons),
                        "ref_magnitude": round(re_item["magnitude"], 4),
                        "cand_magnitude": round(ce_item["magnitude"], 4),
                        "ref_duration": round(r_dur, 4),
                        "cand_duration": round(c_dur, 4),
                        "ref_elapsed": round(r_el, 4),
                        "cand_elapsed": round(c_el, 4),
                    }
                )
        for extra_idx in range(shared, len(r_list)):
            re_item = r_list[extra_idx]
            diffs.append(
                {
                    "spell_id": _fmt_hex(key[0]),
                    "effect_index": key[1],
                    "caster_id": _fmt_hex(key[2]),
                    "target_id": _fmt_hex(key[3]),
                    "source_id": _fmt_hex(key[4]),
                    "reason": "missing_in_cand",
                    "ref_magnitude": round(re_item["magnitude"], 4),
                    "cand_magnitude": None,
                    "ref_duration": round(re_item["duration"], 4),
                    "cand_duration": None,
                    "ref_elapsed": round(re_item["elapsed"], 4),
                    "cand_elapsed": None,
                }
            )
        for extra_idx in range(shared, len(c_list)):
            ce_item = c_list[extra_idx]
            diffs.append(
                {
                    "spell_id": _fmt_hex(key[0]),
                    "effect_index": key[1],
                    "caster_id": _fmt_hex(key[2]),
                    "target_id": _fmt_hex(key[3]),
                    "source_id": _fmt_hex(key[4]),
                    "reason": "extra_in_cand",
                    "ref_magnitude": None,
                    "cand_magnitude": round(ce_item["magnitude"], 4),
                    "ref_duration": None,
                    "cand_duration": round(ce_item["duration"], 4),
                    "ref_elapsed": None,
                    "cand_elapsed": round(ce_item["elapsed"], 4),
                }
            )
    return len(diffs) == 0, diffs


def _compare_player_achr_deep(
    rt: dict[str, Any],
    ct: dict[str, Any],
) -> tuple[
    bool,
    list[dict[str, Any]],
    list[dict[str, Any]],
    list[dict[str, Any]],
    list[dict[str, Any]],
]:
    """Compare all decoded Player ACHR semantic fields including attribute bonuses & active effects."""
    level_diffs: list[dict[str, Any]] = []
    for idx, (rv, cv) in enumerate(zip(rt["skill_levels"], ct["skill_levels"], strict=True)):
        if rv != cv:
            level_diffs.append(
                {
                    "skill_index": idx,
                    "skill_name": SKILL_NAMES[idx],
                    "ref_levels": int(rv),
                    "cand_levels": int(cv),
                }
            )

    usage_diffs: list[dict[str, Any]] = []
    r_usage = rt.get("skill_usage")
    c_usage = ct.get("skill_usage")
    usage_comparable = (r_usage is None) == (c_usage is None)
    if r_usage is not None and c_usage is not None:
        for idx, (ru, cu) in enumerate(zip(r_usage, c_usage, strict=True)):
            delta = abs(ru - cu)
            if math.isnan(ru) or math.isnan(cu) or delta > 1e-3:
                usage_diffs.append(
                    {
                        "skill_index": idx,
                        "skill_name": SKILL_NAMES[idx],
                        "ref_usage": round(float(ru), 6),
                        "cand_usage": round(float(cu), 6),
                        "delta": round(float(delta), 6),
                    }
                )

    attr_ok, attr_diffs = _compare_attribute_skill_counts(rt, ct)
    effects_ok, effect_diffs = _compare_active_effect_lists(rt, ct)

    tail_ok = (
        rt["known_effects"] == ct["known_effects"]
        and rt["quest_log"] == ct["quest_log"]
        and rt["active_quest"] == ct["active_quest"]
        and rt["ready_to_level_up"] == ct["ready_to_level_up"]
        and rt["skill_advance_count"] == ct["skill_advance_count"]
        and rt["spec_counts"] == ct["spec_counts"]
        and usage_comparable
        and not level_diffs
        and not usage_diffs
        and attr_ok
        and effects_ok
    )
    return tail_ok, usage_diffs, level_diffs, attr_diffs, effect_diffs


def _compare_player_achr_tails(
    rt: dict[str, Any],
    ct: dict[str, Any],
) -> tuple[bool, list[dict[str, Any]], list[dict[str, Any]]]:
    """Compare decoded Player ACHR tails, returning (ok, skill_usage_diffs, skill_level_diffs)."""
    tail_ok, usage_diffs, level_diffs, _, _ = _compare_player_achr_deep(rt, ct)
    return tail_ok, usage_diffs, level_diffs


def _check_player_achr_semantic_size(
    r_rec: ChangeRecord,
    c_rec: ChangeRecord,
    ref: EssSaveData,
    cand: EssSaveData,
) -> tuple[bool, str | None]:
    """Verify Player ACHR (0x14) tail parity and classify transient size deltas.

    Returns (ok, semantic_note). Fails strictly if quest log, active quest,
    known effects, skill levels, skill usage, level-up state, or unexplained bytes differ.
    """
    rt = _parse_player_achr_tail(r_rec, ref)
    ct = _parse_player_achr_tail(c_rec, cand)

    if r_rec.data_size == c_rec.data_size:
        if rt is not None and ct is not None:
            tail_ok, _, _ = _compare_player_achr_tails(rt, ct)
            if not tail_ok:
                return False, "player_tail_semantic_mismatch"
        return True, None

    if rt is None or ct is None:
        return False, None

    tail_ok, _, _ = _compare_player_achr_tails(rt, ct)
    if not tail_ok:
        return False, "player_tail_semantic_mismatch"

    total_delta = c_rec.data_size - r_rec.data_size
    topic_delta = ct["topics_count"] - rt["topics_count"]
    rem_delta = total_delta - (4 * topic_delta)
    notes: list[str] = []
    if topic_delta != 0:
        notes.append(f"listTopics({topic_delta:+d})")

    if rem_delta == 0:
        return True, "+".join(notes)

    r_he_cnt = r_rec.data.count(b"HitEffect")
    c_he_cnt = c_rec.data.count(b"HitEffect")
    if abs(rem_delta) <= 128 and r_he_cnt != c_he_cnt:
        notes.append(f"transient_HitEffect({rem_delta:+d}B)")
        return True, "+".join(notes)

    if abs(rem_delta) in (37, 74):
        notes.append(f"transient_Animation({rem_delta:+d}B)")
        return True, "+".join(notes)

    return False, f"unexplained_delta({rem_delta:+d}B)"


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


def _rec_mutated(cur: ChangeRecord | None, base_r: ChangeRecord | None) -> bool:
    """Return True if a change record was added, removed, or altered relative to `base_r`."""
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


def _is_se07b_script_only_pair(
    ref_static: dict[int, ChangeRecord],
    cand_static: dict[int, ChangeRecord],
) -> bool:
    """Return True if QUST 0x000135ED (SE07B) is unstarted (0x08000000 or absent) in both saves."""
    rq = ref_static.get(QUEST_SE07B_FORM_ID)
    cq = cand_static.get(QUEST_SE07B_FORM_ID)
    if rq is None and cq is None:
        return True
    if rq is None or cq is None:
        return False
    return rq.flags == CHANGE_QUEST_SCRIPT_ONLY and cq.flags == CHANGE_QUEST_SCRIPT_ONLY


def _evaluate_matched_change_record(
    fid: int,
    cat: str,
    tname: str,
    is_critical: bool,
    r_rec: ChangeRecord,
    c_rec: ChangeRecord,
    ref: EssSaveData,
    cand: EssSaveData,
    *,
    se07b_script_only: bool,
    mutated_vs_seed: bool,
) -> dict[str, Any]:
    """Evaluate type, flags, semantic size, and decoded payload for a shared static ChangeRecord."""
    type_ok = r_rec.form_type == c_rec.form_type
    flags_xor = r_rec.flags ^ c_rec.flags
    flags_ok = (flags_xor == 0) or (
        fid in (0x00000014, 0xFEFFFFFF)
        and flags_xor == CHANGE_ACTOR_EXTRA_TRESPASS_PACKAGE
        and r_rec.data_size == c_rec.data_size
    )
    script_only_quest = (
        cat == "Quest"
        and r_rec.flags == CHANGE_QUEST_SCRIPT_ONLY
        and c_rec.flags == CHANGE_QUEST_SCRIPT_ONLY
        and _valid_quest_script_locals(r_rec.data)
        and _valid_quest_script_locals(c_rec.data)
    )
    player_note: str | None = None
    payload_ok = True
    usage_diffs: list[dict[str, Any]] = []
    level_diffs: list[dict[str, Any]] = []
    attr_diffs: list[dict[str, Any]] = []
    ae_diffs: list[dict[str, Any]] = []
    world_diff_entry: dict[str, Any] | None = None

    if fid == 0x00000014 and type_ok and flags_ok:
        rt_tail = _parse_player_achr_tail(r_rec, ref)
        ct_tail = _parse_player_achr_tail(c_rec, cand)
        if rt_tail is not None and ct_tail is not None:
            _t_ok, usage_diffs, level_diffs, attr_diffs, ae_diffs = _compare_player_achr_deep(
                rt_tail, ct_tail
            )
        size_ok, player_note = _check_player_achr_semantic_size(r_rec, c_rec, ref, cand)
        if r_rec.data_size == c_rec.data_size and not size_ok:
            size_ok = True
            payload_ok = False
    else:
        size_ok = (
            (r_rec.data_size == c_rec.data_size)
            if (is_critical and not script_only_quest)
            else True
        )

    if fid == 0x00000007 and type_ok and flags_ok and size_ok:
        r_npc = _parse_npc_change_record(r_rec, ref)
        c_npc = _parse_npc_change_record(c_rec, cand)
        if r_npc is not None and c_npc is not None:
            payload_ok = _compare_npc_change_records(r_npc, c_npc)
        else:
            payload_ok = r_rec.data == c_rec.data
    elif script_only_quest and type_ok and flags_ok:
        r_ql = _parse_quest_script_locals(r_rec.data, ref.form_ids)
        c_ql = _parse_quest_script_locals(c_rec.data, cand.form_ids)
        if r_ql is not None and c_ql is not None:
            payload_ok = _compare_quest_script_locals(
                r_ql,
                c_ql,
                form_id=fid,
                r_flags=r_rec.flags,
                c_flags=c_rec.flags,
            )
        else:
            payload_ok = r_rec.data == c_rec.data
    elif (
        fid not in PLAYER_FORM_IDS
        and tname in WORLD_PAYLOAD_RECORD_TYPES
        and type_ok
        and flags_ok
        and mutated_vs_seed
    ):
        w_reasons = _compare_world_record_payload(
            fid,
            tname,
            r_rec,
            c_rec,
            ref,
            cand,
            se07b_script_only=se07b_script_only,
        )
        if w_reasons:
            if r_rec.data_size != c_rec.data_size and any(
                r.startswith("size_mismatch") or r.startswith("actor_anim_size")
                for r in w_reasons
            ):
                size_ok = False
            else:
                payload_ok = False
            world_diff_entry = {
                "form_id": _fmt_hex(fid),
                "rec_type": tname,
                "flags": f"0x{r_rec.flags:08X}",
                "ref_size": int(r_rec.data_size),
                "cand_size": int(c_rec.data_size),
                "reasons": w_reasons,
                "mutated_vs_seed": bool(mutated_vs_seed),
            }

    if (
        flags_xor == CHANGE_ACTOR_EXTRA_TRESPASS_PACKAGE
        and flags_ok
        and player_note is None
    ):
        player_note = "transient_trespass_flag_only"

    bytes_identical = r_rec.data == c_rec.data
    ok = type_ok and flags_ok and size_ok and payload_ok
    reason = (
        "matched"
        if ok
        else (
            "type_mismatch"
            if not type_ok
            else (
                "payload_mismatch"
                if (not size_ok and player_note == "player_tail_semantic_mismatch")
                else (
                    "size_mismatch"
                    if not size_ok
                    else ("flag_mismatch" if not flags_ok else "payload_mismatch")
                )
            )
        )
    )
    return {
        "ok": ok,
        "type_ok": type_ok,
        "flags_ok": flags_ok,
        "size_ok": size_ok,
        "payload_ok": payload_ok,
        "reason": reason,
        "player_note": player_note,
        "bytes_identical": bytes_identical,
        "usage_diffs": usage_diffs,
        "level_diffs": level_diffs,
        "attr_diffs": attr_diffs,
        "ae_diffs": ae_diffs,
        "world_diff_entry": world_diff_entry,
    }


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
    se07b_script_only = _is_se07b_script_only_pair(ref_static, cand_static)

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
            ev = _evaluate_matched_change_record(
                fid,
                cat,
                tname,
                is_critical,
                r_rec,
                c_rec,
                ref,
                cand,
                se07b_script_only=se07b_script_only,
                mutated_vs_seed=True,
            )
            ok = ev["ok"]
            reason = ev["reason"]
            bytes_identical = ev["bytes_identical"]
            sc = (
                1.0
                if ok
                else (
                    0.5
                    if (ev["type_ok"] and not ev["flags_ok"] and ev["size_ok"] and ev["payload_ok"])
                    else 0.0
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
            "environment_drift": {
                "weather_mismatch": False,
                "ref_weather": None,
                "cand_weather": None,
                "game_hour_delta": None,
                "game_ticks_delta_ms": None,
            },
            "skill_usage_diffs": [],
            "skill_level_diffs": [],
            "attribute_bonus_diffs": [],
            "active_effect_diffs": [],
            "world_record_payload_diffs": [],
            "created_form_diffs": [],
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
            "environment_drift": {
                "weather_mismatch": False,
                "ref_weather": None,
                "cand_weather": None,
                "game_hour_delta": None,
                "game_ticks_delta_ms": None,
            },
            "skill_usage_diffs": [],
            "skill_level_diffs": [],
            "attribute_bonus_diffs": [],
            "active_effect_diffs": [],
            "world_record_payload_diffs": [],
            "created_form_diffs": [],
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
    created_form_diffs = _compare_created_forms(ref, cand)
    _add_discrete(
        "created_forms",
        len(ref_cf),
        len(cand_cf),
        ref_cf == cand_cf and not created_form_diffs,
    )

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

    sky_weather_summary = _compare_sky_weather(ref, cand)
    if sky_weather_summary.get("available") and sky_weather_summary.get("status") == "weather_mismatch":
        _add_discrete(
            "sky_weather",
            sky_weather_summary["ref"],
            sky_weather_summary["cand"],
            False,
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
    ref_lvlc_dyn = 0
    cand_lvlc_dyn = 0
    for rec in ref.change_records:
        if rec.is_dynamic:
            ref_dyn += 1
            if _is_dynamic_lvlc_acre(rec):
                ref_lvlc_dyn += 1
        else:
            ref_static[rec.form_id] = rec
    for rec in cand.change_records:
        if rec.is_dynamic:
            cand_dyn += 1
            if _is_dynamic_lvlc_acre(rec):
                cand_lvlc_dyn += 1
        else:
            cand_static[rec.form_id] = rec

    seed_obj = _load_seed_ess(seed_path)
    seed_static_map = (
        {rec.form_id: rec for rec in seed_obj.change_records if not rec.is_dynamic}
        if seed_obj is not None
        else None
    )
    seed_static_fids = set(seed_static_map) if seed_static_map is not None else None
    se07b_script_only = _is_se07b_script_only_pair(ref_static, cand_static)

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
    skill_usage_diffs: list[dict[str, Any]] = []
    skill_level_diffs: list[dict[str, Any]] = []
    attribute_bonus_diffs: list[dict[str, Any]] = []
    active_effect_diffs: list[dict[str, Any]] = []
    world_record_payload_diffs: list[dict[str, Any]] = []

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

        mutated_vs_seed = (
            True
            if seed_static_map is None
            else (
                _rec_mutated(r_rec, seed_static_map.get(fid))
                or _rec_mutated(c_rec, seed_static_map.get(fid))
            )
        )
        ev = _evaluate_matched_change_record(
            fid,
            cat,
            tname,
            is_critical,
            r_rec,
            c_rec,
            ref,
            cand,
            se07b_script_only=se07b_script_only,
            mutated_vs_seed=mutated_vs_seed,
        )
        skill_usage_diffs.extend(ev["usage_diffs"])
        skill_level_diffs.extend(ev["level_diffs"])
        attribute_bonus_diffs.extend(ev["attr_diffs"])
        active_effect_diffs.extend(ev["ae_diffs"])
        if ev["world_diff_entry"] is not None:
            world_record_payload_diffs.append(ev["world_diff_entry"])

        flags_ok = ev["flags_ok"]
        player_semantic_note = ev["player_note"]
        bytes_identical = ev["bytes_identical"]
        if not flags_ok:
            flag_diffs += 1

        ok = ev["ok"]
        if ok:
            matched_records += 1
            by_category[cat]["matched"] += 1
            rec_scores.append(1.0)
        else:
            if is_critical:
                discrete_failures += 1
            rec_scores.append(
                0.5
                if (ev["type_ok"] and not flags_ok and ev["size_ok"] and ev["payload_ok"])
                else 0.0
            )

        if cat == "Player":
            p_entry: dict[str, Any] = {
                "form_id": _fmt_hex(fid),
                "type": tname,
                "matched": ok,
                "ref_flags": f"0x{r_rec.flags:08X}",
                "cand_flags": f"0x{c_rec.flags:08X}",
                "ref_size": r_rec.data_size,
                "cand_size": c_rec.data_size,
                "bytes_identical": bytes_identical,
            }
            if player_semantic_note:
                p_entry["semantic_note"] = player_semantic_note
            player_checks.append(p_entry)
        if not ok:
            diff_item = {
                "form_id": _fmt_hex(fid),
                "type": tname,
                "category": cat,
                "reason": ev["reason"],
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

    dyn_ok, lvlc_dyn_stochastic_exempt, lvlc_tol, dyn_meta = _eval_lvlc_dynamic_tolerance(
        ref,
        cand,
        ref_dyn,
        cand_dyn,
        ref_lvlc_dyn,
        cand_lvlc_dyn,
        seed_obj,
    )
    if not dyn_ok:
        discrete_failures += 1
    rec_scores.append(1.0 if dyn_ok else 0.0)

    records_mean = (sum(rec_scores) / len(rec_scores)) if rec_scores else 1.0
    save_match_pct = round(100.0 * (0.30 * core_mean + 0.35 * globals_mean + 0.35 * records_mean), 2)

    delta_summary = _compute_delta_summary(seed_obj, ref, cand) if seed_obj is not None else None
    if delta_summary is not None:
        delta_summary["dynamic_ref_delta"]["matched"] = bool(dyn_ok)
        delta_summary["dynamic_ref_delta"]["lvlc_stochastic_exempt"] = bool(lvlc_dyn_stochastic_exempt)
        delta_summary["dynamic_ref_delta"]["lvlc_tolerance"] = lvlc_tol
    compared_static_total = len(all_static_fids) - lvli_rng_excluded
    r_hour = ref.globals.get(0x00000038)
    c_hour = cand.globals.get(0x00000038)
    game_hour_delta = (
        round(float(c_hour - r_hour), 6) if (r_hour is not None and c_hour is not None) else None
    )
    rw = ref.sky_weather
    cw = cand.sky_weather
    environment_drift = {
        "weather_mismatch": bool(
            sky_weather_summary.get("available") and sky_weather_summary.get("status") != "matched"
        ),
        "ref_weather": _fmt_hex(rw["cur_weather"]) if rw is not None else None,
        "cand_weather": _fmt_hex(cw["cur_weather"]) if cw is not None else None,
        "game_hour_delta": game_hour_delta,
        "game_ticks_delta_ms": int(cand.game_ticks - ref.game_ticks),
    }

    return {
        "checkpoint": checkpoint,
        "comparable": True,
        "save_match_pct": save_match_pct,
        "discrete_failures": discrete_failures,
        "ref_size_bytes": ref.size_bytes,
        "cand_size_bytes": cand.size_bytes,
        "core_checks": core_checks,
        "sky_weather": sky_weather_summary,
        "environment_drift": environment_drift,
        "skill_usage_diffs": skill_usage_diffs,
        "skill_level_diffs": skill_level_diffs,
        "attribute_bonus_diffs": attribute_bonus_diffs,
        "active_effect_diffs": active_effect_diffs,
        "world_record_payload_diffs": world_record_payload_diffs,
        "created_form_diffs": created_form_diffs,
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
            "dynamic_ref_count": {
                "ref": ref_dyn,
                "cand": cand_dyn,
                "matched": dyn_ok,
                "ref_lvlc_acre": ref_lvlc_dyn,
                "cand_lvlc_acre": cand_lvlc_dyn,
                "lvlc_stochastic_exempt": lvlc_dyn_stochastic_exempt,
                **dyn_meta,
            },
            "by_category": by_category,
            "player_checks": player_checks,
            "quest_diffs": quest_diffs,
            "sample_diffs": sample_diffs,
        },
        "delta_summary": delta_summary,
        "excluded_metadata": EXCLUDED_ESS_METADATA,
    }
