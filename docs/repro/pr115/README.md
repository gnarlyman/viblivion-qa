# PR #115 Retail-Parity Physics & Bravil Indoor Door Swing Repros

Standalone copy-pasteable in-engine `@repro` suite covering PR `#115` (fixed-60Hz Retail-parity physics across frame rates plus `SimInterp.h` animated cell-ref interpolation for Bravil Mages Guild 2nd-floor `BravilMagesGuild2ndFloor`, `0x0000A2BC`, non-teleport indoor door swing speed & `240 FPS` sub-tick interpolation) and the paired `TES::fCellAppTime` high-uptime door-freeze fix.

Run any script directly inside unshimmed `Oblivion64.exe` by copying the file contents and pasting into the console (`~`, `Ctrl+V`), or via `repro <path>`.

| Script | Coverage |
|---|---|
| [`1_fall_damage_tiers_and_water.txt`](1_fall_damage_tiers_and_water.txt) | Sub-threshold `0` dmg fall (`Z=1170`), height-proportional fall damage (`Z=1650` `~39.97` vs `Z=1900` `~68.28`), Lake Rumare water plunge (`0` dmg) |
| [`2_dive_rock_mountain_sprint_jump.txt`](2_dive_rock_mountain_sprint_jump.txt) | Dive Rock steep mountain downhill sprint and running cliff jump |
| [`3_horse_mountain_downhill_jump.txt`](3_horse_mountain_downhill_jump.txt) | Mounted Bay Horse (`0004e28f`) Gnoll Mountain ridge gallop, S-turn, mountain jump, and dismount |
| [`4_khajiit_dodge_and_waterjump.txt`](4_khajiit_dodge_and_waterjump.txt) | Acrobatics 100 dodge backflip & Lake Rumare water-surface bounce jump |
| [`5_woodelf_scale_stairs_and_wade.txt`](5_woodelf_scale_stairs_and_wade.txt) | `0.90` scale Cloud Ruler Temple steep stone staircase downhill sprint & shoreline swim transition |
| [`6_ragdoll_corpse_fireball_blast.txt`](6_ragdoll_corpse_fireball_blast.txt) | `Flame Tempest` blasting collapsed corpses + cuirass and lethal `Fire Ball` kill-launch |
| [`7_paralyze_slope_and_arrow_clutter.txt`](7_paralyze_slope_and_arrow_clutter.txt) | Hillside `Ruin's Paralysis` ragdoll collapse/tumble and full-draw arrow clutter impulse |
| [`8_telekinesis_and_dungeon_traps.txt`](8_telekinesis_and_dungeon_traps.txt) | `TestTelekinesis` lift/throw + `TestTraps` `CTrapLogs01` & `CTrapSwingMaceShort01` activation |
| [`9_bravil_indoor_door_swing.txt`](9_bravil_indoor_door_swing.txt) | Bravil Mages Guild 2nd floor (`0x0005101A`) Open (`1.9667s`) / Close (`2.0000s`) progression & 4 consecutive `240 FPS` sub-tick frames (`door240_f0..f3`) |
| [`10_cell_apptime_abomb_door_freeze.txt`](10_cell_apptime_abomb_door_freeze.txt) | Paired standalone `TES::fCellAppTime` float32 precision / "A-Bomb" door-freeze PR: `41.7h` (`~150,000 s`) high-uptime Bravil door (`0x0005101A`) swing & mid-swing `save`/`load` rebase at `240 FPS` |
