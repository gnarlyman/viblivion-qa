"""Scenario registry management and import from oblivion-host."""

from __future__ import annotations

import hashlib
import json
import re
from pathlib import Path

SUBSYSTEM_MAP: dict[str, str] = {
    "s_fight": "Combat",
    "s_npc_brawl": "Combat",
    "s_creature_brawl": "Combat",
    "s_wolf_death": "Combat",
    "s_bow_staves": "Combat",
    "s_exotic_creatures_weapons": "Combat",
    "s_spell_cast": "Magic",
    "s_spells_ranged_summon": "Magic",
    "s_wave2_magic_vampire_shrine": "Magic",
    "s_wave3_particles_magic_effects": "Magic",
    "s_wave4_bound_summon_fog_saveload": "Magic",
    "s_console_menu_race": "Menus & UI",
    "s_menus_tabs": "Menus & UI",
    "s_menus_tour": "Menus & UI",
    "s_items_use": "Menus & UI",
    "s_items_use2": "Menus & UI",
    "s_save_load_menus": "Menus & UI",
    "s_wave2_services_progression_ui": "Menus & UI",
    "s_guard_arrest_jail": "Stealth & Crime",
    "s_guard_arrest_resist": "Stealth & Crime",
    "s_lockpick_sneak": "Stealth & Crime",
    "s_wave2_crime_combat_havok": "Stealth & Crime",
    "s_wave4_prison_crime_stats_menus": "Stealth & Crime",
    "s_quest_stages": "Quests & Scripts",
    "s_actor_script_cmds": "Quests & Scripts",
    "s_script_actor_queries": "Quests & Scripts",
    "s_console_world_cmds": "Quests & Scripts",
    "s_death_load": "Save & Load",
    "s_walk": "World & Cells",
    "s_strafe": "World & Cells",
    "s_look_around": "World & Cells",
    "s_door_exit": "World & Cells",
    "s_spawn_guard_fp": "World & Cells",
    "s_cell_tour": "World & Cells",
    "s_city_chorrol": "World & Cells",
    "s_cave_crackedwood": "World & Cells",
    "s_inn_roxey": "World & Cells",
    "s_keep_leyawiin": "World & Cells",
    "s_oblivion_plane": "World & Cells",
    "s_coast_fort": "Water & Weather",
    "s_swamp_telepe": "Water & Weather",
    "s_water_swim_horse": "Water & Weather",
    "s_world_weather_cmds": "Water & Weather",
    "s_havok_alchemy_traps": "Physics & Traps",
    "s_wave3_underwater_stealth_mounted": "Physics & Traps",
    "s_wave4_traps_hinges_oblivion_shaders": "Physics & Traps",
    "s_dialogue_barter": "Dialogue & Services",
    "s_shop_wait": "Dialogue & Services",
    "s_wave3_persuasion_alchemy_crafting": "Dialogue & Services",
    "s_render_debug_cmds": "Rendering & Debug",
}


def classify_subsystem(name: str, intent: str = "") -> str:
    """Return a clean game subsystem label for a scenario."""
    if name in SUBSYSTEM_MAP:
        return SUBSYSTEM_MAP[name]
    low = f"{name} {intent}".lower()
    if any(w in low for w in ("menu", "ui", "barter", "tabs", "race")):
        return "Menus & UI"
    if any(w in low for w in ("spell", "magic", "summon", "shrine")):
        return "Magic"
    if any(w in low for w in ("fight", "brawl", "bow", "wolf", "combat")):
        return "Combat"
    if any(w in low for w in ("crime", "arrest", "lockpick", "prison", "sneak")):
        return "Stealth & Crime"
    if any(w in low for w in ("water", "swim", "weather", "coast", "swamp")):
        return "Water & Weather"
    if any(w in low for w in ("havok", "trap", "hinge")):
        return "Physics & Traps"
    if any(w in low for w in ("quest", "script", "console")):
        return "Quests & Scripts"
    if any(w in low for w in ("save", "load", "death")):
        return "Save & Load"
    if any(w in low for w in ("render", "shader", "wireframe")):
        return "Rendering & Debug"
    return "World & Cells"


def _parse_intent(script_text: str, name: str) -> str:
    for line in script_text.splitlines():
        s = line.strip()
        if not s:
            continue
        if s.startswith("#"):
            text = s.lstrip("#").strip()
            # Strip optional leading "<name>:" prefix if present
            prefix = f"{name}:"
            if text.lower().startswith(prefix.lower()):
                text = text[len(prefix) :].strip()
            return text
        break
    return ""


def _parse_shot_frames(shots_entry: dict[str, object]) -> tuple[int, list[int]]:
    exit_frame = int(shots_entry.get("exit_frame", 1500))  # type: ignore[arg-type]
    raw_shots = shots_entry.get("shots", "")
    if isinstance(raw_shots, list):
        frames = [int(x) for x in raw_shots]
    else:
        frames = [int(tok) for tok in re.findall(r"\d+", str(raw_shots))]
    return exit_frame, sorted(set(frames))


def import_confirmed_scenarios(oblivion_host_repo: Path, scenarios_dir: Path) -> list[dict[str, object]]:
    """Import all owner-confirmed scenarios from oblivion-host into scenarios/index.json and scripts/."""
    status_file = oblivion_host_repo / "data" / "scenarios_status.json"
    shots_file = oblivion_host_repo / "data" / "scenarios" / "s_shots.json"
    src_scripts_dir = oblivion_host_repo / "data" / "scenarios"

    statuses = json.loads(status_file.read_text(encoding="utf-8"))
    shots_map = json.loads(shots_file.read_text(encoding="utf-8")) if shots_file.is_file() else {}

    dst_scripts_dir = scenarios_dir / "scripts"
    dst_scripts_dir.mkdir(parents=True, exist_ok=True)

    entries: list[dict[str, object]] = []
    for name in sorted(statuses):
        meta = statuses[name]
        if not isinstance(meta, dict) or meta.get("status") != "confirmed":
            continue
        src_script = src_scripts_dir / f"{name}.txt"
        if not src_script.is_file():
            raise FileNotFoundError(f"Confirmed scenario script missing: {src_script}")

        raw_text = src_script.read_bytes().decode("latin-1")
        normalized_text = raw_text.replace("\r\n", "\n").rstrip("\n") + "\n"
        dst_script = dst_scripts_dir / f"{name}.txt"
        dst_script.write_bytes(normalized_text.encode("utf-8"))

        sha256 = hashlib.sha256(normalized_text.encode("utf-8")).hexdigest()
        intent = _parse_intent(normalized_text, name)
        shots_entry = shots_map.get(name, {})
        exit_frame, shot_frames = _parse_shot_frames(shots_entry if isinstance(shots_entry, dict) else {})

        # Standard weye.ess prologue enters gameplay around boot frame 750.
        world_anchor_frame = 750 if "400 mouse_move -400 400" in normalized_text else 0

        entries.append(
            {
                "name": name,
                "subsystem": classify_subsystem(name, intent),
                "intent": intent,
                "status": "confirmed",
                "exit_frame": exit_frame,
                "shot_frames": shot_frames,
                "world_anchor_frame": world_anchor_frame,
                "owner_note": str(meta.get("note", "")),
                "source_sha256": sha256,
            }
        )

    index_path = scenarios_dir / "index.json"
    index_path.write_text(json.dumps({"scenarios": entries}, indent=2) + "\n", encoding="utf-8")
    return entries


def load_scenario_index(scenarios_dir: Path) -> list[dict[str, object]]:
    """Read scenarios/index.json if present."""
    index_path = scenarios_dir / "index.json"
    if not index_path.is_file():
        return []
    data = json.loads(index_path.read_text(encoding="utf-8"))
    items = data.get("scenarios", [])
    return items if isinstance(items, list) else []
