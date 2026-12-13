# Console repro validation for PR #104

The Windows x64 build of `70a91e028a333d4aec06e560e1f7b7eb447d51ba` passed the focused checks. The general sweep found no repeatable new regression. One existing shutdown crash recurred.

## Focused checks

The isolated runs below compare the previous PR revision `3e916e29cbd9b6866faf948734bdf9ecb637f561` with the new revision. These IDs belong to the isolated test database. Retail and upstream main lack this runner. A rejected command must stop the script before any later assertion can pass. An intentional failed assertion must still allow rollback. The verdicts below come from Repro.log. A separate read of Speed in the console checks the resulting player state. In a separate 60 Hz batch, all 21 repeat runs matched the original candidate verdicts, Speed readings and successful load counts. The starting Speed is 57 for the rollback tests, the script changes it to 33, and the pre-existing slot holds 232.

**Use disposable QA sandboxes only.** Several checks intentionally create a slot named ReproRestore in an empty test profile. The save refusal case temporarily points the sandbox at a missing nested directory. The recovery case uses a recovery folder from another run. The scripts are evidence fixtures, excluded from the confirmed scenario list.

| Scenario | Previous | New | New repeat | New build result | Speed after |
|---|---:|---:|---:|---|---:|
| [s_repro_badcell](../../scenarios/scripts/s_repro_badcell.txt) | V#53 | V#56 | V#106 | FAIL (0 passed, 0 failed, 1 errors) | 57.00 |
| [s_repro_badcmd](../../scenarios/scripts/s_repro_badcmd.txt) | V#54 | V#57 | V#104 | FAIL (0 passed, 0 failed, 1 errors) | 57.00 |
| [s_repro_bridge_144](../../scenarios/scripts/s_repro_bridge_144.txt) | V#99 | V#100 | n/a | PASS (3 passed, 0 failed, 0 errors) | n/a |
| [s_repro_bridge_240](../../scenarios/scripts/s_repro_bridge_240.txt) | V#85 | V#86 | n/a | PASS (3 passed, 0 failed, 0 errors) | n/a |
| [s_repro_bridge_30](../../scenarios/scripts/s_repro_bridge_30.txt) | V#97 | V#98 | n/a | PASS (3 passed, 0 failed, 0 errors) | n/a |
| [s_repro_bridge_60](../../scenarios/scripts/s_repro_bridge_60.txt) | V#51 | V#52 | V#109 | PASS (3 passed, 0 failed, 0 errors) | n/a |
| [s_repro_cancel](../../scenarios/scripts/s_repro_cancel.txt) | V#58 | V#59 | V#112 | STOPPED (0 passed, 0 failed, 0 errors) | 57.00 |
| [s_repro_external](../../scenarios/scripts/s_repro_external.txt) | V#60 | V#61 | V#114 | PASS (1 passed, 0 failed, 0 errors) | 57.00 |
| [s_repro_failassert](../../scenarios/scripts/s_repro_failassert.txt) | V#89 | V#87 | V#116 | FAIL (0 passed, 1 failed, 0 errors) | 57.00 |
| [s_repro_input_alias](../../scenarios/scripts/s_repro_input_alias.txt) | V#76 | V#77 | V#140 | PASS (5 passed, 0 failed, 0 errors) / PASS (1 passed, 0 failed, 0 errors) | n/a |
| [s_repro_input_control](../../scenarios/scripts/s_repro_input_control.txt) | V#78 | V#79 | V#142 | PASS (5 passed, 0 failed, 0 errors) / PASS (1 passed, 0 failed, 0 errors) | n/a |
| [s_repro_input_obse_hold](../../scenarios/scripts/s_repro_input_obse_hold.txt) | V#80 | V#81 | V#144 | PASS (6 passed, 0 failed, 0 errors) / PASS (3 passed, 0 failed, 0 errors) | n/a |
| [s_repro_input_pause](../../scenarios/scripts/s_repro_input_pause.txt) | V#50 | V#55 | V#103 | PASS (7 passed, 0 failed, 0 errors) / PASS (4 passed, 0 failed, 0 errors) | n/a |
| [s_repro_keep](../../scenarios/scripts/s_repro_keep.txt) | V#62 | V#63 | V#118 | PASS (1 passed, 0 failed, 0 errors) | 33.00 |
| [s_repro_manual](../../scenarios/scripts/s_repro_manual.txt) | V#64 | V#65 | V#120 | STOPPED (0 passed, 0 failed, 0 errors) | 232.00 |
| [s_repro_missing](../../scenarios/scripts/s_repro_missing.txt) | V#66 | V#67 | V#122 | FAIL (0 passed, 0 failed, 1 errors) | 57.00 |
| [s_repro_mouse](../../scenarios/scripts/s_repro_mouse.txt) | V#90 | V#88 | V#124 | PASS (3 passed, 0 failed, 0 errors) | 57.00 |
| [s_repro_moveto](../../scenarios/scripts/s_repro_moveto.txt) | V#68 | V#69 | V#126 | PASS (1 passed, 0 failed, 0 errors) | 57.00 |
| [s_repro_ownload](../../scenarios/scripts/s_repro_ownload.txt) | V#70 | V#71 | V#128 | PASS (1 passed, 0 failed, 0 errors) | 57.00 |
| [s_repro_recover](../../scenarios/scripts/s_repro_recover.txt) | n/a | V#83 | n/a | Manual recovery loaded | 57.00 |
| [s_repro_refused](../../scenarios/scripts/s_repro_refused.txt) | V#102 | V#101 | V#130 | FAIL (0 passed, 0 failed, 1 errors) | 57.00 |
| [s_repro_remap](../../scenarios/scripts/s_repro_remap.txt) | V#91 | V#94 | V#132 | PASS (5 passed, 0 failed, 0 errors) | 57.00 |
| [s_repro_shutdown](../../scenarios/scripts/s_repro_shutdown.txt) | V#72 | V#73 | V#134 | STOPPED (0 passed, 0 failed, 0 errors) | n/a |
| [s_repro_slot](../../scenarios/scripts/s_repro_slot.txt) | V#74 | V#75 | V#136 | PASS (1 passed, 0 failed, 0 errors) | 57.00 |
| [s_repro_standalone](../../scenarios/scripts/s_repro_standalone.txt) | V#95 | V#96 | V#138 | FAIL (0 passed, 0 failed, 1 errors) | 232.00 |
| [s_repro_tamper](../../scenarios/scripts/s_repro_tamper.txt) | n/a | V#84 | n/a | FAIL (1 passed, 0 failed, 1 errors) | n/a |

### Save and input checks

- [Existing slot](../assets/repro104_slot.gif) loaded successfully after automatic rollback. [Failed manual load](../assets/repro104_external.gif) no longer abandons rollback. A successful manual load stayed at 232.
- [Missing scripted save](../assets/repro104_missing.gif) failed on the command itself. The standalone version adds `@keep` to avoid creating a temporary save on the old draft. In V#101, recovery creation failed before the first command. V#102 on the old draft ran the command and reported PASS despite a restore failure.
- [Overlapping keys](../assets/repro104_alias.gif) passed all five checks. OBSE holds survived release and teardown. The remap test releases the key bound when the press started. The mouse test holds the same button through two input names.
- V#82 closed while waiting. The recovery directory contained a 977,403-byte game save and a 309-byte OBSE file. In a fresh sandbox, V#83 loaded a copy of that folder with the logged command. Both file hashes matched the originals. [The console reported Speed 57 twice](../assets/repro104_recovery.png).
- V#84 moved the recovery file's last-write time back one hour during the wait. The runner refused rollback and retained the file with unchanged SHA-256. [The verdict was FAIL](../assets/repro104_changed.png) despite one passing assertion. This checks changed-file detection. It does not simulate a hostile concurrent writer or every storage failure.
- At 30, 60, 144 and 240 Hz, the 1.2-second walk moved 194.2949, 184.7070, 177.9121 and 181.7661 units respectively on both builds. Each pair used matching Shim and `@fps` settings. The scripts also checked distance to a placed reference and God Mode. [Named capture](../assets/repro104_bridge.png), [after restore](../assets/repro104_restored.png) and [console](../assets/repro104_console.png) show V#52.

## General sweep

These IDs belong to the main QA database. B131 is upstream `24f31ba061445033fdffc0ef698ae2ed9c4af180`. B132 is the tested PR head. Both ran headless at Shim 60 Hz with weather synchronization, HDR on, Bloom off and multisample type 0. Each build used the same 74 Retail captures and produced 839 of 839 expected screenshots.

The first direct comparison classified 54 pairs as identical, 14 changed, four improved against Retail, one regressed against Retail and one new crash. All 20 flagged pairs ran again, then five ran a third time with B132 first. These are comparisons against an imperfect baseline. The table flags existing and intermittent Retail discrepancies too.

- **Failed on first run, passed on both retries.** V#7932 crashed on quit after six shots and an end save. The dump showed `TESObjectCELL::ClearRefList` freeing reference `FF000901` with base `000C8924`, the [G-53 shutdown failure](../issues/G-53/README.md). Repro was inactive. Earlier V#7048 and V#4611 also crashed on this scenario. V#8005 and V#8018 exited cleanly. The underlying game issue remains open.
- **Passed on repeat.** V#7927 lacked the Block tooltip at frame 4227. The character stats were the same. V#7984 and V#8004 matched pixel for pixel on all seven shots. [First control](../assets/repro104_level_a.png), [first candidate](../assets/repro104_level_b.png), [candidate retry](../assets/repro104_level_retry.png).
- **Variable across runs.** Traps and combat had lower headline scores on the first two pairs. The third pair scored 85.22 on the control and 88.92 on the candidate. Both exhibited position drift from frame 2560. V#7635 on an earlier unrelated build matched the first candidate's end-position drift of 26.8213 units. This scenario still varies. [Control](../assets/repro104_trap_a.png) and [candidate](../assets/repro104_trap_b.png) show the second pair at frame 3654.

Median measured harness throughput was 159.6 frames/s for B131 and 163.6 for B132 in the initial sweeps. The game clock was fixed to 60 Hz. Uncapped gameplay performance, VRAM and runtime behavior on other platforms remain unverified.

Each results cell gives the run ID followed by headline, visual and state-memory percentages against the same Retail run. An asterisk indicates a failed parity gate. A missing measurement is shown as n/a.

### Full sweep

| Scenario | Retail | B131 | B132 |
|---|---:|---|---|
| [s_actor_script_cmds](../../scenarios/scripts/s_actor_script_cmds.txt) | R#5513 | V#7827 98.54 / 97.13 / 99.92 | V#7905 97.61 / 95.29 / 99.9 |
| [s_alt_f4_quit_flash](../../scenarios/scripts/s_alt_f4_quit_flash.txt) | R#5576 | V#7897 99.34 / 98.69 / 100.0 | V#7971 99.34 / 98.69 / 100.0 |
| [s_books_scrolls_keybind_tags](../../scenarios/scripts/s_books_scrolls_keybind_tags.txt) | R#5551 | V#7863 99.62 / 99.29 / 99.93 | V#7937 99.62 / 99.29 / 99.93 |
| [s_bow_staves](../../scenarios/scripts/s_bow_staves.txt) | R#5536 | V#7851 95.7 / 91.45 / 99.92 | V#7925 95.7 / 91.45 / 99.92 |
| [s_broadphase_transition_crash](../../scenarios/scripts/s_broadphase_transition_crash.txt) | R#5552 | V#7864 98.3 / 98.46 / 97.33 | V#7938 98.3 / 98.46 / 97.33 |
| [s_cave_crackedwood](../../scenarios/scripts/s_cave_crackedwood.txt) | R#5563 | V#7878 99.37 / 98.85 / 99.84 | V#7952 99.37 / 98.85 / 99.84 |
| [s_cell_tour](../../scenarios/scripts/s_cell_tour.txt) | R#5548 | V#7860 89.97 / 80.02 / 99.89 | V#7934 89.97 / 80.02 / 99.89 |
| [s_city_chorrol](../../scenarios/scripts/s_city_chorrol.txt) | R#5490 | V#7875 96.57 / 93.24 / 99.87 | V#7949 96.57 / 93.24 / 99.87 |
| [s_coast_fort](../../scenarios/scripts/s_coast_fort.txt) | R#5489 | V#7873 98.63 / 97.35 / 99.87 * | V#7947 98.51 / 97.1 / 99.88 * |
| [s_combat_formulas_deterministic](../../scenarios/scripts/s_combat_formulas_deterministic.txt) | R#5560 | V#7872 99.29 / 98.65 / 99.9 | V#7946 99.29 / 98.65 / 99.9 |
| [s_combat_knockback_ragdoll_block](../../scenarios/scripts/s_combat_knockback_ragdoll_block.txt) | R#5487 | V#7844 84.1 / 76.21 / 88.55 * | V#7918 92.0 / 91.06 / 89.91 * |
| [s_console_click_disable_barrel](../../scenarios/scripts/s_console_click_disable_barrel.txt) | R#5557 | V#7870 95.42 / 97.99 / 89.78 | V#7944 95.42 / 97.99 / 89.78 |
| [s_console_menu_race](../../scenarios/scripts/s_console_menu_race.txt) | R#5574 | V#7892 99.26 / 98.58 / 99.92 | V#7966 99.26 / 98.58 / 99.92 |
| [s_console_world_cmds](../../scenarios/scripts/s_console_world_cmds.txt) | R#5821 | V#7846 96.86 / 93.73 / 99.99 | V#7920 96.89 / 93.79 / 99.99 |
| [s_crafting_spellmaking_enchant_sigil](../../scenarios/scripts/s_crafting_spellmaking_enchant_sigil.txt) | R#5520 | V#7841 98.03 / 97.01 / 98.63 * | V#7915 98.03 / 97.01 / 98.63 * |
| [s_creature_brawl](../../scenarios/scripts/s_creature_brawl.txt) | R#5518 | V#7836 94.45 / 88.95 / 99.92 | V#7910 94.45 / 88.95 / 99.92 |
| [s_death_load](../../scenarios/scripts/s_death_load.txt) | R#5550 | V#7862 97.13 / 94.89 / 99.11 | V#7936 97.1 / 94.83 / 99.11 |
| [s_dialogue_barter](../../scenarios/scripts/s_dialogue_barter.txt) | R#5553 | V#7865 98.75 / 97.58 / 99.89 | V#7939 98.77 / 97.61 / 99.89 |
| [s_display_widescreen_msaa_bloom_matrix](../../scenarios/scripts/s_display_widescreen_msaa_bloom_matrix.txt) | R#5558 | V#7871 99.43 / 98.91 / 99.92 | V#7945 99.43 / 98.91 / 99.92 |
| [s_door_exit](../../scenarios/scripts/s_door_exit.txt) | R#6011 | V#7889 99.62 / 99.31 / 99.91 | V#7963 99.62 / 99.31 / 99.91 |
| [s_economy_barter_haggle_services](../../scenarios/scripts/s_economy_barter_haggle_services.txt) | R#5519 | V#7838 99.68 / 99.43 / 99.89 | V#7912 99.67 / 99.42 / 99.89 |
| [s_exotic_creatures_weapons](../../scenarios/scripts/s_exotic_creatures_weapons.txt) | R#5516 | V#7834 96.45 / 92.95 / 99.92 | V#7908 96.45 / 92.95 / 99.92 |
| [s_facegen_racemenu_chargen](../../scenarios/scripts/s_facegen_racemenu_chargen.txt) | R#5555 | V#7867 99.43 / 98.92 / 99.92 | V#7941 99.43 / 98.92 / 99.92 |
| [s_fight](../../scenarios/scripts/s_fight.txt) | R#5814 | V#7879 98.77 / 97.59 / 99.92 | V#7953 98.77 / 97.59 / 99.92 |
| [s_guard_arrest_jail](../../scenarios/scripts/s_guard_arrest_jail.txt) | R#5816 | V#7882 96.46 / 93.01 / 99.87 | V#7956 96.29 / 92.68 / 99.87 |
| [s_guard_arrest_resist](../../scenarios/scripts/s_guard_arrest_resist.txt) | R#5570 | V#7887 98.05 / 96.15 / 99.92 | V#7961 98.05 / 96.15 / 99.92 |
| [s_havok_alchemy_traps](../../scenarios/scripts/s_havok_alchemy_traps.txt) | R#5740 | V#7849 99.5 / 99.07 / 99.9 | V#7923 99.5 / 99.07 / 99.9 |
| [s_inn_roxey](../../scenarios/scripts/s_inn_roxey.txt) | R#5556 | V#7869 99.27 / 98.61 / 99.9 | V#7943 99.27 / 98.61 / 99.9 |
| [s_items_use](../../scenarios/scripts/s_items_use.txt) | R#5545 | V#7857 96.73 / 93.51 / 99.92 * | V#7931 96.73 / 93.51 / 99.92 * |
| [s_items_use2](../../scenarios/scripts/s_items_use2.txt) | R#5547 | V#7859 98.95 / 97.95 / 99.92 | V#7933 98.31 / 96.67 / 99.92 |
| [s_keep_leyawiin](../../scenarios/scripts/s_keep_leyawiin.txt) | R#5565 | V#7880 99.56 / 99.18 / 99.9 | V#7954 99.56 / 99.18 / 99.9 |
| [s_lockpick_sneak](../../scenarios/scripts/s_lockpick_sneak.txt) | R#5568 | V#7886 99.32 / 98.7 / 99.92 | V#7960 99.32 / 98.7 / 99.92 |
| [s_look_around](../../scenarios/scripts/s_look_around.txt) | R#5573 | V#7890 99.04 / 98.17 / 99.87 | V#7964 99.04 / 98.17 / 99.87 |
| [s_magic_resist_reflect_chameleon_dispel](../../scenarios/scripts/s_magic_resist_reflect_chameleon_dispel.txt) | R#5523 | V#7845 98.19 / 96.43 / 99.92 | V#7919 97.54 / 95.13 / 99.92 |
| [s_main_menu_movie_reset_flash](../../scenarios/scripts/s_main_menu_movie_reset_flash.txt) | R#5785 | V#7899 23.08 / 0.0 / n/a | V#7973 23.08 / 0.0 / n/a |
| [s_menus_tabs](../../scenarios/scripts/s_menus_tabs.txt) | R#5571 | V#7888 99.79 / 99.63 / 99.92 | V#7962 99.75 / 99.56 / 99.92 |
| [s_menus_tour](../../scenarios/scripts/s_menus_tour.txt) | R#5542 | V#7855 99.67 / 99.34 / 100.0 | V#7929 99.67 / 99.34 / 100.0 |
| [s_npc_brawl](../../scenarios/scripts/s_npc_brawl.txt) | R#5530 | V#7848 96.59 / 93.26 / 99.9 | V#7922 96.59 / 93.26 / 99.9 |
| [s_oblivion_plane](../../scenarios/scripts/s_oblivion_plane.txt) | R#5561 | V#7874 98.7 / 98.31 / 98.71 * | V#7948 98.53 / 97.95 / 98.72 * |
| [s_pr81_icmarket_flicker](../../scenarios/scripts/s_pr81_icmarket_flicker.txt) | R#6286 | V#7891 92.8 / 92.12 / 90.68 * | V#7965 92.8 / 92.12 / 90.68 * |
| [s_progression_21skills_levelup](../../scenarios/scripts/s_progression_21skills_levelup.txt) | R#5541 | V#7853 99.28 / 98.65 / 99.87 | V#7927 97.89 / 95.87 / 99.87 |
| [s_quest_stages](../../scenarios/scripts/s_quest_stages.txt) | R#5549 | V#7861 97.65 / 95.35 / 99.92 | V#7935 97.65 / 95.35 / 99.92 |
| [s_render_debug_cmds](../../scenarios/scripts/s_render_debug_cmds.txt) | R#5486 | V#7840 98.68 / 97.43 / 99.9 | V#7914 98.68 / 97.43 / 99.9 |
| [s_render_material_decal_zoo_locked](../../scenarios/scripts/s_render_material_decal_zoo_locked.txt) | R#5554 | V#7866 99.38 / 98.8 / 99.93 | V#7940 99.38 / 98.8 / 99.93 |
| [s_save_load_menus](../../scenarios/scripts/s_save_load_menus.txt) | R#5511 | V#7833 92.8 / 92.66 / 89.92 | V#7907 92.8 / 92.66 / 89.92 |
| [s_script_actor_queries](../../scenarios/scripts/s_script_actor_queries.txt) | R#5779 | V#7831 97.97 / 96.97 / 98.53 * | V#7904 98.04 / 97.1 / 98.53 * |
| [s_self_shadow_bias](../../scenarios/scripts/s_self_shadow_bias.txt) | R#5778 | V#7868 92.79 / 85.71 / 99.81 | V#7942 93.09 / 86.31 / 99.8 |
| [s_shadow_fade_check](../../scenarios/scripts/s_shadow_fade_check.txt) | R#6277 | V#7883 94.08 / 95.53 / 89.48 * | V#7957 94.08 / 95.53 / 89.48 * |
| [s_shadow_fade_gif](../../scenarios/scripts/s_shadow_fade_gif.txt) | R#6287 | V#7893 67.67 / 42.25 / 90.14 | V#7967 67.67 / 42.25 / 90.14 |
| [s_shadow_fade_npc](../../scenarios/scripts/s_shadow_fade_npc.txt) | R#6279 | V#7885 69.27 / 45.92 / 89.46 | V#7959 69.27 / 45.92 / 89.46 |
| [s_shop_wait](../../scenarios/scripts/s_shop_wait.txt) | R#5566 | V#7881 98.65 / 97.4 / 99.87 | V#7955 98.65 / 97.4 / 99.87 |
| [s_spawn_guard_fp](../../scenarios/scripts/s_spawn_guard_fp.txt) | R#5575 | V#7896 98.36 / 96.72 / 100.0 | V#7970 99.15 / 98.3 / 100.0 |
| [s_spell_cast](../../scenarios/scripts/s_spell_cast.txt) | R#5544 | V#7856 98.52 / 97.09 / 99.92 | V#7930 98.52 / 97.09 / 99.92 |
| [s_spells_ranged_summon](../../scenarios/scripts/s_spells_ranged_summon.txt) | R#5528 | V#7847 92.78 / 85.62 / 99.92 | V#7921 92.78 / 85.62 / 99.92 |
| [s_startup_main_menu](../../scenarios/scripts/s_startup_main_menu.txt) | R#5784 | V#7898 99.08 / 98.81 / n/a | V#7972 99.08 / 98.81 / n/a |
| [s_strafe](../../scenarios/scripts/s_strafe.txt) | R#5493 | V#7894 99.26 / 98.57 / 99.92 | V#7968 99.26 / 98.57 / 99.92 |
| [s_swamp_telepe](../../scenarios/scripts/s_swamp_telepe.txt) | R#5562 | V#7876 82.62 / 66.23 / 98.6 * | V#7950 82.62 / 66.23 / 98.6 * |
| [s_third_person_reticle](../../scenarios/scripts/s_third_person_reticle.txt) | R#7704 | V#7877 99.55 / 99.13 / 99.95 | V#7951 99.02 / 98.08 / 99.94 |
| [s_triangle_pick_distance_scaling](../../scenarios/scripts/s_triangle_pick_distance_scaling.txt) | R#5532 | V#7850 99.06 / 98.2 / 99.9 | V#7924 99.06 / 98.2 / 99.9 |
| [s_unlocked_fps_240hz_simulation_parity](../../scenarios/scripts/s_unlocked_fps_240hz_simulation_parity.txt) | R#5540 | V#7852 93.83 / 94.82 / 89.78 * | V#7926 93.83 / 94.82 / 89.78 * |
| [s_walk](../../scenarios/scripts/s_walk.txt) | R#5492 | V#7895 99.7 / 99.45 / 99.92 | V#7969 99.7 / 99.45 / 99.92 |
| [s_water_swim_horse](../../scenarios/scripts/s_water_swim_horse.txt) | R#5822 | V#7854 74.0 / 57.31 / 86.7 | V#7928 74.0 / 57.31 / 86.7 |
| [s_wave2_crime_combat_havok](../../scenarios/scripts/s_wave2_crime_combat_havok.txt) | R#5512 | V#7826 93.27 / 93.66 / 89.84 | V#7902 93.27 / 93.66 / 89.84 |
| [s_wave2_magic_vampire_shrine](../../scenarios/scripts/s_wave2_magic_vampire_shrine.txt) | R#6949 | V#7832 87.81 / 89.73 / 79.83 * | V#7900 88.19 / 90.52 / 79.8 * |
| [s_wave2_services_progression_ui](../../scenarios/scripts/s_wave2_services_progression_ui.txt) | R#5517 | V#7835 99.68 / 99.5 / 99.81 | V#7909 99.68 / 99.5 / 99.81 |
| [s_wave3_particles_magic_effects](../../scenarios/scripts/s_wave3_particles_magic_effects.txt) | R#5848 | V#7829 94.75 / 90.41 / 98.7 * | V#7903 94.75 / 90.42 / 98.7 * |
| [s_wave3_persuasion_alchemy_crafting](../../scenarios/scripts/s_wave3_persuasion_alchemy_crafting.txt) | R#5514 | V#7830 98.92 / 97.93 / 99.88 | V#7906 98.68 / 97.46 / 99.86 |
| [s_wave3_underwater_stealth_mounted](../../scenarios/scripts/s_wave3_underwater_stealth_mounted.txt) | R#5507 | V#7839 90.69 / 88.42 / 89.95 | V#7913 90.69 / 88.42 / 89.95 |
| [s_wave4_bound_summon_fog_saveload](../../scenarios/scripts/s_wave4_bound_summon_fog_saveload.txt) | R#5846 | V#7837 97.67 / 95.57 / 99.67 * | V#7911 98.04 / 96.31 / 99.68 |
| [s_wave4_prison_crime_stats_menus](../../scenarios/scripts/s_wave4_prison_crime_stats_menus.txt) | R#5524 | V#7843 88.5 / 93.96 / 75.76 * | V#7917 88.02 / 93.0 / 75.76 * |
| [s_wave4_traps_hinges_oblivion_shaders](../../scenarios/scripts/s_wave4_traps_hinges_oblivion_shaders.txt) | R#5739 | V#7842 93.42 / 87.83 / 98.58 * | V#7916 89.94 / 87.83 / 88.64 |
| [s_weather_dawn_cloudy_overcast_audio](../../scenarios/scripts/s_weather_dawn_cloudy_overcast_audio.txt) | R#5546 | V#7858 98.79 / 97.67 / 99.86 * | V#7932 shutdown crash |
| [s_wolf_death](../../scenarios/scripts/s_wolf_death.txt) | R#5817 | V#7884 98.35 / 96.76 / 99.92 | V#7958 98.35 / 96.76 / 99.92 |
| [s_world_weather_cmds](../../scenarios/scripts/s_world_weather_cmds.txt) | R#5801 | V#7828 98.4 / 96.92 / 99.83 | V#7901 98.59 / 97.32 / 99.81 |

### All changed pairs

| Scenario | Retail | B131 | B132 |
|---|---:|---|---|
| [s_actor_script_cmds](../../scenarios/scripts/s_actor_script_cmds.txt) | R#5513 | V#7975 97.56 / 95.2 / 99.9 | V#7998 97.61 / 95.29 / 99.9 |
| [s_coast_fort](../../scenarios/scripts/s_coast_fort.txt) | R#5489 | V#7989 98.63 / 97.35 / 99.87 * | V#8009 98.63 / 97.35 / 99.87 * |
| [s_combat_knockback_ragdoll_block](../../scenarios/scripts/s_combat_knockback_ragdoll_block.txt) | R#5487 | V#7976 84.1 / 76.21 / 88.55 * | V#7995 84.1 / 76.21 / 88.55 * |
| [s_console_world_cmds](../../scenarios/scripts/s_console_world_cmds.txt) | R#5821 | V#7983 96.89 / 93.79 / 99.99 | V#8003 96.89 / 93.79 / 99.99 |
| [s_death_load](../../scenarios/scripts/s_death_load.txt) | R#5550 | V#7987 97.04 / 94.7 / 99.11 | V#8007 97.13 / 94.89 / 99.11 |
| [s_guard_arrest_jail](../../scenarios/scripts/s_guard_arrest_jail.txt) | R#5816 | V#7992 96.29 / 92.68 / 99.87 | V#8012 97.86 / 95.81 / 99.87 |
| [s_items_use2](../../scenarios/scripts/s_items_use2.txt) | R#5547 | V#7986 98.95 / 97.95 / 99.92 | V#8006 98.95 / 97.95 / 99.92 |
| [s_magic_resist_reflect_chameleon_dispel](../../scenarios/scripts/s_magic_resist_reflect_chameleon_dispel.txt) | R#5523 | V#7982 98.19 / 96.43 / 99.92 | V#8002 98.19 / 96.43 / 99.92 |
| [s_oblivion_plane](../../scenarios/scripts/s_oblivion_plane.txt) | R#5561 | V#7990 98.53 / 97.95 / 98.72 * | V#8010 98.53 / 97.95 / 98.72 * |
| [s_progression_21skills_levelup](../../scenarios/scripts/s_progression_21skills_levelup.txt) | R#5541 | V#7984 99.28 / 98.65 / 99.87 | V#8004 99.28 / 98.65 / 99.87 |
| [s_self_shadow_bias](../../scenarios/scripts/s_self_shadow_bias.txt) | R#5778 | V#7988 93.09 / 86.31 / 99.8 | V#8008 93.07 / 86.39 / 99.65 |
| [s_spawn_guard_fp](../../scenarios/scripts/s_spawn_guard_fp.txt) | R#5575 | V#7993 99.49 / 98.98 / 100.0 | V#8013 98.34 / 96.68 / 100.0 |
| [s_third_person_reticle](../../scenarios/scripts/s_third_person_reticle.txt) | R#7704 | V#7991 99.02 / 98.08 / 99.94 | V#8011 99.02 / 98.08 / 99.94 |
| [s_wave2_magic_vampire_shrine](../../scenarios/scripts/s_wave2_magic_vampire_shrine.txt) | R#6949 | V#7974 88.09 / 90.3 / 79.82 * | V#7994 87.81 / 89.73 / 79.83 * |
| [s_wave3_persuasion_alchemy_crafting](../../scenarios/scripts/s_wave3_persuasion_alchemy_crafting.txt) | R#5514 | V#7978 98.68 / 97.46 / 99.86 | V#7997 98.68 / 97.46 / 99.86 |
| [s_wave4_bound_summon_fog_saveload](../../scenarios/scripts/s_wave4_bound_summon_fog_saveload.txt) | R#5846 | V#7979 97.2 / 94.63 / 99.68 | V#8001 97.59 / 95.41 / 99.66 * |
| [s_wave4_prison_crime_stats_menus](../../scenarios/scripts/s_wave4_prison_crime_stats_menus.txt) | R#5524 | V#7981 88.48 / 93.92 / 75.78 * | V#8000 96.38 / 92.89 / 99.82 * |
| [s_wave4_traps_hinges_oblivion_shaders](../../scenarios/scripts/s_wave4_traps_hinges_oblivion_shaders.txt) | R#5739 | V#7977 93.42 / 87.83 / 98.58 * | V#7996 90.97 / 86.71 / 93.19 * |
| [s_weather_dawn_cloudy_overcast_audio](../../scenarios/scripts/s_weather_dawn_cloudy_overcast_audio.txt) | R#5546 | V#7985 98.79 / 97.67 / 99.86 * | V#8005 98.79 / 97.67 / 99.86 |
| [s_world_weather_cmds](../../scenarios/scripts/s_world_weather_cmds.txt) | R#5801 | V#7980 98.6 / 97.33 / 99.81 | V#7999 98.61 / 97.33 / 99.83 |

### Third pass

| Scenario | Retail | B131 | B132 |
|---|---:|---|---|
| [s_progression_21skills_levelup](../../scenarios/scripts/s_progression_21skills_levelup.txt) | R#5541 | V#8021 99.28 / 98.65 / 99.87 | V#8017 99.48 / 99.08 / 99.83 |
| [s_spawn_guard_fp](../../scenarios/scripts/s_spawn_guard_fp.txt) | R#5575 | V#8020 98.34 / 96.68 / 100.0 | V#8016 99.15 / 98.3 / 100.0 |
| [s_wave4_bound_summon_fog_saveload](../../scenarios/scripts/s_wave4_bound_summon_fog_saveload.txt) | R#5846 | V#8022 98.43 / 97.09 / 99.67 | V#8014 97.68 / 95.6 / 99.67 |
| [s_wave4_traps_hinges_oblivion_shaders](../../scenarios/scripts/s_wave4_traps_hinges_oblivion_shaders.txt) | R#5739 | V#8019 85.22 / 79.29 / 87.35 * | V#8015 88.92 / 85.79 / 88.64 |
| [s_weather_dawn_cloudy_overcast_audio](../../scenarios/scripts/s_weather_dawn_cloudy_overcast_audio.txt) | R#5546 | V#8023 98.78 / 97.67 / 99.84 * | V#8018 98.78 / 97.67 / 99.85 * |
