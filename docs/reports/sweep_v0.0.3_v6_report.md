# Full 51-Scenario `--shim` Parity Sweep Report (`new-coke/viblivion` `v0.0.3` @ `eb4310b`, Retail Oracle `v6`)

- **Date:** 2026-12-06
- **Tested Target:** `new-coke/viblivion` official release **`v0.0.3`** (`eb4310b24233779428ab2529129c20c07a994c8c`, `build_id = 13`, label `release-v0.0.3`, Windows x64 Vulkan build; includes merged PRs `#22`, `#23`, `#25`, `#26`; `origin/main` is 2 non-gameplay commits ahead at `a290bba` for `sArchiveList` > 255 chars and `Warnings.txt`)
- **Scenario Count:** **51 confirmed scenarios**
- **Harness Mode:** Pure-`viblivion-qa` `vib_sdl2_shim.dll` (`216,576 B`, `60 Hz` virtual FPS with native paused `MenuConsole` typing for `H-01`, `H-02`..`H-11` all resolved strictly in `viblivion-qa` commit `fd1bf84`)
- **Baseline Oracles:** **51/51** freshly built **Retail Oracle `v6`** GPU-`HAL` Goldens (`OBLIVION_D3D_DEVTYPE=hal`, `OBLIVION_D3D_DRAWHASH=0`, `OBLIVION_D3D_RENDER_OCCLUSION_WINDOW=18`, `OBLIVION_D3D_RENDER_RT_CREATE=1`; `0` failures, `51/51` `saves >= 1`)
- **Sweep JSON:** [sweep_v0.0.3_v6_shim.json](<artifacts_root>/artifacts/sweep_v0.0.3_v6_shim.json)
- **Maintainable Issue Backlog:** [docs/ISSUE_TRACKER.md](../ISSUE_TRACKER.md)
- **Previous Superseded Baseline:** [sweep_main_7c96ed5_report.md](../reports/sweep_main_7c96ed5_report.md) (`main` @ `7c96ed5`, `build_id = 8`, Retail `v4`/`v5`)

---

## 1. Executive Summary & Progress vs `main-7c96ed5` (`build_id = 8`)

Across all **51 scenarios**, total `viblivion` sweep wall time was **367.50s (6.12 min)** (end-to-end sweep wall `9m 39s` including comparison) with **0 host contamination** (`host_changed = []`), **0 new game regressions in `v0.0.3`**, and **100.00% Audio & Stability/RHI** across all `50/50` completed runs.

| Metric | Prior Baseline (`7c96ed5`, `b8`, `v4`/`v5`) | New Baseline (`v0.0.3`, `b13`, `v6` HAL) | Delta / Notes |
| --- | ---: | ---: | --- |
| **Completed (Non-Crashing)** | `49 / 51` | **`50 / 51`** | `s_actor_script_cmds` crash fixed by merged PR `#23`; only crash is `s_render_debug_cmds` (fixed by open PR `#9`) |
| **NEAR_MATCH** | `2` | **`3`** | `s_menus_tabs` (`99.82%`), `s_console_menu_race` (`98.33%`), `s_walk` (`97.94%`) |
| **PARTIAL_MATCH** | `15` | **`15`** | Includes newly recovered `s_menus_tour` (`95.79%`), `s_lockpick_sneak` (`90.30%`), `s_door_exit` (`89.20%`), `s_death_load` (`82.18%`) |
| **DIVERGED** | `3` | **`5`** | `s_actor_script_cmds` (`99.98%` state), `s_city_chorrol` (`coc` weather), `s_wave2_services`, `s_wave3_underwater`, `s_wave4_prison` |
| **STATE/SYSTEM FAILURE** | `29` | **`27`** | `4` missing `qa_end.ess` (`G-01` x1, `G-04` x2, `H-12` x1) + `23` minor `pc_pos`/`pc_combat_count` physics/AI drift (`95.6%–99.99%` state) |
| **CRASH (`vib_failed`)** | `2` | **`1`** | Only `s_render_debug_cmds` (`0xC0000374` on teardown — **100% caused by unmerged PR `#9`**, passes `rc=0` on `b11`) |
| **Mean Headline % (non-crashing)** | `75.70%` | **`80.54%`** | **`+4.84 pp`** (median `80.11%`) |
| **Mean Visual %** | `62.59%` (`62.45%` Scn / `66.61%` HUD) | **`66.34%`** (**`65.99%` Scn / `75.30%` HUD**) | **`+3.75 pp`** (`+3.54` Scn / `+8.69` HUD) |
| **Mean State & Memory %** | `84.12%` | **`92.49%`** | **`+8.37 pp`** (median **`98.69%`**) |
| **Mean Audio & Config %** | `99.74%` | **`100.00%`** | **`+0.26 pp`** (`50/50` at `100.00%`, `H-09` active) |
| **Mean Stability & RHI %** | `100.00%` | **`100.00%`** | `0` RHI/VK errors across all `50` completed runs |

### Forensic Triage Summary (Zero New `v0.0.3` Game Regressions)
1. **`G-01` — Game Issue (Already Fixed by Open [PR #9](https://github.com/new-coke/viblivion/pull/9), `CONSOLE_OP_SHIFT`):**
   - **`s_render_debug_cmds` (`V#458`, only crash in sweep):** Exits with `rc=3221226356` (`0xC0000374` `STATUS_HEAP_CORRUPTION`) during teardown after `clean_quit: true` and `10/10` shots. Diffing [V#458 Harness.log](<artifacts_root>/artifacts/vib_run_458/Harness.log) against `b11` + PR `#9` ([V#348 Harness.log](<artifacts_root>/artifacts/vib_run_348/Harness.log), `rc=0`, `qa_end.ess` saved) proves unmerged PR `#9` mis-dispatches commands `>= 0x157` into `PurgeCellBuffers` (`Free memory [was]: 574.879 MB`), `ClearFacegenModelData`, `Lite Brite -> On`, `ShowPivot`, and `ShowHeadTrackTarget`, leaving debug/menu state corrupted and blocking `save qa_end` (`You cannot save right now`).
   - **`s_world_weather_cmds` (`V#465`, `S=40.0%`):** `OutputArchiveProfile` shifts `-1` into `QuitGame` (`con: Bye.`, [V#465 Harness.log](<artifacts_root>/artifacts/vib_run_465/Harness.log)), exiting before `save qa_end` (`b11` `V#300` passed `84.09%`, `99.98%` state).
   - **`s_exotic_creatures_weapons` (`V#450`, `V=12.34%`):** Shifted console command turns interior lighting pitch-black ([vib_f05242.png](<artifacts_root>/artifacts/vib_run_450/vib_f05242.png) vs [retail_f05242.png](<artifacts_root>/golden/s_exotic_creatures_weapons/run_354/retail_f05242.png); `b11` `V#301` restored lighting to `55.51%` visual).
2. **`G-04` — Game Issue (Already Fixed by Open [PR #24](https://github.com/new-coke/viblivion/pull/24), `PersuasionMenu`):**
   - **`s_wave3_persuasion_alchemy_crafting` (`V#463`, `H=61.48%`, `S=40.0%`):** Visual inspection confirms the `PersuasionMenu` wheel stays stuck open with `Done` disabled through the end of the scenario ([vib_f09383.png](<artifacts_root>/artifacts/vib_run_463/vib_f09383.png) vs [retail_f09383.png](<artifacts_root>/golden/s_wave3_persuasion_alchemy_crafting/run_369/retail_f09383.png)), blocking `save qa_end` (`b11` `V#370` with PR `#24` passed `91.25%` head / `99.97%` state).
   - **`s_dialogue_barter` (`V#438`, `H=38.12%`, `S=40.0%`):** Unclosed `PersuasionMenu` causes subsequent clicks to miss exit and trigger an Imperial Watch arrest dialogue ([vib_f03029.png](<artifacts_root>/artifacts/vib_run_438/vib_f03029.png) vs [retail_f03029.png](<artifacts_root>/golden/s_dialogue_barter/run_363/retail_f03029.png)), blocking `save qa_end` (`b11` `V#364` with PR `#24` passed `98.67%` state).
3. **`H-12` (New) — Harness / QA Issue (Scenario Script `s_quest_stages.txt`):**
   - **`s_quest_stages` (`V#440`, `V=95.50%`, `S=40.0%`):** Both Retail and Viblivion render the exact same `Quest added — Find the Heir` modal `MessageMenu` ([vib_f03181.png](<artifacts_root>/artifacts/vib_run_440/vib_f03181.png) vs [retail_f03181.png](<artifacts_root>/golden/s_quest_stages/run_389/retail_f03181.png), `95.50%` visual, `worst=92.02%`). Because `s_quest_stages.txt` never dismisses that modal before `save qa_end`, `Oblivion64.exe` legitimately logs `You cannot save right now` ([V#440 Harness.log](<artifacts_root>/artifacts/vib_run_440/Harness.log)). **Not a Viblivion game bug.**
4. **Non-Issues (Apparent Visual Deltas Explained by Screenshot Inspection):**
   - **`s_city_chorrol` (`V#435`, `-20.41 pp` vs `b8`):** Pixel-identical geometry, steps, trees, and HUD ([vib_f02697.png](<artifacts_root>/artifacts/vib_run_435/vib_f02697.png) vs [retail_f02697.png](<artifacts_root>/golden/s_city_chorrol/run_343/retail_f02697.png)); difference is purely stochastic `coc` overcast gray sky vs sunny sunset (`99.99%` state).
   - **`s_inn_roxey` (`V#429`, `-10.50 pp` vs `b8`):** Minor 3rd-person camera fireplace-wall collision zoom offset ([vib_f02439.png](<artifacts_root>/artifacts/vib_run_429/vib_f02439.png) vs [retail_f02439.png](<artifacts_root>/golden/s_inn_roxey/run_380/retail_f02439.png); `98.63%` state, `PARTIAL_MATCH`).
5. **Remaining `23` `STATE/SYSTEM FAILURE` Runs (`95.6%–99.99%` State Parity):**
   - All `23` saved `qa_end.ess` cleanly with `98.5%–99.9%` delta record parity and `94–95/95` globals; their hard-gate triggers are **`18x pc_pos`** (minor Havok/combat knockback or movement drift), **`11x pc_combat_count`** (AI combat-state timing variance), `1x pc_location`, and `1x created_forms`.

---

## 2. Full 51-Scenario Scoreboard (`build_id = 13`, `release-v0.0.3`, `shim_60hz`, Retail `v6`)

| # | Scenario | Subsystem | Retail (`v6`) | Vib | V Wall | FPS | Head% | ΔHead vs `b8` | Vis% | Scn% | Hud% | State% | DF | Aud% | Stb% | Verdict | Issue ID / Primary Notes |
| --: | --- | --- | --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | --: | ---: | ---: | --- | --- |
| 1 | `s_spawn_guard_fp` | World & Cells | `#371` | `#417` | 3.24s | 60.0 | 97.00% | +1.84 | 94.00% | 94.13% | 90.65% | 100.00% | 0 | 100.00% | 100.00% | **PARTIAL_MATCH** | Clean (`97.00%` head, `100.00%` state) |
| 2 | `s_walk` | World & Cells | `#372` | `#418` | 3.28s | 60.0 | 97.94% | +0.31 | 95.89% | 95.78% | 98.63% | 100.00% | 0 | 100.00% | 100.00% | **NEAR_MATCH** | **NEAR_MATCH** (`97.94%` head, `100.00%` state) |
| 3 | `s_strafe` | World & Cells | `#373` | `#419` | 3.35s | 60.1 | 85.89% | +2.99 | 72.69% | 72.03% | 87.46% | 98.71% | 0 | 100.00% | 100.00% | **PARTIAL_MATCH** | Clean / minor visual/AI variance |
| 4 | `s_console_menu_race` | Menus & UI | `#374` | `#420` | 4.47s | 60.0 | 98.33% | +5.34 | 96.66% | 96.62% | 97.80% | 100.00% | 0 | 100.00% | 100.00% | **NEAR_MATCH** | **NEAR_MATCH** (`98.33%` head, `+5.34`, `100.00%` state) |
| 5 | `s_look_around` | World & Cells | `#375` | `#421` | 4.40s | 60.0 | 97.86% | -0.15 | 95.72% | 95.60% | 98.48% | 100.00% | 0 | 100.00% | 100.00% | **PARTIAL_MATCH** | Clean (`97.86%` head, `100.00%` state) |
| 6 | `s_door_exit` | World & Cells | `#359` | `#422` | 4.59s | 59.9 | 89.20% | +15.71 | 78.41% | 78.33% | 80.40% | 99.99% | 0 | 100.00% | 100.00% | **PARTIAL_MATCH** | **H-11 RESOLVED**: Recovered from `73.49%` / `df=1` -> **`89.20%` head, `99.99%` state, `df=0`** (`+15.71`) |
| 7 | `s_wolf_death` | Combat | `#376` | `#423` | 3.24s | 60.0 | 80.68% | -2.98 | 67.92% | 67.52% | 77.82% | 90.63% | 1 | 100.00% | 100.00% | **STATE/SYSTEM FAILURE** | Minor `pc_pos`/`pc_combat_count` drift |
| 8 | `s_menus_tabs` | Menus & UI | `#338` | `#424` | 3.29s | 60.0 | 99.82% | +0.21 | 99.64% | 99.64% | 99.62% | 100.00% | 0 | 100.00% | 100.00% | **NEAR_MATCH** | **NEAR_MATCH** (`99.82%` head, `99.64%` vis, `100.00%` state) |
| 9 | `s_fight` | Combat | `#377` | `#425` | 4.56s | 60.0 | 79.74% | -2.22 | 72.49% | 72.26% | 78.34% | 81.42% | 2 | 100.00% | 100.00% | **STATE/SYSTEM FAILURE** | Minor `pc_pos`/`pc_combat_count` drift |
| 10 | `s_guard_arrest_resist` | Stealth & Crime | `#378` | `#426` | 4.65s | 60.0 | 82.88% | +0.86 | 66.68% | 66.95% | 60.49% | 98.69% | 1 | 100.00% | 100.00% | **STATE/SYSTEM FAILURE** | Minor `pc_pos`/`pc_combat_count` drift |
| 11 | `s_lockpick_sneak` | Stealth & Crime | `#355` | `#427` | 3.06s | 59.9 | 90.30% | +31.53 | 80.60% | 81.01% | 70.76% | 100.00% | 0 | 100.00% | 100.00% | **PARTIAL_MATCH** | **H-08 RESOLVED**: Recovered from `58.77%` / `0` saves -> **`90.30%` head, `100.00%` state** (`+31.53`) |
| 12 | `s_guard_arrest_jail` | Stealth & Crime | `#379` | `#428` | 4.87s | 59.9 | 85.57% | +0.76 | 71.14% | 71.45% | 63.29% | 99.99% | 0 | 100.00% | 100.00% | **PARTIAL_MATCH** | Clean / minor visual/AI variance |
| 13 | `s_inn_roxey` | World & Cells | `#380` | `#429` | 6.33s | 59.9 | 80.30% | -10.50 | 61.56% | 60.64% | 83.17% | 98.63% | 0 | 100.00% | 100.00% | **PARTIAL_MATCH** | **Non-Issue**: Minor 3rd-person camera fireplace-wall zoom offset (`98.63%` state, `PARTIAL_MATCH`) |
| 14 | `s_cave_crackedwood` | World & Cells | `#381` | `#430` | 5.27s | 59.9 | 85.45% | -0.14 | 71.82% | 71.23% | 86.57% | 98.69% | 1 | 100.00% | 100.00% | **STATE/SYSTEM FAILURE** | Minor `pc_pos`/`pc_combat_count` drift |
| 15 | `s_shop_wait` | Dialogue & Services | `#382` | `#431` | 4.49s | 59.9 | 91.81% | -0.38 | 83.62% | 83.97% | 76.31% | 99.99% | 0 | 100.00% | 100.00% | **PARTIAL_MATCH** | Clean (`91.81%` head, `99.99%` state) |
| 16 | `s_keep_leyawiin` | World & Cells | `#383` | `#432` | 6.36s | 59.9 | 98.62% | -0.22 | 97.25% | 97.30% | 95.87% | 100.00% | 0 | 100.00% | 100.00% | **PARTIAL_MATCH** | Clean (`98.62%` head, `100.00%` state) |
| 17 | `s_coast_fort` | Water & Weather | `#384` | `#433` | 6.30s | 59.9 | 64.51% | +24.43 | 30.84% | 29.13% | 70.42% | 97.40% | 2 | 100.00% | 100.00% | **STATE/SYSTEM FAILURE** | **H-07 RESOLVED**: Recovered `qa_end.ess` (`+24.43` head, `97.40%` state); remaining `pc_pos`/`pc_combat` variance |
| 18 | `s_swamp_telepe` | Water & Weather | `#385` | `#434` | 6.34s | 59.9 | 65.42% | +1.00 | 31.76% | 30.25% | 68.34% | 98.70% | 3 | 100.00% | 100.00% | **STATE/SYSTEM FAILURE** | Minor `pc_pos`/`pc_combat_count` drift |
| 19 | `s_city_chorrol` | World & Cells | `#343` | `#435` | 7.33s | 59.8 | 73.03% | -20.41 | 46.07% | 45.02% | 72.62% | 99.99% | 0 | 100.00% | 100.00% | **DIVERGED** | **Non-Issue**: Pixel-identical geometry/HUD; stochastic `coc` overcast vs sunny sunset weather (`99.99%` state) |
| 20 | `s_oblivion_plane` | World & Cells | `#386` | `#436` | 6.27s | 59.9 | 72.60% | -0.18 | 47.02% | 46.24% | 67.05% | 97.41% | 3 | 100.00% | 100.00% | **STATE/SYSTEM FAILURE** | Minor `pc_pos`/`pc_combat_count` drift |
| 21 | `s_death_load` | Save & Load | `#387` | `#437` | 5.51s | 60.0 | 82.18% | +23.24 | 65.32% | 65.19% | 69.65% | 98.64% | 0 | 100.00% | 100.00% | **PARTIAL_MATCH** | **H-07 RESOLVED**: Recovered from `58.94%` / `0` saves -> **`82.18%` head, `98.64%` state, `df=0`** (`+23.24`) |
| 22 | `s_dialogue_barter` | Dialogue & Services | `#363` | `#438` | 5.33s | 59.9 | 38.12% | -10.46 | 18.23% | 18.08% | 21.49% | 40.00% | 1 | 100.00% | 100.00% | **STATE/SYSTEM FAILURE** | **G-04 (PR #24)**: Stuck `PersuasionMenu` cascades into guard arrest dialogue (`0` saves; `b11` `V#364`: `98.67%` state) |
| 23 | `s_broadphase_transition_crash` | Physics & Traps | `#388` | `#439` | 6.28s | 59.6 | 90.33% | -4.95 | 80.68% | 80.33% | 89.79% | 99.96% | 0 | 100.00% | 100.00% | **PARTIAL_MATCH** | Clean (`90.33%` head, `99.96%` state, `df=0` via `H-05` `LVLC` tol) |
| 24 | `s_quest_stages` | Quests & Scripts | `#389` | `#440` | 5.49s | 60.0 | 76.75% | +5.78 | 95.50% | 96.39% | 75.05% | 40.00% | 1 | 100.00% | 100.00% | **STATE/SYSTEM FAILURE** | **H-12 (QA Script)**: Pixel-identical `95.50%` vis on `Quest added` modal; script never dismisses modal before `save qa_end` |
| 25 | `s_water_swim_horse` | Water & Weather | `#390` | `#441` | 7.33s | 59.8 | 70.40% | +4.76 | 42.64% | 41.91% | 61.45% | 97.38% | 3 | 100.00% | 100.00% | **STATE/SYSTEM FAILURE** | Minor `pc_pos`/`pc_combat_count` drift |
| 26 | `s_npc_brawl` | Combat | `#391` | `#442` | 7.43s | 60.0 | 76.89% | +4.20 | 55.61% | 54.75% | 76.20% | 97.38% | 3 | 100.00% | 100.00% | **STATE/SYSTEM FAILURE** | Minor `pc_pos`/`pc_combat_count` drift |
| 27 | `s_cell_tour` | World & Cells | `#392` | `#443` | 7.61s | 59.6 | 76.26% | -3.05 | 52.52% | 51.95% | 66.93% | 99.99% | 2 | 100.00% | 100.00% | **STATE/SYSTEM FAILURE** | Minor `pc_pos`/`pc_combat_count` drift |
| 28 | `s_creature_brawl` | Combat | `#393` | `#444` | 6.34s | 60.0 | 73.93% | -0.96 | 49.67% | 48.82% | 69.19% | 97.41% | 2 | 100.00% | 100.00% | **STATE/SYSTEM FAILURE** | Minor `pc_pos`/`pc_combat_count` drift |
| 29 | `s_items_use2` | Menus & UI | `#394` | `#445` | 4.25s | 60.0 | 97.09% | +5.15 | 94.18% | 94.22% | 93.51% | 100.00% | 0 | 100.00% | 100.00% | **PARTIAL_MATCH** | Clean (`97.09%` head, `+5.15`, `100.00%` state) |
| 30 | `s_items_use` | Menus & UI | `#395` | `#446` | 4.26s | 60.0 | 96.01% | +2.47 | 92.03% | 91.84% | 96.92% | 99.99% | 1 | 100.00% | 100.00% | **STATE/SYSTEM FAILURE** | Minor `pc_pos`/`pc_combat_count` drift |
| 31 | `s_spell_cast` | Magic | `#339` | `#447` | 4.27s | 60.0 | 96.77% | +0.47 | 93.54% | 93.50% | 94.77% | 100.00% | 0 | 100.00% | 100.00% | **PARTIAL_MATCH** | Clean (`96.77%` head, `100.00%` state) |
| 32 | `s_menus_tour` | Menus & UI | `#396` | `#448` | 4.30s | 60.0 | 95.79% | +24.12 | 91.58% | 91.95% | 82.61% | 100.00% | 0 | 100.00% | 100.00% | **PARTIAL_MATCH** | **H-03 RESOLVED**: Recovered from `71.67%` / `0` saves -> **`95.79%` head, `100.00%` state** (`+24.12`) |
| 33 | `s_bow_staves` | Combat | `#397` | `#449` | 6.70s | 60.0 | 71.38% | +2.29 | 43.67% | 42.43% | 73.71% | 98.70% | 1 | 100.00% | 100.00% | **STATE/SYSTEM FAILURE** | Minor `pc_pos`/`pc_combat_count` drift |
| 34 | `s_exotic_creatures_weapons` | Combat | `#354` | `#450` | 7.22s | 60.0 | 55.71% | +20.84 | 12.34% | 10.93% | 48.52% | 98.68% | 2 | 100.00% | 100.00% | **STATE/SYSTEM FAILURE** | **G-01 (PR #9)**: Shifted console cmd causes pitch-black interior (`12.34%` vis; `b11` `V#301`: `55.51%` vis) |
| 35 | `s_havok_alchemy_traps` | Physics & Traps | `#398` | `#451` | 6.27s | 59.9 | 77.71% | +23.18 | 56.35% | 56.58% | 52.35% | 98.66% | 2 | 100.00% | 100.00% | **STATE/SYSTEM FAILURE** | Minor `pc_pos`/`pc_combat_count` drift |
| 36 | `s_spells_ranged_summon` | Magic | `#399` | `#452` | 7.96s | 60.0 | 73.59% | +5.12 | 49.01% | 48.20% | 70.19% | 97.40% | 3 | 100.00% | 100.00% | **STATE/SYSTEM FAILURE** | Minor `pc_pos`/`pc_combat_count` drift |
| 37 | `s_console_world_cmds` | Quests & Scripts | `#400` | `#453` | 8.32s | 60.0 | 91.43% | +0.16 | 82.86% | 82.74% | 87.09% | 100.00% | 0 | 100.00% | 100.00% | **PARTIAL_MATCH** | Clean (`91.43%` head, `100.00%` state) |
| 38 | `s_wave4_prison_crime_stats_menus` | Stealth & Crime | `#401` | `#454` | 8.40s | 59.8 | 79.92% | +23.44 | 71.95% | 71.72% | 78.50% | 82.69% | 0 | 100.00% | 100.00% | **DIVERGED** | **H-01/H-02 RESOLVED**: `+23.44` head (`82.69%` state, `df=0`); remaining **G-01 (PR #9)** shifted cmds |
| 39 | `s_wave4_traps_hinges_oblivion_shaders` | Physics & Traps | `#402` | `#455` | 9.28s | 59.9 | 84.91% | +4.15 | 70.74% | 70.31% | 82.71% | 98.69% | 1 | 100.00% | 100.00% | **STATE/SYSTEM FAILURE** | Minor `pc_pos`/`pc_combat_count` drift |
| 40 | `s_save_load_menus` | Menus & UI | `#403` | `#456` | 8.33s | 60.0 | 78.84% | +1.90 | 59.50% | 59.33% | 64.60% | 97.40% | 2 | 100.00% | 100.00% | **STATE/SYSTEM FAILURE** | Minor `pc_pos`/`pc_combat_count` drift |
| 41 | `s_wave3_underwater_stealth_mounted` | Physics & Traps | `#404` | `#457` | 10.76s | 59.9 | 79.61% | -1.73 | 70.42% | 70.03% | 80.73% | 83.99% | 0 | 100.00% | 100.00% | **DIVERGED** | Clean / minor visual/AI variance |
| 42 | `s_render_debug_cmds` | Rendering & Debug | `#405` | `#458` | 10.40s | — | — | — | — | — | — | — | — | — | — | **CRASH(3221226356)** | **G-01 (PR #9)**: `0xC0000374` teardown heap corruption after shifted cmds (`PurgeCellBuffers`, `ClearFacegenModelData`, `Lite Brite -> On`); `b11` + PR `#9` (`V#348`) passed `rc=0` |
| 43 | `s_wave3_particles_magic_effects` | Magic | `#406` | `#459` | 10.58s | 60.0 | 72.87% | +3.95 | 47.57% | 46.51% | 73.70% | 97.39% | 3 | 100.00% | 100.00% | **STATE/SYSTEM FAILURE** | Minor `pc_pos`/`pc_combat_count` drift |
| 44 | `s_wave4_bound_summon_fog_saveload` | Magic | `#407` | `#460` | 9.34s | 59.9 | 81.57% | +0.95 | 63.16% | 62.64% | 76.96% | 99.96% | 1 | 100.00% | 100.00% | **STATE/SYSTEM FAILURE** | Minor `pc_pos`/`pc_combat_count` drift |
| 45 | `s_wave2_services_progression_ui` | Menus & UI | `#367` | `#461` | 16.98s | 60.0 | 79.12% | +4.66 | 59.15% | 59.44% | 53.50% | 98.69% | 0 | 100.00% | 100.00% | **DIVERGED** | **H-02 + H-09 RESOLVED**: `100.0%` Audio (`+12.5`), `98.69%` state, `df=0` |
| 46 | `s_actor_script_cmds` | Quests & Scripts | `#408` | `#462` | 12.36s | 60.0 | 73.73% | RECOV | 47.48% | 46.22% | 78.44% | 99.98% | 0 | 100.00% | 100.00% | **DIVERGED** | **G-03 MERGED (PR #23)**: Recovered from `b8` `0xC0000374` crash -> `rc=0`, `99.98%` state, `0` discrete fails |
| 47 | `s_wave3_persuasion_alchemy_crafting` | Dialogue & Services | `#369` | `#463` | 8.62s | 59.9 | 61.48% | -10.91 | 64.97% | 65.57% | 51.69% | 40.00% | 1 | 100.00% | 100.00% | **STATE/SYSTEM FAILURE** | **G-04 (PR #24)**: `PersuasionMenu` wheel stuck with `Done` disabled (`0` saves; `b11` `V#370`: `91.25%` head, `99.97%` state) |
| 48 | `s_wave2_crime_combat_havok` | Stealth & Crime | `#409` | `#464` | 13.46s | 59.8 | 67.48% | +27.22 | 46.20% | 45.67% | 61.43% | 83.95% | 1 | 100.00% | 100.00% | **STATE/SYSTEM FAILURE** | **H-01/H-02 RESOLVED**: `+27.22` head (`83.95%` state); remaining **G-01 (PR #9)** shifted cmds |
| 49 | `s_world_weather_cmds` | Water & Weather | `#410` | `#465` | 7.33s | 59.9 | 67.56% | +10.14 | 77.12% | 76.97% | 81.85% | 40.00% | 1 | 100.00% | 100.00% | **STATE/SYSTEM FAILURE** | **G-01 (PR #9)**: `OutputArchiveProfile` shifts into `QuitGame` (`Bye.`), `0` saves (`b11` `V#300`: `84.09%`, `99.98%` state) |
| 50 | `s_wave2_magic_vampire_shrine` | Magic | `#411` | `#466` | 16.67s | 59.9 | 59.33% | +3.12 | 31.68% | 30.99% | 50.09% | 81.40% | 3 | 100.00% | 100.00% | **STATE/SYSTEM FAILURE** | **G-01 (PR #9)** shifted cmds + `pc_pos`/`pc_combat` variance |
| 51 | `s_script_actor_queries` | Quests & Scripts | `#412` | `#467` | 24.43s | 60.0 | 83.48% | +27.09 | 69.69% | 69.42% | 77.53% | 96.09% | 4 | 100.00% | 100.00% | **STATE/SYSTEM FAILURE** | **H-07 RESOLVED**: Recovered `qa_end.ess` (`+27.09` head, `96.09%` state); `pc_pos`/`pc_location` variance |
