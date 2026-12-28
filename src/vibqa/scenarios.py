"""Scenario registry management and external scenario import."""

from __future__ import annotations

import hashlib
import json
import re
import uuid
from collections.abc import Iterable, Iterator
from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from vibqa.probes import PREFIX as PROBE_PREFIX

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
    "s_alt_f4_quit_flash": "Menus & UI",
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
    "s_broadphase_transition_crash": "Physics & Traps",
    "s_triangle_pick_distance_scaling": "Physics & Traps",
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


@dataclass(frozen=True, slots=True)
class ImportResult:
    added: list[str]
    replaced: list[str]
    kept: list[str]  # differ here and were left alone


def import_confirmed_scenarios(
    source_repo: Path, scenarios_dir: Path, *, replace: Iterable[str] = ()
) -> ImportResult:
    """Add the confirmed scenarios of an external harness repo that are missing here.

    A scenario that exists here is changed only if `replace` names it. The import used to overwrite all
    of them, and twice put old versions over 36 improved ones (H-510).
    """
    incoming = _confirmed_scenarios(source_repo)
    wanted = set(replace)
    unknown = sorted(wanted - incoming.keys())
    if unknown:
        raise ValueError(f"Not a confirmed scenario in {source_repo}: {', '.join(unknown)}")

    index_path, scripts_dir = scenarios_dir / "index.json", scenarios_dir / "scripts"
    index = json.loads(index_path.read_text(encoding="utf-8")) if index_path.is_file() else {"scenarios": []}
    rows = {str(row["name"]): n for n, row in enumerate(index["scenarios"])}
    result = ImportResult([], [], [])
    for name, (text, entry) in incoming.items():
        script = scripts_dir / f"{name}.txt"
        row = index["scenarios"][rows[name]] if name in rows else None
        if row is None and not script.exists():
            index["scenarios"].append(entry)
            result.added.append(name)
        elif row is not None and _same_scenario(script, text, row, entry):
            continue
        elif name not in wanted:
            result.kept.append(name)
            continue
        else:
            if row is None:
                index["scenarios"].append(entry)
            else:
                index["scenarios"][rows[name]] = {**row, **entry}
            result.replaced.append(name)
        scripts_dir.mkdir(parents=True, exist_ok=True)
        script.write_bytes(text.encode("utf-8"))
    if result.added or result.replaced:
        temp = index_path.with_suffix(f".{uuid.uuid4().hex}.tmp")
        temp.write_text(json.dumps(index, indent=2) + "\n", encoding="utf-8")
        temp.replace(index_path)
    return result


def _same_scenario(script: Path, text: str, row: dict[str, Any], entry: dict[str, Any]) -> bool:
    if not script.is_file() or script.read_bytes().replace(b"\r\n", b"\n") != text.encode("utf-8"):
        return False
    return all(row.get(key) == entry[key] for key in ("exit_frame", "shot_frames"))


def _confirmed_scenarios(source_repo: Path) -> dict[str, tuple[str, dict[str, Any]]]:
    """Name -> (script, index entry) for the confirmed scenarios of an external harness repo."""
    src_scripts_dir = source_repo / "data" / "scenarios"
    shots_file = src_scripts_dir / "s_shots.json"
    statuses = json.loads((source_repo / "data" / "scenarios_status.json").read_text(encoding="utf-8"))
    shots_map = json.loads(shots_file.read_text(encoding="utf-8")) if shots_file.is_file() else {}

    out: dict[str, tuple[str, dict[str, Any]]] = {}
    for name in sorted(statuses):
        meta = statuses[name]
        if not isinstance(meta, dict) or meta.get("status") != "confirmed":
            continue
        src_script = src_scripts_dir / f"{name}.txt"
        if not src_script.is_file():
            raise FileNotFoundError(f"Confirmed scenario script missing: {src_script}")
        text = src_script.read_bytes().decode("latin-1").replace("\r\n", "\n").rstrip("\n") + "\n"
        intent = _parse_intent(text, name)
        shots_entry = shots_map.get(name, {})
        exit_frame, shot_frames = _parse_shot_frames(shots_entry if isinstance(shots_entry, dict) else {})
        out[name] = text, {
            "name": name,
            "subsystem": classify_subsystem(name, intent),
            "intent": intent,
            "status": "confirmed",
            "exit_frame": exit_frame,
            "shot_frames": shot_frames,
            # Standard weye.ess prologue enters gameplay around boot frame 750.
            "world_anchor_frame": 750 if "400 mouse_move -400 400" in text else 0,
            "owner_note": str(meta.get("note", "")),
            "source_sha256": hashlib.sha256(text.encode("utf-8")).hexdigest(),
        }
    return out


def append_scenario(scenarios_dir: Path, entry: dict, *, original: bytes) -> None:
    """Publish a new scenario only if the registry still matches the reviewed snapshot."""
    index_path = scenarios_dir / "index.json"
    index = json.loads(original)
    if any(row["name"] == entry["name"] for row in index["scenarios"]):
        raise ValueError(f"Refusing to replace existing scenario {entry['name']}")
    index["scenarios"].append(entry)
    temp = index_path.with_suffix(f".{uuid.uuid4().hex}.tmp")
    try:
        temp.write_text(json.dumps(index, indent=2) + "\n", encoding="utf-8")
        if index_path.read_bytes() != original:
            raise ValueError("Scenario registry changed during promotion")
        temp.replace(index_path)
    finally:
        temp.unlink(missing_ok=True)


# The WebUI checks hundreds of captures against the same input files in one request.
# Runners outside this scope still read fresh, independently mutable documents.
_manifest_cache: ContextVar[dict[Path, Any] | None] = ContextVar("scenario_manifests", default=None)


@contextmanager
def scenario_manifest_snapshot() -> Iterator[None]:
    token = _manifest_cache.set({})
    try:
        yield
    finally:
        _manifest_cache.reset(token)


def load_scenario_index(scenarios_dir: Path) -> list[dict[str, object]]:
    """Read scenarios/index.json if present."""
    index_path = scenarios_dir / "index.json"
    cache = _manifest_cache.get()
    if cache is not None and index_path in cache:
        return cache[index_path]
    if not index_path.is_file():
        return []
    data = json.loads(index_path.read_text(encoding="utf-8"))
    items = data.get("scenarios", [])
    result = items if isinstance(items, list) else []
    if cache is not None:
        cache[index_path] = result
    return result


def get_current_scenario(db: Any, scenarios_dir: Path, name: str) -> dict[str, Any] | None:
    """The scenario's DB row, checked against the script on disk (H-89).

    The runners take shot frames / exit frame from the DB row but the script from disk. Another
    checkout can sync an older index entry into the shared DB, so a row whose `script_sha256`
    differs from the script file is re-synced from this checkout's `index.json` when that entry
    matches the file; if neither matches, running would compare the wrong frames, so it raises.
    """
    row = db.get_scenario(name)
    script = scenarios_dir / "scripts" / f"{name}.txt"
    if not script.is_file():
        return row
    file_sha = hashlib.sha256(script.read_bytes()).hexdigest()
    if row is not None and row.get("script_sha256") in ("", file_sha):
        return row
    entry = next((e for e in load_scenario_index(scenarios_dir) if e.get("name") == name), None)
    if entry is not None and entry.get("source_sha256") == file_sha:
        if row is not None:
            row_status = row.get("status")
            entry = {**entry, "status": row_status} if row_status else entry
        db.sync_scenarios_from_index([entry])
        print(
            f"[scenario] {name}: DB row was for script sha {str((row or {}).get('script_sha256'))[:12]}; "
            f"re-synced from index.json ({file_sha[:12]})",
            flush=True,
        )
        return db.get_scenario(name)
    raise RuntimeError(
        f"Scenario {name}: script file sha {file_sha[:12]} matches neither the DB row "
        f"({str((row or {}).get('script_sha256'))[:12]}) nor index.json "
        f"({str((entry or {}).get('source_sha256'))[:12]}); update scenarios/index.json first"
    )


def resolve_scenario_mod_config(
    scenarios_dir: Path,
    name: str,
) -> tuple[list[str], list[str]]:
    """Read per-scenario plugins and mod_overlays directly from scenarios/index.json."""
    entry = next((e for e in load_scenario_index(scenarios_dir) if e.get("name") == name), None)
    if not isinstance(entry, dict):
        return [], []
    raw_plugins = entry.get("plugins")
    raw_overlays = entry.get("mod_overlays")
    plugins = (
        [str(x).strip() for x in raw_plugins if str(x).strip()]
        if isinstance(raw_plugins, list)
        else []
    )
    overlays = (
        [str(x).strip() for x in raw_overlays if str(x).strip()]
        if isinstance(raw_overlays, list)
        else []
    )
    return plugins, overlays


def resolve_scenario_ini_overrides(scenarios_dir: Path, name: str) -> list[tuple[str, str, str]]:
    """Read a scenario's shared `ini_overrides` (applied to Retail AND Viblivion) from scenarios/index.json.

    Use it for settings both engines need to see the same, e.g. `Display:iSize W` / `iSize H` for UI
    mods or the `[Fonts]` `SFontFile_1..5` a font/UI mod requires. Viblivion-only keys go in
    `viblivion_ini_overrides` instead.
    """
    from vibqa.sandbox import normalize_ini_overrides

    entry = next((e for e in load_scenario_index(scenarios_dir) if e.get("name") == name), None)
    raw = entry.get("ini_overrides") if isinstance(entry, dict) else None
    return normalize_ini_overrides(raw) if raw else []


def effective_ini_overrides(
    scenarios_dir: Path, name: str, user_raw: Any
) -> list[tuple[str, str, str]]:
    """Scenario `ini_overrides` merged under caller overrides (`--ini` / payload wins)."""
    from vibqa.sandbox import normalize_ini_overrides

    base = resolve_scenario_ini_overrides(scenarios_dir, name)
    user = normalize_ini_overrides(user_raw)
    return normalize_ini_overrides([*base, *user]) if base else user


def resolve_scenario_mods(scenarios_dir: Path, name: str) -> list[str]:
    """Read a scenario's `mods` (names from scenarios/mods.json) from scenarios/index.json."""
    entry = next((e for e in load_scenario_index(scenarios_dir) if e.get("name") == name), None)
    raw = entry.get("mods") if isinstance(entry, dict) else None
    return [str(x).strip() for x in raw if str(x).strip()] if isinstance(raw, list) else []


def resolve_scenario_obse_ini_overrides(scenarios_dir: Path, name: str) -> list[tuple[str, str, str]]:
    """Read a scenario's `obse_ini_overrides` (written to sandbox `Data/OBSE/obse.ini`) from index.json."""
    from vibqa.sandbox import normalize_ini_overrides

    entry = next((e for e in load_scenario_index(scenarios_dir) if e.get("name") == name), None)
    raw = entry.get("obse_ini_overrides") if isinstance(entry, dict) else None
    return normalize_ini_overrides(raw) if raw else []


def resolve_scenario_obse_plugins(
    scenarios_dir: Path,
    name: str,
) -> list[str]:
    """Read per-scenario obse_plugins (.dll list) directly from scenarios/index.json."""
    entry = next((e for e in load_scenario_index(scenarios_dir) if e.get("name") == name), None)
    if not isinstance(entry, dict):
        return []
    raw_obse = entry.get("obse_plugins")
    return (
        [str(x).strip() for x in raw_obse if str(x).strip()]
        if isinstance(raw_obse, list)
        else []
    )


def load_save_checkpoints_config(config_path: Path) -> dict[str, object]:
    """Read scenarios/save_checkpoints.json if present."""
    if not config_path.is_file():
        return {"default_end_save": True, "disable_end_save_scenarios": [], "scenarios": {}}
    data = json.loads(config_path.read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        return {"default_end_save": True, "disable_end_save_scenarios": [], "scenarios": {}}
    return {
        "default_end_save": bool(data.get("default_end_save", True)),
        "disable_end_save_scenarios": list(data.get("disable_end_save_scenarios") or []),
        "scenarios": dict(data.get("scenarios") or {}),
    }


def resolve_save_checkpoints(
    scenario: dict[str, object],
    *,
    checkpoints_cfg: dict[str, object] | None = None,
    config_path: Path | None = None,
) -> list[dict[str, object]]:
    """Resolve situational + mandatory end-of-run save checkpoints without colliding with shots."""
    name = str(scenario.get("name", ""))
    if name.startswith(PROBE_PREFIX):
        return []
    if checkpoints_cfg is None and config_path is not None:
        checkpoints_cfg = load_save_checkpoints_config(config_path)
    cfg_dict = checkpoints_cfg or {"default_end_save": True, "scenarios": {}}
    per_sc = cfg_dict.get("scenarios") or {}
    raw_list = scenario.get("save_checkpoints")
    if raw_list is None and isinstance(per_sc, dict):
        raw_list = per_sc.get(name, [])

    shot_frames = [int(f) for f in (scenario.get("shot_frames") or [])]  # type: ignore[union-attr]
    out: list[dict[str, object]] = []
    seen_names: set[str] = set()

    if isinstance(raw_list, list):
        for item in raw_list:
            if not isinstance(item, dict):
                continue
            cp_name = str(item.get("name", "")).strip()
            if not cp_name or cp_name in seen_names:
                continue
            cp_frame_raw = item.get("frame")
            cp_frame = int(cp_frame_raw) if cp_frame_raw is not None else None
            if cp_frame is not None:
                for sf in shot_frames:
                    if (cp_frame - 10) <= sf <= (cp_frame + 80):
                        raise ValueError(
                            f"Save checkpoint '{cp_name}' at frame {cp_frame} overlaps shot @{sf}"
                        )
            seen_names.add(cp_name)
            out.append(
                {
                    "name": cp_name,
                    "frame": cp_frame,
                    "kind": str(item.get("kind", "situational" if cp_frame is not None else "end")),
                    "label": str(item.get("label", cp_name)),
                    "dismiss_modal": bool(item.get("dismiss_modal", False)),
                }
            )

    raw_disabled = cfg_dict.get("disable_end_save_scenarios")
    disabled_names = {str(n) for n in raw_disabled} if isinstance(raw_disabled, list) else set()
    default_end = (
        bool(cfg_dict.get("default_end_save", True))
        and not bool(scenario.get("disable_end_save", False))
        and name not in disabled_names
    )
    if default_end and not any(cp["kind"] == "end" for cp in out) and "qa_end" not in seen_names:
        out.append(
            {
                "name": "qa_end",
                "frame": None,
                "kind": "end",
                "label": "End of scenario",
            }
        )
    return out
