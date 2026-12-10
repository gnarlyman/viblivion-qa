# Historical Validation Milestones (`2026-12-06` – `2026-12-07`)

> Archived narrative milestones migrated out of [`docs/ISSUE_TRACKER.md`](../ISSUE_TRACKER.md) so the tracker stays scannable.

## Section F — Live Validation Observations, Scenario Promotions & Steamless Oracle Config (`2026-12-06`)

### 1. Steamless Retail Oracle Configuration ([config.toml](../../config.toml))
- [config.toml:5](../../config.toml#L5) pins `retail_exe = "C:\\Users\\user\\repos\\workstation\\oblivion_run\\Oblivion.unpacked.exe"` (Steamless-unpacked vanilla 1.2.0416 binary).
- [retail_oracle.py:323-338](../../src/vibqa/runners/retail_oracle.py#L323-L338) copies `Oblivion.unpacked.exe` to `<sandbox>\Oblivion.exe` with `steam_appid.txt` (`22330`), `Plugins.txt`/`DLCList.txt`, `weye.ess`, and `oblivion-host` Retail stand-ins (`d3d9.dll`, `dinput8.dll`, `binkw32.dll`, `dsound.dll`), avoiding SteamStub DRM unpack/startup variance without modifying game logic.

### 2. Worker A Live Observations (Retail `v7` vs Viblivion `b13` `--shim`)
- **`s_progression_21skills_levelup` (`R#492` vs `V#493`) — PROMOTED TO `confirmed`:** **`98.46%` headline**, `0` console errors; exercises all 21 skills (`AdvSkill` + `fSkillUsage`), `StatsMenu`, `LevelUpMenu`, and `LogPlayerStats` + `save qa_end` cleanly ([scenarios/index.json](../../scenarios/index.json)).
- **`s_combat_formulas_deterministic` (`R#496` vs `V#497`) — PROMOTED TO `confirmed`:** **`97.21%` headline**, **`99.99%` save match** (`0` discrete failures), Health progression `20.00 -> 18.56 -> 12.81` verified against frozen Wolf (`0006E912` / `FF0008FD`). **Visual Observation (`f02208`):** Viblivion renders a noticeably **fainter floor blood decal** than Retail in `f02208` (flagged for decal alpha / depth-bias follow-up alongside `G-14`).
- **`s_render_material_decal_zoo_locked` (`R#506` vs `V#507`) — KEPT `unconfirmed`:** **`99.89%` save match** (`0` discrete failures), `0` console errors; interior and exterior Clear weather shots pass. **Observations:**
  1. **Exterior brightness offset:** Viblivion renders `+4.0..+4.9` RGB brighter than Retail in `WeyeExterior`.
  2. **Wolf placement (`0xFF0008FE`):** Spawned Wolf wandered/relocated off-screen in `WeyeExterior`, causing `f02645` to miss the wolf blood decal surface (remains `unconfirmed` until deterministic wolf restraint/placement is fixed).

### 3. Authored Wave 3 & Wave 3B Scenarios Added (`+10` `unconfirmed` -> `65` Total)
- **Wave 3 (`6`, `unconfirmed`):** `s_economy_barter_haggle_services`, `s_facegen_racemenu_chargen`, `s_books_scrolls_keybind_tags`, `s_crime_bounty_jail_stolen_confiscation`, `s_magic_resist_reflect_chameleon_dispel`, `s_crafting_spellmaking_enchant_sigil`.
- **Wave 3B (`4`, `unconfirmed`):** `s_display_widescreen_msaa_bloom_matrix` (1280x720 MSAA4 HDR default override), `s_unlocked_fps_240hz_simulation_parity` (`60` vs `240` Hz target), `s_weather_dawn_cloudy_overcast_audio` (opted out of `--weather-sync` in [weather_sync.py:14-21](../../src/vibqa/weather_sync.py#L14-L21) to preserve explicit Dawn/Cloudy/Morning/Dusk/Overcast passes), and `s_obse_core_runtime` (`viblivion_only=true`).

---

## Carbon Overnight Validation & Stress Gates Summary (Stages 3A–3D)

*(Exercised on `release-v0.0.3` @ `eb4310b`, `build_id = 13`, `--shim` vs Retail `v7`, `2026-12-06`.)*

- **Promoted Scenarios (`54 -> 62` `confirmed`, `65` total in [scenarios/index.json](../../scenarios/index.json)):**
  - `s_progression_21skills_levelup` (`R#492`/`V#493`): **`98.46%` head**, **`99.78%` save**, `0` discrete fails.
  - `s_combat_formulas_deterministic` (`R#496`/`V#497`): **`97.21%` head**, **`99.87%` save**; confirmed fainter floor blood decal at `f02208` ([retail_f02208.png](<artifacts_root>/golden/s_combat_formulas_deterministic/run_496/retail_f02208.png) vs [vib_f02208.png](<artifacts_root>/artifacts/vib_run_497/vib_f02208.png), [diff_f02208.png](<artifacts_root>/artifacts/cmp_496_497/diff_f02208.png)).
  - `s_facegen_racemenu_chargen` (`R#512`/`V#513`): **`98.01%` head**, **`99.73%` save**.
  - `s_books_scrolls_keybind_tags` (`R#516`/`V#517`): **`96.05%` head**, **`99.90%` save**.
  - `s_magic_resist_reflect_chameleon_dispel` (`R#518`/`V#519`): **`88.56%` head**; Bandit aggro timing diff (`pc_pos` `79.42u`).
  - `s_weather_dawn_cloudy_overcast_audio` (`R#520`/`V#521`): **`98.48%` head** (`202` sounds / `5` voices / `2` music; [V#521 vib_f03750.png](<artifacts_root>/artifacts/vib_run_521/vib_f03750.png)).
  - `s_display_widescreen_msaa_bloom_matrix` (`R#528`/`V#529`): **`94.46%` head**; solo `1280x720 MSAA=4 + HDR=1` `V#531` `exit=0`.
  - `s_unlocked_fps_240hz_simulation_parity` (`R#538`/`V#539` `60 Hz`: **`88.64%` head**; `V#540` `240 Hz` exposes **`G-19`**; `R#534`/`V#535` HDR sun-glare diff).
  - `s_economy_barter_haggle_services` (`R#547`/`V#548`): **`86.37%` head**, `0` discrete fails.
  - `s_crafting_spellmaking_enchant_sigil` (`R#556`/`V#557`): **`98.82%` head**, `created_form_diffs=[]`.
- **Retained `unconfirmed` (`3`):**
  - `s_render_material_decal_zoo_locked` (`R#510`/`V#511` `90.52%`): `tai` before 1st unpaused frame skips Wolf `0xFF0008FE` 3D mesh load.
  - `s_crime_bounty_jail_stolen_confiscation` (`R#566`/`V#568` `80.48%`): `4` discrete fails from jail RNG + courtyard Conjurer combat + `0x00069475`; exposed **`G-18`** on `V#567` (`0xC0000374`) and `V#573` (`0xC0000005` @ `0x7b780`).
  - `s_obse_core_runtime` (Solo `V#569`): `OBSE Version 22.15`, `0` compile errors, `4/4` shots, `qa_end.ess` saved ([V#569 Harness.log](<artifacts_root>/artifacts/vib_run_569/Harness.log)); unconfirmed as Retail lacks OBSE.
- **Live UI / Visual Findings Confirmed:** Consistent `<= 4 px` HUD border clip (**`G-08`**) flagged by 4-region `region_scores` across `R#482..V#568`.
- **Cross-Save Round-Trip Gate (`vibqa cross-save`):**
  - `R#556 -> Viblivion b13`: `qa_roundtrip.ess` (`978,039 B`), **`97.47%` ESS match**, `2` discrete failures (`world_grid [-1, -1]` vs `[0, 0]` in interior `0x0002C178` `Praxographical Center`; `0x00000007` `NPC_` payload mismatch).
  - `V#493 -> Retail` (post-`H-19` fix): `qa_roundtrip.ess` (`1,066,091 B`), **`93.43%` ESS match**, `14/14` core checks (`pc_pos` `0.1928u`, `sky_weather` matched), `1` discrete failure (`0x00000007` `NPC_` same 7 spell irefs reordered).
  - `V#557 -> Retail` (post-`H-19` fix): `qa_roundtrip.ess` (`980,201 B`), **`97.46%` ESS match**, `13/14` core checks (`pc_pos` `0.3081u`, `sky_weather` matched, `created_forms=6`), `2` discrete failures (`world_grid [0, 0]` vs `[-1, -1]` in `0x0002C178`; `0x00000007` `NPC_` same 7 spell irefs reordered).
- **High-VA (`--high-va --guard-heap 2`), Micro-Fuzz & Audits:**
  - **High-VA (`high_va=1 reserved_mb=4095.88 regions=2`, no `GuardHeap.log`):** `V#486`, `V#570`, `V#571`, `V#572` all `exit=0`; `V#573` exposed **`G-18`** (`0xC0000005` @ `0x7b780`). *(`s_ai_packages` and `s_map_fast_travel` absent from `scenarios/`.)*
  - **`vibqa micro-fuzz` (`60 vs 240 Hz`, `b13`):** `av_math` (`2/2`, `0.0` stat delta, `99.9%/99.92%` ESS) and `skill_advancement` (`2/2`, `0.0` stat delta, `100.0%/99.9%` ESS) passed.
  - **`audit-coverage`:** `65` scenarios (`62` confirmed), menus `43/51 (84.3%)` (`13/13` menu cmds), console `215/269 (79.9%)`, obscript `293/368 (79.6%)`, obse `17/1524`, weather `10/10`, time `7/7`, macro hotspots `165` files (`141` `TES4_PTR64` = `346`, `43` `TES4_FPS_UNLOCK` = `144`).
  - **`audit-x64`:** `3,566` files scanned, `78` findings (`66` `HIGH PTR_TRUNC_CAST`, `8` `MEDIUM FPS_FLOAT_TIMER_RESET`, `2` `MEDIUM WARNING_SUPPRESSED_PTR_TRUNC`, `2` `MEDIUM VULKAN_PARITY_STUB`).
  - **Host Vulkan layers & PDBs:** `VK_LAYER_KHRONOS_profiles` and `VK_LAYER_KHRONOS_validation` not installed on host (`vulkaninfo.exe --summary` lists only NVidia + Valve Steam layers).

### 4. Full 63-Scenario `main-f3128e1` (`build_id = 16`, `v7_ws`) Sweep Milestone (`2026-12-06`)
- **Full Sweep Report:** [sweep_main_f3128e1_v7_ws_report.md](../../docs/reports/sweep_main_f3128e1_v7_ws_report.md) ([sweep_main_f3128e1_v7_ws.json](<artifacts_root>/artifacts/sweep_main_f3128e1_v7_ws.json)).
- **Confirmed Registry & Oracles:** `66` total scenarios (`63` `confirmed` with `s_alt_f4_quit_flash` + `s_triangle_pick_distance_scaling`; `3` `unconfirmed`), **`63/63` Retail `v7 + weather_sync=1` Goldens** refreshed via `Oblivion.unpacked.exe`, **`126/126` `host_clean=1`**, **`0` `'running'` DB rows**, end-to-end sweep wall **`697.00s` (`11m 37s`)** (`--parallel-retail 6 --parallel-viblivion 6` [**`H-20`**]).
- **Results Summary (`62/63` completed):** `4` `NEAR_MATCH` (including `s_alt_f4_quit_flash` `V#577` `97.66%` on merged **PR `#33`** `G-07` with `post_quit_presents=0`), `12` `PARTIAL_MATCH` (including fixed `s_quest_stages` `V#724` `92.07%` / `99.87%` save [**`H-12`**]), `3` `DIVERGED`, `43` `STATE/SYSTEM FAILURE`, `1` `CRASH` (`s_render_debug_cmds` `V#756` `G-01` PR `#9`; **`0` `G-18` shutdown crashes**). Mean Headline **`75.97%`**, Mean Visual **`69.98%`** (`+3.64 pp` overall vs `b13`, `+0.42 pp` on overlapping 50), Mean State **`74.21%`** (`62/62` `.pdb` telemetry `103..5,043` `shared_samples` + `2,393` `cell_mismatches` + **`H-21`** missed saves), Mean Save **`91.20%`** (`n=55`, med `99.46%`), Audio & Stability **`100.00%` (`62/62`)**, `G-08` HUD Pixel Gate **`26/702`**.

### 5. Full 63-Scenario `pr-stack-9-24-34-35` (`build_id = 18`, `v7_ws`) Open-PR Stack Sweep Milestone (`2026-12-06`)
- **Full Sweep & Build Comparison Report:** [sweep_pr_stack_9_24_34_35_v7_ws_report.md](../../docs/reports/sweep_pr_stack_9_24_34_35_v7_ws_report.md) ([sweep_pr_stack_9_24_34_35_v7_ws.json](<artifacts_root>/artifacts/sweep_pr_stack_9_24_34_35_v7_ws.json), [compare_b16_vs_pr_stack_9_24_34_35.json](<artifacts_root>/artifacts/compare_b16_vs_pr_stack_9_24_34_35.json)).
- **Build & Execution:** `vibqa build --pr 9,24,34,35` stacked **open upstream PRs `#9`, `#24`, `#34`, `#35`** (still unmerged upstream) on top of `origin/main @ f3128e1` (`head = eeab5ef`, `pe_audit.ok = True`, `4/4` `.pdb` RVAs, `975` shaders, `75` glyphs, `10` DLLs). Reused `63` `v7_ws` Retail Goldens; ran all `63` scenarios in **`357.00s` (`5m 57s`)** (`62/63` exited `0`, `1` crash `s_strafe` `V#775` `0xC0000374` [`G-21`], `63/63` `host_clean = 1`).
- **Results Summary (`b18` vs `b16`):**
  - **All-Compared (`n = 62`, Save `n = 56`):** Mean Headline `76.24% ->` **`78.62%`** (`+2.38 pp`), Mean Visual `70.53% ->` **`73.27%`** (`+2.74 pp`; Scene `73.02%` / HUD `79.36%`), Mean State `74.21% ->` **`77.11%`** (`+2.89 pp`), Mean Save `91.36% ->` **`95.04%`** (`+3.69 pp`), Audio & Stability **`100.00%` (`62/62`)**, HUD Pixel Gate **`27/706`**.
  - **Strict Paired (`n = 61`, Save `n = 55`):** Mean Headline `75.93% ->` **`78.48%`** (`+2.55 pp`), Mean Visual `70.16% ->` **`73.06%`** (`+2.91 pp`), Mean State `73.86% ->` **`77.00%`** (`+3.13 pp`), Mean Save `91.20% ->` **`94.96%`** (`+3.75 pp`).
  - **Direct `b16` vs `b18` (`vibqa compare-builds 16 18`):** `IDENTICAL = 9`, `IMPROVED_VS_RETAIL = 21`, `CRASH_FIXED = 1` (`s_render_debug_cmds`), `NEW_CRASH = 1` (`s_strafe` `V#775`), `REGRESSED_VS_RETAIL = 8` (`4` `-2.80 pp` `H-21` 1f load-boundary `cm` skew + `4` combat/UI timing diffs), `CHANGED = 23`; direct Visual mean **`87.99%`** (med `99.93%`, `0` telemetry `cm`).

### 6. Local All-Open-Issues Stack (`b27` / `b28`) & `audit-x64` v2 Static Hazard Scan (`2026-12-07`)
- **Worktrees & Builds (*LOCAL VERIFIED — NO PRs OPENED*):**
  - Standalone `local/resolved-open-issues` (`<artifacts_root>/worktrees/wt_resolved_all_open` @ `9879c09`): `27` commits ahead of `origin/main` `f3128e1` (`build_id = 27`, `local-resolved-main-v2`, `pe_audit.ok = True`).
  - Stacked full stack (`<artifacts_root>/worktrees/wt_resolved_full_stack` @ `17ebff1`, merging `local/resolved-open-issues` + `#9/#24/#34/#35`): `build_id = 28` (`local-resolved-full-stack-v2`, `pe_audit.ok = True`).
- **Full 63-Scenario Sweep (`b28` `v7_ws`, [sweep_resolved_full_stack_v7_ws.json](<artifacts_root>/artifacts/sweep_resolved_full_stack_v7_ws.json)):** **`63/63` completed, `0` crashes, `63/63` `host_clean = 1`**:
  - **All-Compared (`n = 63`):** Headline **`79.92%`** (vs `b16` `75.97%`, `b18` `78.62%`), Visual **`75.66%`** (`69.98%`/`73.27%`; Scene `75.44%`, HUD **`81.04%`** vs `76.16%`/`79.36%`), State **`77.40%`** (`74.21%`/`77.11%`), Save **`95.15%`** (`n = 57`, vs `91.20%`/`95.04%`).
  - **Strict Paired (`n = 61`, Save `n = 55`):** `b16 (75.65 / 69.60 / 73.86 / 91.04)` -> `b18 (78.48 / 73.06 / 77.00 / 94.96)` -> **`b28 (79.49 / 75.08 / 77.00 / 94.98)`**.
  - **`vibqa compare-builds 16 28`:** `IMPROVED_VS_RETAIL = 36`, `CRASH_FIXED = 1` (`s_render_debug_cmds` `V#997` `90.01%`), `IDENTICAL = 1`, `CHANGED = 17`, `REGRESSED_VS_RETAIL = 8`, `NEW_CRASH = 0`, Direct Vis **`82.70%`** (med `94.10%`).
  - **`vibqa compare-builds 18 28`:** `IMPROVED_VS_RETAIL = 33`, `CRASH_FIXED = 1` (`s_strafe` `V#947` `96.12%`), `IDENTICAL = 0`, `CHANGED = 24`, `REGRESSED_VS_RETAIL = 5` (`s_dialogue_barter`, `s_save_load_menus`, `s_wave3_underwater_stealth_mounted`, `s_script_actor_queries`, `s_cave_crackedwood` — all pre-existing `H-21` unpaused/`LoadingMenu`/AI timing swings), `NEW_CRASH = 0`, Direct Vis **`85.23%`** (med `94.10%`).
- **Upgraded `vibqa audit-x64` v2 Static Detector ([x64_audit.py](../../src/vibqa/compare/x64_audit.py), [test_x64_audit.py](../../tests/test_x64_audit.py)):**
  - Added inactive-branch preprocessor filtering and new detectors including `UNBOUND_CONTROL_MAP_INDEX` (catching `cControlMap[dev][act] == 0xFF` OOB risks). Scan across `3,566` C/C++ files (`audit_x64_v2_main_f3128e1.json` -> `audit_x64_v2_after_fixes.json`): **`104 -> 80` findings (`-26` resolved bugs, `+2` benign integer ID casts surfaced by `C4311/C4312`)**; zero remaining in `WARNING_SUPPRESSED_PTR_TRUNC` (`2->0`), `UI_LIST_ADDTAIL_REUSE` (`1->0`), `VULKAN_PARITY_STUB` (`2->0`), and `UNPROTECTED_THREAD_CONTAINER` (`1->0`).
  - **Next-Wave Static Detection Candidates Identified:** (1) `src/BSShader/BSShaderPPLightingProperty_Passes_1x.cpp:393` & `BSShaderPPLightingProperty_Passes_2x.cpp:395` (`bool bTexturesC4 = *(UInt32*)pspTexturesC4 != 0;` — dereferencing a 64-bit `NiPointer<NiTexture>*` array as `UInt32*`, testing only low 32 bits; candidate rule `DEREF_U32_ON_PTR_ARRAY`); (2) residual `TESWater.cpp:2045` `(UInt32)(uintptr_t)apCamera` boolean coercion; (3) splitting Construction Set `SaveFormData` (`15` remaining `SAVE_STRUCT_TAIL_PADDING`) from runtime `.ess` `SaveGame`; (4) LunarG Vulkan SDK profiles layer (`D32_SFLOAT_S8_UINT` software validation); (5) closing `H-21..H-23` load-barrier sync in `viblivion-qa`.
- **Visual Evidence Gallery (`11` High-DPI Plates):** [01..11_*.png](<artifacts_root>/artifacts/resolution_evidence).
