# H-510 · 36 scenario scripts reverted to their original timelines

**Harness / QA Runner & Scripts** · Scripts restored in `97b93bd`. Cause fixed in [QA #62](https://github.com/gnarlyman/viblivion-qa/pull/62), after it happened again on 2026-12-25.

## Cause

`vibqa import-scenarios` copied all confirmed scenarios of `oblivion_host_repo` over `scenarios/scripts` and rewrote `index.json`. That repository stopped on 2026-12-03, so its copies are older. All 50 of its confirmed scenarios are here already, and 36 of them have been improved since.

| When (local) | What happened |
|---|---|
| 2026-12-21 11:18 | An agent session ran it to "sync scenarios into vibqa.sqlite". `5442c4d`, committed at 22:00, contains the same 36 old scripts, so this is very likely where they came from. |
| 2026-12-25 12:29 | Another run, for the same reason, put the same 36 back in the main checkout. Restored before any run used them. |

The help text said "Sync scenarios from a maintainer scenario repository" and did not mention that files are overwritten.

## Prevention

- `import-scenarios` adds only scenarios that are missing here, and lists the ones that differ. `--replace NAME` overwrites a single one on purpose.
- `sync-scenarios` loads `index.json` into the database and changes no files. Sweeps, runs and the dashboard's start already do the same.
- Tests: [`test_import_scenarios.py`](../../../tests/test_import_scenarios.py). With the real repository: 0 added, 36 kept, no file changed.

## Impact

Commit `5442c4d` replaced 36 existing scripts with their exact `cff40a6` versions and rewrote their index entries. For example, [H-12](../H-12/README.md) lost the final 28 lines that dismiss the quest modal before saving. The barter script lost its frame 2001 face action. The Wave 3 persuasion script lost the map close, and the death/load script stopped exercising the early console opening at frame 770.

## Fix and verification

- Restored the 36 scripts and matching entries from `6dacc70`. All 215 pre-existing entries match that revision. The AliveWaters and dialogue voice pause entries match `a148e5b`. All 217 script SHA-256 values match the index.
- The affected [runner](../../../tests/test_runners.py) and [weather sync](../../../tests/test_weather_sync.py) checks pass. The full suite at `27d4e14` passed 3,165 tests with one dependency warning. Ruff passed. Pytest used a new local base directory and disabled its cache because the default temporary directory denied access.
- Verification covered script contents, timing, checkpoint resolution and harness translation. No new Retail or Viblivion gameplay captures were made for this restoration.

## It happened again on 2026-12-25

At 12:29:40 the same 36 scripts and `scenarios/index.json` were rewritten with the old content in the shared checkout, 27 seconds after a fast-forward to
`aff1ff49`. The files equal the copies in the old `oblivion-host` repository, which `vibqa import-scenarios` copies over ours. So that command is the likely
cause both times. It did not check whether our script is newer. The rewritten files were never committed, and they were restored the same day. Since
[QA #62](https://github.com/gnarlyman/viblivion-qa/pull/62) the command only adds scenarios that are missing here.

## Affected scenarios

- [s_actor_script_cmds](../../../scenarios/scripts/s_actor_script_cmds.txt)
- [s_bow_staves](../../../scenarios/scripts/s_bow_staves.txt)
- [s_cave_crackedwood](../../../scenarios/scripts/s_cave_crackedwood.txt)
- [s_cell_tour](../../../scenarios/scripts/s_cell_tour.txt)
- [s_coast_fort](../../../scenarios/scripts/s_coast_fort.txt)
- [s_console_world_cmds](../../../scenarios/scripts/s_console_world_cmds.txt)
- [s_creature_brawl](../../../scenarios/scripts/s_creature_brawl.txt)
- [s_death_load](../../../scenarios/scripts/s_death_load.txt)
- [s_dialogue_barter](../../../scenarios/scripts/s_dialogue_barter.txt)
- [s_door_exit](../../../scenarios/scripts/s_door_exit.txt)
- [s_exotic_creatures_weapons](../../../scenarios/scripts/s_exotic_creatures_weapons.txt)
- [s_fight](../../../scenarios/scripts/s_fight.txt)
- [s_guard_arrest_jail](../../../scenarios/scripts/s_guard_arrest_jail.txt)
- [s_guard_arrest_resist](../../../scenarios/scripts/s_guard_arrest_resist.txt)
- [s_havok_alchemy_traps](../../../scenarios/scripts/s_havok_alchemy_traps.txt)
- [s_inn_roxey](../../../scenarios/scripts/s_inn_roxey.txt)
- [s_lockpick_sneak](../../../scenarios/scripts/s_lockpick_sneak.txt)
- [s_npc_brawl](../../../scenarios/scripts/s_npc_brawl.txt)
- [s_oblivion_plane](../../../scenarios/scripts/s_oblivion_plane.txt)
- [s_quest_stages](../../../scenarios/scripts/s_quest_stages.txt)
- [s_save_load_menus](../../../scenarios/scripts/s_save_load_menus.txt)
- [s_script_actor_queries](../../../scenarios/scripts/s_script_actor_queries.txt)
- [s_spells_ranged_summon](../../../scenarios/scripts/s_spells_ranged_summon.txt)
- [s_swamp_telepe](../../../scenarios/scripts/s_swamp_telepe.txt)
- [s_water_swim_horse](../../../scenarios/scripts/s_water_swim_horse.txt)
- [s_wave2_crime_combat_havok](../../../scenarios/scripts/s_wave2_crime_combat_havok.txt)
- [s_wave2_magic_vampire_shrine](../../../scenarios/scripts/s_wave2_magic_vampire_shrine.txt)
- [s_wave2_services_progression_ui](../../../scenarios/scripts/s_wave2_services_progression_ui.txt)
- [s_wave3_particles_magic_effects](../../../scenarios/scripts/s_wave3_particles_magic_effects.txt)
- [s_wave3_persuasion_alchemy_crafting](../../../scenarios/scripts/s_wave3_persuasion_alchemy_crafting.txt)
- [s_wave3_underwater_stealth_mounted](../../../scenarios/scripts/s_wave3_underwater_stealth_mounted.txt)
- [s_wave4_bound_summon_fog_saveload](../../../scenarios/scripts/s_wave4_bound_summon_fog_saveload.txt)
- [s_wave4_prison_crime_stats_menus](../../../scenarios/scripts/s_wave4_prison_crime_stats_menus.txt)
- [s_wave4_traps_hinges_oblivion_shaders](../../../scenarios/scripts/s_wave4_traps_hinges_oblivion_shaders.txt)
- [s_wolf_death](../../../scenarios/scripts/s_wolf_death.txt)
- [s_world_weather_cmds](../../../scenarios/scripts/s_world_weather_cmds.txt)
