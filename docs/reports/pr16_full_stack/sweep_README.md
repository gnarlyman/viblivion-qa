# #16 full stack: baseline sweeps (build 207) vs main (151) and Retail

> [Upstream dispositions](README.md) were checked on 2026-12-20. These historical scores retain the original settings. ~~[H-501](../../issues/H-501/README.md)~~ was fixed later by [QA #31](https://github.com/gnarlyman/viblivion-qa/pull/31) (`8ffc07d`). The [open-fire control](../../issues/G-141/README.md) measured 4/15 unchanged hand pairs with interpolation off and 0/15 with it on at 240 FPS (V#10853/10861 vs V#10933/10934).

Stack branch `test/pr16-full-stack` @ `8fae465c28f31b1fa1971ded979fb245d60d250a` (fork PR gnarlyman/viblivion#22, base `codex/combined-pr113-pr115`).
Worktree `E:\ViblivionQA\worktrees\wt_pr16_full`. Build **#207** `pr16-full-8fae465`.

## Stack (merge order)
1. #16 base `10386f2`
2. upstream main `04cedf5` (#112 `30628bd`, #116) merged cleanly (`35d2327`)
3. #17 `020fa69` merged cleanly (`b8f573b`)
4. #18 `6cd2c29` merged; the only conflict was `Main::DrawWorld` in `src/Oblivion/Misc/Main.cpp`, resolved by taking the file from `b8008ec` (keeps #16 bLocalInterp and #18 ScopedSkyVisualClock) (`89c1d39`)
5. upstream #117 NiAVObject fog diff `30628bd..5a52cc7`: did not `git apply` onto this tree (context differs), so `NiAVObject.cpp` was taken from `b4dd134` (identical to #16 + the #117 diff) (`7df8c4b`)
6. #21 `0a8f24a` merged cleanly (`8fae465`)

## Method
- All viblivion runs used `VIBQA_SHIM_DLL=E:\ViblivionQA\scratch\shim_skew\new2\vib_sdl2_shim.dll` (sha256 `24e76c2a...4571`), vibqa from `wt_qa_followups` (runner passes main_loop). Shared DLL untouched.
- Verified from run summaries: all 79 stack runs have shim_dll_sha256 `24e76c2a`, `shim_main_thread_clock.enabled=true`, headless_active=true. rt_mode=true on 77; the 2 menu-only scenarios (`s_startup_main_menu`, `s_main_menu_movie_reset_flash`) never latch rt_mode, which is expected (no gameplay frames handed to the render thread). Main 151 runs: same DLL, rt_mode=false (not a #113 build), as expected.
- Sweeps: `--shim --weather-sync --parallel-viblivion 6 --parallel-retail 3`, Retail goldens reused (only 1 capture). 79 scenarios (15 "confirmed in DB" scenarios have no script and are skipped).
- Files: `sweep_full_60.json` (stack), `sweep_main151_60.json` (main), `cb_151_full.json` (compare-builds 151 207), `cb_151_full_rerun.json` (same after the H-31 reruns, using latest runs), `sweep_re_stack/re_main151` (reruns), `sweep_s240_*.json` (240 FPS), logs next to them, scripts `run_sweep.ps1`, `run_re.ps1`, `run_240.ps1`.

## Results at 60 FPS (vs Retail)
- Stack sweep: 79/79 runs ok, no crash, no timeout. Verdicts: CLEAN 2, NEAR 17, PARTIAL 41, STATE/SYSTEM 15, DIVERGED 4.
- Main 151 (new shim): CLEAN 2, NEAR 26, PARTIAL 34, STATE/SYSTEM 14, DIVERGED 3.
- compare-builds 151 vs 207 (first pass): IDENTICAL 8, IMPROVED_VS_RETAIL 9, REGRESSED_VS_RETAIL 22, CHANGED 40, crashes 0.
- After reruns: IDENTICAL 8, IMPROVED 10, REGRESSED 19, CHANGED 42.
- Improved by >3 pp: s_water_swim_horse (+8.1), s_swamp_telepe (+9.2), s_wave4_bound_summon_fog_saveload (+9.3), s_probe_cell_000226a2_00022282 (+9.7).
- compare-builds 175 vs 207: NOT meaningful. Build 175 runs were made with the old (skewed) shim, only the 6 shim_skew scenarios have new-shim 175 runs; the rest report MISSING_RUNS. `cb_175_full.json` is kept only for completeness. The 6-scenario old/new shim comparison is in `E:\ViblivionQA\notes\shim_skew`.

## Worse than main vs Retail by >3 pp: triage (rerun twice per build, H-31)
Headline % vs Retail, main -> stack (first run / rerun). Rerun runs are stack V#10471-10487 range / main V#10471+ (see `cb_151_full_rerun.json`). Results are highly repeatable (rerun differs <0.3 pp except where noted), so these are not run noise.

| Scenario | main | stack | delta | class |
|---|---|---|---|---|
| s_script_actor_queries | 98.06 / 98.02 | 84.81 / 84.82 | -13.2 | stack regression candidate (state-heavy, Quests & Scripts; verdict stays STATE/SYSTEM on both) |
| s_pr81_icmarket_flicker | 92.8 / 92.8 | 81.12 / 81.12 | -11.7 | stack regression, visual: stack stone/ground lighting is more purple/saturated than main and Retail (guard pose matches Retail on the stack, not on main) |
| s_wave2_magic_vampire_shrine | 88.09 / 87.81 | 76.87 / 76.66 | -11.2 | stack regression candidate (state; scenario also has H-22/H-49 harness history) |
| s_inn_roxey | 99.27 / 99.27 | 91.81 / 91.81 | -7.5 | stack regression candidate |
| s_bow_staves | 95.7 / 95.7 | 89.38 / 89.38 | -6.3 | stack regression candidate (G-58 open, but present on both) |
| s_oblivion_plane | 98.83 / 98.70 | 92.71 / 92.91 | -6.0 | stack regression candidate (verdict PARTIAL -> STATE/SYSTEM first run, PARTIAL on rerun) |
| s_death_load | 97.01 / 97.13 | 90.91 / 91.08 | -6.0 | stack regression candidate |
| s_exotic_creatures_weapons | 96.45 / 96.45 | 90.79 / 90.79 | -5.7 | stack regression candidate |
| s_shadow_fade_check | 94.08 / 94.08 | 89.86 / 89.86 | -4.2 | stack regression candidate (both STATE/SYSTEM) |
| s_wave3_particles_magic_effects | 94.72 / 94.75 | 90.63 / 90.63 | -4.1 | stack regression candidate |
| s_probe_combat_00038176_00022ff6 | 78.11 / 78.11 | 74.13 / 74.13 | -4.0 | both DIVERGED, combat RNG scenario; low priority |
| s_unlocked_fps_240hz_simulation_parity (at 60) | 93.83 / 93.83 | 89.9 / 89.9 | -3.9 | both STATE/SYSTEM; this scenario is meant for 240 FPS, see below |
| s_wave4_prison_crime_stats_menus | 88.26 / 88.24 | 84.16 / 86.78 | -4.1 -> -1.5 | noise on the stack (rerun within 3 pp) |
| s_shadow_fade_npc, s_shadow_fade_gif | 81.2 / 69.27, 81.84 / 67.67 | 68.72 / 68.72, 66.9 / 66.9 | -12.5 / -14.9 -> ~0 | NOISE: main flipped to the same ~68 on rerun, stack is stable. Not a stack regression. |

No scenario in the stack sweep crashed or timed out. Root causes were not chased. Suspects for the rendering delta in `s_pr81_icmarket_flicker` are the sky/light path (#18 sky clock, #117 fog) or the #16 interpolation; a per-PR bisect of that one scenario (stack minus #18, minus #117) is the cheapest next step. The state-heavy ones (script_actor_queries, vampire_shrine, inn_roxey, death_load, exotic_creatures) probably reflect #16's physics/threading timing against Retail and may already be seen on the plain #16 build; a plain-#16 run on the new shim (not made here) would separate #16 from the added fixes.

Screenshots: `E:\ViblivionQA\artifacts\vib_run_10485\vib_f01857.png` (stack), `E:\ViblivionQA\artifacts\vib_run_10500\vib_f01857.png` (main), Retail `E:\ViblivionQA\golden\s_pr81_icmarket_flicker\run_6286\retail_f01857.png`, stack-vs-main diff `E:\ViblivionQA\artifacts\cmp_10500_10485\diff_f01857.png`. Other diff dirs: `E:\ViblivionQA\artifacts\cmp_<main>_<stack>` per the run IDs in `cb_151_full_rerun.json` (e.g. `cmp_10489_10471` script_actor_queries, `cmp_10488_10475` vampire_shrine, `cmp_10496_10480` inn_roxey).

## 240 FPS pass (12 physics/high-FPS scenarios, `--shim-fps 240`, 6 new Retail captures)
Headline vs Retail, stack vs main 151: the stack is better in nearly every scenario.

| Scenario | stack | main |
|---|---|---|
| s_phys_slope_uphill_drift | 74.4 | 55.6 |
| s_phys_slow_creep_stillness | 98.3 | 72.3 |
| s_phys_chase_cam_lerp | 96.0 | 69.3 |
| s_phys_hover_ooze_landing | 98.5 | 74.0 |
| s_phys_jump_slope_fall_damage | 97.7 | 83.7 |
| s_phys_water_plunge_bob_arrow | 93.0 | 86.4 |
| s_unlocked_fps_240hz_simulation_parity | 98.8 | 88.1 |
| s_phys_ballistic_arrow_drop_push_cam | 94.3 | 88.4 |
| s_phys_arrow_long_drop | 99.4 | 95.2 |
| s_phys_zgrab_spring_stiffness | 99.2 | 97.1 |
| s_phys_knockdown_ragdoll | 97.4 | 94.2 |
| s_phys_traps_dps_pushback_ragdoll | 90.7 | 91.6 |

Only s_phys_traps_dps_pushback_ragdoll is slightly lower (-0.9, within noise). s_phys_slope_uphill_drift is DIVERGED on both (74 vs 56): still open on the stack, existing issue. Single run per build at 240 FPS (not repeated).

## Housekeeping
No `status='running'` rows left by these sweeps (checked at the end).
