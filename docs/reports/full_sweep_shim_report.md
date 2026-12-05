# Full 50-Scenario `--shim` Parity Sweep Report (`new-coke/viblivion` `main` @ `decd1bf`)

- **Date:** 2026-12-05
- **Tested Target:** `new-coke/viblivion` upstream `main` commit `decd1bf28e3f56cd073a94c532f0bdba938e2383` (`build_id = 4`, label `main-decd1bf`, 64-bit Vulkan build)
- **Baseline Oracle:** Retail `Oblivion.exe` v1.2.0416 (`640x480` windowed, `state_every=1`) across all **50 confirmed scenarios**
- **Harness Mode:** Optional `vib_sdl2_shim.dll` virtual-clock proxy (`--shim`, `60 Hz` virtual FPS unless configured via `--shim-fps`)
- **Sweep Outputs:** [sweep_main_shim_report.json](file:///E:/ViblivionQA/logs/sweep_main_shim_report.json), [sweep_main_shim_fixed11.json](file:///E:/ViblivionQA/logs/sweep_main_shim_fixed11.json), [sweep_main_shim_crashes2.json](file:///E:/ViblivionQA/logs/sweep_main_shim_crashes2.json), [sweep_main_shim_saveload2.json](file:///E:/ViblivionQA/logs/sweep_main_shim_saveload2.json), [pilot_main_shim_report.json](file:///E:/ViblivionQA/logs/pilot_main_shim_report.json)

---

## 1. Executive Summary

### What Was Built, Integrated & Verified
The 64-bit `SDL2.dll` proxy shim ([vib_sdl2_shim.cpp](file:///C:/Users/mschon/repos/viblivion-qa/tools/vib_shim/vib_sdl2_shim.cpp), compiled via [build_shim.py](file:///C:/Users/mschon/repos/viblivion-qa/tools/vib_shim/build_shim.py) into `tools/vib_shim/out/vib_sdl2_shim.dll`, 211,456 bytes, 845 forwarded exports) is now integrated as an **optional** mode (`tier0` default unchanged vs `shim`) across the CLI (`--shim`, `--shim-fps <1..1000>`, and `vibqa sweep`), worker, REST API, WebUI (`Shim 60Hz`), and `vibqa doctor` (`sdl2_proxy_shim`). All 42 unit/API tests (`pytest -q`) and lint checks (`ruff check src tests`) pass.

### 50-Scenario Sweep Results (`build_id = 4`, `main-decd1bf`, `shim_60hz`)
Every confirmed scenario (`50/50`) completed both a Retail Golden capture (sum wall time `14,629.8s` / `243.8 min` sequentially) and a `viblivion --shim` run (sum wall time `272.25s` / `4.54 min` total — **~54x faster execution** at `59.6–60.1` virtual FPS, with **0 host contamination**):

| Verdict | Count | Scenarios / Notes |
| --- | ---: | --- |
| **NEAR_MATCH** | **1** | `s_walk` (`97.84%` headline, `95.69%` visual, `100.0%` state) |
| **PARTIAL_MATCH** | **14** | `s_keep_leyawiin` (`98.60%`), `s_look_around` (`98.30%`), `s_spell_cast` (`96.02%`), `s_items_use` (`95.37%`), `s_console_world_cmds` (`93.79%`), `s_menus_tabs` (`93.25%`), `s_console_menu_race` (`93.13%`), `s_spawn_guard_fp` (`91.41%`), `s_city_chorrol` (`85.91%`), `s_strafe` (`84.52%`), `s_shop_wait` (`84.32%`), `s_wolf_death` (`84.18%`), `s_fight` (`84.03%`), `s_wave4_bound_summon_fog_saveload` (`80.02%`) |
| **DIVERGED** | **2** | `s_wave3_persuasion_alchemy_crafting` (`72.63%`, `0` saves), `s_bow_staves` (`68.14%`, `pc_pos` drift) |
| **STATE/SYSTEM FAILURE** | **30** | `19` with 1 discrete `.ess` fail, `4` with 2 discrete fails, `7` with 3 discrete fails (includes `9` harness/PR #9-blocked missing saves, `6` combat/`pc_pos`/count drifts, and `15` clean-sim runs tripped by Player `ACHR` byte-size / dynamic-ref / `INFO` flag deltas) |
| **CRASH** | **3** | **2× `0xC0000005` Access Violation** (`s_render_debug_cmds`, `s_save_load_menus`) + **1× `0xC0000374` Heap Corruption** on exit (`s_actor_script_cmds`) |

Across the **47 non-crashing scored scenarios**, aggregate means were:
- **Headline:** `74.27%`
- **Visual:** `60.21%` (Scene `60.03%`, HUD `65.34%`)
- **State & Memory:** `83.34%`
- **Audio & Config:** `100.00%` (`0` audio failures, `0` renderer config diffs)
- **Stability & RHI:** `100.00%` (`0` RHI errors, `0` Vulkan validation errors across all completed runs)

### Top Actionable Findings for Tomorrow (Priority Order)
1. **Three 100%-Deterministic Crashes (P0 — New):**
   - `s_save_load_menus` (`#135`, `#143`): **`0xC0000005` Access Violation** after `player.kill` + `F5` quicksave / Death reload confirmation (`9–10/12` shots).
   - `s_render_debug_cmds` (`#120`, `#141`): **`0xC0000005` Access Violation** mid-run (`9/10` shots) immediately after `ToggleCharControllerShape`, compounded by **PR `#9`'s** shifted console dispatch leaving `ToggleRefractionDebug` active.
   - `s_actor_script_cmds` (`#124`, `#142`): **`0xC0000374` Heap Corruption** during process teardown after `quit` (all `9/9` shots and `qa_end.ess` completed first).
2. **Console Command Table Off-by-One Shift (P0/P1 — Open PR `#9`):** Deleting `PurgeCellBuffers` under `#if OBLIVION_VERSION < OBLIVION_1_1_425` with `CONSOLE_OP_SHIFT = 1` shifts every console command `>= 0x157` in `scriptConsole[]` (`TESScriptFunctions.cpp:12100-12149`) — e.g., `OutputArchiveProfile` invokes **`QuitGame` (`"Bye."`)**, abruptly aborting `s_world_weather_cmds` at frame `1,272`; `tlb` invokes `RunMemoryPass`; `SetDebugText` (`sdt`) invokes `ToggleLiteBrite`.
3. **Player `ACHR` (`0x00000014`) Save Serialization Size Mismatch + Minor Ref Deltas (P1 — New / Investigated):** Even in scenarios with `100.0%` player stat/position/inventory parity (`s_items_use2`, `s_guard_arrest_jail`), `0x00000014` differs by ~6–74 serialized bytes, triggering `.ess` hard-gate failures alongside dynamic `0xFFxxxxxx` ref count (+/- 1–2) and `INFO`/`ACHR` flag deltas in exterior/NPC scenes (`s_door_exit`, `s_cell_tour`, `s_inn_roxey`, `s_quest_stages`).
4. **Menu Backdrop Alpha Bleed & Local Map Grey Square Glitch (P2 — New):** Directly visible in `s_menus_tabs` ([vib_f01620.png](file:///E:/ViblivionQA/artifacts/vib_run_41/vib_f01620.png) vs [retail_f01620.png](file:///E:/ViblivionQA/golden/s_menus_tabs/run_36/retail_f01620.png)): 3D world geometry bleeds behind menus instead of opaque backdrop, and the Local Map shows a small grey/blurry player tile instead of clean parchment.
5. **Exterior HDR/Dusk Exposure, Sky Glare & Bloom Blowout (P2 — New):** Vivid saturation/exposure divergence on outdoor skies, foliage shadows, stone ruins, and Oblivion plane pillars (`s_door_exit`, `s_cell_tour`, `s_coast_fort`, `s_oblivion_plane`).
6. **Creature/Combat Hitbox & AI Position Divergence (P1/P2 — Partially Open PR `#20`):** Significant combat outcome/position divergence in `s_exotic_creatures_weapons` (Retail died at `f5242`, `viblivion` survived at >50% HP), `s_bow_staves`, `s_fight`, `s_cave_crackedwood`, `s_npc_brawl`, `s_creature_brawl`, `s_wave3_particles_magic_effects` (`z = 0.9 vs 104.9`).
7. **Mid-Sweep Harness Fix Impact:** Diagnosed & fixed an over-exclusion bug in `build_shim_frame_lookup` ([state_diff.py](file:///C:/Users/mschon/repos/viblivion-qa/src/vibqa/compare/state_diff.py)) that collapsed multi-frame menu clicks when a console command opened a menu (`showracemenu`, `BookMenu`, `ClassMenu`). Re-running the 11 affected scenarios recovered `s_console_menu_race` (`40% -> 100%` state), `s_items_use` (`40% -> 100%` state, `31.69% -> 90.73%` visual), `s_items_use2` (`40% -> 100%` state), `s_wave2_services_progression_ui` (`32% -> 98.5%` state), and surfaced the deterministic `s_save_load_menus` crash.

---

## 2. QA Proxy Shim Integration & Verification Summary

### Integrated Architecture & Modified Files (`viblivion-qa`)
- **Proxy Shim C++ & Builder:**
  - [tools/vib_shim/vib_sdl2_shim.cpp](file:///C:/Users/mschon/repos/viblivion-qa/tools/vib_shim/vib_sdl2_shim.cpp) — Added configurable `VIBQA_SHIM_FPS` (`1..1000`, default `60`) to `VirtualQpcForFrame` / `VirtualTickForFrame` alongside `VIBQA_SHIM_ENABLED`, `vkQueuePresentKHR` frame-boundary stepping, IAT hooks on `QueryPerformanceCounter`/`GetTickCount`/`GetTickCount64`, and focus/input suppression.
  - [tools/vib_shim/build_shim.py](file:///C:/Users/mschon/repos/viblivion-qa/tools/vib_shim/build_shim.py) & [tools/vib_shim/sdl2_exports.def](file:///C:/Users/mschon/repos/vib_shim/sdl2_exports.def) — Compiles 64-bit proxy DLL with 845 forwarded exports (`tools/vib_shim/out/` ignored in [.gitignore](file:///C:/Users/mschon/repos/viblivion-qa/.gitignore)).
- **Runner, Frame Lookup & Comparator:**
  - [src/vibqa/runners/viblivion_runner.py](file:///C:/Users/mschon/repos/viblivion-qa/src/vibqa/runners/viblivion_runner.py) — Optional `harness_mode="shim"` + `shim_fps`, sandbox deployment renaming `SDL2.dll -> SDL2_real.dll`, raw console/menu parser (`_parse_raw_script_events`, `_find_console_block_indices`), `face <formID>` -> `Heading <deg>` via Retail `FACE` logs, popup-click filtering, and `VIBQA_EXIT_FRAME`.
  - [src/vibqa/compare/state_diff.py](file:///C:/Users/mschon/repos/viblivion-qa/src/vibqa/compare/state_diff.py) — `build_shim_frame_lookup` maps Retail frames to virtual shim frames, excluding only console typing spans, injected `save qa_*` pauses, and cell-changing load screens while preserving 1:1 interactive menu timing.
  - [src/vibqa/compare/orchestrator.py](file:///C:/Users/mschon/repos/viblivion-qa/src/vibqa/compare/orchestrator.py) — Enables unpaused 60 Hz continuous state alignment for `shim_virtual_*` profiles.
- **CLI, Config, DB, Doctor, WebUI & Tests:**
  - [src/vibqa/cli.py](file:///C:/Users/mschon/repos/viblivion-qa/src/vibqa/cli.py) — Added `--shim`, `--shim-fps`, and full `vibqa sweep` command with bounded parallel Retail capture (`--parallel-retail 1..3`), dynamic timeouts, `--resume`, and atomic JSON reporting.
  - [src/vibqa/config.py](file:///C:/Users/mschon/repos/viblivion-qa/src/vibqa/config.py), [src/vibqa/db.py](file:///C:/Users/mschon/repos/viblivion-qa/src/vibqa/db.py), [src/vibqa/doctor.py](file:///C:/Users/mschon/repos/viblivion-qa/src/vibqa/doctor.py), [src/vibqa/worker.py](file:///C:/Users/mschon/repos/viblivion-qa/src/vibqa/worker.py), [src/vibqa/web/app.py](file:///C:/Users/mschon/repos/viblivion-qa/src/vibqa/web/app.py), [api.js](file:///C:/Users/mschon/repos/viblivion-qa/src/vibqa/web/static/api.js), [live.js](file:///C:/Users/mschon/repos/viblivion-qa/src/vibqa/web/static/views/live.js), [scenarios.js](file:///C:/Users/mschon/repos/viblivion-qa/src/vibqa/web/static/views/scenarios.js), [compare.js](file:///C:/Users/mschon/repos/viblivion-qa/src/vibqa/web/static/views/compare.js)
  - [tests/test_runners.py](file:///C:/Users/mschon/repos/viblivion-qa/tests/test_runners.py), [tests/test_web_api.py](file:///C:/Users/mschon/repos/viblivion-qa/tests/test_web_api.py)

### Optionality & FPS Control Verification (`build_id = 4`, `s_look_around` vs Retail `#9`)
| Run ID | Mode / Profile | Shim Active? | Target FPS | Observed `avg_fps` | Wall Time | Visual % | State % | Headline % |
| --- | --- | --- | --- | ---: | ---: | ---: | ---: | ---: |
| `#31` | Default `tier0` (`--no-shim`) | **No** (no `shim.log`) | Unlocked | `820.5` | `22.50s` | `90.72%` | `100.00%` | `95.36%` |
| `#32` | CLI `--shim` (`shim_60hz`) | **Yes** (`fps=60`) | `60` | `60.0` | `4.35s` | `95.81%` | `100.00%` | `97.91%` |
| `#33` | WebUI Job `#17` (`harness_mode="shim"`) | **Yes** (`fps=60`) | `60` | `60.0` | `4.37s` | `96.60%` | `100.00%` | `98.30%` |
| `#43` | CLI `--shim --shim-fps 120` | **Yes** (`fps=120`) | `120` | `120.0` | `5.36s` | — *(run-only)* | — | — |

### 50-Run Shim Reliability Telemetry
- **IAT Hook Attach (`QPC=1 GTC=1 GTC64=1`):** `50 / 50` runs (`100%`)
- **Vulkan Present Hook (`vkQueuePresentKHR`):** `50 / 50` runs (`100%`)
- **World-Entry Anchor Detected:** `50 / 50` runs (`100%`)
- **Virtual FPS Tightness (47 completed runs):** `59.6 – 60.1` `avg_fps`
- **Event Delivery:** `2,158 / 2,167` events across `50` runs (`47/47` non-aborted runs achieved `100%` delivery; the `9` undelivered events came exclusively from `s_render_debug_cmds` crash (`4/7`), `s_world_weather_cmds` early `QuitGame` (`7/10`), and `s_save_load_menus` crash before trailing post-death events (`103/106` or `94/106` prior))
- **Host Isolation (`host_changed`):** `0 / 50` runs modified host files (`[]` everywhere)

---

## 3. Full 50-Scenario Scoreboard

Ordered by `exit_frame` (sweep execution order). All runs use `build_id = 4` (`main-decd1bf`) in `shim_60hz` mode.

| # | Scenario | Subsystem | Retail | Vib | R Wall | V Wall | FPS | Head% | Vis% | Scn% | Hud% | State% | DF | Aud% | Stb% | HG | Verdict | Primary Finding / Tag |
| --: | --- | --- | --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | --: | ---: | ---: | :-: | --- | --- |
| 1 | `s_spawn_guard_fp` | World & Cells | `#44` | `#86` | 79.1s | 3.29s | 60.0 | 91.41% | 82.83% | 83.83% | 58.97% | 100.00% | 0 | 100% | 100% | NO | **PARTIAL_MATCH** | Exterior/interior lighting, grass & HUD tint |
| 2 | `s_walk` | World & Cells | `#34` | `#38` | 89.3s | 3.23s | 60.0 | 97.84% | 95.69% | 95.71% | 95.66% | 100.00% | 0 | 100% | 100% | NO | **NEAR_MATCH** | Minor lighting & 1px HUD clip |
| 3 | `s_strafe` | World & Cells | `#45` | `#87` | 98.5s | 3.34s | 60.0 | 84.52% | 69.94% | 69.34% | 83.51% | 98.72% | 0 | 100% | 100% | NO | **PARTIAL_MATCH** | Strafe pos delta + lighting/HUD |
| 4 | `s_console_menu_race` | Menus & UI | `#46` | `#130` | 165.4s | 4.40s | 60.0 | 93.13% | 86.27% | 86.47% | 82.02% | 100.00% | 0 | 100% | 100% | NO | **PARTIAL_MATCH** | UI backdrop/tint + minor lighting |
| 5 | `s_door_exit` | World & Cells | `#35` | `#40` | 241.7s | 4.47s | 59.8 | 82.31% | 64.62% | 64.23% | 75.07% | 99.99% | 1 | 100% | 100% | YES | **STATE/SYSTEM FAILURE** | dynref 163 vs 164; `0x00185FE1` flags |
| 6 | `s_look_around` | World & Cells | `#9` | `#33` | 129.1s | 4.37s | 60.0 | 98.30% | 96.60% | 96.65% | 95.53% | 100.00% | 0 | 100% | 100% | NO | **PARTIAL_MATCH** | Minor shadow/HUD edge diff |
| 7 | `s_wolf_death` | Combat | `#47` | `#89` | 181.8s | 3.33s | 60.0 | 84.18% | 68.38% | 68.53% | 65.63% | 99.98% | 0 | 100% | 100% | NO | **PARTIAL_MATCH** | Combat/AI pos drift + lighting/HUD |
| 8 | `s_menus_tabs` | Menus & UI | `#36` | `#41` | 98.5s | 3.23s | 60.0 | 93.25% | 86.49% | 86.46% | 87.59% | 100.00% | 0 | 100% | 100% | NO | **PARTIAL_MATCH** | Local map grey tile + menu backdrop bleed |
| 9 | `s_fight` | Combat | `#48` | `#90` | 199.4s | 3.30s | 60.0 | 84.03% | 74.56% | 75.01% | 64.98% | 90.72% | 0 | 100% | 100% | NO | **PARTIAL_MATCH** | Combat/AI pos drift (`32u`) + lighting/HUD |
| 10 | `s_guard_arrest_resist` | Stealth & Crime | `#49` | `#91` | 206.6s | 3.32s | 60.0 | 57.84% | 57.68% | 58.49% | 38.66% | 40.00% | 1 | 100% | 100% | YES | **STATE/SYSTEM FAILURE** | In active guard combat/dialogue -> no `qa_end` |
| 11 | `s_lockpick_sneak` | Stealth & Crime | `#50` | `#92` | 77.3s | 3.11s | 59.9 | 56.11% | 59.81% | 60.47% | 44.67% | 32.00% | 1 | 100% | 100% | YES | **STATE/SYSTEM FAILURE** | `LockpickMenu` stuck open -> no `qa_end` |
| 12 | `s_guard_arrest_jail` | Stealth & Crime | `#51` | `#93` | 230.3s | 4.69s | 59.9 | 76.30% | 52.60% | 53.31% | 36.09% | 100.00% | 1 | 100% | 100% | YES | **STATE/SYSTEM FAILURE** | Player `ACHR` serialized size (`3051` vs `3045`) |
| 13 | `s_inn_roxey` | World & Cells | `#52` | `#94` | 172.3s | 5.22s | 59.9 | 81.74% | 63.53% | 62.75% | 82.40% | 99.93% | 1 | 100% | 100% | YES | **STATE/SYSTEM FAILURE** | `flag_diffs=5`; `INFO`/ref diffs; Player `ACHR` |
| 14 | `s_cave_crackedwood` | World & Cells | `#53` | `#95` | 131.5s | 6.27s | 59.9 | 84.39% | 70.59% | 70.14% | 82.66% | 97.41% | 3 | 100% | 100% | YES | **STATE/SYSTEM FAILURE** | `pc_combat_count` (`5`v`4`); `pc_pos`; dynref `164`v`163` |
| 15 | `s_shop_wait` | Dialogue & Services | `#54` | `#96` | 135.5s | 4.44s | 59.9 | 84.32% | 68.64% | 69.05% | 59.42% | 99.99% | 0 | 100% | 100% | NO | **PARTIAL_MATCH** | Interior Wait/NPC & lighting/HUD tint |
| 16 | `s_keep_leyawiin` | World & Cells | `#55` | `#97` | 170.1s | 6.28s | 59.8 | 98.60% | 97.21% | 97.36% | 93.92% | 100.00% | 0 | 100% | 100% | NO | **PARTIAL_MATCH** | High parity; minor interior shadow/HUD |
| 17 | `s_coast_fort` | Water & Weather | `#56` | `#98` | 354.6s | 6.22s | 59.9 | 66.21% | 33.33% | 31.92% | 66.19% | 98.70% | 1 | 100% | 100% | YES | **STATE/SYSTEM FAILURE** | `pc_pos` (`~316u`); dynref `175`v`174`; exterior HDR |
| 18 | `s_swamp_telepe` | Water & Weather | `#57` | `#99` | 337.4s | 5.14s | 59.9 | 74.66% | 50.22% | 49.14% | 76.60% | 98.70% | 3 | 100% | 100% | YES | **STATE/SYSTEM FAILURE** | `pc_combat_count` (`0`v`1`); dynref `166`v`167`; Player `ACHR` |
| 19 | `s_city_chorrol` | World & Cells | `#58` | `#100` | 233.3s | 6.26s | 59.8 | 85.91% | 71.83% | 71.29% | 84.97% | 99.99% | 0 | 100% | 100% | NO | **PARTIAL_MATCH** | Exterior HDR/lighting & HUD tint |
| 20 | `s_oblivion_plane` | World & Cells | `#59` | `#101` | 284.8s | 6.27s | 59.9 | 65.82% | 33.45% | 32.46% | 59.16% | 97.42% | 3 | 100% | 100% | YES | **STATE/SYSTEM FAILURE** | `pc_combat_count` (`2`v`1`), `pc_pos`, dynref `169`v`168`; pillar bloom |
| 21 | `s_death_load` | Save & Load | `#60` | `#102` | 168.5s | 4.32s | 60.0 | 61.69% | 65.38% | 66.13% | 49.37% | 40.00% | 1 | 100% | 100% | YES | **STATE/SYSTEM FAILURE** | Tutorial low-health popup open -> no `qa_end` |
| 22 | `s_dialogue_barter` | Dialogue & Services | `#37` | `#42` | 224.1s | 5.29s | 59.9 | 34.14% | 21.49% | 21.38% | 23.53% | 24.00% | 1 | 100% | 100% | YES | **STATE/SYSTEM FAILURE** | Harness: static `Heading` misses moving NPC |
| 23 | `s_quest_stages` | Quests & Scripts | `#20` | `#103` | 213.2s | 3.42s | 60.1 | 67.98% | 35.96% | 36.08% | 32.72% | 99.99% | 2 | 100% | 100% | YES | **STATE/SYSTEM FAILURE** | Player `ACHR` + Quest `0x31B77` + 5 Actor flag diffs |
| 24 | `s_water_swim_horse` | Water & Weather | `#61` | `#104` | 306.1s | 6.27s | 59.7 | 68.86% | 44.23% | 43.54% | 61.54% | 90.69% | 1 | 100% | 100% | YES | **STATE/SYSTEM FAILURE** | `pc_pos` drift (`1,179u`); `dynref` `166`v`167`; Harness `prid` |
| 25 | `s_npc_brawl` | Combat | `#62` | `#105` | 255.0s | 5.24s | 60.0 | 83.37% | 68.57% | 68.02% | 80.98% | 97.38% | 3 | 100% | 100% | YES | **STATE/SYSTEM FAILURE** | `pc_combat_count` (`1`v`0`), `pc_pos`, dynref `173`v`171`; Player `ACHR` |
| 26 | `s_cell_tour` | World & Cells | `#16` | `#39` | 497.1s | 7.50s | 59.6 | 79.93% | 59.87% | 59.99% | 57.20% | 99.99% | 2 | 100% | 100% | YES | **STATE/SYSTEM FAILURE** | dynref `173`v`172` (`qa_wild`, `qa_end`); `Wilderness02` HDR |
| 27 | `s_creature_brawl` | Combat | `#63` | `#106` | 266.7s | 4.24s | 60.0 | 77.61% | 57.03% | 56.22% | 75.77% | 97.41% | 3 | 100% | 100% | YES | **STATE/SYSTEM FAILURE** | `pc_combat_count` (`4`v`3`), `pc_pos`, dynref `171`v`173`; Player `ACHR` |
| 28 | `s_items_use2` | Menus & UI | `#64` | `#133` | 146.9s | 3.17s | 60.0 | 92.30% | 84.59% | 84.54% | 86.31% | 100.00% | 1 | 100% | 100% | YES | **STATE/SYSTEM FAILURE** | Player `ACHR` serialized size (`3213` vs `3269`) |
| 29 | `s_items_use` | Menus & UI | `#65` | `#132` | 135.8s | 3.05s | 60.0 | 95.37% | 90.73% | 90.57% | 94.45% | 100.00% | 0 | 100% | 100% | NO | **PARTIAL_MATCH** | Fixed after lookup fix (`40% -> 100%` state) |
| 30 | `s_spell_cast` | Magic | `#14` | `#109` | 160.3s | 3.22s | 60.0 | 96.02% | 92.04% | 92.07% | 91.43% | 100.00% | 0 | 100% | 100% | NO | **PARTIAL_MATCH** | Minor HUD & spell/lighting tint (PR `#18`?) |
| 31 | `s_menus_tour` | Menus & UI | `#66` | `#134` | 151.1s | 4.48s | 60.0 | 63.35% | 68.71% | 69.26% | 56.10% | 40.00% | 1 | 100% | 100% | YES | **STATE/SYSTEM FAILURE** | `GameplayMenu` left open -> no `qa_end` |
| 32 | `s_bow_staves` | Combat | `#67` | `#111` | 388.3s | 4.37s | 60.0 | 68.14% | 37.19% | 36.02% | 65.73% | 98.70% | 0 | 100% | 100% | NO | **DIVERGED** | `pc_pos` drift + Spider Daedra combat visual (PR `#20`?) |
| 33 | `s_exotic_creatures_weapons` | Combat | `#68` | `#112` | 157.9s | 5.17s | 59.9 | 34.67% | 11.35% | 9.95% | 47.19% | 40.00% | 1 | 100% | 100% | YES | **STATE/SYSTEM FAILURE** | Retail died before `qa_end`, Vib lived (PR `#20`? + PR `#9` `tlb`) |
| 34 | `s_havok_alchemy_traps` | Physics & Traps | `#69` | `#131` | 156.9s | 5.29s | 59.8 | 54.44% | 50.87% | 51.47% | 37.46% | 40.00% | 1 | 100% | 100% | YES | **STATE/SYSTEM FAILURE** | PR `#9` `tlb->rmp` + Harness `prid` + no `qa_end` |
| 35 | `s_spells_ranged_summon` | Magic | `#70` | `#114` | 536.9s | 4.66s | 60.0 | 68.50% | 37.92% | 36.83% | 64.06% | 98.70% | 2 | 100% | 100% | YES | **STATE/SYSTEM FAILURE** | `pc_pos` drift + dynref `166`v`165` |
| 36 | `s_console_world_cmds` | Quests & Scripts | `#71` | `#115` | 442.0s | 4.15s | 59.8 | 93.79% | 87.80% | 87.88% | 87.42% | 99.69% | 0 | 100% | 100% | NO | **PARTIAL_MATCH** | High state parity; world/weather cmd visuals |
| 37 | `s_wave4_prison_crime_stats_menus` | Stealth & Crime | `#72` | `#140` | 275.8s | 6.28s | 59.7 | 50.97% | 55.14% | 55.24% | 54.16% | 24.00% | 1 | 100% | 100% | YES | **STATE/SYSTEM FAILURE** | Jail Tutorial popup open + Harness `prid` + PR `#9` `tlb` |
| 38 | `s_wave4_traps_hinges_oblivion_shaders` | Physics & Traps | `#73` | `#117` | 282.1s | 6.23s | 59.7 | 83.29% | 67.51% | 67.29% | 74.59% | 98.68% | 1 | 100% | 100% | YES | **STATE/SYSTEM FAILURE** | `pc_pos` drift; PR `#9` `tlb`/`strf`; Harness `prid` |
| 39 | `s_save_load_menus` | Menus & UI | `#74` | `#143` | 210.4s | 6.30s | — | — | — | — | — | — | — | — | — | YES | **CRASH (`rc=3221225477`)** | **P0 `0xC0000005` crash** (`player.kill` + `F5`/reload; PR `#9` `sdt`/`tlb`/`rmp`) |
| 40 | `s_wave3_underwater_stealth_mounted` | Physics & Traps | `#75` | `#139` | 557.7s | 8.58s | 59.8 | 80.91% | 62.85% | 62.43% | 73.84% | 98.54% | 1 | 100% | 100% | YES | **STATE/SYSTEM FAILURE** | Extra `CELL 0x7BA3`, missing `ACRE 0x4E28F`, dynref `161`v`162` |
| 41 | `s_render_debug_cmds` | Rendering & Debug | `#76` | `#141` | 505.3s | 5.27s | — | — | — | — | — | — | — | — | — | YES | **CRASH (`rc=3221225477`)** | **P0 `0xC0000005` crash** after `ToggleCharControllerShape` + PR `#9` |
| 42 | `s_wave3_particles_magic_effects` | Magic | `#77` | `#121` | 555.2s | 6.42s | 59.9 | 69.57% | 46.56% | 45.65% | 69.00% | 89.40% | 3 | 100% | 100% | YES | **STATE/SYSTEM FAILURE** | `pc_pos` `z=0.9`v`104.9`; `pc_combat_count` `3`v`1`; shader halo |
| 43 | `s_wave4_bound_summon_fog_saveload` | Magic | `#78` | `#122` | 341.1s | 6.25s | 59.8 | 80.02% | 60.08% | 59.55% | 74.10% | 99.95% | 0 | 100% | 100% | NO | **PARTIAL_MATCH** | High state parity (`99.95%`); bound/summon shader diffs (PR `#18`?) |
| 44 | `s_wave2_services_progression_ui` | Menus & UI | `#79` | `#137` | 223.7s | 16.73s | 59.9 | 69.88% | 40.80% | 41.09% | 34.97% | 98.50% | 3 | 100% | 100% | YES | **STATE/SYSTEM FAILURE** | `pc_pos` (`140u`), `flag_diffs=9`, Harness `prid` + PR `#9` `tlb` |
| 45 | `s_actor_script_cmds` | Quests & Scripts | `#80` | `#142` | 655.2s | 5.29s | — | — | — | — | — | — | — | — | — | YES | **CRASH (`rc=3221226356`)** | **P0 `0xC0000374` Heap Corruption** on teardown after `quit` |
| 46 | `s_wave3_persuasion_alchemy_crafting` | Dialogue & Services | `#81` | `#138` | 414.6s | 9.60s | 59.9 | 72.63% | 45.26% | 45.70% | 35.77% | 100.00% | 0 | 100% | 100% | NO | **DIVERGED** | `0` saves (TrainingMenu open on both R&V at diff phases); PR `#15`? |
| 47 | `s_wave2_crime_combat_havok` | Stealth & Crime | `#82` | `#126` | 486.0s | 9.35s | 59.6 | 62.57% | 36.38% | 35.87% | 51.65% | 83.95% | 2 | 100% | 100% | YES | **STATE/SYSTEM FAILURE** | `posD=7850u`, `flag_diffs=7`, Player `ACHR`, Harness `prid`, PR `#9` `tlb` |
| 48 | `s_world_weather_cmds` | Water & Weather | `#83` | `#127` | 672.5s | 4.17s | 59.8 | 56.59% | 55.18% | 54.77% | 66.88% | 40.00% | 1 | 100% | 100% | YES | **STATE/SYSTEM FAILURE** | **PR `#9`** shifted `OutputArchiveProfile` -> `QuitGame` (`Bye.`) |
| 49 | `s_wave2_magic_vampire_shrine` | Magic | `#84` | `#136` | 520.2s | 11.52s | 59.8 | 35.46% | 24.12% | 23.66% | 37.52% | 24.00% | 1 | 100% | 100% | YES | **STATE/SYSTEM FAILURE** | Skingrad Guard arrest cutscene at end; Harness `prid` + PR `#9` `tlb` |
| 50 | `s_script_actor_queries` | Quests & Scripts | `#85` | `#129` | 1106.6s | 6.24s | 59.9 | 47.99% | 37.98% | 37.43% | 53.43% | 40.00% | 1 | 100% | 100% | YES | **STATE/SYSTEM FAILURE** | Overencumbered Tutorial popup open (`vib_f16258.png`) |

---

## 4. Discovered `viblivion` Issues (Grouped P0 / P1 / P2 / P3)

> **Upstream Baseline Context:** Tested `decd1bf` (`build_id = 4`) already contains merged PRs `#1, #3, #4, #5, #6, #10, #11`. Open PRs `#9, #15, #18, #19, #20, #21` were **not** merged in `decd1bf`. Each issue below is explicitly tagged as **`NEW`** or mapped to its corresponding open PR.

### P0 — Crashes & Abrupt Process Terminations

#### P0-1: `0xC0000005` Access Violation in `s_save_load_menus` (`NEW`)
- **Affected Runs:** `#135` (`shots=9/12`, `rc=3221225477`), `#143` (`shots=10/12`, `rc=3221225477`) vs Retail `#74` (`210.4s`, `qa_end.ess` ok).
- **Evidence:** Only surfaced *after* fixing `build_shim_frame_lookup` so the menu/load clicks executed with proper inter-frame timing. In `#143`, `player.kill` executed (`+39.62s`), `vib_f05789.png` (`+41.30s`) shows `"Quicksaving..."` mid-death fadeout alongside an active `"Black Bear"` HUD target, and the crash occurs during the death reload menu clicks (`rel=2768..2827`). Note that `#135`/`#143` also hit shifted `sdt 0..19` / `RunMemoryPass 1` / `tlb` via **PR `#9`** earlier in the script (`FPS 60 (Type 0)` in `vib_f05476.png`).
- **Next Investigation:** Reproduce interactively / under debugger around `player.kill` + `F5` quicksave + Death Load prompt confirmation both with and without PR `#9` applied.

#### P0-2: `0xC0000005` Access Violation in `s_render_debug_cmds` (`NEW` crash triggered alongside `Open PR #9`)
- **Affected Runs:** `#120` (`shots=9/10`, `rc=3221225477`), `#141` (`shots=9/10`, `rc=3221225477`) vs Retail `#76`.
- **Evidence:** `Harness.log` stops deterministically right after executing `ToggleCharControllerShape` twice (`414717.603`, `414717.619`), immediately before `SetGameSetting fJumpHeightMin 64`. Because of the PR `#9` console table shift (`scriptConsole[eOutput - 0x100]` in `TESScriptCompiler.cpp:1699`), `SetTargetRefractionFire` invokes `ToggleRefractionDebug` **once** (instead of the balanced `ON/OFF` pair in `ToggleRefractionDebug`), leaving refraction debug mode active while `ToggleRefractionDebug` calls `ToggleCharControllerShape` and `ToggleCharControllerShape` calls `ShowHeadTrackTarget`.
- **Next Investigation:** Re-test `s_render_debug_cmds` on top of PR `#9` and isolate whether the underlying `0xC0000005` is solely unbalanced `ToggleRefractionDebug` / debug render target state or also an exception inside `SetGameSetting` / `ToggleCharControllerShapeFunction`.

#### P0-3: `0xC0000374` Heap Corruption on Teardown in `s_actor_script_cmds` (`NEW`)
- **Affected Runs:** `#124` (`shots=9/9`, `qa_end.ess` saved, `rc=3221226356`), `#142` (`shots=9/9`, `qa_end.ess` saved, `rc=3221226356`) vs Retail `#80`.
- **Evidence:** All 5 shim input events, all `9/9` screenshots, `save qa_end`, `LogPlayerStats`, and `Harness.log` `quit` completed normally before Windows terminated the exiting process with `STATUS_HEAP_CORRUPTION` (`0xC0000374`). Unlike `s_render_debug_cmds`, this script runs **`0` shifted commands** (`hit_shifted_cmds = []`); it exercises actor/cell/AI script functions (`SetCellOwnership`, `SetCellPublicFlag`, `SetCellFullName`, `Drop`, `UnequipItem`, `SetRigidBodyMass 1`, `SetLevel`, `SetActorsAI`, `ResurrectActor 0`, etc.).
- **Next Investigation:** Run `s_actor_script_cmds` under PageHeap / AddressSanitizer or bisect which actor/cell mutation corrupts a teardown heap allocation.

#### P0-4 / P1-1: Console Command Table Off-by-One Shift (`>= 0x157`) — **Matches Open PR `#9`**
- **PR Reference:** `https://github.com/new-coke/viblivion/pull/9` (`The command table shift is off by 1 on the latest oblivion version.`)
- **Affected Scenarios (`10` scripts):** `s_world_weather_cmds` (`25` calls), `s_render_debug_cmds` (`36` calls), `s_save_load_menus` (`23` calls), `s_wave2_crime_combat_havok` (`4` calls), `s_wave4_traps_hinges_oblivion_shaders` (`4` calls), `s_wave2_magic_vampire_shrine` (`3` calls), `s_havok_alchemy_traps` (`2` calls), `s_wave4_prison_crime_stats_menus` (`2` calls), `s_exotic_creatures_weapons` (`1` call), `s_wave2_services_progression_ui` (`1` call).
- **Verified C++ Root Cause:** In `TESScriptFunctions.cpp:12009, 12100-12153`, `#if OBLIVION_VERSION < OBLIVION_1_1_425` omits `PurgeCellBuffers` at `0x157`, while `CONSOLE_OP_SHIFT = 1` still shifts `eOutput` up by 1 for all following entries (`ToggleDetectionStats` through `SetTreeMipmapBias`), and `ScriptCompiler::GetFunctionDef` (`TESScriptCompiler.cpp:1699`) indexes `scriptConsole[aeExpression - 0x100]` directly:
  - `OutputArchiveProfile x` (`0x163 + 1 = 0x164`) -> **`QuitGame`** -> prints `con: Bye.` and terminates `s_world_weather_cmds` at frame `1,272` (`4.17s`), skipping the remaining ~9,100 frames and `save qa_end`.
  - `tlb` (`0x167 + 1 = 0x168`) -> **`RunMemoryPass`** -> prints `Missing parameter Integer.` instead of toggling lite-brite (`s_havok_alchemy_traps`, `s_wave2_*`, `s_wave4_*`).
  - `ToggleWaterRadius` -> `ShowWhoDetectsPlayer` (`Detection list printed`); `ToggleCharControllerShape` -> `ShowHeadTrackTarget`; `SetTargetRefraction` -> `SetTargetRefractionFire`.

---

### P1 — Gameplay, Combat, Physics, UI Menu & Save-State Divergences

#### P1-2: Combat Outcome, AI Targeting, Health & Actor Position Divergences (`Partially Open PR #20` + `NEW`)
- **Affected Scenarios:** `s_exotic_creatures_weapons` (`#68` vs `#112`), `s_bow_staves` (`#67` vs `#111`), `s_fight` (`#48` vs `#90`, `posD=32u`), `s_wolf_death` (`#47` vs `#89`), `s_cave_crackedwood` (`#53` vs `#95`), `s_coast_fort` (`#56` vs `#98`, `posD=316u`), `s_swamp_telepe` (`#57` vs `#99`), `s_oblivion_plane` (`#59` vs `#101`), `s_npc_brawl` (`#62` vs `#105`), `s_creature_brawl` (`#63` vs `#106`), `s_spells_ranged_summon` (`#70` vs `#114`), `s_wave3_particles_magic_effects` (`#77` vs `#121`).
- **Evidence:**
  - In `s_exotic_creatures_weapons`, Retail player dies during `WarehouseCreatures` melee/magic (`retail_f05242.png` black death fade, `0` saves), whereas `viblivion` survives past `f5242` with >50% HP (`vib_f05242.png`, `qa_end.ess` saved).
  - Across `s_cave_crackedwood`, `s_swamp_telepe`, `s_oblivion_plane`, `s_npc_brawl`, `s_creature_brawl`, and `s_wave3_particles_magic_effects`, `pc_combat_count` differs (`5v4`, `0v1`, `2v1`, `1v0`, `4v3`, `3v1`) and `pc_pos` diverges (`104u`–`316u`), notably **`z = 0.905` (Retail) vs `z = 104.903` (`viblivion`)** in `s_wave3_particles_magic_effects`.
  - Upright creatures like `Spider Daedra` show visual/position offset in `cmp_67_111/diff_f04720.png` (`s_bow_staves`) — directly overlapping **Open PR `#20`** (`Creatures: upright creature capsules are no longer double height`, `https://github.com/new-coke/viblivion/pull/20`).

#### P1-3: Player `ACHR` (`0x00000014`) Serialization Size Mismatch + Minor Ref/Flag Deltas (`NEW`)
- **Affected Scenarios (`15+`):** Notably pure-100%-state scenarios `s_items_use2` (`ref_size=3213 vs cand_size=3269`, `100.0%` save score, `df=1`) and `s_guard_arrest_jail` (`ref_size=3051 vs cand_size=3045`, `100.0%` save score, `df=1`), plus `s_door_exit` (`dynref 163v164`, `0x00185FE1` flags `0x2A500004 vs 0x2A580004`), `s_cell_tour` (`qa_wild`/`qa_end` `dynref 173v172`), `s_inn_roxey` (`flag_diffs=5`), `s_quest_stages` (`Quest 0x31B77` size `206v194`, `5` actor flag diffs), and `s_wave3_underwater_stealth_mounted` (`extra CELL 0x7BA3`, `missing ACRE 0x4E28F`).
- **Evidence:** In `ess_diff.py`, any Player `ACHR` byte-length mismatch or dynamic-ref count difference (`0xFFxxxxxx`) increments `discrete_failures` and trips the `Save-state (.ess) discrete failure` hard gate even when every decoded global, stat, skill, and inventory check is `100.0%`. Determining why `PlayerCharacter` extra-data serialization emits +/- 6–74 bytes is an actionable P1 task.
- *(Note on Open PR `#19`: Because this sweep locked virtual time to 60 Hz, high-FPS `GameHour` drift was prevented; in `s_door_exit`, `s_cell_tour`, `s_items_use2`, and `s_guard_arrest_jail`, `GameHour` matched Retail within `0.0002–0.0168h`.)*
- *(Note on Open PR `#21` / Issue `#12`: Broadphase `removeDuplicates` cell-transition sweeps `s_door_exit`, `s_cell_tour`, `s_wave4_bound_summon_fog_saveload`, and `s_havok_alchemy_traps` did **not** crash in `build_id = 4` because none of these short multi-cell scripts cross the >256 simultaneous 32-bit low-dword collision threshold inside a cell without spawning ~360 crates, though PR `#21` remains essential for the Issue `#12` stress case.)*

#### P1-4: Tutorial Popups & `LockpickMenu` State Divergence Blocking End-of-Run Saves (`NEW` / Mixed)
- **`s_lockpick_sneak` (`#50` vs `#92`):** Both runs enter `WarehouseLock` and position cursor over `"Auto Attempt"` (`vib_f02085.png`), yet Retail finishes/closes back to gameplay (`retail_f02085.png`, `qa_end.ess` ok) while `viblivion` remains inside `LockpickMenu` (either lockpick RNG failed with `Skill 100` on Very Easy lock, or `Auto Attempt` click / pin state differs).
- **`s_script_actor_queries` (`#85` vs `#129`) & `s_death_load` (`#60` vs `#102`):** `viblivion` displayed Tutorial modals (`"You have picked up more than you can carry"` in `vib_f16258.png`, `"Your Health is low"` in `vib_f02946.png`) right at `save qa_end`, whereas Retail `retail_f16258.png` and `retail_f02946.png` were in clean gameplay (`mode=1`). Needs check on Tutorial INI/flag handling or why `QHarnessAutoAnswer` only dismisses certain message boxes (`s_quest_stages` worked vs Tutorial menus did not).

---

### P2 — Visual, Rendering, UI & Shader Regressions

#### P2-1: Menu Background Transparency Bleed & Local Map Grey Player Square (`NEW`)
- **Affected Scenarios:** `s_menus_tabs` (`#36` vs `#41`), `s_wave2_services_progression_ui`, UI-heavy menus.
- **Direct Visual Evidence:** Comparing [retail_f01620.png](file:///E:/ViblivionQA/golden/s_menus_tabs/run_36/retail_f01620.png) and [vib_f01620.png](file:///E:/ViblivionQA/artifacts/vib_run_41/vib_f01620.png):
  1. Retail renders an opaque solid brown backdrop behind the Local Map window; `viblivion` bleeds the 3D cabin walls through around the parchment frame.
  2. Retail's Local Map renders the clean parchment interior map of Weye Shack; `viblivion` draws a small blurry grey rectangular artifact right under the player marker.
  3. Subtle parchment frame/edge tint differences remain across Inventory/Map/RaceSex menus (`s_menus_tabs`, `s_console_menu_race`).

#### P2-2: Exterior HDR Auto-Exposure, Dusk Sky/Fog Saturation & Pillar Bloom Blowout (`NEW`)
- **Affected Scenarios:** `s_door_exit`, `s_cell_tour` (`Wilderness02`), `s_coast_fort`, `s_city_chorrol`, `s_swamp_telepe`, `s_oblivion_plane`, `s_wave4_traps_hinges_oblivion_shaders`.
- **Direct Visual Evidence:** `cmp_35_40/diff_f01600.png` (`s_door_exit`), `cmp_56_98/diff_f02687.png` (`s_coast_fort`), and `cmp_59_101/diff_f02705.png` (`s_oblivion_plane`) show strong exterior luminance/color-grading deltas — notably over-bright/high-saturation sky horizons, foliage shadow shifts, and white-out bloom blowout on bright stonework/Oblivion pillars.

#### P2-3: Spell VFX, Glow Halos & Multi-Pass Effect Shaders (`Open PR #18` + `NEW`)
- **Affected Scenarios:** `s_spell_cast` (`vis=92.04%`), `s_wave4_bound_summon_fog_saveload` (`vis=60.08%`), `s_spells_ranged_summon` (`vis=37.92%`), `s_wave3_particles_magic_effects` (`vis=46.56%`), `s_havok_alchemy_traps` (`vib_f05737.png` strong warm/sepia screen washout).
- **Evidence:** `cmp_77_121/diff_f07121.png` (`s_wave3_particles_magic_effects`) shows heavy neon-gold radial bloom halos around `Sap Pump` geometry and first-person hands; `cmp_14_109/diff_f02982.png` (`s_spell_cast`) shows shader lighting/glow diffs around caster hands & walls — directly overlapping **Open PR `#18`** (`gl_Position invariant`, `https://github.com/new-coke/viblivion/pull/18`).

---

### P3 — Audio, RHI & Vulkan Validation
- **Clean Across All Completed Runs:** `audio_errors = 0` (`loadfail 0`, `playfail 0`, `backenderr 0`), `renderer_diffs = 0`, `rhi_errors = 0`, and `VkValidation.log` `= 0` lines across all `47` scored runs (`100.00%` on both `Audio & Config` and `Stability & RHI` tracks). *(Vulkan validation layers were not enabled by default in this sweep; can be re-run selectively with `--validation core|sync` on crashed scenarios.)*

---

## 5. Harness & Shim Limitations Observed (Non-Engine Failures)

These items explain failures caused by QA harness mechanisms rather than `Oblivion64` gameplay bugs:

1. **`FpsUnlock.cpp:1333` (`sHarnessConsole`) Passes `apTargetRef = 0` (`prid` Ignored):**
   - `kScript.CompileAndRun(s_pHarnessCompiler, SYSTEM_WINDOW_COMPILER, 0);` executes each line without referencing the interactive console's selected `prid` object.
   - **Affected Scenarios (`10` scripts with `uses_prid`):** Produced `Script '', line 1: Function 'Activate' / 'Enable' / 'RemoveAllItems' / 'AddItem' requires a reference.` in `s_havok_alchemy_traps`, `s_water_swim_horse`, `s_wave4_prison_crime_stats_menus`, `s_wave2_services_progression_ui`, `s_wave2_crime_combat_havok`, and `s_wave2_magic_vampire_shrine` (`Skingrad Guard` arrest triggered instead of normal dialogue/shrine activation).
2. **Static `Heading <deg>` vs Moving-NPC `face <formID>`:**
   - Upstream `FpsUnlock.cpp` supports only static `Heading <deg>` / `Face <x> <y>`, not dynamic `FaceRef <formID>`. In `s_dialogue_barter` (`#37` vs `#42`), moving NPC `Tertullian Verus (0001D20A)` walks slightly off the Retail ray, so Space fails to initiate dialogue and clicks punch/trigger an arrest (`24.0%` state). Also affects targeting alignment in `s_wave2_crime_combat_havok` (`posD=7850u`) and `s_wave4_prison_crime_stats_menus`.
3. **`FpsUnlock::QHarnessAutoAnswer` Modal Auto-Dismiss (`s_menus_tour`):**
   - In `s_menus_tour`, `MessageBox "Menus tour message"` is intercepted differently from interactive menus, desynchronizing subsequent mouse clicks so `GameplayMenu` remains open (`vib_f03825.png`) at `save qa_end`.
4. **Menu / Save Drift in Non-Save Scenarios (`s_wave3_persuasion_alchemy_crafting`, `s_guard_arrest_resist`):**
   - In `s_wave3_persuasion_alchemy_crafting`, **neither** Retail (`R#81`) nor `viblivion` (`V#138`) could save `qa_end.ess` (`0` saves compared); visual diff reflects slightly staggered menu state (`Armorer Training` on Retail `retail_f09383.png` vs `Loading...` screen on `#125` / shifted phases).

---

## 6. Artifacts, Verification Commands & Reproducibility

### Repo Verification Status (`C:\Users\mschon\repos\viblivion-qa`)
- `.\.venv\Scripts\python.exe -m pytest -q` -> **42 passed**
- `.\.venv\Scripts\ruff.exe check src tests` -> **All checks passed!**
- `.\.venv\Scripts\python.exe -m vibqa doctor` -> **PASS** (`[OK] sdl2_proxy_shim`, `211,456 bytes, 845 exports`)

### Key Reproducer CLI Commands (`C:\Users\mschon\repos\viblivion-qa`)
```powershell
# Re-run full 50-scenario --shim sweep on build_id 4 (with resume):
.\.venv\Scripts\python.exe -m vibqa sweep --build-id 4 --shim --parallel-retail 2 --resume --report-out E:\ViblivionQA\logs\sweep_main_shim_report.json

# Reproduce the 3 P0 crashes individually (takes ~5-7s each):
.\.venv\Scripts\python.exe -m vibqa run-viblivion s_save_load_menus --build-id 4 --shim
.\.venv\Scripts\python.exe -m vibqa run-viblivion s_render_debug_cmds --build-id 4 --shim --validation core
.\.venv\Scripts\python.exe -m vibqa run-viblivion s_actor_script_cmds --build-id 4 --shim

# Verify shim optionality & custom FPS on s_look_around:
.\.venv\Scripts\python.exe -m vibqa run-ab s_look_around --build-id 4                # unlocked (tier0)
.\.venv\Scripts\python.exe -m vibqa run-ab s_look_around --build-id 4 --shim         # 60 Hz virtual shim
.\.venv\Scripts\python.exe -m vibqa run-viblivion s_look_around --build-id 4 --shim --shim-fps 120
```

- **SQLite Database:** [vibqa.sqlite](file:///E:/ViblivionQA/db/vibqa.sqlite) (`build_id = 4`, runs `#31..#143`)
- **Sweep Report JSONs:** [sweep_main_shim_report.json](file:///E:/ViblivionQA/logs/sweep_main_shim_report.json), [sweep_main_shim_initial.json](file:///E:/ViblivionQA/logs/sweep_main_shim_initial.json), [sweep_main_shim_fixed11.json](file:///E:/ViblivionQA/logs/sweep_main_shim_fixed11.json), [sweep_main_shim_crashes2.json](file:///E:/ViblivionQA/logs/sweep_main_shim_crashes2.json), [sweep_main_shim_saveload2.json](file:///E:/ViblivionQA/logs/sweep_main_shim_saveload2.json)
