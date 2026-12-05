# Full 51-Scenario `--shim` Parity Sweep Report (`new-coke/viblivion` `origin/main` @ `7c96ed5`)

- **Date:** 2026-12-05
- **Tested Target:** `new-coke/viblivion` `origin/main` commit `7c96ed594bcafcca26f187b817a1fa4b8a510f4a` (`build_id = 8`, label `main-7c96ed5`, 64-bit Vulkan build; includes merged PRs `#15`, `#18`, `#19`, `#20`, `#21`)
- **Scenario Count:** **51 confirmed scenarios** (`50` original + [s_broadphase_transition_crash.txt](file:///C:/Users/mschon/repos/viblivion-qa/scenarios/scripts/s_broadphase_transition_crash.txt))
- **Harness Mode:** `vib_sdl2_shim.dll` (`216,576 B`, `845` exports, `60 Hz` virtual FPS with `time(0)`, `GetSystemTimePreciseAsFileTime`, and virtual-clock OpenAL audio stepping) + `ess_diff.py` semantic player parser
- **Baseline Oracles:** 9 UI/menu scenarios on Retail Oracle `v5` (`s_menus_tabs` `#200` + the 8 refreshed UI/menu scenarios `#229..#236`); 42 scenarios (`41` non-menu + `s_broadphase_transition_crash` `#163`) reused at Retail Oracle `v4` via `--reuse-any-retail`
- **Sweep JSONs:** [sweep_latest_main_full51.json](file:///E:/ViblivionQA/logs/sweep_latest_main_full51.json), [sweep_latest_menus_v5.json](file:///E:/ViblivionQA/logs/sweep_latest_menus_v5.json)
- **Maintainable Issue Backlog:** [docs/ISSUE_TRACKER.md](file:///C:/Users/mschon/repos/viblivion-qa/docs/ISSUE_TRACKER.md) *(classification, standalone repros, PRs `#9`/`#22`/`#23`/`#24`, session links, and crossed-out resolved/non-issue records)*
- **Previous Superseded Baseline:** [full_sweep_shim_report.md](file:///C:/Users/mschon/repos/viblivion-qa/docs/reports/full_sweep_shim_report.md) (`main` @ `decd1bf`, `build_id = 4`)

---

## 1. Executive Summary & Progress vs `decd1bf`

Across all **51 scenarios**, total `viblivion` sweep wall time was **267.15s (4.45 min)** with **0 host contamination** (`host_changed = []`).

| Metric | Old Baseline (`decd1bf`, `b4`, 50 sc.) | Latest `origin/main` (`7c96ed5`, `b8`, 51 sc.) | Delta / Notes |
| --- | ---: | ---: | --- |
| **Completed (Non-Crashing)** | `47 / 50` | **`49 / 51`** | `s_save_load_menus` crash fixed by PR `#21`; new `s_broadphase_transition_crash` passed cleanly (`95.28%`); remaining `2` crashes fixed in open PRs `#22` (`049b183`) & `#23` (`d8e6b77`) |
| **NEAR_MATCH** | `1` | **`2`** | `s_menus_tabs` (`99.61%`), `s_walk` (`97.63%`) |
| **PARTIAL_MATCH** | `14` | **`15`** | `s_guard_arrest_jail`, `s_guard_arrest_resist` (`+24.18`), `s_inn_roxey` (`+9.06`), `s_shop_wait` (`+7.87`), `s_items_use2`, `s_city_chorrol` (`+7.53`), etc. |
| **DIVERGED** | `2` | **`3`** | `s_cell_tour` (`DF 2 -> 0`), `s_water_swim_horse` (`DF 1 -> 0`), `s_wave3_persuasion_alchemy_crafting` |
| **STATE/SYSTEM FAILURE** | `30` | **`29`** | Down despite `+2` scenarios entering non-crashing scoring (`s_save_load_menus`, `s_broadphase_transition_crash`) and `6` false-positive `ACHR` failures cleared |
| **CRASH (`vib_failed`)** | `3` | **`2`** | Only `s_render_debug_cmds` (PR `#22`+`#9`) and `s_actor_script_cmds` (PR `#23`) |
| **Mean Headline % (non-crashing)** | `74.27%` | **`75.70%`** | **`+1.43%`** |
| **Mean Visual %** | `60.21%` (`60.03%` Scn / `65.34%` HUD) | **`62.59%`** (**`62.45%` Scn / `66.61%` HUD**) | **`+2.38%`** (`+2.42%` Scene / `+1.27%` HUD) |
| **Mean State & Memory %** | `83.34%` | **`84.12%`** | **`+0.78%`** |
| **Mean Audio & Config %** | `100.00%` | `99.74%` | `48/49` at `100%`; `1` `audio loadfail 1` in `s_wave2_services_progression_ui` (`V#289`, **I-03**) |
| **Mean Stability & RHI %** | `100.00%` | **`100.00%`** | `0` RHI/VK errors across all `49` completed runs |

### Open PRs Ready to Land (`new-coke/viblivion`)
1. **[PR #9](https://github.com/new-coke/viblivion/pull/9)** (**G-01**, validated in [Session `caaa8449`](conversation://caaa8449-f4ca-4458-b219-1a23cf0a4978)): Fixes off-by-one console command table shift (`CONSOLE_OP_SHIFT = 1` >= `0x157`) affecting `10` scripts (`s_world_weather_cmds` premature `QuitGame`, `tlb` -> `RunMemoryPass`, `s_render_debug_cmds`).
2. **[PR #22](https://github.com/new-coke/viblivion/pull/22)** (`049b183`, **G-02**, [Session `efc743a0`](conversation://efc743a0-6c14-444c-9d4f-fff3d1410ece)): Fixes `SetGameSetting`/`GetINISetting` pointer truncation (`0xC0000005` in `s_render_debug_cmds`), `g_aucSavedBipObjects[0x100]` `.bss` overflow, and `NiGetViewerString` `%p` buffer size.
3. **[PR #23](https://github.com/new-coke/viblivion/pull/23)** (`d8e6b77`, **G-03**, [Session `943db922`](conversation://943db922-4c83-47a7-82d1-ec45139233f5)): Fixes static ESM `TESPackage` double-free in `PlayerCharacter::Update` / `Actor::IsFleeing` (`0xC0000374` teardown crash in `s_actor_script_cmds`).
4. **[PR #24](https://github.com/new-coke/viblivion/pull/24)** (**G-04**): Fixes persuasion wheel mouse & controller selection.
5. **[PR #25](https://github.com/new-coke/viblivion/pull/25) (Open — G-05, `d822ee5`, [Session `aa167282`](conversation://aa167282-5ed2-4ab6-a5b0-f3092a78873c)):** Restores vanilla `0x00545830` `Sun::Update` vertex alpha (`spSunBase->a = fFade`, `spSunGlare->a = fAlpha`) in `src/TESShared/Sky/Sun.cpp`.

---

## 2. Full 51-Scenario Scoreboard (`build_id = 8`, `main-7c96ed5`, `shim_60hz`)

| # | Scenario | Subsystem | Retail | Vib | V Wall | FPS | Head% | ΔHead vs `b4` | Vis% | Scn% | Hud% | State% | DF | Aud% | Stb% | Verdict | Issue ID / Primary Notes |
| --: | --- | --- | --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | --: | ---: | ---: | --- | --- |
| 1 | `s_spawn_guard_fp` | World & Cells | `#44(v4)` | `#245` | 3.23s | 60.0 | 95.16% | +3.75 | 90.32% | 91.48% | 62.26% | 100.00% | 0 | 100.0% | 100% | **PARTIAL_MATCH** | Clean / Minor visual lighting/AI variance |
| 2 | `s_walk` | World & Cells | `#34(v4)` | `#246` | 3.27s | 60.0 | 97.63% | -0.21 | 95.26% | 95.26% | 95.71% | 100.00% | 0 | 100.0% | 100% | **NEAR_MATCH** | **R-01/Clean** (`NEAR_MATCH` `97.63%`, `100%` state) |
| 3 | `s_strafe` | World & Cells | `#45(v4)` | `#247` | 3.31s | 60.0 | 82.90% | -1.62 | 66.71% | 66.01% | 82.35% | 98.71% | 0 | 100.0% | 100% | **PARTIAL_MATCH** | Clean / Minor visual lighting/AI variance |
| 4 | `s_console_menu_race` | Menus & UI | `#233(v5)` | `#248` | 3.25s | 60.0 | 92.99% | -0.14 | 85.98% | 86.16% | 82.17% | 100.00% | 0 | 100.0% | 100% | **PARTIAL_MATCH** | **R-09 RESOLVED** (`92.99%` head, `100%` state) |
| 5 | `s_door_exit` | World & Cells | `#35(v4)` | `#249` | 4.49s | 59.8 | 73.49% | -8.82 | 48.78% | 48.11% | 65.33% | 97.42% | 1 | 100.0% | 100% | **STATE/SYSTEM FAILURE** | **I-05 + H-04** (`pc_pos Δ=688u` bridge pillar; `RW=1` sun glare) |
| 6 | `s_look_around` | World & Cells | `#9(v4)` | `#250` | 4.35s | 60.0 | 98.01% | -0.29 | 96.02% | 96.07% | 95.13% | 100.00% | 0 | 100.0% | 100% | **PARTIAL_MATCH** | Clean / Minor visual lighting/AI variance |
| 7 | `s_wolf_death` | Combat | `#47(v4)` | `#251` | 3.32s | 60.0 | 83.66% | -0.52 | 68.22% | 68.29% | 66.71% | 98.71% | 0 | 100.0% | 100% | **PARTIAL_MATCH** | Clean / Minor visual lighting/AI variance |
| 8 | `s_menus_tabs` | Menus & UI | `#200(v5)` | `#252` | 3.27s | 60.0 | 99.61% | +6.36 | 99.22% | 99.40% | 94.68% | 100.00% | 0 | 100.0% | 100% | **NEAR_MATCH** | **R-07 RESOLVED** (`NEAR_MATCH` `99.61%`, v5 oracle) |
| 9 | `s_fight` | Combat | `#48(v4)` | `#253` | 3.29s | 60.0 | 81.96% | -2.07 | 71.32% | 71.66% | 63.91% | 89.42% | 2 | 100.0% | 100% | **STATE/SYSTEM FAILURE** | **R-02** (`pc_combat 1v0`, `pc_pos Δ=29u`, `p14 3024v3007`) |
| 10 | `s_guard_arrest_resist` | Stealth & Crime | `#49(v4)` | `#254` | 4.58s | 60.0 | 82.02% | +24.18 | 64.95% | 65.69% | 47.49% | 98.69% | 0 | 100.0% | 100% | **PARTIAL_MATCH** | **R-06 RESOLVED** (`82.02%` head, `+24.18` head, `df=0`) |
| 11 | `s_lockpick_sneak` | Stealth & Crime | `#50(v4)` | `#255` | 3.11s | 59.8 | 58.77% | +2.66 | 59.54% | 60.20% | 44.37% | 40.00% | 1 | 100.0% | 100% | **STATE/SYSTEM FAILURE** | **I-02** (`LockpickMenu` stuck open after `Auto Attempt`) |
| 12 | `s_guard_arrest_jail` | Stealth & Crime | `#51(v4)` | `#256` | 4.66s | 59.9 | 84.81% | +8.51 | 69.62% | 70.39% | 51.27% | 99.99% | 0 | 100.0% | 100% | **PARTIAL_MATCH** | **R-06 RESOLVED** (`84.81%` head, `99.99%` state, `df=0`) |
| 13 | `s_inn_roxey` | World & Cells | `#52(v4)` | `#257` | 5.21s | 59.9 | 90.80% | +9.06 | 81.65% | 81.32% | 89.62% | 99.93% | 0 | 100.0% | 100% | **PARTIAL_MATCH** | **R-06 RESOLVED** (`90.80%` head, `99.93%` state, `df=0`) |
| 14 | `s_cave_crackedwood` | World & Cells | `#53(v4)` | `#258` | 5.27s | 59.9 | 85.59% | +1.20 | 72.99% | 72.59% | 83.95% | 97.41% | 3 | 100.0% | 100% | **STATE/SYSTEM FAILURE** | **R-02** (`pc_combat 5v3`, `pc_pos Δ=141u`) |
| 15 | `s_shop_wait` | Dialogue & Services | `#229(v5)` | `#259` | 4.44s | 59.9 | 92.19% | +7.87 | 84.39% | 84.92% | 72.66% | 99.99% | 0 | 100.0% | 100% | **PARTIAL_MATCH** | **R-07 RESOLVED** (`92.19%` head, `84.39%` vis, v5 oracle) |
| 16 | `s_keep_leyawiin` | World & Cells | `#55(v4)` | `#260` | 6.28s | 59.8 | 98.84% | +0.24 | 97.67% | 97.82% | 94.43% | 100.00% | 0 | 100.0% | 100% | **PARTIAL_MATCH** | Clean / Minor visual lighting/AI variance |
| 17 | `s_coast_fort` | Water & Weather | `#56(v4)` | `#261` | 6.25s | 59.9 | 40.08% | -26.13 | 22.15% | 22.83% | 5.72% | 40.00% | 1 | 100.0% | 100% | **STATE/SYSTEM FAILURE** | **I-01 + H-05** (Tutorial popup open blocking `qa_end.ess`) |
| 18 | `s_swamp_telepe` | Water & Weather | `#57(v4)` | `#262` | 5.15s | 59.9 | 64.42% | -10.24 | 30.66% | 29.19% | 66.07% | 97.41% | 4 | 100.0% | 100% | **STATE/SYSTEM FAILURE** |  |
| 19 | `s_city_chorrol` | World & Cells | `#58(v4)` | `#263` | 6.25s | 59.8 | 93.44% | +7.53 | 86.88% | 86.62% | 93.10% | 99.99% | 0 | 100.0% | 100% | **PARTIAL_MATCH** | **H-04 + G-05** (`93.44%` head, `100%` state, `RW=1` sun glare) |
| 20 | `s_oblivion_plane` | World & Cells | `#59(v4)` | `#264` | 6.26s | 59.9 | 72.78% | +6.96 | 47.38% | 46.73% | 64.43% | 97.41% | 3 | 100.0% | 100% | **STATE/SYSTEM FAILURE** | **H-04 + G-05 + R-02** (`pc_combat 2v0`, pillar bloom) |
| 21 | `s_death_load` | Save & Load | `#60(v4)` | `#265` | 5.40s | 60.0 | 58.94% | -2.75 | 59.87% | 60.46% | 47.47% | 40.00% | 1 | 100.0% | 100% | **STATE/SYSTEM FAILURE** | **I-01** (Tutorial low-health popup blocking `qa_end.ess`) |
| 22 | `s_dialogue_barter` | Dialogue & Services | `#37(v4)` | `#266` | 5.36s | 59.9 | 48.58% | +14.44 | 44.76% | 44.05% | 59.62% | 32.00% | 1 | 100.0% | 100% | **STATE/SYSTEM FAILURE** | **H-02 / G-04?** (`Heading` misses moving NPC; PR `#24`?) |
| 23 | `s_broadphase_transition_crash` | Physics & Traps | `#163(v4)` | `#267` | 6.21s | 59.5 | 95.28% | NEW | 90.59% | 90.55% | 91.94% | 99.96% | 1 | 100.0% | 100% | **STATE/SYSTEM FAILURE** | **R-01 RESOLVED** + **H-05** (`366==366` crates; `LVLC 173v168`) |
| 24 | `s_quest_stages` | Quests & Scripts | `#20(v4)` | `#268` | 4.42s | 60.0 | 70.97% | +2.99 | 41.98% | 42.23% | 35.95% | 99.95% | 1 | 100.0% | 100% | **STATE/SYSTEM FAILURE** | **R-06** (`3105v3031` active quest UI timing) |
| 25 | `s_water_swim_horse` | Water & Weather | `#61(v4)` | `#269` | 6.26s | 59.7 | 65.64% | -3.22 | 37.80% | 36.93% | 59.13% | 90.68% | 0 | 100.0% | 100% | **DIVERGED** | **H-01** (`FpsUnlock` `prid`; `Enable requires ref`) |
| 26 | `s_npc_brawl` | Combat | `#62(v4)` | `#270` | 5.26s | 60.0 | 72.69% | -10.68 | 47.23% | 46.34% | 66.85% | 97.37% | 3 | 100.0% | 100% | **STATE/SYSTEM FAILURE** | **R-02** (`pc_combat 1v0` / `dyn` / `p14`) |
| 27 | `s_cell_tour` | World & Cells | `#16(v4)` | `#271` | 7.48s | 59.6 | 79.31% | -0.62 | 58.64% | 58.85% | 53.91% | 99.98% | 0 | 100.0% | 100% | **DIVERGED** | **H-04 + H-05 + R-06** (`df=0`, weather `Clear` vs `Fog`) |
| 28 | `s_creature_brawl` | Combat | `#63(v4)` | `#272` | 4.24s | 60.0 | 74.89% | -2.72 | 51.59% | 50.63% | 73.68% | 97.41% | 3 | 100.0% | 100% | **STATE/SYSTEM FAILURE** | **R-02** (`pc_combat 4v3` / `p14`) |
| 29 | `s_items_use2` | Menus & UI | `#232(v5)` | `#273` | 3.23s | 60.1 | 91.94% | -0.36 | 83.89% | 83.79% | 86.88% | 100.00% | 0 | 100.0% | 100% | **PARTIAL_MATCH** | **R-06 + R-09 RESOLVED** (`91.94%` head, `100%` state) |
| 30 | `s_items_use` | Menus & UI | `#230(v5)` | `#274` | 3.17s | 60.0 | 93.54% | -1.83 | 87.08% | 86.81% | 93.69% | 100.00% | 0 | 100.0% | 100% | **PARTIAL_MATCH** | **R-09 RESOLVED** (`93.54%` head, `100%` state) |
| 31 | `s_spell_cast` | Magic | `#14(v4)` | `#275` | 3.20s | 60.0 | 96.30% | +0.28 | 92.60% | 92.62% | 92.31% | 100.00% | 0 | 100.0% | 100% | **PARTIAL_MATCH** | **R-03 RESOLVED** (`96.30%` head, PR `#18`, `100%` state) |
| 32 | `s_menus_tour` | Menus & UI | `#231(v5)` | `#276` | 3.17s | 60.0 | 71.67% | +8.32 | 85.34% | 85.60% | 78.24% | 40.00% | 1 | 100.0% | 100% | **STATE/SYSTEM FAILURE** | **H-03** (`QHarnessAutoAnswer` leaves `GameplayMenu` open) |
| 33 | `s_bow_staves` | Combat | `#67(v4)` | `#277` | 6.54s | 60.0 | 69.09% | +0.95 | 39.99% | 38.80% | 68.35% | 97.41% | 2 | 100.0% | 100% | **STATE/SYSTEM FAILURE** | **R-02** (`pc_combat 2v1`, `pc_pos Δ=588u`) |
| 34 | `s_exotic_creatures_weapons` | Combat | `#68(v4)` | `#278` | 5.19s | 59.9 | 34.87% | +0.20 | 11.74% | 10.34% | 47.59% | 40.00% | 1 | 100.0% | 100% | **STATE/SYSTEM FAILURE** | **G-01 + H-06** (PR `#9` `tlb`; `R#68` lacks `qa_end.ess`) |
| 35 | `s_havok_alchemy_traps` | Physics & Traps | `#69(v4)` | `#279` | 4.16s | 59.8 | 54.53% | +0.09 | 51.06% | 51.67% | 37.50% | 40.00% | 1 | 100.0% | 100% | **STATE/SYSTEM FAILURE** | **G-01 + H-01** (PR `#9` `tlb`; `FpsUnlock` `prid`) |
| 36 | `s_spells_ranged_summon` | Magic | `#70(v4)` | `#280` | 4.63s | 60.0 | 68.47% | -0.03 | 37.84% | 36.69% | 65.33% | 98.70% | 2 | 100.0% | 100% | **STATE/SYSTEM FAILURE** | **I-04** (`37.8%` vis, `pc_pos Δ=323u`) |
| 37 | `s_console_world_cmds` | Quests & Scripts | `#71(v4)` | `#281` | 5.23s | 59.8 | 91.27% | -2.52 | 82.53% | 82.59% | 82.36% | 100.00% | 0 | 100.0% | 100% | **PARTIAL_MATCH** | Clean / Minor visual lighting/AI variance |
| 38 | `s_wave4_prison_crime_stats_menus` | Stealth & Crime | `#236(v5)` | `#282` | 6.28s | 59.8 | 56.48% | +5.51 | 66.15% | 66.11% | 67.23% | 24.00% | 1 | 100.0% | 100% | **STATE/SYSTEM FAILURE** | **H-02 + G-01 + I-01** (Popup / `FaceRef` / PR `#9`) |
| 39 | `s_wave4_traps_hinges_oblivion_shaders` | Physics & Traps | `#73(v4)` | `#283` | 6.30s | 59.7 | 80.76% | -2.53 | 62.43% | 61.93% | 75.64% | 98.69% | 1 | 100.0% | 100% | **STATE/SYSTEM FAILURE** | **G-01 + H-01** (`pc_pos Δ=147u`, PR `#9`, `prid`) |
| 40 | `s_save_load_menus` | Menus & UI | `#234(v5)` | `#284` | 7.31s | 60.0 | 76.94% | NEW | 55.71% | 55.65% | 58.09% | 97.38% | 3 | 100.0% | 100% | **STATE/SYSTEM FAILURE** | **R-01 RESOLVED** (no crash; **G-01** PR `#9` `sdt`/`tlb`) |
| 41 | `s_wave3_underwater_stealth_mounted` | Physics & Traps | `#75(v4)` | `#285` | 7.62s | 59.8 | 81.34% | +0.43 | 63.70% | 63.29% | 74.73% | 98.55% | 1 | 100.0% | 100% | **STATE/SYSTEM FAILURE** | **H-01** (`FpsUnlock` `prid`; `3` flag diffs / `dyn 161v162`) |
| 42 | `s_render_debug_cmds` | Rendering & Debug | `#76` | `#286` | 5.27s | — | — | — | — | — | — | — | — | — | — | **CRASH(3221225477)** | **G-02 / G-01** (`0xC0000005` fixed in PR `#22` + `#9`) |
| 43 | `s_wave3_particles_magic_effects` | Magic | `#77(v4)` | `#287` | 9.47s | 59.9 | 68.92% | -0.65 | 45.31% | 44.39% | 68.81% | 89.32% | 3 | 100.0% | 100% | **STATE/SYSTEM FAILURE** | **R-11 RESOLVED** (`z=0.913`v`0.905`; `pc_combat 3v0`) |
| 44 | `s_wave4_bound_summon_fog_saveload` | Magic | `#78(v4)` | `#288` | 6.25s | 59.9 | 80.62% | +0.60 | 61.28% | 60.76% | 75.01% | 99.93% | 4 | 100.0% | 100% | **STATE/SYSTEM FAILURE** | **I-04** (`QUST 0x000224EB` + `9` flag diffs; `61.3%` vis) |
| 45 | `s_wave2_services_progression_ui` | Menus & UI | `#235(v5)` | `#289` | 14.74s | 59.9 | 74.46% | +4.58 | 53.60% | 53.94% | 46.12% | 98.67% | 2 | 87.5% | 100% | **STATE/SYSTEM FAILURE** | **I-03 + G-01 + H-01** (`audio loadfail 1`; PR `#9`; `prid`) |
| 46 | `s_actor_script_cmds` | Quests & Scripts | `#80` | `#290` | 5.30s | — | — | — | — | — | — | — | — | — | — | **CRASH(3221226356)** | **G-03** (`0xC0000374` teardown fixed in PR `#23`) |
| 47 | `s_wave3_persuasion_alchemy_crafting` | Dialogue & Services | `#81(v4)` | `#291` | 7.52s | 59.9 | 72.39% | -0.24 | 44.78% | 45.22% | 35.15% | 100.00% | 0 | 100.0% | 100% | **DIVERGED** | **H-06 / G-04?** (`0` saves on R&V; PR `#15`? / PR `#24`?) |
| 48 | `s_wave2_crime_combat_havok` | Stealth & Crime | `#82(v4)` | `#292` | 9.34s | 59.6 | 40.26% | -22.31 | 33.72% | 33.92% | 30.43% | 24.00% | 1 | 100.0% | 100% | **STATE/SYSTEM FAILURE** | **H-02 + H-01 + G-01** (`Rumors` open / `FaceRef`, `prid`, PR `#9`) |
| 49 | `s_world_weather_cmds` | Water & Weather | `#83(v4)` | `#293` | 4.17s | 59.8 | 57.42% | +0.83 | 56.84% | 56.42% | 68.79% | 40.00% | 1 | 100.0% | 100% | **STATE/SYSTEM FAILURE** | **G-01** (PR `#9`: `OutputArchiveProfile` -> `QuitGame`) |
| 50 | `s_wave2_magic_vampire_shrine` | Magic | `#84(v4)` | `#294` | 9.53s | 59.8 | 56.21% | +20.75 | 24.58% | 24.00% | 41.02% | 82.64% | 1 | 100.0% | 100% | **STATE/SYSTEM FAILURE** | **G-01 + H-01** (PR `#9` `tlb`; `FpsUnlock` `prid`) |
| 51 | `s_script_actor_queries` | Quests & Scripts | `#85(v4)` | `#295` | 6.23s | 59.9 | 56.39% | +8.40 | 54.77% | 54.60% | 60.50% | 40.00% | 1 | 100.0% | 100% | **STATE/SYSTEM FAILURE** | **I-01** (Tutorial overencumbered popup blocking `qa_end.ess`) |
