"""Read-only QA coverage matrix auditor across scenarios, menus, commands, weather/time, and macros."""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

SCAN_EXTENSIONS: frozenset[str] = frozenset({".h", ".hpp", ".c", ".cpp", ".inl"})

_PTR64_RE = re.compile(r"\bTES4_PTR64\b")
_FPS_UNLOCK_RE = re.compile(r"\bTES4_FPS_UNLOCK\b")
_SET_GAMEHOUR_RE = re.compile(r"\bset\s+gamehour\s+to\s+([0-9]+(?:\.[0-9]+)?)", re.IGNORECASE)
_SET_TIMESCALE_RE = re.compile(r"\bset\s+timescale\s+to\s+([0-9]+(?:\.[0-9]+)?)", re.IGNORECASE)
_WEATHER_CMD_RE = re.compile(
    r"^(?:fw|forceweather|sw|setweather)\s+([0-9a-fA-F]{4,8})\b",
    re.IGNORECASE,
)

# Canonical Oblivion Menu class catalog (fallback if Interface.h/MenuManager.cpp are absent)
DEFAULT_MENU_CLASSES: tuple[str, ...] = (
    "AlchemyMenu",
    "AudioMenu",
    "BirthSignMenu",
    "BookMenu",
    "BreathMenu",
    "ClassMenu",
    "ConsoleMenu",
    "ContainerMenu",
    "ControlsMenu",
    "CreditsMenu",
    "DialogMenu",
    "DownloadsMenu",
    "EffectSettingMenu",
    "EnchantmentMenu",
    "GameplayMenu",
    "GenericMenu",
    "HUDInfoMenu",
    "HUDMainMenu",
    "HUDReticle",
    "HUDSubtitleMenu",
    "InventoryMenu",
    "LevelUpMenu",
    "LoadingMenu",
    "LoadgameMenu",
    "LockPickMenu",
    "MagicMenu",
    "MagicPopupMenu",
    "MainMenu",
    "MapMenu",
    "MessageMenu",
    "NegotiateMenu",
    "OptionsMenu",
    "PadKeyboardMenu",
    "PauseMenu",
    "PersuasionMenu",
    "QuantityMenu",
    "QuickKeysMenu",
    "RaceSexMenu",
    "RechargeMenu",
    "RepairMenu",
    "SaveMenu",
    "SigilStoneMenu",
    "SkillsMenu",
    "SleepWaitMenu",
    "SpellMakingMenu",
    "SpellPurchaseMenu",
    "StatsMenu",
    "TextEditMenu",
    "TrainingMenu",
    "VideoDisplayMenu",
    "VideoMenu",
)

# Enum -> canonical Menu class overrides where enumMenus / filenames differ from class name.
_MENU_CLASS_ALIASES: dict[str, str] = {
    "effectsettingmenu": "EffectSettingMenu",
    "effectssettingsmenu": "EffectSettingMenu",
    "enchantmentsettingmenu": "EffectSettingMenu",
    "loadmenu": "LoadgameMenu",
    "loadgamemenu": "LoadgameMenu",
    "hudreticle": "HUDReticle",
    "consolemenu": "ConsoleMenu",
    "racesexmenu": "RaceSexMenu",
    "sleepwaitmenu": "SleepWaitMenu",
    "spellmakingmenu": "SpellMakingMenu",
    "spellpurchasemenu": "SpellPurchaseMenu",
    "quickkeysmenu": "QuickKeysMenu",
    "sigilstonemenu": "SigilStoneMenu",
    "videodisplaymenu": "VideoDisplayMenu",
    "padkeyboardmenu": "PadKeyboardMenu",
    "texteditmenu": "TextEditMenu",
}

MENU_CONSOLE_COMMANDS: tuple[str, ...] = (
    "ShowClassMenu",
    "ShowBirthSignMenu",
    "ShowRaceMenu",
    "ShowSpellMaking",
    "ShowEnchantment",
    "ShowMap",
    "ShowQuestLog",
    "ShowFullQuestLog",
    "MessageBox",
    "WhichServiceMenu",
    "ShowDialogSubtitles",
    "ToggleDebugText",
    "ToggleMenus",
)

# Weather FormID -> human-readable Oblivion weather label
CANONICAL_WEATHERS: tuple[tuple[str, str], ...] = (
    ("00038EEE", "Clear"),
    ("00038EF0", "Cloudy"),
    ("00038EEF", "Fog"),
    ("00038EEC", "Overcast"),
    ("00038EF2", "Rain"),
    ("00038EF1", "Thunderstorm"),
    ("00038EED", "Snow"),
    ("00008BBC", "ThunderstormKvatch"),
    ("000836D5", "OblivionStormTamriel"),
    ("00032E15", "OblivionPlaneStorm"),
)

WEATHER_CONTROL_COMMANDS: tuple[str, ...] = (
    "SetWeather",
    "ForceWeather",
    "ReleaseWeatherOverride",
    "ReloadCurrentClimate",
    "ReloadCurrentWeather",
)

CANONICAL_TIME_STATES: tuple[tuple[str, float, float], ...] = (
    ("Dawn (05:00-07:59)", 5.0, 8.0),
    ("Morning (08:00-11:59)", 8.0, 12.0),
    ("Noon / Midday (12:00-13:59)", 12.0, 14.0),
    ("Afternoon (14:00-17:59)", 14.0, 18.0),
    ("Dusk / Evening (18:00-20:59)", 18.0, 21.0),
    ("Night (21:00-04:59)", 21.0, 29.0),
)


def _normalize_menu_name(raw: str) -> str:
    low = raw.strip().lower()
    if low in _MENU_CLASS_ALIASES:
        return _MENU_CLASS_ALIASES[low]
    return raw.strip()


def _extract_menus_from_src(viblivion_src_dir: Path) -> list[str]:
    found: dict[str, str] = {}
    iface_h = viblivion_src_dir / "Oblivion" / "Interface" / "Interface.h"
    if iface_h.is_file():
        txt = iface_h.read_text(encoding="utf-8", errors="replace")
        m_enum = re.search(r"enum\s+enumMenus\s*\{(.*?)\};", txt, re.S)
        if m_enum:
            for m in re.finditer(r"\be([A-Za-z0-9_]+)\s*=\s*(\d+)", m_enum.group(1)):
                raw_name = m.group(1)
                if raw_name in ("NoMenu", "MainFour", "OtherRoot"):
                    continue
                canon = _normalize_menu_name(raw_name)
                found.setdefault(canon.lower(), canon)

    mgr_cpp = viblivion_src_dir / "Oblivion" / "Interface" / "MenuManager.cpp"
    if mgr_cpp.is_file():
        txt = mgr_cpp.read_text(encoding="utf-8", errors="replace")
        for m in re.finditer(r"\breturn\s+new\s+([A-Za-z0-9_]+)\s*;", txt):
            canon = _normalize_menu_name(m.group(1))
            found.setdefault(canon.lower(), canon)

    iface_dir = viblivion_src_dir / "Oblivion" / "Interface"
    if iface_dir.is_dir():
        for h_file in iface_dir.rglob("*.h"):
            txt = h_file.read_text(encoding="utf-8", errors="replace")
            for m in re.finditer(r"\bclass\s+([A-Za-z0-9_]*Menu)\s*:\s*public\s+Menu\b", txt):
                canon = _normalize_menu_name(m.group(1))
                found.setdefault(canon.lower(), canon)

    if not found:
        return list(DEFAULT_MENU_CLASSES)
    return sorted(found.values(), key=str.lower)


def _extract_command_tables(viblivion_src_dir: Path) -> dict[str, Any]:
    """Extract vanilla scriptConsole, scriptFunctions, and OBSE command tables from viblivion src."""
    tsf_path = viblivion_src_dir / "TESShared" / "TESScriptFunctions.cpp"
    console_cmds: list[dict[str, str]] = []
    script_cmds: list[dict[str, str]] = []

    if tsf_path.is_file():
        cpp = tsf_path.read_text(encoding="utf-8", errors="replace")
        m_con = re.search(r"SCRIPT_FUNCTION\s+scriptConsole\[[^\]]*\]\s*=\s*\{(.*?)\n\};", cpp, re.S)
        m_fn = re.search(r"SCRIPT_FUNCTION\s+scriptFunctions\[[^\]]*\]\s*=\s*\{(.*?)\n\};", cpp, re.S)

        def _parse_rows(block: str) -> list[dict[str, str]]:
            out: list[dict[str, str]] = []
            for m in re.finditer(r'\{\s*"([^"]*)"\s*,\s*"([^"]*)"\s*,', block):
                long_n = m.group(1).strip()
                short_n = m.group(2).strip()
                if not long_n or long_n.lower().startswith("unusedfunction"):
                    continue
                out.append({"name": long_n, "short_name": short_n})
            return out

        if m_con:
            console_cmds = _parse_rows(m_con.group(1))
        if m_fn:
            script_cmds = _parse_rows(m_fn.group(1))

    obse_cmds: list[str] = []
    cmd_tbl_path = viblivion_src_dir / "OBSE" / "CommandTable.cpp"
    if cmd_tbl_path.is_file():
        ct_txt = cmd_tbl_path.read_text(encoding="utf-8", errors="replace")
        seen_obse: set[str] = set()
        for m in re.finditer(
            r"(?:\bADD_CMD(?:_RET)?\s*\(\s*|&kCommandInfo_)([A-Za-z0-9_]+)",
            ct_txt,
        ):
            cname = m.group(1).strip()
            if cname and cname.lower() not in seen_obse:
                seen_obse.add(cname.lower())
                obse_cmds.append(cname)

    return {
        "console": console_cmds,
        "obscript": script_cmds,
        "obse": sorted(obse_cmds, key=str.lower),
    }


def _load_scenarios(scenarios_dir: Path) -> list[dict[str, Any]]:
    index_path = scenarios_dir / "index.json"
    scripts_dir = scenarios_dir / "scripts"
    entries_by_name: dict[str, dict[str, Any]] = {}

    if index_path.is_file():
        raw = json.loads(index_path.read_text(encoding="utf-8"))
        for entry in raw.get("scenarios", []):
            if isinstance(entry, dict) and entry.get("name"):
                entries_by_name[str(entry["name"])] = dict(entry)

    if scripts_dir.is_dir():
        for sp in sorted(scripts_dir.glob("*.txt")):
            name = sp.stem
            rec = entries_by_name.setdefault(name, {"name": name, "subsystem": "", "intent": ""})
            rec["script_path"] = sp
            rec["script_text"] = sp.read_text(encoding="utf-8", errors="replace")

    for rec in entries_by_name.values():
        rec.setdefault("script_text", "")
        rec.setdefault("intent", "")
        rec.setdefault("subsystem", "")

    return [entries_by_name[k] for k in sorted(entries_by_name)]


def _extract_script_events(script_text: str) -> tuple[list[tuple[int, str, str]], list[str]]:
    events: list[tuple[int, str, str]] = []
    comments: list[str] = []
    for raw_line in script_text.splitlines():
        line = raw_line.strip()
        if not line:
            continue
        if line.startswith("#"):
            comments.append(line)
            continue
        parts = line.split(None, 2)
        if len(parts) < 2:
            continue
        try:
            fr = int(parts[0])
        except ValueError:
            continue
        op = parts[1].lower()
        arg = parts[2].strip() if len(parts) >= 3 else ""
        events.append((fr, op, arg))
    return events, comments


def _extract_console_command_token(cmd_line: str) -> str | None:
    s = cmd_line.strip()
    if not s:
        return None
    # Handle semicolon-separated commands if present
    first = s.split(";", 1)[0].strip()
    if not first:
        return None
    tok = first.split()[0].lower()
    if "." in tok:
        tok = tok.split(".", 1)[1]
    elif "->" in tok:
        tok = tok.split("->", 1)[1]
    return tok or None


def _audit_menus(
    scenarios: list[dict[str, Any]],
    menu_classes: list[str],
    used_cmd_tokens: dict[str, set[str]],
) -> dict[str, Any]:
    menu_hits: dict[str, dict[str, set[str]]] = {
        m: {"scenarios": set(), "reasons": set()} for m in menu_classes
    }
    canon_lookup = {m.lower(): m for m in menu_classes}
    for alias, target in _MENU_CLASS_ALIASES.items():
        if target.lower() in canon_lookup:
            canon_lookup[alias] = canon_lookup[target.lower()]

    def _hit(menu_name: str, sc_name: str, reason: str) -> None:
        canon = canon_lookup.get(menu_name.lower())
        if canon is None:
            return
        menu_hits[canon]["scenarios"].add(sc_name)
        menu_hits[canon]["reasons"].add(reason)

    cmd_menu_map: tuple[tuple[str, str], ...] = (
        ("showclassmenu", "ClassMenu"),
        ("showbirthsignmenu", "BirthSignMenu"),
        ("showracemenu", "RaceSexMenu"),
        ("showspellmaking", "SpellMakingMenu"),
        ("showenchantment", "EnchantmentMenu"),
        ("showmap", "MapMenu"),
        ("messagebox", "MessageMenu"),
        ("showquestlog", "MapMenu"),
        ("showfullquestlog", "MapMenu"),
        ("showdialogsubtitles", "HUDSubtitleMenu"),
    )

    intent_triggers: tuple[tuple[str, str], ...] = (
        ("options_menu", "OptionsMenu"),
        ("options_gameplay", "GameplayMenu"),
        ("options_video", "VideoMenu"),
        ("options_audio", "AudioMenu"),
        ("options_controls", "ControlsMenu"),
        ("pause_menu", "PauseMenu"),
        ("dialogue", "DialogMenu"),
        ("barter", "NegotiateMenu"),
        ("persuasion", "PersuasionMenu"),
        ("alchemy", "AlchemyMenu"),
        ("repair", "RepairMenu"),
        ("lockpick", "LockPickMenu"),
        ("enchant", "EnchantmentMenu"),
        ("spellmaking", "SpellMakingMenu"),
        ("spell purchase", "SpellPurchaseMenu"),
        ("training", "TrainingMenu"),
        ("recharge", "RechargeMenu"),
        ("sigilstone", "SigilStoneMenu"),
        ("quantity", "QuantityMenu"),
        ("quickkeys", "QuickKeysMenu"),
        ("underwater", "BreathMenu"),
        ("breath", "BreathMenu"),
        ("drowning", "BreathMenu"),
    )

    for sc in scenarios:
        sc_name = str(sc["name"])
        intent = str(sc.get("intent") or "")
        txt = str(sc.get("script_text") or "")
        combined = f"{intent}\n{txt}"
        combined_low = combined.lower()
        events, _ = _extract_script_events(txt)

        # Direct explicit menu class / alias mentions
        for tok, canon_name in canon_lookup.items():
            if re.search(rf"\b{re.escape(tok)}\b", combined_low):
                _hit(canon_name, sc_name, "explicit_mention")

        # Console command openings
        for cmd_tok, sc_set in used_cmd_tokens.items():
            if sc_name not in sc_set:
                continue
            for prefix, mname in cmd_menu_map:
                if cmd_tok == prefix:
                    _hit(mname, sc_name, f"cmd:{cmd_tok}")

        # Keycodes & boot signals
        has_continue = "118 -101" in combined_low
        if has_continue:
            _hit("MainMenu", sc_name, "boot_continue")
            _hit("HUDMainMenu", sc_name, "in_world_hud")
            _hit("HUDInfoMenu", sc_name, "in_world_hud")
            _hit("HUDReticle", sc_name, "in_world_hud")
            _hit("LoadingMenu", sc_name, "save_load_screen")

        for _fr, op, arg in events:
            low_arg = arg.lower()
            if op == "key_down":
                if low_arg == "0x29":
                    _hit("ConsoleMenu", sc_name, "key:0x29")
                elif low_arg == "0x01":
                    _hit("PauseMenu", sc_name, "key:0x01")
                elif low_arg in ("0x0f", "0x3c"):
                    _hit("InventoryMenu", sc_name, f"key:{low_arg}")
                elif low_arg == "0x3b":
                    _hit("StatsMenu", sc_name, "key:0x3b")
                elif low_arg == "0x3d":
                    _hit("MagicMenu", sc_name, "key:0x3d")
                elif low_arg == "0x3e":
                    _hit("MapMenu", sc_name, "key:0x3e")
                elif low_arg == "0x14":
                    _hit("SleepWaitMenu", sc_name, "key:0x14")
            elif op == "text" and re.match(r"^(?:coc|coe|cow)\b", low_arg):
                _hit("LoadingMenu", sc_name, "teleport_load")

        for kw, mname in intent_triggers:
            if kw in combined_low:
                _hit(mname, sc_name, f"signal:{kw}")

    covered = [
        {
            "name": m,
            "scenarios": sorted(info["scenarios"]),
            "reasons": sorted(info["reasons"]),
        }
        for m, info in sorted(menu_hits.items(), key=lambda kv: kv[0].lower())
        if info["scenarios"]
    ]
    uncovered = [
        {"name": m}
        for m, info in sorted(menu_hits.items(), key=lambda kv: kv[0].lower())
        if not info["scenarios"]
    ]

    # Menu-related console commands check
    menu_cmd_cov: list[dict[str, Any]] = []
    menu_cmd_uncov: list[str] = []
    for mc in MENU_CONSOLE_COMMANDS:
        sc_set = used_cmd_tokens.get(mc.lower(), set())
        if mc == "ToggleDebugText":
            sc_set = sc_set | used_cmd_tokens.get("tdt", set())
        elif mc == "ToggleMenus":
            sc_set = sc_set | used_cmd_tokens.get("tm", set())
        if sc_set:
            menu_cmd_cov.append({"name": mc, "scenarios": sorted(sc_set)})
        else:
            menu_cmd_uncov.append(mc)

    total = len(menu_classes)
    return {
        "total": total,
        "covered_count": len(covered),
        "uncovered_count": len(uncovered),
        "coverage_pct": round(100.0 * len(covered) / total, 1) if total else 100.0,
        "covered": covered,
        "uncovered": uncovered,
        "menu_commands": {
            "total": len(MENU_CONSOLE_COMMANDS),
            "covered_count": len(menu_cmd_cov),
            "uncovered_count": len(menu_cmd_uncov),
            "covered": menu_cmd_cov,
            "uncovered": menu_cmd_uncov,
        },
    }


def _audit_commands(
    cmd_tables: dict[str, Any],
    used_cmd_tokens: dict[str, set[str]],
) -> dict[str, Any]:
    def _eval_group(rows: list[dict[str, str]]) -> dict[str, Any]:
        covered: list[dict[str, Any]] = []
        uncovered: list[dict[str, str]] = []
        seen: set[str] = set()
        for row in rows:
            name = row["name"]
            short_n = row.get("short_name", "")
            low = name.lower()
            if low in seen:
                continue
            seen.add(low)
            sc_set = set(used_cmd_tokens.get(low, set()))
            if short_n:
                sc_set |= used_cmd_tokens.get(short_n.lower(), set())
            if sc_set:
                covered.append(
                    {"name": name, "short_name": short_n, "scenarios": sorted(sc_set)}
                )
            else:
                uncovered.append({"name": name, "short_name": short_n})
        covered.sort(key=lambda item: item["name"].lower())
        uncovered.sort(key=lambda item: item["name"].lower())
        total = len(covered) + len(uncovered)
        return {
            "total": total,
            "covered_count": len(covered),
            "uncovered_count": len(uncovered),
            "coverage_pct": round(100.0 * len(covered) / total, 1) if total else 100.0,
            "covered": covered,
            "uncovered": uncovered,
        }

    console_res = _eval_group(cmd_tables["console"])
    obscript_res = _eval_group(cmd_tables["obscript"])
    combined_rows = [*cmd_tables["console"], *cmd_tables["obscript"]]
    combined_res = _eval_group(combined_rows)

    obse_names: list[str] = cmd_tables.get("obse", [])
    obse_cov = [
        {"name": n, "scenarios": sorted(used_cmd_tokens[n.lower()])}
        for n in obse_names
        if n.lower() in used_cmd_tokens
    ]
    obse_uncov = [n for n in obse_names if n.lower() not in used_cmd_tokens]

    return {
        "console": console_res,
        "obscript": obscript_res,
        "combined": combined_res,
        "obse": {
            "total": len(obse_names),
            "covered_count": len(obse_cov),
            "uncovered_count": len(obse_uncov),
            "coverage_pct": round(100.0 * len(obse_cov) / len(obse_names), 1)
            if obse_names
            else 0.0,
            "covered": obse_cov,
            "uncovered": obse_uncov,
        },
        "script_tokens_seen": sorted(used_cmd_tokens.keys()),
    }


def _bucket_for_gamehour(hour: float) -> str:
    h = float(hour) % 24.0
    if 5.0 <= h < 8.0:
        return "Dawn (05:00-07:59)"
    if 8.0 <= h < 12.0:
        return "Morning (08:00-11:59)"
    if 12.0 <= h < 14.0:
        return "Noon / Midday (12:00-13:59)"
    if 14.0 <= h < 18.0:
        return "Afternoon (14:00-17:59)"
    if 18.0 <= h < 21.0:
        return "Dusk / Evening (18:00-20:59)"
    return "Night (21:00-04:59)"


def _audit_weather_and_time(
    scenarios: list[dict[str, Any]],
    used_cmd_tokens: dict[str, set[str]],
) -> dict[str, Any]:
    weather_map: dict[str, dict[str, Any]] = {
        fid.upper(): {"form_id": fid.upper(), "label": label, "scenarios": set()}
        for fid, label in CANONICAL_WEATHERS
    }
    time_map: dict[str, dict[str, Any]] = {
        label: {"state": label, "scenarios": set(), "values": set()}
        for label, _, _ in CANONICAL_TIME_STATES
    }
    time_map["Time Progression (Wait / TimeScale)"] = {
        "state": "Time Progression (Wait / TimeScale)",
        "scenarios": set(),
        "values": set(),
    }

    raw_weather_ids: set[str] = set()
    raw_hours: set[float] = set()

    for sc in scenarios:
        sc_name = str(sc["name"])
        txt = str(sc.get("script_text") or "")
        intent = str(sc.get("intent") or "")
        events, _ = _extract_script_events(txt)

        if "oblivion_plane" in sc_name or "oblivion realm" in intent.lower():
            weather_map["00032E15"]["scenarios"].add(sc_name)

        for _fr, op, arg in events:
            if op == "text":
                m_w = _WEATHER_CMD_RE.match(arg.strip())
                if m_w:
                    fid = m_w.group(1).upper().zfill(8)
                    raw_weather_ids.add(fid)
                    if fid not in weather_map:
                        weather_map[fid] = {"form_id": fid, "label": f"Weather_{fid}", "scenarios": set()}
                    weather_map[fid]["scenarios"].add(sc_name)

                m_h = _SET_GAMEHOUR_RE.search(arg)
                if m_h:
                    hr = float(m_h.group(1))
                    raw_hours.add(hr)
                    bucket = _bucket_for_gamehour(hr)
                    time_map[bucket]["scenarios"].add(sc_name)
                    time_map[bucket]["values"].add(hr)

                m_ts = _SET_TIMESCALE_RE.search(arg)
                if m_ts:
                    ts = float(m_ts.group(1))
                    time_map["Time Progression (Wait / TimeScale)"]["scenarios"].add(sc_name)
                    time_map["Time Progression (Wait / TimeScale)"]["values"].add(ts)
            elif op == "key_down" and arg.lower() == "0x14":
                time_map["Time Progression (Wait / TimeScale)"]["scenarios"].add(sc_name)
                time_map["Time Progression (Wait / TimeScale)"]["values"].add("SleepWaitMenu")

    w_cov = [
        {"form_id": v["form_id"], "label": v["label"], "scenarios": sorted(v["scenarios"])}
        for v in weather_map.values()
        if v["scenarios"]
    ]
    w_uncov = [
        {"form_id": v["form_id"], "label": v["label"]}
        for v in weather_map.values()
        if not v["scenarios"]
    ]

    w_ctrl_cov = []
    w_ctrl_uncov = []
    for ctrl in WEATHER_CONTROL_COMMANDS:
        sc_set = set(used_cmd_tokens.get(ctrl.lower(), set()))
        if ctrl == "SetWeather":
            sc_set |= used_cmd_tokens.get("sw", set())
        elif ctrl == "ForceWeather":
            sc_set |= used_cmd_tokens.get("fw", set())
        elif ctrl == "ReloadCurrentClimate":
            sc_set |= used_cmd_tokens.get("rcc", set())
        elif ctrl == "ReloadCurrentWeather":
            sc_set |= used_cmd_tokens.get("rcw", set())
        if sc_set:
            w_ctrl_cov.append({"name": ctrl, "scenarios": sorted(sc_set)})
        else:
            w_ctrl_uncov.append(ctrl)

    t_cov = [
        {
            "state": k,
            "scenarios": sorted(v["scenarios"]),
            "values": sorted(str(x) for x in v["values"]),
        }
        for k, v in time_map.items()
        if v["scenarios"]
    ]
    t_uncov = [{"state": k} for k, v in time_map.items() if not v["scenarios"]]

    w_total = len(w_cov) + len(w_uncov)
    t_total = len(t_cov) + len(t_uncov)
    return {
        "weather": {
            "total": w_total,
            "covered_count": len(w_cov),
            "uncovered_count": len(w_uncov),
            "coverage_pct": round(100.0 * len(w_cov) / w_total, 1) if w_total else 100.0,
            "covered": w_cov,
            "uncovered": w_uncov,
            "controls_covered": w_ctrl_cov,
            "controls_uncovered": w_ctrl_uncov,
            "raw_weather_ids_seen": sorted(raw_weather_ids),
        },
        "time_states": {
            "total": t_total,
            "covered_count": len(t_cov),
            "uncovered_count": len(t_uncov),
            "coverage_pct": round(100.0 * len(t_cov) / t_total, 1) if t_total else 100.0,
            "covered": t_cov,
            "uncovered": t_uncov,
            "raw_gamehours_seen": sorted(raw_hours),
        },
    }


def _classify_source_file_coverage(
    rel_path: str,
    *,
    covered_menus_low: set[str],
    menu_scenarios: dict[str, list[str]],
    scenarios: list[dict[str, Any]],
    obse_covered_count: int,
) -> tuple[bool, str, list[str]]:
    """Classify whether a viblivion C++ source file is covered by QA scenarios."""
    low = rel_path.lower()
    stem = Path(rel_path).stem.lower()
    all_sc = [str(s["name"]) for s in scenarios]
    subsystems_present = {str(s.get("subsystem") or "") for s in scenarios}

    # 1. Explicit menu implementations
    if low.startswith("oblivion/interface/menus/"):
        canon_menu = _normalize_menu_name(stem).lower()
        if canon_menu in covered_menus_low:
            return True, f"menu:{_normalize_menu_name(stem)}", menu_scenarios.get(canon_menu, [])
        return False, "uncovered:menu_not_exercised", []

    if stem in ("lockpickmenu", "pausemenu", "quantitymenu", "texteditmenu", "padkeyboardmenu"):
        canon_menu = _normalize_menu_name(stem).lower()
        if canon_menu in covered_menus_low:
            return True, f"menu:{_normalize_menu_name(stem)}", menu_scenarios.get(canon_menu, [])
        return False, "uncovered:menu_not_exercised", []

    # 2. Intro / Bink video playback is disabled in sandbox_config/BASE_INI_SETTINGS
    if "movieplayer" in stem or "bink" in stem:
        return False, "uncovered:intro_movies_disabled", []

    # 3. Audio is not verified by visual/ESS differential checks
    if low.startswith("oblivion/audio/"):
        return False, "uncovered:audio_output_unverified", []

    # 4. OBSE command extensions not exercised unless OBSE commands appear in scripts
    if low.startswith("obse/"):
        if obse_covered_count > 0:
            return True, "obse:commands_exercised", []
        return False, "uncovered:obse_not_exercised", []

    # 5. Subsystem / engine-wide paths
    if low.startswith(("rhi/", "bsshader/", "gamebryo2.0/", "sdk/", "tlib/")):
        if "Rendering & Debug" in subsystems_present or "World & Cells" in subsystems_present:
            rel_sc = [
                str(s["name"])
                for s in scenarios
                if str(s.get("subsystem") or "") in ("Rendering & Debug", "World & Cells")
            ]
            return True, "subsystem:rendering_and_world", rel_sc[:8]
        return False, "uncovered:no_render_scenarios", []

    if low.startswith(("bshavok/", "havok/")):
        rel_sc = [
            str(s["name"])
            for s in scenarios
            if str(s.get("subsystem") or "") in ("Physics & Traps", "Combat", "World & Cells")
        ]
        if rel_sc:
            return True, "subsystem:physics_and_world", rel_sc[:8]
        return False, "uncovered:no_physics_scenarios", []

    if any(tok in low for tok in ("facegen", "tesnpc")):
        rel_sc = [
            str(s["name"])
            for s in scenarios
            if any(k in str(s["name"]) for k in ("race", "brawl", "dialogue", "guard"))
        ]
        if rel_sc or all_sc:
            return True, "subsystem:actors_and_facegen", (rel_sc or all_sc)[:8]
        return False, "uncovered:no_actor_scenarios", []

    if "magic" in low or "effectitem" in stem or "activeeffect" in stem:
        rel_sc = [str(s["name"]) for s in scenarios if str(s.get("subsystem") or "") == "Magic"]
        if rel_sc:
            return True, "subsystem:magic", rel_sc[:8]
        return False, "uncovered:no_magic_scenarios", []

    if scenarios:
        return True, "core:engine_startup_and_gameplay", all_sc[:6]
    return False, "uncovered:no_scenarios", []


def _audit_macro_hotspots(
    viblivion_src_dir: Path,
    *,
    scenarios: list[dict[str, Any]],
    menus_audit: dict[str, Any],
    obse_covered_count: int,
    top_n: int,
) -> dict[str, Any]:
    if not viblivion_src_dir.is_dir():
        return {
            "available": False,
            "src_dir": str(viblivion_src_dir),
            "files_scanned": 0,
            "files_with_ptr64": 0,
            "total_ptr64_macros": 0,
            "files_with_fps_unlock": 0,
            "total_fps_unlock_macros": 0,
            "top_uncovered_ptr64": [],
            "top_uncovered_fps_unlock": [],
            "top_uncovered_combined": [],
            "top_all_macro_files": [],
        }

    covered_menus_low = {str(m["name"]).lower() for m in menus_audit["covered"]}
    menu_scenarios = {
        str(m["name"]).lower(): list(m["scenarios"]) for m in menus_audit["covered"]
    }

    files = sorted(
        (
            p
            for p in viblivion_src_dir.rglob("*")
            if p.is_file() and p.suffix.lower() in SCAN_EXTENSIONS
        ),
        key=lambda p: p.relative_to(viblivion_src_dir).as_posix().lower(),
    )

    records: list[dict[str, Any]] = []
    total_ptr64 = 0
    total_fps = 0
    files_ptr64 = 0
    files_fps = 0

    for path in files:
        text = path.read_text(encoding="utf-8", errors="replace")
        c_ptr64 = len(_PTR64_RE.findall(text))
        c_fps = len(_FPS_UNLOCK_RE.findall(text))
        if c_ptr64 == 0 and c_fps == 0:
            continue
        if c_ptr64 > 0:
            files_ptr64 += 1
            total_ptr64 += c_ptr64
        if c_fps > 0:
            files_fps += 1
            total_fps += c_fps

        rel = path.relative_to(viblivion_src_dir).as_posix()
        covered, basis, cov_sc = _classify_source_file_coverage(
            rel,
            covered_menus_low=covered_menus_low,
            menu_scenarios=menu_scenarios,
            scenarios=scenarios,
            obse_covered_count=obse_covered_count,
        )
        records.append(
            {
                "file": rel,
                "tes4_ptr64_count": c_ptr64,
                "tes4_fps_unlock_count": c_fps,
                "total_macro_count": c_ptr64 + c_fps,
                "covered": covered,
                "coverage_basis": basis,
                "sample_scenarios": cov_sc,
            }
        )

    uncovered = [r for r in records if not r["covered"]]
    top_uncov_ptr64 = sorted(
        (r for r in uncovered if r["tes4_ptr64_count"] > 0),
        key=lambda r: (-r["tes4_ptr64_count"], -r["tes4_fps_unlock_count"], r["file"]),
    )[:top_n]
    top_uncov_fps = sorted(
        (r for r in uncovered if r["tes4_fps_unlock_count"] > 0),
        key=lambda r: (-r["tes4_fps_unlock_count"], -r["tes4_ptr64_count"], r["file"]),
    )[:top_n]
    top_uncov_combined = sorted(
        uncovered,
        key=lambda r: (-r["total_macro_count"], -r["tes4_ptr64_count"], r["file"]),
    )[:top_n]
    top_all = sorted(
        records,
        key=lambda r: (-r["total_macro_count"], -r["tes4_ptr64_count"], r["file"]),
    )[:top_n]

    return {
        "available": True,
        "src_dir": str(viblivion_src_dir),
        "files_scanned": len(files),
        "files_with_macros": len(records),
        "files_with_ptr64": files_ptr64,
        "total_ptr64_macros": total_ptr64,
        "files_with_fps_unlock": files_fps,
        "total_fps_unlock_macros": total_fps,
        "uncovered_macro_files_count": len(uncovered),
        "top_uncovered_ptr64": top_uncov_ptr64,
        "top_uncovered_fps_unlock": top_uncov_fps,
        "top_uncovered_combined": top_uncov_combined,
        "top_all_macro_files": top_all,
    }


def run_coverage_audit(
    scenarios_dir: Path,
    viblivion_src_dir: Path,
    *,
    top_n: int = 25,
) -> dict[str, Any]:
    """Audit QA scenario coverage across Menus, ObScript commands, weather/time, and C++ macros."""
    sc_dir = Path(scenarios_dir)
    src_dir = Path(viblivion_src_dir)
    if not sc_dir.is_dir():
        raise FileNotFoundError(f"Scenarios directory not found: {sc_dir}")

    scenarios = _load_scenarios(sc_dir)
    used_cmd_tokens: dict[str, set[str]] = {}
    for sc in scenarios:
        sc_name = str(sc["name"])
        events, _ = _extract_script_events(str(sc.get("script_text") or ""))
        for _fr, op, arg in events:
            if op == "text":
                tok = _extract_console_command_token(arg)
                if tok:
                    used_cmd_tokens.setdefault(tok, set()).add(sc_name)

    menu_classes = _extract_menus_from_src(src_dir) if src_dir.is_dir() else list(DEFAULT_MENU_CLASSES)
    cmd_tables = (
        _extract_command_tables(src_dir)
        if src_dir.is_dir()
        else {"console": [], "obscript": [], "obse": []}
    )

    menus_audit = _audit_menus(scenarios, menu_classes, used_cmd_tokens)
    commands_audit = _audit_commands(cmd_tables, used_cmd_tokens)
    weather_time_audit = _audit_weather_and_time(scenarios, used_cmd_tokens)
    macros_audit = _audit_macro_hotspots(
        src_dir,
        scenarios=scenarios,
        menus_audit=menus_audit,
        obse_covered_count=commands_audit["obse"]["covered_count"],
        top_n=max(1, int(top_n)),
    )

    confirmed_cnt = sum(1 for s in scenarios if s.get("status") == "confirmed")
    return {
        "scenarios_dir": str(sc_dir),
        "viblivion_src_dir": str(src_dir),
        "scenarios_count": len(scenarios),
        "confirmed_scenarios_count": confirmed_cnt,
        "menus": menus_audit,
        "commands": commands_audit,
        "weather_and_time": weather_time_audit,
        "macro_hotspots": macros_audit,
    }


def format_coverage_audit_report(report: dict[str, Any]) -> str:
    """Format a coverage audit dict as a concise human-readable report."""
    m = report["menus"]
    c = report["commands"]
    wt = report["weather_and_time"]
    mh = report["macro_hotspots"]

    lines = [
        f"vibqa coverage-audit: {report['scenarios_count']} scenarios "
        f"({report['confirmed_scenarios_count']} confirmed)",
        f"Menus: {m['covered_count']}/{m['total']} ({m['coverage_pct']}%) | "
        f"Uncovered: {', '.join(u['name'] for u in m['uncovered']) or 'none'}",
        f"Console commands: {c['console']['covered_count']}/{c['console']['total']} "
        f"({c['console']['coverage_pct']}%)",
        f"ObScript functions: {c['obscript']['covered_count']}/{c['obscript']['total']} "
        f"({c['obscript']['coverage_pct']}%)",
        f"Combined vanilla commands: {c['combined']['covered_count']}/{c['combined']['total']} "
        f"({c['combined']['coverage_pct']}%)",
        f"Weathers: {wt['weather']['covered_count']}/{wt['weather']['total']} "
        f"({wt['weather']['coverage_pct']}%) | "
        f"Time states: {wt['time_states']['covered_count']}/{wt['time_states']['total']} "
        f"({wt['time_states']['coverage_pct']}%)",
    ]
    if mh.get("available"):
        lines.append(
            f"Macro hotspots ({mh['files_scanned']} C++ files): "
            f"TES4_PTR64={mh['total_ptr64_macros']} across {mh['files_with_ptr64']} files, "
            f"TES4_FPS_UNLOCK={mh['total_fps_unlock_macros']} across {mh['files_with_fps_unlock']} files"
        )
        if mh["top_uncovered_combined"]:
            lines.append("Top uncovered high-macro files:")
            for item in mh["top_uncovered_combined"][:10]:
                lines.append(
                    f"  - {item['file']} (PTR64={item['tes4_ptr64_count']}, "
                    f"FPS_UNLOCK={item['tes4_fps_unlock_count']}, reason={item['coverage_basis']})"
                )
    return "\n".join(lines)
