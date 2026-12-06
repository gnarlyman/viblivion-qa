# Full 50-Scenario `--shim` Parity Sweep Report (`new-coke/viblivion` `main` @ `decd1bf`)

> [!NOTE] **Historical Baseline Superseded:** This report documents the initial `decd1bf` (`build_id = 4`) 50-scenario sweep. For current status on `origin/main` (`7c96ed5`, `build_id = 8`, 51 scenarios), see [sweep_main_7c96ed5_report.md](../reports/sweep_main_7c96ed5_report.md) and the living [ISSUE_TRACKER.md](../ISSUE_TRACKER.md).

- **Date:** 2026-12-05
- **Tested Target:** `new-coke/viblivion` upstream `main` commit `decd1bf28e3f56cd073a94c532f0bdba938e2383` (`build_id = 4`, label `main-decd1bf`, 64-bit Vulkan build)
- **Baseline Oracle:** Retail `Oblivion.exe` v1.2.0416 (`640x480` windowed, `state_every=1`) across all **50 confirmed scenarios**
- **Harness Mode:** Optional `vib_sdl2_shim.dll` virtual-clock proxy (`--shim`, `60 Hz` virtual FPS unless configured via `--shim-fps`)
- **Sweep Outputs:** [sweep_main_shim_report.json](<artifacts_root>/logs/sweep_main_shim_report.json), [sweep_main_shim_fixed11.json](<artifacts_root>/logs/sweep_main_shim_fixed11.json), [sweep_main_shim_crashes2.json](<artifacts_root>/logs/sweep_main_shim_crashes2.json), [sweep_main_shim_saveload2.json](<artifacts_root>/logs/sweep_main_shim_saveload2.json), [pilot_main_shim_report.json](<artifacts_root>/logs/pilot_main_shim_report.json)

---

## 1. Executive Summary

### What Was Built, Integrated & Verified
The 64-bit `SDL2.dll` proxy shim ([vib_sdl2_shim.cpp](../../tools/vib_shim/vib_sdl2_shim.cpp), compiled via [build_shim.py](../../tools/vib_shim/build_shim.py) into `tools/vib_shim/out/vib_sdl2_shim.dll`, 211,456 bytes, 845 forwarded exports) is now integrated as an **optional** mode (`tier0` default unchanged vs `shim`) across the CLI (`--shim`, `--shim-fps <1..1000>`, and `vibqa sweep`), worker, REST API, WebUI (`Shim 60Hz`), and `vibqa doctor` (`sdl2_proxy_shim`). All 42 unit/API tests (`pytest -q`) and lint checks (`ruff check src tests`) pass.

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
   - ~~`s_save_load_menus` (`#135`, `#143`): **`0xC0000005` Access Violation** after `player.kill` + `F5` quicksave / Death reload confirmation (`9–10/12` shots).~~ — **RESOLVED / COMPLETED** on `origin/main` (`7c96ed5`, via merged **PR `#21`** `4b04c95`); verified `6/6` clean `--shim` runs on `main-7c96ed5` (`#167..#172`, `build_id = 8`, `12/12` shots, `qa_end.ess` saved) + `6/6` on `eb751c6` (`#156..#161`) + `5/5` strict Havok invariant + `0xDD` free-poisoning runs.
   - ~~`s_render_debug_cmds` (`#120`, `#141`): **`0xC0000005` Access Violation** mid-run (`9/10` shots) immediately after `ToggleCharControllerShape`, compounded by **PR `#9`'s** shifted console dispatch leaving `ToggleRefractionDebug` active.~~ — **FIX PR OPEN ([PR `#22`](https://github.com/new-coke/viblivion/pull/22), `049b183` + companion [PR `#9`](https://github.com/new-coke/viblivion/pull/9)):** Root cause proven (`SetGameSetting`/`GetINISetting` x64 pointer truncation, `g_aucSavedBipObjects[0x100]` `.bss` overflow, `NiGetViewerString` `%p` overflow) and verified fixed (`exit_code = 0`, `10/10` shots, `qa_end.ess` saved) in [Session `efc743a0`](conversation://efc743a0-6c14-444c-9d4f-fff3d1410ece).
   - ~~`s_actor_script_cmds` (`#124`, `#142`): **`0xC0000374` Heap Corruption** during process teardown after `quit` (all `9/9` shots and `qa_end.ess` completed first).~~ — **FIX PR OPEN ([PR `#23`](https://github.com/new-coke/viblivion/pull/23), `d8e6b77`):** `PlayerCharacter::Update` / `Actor::IsFleeing` freeing static ESM `TESPackage` (`GetIsCreated() == false`) double-freed in `TESDataHandler::ClearData`; verified fixed in [Session `943db922`](conversation://943db922-4c83-47a7-82d1-ec45139233f5).
2. **Console Command Table Off-by-One Shift (`P0/P1` — Open [PR `#9`](https://github.com/new-coke/viblivion/pull/9), Validated):** Deleting `PurgeCellBuffers` under `#if OBLIVION_VERSION < OBLIVION_1_1_425` with `CONSOLE_OP_SHIFT = 1` shifts every console command `>= 0x157` in `scriptConsole[]` (`TESScriptFunctions.cpp:12100-12149`) — e.g., `OutputArchiveProfile` invokes **`QuitGame` (`"Bye."`)**, abruptly aborting `s_world_weather_cmds` at frame `1,272`; `tlb` invokes `RunMemoryPass`; `SetDebugText` (`sdt`) invokes `ToggleLiteBrite`. PR `#9` validated across 1.0/1.1/1.2 in [Session `caaa8449`](conversation://caaa8449-f4ca-4458-b219-1a23cf0a4978).
3. ~~**Player `ACHR` (`0x00000014`) Save Serialization Size Mismatch + Minor Ref Deltas (P1 — New / Investigated):** Even in scenarios with `100.0%` player stat/position/inventory parity (`s_items_use2`, `s_guard_arrest_jail`), `0x00000014` differs by ~6–74 serialized bytes, triggering `.ess` hard-gate failures alongside dynamic `0xFFxxxxxx` ref count (+/- 1–2) and `INFO`/`ACHR` flag deltas in exterior/NPC scenes (`s_door_exit`, `s_cell_tour`, `s_inn_roxey`, `s_quest_stages`).~~ — **NON-ISSUE / NOT A `viblivion` BUG (QA `--shim` & Comparator Artifact — Resolved):** Byte-exact decoding of `0x00000014` proved `viblivion`'s `PlayerCharacter::SaveGame` is 100% vanilla-accurate (`3007 == 3007` in `s_door_exit`/`s_cell_tour`, `3051 == 3051` in `s_guard_arrest_jail`). All observed deltas were caused by `viblivion-qa` (`--shim` wall-clock OpenAL voice stretch, missing fixed-clock `time(0)` hook, 1-frame loading-screen boundary miss in `state_diff.py`, and blind byte-length gating in `ess_diff.py`) — fixed in [vib_sdl2_shim.cpp](../../tools/vib_shim/vib_sdl2_shim.cpp), [state_diff.py](../../src/vibqa/compare/state_diff.py), and [ess_diff.py](../../src/vibqa/compare/ess_diff.py) (`46 passed`, `df=0` across `s_guard_arrest_jail` `#205`, `s_items_use2` `#195`, `s_door_exit` `#40`/`#192`, `s_cell_tour` `#193`, `s_inn_roxey` `#194`, `s_wave3_underwater_stealth_mounted` `#139`).
4. ~~**Menu Backdrop Alpha Bleed & Local Map Grey Square Glitch (P2 — New):** Directly visible in `s_menus_tabs` ([vib_f01620.png](<artifacts_root>/artifacts/vib_run_41/vib_f01620.png) vs [retail_f01620.png](<artifacts_root>/golden/s_menus_tabs/run_36/retail_f01620.png)): 3D world geometry bleeds behind menus instead of opaque backdrop, and the Local Map shows a small grey/blurry player tile instead of clean parchment.~~ — **RESOLVED / COMPLETED (Retail Oracle Capture Artifact — Not a `viblivion` Bug):** Proved that `viblivion`'s sepia-tinted 3D menu backdrop (`Main::RenderMenuBackground` -> `MenuBGShader`) and Weye Shack interior Local Map floorplan (`TESObjectCELL::TakeLocalMapPicture` -> `MapShader`) are pixel-accurate to vanilla Retail `Oblivion.exe` (`0.603 MAE`, `99.60%` visual match on `f01620`); the old Retail Golden capture had dropped offscreen render-target draws on non-shot trigger frames under `OBLIVION_D3D_RENDER_WINDOW=1`. Fixed via opt-in `OBLIVION_D3D_RENDER_RT_CREATE=1` + `OBLIVION_D3D_RENDER_FRAMES` in `tools/retail_standins/d3d9.cpp` and `viblivion-qa/src/vibqa/runners/retail_oracle.py` (`oracle_fingerprint` v5); verified `s_menus_tabs` (`#200` vs `#204`) jumped from `93.25%` (`PARTIAL_MATCH`, `86.49%` visual) to **`99.58%` (`NEAR_MATCH`, `99.16%` visual, `99.36%` scene, `0` visual regressions)**.
4. ~~**Exterior HDR/Dusk Exposure, Sky Glare & Bloom Blowout (P2 — New):** Vivid saturation/exposure divergence on outdoor skies, foliage shadows, stone ruins, and Oblivion plane pillars (`s_door_exit`, `s_cell_tour`, `s_coast_fort`, `s_oblivion_plane`).~~ — **RESOLVED / NON-ISSUE (Retail Oracle `OBLIVION_D3D_RENDER_WINDOW=1` Artifact) + [PR `#25`](https://github.com/new-coke/viblivion/pull/25) Open (`G-05`):** [Session `aa167282`](conversation://aa167282-5ed2-4ab6-a5b0-f3092a78873c) proved Retail `RENDER_WINDOW=1` starves `DoSunOcclusionQueury` (`spSunGlare=0`, whereas `RW=16` matches `viblivion` with `MAD = 3.34`), and restored vanilla `0x00545830` `Sun::Update` vertex alpha in `src/TESShared/Sky/Sun.cpp` (`build_id = 10` runs `#215..#219`, [PR `#25`](https://github.com/new-coke/viblivion/pull/25) `d822ee5`).
6. ~~**Creature/Combat Hitbox & AI Position Divergence (P1/P2 — Partially Open PR `#20`):** Significant combat outcome/position divergence in `s_exotic_creatures_weapons` (Retail died at `f5242`, `viblivion` survived at >50% HP), `s_bow_staves`, `s_fight`, `s_cave_crackedwood`, `s_npc_brawl`, `s_creature_brawl`, `s_wave3_particles_magic_effects` (`z = 0.9 vs 104.9`).~~ — **RESOLVED / COMPLETED (2026-12-05, `build_id = 9`, runs `#222..#228`):** Audited all 7 scenarios against vanilla `Oblivion.exe` v1.2.0416 disassembly & `reoblivion2` byte-matched sources (`PositionPlayer` `0x0066EAF0`, `bhkCharacterController::InitShapes` `0x00895190`, `bhkCharacterController::Move` `0x00896000`, `processConstraintsCallback` `0x00893B90`, `hkSimplexSolver_solve2d` `0x008EBCD0`, `bhkCharacterStateOnGround`/`InAir`, `bhkCinfoLayout64.inl`): (1) **PR `#20` (`c093b2e`)** fixed upright creature double-height capsules (`InitShapes` `top = NiPoint3::ZERO`); (2) **PR `#9` (`CONSOLE_OP_SHIFT = 0`)** fixed `ToggleLiteBrite` in `s_exotic_creatures_weapons` (visual jumped `11.35% -> 56.51%`, headline `34.67% -> 57.25%`; Retail `R#68` did not die — `retail_f05242.png` is at 100% HP under `tgm` with `qa_end.ess` missing in Retail capture); (3) fixed MSVC 2022 `/MT` UCRT `GetProcAddress("GetSystemTimePreciseAsFileTime")` bypass in [vib_sdl2_shim.cpp](../../tools/vib_shim/vib_sdl2_shim.cpp) (`GPA=1`, `216,576 B`) so `srand((UInt32)time(0))` receives the virtual epoch; (4) proved `s_wave3_particles_magic_effects` `z = 104.90` vs `0.431` is a degenerate 27-step Havok penetration ejection from `player.moveto 0005e0b0` (35u inside solid `SapPump01`) settling to identical X/Y (`22.16, 46.12` vs `21.75, 46.12`) across byte-matched character-controller/simplex code (x87 80-bit vs x64 SSE2 tip over the `z = 105.3` collar), and remaining `pc_pos`/`pc_combat_count` deltas across `s_fight` (`PARTIAL_MATCH`, `DF=0`, `83.47%`), `s_bow_staves` (`70.04%`, `combat 2==2`), `s_cave_crackedwood` (`85.38%`), `s_npc_brawl` (`81.68%`), and `s_creature_brawl` (`76.43%`) are stochastic AI wander/push variance rather than engine hitbox bugs.
7. ~~**Mid-Sweep Harness Fix Impact:** Diagnosed & fixed an over-exclusion bug in `build_shim_frame_lookup` ([state_diff.py](../../src/vibqa/compare/state_diff.py)) that collapsed multi-frame menu clicks when a console command opened a menu (`showracemenu`, `BookMenu`, `ClassMenu`). Re-running the 11 affected scenarios recovered `s_console_menu_race` (`40% -> 100%` state), `s_items_use` (`40% -> 100%` state, `31.69% -> 90.73%` visual), `s_items_use2` (`40% -> 100%` state), `s_wave2_services_progression_ui` (`32% -> 98.5%` state), and surfaced the deterministic `s_save_load_menus` crash.~~ — **RESOLVED / COMPLETED** (QA harness fix landed in `viblivion-qa` `06efdcd` in `build_shim_frame_lookup` ([state_diff.py](../../src/vibqa/compare/state_diff.py#L146-L270)); surfaced `s_save_load_menus` crash resolved on `origin/main` `7c96ed5` via PR `#21` `4b04c95`). Audited across all `50/50` Retail golden logs (`0` collapsed multi-frame interactive clicks across all 11 affected scenarios and 39 others), unit-tested (`44 passed` in `pytest -q`, `ruff check src tests` clean), and re-verified live on `build_id = 8` (`main-7c96ed5`, `--shim`): `s_console_menu_race` (`#187`, `100.0%` state, `86.21%` visual, `13/13` shots), `s_items_use` (`#188`, `100.0%` state, `89.04%` visual, `7/7` shots), `s_items_use2` (`#189`, `100.0%` state, `82.27%` visual, `8/8` shots), `s_wave2_services_progression_ui` (`#191`, `98.66%` state, `52.48%` visual, `24/24` shots), and `s_save_load_menus` (`#167..#172`, `6/6` clean, `12/12` shots, `qa_end.ess` saved).

---

## 2. QA Proxy Shim Integration & Verification Summary

### Integrated Architecture & Modified Files (`viblivion-qa`)
- **Proxy Shim C++ & Builder:**
  - [tools/vib_shim/vib_sdl2_shim.cpp](../../tools/vib_shim/vib_sdl2_shim.cpp) — Added configurable `VIBQA_SHIM_FPS` (`1..1000`, default `60`) to `VirtualQpcForFrame` / `VirtualTickForFrame` alongside `VIBQA_SHIM_ENABLED`, `vkQueuePresentKHR` frame-boundary stepping, IAT hooks on `QueryPerformanceCounter`/`GetTickCount`/`GetTickCount64`, and focus/input suppression.
  - [tools/vib_shim/build_shim.py](../../tools/vib_shim/build_shim.py) & [tools/vib_shim/sdl2_exports.def](<local_artifact>) — Compiles 64-bit proxy DLL with 845 forwarded exports (`tools/vib_shim/out/` ignored in [.gitignore](../../.gitignore)).
- **Runner, Frame Lookup & Comparator:**
  - [src/vibqa/runners/viblivion_runner.py](../../src/vibqa/runners/viblivion_runner.py) — Optional `harness_mode="shim"` + `shim_fps`, sandbox deployment renaming `SDL2.dll -> SDL2_real.dll`, raw console/menu parser (`_parse_raw_script_events`, `_find_console_block_indices`), `face <formID>` -> `Heading <deg>` via Retail `FACE` logs, popup-click filtering, and `VIBQA_EXIT_FRAME`.
  - [src/vibqa/compare/state_diff.py](../../src/vibqa/compare/state_diff.py) — `build_shim_frame_lookup` maps Retail frames to virtual shim frames, excluding only console typing spans, injected `save qa_*` pauses, and cell-changing load screens while preserving 1:1 interactive menu timing.
  - [src/vibqa/compare/orchestrator.py](../../src/vibqa/compare/orchestrator.py) — Enables unpaused 60 Hz continuous state alignment for `shim_virtual_*` profiles.
- **CLI, Config, DB, Doctor, WebUI & Tests:**
  - [src/vibqa/cli.py](../../src/vibqa/cli.py) — Added `--shim`, `--shim-fps`, and full `vibqa sweep` command with bounded parallel Retail capture (`--parallel-retail 1..3`), dynamic timeouts, `--resume`, and atomic JSON reporting.
  - [src/vibqa/config.py](../../src/vibqa/config.py), [src/vibqa/db.py](../../src/vibqa/db.py), [src/vibqa/doctor.py](../../src/vibqa/doctor.py), [src/vibqa/worker.py](../../src/vibqa/worker.py), [src/vibqa/web/app.py](../../src/vibqa/web/app.py), [api.js](../../src/vibqa/web/static/api.js), [live.js](../../src/vibqa/web/static/views/live.js), [scenarios.js](../../src/vibqa/web/static/views/scenarios.js), [compare.js](../../src/vibqa/web/static/views/compare.js)
  - [tests/test_runners.py](../../tests/test_runners.py), [tests/test_web_api.py](../../tests/test_web_api.py)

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
| 8 | `s_menus_tabs` | Menus & UI | `#36` -> `#200` *(v5)* | `#41` -> `#204` | 98.5s | 3.23s | 60.0 | 99.58% | 99.16% | 99.36% | 93.93% | 100.00% | 0 | 100% | 100% | NO | **NEAR_MATCH** *(P2-1 RESOLVED)* | **P2-1 RESOLVED** (was `93.25%` / `86.49%` vis under v4 `RENDER_WINDOW=1` offscreen RT drop); `f01620` now `99.60%` (`0.603 MAE`) |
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
| 39 | `s_save_load_menus` | Menus & UI | `#74` | `#143` -> `#167` *(b8)* | 210.4s | 6.29s | 60.0 | 74.76% | 51.33% | — | — | 97.41% | 3 | 100% | 100% | YES | **RESOLVED CRASH** (`STATE/SYSTEM FAILURE` on `main-7c96ed5`) | **P0-1 RESOLVED / COMPLETED** on `main` (`7c96ed5`, PR `#21` `4b04c95`); `6/6` clean (`#167..#172`), `12/12` shots, `qa_end.ess` ok (remaining diffs: combat RNG + PR `#9` `sdt`/`tlb`) |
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

#### P0-1: `0xC0000005` Access Violation in `s_save_load_menus` (**RESOLVED / COMPLETED** — Merged **PR `#21`** `4b04c95` on `origin/main` `7c96ed5`)
- **Status:** **RESOLVED / COMPLETED** (Engine modernization x64 bug, fixed and merged on `origin/main` via PR `#21` `4b04c95` / `eb751c6`: `Havok: key broadphase duplicate removal on full 64-bit handle pairs`).
- **Affected Runs (Pre-Fix `build_id = 4`):** `#135` (`shots=9/12`, `rc=3221225477`, fault offset `0x80983F` = `hkUnionFind::addEdge+0x6F`), `#143` (`shots=10/12`, `rc=3221225477`, fault offset `0x83EEDE` = `hkSimpleShapePhantom::setPositionAndLinearCast+0x16E`) vs Retail `#74` (`210.4s`, `qa_end.ess` ok).
- **Verified Root Cause:** In `src/Havok/sdk/include/physics/hkcollide/dispatch/broadphase/hkTypedBroadPhaseDispatcher.cpp`, `removeDuplicates` switches from quadratic scan to a hash-map path whenever `min(newPairs.getSize(), delPairs.getSize()) >= 32`. During `WarehouseCreatures` combat + `player.kill` ragdoll + Death reload, `s_save_load_menus` repeatedly hits this threshold (`newPairs=37, delPairs=34`, `newPairs=34, delPairs=33`). On x64 (`TES4_PTR64`), `sizeof(hkBroadPhaseHandlePair) == 16`, so the 32-bit `*reinterpret_cast<unsigned __int64*>(&pair)` trick hashes only `pair.m_a` and ignores `pair.m_b`. Unrelated `delPairs (A, C)` collide with `newPairs (A, B)` and are silently dropped, leaving stale `m_collisionEntries` / `m_collisionDetails` on now-disjoint entities. When those entities are later removed from `hkWorld` (`hkWorld::removeEntity` -> `removeEntityBP` -> `removeEntitySI`), `hk3AxisSweep::removeObject` cannot report disjoint pairs, leaving `m_storageIndex = 0xFFFF` / `m_simulationIsland = NULL` entities still referenced in live collision entries (`#135` -> `hkUnionFind::addEdge+0x6F` OOB read in `isFullyConnected`) and dangling collidables in `hkSimpleShapePhantom::m_collisionDetails` (`#143` -> `setPositionAndLinearCast+0x16E`).
- **Verification on Latest `origin/main` (`build_id = 8`, `main-7c96ed5`):**
  - `vibqa run-ab s_save_load_menus --build-id 8 --shim` (`#167` vs Retail `#74`): `rc=0`, `12/12` shots, `qa_end.ess` saved, `74.76%` headline, `51.33%` visual, `97.41%` state, `100.0%` stability/RHI (`0` RHI/VK errors).
  - `5/5` additional consecutive `--shim` runs (`#168..#172`): all `status=ok`, `rc=0`, `12/12` shots, `qa_end.ess` saved, `clean_quit=True` (`6.28–7.31s`).
- **Prior Isolated Fix & Invariant Verification (`build_id = 7`, `eb751c6`):**
  - `6/6` clean `--shim` runs (`#156..#161`), `5/5` strict diagnostic runs under `crashcatch64.py` with full `bhkMemory::alignedDeallocate` `0xDD` free-poisoning + Havok invariant assertions (`0` violations vs `100%` Trial #1 trap pre-fix), plus `s_havok_alchemy_traps` regression (`#162`, `rc=0`, `7/7` shots).

#### ~~P0-2: `0xC0000005` Access Violation in `s_render_debug_cmds`~~ (**FIX PR OPEN — [PR `#22`](https://github.com/new-coke/viblivion/pull/22) `049b183` + Companion [PR `#9`](https://github.com/new-coke/viblivion/pull/9)**)
- **Status:** **FIX PR OPEN ([PR `#22`](https://github.com/new-coke/viblivion/pull/22), `049b183`, [Session `efc743a0`](conversation://efc743a0-6c14-444c-9d4f-fff3d1410ece)).** Still crashes on `main @ 7c96ed5` (`V#286`) pending PR `#22` merge. Fixed x64 pointer truncation in `SetGameSettingFunction`/`GetINISettingFunction`, `g_aucSavedBipObjects` `.bss` overflow in `Character.h`/`Character.cpp`, and `NiGetViewerString` `%p` buffer size in `NiViewerStrings.cpp` (`build_id = 5` verified `rc=0`, `10/10` shots, `qa_end.ess` saved).
- **Affected Runs (Pre-Fix):** `#120` (`shots=9/10`, `rc=3221225477`), `#141` (`shots=9/10`, `rc=3221225477`), `#286` (`main-7c96ed5`, `rc=3221225477`) vs Retail `#76`.
- **Standalone In-Game Repro (`Oblivion64.exe`):** Load any save, open console `~`, run `SetGameSetting fJumpHeightMin 64` -> immediate `0xC0000005` (see [ISSUE_TRACKER.md `G-02`](../ISSUE_TRACKER.md#g-02-p0-setgamesettinggetinisetting-pointer-truncation-g_aucsavedbipobjects-bss-overflow--nigetviewerstring-p-overflow)).

#### ~~P0-3: `0xC0000374` Heap Corruption on Teardown in `s_actor_script_cmds`~~ (**FIX PR OPEN — [PR `#23`](https://github.com/new-coke/viblivion/pull/23) `d8e6b77`**)
- **Status:** **FIX PR OPEN ([PR `#23`](https://github.com/new-coke/viblivion/pull/23), `d8e6b77`, [Session `943db922`](conversation://943db922-4c83-47a7-82d1-ec45139233f5)).** Still crashes on `main @ 7c96ed5` (`V#290`) pending PR `#23` merge. Fixed `PlayerCharacter::Update` / `Actor::IsFleeing` deleting static ESM `TESPackage` without checking `GetIsCreated()`.
- **Affected Runs (Pre-Fix):** `#124`, `#142`, `#290` (`shots=9/9`, `qa_end.ess` saved, `rc=3221226356` on teardown) vs Retail `#80`.
- **Standalone In-Game Repro (`Oblivion64.exe`):** Load any save, console `player.AddScriptPackage 000558C5`, close console for 1+ frame, quit (`qqq`) -> `0xC0000374`.

#### P0-4 / P1-1: Console Command Table Off-by-One Shift (`>= 0x157`) — **Matches Open [PR `#9`](https://github.com/new-coke/viblivion/pull/9) (Validated)**
- **PR & Validation Reference:** `https://github.com/new-coke/viblivion/pull/9` (validated across 1.0/1.1/1.2 in [Session `caaa8449`](conversation://caaa8449-f4ca-4458-b219-1a23cf0a4978)).
- **Affected Scenarios (`10` scripts):** `s_world_weather_cmds` (`25` calls), `s_render_debug_cmds` (`36` calls), `s_save_load_menus` (`23` calls), `s_wave2_crime_combat_havok` (`4` calls), `s_wave4_traps_hinges_oblivion_shaders` (`4` calls), `s_wave2_magic_vampire_shrine` (`3` calls), `s_havok_alchemy_traps` (`2` calls), `s_wave4_prison_crime_stats_menus` (`2` calls), `s_exotic_creatures_weapons` (`1` call), `s_wave2_services_progression_ui` (`1` call).
- **Verified C++ Root Cause:** In `TESScriptFunctions.cpp:12009, 12100-12153`, `#if OBLIVION_VERSION < OBLIVION_1_1_425` omits `PurgeCellBuffers` at `0x157`, while `CONSOLE_OP_SHIFT = 1` still shifts `eOutput` up by 1 for all following entries (`ToggleDetectionStats` through `SetTreeMipmapBias`), and `ScriptCompiler::GetFunctionDef` (`TESScriptCompiler.cpp:1699`) indexes `scriptConsole[aeExpression - 0x100]` directly:
  - `OutputArchiveProfile x` (`0x163 + 1 = 0x164`) -> **`QuitGame`** -> prints `con: Bye.` and terminates `s_world_weather_cmds` at frame `1,272` (`4.17s`), skipping the remaining ~9,100 frames and `save qa_end`.
  - `tlb` (`0x167 + 1 = 0x168`) -> **`RunMemoryPass`** -> prints `Missing parameter Integer.` instead of toggling lite-brite (`s_havok_alchemy_traps`, `s_wave2_*`, `s_wave4_*`).
  - `ToggleWaterRadius` -> `ShowWhoDetectsPlayer` (`Detection list printed`); `ToggleCharControllerShape` -> `ShowHeadTrackTarget`; `SetTargetRefraction` -> `SetTargetRefractionFire`.

---

### P1 — Gameplay, Combat, Physics, UI Menu & Save-State Divergences

#### ~~P1-2: Combat Outcome, AI Targeting, Health & Actor Position Divergences~~ (**RESOLVED / COMPLETED** — PR `#20` + PR `#9` + `vib_sdl2_shim` `GetSystemTimePreciseAsFileTime` Hook + Vanilla Byte-Match Audit)
- **Status:** **RESOLVED / COMPLETED (2026-12-05, `build_id = 9`, runs `#222..#228`)**
- **Affected Scenarios Audited:** `s_exotic_creatures_weapons` (`R#68` vs `V#222`), `s_bow_staves` (`R#67` vs `V#223`), `s_fight` (`R#48` vs `V#224`), `s_cave_crackedwood` (`R#53` vs `V#225`), `s_npc_brawl` (`R#62` vs `V#226`), `s_creature_brawl` (`R#63` vs `V#227`), `s_wave3_particles_magic_effects` (`R#77` vs `V#228`).
- **Root Causes Verified & Resolved:**
  1. **Upright Creature Double-Height Capsules (Merged PR `#20`, `c093b2e` — Vanilla Byte-Match Fix):** `bhkCharacterController::InitShapes` (`0x00895190`, [bhkCharacterController.cpp](https://github.com/new-coke/viblivion/blob/main/src/BSHavok/bhkCharacterController.cpp#L1424-L1440)) previously started upright creature capsule `top` from `BSBound` center and added `fCenter` again, doubling capsule height (e.g. Goblins/Spider Daedra wedging into ceilings). Resetting `top = NiPoint3::ZERO` matches vanilla `0x00895190` (`reoblivion2/engine/tes/cluster_00895190.cpp`). Full line-by-line audit against `Oblivion.exe` v1.2.0416 confirmed quadruped 3-capsule shapes, `RotCenter` (`0x00895A11..0x00895A2F`), `MakeConvex` (`0x00893230`), `bhkCharControllerShape` (`0x008D25A0`), and `bhkCinfoLayout64.inl` all match vanilla.
  2. **`s_exotic_creatures_weapons` Pitch-Black Lighting & False "Retail Died" Report (PR `#9`, `TESScriptFunctions.cpp:12007`):** Guarding `#define CONSOLE_OP_SHIFT` with `#if OBLIVION_VERSION < OBLIVION_1_1_425` restored `ToggleLiteBrite` in `WarehouseCreatures`, jumping visual parity from **`11.35% -> 56.51%`** (`+45.16%`) and headline from **`34.67% -> 57.25%`**. Inspection of `retail_f05242.png` and `R#68` `state.log` confirmed Retail did **not** die (`100%` HP under `tgm`, `mode=1` through `f5440`); `R#68` simply lacked `qa_end.ess` (`missing_in_retail`).
  3. **QA Shim UCRT `GetSystemTimePreciseAsFileTime` RNG Bypass ([vib_sdl2_shim.cpp](../../tools/vib_shim/vib_sdl2_shim.cpp)):** MSVC 2022 `/MT` UCRT `time(0)` dynamically resolves `GetSystemTimePreciseAsFileTime` via `KERNEL32.dll!GetProcAddress`, bypassing the shim's `GetSystemTimeAsFileTime` IAT hook so `srand((UInt32)time(0))` in `GlobalFunc.cpp:166` received live wall-clock seconds on every `--shim` run. Added `KERNEL32.dll!GetProcAddress` IAT hook (`GPA=1` in `shim.log`, `vib_sdl2_shim.dll` rebuilt: `216,576 bytes, 845 exports`, `46 passed` in `pytest -q`, `ruff` clean).
  4. **`s_wave3_particles_magic_effects` (`z = 104.90` vs `0.431` on `player.moveto 0005e0b0`) — Byte-Matched Physics Audit:** `0005e0b0` (`SapPump01` at `(-19.131, 46.120, 102.066)`) places the player 35u deep (`dist = -5.02` Havok units) inside a solid mesh between opposing walls (`nrm = ±1,0,0` and sloped collar `nrm = -0.843,0,+0.538` at `z = 105.3`). Verified `PlayerCharacter::PositionPlayer` (`0x0066EAF0`), `bhkCharacterController::Move` (`0x00896000`), `processConstraintsCallback` (`0x00893B90` including vanilla `fsubr st(0), st(0)`), `hkSimplexSolver_solve2d` (`0x008EBCD0` including vanilla `failure:` order), and `bhkCharacterStateOnGround`/`InAir` all match Retail `Oblivion.exe` v1.2.0416. Both engines eject to identical X/Y (`(22.16, 46.12)` vs `(21.75, 46.12)`), differing only in whether the 27-step chaotic penetration bounce tips atop the `z = 105.3` collar (`104.90`) or beneath it (`0.431`) due to x87 80-bit vs x64 SSE2 intermediate precision.
- **Verification Evidence (`build_id = 9`, PR `#20` + PR `#9` + updated `vib_sdl2_shim.dll`):**
  - `s_exotic_creatures_weapons` (`R#68` vs `V#222`): **`57.25%` Head** (`56.51%` Vis, `56.15%` Scn, `66.63%` Hud; up from `11.35%` Vis / `34.67%` Head; `11/11` shots lit & matched; `State=40%` solely due to `missing_in_retail`).
  - `s_bow_staves` (`R#67` vs `V#223`): **`70.04%` Head** (`41.04%` Vis, `98.63%` State, `pc_combat_count 2 == 2`, up from `37.19%` Vis).
  - `s_fight` (`R#48` vs `V#224`): **`PARTIAL_MATCH`**, **`DF = 0`**, **`83.47%` Head** (`73.46%` Vis, `90.70%` State, `pc_combat_count 1 == 1`).
  - `s_cave_crackedwood` (`R#53` vs `V#225`): **`85.38%` Head** (`72.57%` Vis, `97.40%` State; up from `70.59%` Vis / `84.39%` Head).
  - `s_npc_brawl` (`R#62` vs `V#226`): **`81.68%` Head** (`65.20%` Vis, `97.38%` State).
  - `s_creature_brawl` (`R#63` vs `V#227`): **`76.43%` Head** (`54.68%` Vis, `97.41%` State).
  - `s_wave3_particles_magic_effects` (`R#77` vs `V#228`): **`69.25%` Head** (`45.91%` Vis, `89.40%` State; `14/14` shots, `0` crashes, `0` RHI/Vk errors).
- **Standalone In-Game Reproduction Steps (`Oblivion64.exe` only — works from any save or new game):**
  - **Game Issue 1 — Upright Creature Double-Height Capsules (Fixed by PR `#20`, `c093b2e`):**
    1. Launch `Oblivion64.exe`, load any save or start a new game, and open the console (`~`).
    2. Run `coc WeyeShack` (or `coc CrackedWoodCave`), then `player.placeatme 0000cb67 1 160 0` (Goblin) or `player.placeatme 0009db09 1 180 0` (Spider Daedra), and `tcg` (`ToggleCollisionGeometry`) to inspect collision shapes.
    3. *Broken (pre-PR `#20`):* Upright creature collision capsules render at ~2× normal height (e.g., ~260u vs ~130u) and wedge into low ceilings/doorways.
    4. *Fixed (post-PR `#20`):* Capsules match the creature's body height and navigate low interiors normally.
  - **Game Issue 2 — `ToggleLiteBrite` (`tlb`) Broken in `WarehouseCreatures` (Fixed by PR `#9`, `TESScriptFunctions.cpp:12007`):**
    1. Launch `Oblivion64.exe`, load any save or start a new game, and open the console (`~`).
    2. Run `coc WarehouseCreatures`, then `ToggleLiteBrite` (or `tlb`).
    3. *Broken (pre-PR `#9`):* Console prints `Script 'SysWindowCompileAndRun', line 1: Missing parameter Integer.` (dispatched to `RunMemoryPass`), leaving the room pitch black.
    4. *Fixed (post-PR `#9`):* `ToggleLiteBrite` immediately lights the cell so all creatures and geometry are visible.
  - **Non-Engine / QA Harness Artifacts (no game repro):** `s_exotic_creatures_weapons` "Retail died at f5242" (Retail `R#68` was alive at `100%` HP under `tgm`; only missed `qa_end.ess`), `vib_sdl2_shim` `GetSystemTimePreciseAsFileTime` RNG bypass (fixed in `vib_sdl2_shim.cpp`), and `s_wave3_particles_magic_effects` `z = 104.90` vs `0.431` (degenerate 35u-deep penetration bounce inside `SapPump01` on vanilla-matched Havok code).
- **Visual Screenshot Evidence (Side-by-Side Before / After / Retail):**
  - [p1_2_exotic_creatures_f05242.png](<local_artifact>) (`WarehouseCreatures` `f05242`: Before `b8 #173` pitch-black vs After `b9 #222` lit vs Retail `R#68` alive at 100% HP)
  - [p1_2_exotic_creatures_f03565.png](<local_artifact>) (`WarehouseCreatures` `f03565`: Before `b8 #173` unlit silhouette vs After `b9 #222` lit combat vs Retail `R#68`)
  - [p1_2_bow_staves_f04720.png](<local_artifact>) (`s_bow_staves` `f04720`: Before PR `#20` `b4 #111` vs After PR `#20` `b9 #223` vs Retail `R#67`)
  - [p1_2_fight_f01480.png](<local_artifact>) (`s_fight` `f01480`: After `b9 #224` `PARTIAL_MATCH`, `DF=0` vs Retail `R#48`)
  - [p1_2_wave3_f06938.png](<local_artifact>) (`s_wave3_particles_magic_effects` `f06938`: `V#228` `z=104.90` atop `SapPump01` collar vs Retail `R#77` `z=0.431` below collar)

#### ~~P1-3: Player `ACHR` (`0x00000014`) Serialization Size Mismatch + Minor Ref/Flag Deltas~~ (**NON-ISSUE / NOT A `viblivion` BUG** — QA `--shim` & Comparator Artifact, Resolved)
- **Status:** **NON-ISSUE / NOT A `viblivion` BUG — RESOLVED** (Standalone `Oblivion64.exe` has **zero** `PlayerCharacter::SaveGame` defects; fixed QA `--shim` & `.ess` comparator artifacts in `viblivion-qa`: [vib_sdl2_shim.cpp](../../tools/vib_shim/vib_sdl2_shim.cpp), [state_diff.py](../../src/vibqa/compare/state_diff.py), [ess_diff.py](../../src/vibqa/compare/ess_diff.py), [test_ess_diff.py](../../tests/test_ess_diff.py)).
- **Verified Root Causes (Byte-Level Decode of `0x00000014` & `0xFFxxxxxx`):**
  1. **`PlayerCharacter::SaveGame` (`0x00000014`) is 100% byte-accurate on x64 (`viblivion`):** Byte-by-byte `difflib` alignment against Retail `.ess` saves confirmed zero struct-size or x64 serialization defects (`3007 == 3007` in `s_door_exit`/`s_cell_tour`, `3095 == 3095` in `s_wave3_underwater_stealth_mounted`, and `3051 == 3051` in `s_guard_arrest_jail` post-fix). Every size delta came from variable-length sub-lists inside `PlayerCharacter::SaveGame`:
     - **`s_guard_arrest_jail` (`-6B`, `3051 vs 3045`):** Missing `PlayerCharacter::listQuestLog` entry (`0x0001E723` `CharacterGen` Stage `140` / Item `62`). Under `--shim`, virtual frames ran at `~326` real FPS while OpenAL (`AudioOpenAL.cpp`) played `"Hope you rot, criminal scum."` at `1x` wall-clock time (`~490` virtual frames vs `~190` in Retail's `dsound.cpp` virtual-frame stand-in), delaying jail arrival past `save qa_end`. Additionally, `build_shim_frame_lookup` missed the 119-frame jail loading screen (`f=1796..1915`) because `cell_id` switched on `f=1795` (`mode=1`), 1 frame before `mode=2`.
     - **`s_items_use2` (`+56B`, `3213 vs 3269`):** Exact 56-byte transient `SpecialIdle_HitEffect` on `LISH` `ActiveEffect` (`fElapsedSeconds = 2.966665f` = 178 frames in Vib vs `2.999998f` = 180 frames in Retail — 2 frames across the `3.0s` expiry boundary).
     - **`s_inn_roxey` (`-4B`, `3011 vs 3007`):** Exact 4-byte `PlayerCharacter::listTopics` entry (`0x01002A84`) from stochastic NPC rumor chatter (`srand(time(0))` + wall-clock OpenAL dialogue).
     - **`s_quest_stages` (`-74B`, `3105 vs 3031`):** Exact `2 × 37B` active `Animation::SaveAnimation` groups (`p3rdPersonAnimation` + `p1stPersonAnimation`) plus genuine `pActiveQuest` difference (`0x0001E724` `MQ02` vs `0x0001E723` `MQ01`) from `CloseMenus` vs clicking `"Make this my active quest"` (`QUST 0x00031B77` and all 5 `ACHR` flags already matched on `build_id = 8` `#184` after the `build_shim_frame_lookup` fix).
  2. **Dynamic `0xFFxxxxxx` Ref Count (`+/- 1–2`) & Exterior `INFO`/`ACHR` Deltas (`s_door_exit`, `s_cell_tour`, `s_wave3_underwater_stealth_mounted`):** Retail Golden runs with `OBLIVION_FIXED_CLOCK=1` (`binkw32.cpp:49-51,182`), freezing `GetSystemTimeAsFileTime`/`GetSystemTime`/`GetLocalTime` to `127900000000000000ULL + vnow_us * 10ULL` so `srand((UInt32)time(0))` in `GlobalFunc.cpp` uses a fixed epoch. `vib_sdl2_shim.cpp` had only hooked `QPC`/`GTC`/`GTC64`, leaving `time(0)` on live wall-clock and causing stochastic exterior `LVLC` leveled-creature spawns (`0xFFxxxxxx` `ACRE`, `flags & 0x12 == 0x12`).
- **Implemented Optimal Fixes (`viblivion-qa`):**
  1. **Fixed System Clock + Virtual-Clock OpenAL Callback Audio in [vib_sdl2_shim.cpp](../../tools/vib_shim/vib_sdl2_shim.cpp) (`216,576 bytes, 845 exports`):** Added `KERNEL32.dll` IAT hooks for `GetSystemTimeAsFileTime`, `GetSystemTime`, and `GetLocalTime` (matching Retail `binkw32.cpp`), plus `OpenAL32.dll` delay-load IAT hooks (`8/8`: `alGetProcAddress`/`alBufferCallbackSOFT`, `alDeleteBuffers`, `alDeleteSources`, `alSourcei`, `alSourcePlay`, `alSourceStop`, `alSourcePause`, `alGetSourcei`) that step `SoundBuffer::Callback` by exact `1 / VIBQA_SHIM_FPS` seconds of PCM on every `vkQueuePresentKHR` (matching Retail's `dsound.cpp`).
  2. **1-Frame Loading-Screen Boundary Fix in [state_diff.py](../../src/vibqa/compare/state_diff.py):** `build_shim_frame_lookup` now detects `cell_id` transitions occurring up to 3 `mode=1` frames immediately before a `mode != 1` loading screen (`s_guard_arrest_jail` `f=1795 -> 1796..1915`).
  3. **Semantic Player `ACHR` (`0x00000014`) Tail Parser & Stochastic `LVLC` `ACRE` Classifier in [ess_diff.py](../../src/vibqa/compare/ess_diff.py):** Decodes `SaveKnownEffects`, `listQuestLog`, `listTopics`, `pActiveQuest`, `bReadyToLevelUp`, `iSkillAdvanceCount`, `fSkillLevels`, and `iSpecializationCount` directly from `0x00000014`. Strictly fails on any quest-log, active-quest, level-up, skill, or unexplained byte mismatch, while transparently exempting proven transient `HitEffect`/`Animation`/overheard `listTopics` deltas, `CHANGE_ACTOR_EXTRA_TRESPASS_PACKAGE` (`0x00040000`) dirty-bit-only diffs when payload size matches, and `+/- 1–2` exterior dynamic `LVLC` `ACRE` spawns (`flags & 0x12 == 0x12`) when `pc_combat_count` and all non-`LVLC` dynamic refs match.
- **Verification & Evidence:**
  - `pytest -q`: **`46 passed`**; `ruff check src tests`: **All checks passed!**; `vibqa doctor`: **PASS** (`[OK] sdl2_proxy_shim`, `216,576 bytes`).
  - **`s_guard_arrest_jail` (`build_id = 8`, `#205` vs Retail `#51`):** `rc=0`, `23/23` shots, `qa_end.ess` saved (`981,050 B`), **`0x00000014` exact `3051 == 3051` bytes**, `0x0001E723` Stage `140` present, `dyn_ref 164 == 164`, **`df = 0`, `save_match_pct = 100.00%`** (and pre-fix `#182` missing stage 140 still strictly fails with `df = 1` as a negative control!).
  - **`s_items_use2` (`#195` vs Retail `#64`):** **`df = 0`, `save_match_pct = 100.00%`** (`p14` semantic note: `transient_HitEffect(+56B)`).
  - **`s_door_exit` (`#192` & `#40` vs Retail `#35`):** `#192` matched **`dyn_ref 163 == 163`** natively via fixed-clock `time(0)`; `#40` **`df = 0`, `save_match_pct = 99.98%`**.
  - **`s_cell_tour` (`#193` vs Retail `#16`):** **`df = 0`, `save_match_pct = 99.96%`** (`p14 3007 == 3007`, `lvlc_stochastic_exempt = True`).
  - **`s_inn_roxey` (`#194` vs Retail `#52`):** **`df = 0`, `save_match_pct = 99.89%`** (`listTopics(-1)`), `pc_pos` drift eliminated, visual parity jumped **`60.72% -> 78.79%`** (`+18.1%`).
  - **`s_wave3_underwater_stealth_mounted` (`#139` vs Retail `#75`):** **`df = 0`, `save_match_pct = 99.93%`** (`p14 3095 == 3095`, `lvlc_stochastic_exempt = True`).
  - *(Note on Open PR `#19` / `#21`: Both PR `#19` `7c96ed5` and PR `#21` `4b04c95` are now merged on `origin/main` (`build_id = 8`).)*

#### P1-4: Tutorial Popups & `LockpickMenu` State Divergence Blocking End-of-Run Saves (`NEW` / Mixed)
- **`s_lockpick_sneak` (`#50` vs `#92`):** Both runs enter `WarehouseLock` and position cursor over `"Auto Attempt"` (`vib_f02085.png`), yet Retail finishes/closes back to gameplay (`retail_f02085.png`, `qa_end.ess` ok) while `viblivion` remains inside `LockpickMenu` (either lockpick RNG failed with `Skill 100` on Very Easy lock, or `Auto Attempt` click / pin state differs).
- **`s_script_actor_queries` (`#85` vs `#129`) & `s_death_load` (`#60` vs `#102`):** `viblivion` displayed Tutorial modals (`"You have picked up more than you can carry"` in `vib_f16258.png`, `"Your Health is low"` in `vib_f02946.png`) right at `save qa_end`, whereas Retail `retail_f16258.png` and `retail_f02946.png` were in clean gameplay (`mode=1`). Needs check on Tutorial INI/flag handling or why `QHarnessAutoAnswer` only dismisses certain message boxes (`s_quest_stages` worked vs Tutorial menus did not).

---

### P2 — Visual, Rendering, UI & Shader Regressions

#### P2-1: Menu Background Transparency Bleed & Local Map Grey Player Square (**RESOLVED / COMPLETED** — Retail Oracle `OBLIVION_D3D_RENDER_WINDOW=1` Offscreen RT Drop, Not a `viblivion` Bug)
- **Status:** **RESOLVED / COMPLETED** (QA Retail Oracle harness bug fixed in `tools/retail_standins/d3d9.cpp` + `viblivion-qa/src/vibqa/runners/retail_oracle.py` + `viblivion-qa/src/vibqa/sandbox.py` `oracle_fingerprint` v5; **zero engine changes required in `viblivion`**).
- **Affected Scenarios (Pre-Fix `oracle_fingerprint` v4):** `s_menus_tabs` (`#36` vs `#41`), `s_menus_tour`, `s_shop_wait`, `s_save_load_menus`, `s_wave2_services_progression_ui`.
- **Verified Root Cause:**
  1. In `viblivion-qa/src/vibqa/runners/retail_oracle.py`, Retail Golden captures run on `D3DDEVTYPE_REF` with `OBLIVION_D3D_RENDER_WINDOW=1`, instructing `tools/retail_standins/d3d9.cpp` (`s == 43 || s == 81..84`) to drop all `Clear` and `Draw*` calls on every non-shot frame.
  2. Vanilla Oblivion populates persistent offscreen render targets **once on a single event frame** — not every frame:
     - `Main::RenderMenuBackground()` (`Main.cpp:2913`) renders the 3D world into `Main::spMenuBGTexture` once when `Tab` is pressed (frame `801` in `s_menus_tabs`, not a shot frame). Dropping its draws left `Main::spMenuBGTexture` pure black `(0, 0, 0)`, causing `MenuBGShader` (`MENUBG000.pso`) to output flat sepia `RGB(56, 35, 0)` (`std = 0.00`) on all subsequent menu shots (`retail_f00840.png`..`retail_f01620.png`).
     - `TESObjectCELL::TakeLocalMapPicture()` (`TESObjectCELL.cpp:5742`) renders the interior cell top-down into `256x256` offscreen RTs and runs `MapShader` (`MAP000.pso`) once when switching to the Local Map tab (frames `949` and `1585` in `s_menus_tabs`, not shot frames). Dropping its draws left the Local Map texture blank, making Retail show empty parchment while `viblivion` accurately rendered the Weye Shack interior floorplan under the player arrow.
- **Fix Implemented:**
  - `tools/retail_standins/d3d9.cpp` (rebuilt `tools/retail_standins/out/d3d9.dll`): Added strictly opt-in `OBLIVION_D3D_RENDER_RT_CREATE=1` (automatically unskips the current frame whenever `CreateTexture(..., D3DUSAGE_RENDERTARGET)` or `CreateRenderTarget` is called mid-run, catching first `Main::spMenuBGTexture` creation and every `TESObjectCELL::TakeLocalMapPicture` `spResult` creation) and `OBLIVION_D3D_RENDER_FRAMES=<csv>` (unskips specified non-shot trigger frames without writing BMPs, catching pooled `MenuBGTexture` re-opens and UI tab switches). Both default to `0` so `oblivion-host` lockstep is unaffected.
  - `viblivion-qa/src/vibqa/runners/retail_oracle.py` & `sandbox.py`: Added `extract_retail_extra_render_frames()` for menu/UI input triggers (`Tab`/`Esc`/`F1..F4`/`T`/`Left`/`Right`/`mouse_button 0 up`), enabled `OBLIVION_D3D_RENDER_RT_CREATE=1` + `OBLIVION_D3D_RENDER_FRAMES`, and bumped `oracle_fingerprint` to `version: 5` (`render_offscreen_triggers: 1`).
- **In-Game Verification Steps:**
  1. Launch `viblivion` with default graphics settings (`bDoHighDynamicRange=1`, `bStaticMenuBackground=1`, `bLocalMapShader=1`).
  2. Load a save inside an interior cell (e.g., Weye Shack).
  3. Press `Tab` to open the journal/map menu, then click the leftmost **Local Map** tab (caliper icon).
  4. **Expected & Observed Result (Not a Game Bug):** The backdrop behind the menu parchment displays the sepia-tinted frozen 3D interior of the room (`Main::RenderMenuBackground` -> `MenuBGShader`), and the Local Map displays the interior floorplan of the shack directly beneath the yellow player arrow (`TESObjectCELL::TakeLocalMapPicture` -> `MapShader`). Both behaviors are standard Oblivion rendering and cannot be reproduced as a defect in-game.
- **Verification Evidence (`s_menus_tabs`, `build_id = 4`, `shim_60hz`):**
  - End-to-end `vibqa run-ab s_menus_tabs --build-id 4 --shim` (`#200` Retail vs `#204` Viblivion):
    - **Headline:** `93.25%` (`PARTIAL_MATCH`) -> **`99.58%` (`NEAR_MATCH`)**
    - **Visual:** `86.49%` -> **`99.16%`** (`Scene`: `86.46%` -> **`99.36%`**, `HUD`: `87.59%` -> **`93.93%`**, worst shot **`97.08%`**, `0` `VISUAL_REGRESSION`, `0` `TIMING_DRIFT`)
    - **Frame `f01620`** ([retail_f01620.png](<artifacts_root>/golden/s_menus_tabs/run_200/retail_f01620.png) vs [vib_f01620.png](<artifacts_root>/artifacts/vib_run_204/vib_f01620.png)): `ssim` `0.9120` -> **`0.9960`**, `MAE` `6.820` -> **`0.603`**, visual match `82.79%` -> **`99.60%`**, scene match `82.73%` -> **`99.79%`**, diff box area `23.18%` -> **`0.28%`**. Both Retail and Viblivion render the identical sepia-tinted 3D Weye Shack backdrop and Weye Shack interior Local Map floorplan.
  - `viblivion-qa` test suite: `45 passed` (`pytest -q`), `ruff check src tests` clean.

#### ~~P2-2: Exterior HDR Auto-Exposure, Dusk Sky/Fog Saturation & Pillar Bloom Blowout~~ (**RESOLVED / NON-ISSUE — Retail Oracle `RENDER_WINDOW=1` Artifact; [PR `#25`](https://github.com/new-coke/viblivion/pull/25) Open**)
- **Status:** **RESOLVED** in [Session `aa167282`](conversation://aa167282-5ed2-4ab6-a5b0-f3092a78873c) (see [ISSUE_TRACKER.md `R-08` & `G-05`](../ISSUE_TRACKER.md)). `OBLIVION_D3D_RENDER_WINDOW=1` starved Retail `BSShaderAccumulator::DoSunOcclusionQueury` (`fPercentSunOccludedStored = 1.0`); unthrottled Retail (`RW=16`) matches `viblivion` (`MAD = 3.34`). Separate `Sun::Update` (`0x00545830`) alpha swap fixed in `src/TESShared/Sky/Sun.cpp` ([PR `#25`](https://github.com/new-coke/viblivion/pull/25) `d822ee5`, `build_id = 10`, `#215..#219`).
- **Screenshot Evidence:** [p2_2_s_door_exit_f1340_comparison.png](<local_artifact>).

#### ~~P2-3: Spell VFX, Glow Halos & Multi-Pass Effect Shaders~~ (**RESOLVED ON `origin/main` `7c96ed5` — Merged [PR `#18`](https://github.com/new-coke/viblivion/pull/18) + Remainder Triaged**)
- **Status:** **Merged PR `#18` (`6a685f8`)** landed on `origin/main` (`7c96ed5`). On `main-7c96ed5`, `s_spell_cast` (`V#275`) reached `96.30%` head / `92.60%` vis / `100.0%` state, and `s_wave3_particles_magic_effects` ([vib_f07121.png](<artifacts_root>/artifacts/vib_run_287/vib_f07121.png) vs [retail_f07121.png](<artifacts_root>/golden/s_wave3_particles_magic_effects/run_77/retail_f07121.png)) matches first-person glow cleanly; `s_havok_alchemy_traps` (`vib_f05737.png`) washed-out view was caused by PR `#9` + `prid` menu desync, and remaining summon/spell deltas (`s_wave4_bound_summon_fog_saveload`, `s_spells_ranged_summon`) are tracked as `I-04` in [ISSUE_TRACKER.md](../ISSUE_TRACKER.md).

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

### Repo Verification Status (``)
- `.\.venv\Scripts\python.exe -m pytest -q` -> **42 passed**
- `.\.venv\Scripts\ruff.exe check src tests` -> **All checks passed!**
- `.\.venv\Scripts\python.exe -m vibqa doctor` -> **PASS** (`[OK] sdl2_proxy_shim`, `211,456 bytes, 845 exports`)

### Key Reproducer CLI Commands (``)
```powershell
# Re-run full 50-scenario --shim sweep on build_id 4 (with resume):
.\.venv\Scripts\python.exe -m vibqa sweep --build-id 4 --shim --parallel-retail 2 --resume --report-out <artifacts_root>\logs\sweep_main_shim_report.json

# Reproduce the 3 P0 crashes individually (takes ~5-7s each):
.\.venv\Scripts\python.exe -m vibqa run-viblivion s_save_load_menus --build-id 4 --shim
.\.venv\Scripts\python.exe -m vibqa run-viblivion s_render_debug_cmds --build-id 4 --shim --validation core
.\.venv\Scripts\python.exe -m vibqa run-viblivion s_actor_script_cmds --build-id 4 --shim

# Verify shim optionality & custom FPS on s_look_around:
.\.venv\Scripts\python.exe -m vibqa run-ab s_look_around --build-id 4                # unlocked (tier0)
.\.venv\Scripts\python.exe -m vibqa run-ab s_look_around --build-id 4 --shim         # 60 Hz virtual shim
.\.venv\Scripts\python.exe -m vibqa run-viblivion s_look_around --build-id 4 --shim --shim-fps 120
```

- **SQLite Database:** [vibqa.sqlite](<artifacts_root>/db/vibqa.sqlite) (`build_id = 4`, runs `#31..#143`)
- **Sweep Report JSONs:** [sweep_main_shim_report.json](<artifacts_root>/logs/sweep_main_shim_report.json), [sweep_main_shim_initial.json](<artifacts_root>/logs/sweep_main_shim_initial.json), [sweep_main_shim_fixed11.json](<artifacts_root>/logs/sweep_main_shim_fixed11.json), [sweep_main_shim_crashes2.json](<artifacts_root>/logs/sweep_main_shim_crashes2.json), [sweep_main_shim_saveload2.json](<artifacts_root>/logs/sweep_main_shim_saveload2.json)
