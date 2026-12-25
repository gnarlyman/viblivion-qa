"""Fast differential console/ObScript micro-fuzz harness for Retail vs 64-bit viblivion."""

from __future__ import annotations

import inspect
import os
import random
import re
import shutil
import subprocess
import time
from collections.abc import Callable, Iterable, Sequence
from pathlib import Path
from typing import Any

from vibqa.compare.ess_diff import compare_ess_files
from vibqa.compare.subsystem_diff import (
    CONSOLE_OUT_RE,
    compare_console_assertions,
    compare_player_stats,
    parse_harness_audio_and_stats,
)
from vibqa.config import AppConfig
from vibqa.crash_dumps import report_crashes
from vibqa.db import Database
from vibqa.runners.common import kill_process_tree
from vibqa.runners.retail_oracle import (
    OBLIVION_STEAM_APPID,
    STANDIN_DLLS,
    build_retail_input_with_saves,
)
from vibqa.runners.viblivion_runner import (
    VALID_HARNESS_MODES,
    _pick_viblivion_build,
    build_tier0_harness_overrides,
    extract_shim_script_from_retail_script,
)
from vibqa.sandbox import (
    create_junction,
    diff_host_snapshots,
    filter_retail_ini_overrides,
    host_watch_roots,
    normalize_ini_overrides,
    safe_remove_sandbox,
    snapshot_host_dirs,
    write_instance_ini,
)
from vibqa.weather_sync import CLEAR_WEATHER_ID

MICRO_FUZZ_CATEGORIES: tuple[str, ...] = (
    "av_math",
    "skill_advancement",
    "magic_effects",
    "inventory_economy",
    "weather_calendar",
)

CONSOLE_OPCODE_LIMIT = 0x157

# Console (`scriptConsole >= 0x157`) and script (`scriptFunctions >= 0x1157`) commands
# excluded from micro-fuzz generation due to crashes, non-determinism, or version shifts.
BROKEN_OPCODES_GE_0X157: frozenset[str] = frozenset(
    {
        "toggledetectionstats",
        "tds",
        "settargetrefraction",
        "str",
        "settargetrefractionfire",
        "strf",
        "togglerefractiondebug",
        "trd",
        "togglecharcontrollershape",
        "tccs",
        "showheadtracktarget",
        "sheadt",
        "setskyparam",
        "ssp",
        "sethdrparam",
        "shp",
        "showpivot",
        "sp",
        "printhdrparam",
        "php",
        "togglehdrdebug",
        "thd",
        "revertworld",
        "rw",
        "outputarchiveprofile",
        "oap",
        "quitgame",
        "qqq",
        "saveinifiles",
        "saveini",
        "setdebugtext",
        "sdt",
        "togglelitebrite",
        "tlb",
        "runmemorypass",
        "rmp",
        "resetmemcontexts",
        "rmc",
        "togglewatersystem",
        "tws",
        "togglewaterradius",
        "twr",
        "showwhodetectsplayer",
        "swdp",
        "togglecombatai",
        "tcai",
        "toggleflycam",
        "tfc",
        "modwatershader",
        "mws",
        "watershallowcolor",
        "shallow",
        "waterdeepcolor",
        "deep",
        "waterreflectioncolor",
        "refl",
        "begintrace",
        "bt",
        "runcelltest",
        "rct",
        "startallquests",
        "saq",
        "completeallqueststages",
        "caqs",
        "flushnonpersistactors",
        "flush",
        "togglefogofwar",
        "tfow",
        "outputlocalmappictures",
        "olmp",
        "setgamma",
        "sg",
        "wastememory",
        "wm",
        "clearadaptedlight",
        "cal",
        "togglecastshadows",
        "tsh",
        "showsubspaces",
        "sss",
        "setstbbcolorconstants",
        "sscc",
        "closefile",
        "settreemipmapbias",
        "stmb",
        "clearfacegenmodeldata",
        "cfg",
        "showviewerstrings",
        "svs",
        "releaseweatheroverride",
        "rwo",
        "purgecellbuffers",
        "pcb",
        "setplayerinseworld",
        "spinse",
        "getplayerinseworld",
        "gpinse",
        "pushactoraway",
        "setactorsai",
        "clearownership",
        "modpcfame",
        "getpcfame",
        "modpcinfamy",
        "getpcinfamy",
        "setpcfame",
        "setpcinfamy",
        "showrenderpasses",
        "srp",
        "reloadcurrentweather",
        "rcw",
        "getalarmed",
        "setopenstate",
    }
)

# Verified opcode table for every command emitted by micro_fuzz (`scriptConsole < 0x157`
# and `scriptFunctions < 0x1157`, plus flow keyword `set` = 0x15).
SAFE_COMMAND_OPCODES: dict[str, int] = {
    "set": 0x0015,
    "coc": 0x011B,
    "centeroncell": 0x011B,
    "tgm": 0x0132,
    "togglegodmode": 0x0132,
    "save": 0x0147,
    "savegame": 0x0147,
    "additem": 0x1002,
    "getav": 0x100E,
    "getactorvalue": 0x100E,
    "setav": 0x100F,
    "setactorvalue": 0x100F,
    "modav": 0x1010,
    "modactorvalue": 0x1010,
    "addspell": 0x101C,
    "removespell": 0x101D,
    "cast": 0x101E,
    "getclothingvalue": 0x1029,
    "getitemcount": 0x102F,
    "getgold": 0x1030,
    "israining": 0x103E,
    "getglobalvalue": 0x104A,
    "issnowing": 0x104B,
    "getlevel": 0x1050,
    "getarmorrating": 0x1051,
    "removeitem": 0x1052,
    "getfatiguepercentage": 0x1080,
    "getwalkspeed": 0x108E,
    "getwindspeed": 0x1093,
    "getcurrentweatherpercent": 0x1094,
    "getiscurrentweather": 0x1095,
    "getequipped": 0x10A6,
    "getdayofweek": 0x10AA,
    "advskill": 0x10C4,
    "advancepcskill": 0x10C4,
    "hasmagiceffect": 0x10C6,
    "isspelltarget": 0x10CF,
    "setweather": 0x1104,
    "sw": 0x1104,
    "iscloudy": 0x110B,
    "forceav": 0x110E,
    "forceactorvalue": 0x110E,
    "modpcskill": 0x110F,
    "modpcattribute": 0x1110,
    "modpca": 0x1110,
    "modpcs": 0x110F,
    "getbaseav": 0x1115,
    "getbaseactorvalue": 0x1115,
    "forceweather": 0x112D,
    "fw": 0x112D,
    "dispel": 0x1142,
    "dispelallspells": 0x1148,
    "resethealth": 0x1150,
    "equipitem": 0x1152,
    "unequipitem": 0x1153,
}

_WEAK_NON_DETERMINISTIC_COMMANDS: frozenset[str] = frozenset(
    {
        "getrandompercent",
        "getcurrenttime",
        "getsecondspassed",
        "getdistance",
        "getfps",
        "getframerate",
    }
)

_WEYE_LOAD_PRELUDE: tuple[tuple[int, str], ...] = (
    (400, "mouse_move -400 400"),
    (403, "mouse_move -400 400"),
    (406, "mouse_move -400 400"),
    (409, "mouse_move -400 400"),
    (412, "mouse_move -400 400"),
    (415, "mouse_move -400 400"),
    (428, "mouse_move 118 -101"),
    (439, "mouse_button 0 down"),
    (443, "mouse_button 0 up"),
    (597, "mouse_move 203 -138"),
    (618, "mouse_button 0 down"),
    (622, "mouse_button 0 up"),
    (770, "key_down 0x13"),
    (774, "key_up 0x13"),
)

_ATTRIBUTES: tuple[str, ...] = (
    "Strength",
    "Intelligence",
    "Willpower",
    "Agility",
    "Speed",
    "Endurance",
    "Personality",
    "Luck",
)

_SKILLS: tuple[str, ...] = (
    "Armorer",
    "Athletics",
    "Blade",
    "Block",
    "Blunt",
    "HandToHand",
    "HeavyArmor",
    "Alchemy",
    "Alteration",
    "Conjuration",
    "Destruction",
    "Illusion",
    "Mysticism",
    "Restoration",
    "Acrobatics",
    "LightArmor",
    "Marksman",
    "Mercantile",
    "Security",
    "Sneak",
    "Speechcraft",
)

_SELF_BUFF_SPELLS: tuple[tuple[str, str], ...] = (
    ("000a97a7", "Protect"),
    ("000a97df", "Light"),
    ("000a97ea", "FireShield"),
    ("000a97f3", "DetectLife"),
    ("000a97d3", "RestoreHealth"),
    ("000a97c6", "NightEye"),
    ("000a97da", "Shield"),
    ("000a9807", "Chameleon"),
    ("000a97a8", "Feather"),
)

_SAFE_WEAPONS: tuple[tuple[str, str], ...] = (
    ("00019171", "IronDagger"),
    ("00079c0d", "FineIronLongsword"),
)

_SAFE_MISC_ITEMS: tuple[tuple[str, str], ...] = (
    ("0000000c", "Lockpick"),
    ("0003365d", "Sweetcake"),
    ("000c7968", "MortarPestle"),
)

_WEATHERS: tuple[tuple[str, str], ...] = (
    ("00038EEE", "Clear"),
    ("00038EF0", "Cloudy"),
    ("00038EEF", "Fog"),
    ("00038EEC", "Overcast"),
    ("00038EF2", "Rain"),
    ("00038EF1", "Thunderstorm"),
    ("00038EED", "Snow"),
)

_PROBE_PREFIX_MAP: dict[str, str] = {
    "getav": "GetActorValue",
    "getactorvalue": "GetActorValue",
    "getbaseav": "GetBaseActorValue",
    "getbaseactorvalue": "GetBaseActorValue",
    "getlevel": "GetLevel",
    "getitemcount": "GetItemCount",
    "getgold": "GetGold",
    "getequipped": "GetEquipped",
    "getclothingvalue": "GetClothingValue",
    "getglobalvalue": "GetGlobalValue",
    "getiscurrentweather": "GetIsCurrentWeather",
    "israining": "GetIsRaining",
    "issnowing": "GetIsSnowing",
    "iscloudy": "GetIsCloudy",
    "getwindspeed": "GetWindSpeed",
    "getcurrentweatherpercent": "GetCurrentWeatherPercent",
    "getdayofweek": "GetDayOfWeek",
    "getwalkspeed": "GetWalkSpeed",
    "getfatiguepercentage": "GetFatiguePercentage",
    "hasmagiceffect": "Has Magic Effect",
    "isspelltarget": "Is Spell Target",
}

_AV_COLON_RE = re.compile(
    r"^(?P<prefix>(?:\d+(?:\.\d+)?\s+con:\s*|\d+(?:\.\d+)?s:\s*|con:\s*)?)"
    r"(?P<fn>Get(?:Base)?ActorValue):\s+(?P<av>[A-Za-z0-9_ ]+?)\s*>>\s*(?P<val>.+)$",
    re.IGNORECASE,
)

_SCRIPT_ERROR_SUBSTRINGS: tuple[str, ...] = (
    "missing parameter",
    "compiled script not saved",
)


def _command_base_name(cmd: str) -> str:
    token = cmd.strip().split(None, 1)[0] if cmd.strip() else ""
    if "." in token:
        token = token.split(".", 1)[1]
    return token.lower()


def is_safe_micro_fuzz_command(cmd: str) -> bool:
    """Return True iff `cmd` uses a known deterministic command with opcode < 0x157."""
    base = _command_base_name(cmd)
    if not base:
        return False
    if base in BROKEN_OPCODES_GE_0X157 or base in _WEAK_NON_DETERMINISTIC_COMMANDS:
        return False
    opcode = SAFE_COMMAND_OPCODES.get(base)
    if opcode is None:
        return False
    if 0x0100 <= opcode < 0x1000:
        return opcode < CONSOLE_OPCODE_LIMIT
    if opcode >= 0x1000:
        return (opcode - 0x1000) < CONSOLE_OPCODE_LIMIT
    return True


def _assert_safe_command(cmd: str) -> str:
    clean = " ".join(cmd.strip().split())
    if not is_safe_micro_fuzz_command(clean):
        raise ValueError(f"Unsafe or unsupported micro-fuzz command (opcode >= 0x157): {cmd!r}")
    return clean


def _typing_delay(cmd: str) -> int:
    return max(28, len(cmd) * 2 + 12)


def _emit_console_block(
    start_frame: int,
    cmds: Sequence[str],
    *,
    auto_closes_on_last: bool = False,
) -> tuple[list[tuple[int, str]], list[tuple[int, str]], int]:
    """Emit a shift-safe `0x29` -> commands (`0x1C`) -> optional `0x29` console block."""
    events: list[tuple[int, str]] = [
        (start_frame, "key_down 0x29"),
        (start_frame + 4, "key_up 0x29"),
    ]
    # Wait 24 frames after `key_down 0x29` to clear Oblivion's 16-frame fade lock.
    cur = start_frame + 24
    cmd_frames: list[tuple[int, str]] = []
    for cmd in cmds:
        safe_cmd = _assert_safe_command(cmd)
        events.append((cur, f"text {safe_cmd}"))
        enter_fr = cur + _typing_delay(safe_cmd)
        events.append((enter_fr, "key_down 0x1C"))
        events.append((enter_fr + 3, "key_up 0x1C"))
        cmd_frames.append((enter_fr, safe_cmd))
        cur = enter_fr + 15
    if auto_closes_on_last:
        return events, cmd_frames, cur - 12
    close_fr = cur
    events.append((close_fr, "key_down 0x29"))
    events.append((close_fr + 4, "key_up 0x29"))
    return events, cmd_frames, close_fr + 4


def _build_category_plan(
    rng: random.Random,
    category: str,
) -> tuple[list[str], list[str], list[str]]:
    """Build deterministic `(mutations, probes, cleanup_mutations)` for `category`."""
    if category == "av_math":
        attrs = rng.sample(_ATTRIBUTES, 2)
        base_vals = [rng.randint(35, 95), rng.randint(40, 100)]
        deltas = [rng.choice((-10, -5, 5, 10, 15)), rng.choice((4, 8, 12))]
        health_val = rng.randint(120, 220)
        magicka_val = rng.randint(140, 260)
        mutations = [
            f"player.SetAV {attrs[0]} {base_vals[0]}",
            f"player.ModAV {attrs[0]} {deltas[0]}",
            f"player.ForceAV {attrs[1]} {base_vals[1]}",
            f"player.ModPCAttribute {attrs[1]} {deltas[1]}",
            f"player.SetAV Health {health_val}",
            f"player.SetAV Magicka {magicka_val}",
        ]
        probes = [
            f"player.GetAV {attrs[0]}",
            f"player.GetBaseAV {attrs[0]}",
            f"player.GetAV {attrs[1]}",
            "player.GetAV Health",
            "player.GetAV Magicka",
            "player.GetWalkSpeed",
            "player.GetFatiguePercentage",
            "player.GetLevel",
        ]
        return mutations, probes, []

    if category == "skill_advancement":
        skills = rng.sample(_SKILLS, 3)
        adv_amt = rng.randint(1, 2)
        mod_pcs = rng.randint(1, 3)
        set_val = rng.randint(20, 55)
        mod_av = rng.choice((-3, 2, 4, 6))
        mutations = [
            f"AdvSkill {skills[0]} {adv_amt}",
            f"ModPCSkill {skills[1]} {mod_pcs}",
            f"player.SetAV {skills[2]} {set_val}",
            f"player.ModAV {skills[2]} {mod_av}",
        ]
        probes = [
            f"player.GetAV {skills[0]}",
            f"player.GetBaseAV {skills[0]}",
            f"player.GetAV {skills[1]}",
            f"player.GetAV {skills[2]}",
            "player.GetLevel",
        ]
        return mutations, probes, []

    if category == "magic_effects":
        spells = rng.sample(_SELF_BUFF_SPELLS, 2)
        primary_fid = spells[0][0]
        secondary_fid = spells[1][0]
        should_dispel = rng.random() < 0.5
        mutations = [
            "player.SetAV Magicka 600",
            f"player.addspell {primary_fid}",
            f"player.cast {primary_fid} player",
            f"player.addspell {secondary_fid}",
            f"player.cast {secondary_fid} player",
        ]
        probes = [
            f"player.IsSpellTarget {primary_fid}",
            f"player.IsSpellTarget {secondary_fid}",
            "player.HasMagicEffect 0003ABF5",
            "player.GetAV Magicka",
            "player.GetLevel",
        ]
        cleanup = ["player.DispelAllSpells", f"player.IsSpellTarget {primary_fid}"] if should_dispel else []
        return mutations, probes, cleanup

    if category == "inventory_economy":
        weapon_fid, _ = rng.choice(_SAFE_WEAPONS)
        misc_fid, _ = rng.choice(_SAFE_MISC_ITEMS)
        gold_add = rng.randint(25, 250)
        gold_remove = rng.randint(5, min(20, gold_add - 1))
        misc_add = rng.randint(2, 6)
        misc_remove = 1
        mercantile_val = rng.randint(25, 75)
        mutations = [
            f"player.additem 0000000f {gold_add}",
            f"player.removeitem 0000000f {gold_remove}",
            f"player.additem {weapon_fid} 1",
            f"player.equipitem {weapon_fid}",
            f"player.additem {misc_fid} {misc_add}",
            f"player.removeitem {misc_fid} {misc_remove}",
            f"player.SetAV Mercantile {mercantile_val}",
        ]
        probes = [
            "player.GetGold",
            "player.GetItemCount 0000000f",
            f"player.GetItemCount {weapon_fid}",
            f"player.GetEquipped {weapon_fid}",
            f"player.GetItemCount {misc_fid}",
            "player.GetAV Mercantile",
            "player.GetLevel",
        ]
        return mutations, probes, []

    if category == "weather_calendar":
        weather_fid, _ = rng.choice(_WEATHERS)
        hour = rng.choice((6, 9, 12, 15, 18, 21))
        day = rng.randint(1, 28)
        month = rng.randint(0, 11)
        timescale = rng.choice((1, 10, 30))
        mutations = [
            f"set timescale to {timescale}",
            f"set gamemonth to {month}",
            f"set gameday to {day}",
            f"set gamehour to {hour}",
            f"fw {weather_fid} 1",
        ]
        probes = [
            f"GetIsCurrentWeather {weather_fid}",
            "IsRaining",
            "IsSnowing",
            "IsCloudy",
            "GetWindSpeed",
            "GetCurrentWeatherPercent",
            "GetDayOfWeek",
            "GetGlobalValue GameHour",
            "GetGlobalValue GameDay",
            "GetGlobalValue GameMonth",
            "GetGlobalValue TimeScale",
        ]
        return mutations, probes, []

    raise ValueError(
        f"Unsupported micro-fuzz category {category!r}; expected one of {MICRO_FUZZ_CATEGORIES}"
    )


def _probe_assertion_prefix(cmd: str) -> str:
    base = _command_base_name(cmd)
    if base in _PROBE_PREFIX_MAP:
        return _PROBE_PREFIX_MAP[base]
    return base


def generate_micro_fuzz_script(
    seed: int,
    category: str,
    *,
    anchor_frame: int = 808,
    cell: str = "TestHall",
    include_save_end: bool = True,
) -> dict[str, Any]:
    """Deterministically generate a compact Retail/viblivion micro-fuzz input script."""
    if category not in MICRO_FUZZ_CATEGORIES:
        raise ValueError(
            f"Unsupported micro-fuzz category {category!r}; expected one of {MICRO_FUZZ_CATEGORIES}"
        )
    anchor = int(anchor_frame)
    if anchor < 780:
        raise ValueError(f"anchor_frame must be >= 780 (after 770..774 perspective), got {anchor_frame!r}")
    clean_cell = str(cell or "").strip()
    if not clean_cell or any(ch in clean_cell for ch in ("\r", "\n", ";")):
        raise ValueError(f"Invalid target cell name: {cell!r}")

    rng = random.Random(int(seed))
    mutations, probes, cleanup_cmds = _build_category_plan(rng, category)

    before_shot = max(776, anchor - 8)
    lines: list[str] = []
    events: list[tuple[int, str]] = list(_WEYE_LOAD_PRELUDE)

    # Block 1: tgm + `coc <cell>` (auto-closes console on Enter).
    b1_events, b1_cmds, b1_end = _emit_console_block(
        anchor,
        ["tgm", f"coc {clean_cell}"],
        auto_closes_on_last=True,
    )
    events.extend(b1_events)

    # Allow 380 frames for Retail cell transition before opening post-coc console.
    b2_start = b1_end + 380
    b2_cmds_in = [f"fw {CLEAR_WEATHER_ID} 1", "set gamehour to 12", *mutations]
    b2_events, b2_cmds, b2_end = _emit_console_block(b2_start, b2_cmds_in)
    events.extend(b2_events)

    # Tick 30 mode==1 frames so cast spells, weather overrides, and equipment settle.
    b3_start = b2_end + 30
    b3_events, b3_cmds, b3_end = _emit_console_block(b3_start, probes)
    events.extend(b3_events)

    last_close_end = b3_end
    all_cmd_frames = [*b1_cmds, *b2_cmds, *b3_cmds]

    if cleanup_cmds:
        b3b_start = last_close_end + 20
        b3b_events, b3b_cmds, b3b_end = _emit_console_block(b3b_start, cleanup_cmds)
        events.extend(b3b_events)
        all_cmd_frames.extend(b3b_cmds)
        last_close_end = b3b_end

    after_shot = last_close_end + 25
    shot_frames = [before_shot, after_shot]

    if include_save_end:
        b4_start = after_shot + 15
        b4_events, b4_cmds, b4_end = _emit_console_block(b4_start, ["save qa_end"])
        events.extend(b4_events)
        all_cmd_frames.extend(b4_cmds)
        exit_frame = b4_end + 45
    else:
        exit_frame = after_shot + 45

    probe_cmd_set = set(probes)
    if cleanup_cmds:
        for cmd in cleanup_cmds:
            if _command_base_name(cmd) in _PROBE_PREFIX_MAP:
                probe_cmd_set.add(cmd)

    expected_probes: list[dict[str, Any]] = [
        {
            "command": cmd,
            "frame": fr,
            "assertion_prefix": _probe_assertion_prefix(cmd),
            "category": category,
        }
        for fr, cmd in all_cmd_frames
        if cmd in probe_cmd_set
    ]

    lines.extend(
        [
            f"# micro_fuzz: category={category} seed={int(seed)} cell={clean_cell}",
            f"# shot: before @{before_shot}",
            f"# shot: after @{after_shot}",
        ]
    )
    lines.extend(f"{fr} {txt}" for fr, txt in events)
    script_text = "\n".join(lines) + "\n"

    return {
        "seed": int(seed),
        "category": category,
        "cell": clean_cell,
        "anchor_frame": anchor,
        "include_save_end": bool(include_save_end),
        "script_text": script_text,
        "shot_frames": shot_frames,
        "exit_frame": exit_frame,
        "expected_probes": expected_probes,
        "commands": [{"frame": fr, "command": cmd} for fr, cmd in all_cmd_frames],
    }


def extract_console_commands(script_text: str) -> list[tuple[int, str]]:
    """Return `(frame, command)` pairs for all `text <cmd>` lines in a script."""
    out: list[tuple[int, str]] = []
    for raw in script_text.splitlines():
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        parts = line.split(None, 2)
        if len(parts) < 3:
            continue
        try:
            fr = int(parts[0])
        except ValueError:
            continue
        if parts[1].lower() == "text":
            out.append((fr, parts[2].strip()))
    return out


def check_script_opcodes_safe(script_text: str) -> list[str]:
    """Return any emitted commands violating opcode < 0x157 safety rules."""
    violations: list[str] = []
    for fr, cmd in extract_console_commands(script_text):
        if not is_safe_micro_fuzz_command(cmd):
            violations.append(f"frame {fr}: {cmd}")
    return violations


def _read_raw_lines(lines_input: Iterable[str] | str | Path | None) -> list[str]:
    if lines_input is None:
        return []
    if isinstance(lines_input, Path):
        if not lines_input.is_file():
            return []
        return lines_input.read_text(encoding="utf-8", errors="replace").splitlines()
    if isinstance(lines_input, str):
        return lines_input.splitlines()
    return [str(ln) for ln in lines_input]


def _normalize_console_probe_lines(lines: list[str]) -> list[str]:
    """Normalize `Get[Base]ActorValue: <Name> >> <val>` so `compare_console_assertions` tracks AVs."""
    out: list[str] = []
    for raw in lines:
        stripped = raw.strip()
        m = _AV_COLON_RE.match(stripped)
        if m:
            prefix = m.group("prefix")
            fn = m.group("fn")
            av = " ".join(m.group("av").split())
            val = m.group("val").strip()
            out.append(f"{prefix}{fn} {av} >> {val}")
        else:
            out.append(raw)
    return out


def _extract_script_errors(lines: list[str]) -> list[str]:
    errors: list[str] = []
    for raw in lines:
        stripped = raw.strip()
        m_con = CONSOLE_OUT_RE.match(stripped)
        msg = m_con.group(2).strip() if m_con else stripped
        low = msg.lower()
        if any(sub in low for sub in _SCRIPT_ERROR_SUBSTRINGS):
            errors.append(msg)
    return errors


def evaluate_micro_fuzz_pair(
    ref_harness_or_lines: Iterable[str] | str | Path | None,
    cand_harness_or_lines: Iterable[str] | str | Path | None,
    *,
    ref_ess: Path | str | None = None,
    cand_ess: Path | str | None = None,
    ref_player_stats: Any = None,
    cand_player_stats: Any = None,
    seed_ess: Path | str | None = None,
    stats_tol: float = 1e-3,
    checkpoint: str = "qa_end",
) -> dict[str, Any]:
    """Diff a reference/candidate micro-fuzz pair across console assertions, player stats, and `.ess`."""
    ref_raw_lines = _read_raw_lines(ref_harness_or_lines)
    cand_raw_lines = _read_raw_lines(cand_harness_or_lines)

    assertion_diff = compare_console_assertions(
        _normalize_console_probe_lines(ref_raw_lines),
        _normalize_console_probe_lines(cand_raw_lines),
    )

    ref_parsed = (
        parse_harness_audio_and_stats(ref_harness_or_lines)
        if isinstance(ref_harness_or_lines, Path)
        else None
    )
    cand_parsed = (
        parse_harness_audio_and_stats(cand_harness_or_lines)
        if isinstance(cand_harness_or_lines, Path)
        else None
    )

    if ref_player_stats is not None:
        ref_ps_input: Any = ref_player_stats
    elif ref_parsed is not None:
        ref_ps_input = ref_parsed["player_stats"]
    else:
        ref_ps_input = ref_harness_or_lines

    if cand_player_stats is not None:
        cand_ps_input: Any = cand_player_stats
    elif cand_parsed is not None:
        cand_ps_input = cand_parsed["player_stats"]
    else:
        cand_ps_input = cand_harness_or_lines

    stats_diff = compare_player_stats(ref_ps_input, cand_ps_input, tol=stats_tol)

    ess_diff: dict[str, Any] | None = None
    if ref_ess is not None or cand_ess is not None:
        if ref_ess is not None and cand_ess is not None:
            ess_diff = compare_ess_files(
                Path(ref_ess),
                Path(cand_ess),
                checkpoint=checkpoint,
                seed_path=Path(seed_ess) if seed_ess is not None else None,
            )
        else:
            ess_diff = {
                "checkpoint": checkpoint,
                "comparable": False,
                "reason": "missing_ess_pair_side",
                "save_match_pct": 0.0,
                "discrete_failures": 1,
            }

    ref_script_errors = _extract_script_errors(ref_raw_lines)
    cand_script_errors = _extract_script_errors(cand_raw_lines)
    script_error_failures = (
        max(len(ref_script_errors), len(cand_script_errors))
        if (ref_script_errors or cand_script_errors)
        else 0
    )

    assertion_failures = len(assertion_diff["diffs"]) if not assertion_diff["match"] else 0
    if not assertion_diff["match"] and assertion_failures == 0:
        assertion_failures = 1

    stats_failures = len(stats_diff["diffs"]) if not stats_diff["match"] else 0
    if not stats_diff["match"] and stats_failures == 0:
        stats_failures = 1

    ess_failures = 0
    if ess_diff is not None:
        ess_failures = int(ess_diff.get("discrete_failures") or 0)
        if not ess_diff.get("comparable") and ess_failures == 0:
            ess_failures = 1

    discrete_failures = assertion_failures + stats_failures + ess_failures + script_error_failures
    ok = (
        discrete_failures == 0
        and bool(assertion_diff["match"])
        and bool(stats_diff["match"])
        and (ess_diff is None or (bool(ess_diff.get("comparable")) and ess_failures == 0))
    )

    stats_tag = "ok" if stats_diff["match"] else "diff"
    parts = [
        f"assertions={assertion_diff['matched_count']}/{assertion_diff['total_count']}",
        f"stats={stats_tag}({stats_diff['matched_samples']}/{stats_diff['total_samples']})",
    ]
    if ess_diff is not None:
        parts.append(
            f"ess={ess_diff.get('save_match_pct')}% (failures={ess_failures})"
        )
    if script_error_failures:
        parts.append(f"script_errors={script_error_failures}")

    summary: dict[str, Any] = {
        "ok": ok,
        "discrete_failures": discrete_failures,
        "assertions": {
            "comparable": bool(assertion_diff["comparable"]),
            "match": bool(assertion_diff["match"]),
            "match_pct": assertion_diff["match_pct"],
            "matched": int(assertion_diff["matched_count"]),
            "total": int(assertion_diff["total_count"]),
            "diff_count": len(assertion_diff["diffs"]),
        },
        "player_stats": {
            "comparable": bool(stats_diff["comparable"]),
            "match": bool(stats_diff["match"]),
            "match_pct": stats_diff["match_pct"],
            "matched_samples": int(stats_diff["matched_samples"]),
            "total_samples": int(stats_diff["total_samples"]),
            "diff_count": len(stats_diff["diffs"]),
        },
        "ess": (
            {
                "comparable": bool(ess_diff.get("comparable")),
                "save_match_pct": ess_diff.get("save_match_pct"),
                "discrete_failures": ess_failures,
                "reason": ess_diff.get("reason"),
            }
            if ess_diff is not None
            else None
        ),
        "script_errors": {
            "ref": ref_script_errors,
            "cand": cand_script_errors,
        },
        "headline": f"{'PASS' if ok else 'FAIL'}: " + ", ".join(parts),
    }

    return {
        "ok": ok,
        "assertion_diff": assertion_diff,
        "stats_diff": stats_diff,
        "ess_diff": ess_diff,
        "discrete_failures": discrete_failures,
        "summary": summary,
    }


def _run_subprocess_bounded(
    cmd: list[str],
    *,
    cwd: Path,
    env: dict[str, str],
    stdout_log: Path,
    timeout_s: int,
    cancel_check: Callable[[], bool] | None = None,
) -> tuple[int | None, bool, bool]:
    t0 = time.monotonic()
    timed_out = False
    cancelled = False
    report_crashes()
    with stdout_log.open("wb") as out_fh:
        proc = subprocess.Popen(
            cmd,
            cwd=str(cwd),
            env=env,
            stdout=out_fh,
            stderr=subprocess.STDOUT,
        )
        while proc.poll() is None:
            if cancel_check and cancel_check():
                cancelled = True
                kill_process_tree(proc)
                break
            if (time.monotonic() - t0) > timeout_s:
                timed_out = True
                kill_process_tree(proc)
                break
            time.sleep(0.2)
        exit_code = proc.returncode
    return exit_code, timed_out, cancelled


def _default_retail_runner(
    case: dict[str, Any],
    *,
    cfg: AppConfig,
    fps: int = 60,
    timeout_s: int = 180,
    width: int = 640,
    height: int = 480,
    ini_overrides: Any = None,
    out_dir: Path | None = None,
    keep_sandbox: bool = False,
    cancel_check: Callable[[], bool] | None = None,
) -> dict[str, Any]:
    del fps  # Retail stand-ins lock to fixed 60 Hz (`OBLIVION_FIXED_CLOCK=1`).
    if not cfg.retail_exe.is_file():
        raise FileNotFoundError(f"Configured retail_exe not found: {cfg.retail_exe}")
    for dll in STANDIN_DLLS:
        if not (cfg.standins_dir / dll).is_file():
            raise FileNotFoundError(f"Required stand-in DLL missing: {cfg.standins_dir / dll}")

    cfg.ensure_runtime_dirs()
    tag = f"mf_retail_{case['category']}_{case['seed']}_{time.time_ns()}_{os.getpid()}"
    sandbox_dir = cfg.sandboxes_dir / tag
    persist_dir = (
        Path(out_dir) / tag if out_dir is not None else (cfg.artifacts_dir / "micro_fuzz" / tag)
    )
    sandbox_saves = sandbox_dir / "Saves"
    sandbox_saves.mkdir(parents=True, exist_ok=True)
    watch_roots = host_watch_roots(cfg.game_dir)
    before_snap = snapshot_host_dirs(watch_roots)

    try:
        shutil.copy2(cfg.retail_exe, sandbox_dir / "Oblivion.exe")
        for dll in STANDIN_DLLS:
            shutil.copy2(cfg.standins_dir / dll, sandbox_dir / dll)
        for name in ("Plugins.txt", "DLCList.txt"):
            shutil.copy2(cfg.sandbox_config_dir / name, sandbox_dir / name)
        shutil.copy2(cfg.sandbox_config_dir / "Saves" / "weye.ess", sandbox_saves / "weye.ess")
        (sandbox_dir / "steam_appid.txt").write_text(f"{OBLIVION_STEAM_APPID}\n", encoding="ascii")

        retail_ov = filter_retail_ini_overrides(normalize_ini_overrides(ini_overrides))
        write_instance_ini(
            cfg.sandbox_config_dir,
            sandbox_dir,
            width=width,
            height=height,
            engine="retail",
            extra_overrides=retail_ov or None,
        )
        create_junction(sandbox_dir / "Data", cfg.game_dir / "Data")

        checkpoints = (
            []
            if case.get("include_save_end")
            else [{"name": "qa_end", "frame": None, "kind": "end", "label": "End of micro-fuzz"}]
        )
        script_txt, eff_exit, _, _ = build_retail_input_with_saves(
            case["script_text"],
            exit_frame=int(case["exit_frame"]),
            shot_frames=list(case["shot_frames"]),
            save_checkpoints=checkpoints,
        )
        input_path = sandbox_dir / "input.txt"
        input_path.write_text(script_txt, encoding="utf-8")

        env = {k: v for k, v in os.environ.items() if not k.upper().startswith("OBLIVION_")}
        env.update(
            {
                "OBLIVION_FRAME_MS": "16",
                "OBLIVION_FIXED_CLOCK": "1",
                "OBLIVION_STANDIN_EXIT_FRAME": str(eff_exit),
                "OBLIVION_INPUT_SCRIPT": str(input_path),
                "OBLIVION_INPUT_LOG": str(sandbox_dir / "input.log"),
                "OBLIVION_STATE_LOG": str(sandbox_dir / "state.log"),
                "OBLIVION_STATE_EVERY": "1",
                "OBLIVION_D3D_LOG_LEVEL": "1",
                "OBLIVION_D3D_FFDUP": "0",
                "OBLIVION_D3D_DRAWHASH": "0",
                "OBLIVION_D3D_FRAMEHASH": str(sandbox_dir / "fh.txt"),
                "OBLIVION_D3D_RENDER": "1",
                "OBLIVION_D3D_DEVTYPE": "hal",
                "OBLIVION_D3D_RENDER_WINDOW": "0",
                "OBLIVION_D3D_RENDER_OCCLUSION_WINDOW": "18",
                "OBLIVION_D3D_RENDER_RT_CREATE": "1",
                "OBLIVION_THREAD_MODE": "sched",
            }
        )
        stdout_log = sandbox_dir / "retail_stdout.log"
        exit_code, timed_out, cancelled = _run_subprocess_bounded(
            [str(sandbox_dir / "Oblivion.exe")],
            cwd=sandbox_dir,
            env=env,
            stdout_log=stdout_log,
            timeout_s=int(timeout_s),
            cancel_check=cancel_check,
        )
        host_changed = diff_host_snapshots(before_snap, snapshot_host_dirs(watch_roots))

        persist_dir.mkdir(parents=True, exist_ok=True)
        for name in ("state.log", "input.log", "fh.txt", "retail_stdout.log"):
            src = sandbox_dir / name
            if src.is_file():
                shutil.copy2(src, persist_dir / name)
        ess_dst: Path | None = None
        ess_src = sandbox_saves / "qa_end.ess"
        if ess_src.is_file():
            ess_dst = persist_dir / "qa_end.ess"
            shutil.copy2(ess_src, ess_dst)

        status = (
            "cancelled"
            if cancelled
            else ("timeout" if timed_out else ("ok" if exit_code == 0 else "failed"))
        )
        return {
            "engine": "retail",
            "status": status,
            "exit_code": exit_code,
            "ess_path": ess_dst,
            "harness_log": None,
            "artifact_dir": persist_dir,
            "host_clean": len(host_changed) == 0,
            "error": None if status == "ok" else f"Retail status={status} exit={exit_code}",
        }
    finally:
        if not keep_sandbox:
            safe_remove_sandbox(sandbox_dir)


def _default_viblivion_runner(
    case: dict[str, Any],
    *,
    cfg: AppConfig,
    db: Database | None = None,
    build_id: int | None = None,
    viblivion_exe: Path | None = None,
    fps: int = 60,
    harness_mode: str = "shim",
    timeout_s: int = 180,
    width: int = 640,
    height: int = 480,
    ini_overrides: Any = None,
    out_dir: Path | None = None,
    keep_sandbox: bool = False,
    cancel_check: Callable[[], bool] | None = None,
) -> dict[str, Any]:
    mode_norm = str(harness_mode or "shim").strip().lower()
    if mode_norm not in VALID_HARNESS_MODES:
        raise ValueError(f"Unsupported harness_mode: {harness_mode!r}")
    is_shim = mode_norm == "shim"
    fps_i = int(fps)
    if is_shim and (fps_i < 1 or fps_i > 1000):
        raise ValueError(f"shim_fps must be 1..1000, got {fps!r}")
    if is_shim and not cfg.shim_dll.is_file():
        raise FileNotFoundError(f"SDL2 proxy shim DLL missing: {cfg.shim_dll}")

    if viblivion_exe is not None:
        exe_src = Path(viblivion_exe)
    elif db is not None:
        build = _pick_viblivion_build(db, build_id)
        exe_src = Path(str(build["exe_path"]))
    else:
        raise ValueError("Either viblivion_exe or db must be provided for default viblivion runner")
    if not exe_src.is_file():
        raise FileNotFoundError(f"viblivion executable missing: {exe_src}")

    cfg.ensure_runtime_dirs()
    tag = f"mf_vib_{case['category']}_{case['seed']}_{fps_i}hz_{time.time_ns()}_{os.getpid()}"
    sandbox_dir = cfg.sandboxes_dir / tag
    persist_dir = (
        Path(out_dir) / tag if out_dir is not None else (cfg.artifacts_dir / "micro_fuzz" / tag)
    )
    sandbox_saves = sandbox_dir / "Saves"
    sandbox_saves.mkdir(parents=True, exist_ok=True)
    watch_roots = host_watch_roots(cfg.game_dir)
    before_snap = snapshot_host_dirs(watch_roots)

    try:
        exe_dst = sandbox_dir / exe_src.name
        shutil.copy2(exe_src, exe_dst)
        for sub_name in ("viblivion", "VkShaders", "Glyphs"):
            src_sub = exe_src.parent / sub_name
            if src_sub.is_dir():
                shutil.copytree(src_sub, sandbox_dir / sub_name, dirs_exist_ok=True)

        if is_shim:
            sdl_dst = sandbox_dir / "viblivion" / "SDL2.dll"
            sdl_real_dst = sandbox_dir / "viblivion" / "SDL2_real.dll"
            if not sdl_dst.is_file():
                raise FileNotFoundError(f"Expected viblivion runtime SDL2.dll missing: {sdl_dst}")
            sdl_dst.replace(sdl_real_dst)
            shutil.copy2(cfg.shim_dll, sdl_dst)

        for name in ("Plugins.txt", "DLCList.txt"):
            shutil.copy2(cfg.sandbox_config_dir / name, sandbox_dir / name)
        shutil.copy2(cfg.sandbox_config_dir / "Saves" / "weye.ess", sandbox_saves / "weye.ess")

        sc_meta = {
            "name": f"micro_fuzz_{case['category']}_{case['seed']}",
            "exit_frame": int(case["exit_frame"]),
            "shot_frames": list(case["shot_frames"]),
            "world_anchor_frame": 750,
        }
        save_cps = [] if case.get("include_save_end") else None
        overrides, _ = build_tier0_harness_overrides(
            sc_meta,
            script_text=case["script_text"],
            save_checkpoints=save_cps,
            parity_fps=0 if is_shim else fps_i,
            harness_mode=mode_norm,
            shim_fps=fps_i,
        )
        if case.get("include_save_end"):
            quit_v = next(
                (float(v) for s, k, v in overrides if s == "General" and k == "fHarnessQuitAfter"),
                30.0,
            )
            stats_t = max(0.5, round(quit_v - 1.0, 3))
            overrides = [
                (
                    s,
                    k,
                    f"{v};{stats_t:g}:LogPlayerStats" if (s, k) == ("General", "sHarnessConsole") else v,
                )
                for s, k, v in overrides
            ]
            if not any((s, k) == ("General", "sHarnessConsole") for s, k, _ in overrides):
                overrides.append(("General", "sHarnessConsole", f"{stats_t:g}:LogPlayerStats"))

        user_ov = normalize_ini_overrides(ini_overrides)
        write_instance_ini(
            cfg.sandbox_config_dir,
            sandbox_dir,
            width=width,
            height=height,
            engine="viblivion",
            extra_overrides=[*overrides, *user_ov],
        )
        create_junction(sandbox_dir / "Data", cfg.game_dir / "Data")

        strip_prefixes = ("VK_RHI_", "VIBQA_", "TES4_GUARD_HEAP", "TES4_ALLOW_MULTI")
        env = {k: v for k, v in os.environ.items() if not k.upper().startswith(strip_prefixes)}
        env["TES4_USER_DIR"] = str(sandbox_dir)
        env["TES4_ALLOW_MULTI"] = "1"
        if is_shim:
            shim_script_path = sandbox_dir / "shim_input.txt"
            shim_txt = extract_shim_script_from_retail_script(
                case["script_text"],
                world_anchor_frame=750,
                shim_fps=fps_i,
            )
            shim_script_path.write_text(shim_txt, encoding="utf-8")
            quit_str = next(
                (v for s, k, v in overrides if s == "General" and k == "fHarnessQuitAfter"),
                "300",
            )
            safety_exit = int((float(quit_str) * fps_i) + 600)
            env["VIBQA_SHIM_ENABLED"] = "1"
            env["VIBQA_SHIM_FPS"] = str(fps_i)
            env["VIBQA_ANCHOR_MODE"] = "world"
            env["VIBQA_FILETIME_FRAME_OFFSET"] = "655"
            env["VIBQA_INPUT_SCRIPT"] = str(shim_script_path)
            env["VIBQA_EXIT_FRAME"] = str(safety_exit)
            env["VIBQA_SHIM_LOG"] = str(sandbox_dir / "shim.log")

        stdout_log = sandbox_dir / "vib_stdout.log"
        exit_code, timed_out, cancelled = _run_subprocess_bounded(
            [str(exe_dst)],
            cwd=sandbox_dir,
            env=env,
            stdout_log=stdout_log,
            timeout_s=int(timeout_s),
            cancel_check=cancel_check,
        )
        host_changed = diff_host_snapshots(before_snap, snapshot_host_dirs(watch_roots))

        persist_dir.mkdir(parents=True, exist_ok=True)
        for name in ("Harness.log", "shim.log", "FPSFrames.csv", "vib_stdout.log"):
            src = sandbox_dir / name
            if src.is_file():
                shutil.copy2(src, persist_dir / name)
        ess_dst: Path | None = None
        ess_src = sandbox_saves / "qa_end.ess"
        if ess_src.is_file():
            ess_dst = persist_dir / "qa_end.ess"
            shutil.copy2(ess_src, ess_dst)

        hlog = persist_dir / "Harness.log"
        status = (
            "cancelled"
            if cancelled
            else ("timeout" if timed_out else ("ok" if exit_code == 0 else "failed"))
        )
        return {
            "engine": "viblivion",
            "status": status,
            "exit_code": exit_code,
            "harness_log": hlog if hlog.is_file() else None,
            "ess_path": ess_dst,
            "artifact_dir": persist_dir,
            "host_clean": len(host_changed) == 0,
            "error": None if status == "ok" else f"viblivion status={status} exit={exit_code}",
        }
    finally:
        if not keep_sandbox:
            safe_remove_sandbox(sandbox_dir)


def _invoke_runner(
    fn: Callable[..., dict[str, Any]],
    case: dict[str, Any],
    kwargs: dict[str, Any],
) -> dict[str, Any]:
    """Invoke a runner callback, forwarding only parameters accepted by its signature."""
    sig = inspect.signature(fn)
    params = sig.parameters
    accepts_var_kw = any(p.kind == inspect.Parameter.VAR_KEYWORD for p in params.values())
    if accepts_var_kw:
        return fn(case, **kwargs)
    filtered = {k: v for k, v in kwargs.items() if k in params and k != "case"}
    pos_params = [
        p
        for p in params.values()
        if p.kind in (inspect.Parameter.POSITIONAL_ONLY, inspect.Parameter.POSITIONAL_OR_KEYWORD)
    ]
    if "case" in params and params["case"].kind == inspect.Parameter.KEYWORD_ONLY:
        return fn(case=case, **filtered)
    if pos_params:
        return fn(case, **filtered)
    return fn(**filtered)


def _extract_runner_outputs(res: dict[str, Any] | None) -> dict[str, Any]:
    if not isinstance(res, dict):
        return {
            "status": "failed",
            "engine": None,
            "harness": None,
            "ess_path": None,
            "player_stats": None,
            "error": "Runner returned invalid non-dict result",
        }
    status = str(res.get("status") or "ok")
    engine = res.get("engine") or res.get("engine_kind")
    art_dir = Path(res["artifact_dir"]) if res.get("artifact_dir") else None

    harness: Any = res.get("harness_lines")
    if harness is None:
        hlog = res.get("harness_log")
        if hlog is not None:
            harness = Path(hlog)
        elif art_dir is not None and (art_dir / "Harness.log").is_file():
            harness = art_dir / "Harness.log"

    ess_path: Path | None = Path(res["ess_path"]) if res.get("ess_path") else None
    if ess_path is None and art_dir is not None:
        for candidate in (art_dir / "qa_end.ess", art_dir / "saves" / "qa_end.ess"):
            if candidate.is_file():
                ess_path = candidate
                break

    error = res.get("error")
    if error is None and isinstance(res.get("summary"), dict):
        diag = res["summary"].get("diagnostic")
        if diag:
            error = str(diag)

    return {
        "status": status,
        "engine": str(engine).lower() if engine else None,
        "harness": harness,
        "ess_path": ess_path,
        "player_stats": res.get("player_stats"),
        "error": str(error) if error else None,
    }


def run_micro_fuzz_batch(
    seeds: Sequence[int] = (1, 2, 3),
    categories: Sequence[str] = MICRO_FUZZ_CATEGORIES,
    fps_list: Sequence[int] = (60, 240),
    *,
    cfg: AppConfig | None = None,
    db: Database | None = None,
    build_id: int | None = None,
    viblivion_exe: Path | None = None,
    ref_build_id: int | None = None,
    ref_viblivion_exe: Path | None = None,
    ref_engine: str = "viblivion",
    ref_fps: int = 60,
    anchor_frame: int = 808,
    cell: str = "TestHall",
    include_save_end: bool = True,
    harness_mode: str = "shim",
    timeout_s: int = 180,
    width: int = 640,
    height: int = 480,
    ini_overrides: Any = None,
    stats_tol: float = 1e-3,
    cache_ref_per_case: bool = True,
    stop_on_failure: bool = False,
    ref_runner: Callable[..., dict[str, Any]] | None = None,
    cand_runner: Callable[..., dict[str, Any]] | None = None,
    evaluator: Callable[..., dict[str, Any]] | None = None,
    out_dir: Path | None = None,
    keep_sandbox: bool = False,
    cancel_check: Callable[[], bool] | None = None,
) -> dict[str, Any]:
    """Run multi-seed, multi-category, multi-FPS differential micro-fuzz checks."""
    seed_seq = [int(s) for s in seeds]
    cat_seq = list(categories)
    fps_seq = [int(f) for f in fps_list]
    if not seed_seq:
        raise ValueError("seeds must not be empty")
    if not cat_seq:
        raise ValueError("categories must not be empty")
    if not fps_seq:
        raise ValueError("fps_list must not be empty")
    for cat in cat_seq:
        if cat not in MICRO_FUZZ_CATEGORIES:
            raise ValueError(
                f"Unsupported micro-fuzz category {cat!r}; expected one of {MICRO_FUZZ_CATEGORIES}"
            )
    for fps in fps_seq:
        if fps < 1 or fps > 1000:
            raise ValueError(f"FPS values must be 1..1000, got {fps!r}")

    ref_eng_norm = str(ref_engine or "viblivion").strip().lower()
    if ref_eng_norm not in ("retail", "viblivion"):
        raise ValueError(f"Unsupported ref_engine: {ref_engine!r}")
    if (ref_runner is None or cand_runner is None) and cfg is None:
        raise ValueError("cfg is required when default runners are used")

    eff_ref_runner = (
        ref_runner
        if ref_runner is not None
        else (_default_retail_runner if ref_eng_norm == "retail" else _default_viblivion_runner)
    )
    eff_cand_runner = cand_runner if cand_runner is not None else _default_viblivion_runner
    eff_evaluator = evaluator if evaluator is not None else evaluate_micro_fuzz_pair

    cases = [
        generate_micro_fuzz_script(
            seed,
            cat,
            anchor_frame=anchor_frame,
            cell=cell,
            include_save_end=include_save_end,
        )
        for seed in seed_seq
        for cat in cat_seq
    ]

    ref_cache: dict[tuple[int, str], tuple[dict[str, Any] | None, str | None]] = {}
    results: list[dict[str, Any]] = []
    by_category: dict[str, dict[str, int]] = {c: {"passed": 0, "failed": 0, "total": 0} for c in cat_seq}
    by_fps: dict[int, dict[str, int]] = {f: {"passed": 0, "failed": 0, "total": 0} for f in fps_seq}
    by_seed: dict[int, dict[str, int]] = {s: {"passed": 0, "failed": 0, "total": 0} for s in seed_seq}

    stopped_early = False
    for case in cases:
        c_seed = int(case["seed"])
        c_cat = str(case["category"])
        for fps in fps_seq:
            ref_key = (c_seed, c_cat)
            if cache_ref_per_case and ref_key in ref_cache:
                ref_raw, ref_exc = ref_cache[ref_key]
            else:
                ref_kw: dict[str, Any] = {
                    "cfg": cfg,
                    "db": db,
                    "build_id": ref_build_id if ref_build_id is not None else build_id,
                    "viblivion_exe": ref_viblivion_exe if ref_viblivion_exe is not None else viblivion_exe,
                    "fps": int(ref_fps) if cache_ref_per_case else int(fps),
                    "harness_mode": harness_mode,
                    "timeout_s": timeout_s,
                    "width": width,
                    "height": height,
                    "ini_overrides": ini_overrides,
                    "out_dir": out_dir,
                    "keep_sandbox": keep_sandbox,
                    "cancel_check": cancel_check,
                }
                try:
                    ref_raw = _invoke_runner(eff_ref_runner, case, ref_kw)
                    ref_exc = None
                except Exception as exc:
                    ref_raw = None
                    ref_exc = f"{type(exc).__name__}: {exc}"
                if cache_ref_per_case:
                    ref_cache[ref_key] = (ref_raw, ref_exc)

            cand_kw: dict[str, Any] = {
                "cfg": cfg,
                "db": db,
                "build_id": build_id,
                "viblivion_exe": viblivion_exe,
                "fps": int(fps),
                "harness_mode": harness_mode,
                "timeout_s": timeout_s,
                "width": width,
                "height": height,
                "ini_overrides": ini_overrides,
                "out_dir": out_dir,
                "keep_sandbox": keep_sandbox,
                "cancel_check": cancel_check,
            }
            try:
                cand_raw = _invoke_runner(eff_cand_runner, case, cand_kw)
                cand_exc = None
            except Exception as exc:
                cand_raw = None
                cand_exc = f"{type(exc).__name__}: {exc}"

            ref_out = _extract_runner_outputs(ref_raw) if ref_exc is None else {
                "status": "error",
                "engine": ref_eng_norm,
                "harness": None,
                "ess_path": None,
                "player_stats": None,
                "error": ref_exc,
            }
            cand_out = _extract_runner_outputs(cand_raw) if cand_exc is None else {
                "status": "error",
                "engine": "viblivion",
                "harness": None,
                "ess_path": None,
                "player_stats": None,
                "error": cand_exc,
            }

            if ref_out["status"] != "ok" or cand_out["status"] != "ok":
                err_parts = []
                if ref_out["status"] != "ok":
                    err_parts.append(f"ref({ref_out['status']}): {ref_out['error'] or 'failed'}")
                if cand_out["status"] != "ok":
                    err_parts.append(f"cand({cand_out['status']}): {cand_out['error'] or 'failed'}")
                entry = {
                    "seed": c_seed,
                    "category": c_cat,
                    "fps": int(fps),
                    "ok": False,
                    "status": "runner_error",
                    "discrete_failures": 1,
                    "ref_status": ref_out["status"],
                    "cand_status": cand_out["status"],
                    "evaluation": None,
                    "error": "; ".join(err_parts),
                }
            else:
                ref_harness = ref_out["harness"]
                cand_harness = cand_out["harness"]
                # Retail 32-bit stand-ins do not emit Harness.log; skip console assertion diff
                # unless reference provided harness output, while still auditing cand errors + .ess.
                if ref_harness is None and ref_out["engine"] == "retail":
                    cand_lines = _read_raw_lines(cand_harness)
                    cand_errs = _extract_script_errors(cand_lines)
                    ev = eff_evaluator(
                        None,
                        None,
                        ref_ess=ref_out["ess_path"],
                        cand_ess=cand_out["ess_path"],
                        ref_player_stats=ref_out["player_stats"],
                        cand_player_stats=cand_out["player_stats"],
                        stats_tol=stats_tol,
                    )
                    if cand_errs:
                        ev["discrete_failures"] = int(ev["discrete_failures"]) + len(cand_errs)
                        ev["ok"] = False
                        ev["summary"]["ok"] = False
                        ev["summary"]["discrete_failures"] = ev["discrete_failures"]
                        ev["summary"]["script_errors"]["cand"] = cand_errs
                else:
                    ev = eff_evaluator(
                        ref_harness,
                        cand_harness,
                        ref_ess=ref_out["ess_path"],
                        cand_ess=cand_out["ess_path"],
                        ref_player_stats=ref_out["player_stats"],
                        cand_player_stats=cand_out["player_stats"],
                        stats_tol=stats_tol,
                    )
                entry = {
                    "seed": c_seed,
                    "category": c_cat,
                    "fps": int(fps),
                    "ok": bool(ev["ok"]),
                    "status": "ok" if ev["ok"] else "diff",
                    "discrete_failures": int(ev["discrete_failures"]),
                    "ref_status": ref_out["status"],
                    "cand_status": cand_out["status"],
                    "evaluation": ev,
                    "error": None,
                }

            results.append(entry)
            key_ok = "passed" if entry["ok"] else "failed"
            by_category[c_cat][key_ok] += 1
            by_category[c_cat]["total"] += 1
            by_fps[int(fps)][key_ok] += 1
            by_fps[int(fps)]["total"] += 1
            by_seed[c_seed][key_ok] += 1
            by_seed[c_seed]["total"] += 1

            if stop_on_failure and not entry["ok"]:
                stopped_early = True
                break
        if stopped_early:
            break

    total_count = len(results)
    passed_count = sum(1 for r in results if r["ok"])
    failed_count = total_count - passed_count
    failures = [r for r in results if not r["ok"]]

    return {
        "ok": failed_count == 0 and total_count > 0,
        "seeds": seed_seq,
        "categories": cat_seq,
        "fps_list": fps_seq,
        "ref_engine": ref_eng_norm,
        "harness_mode": harness_mode,
        "total_count": total_count,
        "passed_count": passed_count,
        "failed_count": failed_count,
        "stopped_early": stopped_early,
        "by_category": by_category,
        "by_fps": by_fps,
        "by_seed": by_seed,
        "failures": failures,
        "results": results,
    }
