# ~~G-53 | Scamp cleanup on exit~~

Covered by [new-coke/viblivion#112](https://github.com/new-coke/viblivion/pull/112), [1515849](https://github.com/gnarlyman/viblivion/commit/15158495e994860af1cf04035a1f44e838168919). The four ordinary-heap mid-fade crashes did not recur on the fix. The original jail and dawn cases and the full run ledger follow.

**Game issue / AI / Ownership.** A summoned Scamp can disappear from its physical cell while its persistent owner still has a reference to it. Exiting during the fade can then crash the game.

## First deletion

The earlier production failure was V#7932 on B132 after the last save of [the dawn weather scenario](../../../scenarios/scripts/s_weather_dawn_cloudy_overcast_audio.txt). The dump showed the second deletion of a Scamp during persistent-cell cleanup. The original report was [the jail scenario](../../../scenarios/scripts/s_crime_bounty_jail_stolen_confiscation.txt), V#3169. Neither historical dump records the stack of the first deletion.

I replayed the same lifecycle with an explicit summon and dismissal at Talos Bridge. The game and the tests use separate commits.

| Build | Revision | Purpose |
|---|---|---|
| B131 | `24f31ba061445033fdffc0ef698ae2ed9c4af180` | Upstream main |
| B133 | `15158495e994860af1cf04035a1f44e838168919` | Main plus the detach guard |
| B132 | `70a91e028a333d4aec06e560e1f7b7eb447d51ba` | Main plus [#104](https://github.com/new-coke/viblivion/pull/104) |
| Local combination | `4d54f61ad7e9afd598c7deb9c0e7705bcb310fdb` | #104 plus the identical guard |

Probe numbers below are local to the isolated G-53 database. V and R numbers refer to the main QA database. All game runs used the 60 Hz headless shim, HDR on, Bloom off, MSAA 0. The sweep also used weather sync. The standalone probes set weather and time after loading the exterior.

### Matched test-only traces

Both diagnostic builds tracked the object passed to `HighProcess::FadeAndDelete`. The trace compared identity at detach, immediately before deletion, after the delete returned and before using the reference in `ClearRefList`. If a list still held the tracked object after its deletion, the diagnostic code recorded the event and removed the stale entry without using it. This is why the baseline trace can finish. Neither the logging nor that diagnostic skip is part of the fix.

| Test | Before | After |
|---|---|---|
| [Default fade](../../../scenarios/scripts/s_g53_natural.txt) | [Probe 4](probe-4.txt), quit 250 ms after dispel | [Probe 5](probe-5.txt), quit 266 ms after dispel |
| [Extended fade](../../../scenarios/scripts/s_g53_fade.txt) | [Probe 1](probe-1.txt) | [Probe 2](probe-2.txt) |

* **Before, failed ownership check in both trials.** Scamp base `000C8924` was in exterior cell `00005ECE`. With clearing active, `Actor::ChangeProcessLevel` deleted the fading actor while moving from high to middle-high. The delete returned. The persistent cell `00023777` subsequently encountered that same object.
* **After, passed in both trials.** The physical cell released its association. The persistent owner reached the live actor and its single deletion returned. No earlier deletion occurred.
* The default-fade scripts both finished with three assertions passed. The extended-fade scripts deliberately held the window open until shutdown. Both logged STOPPED with three checks passed, zero failures and zero errors. The script checks placement and the spell changing from active to inactive. The lifetime trace tests ownership.

![Scamp shortly after dismissal, before and after](../../assets/g53-shutdown.gif)

The named `Repro_dismissed` frames show the Scamp still visible just after the spell ended. The position varies with AI. The frames establish the scene and timing. Only the trace establishes when the deletion occurred.

### Independent checks without lifetime tracing

| Input | Before | After |
|---|---|---|
| [Normal fade with #104](natural.txt), heap diagnostics mode 2 | [Probe 9](probe-9.txt) failed at shutdown | [Probe 8](probe-8.txt) exited 0 |
| [Console paste without #104](../../../scenarios/scripts/s_g53_paste.txt), heap diagnostics mode 2 | Probe 10 failed at shutdown | Probe 11 exited 0. Probe 7 also exited 0 on the normal heap |

Both failure dumps show `TESForm::GetFile` called by `TESObjectREFR::GetRefPersists` from `TESObjectCELL::ClearRefList` during `TESWorldSpace` destruction. The diagnostic heap exposes the stale read before a second delete. The original V#7932 failed later during the second free. These are separate observations. Raw dumps and private save files stay local.

For a manual test use a disposable game with god mode off. Paste [the extended script](fade.txt) in the game console on a build with #104. Quit to desktop as soon as the dismissal is shown. Do not save the modified character. The normal fade lasts only half a second and requires precise exit timing. An ordinary heap can mask the error even when the reference is stale.

### Ordinary heap with #104

| Scenario | Baseline probe | Fixed probe | Result |
|---|---|---|---|
| [Normal fade](../../../scenarios/scripts/s_g53_natural.txt) | [19](probe-19.txt), crash | [14](probe-14.txt), exit 0 | PASS 3/3 on both before exit |
| [Extended fade](../../../scenarios/scripts/s_g53_fade.txt) | [18](probe-18.txt), crash | [13](probe-13.txt), exit 0 | STOPPED at exit after 3/3 on both |
| [Still active](../../../scenarios/scripts/s_g53_active.txt) | 12 | 17 | Both exit 0, 2/2 checks each |
| [Fade finished](../../../scenarios/scripts/s_g53_complete.txt) | 16 | 15 | Both exit 0, 3/3 checks each |
| [Exterior to interior and back](../../../scenarios/scripts/s_g53_travel.txt) | 20 | 21 | Both exit 0, 5/5 checks each |

Both ordinary-heap crashes reported `0xC0000374` during the deleting destructor called from `ClearRefList`, matching V#7932. A PASS in Repro.log only covers the in-world assertions. We checked the final process exit separately. Probe 3 was discarded because removing the casting setup prevented the summon. Probe 6 never reached the exterior and was also discarded. The final scripts check or log both preconditions.

The first focused batch briefly overlapped another workload at 14 games. The baseline and fix both reached the intended state. We reduced subsequent concurrency and used actual command and exit times to check the fade window.

Repeating both mid-fade cases at width two produced exactly the same outcomes. Baseline [22](probe-22.txt) and [24](probe-24.txt) both crashed in the same cleanup path. Fixed [23](probe-23.txt) and [25](probe-25.txt) both exited 0. Altogether **4/4 crashes before, 0/4 after** on the ordinary heap. The default-fade quit times were 250 to 266 ms after dismissal. With the extended fade, each quit was 7.583 seconds after dismissal.

## Regression coverage

The current scenario index contains 74 confirmed scenarios. B131 and B133 each finished all 74 at exit code 0 and captured 839/839 expected frames using the same 74 Retail runs, with no fallback. We verified the headless flag and renderer settings per run. The explicit Alt+F4 case omits the normal quit marker on both builds. Five historical database entries have no entry in the current index.

**First pass.** The comparator classified 55 pairs as IDENTICAL, 11 as CHANGED, five as improved relative to Retail and three as lower relative to Retail. These are comparator labels. IDENTICAL allows small differences. The direct comparison uses the latest matching B131 run per scenario, including 20 previously repeated controls, and the same Retail IDs as the original B131 sweep. Original B131 totals included 16 state/system flags and four divergent scenarios. B133 had 17 flags and four divergent scenarios.

**End saves.** B131 captured 76 saves and B133 captured 75. The one difference came from the self-shadow test. V#8066 logged ?You cannot save right now? before shutdown. The final frames show [a short guard greeting on V#7868](guard-short.png) and [a longer one on V#8066](guard-long.png). The direct comparison used another successful B131 control, V#7988. The code change does not run until clearing starts.

**Jail control.** We ran the unconfirmed jail scenario separately from the 74. V#8104 on main still had the [skill-loss prompt](jail-main.png) open and refused the save. V#8105 on the fix reached [the courtyard fight](jail-fixed.png) and saved. Both captured seven frames and exited 0. This pair alone cannot establish a fix because the two runs finished in different states.

**Performance.** These tests pin the simulation rate. No uncapped gameplay performance or VRAM measurement was taken. The change skips work while clearing game data.


On the second jail pass both [main V#8146](jail-repeat-main.png) and [fix V#8145](jail-repeat-fixed.png) reached the courtyard fight, captured 7/7 shots, saved and exited normally. No matching Retail score was available for this extra pair. The timed tests above independently verify that the actor was actually fading during shutdown.

**Reruns.** Fresh runs of all 19 differing scenarios plus the jail, save/load and dawn controls produced 15 IDENTICAL, 6 CHANGED and 1 IMPROVED_VS_RETAIL. The three lower scores did not repeat. Self-shadow V#8124 and V#8125 both saved and scored 93.07% headline. Guard arrest resistance matched at 95.24%. The prison menus scored 46.41% and 47.15% with state/system flags on both sides. These are comparisons with Retail. Equal scores do not imply perfect parity.

The second pass introduced two additional save comparison flags on B133. V#8101 differed in the player's saved record, including 0.6 points of hand-to-hand skill usage in the direct comparison. The crafting pair V#8112 and V#8113 assigned different IDs to created items. Both original crafting runs already had save flags. We repeated all seven non-identical cases in reverse order.


The save/load rerun V#8144 on the fix matched V#8147 on main at 100.00% save score, zero failed invariants. Main V#8147 also matched the previously flagged V#8101 at 100.00%. In crafting, B131 itself varied between V#8112 and V#8151. Comparing the three B133 saves (V#8039, V#8113, V#8150) with original main V#7841 yielded 99.98%, 99.87% and 99.98% save scores with zero failed invariants. This checks the record differences against same-build variation. Save scores are distinct from the overall headline below.

The comparison command used different timing from the initial sweep for seven cases. Within each pair the effective settings, input schedule and renderer matched. A further pass with pinned Retail goldens restored the original sweep schedule on both builds. The tables separate these passes so that a timing change between batches is not treated as a build change.

**Result.** No repeatable new regression found. In the pinned repeats four headline scores matched. Prison and bound-summon scores were higher on the fix. The traps score was 91.85% vs 93.42%, within main's observed 85.22?93.42% range. Both builds had scored 93.42% in the original sweep (V#7842 and V#8040) and both retain the same three save checks on this timeline. These results do not establish Retail parity or rule out every shutdown failure.

## Run ledger

All numeric score columns are **headline percentages**. Direct compares the two game builds. Each Retail column compares the named build with the same R run. The reverse table keeps main on the left, although the fixed build was scheduled first. The jail comparison has no matching Retail golden here.


### Initial comparison

| Scenario | Retail | Main | Fix | Main vs Retail | Fix vs Retail | Direct | Classification |
|---|---:|---:|---:|---:|---:|---:|---|
| [s_actor_script_cmds](../../../scenarios/scripts/s_actor_script_cmds.txt) | R#5513 | V#7975 | V#8031 | 97.56 | 97.61 | 98.46 | CHANGED |
| [s_alt_f4_quit_flash](../../../scenarios/scripts/s_alt_f4_quit_flash.txt) | R#5576 | V#7897 | V#8095 | 99.34 | 99.34 | 100.0 | IDENTICAL |
| [s_books_scrolls_keybind_tags](../../../scenarios/scripts/s_books_scrolls_keybind_tags.txt) | R#5551 | V#7863 | V#8061 | 99.62 | 99.62 | 100.0 | IDENTICAL |
| [s_bow_staves](../../../scenarios/scripts/s_bow_staves.txt) | R#5536 | V#7851 | V#8049 | 95.7 | 95.7 | 100.0 | IDENTICAL |
| [s_broadphase_transition_crash](../../../scenarios/scripts/s_broadphase_transition_crash.txt) | R#5552 | V#7864 | V#8062 | 98.3 | 98.3 | 99.99 | IDENTICAL |
| [s_cave_crackedwood](../../../scenarios/scripts/s_cave_crackedwood.txt) | R#5563 | V#7878 | V#8076 | 99.37 | 99.37 | 99.97 | IDENTICAL |
| [s_cell_tour](../../../scenarios/scripts/s_cell_tour.txt) | R#5548 | V#7860 | V#8058 | 89.97 | 89.97 | 99.99 | IDENTICAL |
| [s_city_chorrol](../../../scenarios/scripts/s_city_chorrol.txt) | R#5490 | V#7875 | V#8073 | 96.57 | 96.57 | 99.99 | IDENTICAL |
| [s_coast_fort](../../../scenarios/scripts/s_coast_fort.txt) | R#5489 | V#7989 | V#8071 | 98.63 | 98.63 | 100.0 | IDENTICAL |
| [s_combat_formulas_deterministic](../../../scenarios/scripts/s_combat_formulas_deterministic.txt) | R#5560 | V#7872 | V#8070 | 99.29 | 99.29 | 100.0 | IDENTICAL |
| [s_combat_knockback_ragdoll_block](../../../scenarios/scripts/s_combat_knockback_ragdoll_block.txt) | R#5487 | V#7976 | V#8042 | 84.1 | 90.08 | 84.06 | IMPROVED_VS_RETAIL |
| [s_console_click_disable_barrel](../../../scenarios/scripts/s_console_click_disable_barrel.txt) | R#5557 | V#7870 | V#8068 | 95.42 | 95.42 | 99.98 | IDENTICAL |
| [s_console_menu_race](../../../scenarios/scripts/s_console_menu_race.txt) | R#5574 | V#7892 | V#8090 | 99.26 | 99.26 | 100.0 | IDENTICAL |
| [s_console_world_cmds](../../../scenarios/scripts/s_console_world_cmds.txt) | R#5821 | V#7983 | V#8044 | 96.89 | 96.89 | 100.0 | IDENTICAL |
| [s_crafting_spellmaking_enchant_sigil](../../../scenarios/scripts/s_crafting_spellmaking_enchant_sigil.txt) | R#5520 | V#7841 | V#8039 | 98.03 | 99.16 | 98.81 | IMPROVED_VS_RETAIL |
| [s_creature_brawl](../../../scenarios/scripts/s_creature_brawl.txt) | R#5518 | V#7836 | V#8034 | 94.45 | 94.45 | 100.0 | IDENTICAL |
| [s_death_load](../../../scenarios/scripts/s_death_load.txt) | R#5550 | V#7987 | V#8060 | 97.04 | 97.13 | 99.91 | IDENTICAL |
| [s_dialogue_barter](../../../scenarios/scripts/s_dialogue_barter.txt) | R#5553 | V#7865 | V#8063 | 98.75 | 98.75 | 100.0 | IDENTICAL |
| [s_display_widescreen_msaa_bloom_matrix](../../../scenarios/scripts/s_display_widescreen_msaa_bloom_matrix.txt) | R#5558 | V#7871 | V#8069 | 99.43 | 99.43 | 100.0 | IDENTICAL |
| [s_door_exit](../../../scenarios/scripts/s_door_exit.txt) | R#6011 | V#7889 | V#8087 | 99.62 | 99.62 | 100.0 | IDENTICAL |
| [s_economy_barter_haggle_services](../../../scenarios/scripts/s_economy_barter_haggle_services.txt) | R#5519 | V#7838 | V#8036 | 99.68 | 99.75 | 99.85 | CHANGED |
| [s_exotic_creatures_weapons](../../../scenarios/scripts/s_exotic_creatures_weapons.txt) | R#5516 | V#7834 | V#8032 | 96.45 | 96.45 | 100.0 | IDENTICAL |
| [s_facegen_racemenu_chargen](../../../scenarios/scripts/s_facegen_racemenu_chargen.txt) | R#5555 | V#7867 | V#8065 | 99.43 | 99.43 | 100.0 | IDENTICAL |
| [s_fight](../../../scenarios/scripts/s_fight.txt) | R#5814 | V#7879 | V#8077 | 98.77 | 98.77 | 100.0 | IDENTICAL |
| [s_guard_arrest_jail](../../../scenarios/scripts/s_guard_arrest_jail.txt) | R#5816 | V#7992 | V#8080 | 96.29 | 95.9 | 99.18 | CHANGED |
| [s_guard_arrest_resist](../../../scenarios/scripts/s_guard_arrest_resist.txt) | R#5570 | V#7887 | V#8085 | 98.05 | 95.24 | 95.26 | REGRESSED_VS_RETAIL |
| [s_havok_alchemy_traps](../../../scenarios/scripts/s_havok_alchemy_traps.txt) | R#5740 | V#7849 | V#8047 | 99.5 | 99.5 | 100.0 | IDENTICAL |
| [s_inn_roxey](../../../scenarios/scripts/s_inn_roxey.txt) | R#5556 | V#7869 | V#8067 | 99.27 | 99.27 | 100.0 | IDENTICAL |
| [s_items_use](../../../scenarios/scripts/s_items_use.txt) | R#5545 | V#7857 | V#8055 | 96.73 | 96.73 | 100.0 | IDENTICAL |
| [s_items_use2](../../../scenarios/scripts/s_items_use2.txt) | R#5547 | V#7986 | V#8057 | 98.95 | 98.95 | 100.0 | IDENTICAL |
| [s_keep_leyawiin](../../../scenarios/scripts/s_keep_leyawiin.txt) | R#5565 | V#7880 | V#8078 | 99.56 | 99.89 | 99.75 | CHANGED |
| [s_lockpick_sneak](../../../scenarios/scripts/s_lockpick_sneak.txt) | R#5568 | V#7886 | V#8084 | 99.32 | 99.32 | 100.0 | IDENTICAL |
| [s_look_around](../../../scenarios/scripts/s_look_around.txt) | R#5573 | V#7890 | V#8088 | 99.04 | 99.04 | 100.0 | IDENTICAL |
| [s_magic_resist_reflect_chameleon_dispel](../../../scenarios/scripts/s_magic_resist_reflect_chameleon_dispel.txt) | R#5523 | V#7982 | V#8043 | 98.19 | 98.19 | 100.0 | IDENTICAL |
| [s_main_menu_movie_reset_flash](../../../scenarios/scripts/s_main_menu_movie_reset_flash.txt) | R#5785 | V#7899 | V#8097 | 23.08 | 23.08 | 100.0 | IDENTICAL |
| [s_menus_tabs](../../../scenarios/scripts/s_menus_tabs.txt) | R#5571 | V#7888 | V#8086 | 99.79 | 99.79 | 100.0 | IDENTICAL |
| [s_menus_tour](../../../scenarios/scripts/s_menus_tour.txt) | R#5542 | V#7855 | V#8053 | 99.67 | 99.67 | 100.0 | IDENTICAL |
| [s_npc_brawl](../../../scenarios/scripts/s_npc_brawl.txt) | R#5530 | V#7848 | V#8046 | 96.59 | 96.59 | 100.0 | IDENTICAL |
| [s_oblivion_plane](../../../scenarios/scripts/s_oblivion_plane.txt) | R#5561 | V#7990 | V#8072 | 98.53 | 98.53 | 100.0 | IDENTICAL |
| [s_pr81_icmarket_flicker](../../../scenarios/scripts/s_pr81_icmarket_flicker.txt) | R#6286 | V#7891 | V#8089 | 92.8 | 92.8 | 99.98 | IDENTICAL |
| [s_progression_21skills_levelup](../../../scenarios/scripts/s_progression_21skills_levelup.txt) | R#5541 | V#8021 | V#8051 | 99.28 | 99.28 | 100.0 | IDENTICAL |
| [s_quest_stages](../../../scenarios/scripts/s_quest_stages.txt) | R#5549 | V#7861 | V#8059 | 97.65 | 97.65 | 100.0 | IDENTICAL |
| [s_render_debug_cmds](../../../scenarios/scripts/s_render_debug_cmds.txt) | R#5486 | V#7840 | V#8038 | 98.68 | 98.68 | 100.0 | IDENTICAL |
| [s_render_material_decal_zoo_locked](../../../scenarios/scripts/s_render_material_decal_zoo_locked.txt) | R#5554 | V#7866 | V#8064 | 99.38 | 99.38 | 100.0 | IDENTICAL |
| [s_save_load_menus](../../../scenarios/scripts/s_save_load_menus.txt) | R#5511 | V#7833 | V#8027 | 92.8 | 92.8 | 100.0 | IDENTICAL |
| [s_script_actor_queries](../../../scenarios/scripts/s_script_actor_queries.txt) | R#5779 | V#7831 | V#8024 | 97.97 | 97.97 | 100.0 | IDENTICAL |
| [s_self_shadow_bias](../../../scenarios/scripts/s_self_shadow_bias.txt) | R#5778 | V#7988 | V#8066 | 93.09 | 70.68 | 77.17 | REGRESSED_VS_RETAIL |
| [s_shadow_fade_check](../../../scenarios/scripts/s_shadow_fade_check.txt) | R#6277 | V#7883 | V#8081 | 94.08 | 93.64 | 96.87 | CHANGED |
| [s_shadow_fade_gif](../../../scenarios/scripts/s_shadow_fade_gif.txt) | R#6287 | V#7893 | V#8091 | 67.67 | 67.67 | 99.98 | IDENTICAL |
| [s_shadow_fade_npc](../../../scenarios/scripts/s_shadow_fade_npc.txt) | R#6279 | V#7885 | V#8083 | 69.27 | 69.27 | 99.98 | IDENTICAL |
| [s_shop_wait](../../../scenarios/scripts/s_shop_wait.txt) | R#5566 | V#7881 | V#8079 | 98.65 | 98.72 | 99.61 | CHANGED |
| [s_spawn_guard_fp](../../../scenarios/scripts/s_spawn_guard_fp.txt) | R#5575 | V#8020 | V#8094 | 98.34 | 99.15 | 98.89 | IMPROVED_VS_RETAIL |
| [s_spell_cast](../../../scenarios/scripts/s_spell_cast.txt) | R#5544 | V#7856 | V#8054 | 98.52 | 98.52 | 100.0 | IDENTICAL |
| [s_spells_ranged_summon](../../../scenarios/scripts/s_spells_ranged_summon.txt) | R#5528 | V#7847 | V#8045 | 92.78 | 92.76 | 99.28 | CHANGED |
| [s_startup_main_menu](../../../scenarios/scripts/s_startup_main_menu.txt) | R#5784 | V#7898 | V#8096 | 99.08 | 99.08 | 100.0 | IDENTICAL |
| [s_strafe](../../../scenarios/scripts/s_strafe.txt) | R#5493 | V#7894 | V#8092 | 99.26 | 99.26 | 100.0 | IDENTICAL |
| [s_swamp_telepe](../../../scenarios/scripts/s_swamp_telepe.txt) | R#5562 | V#7876 | V#8074 | 82.62 | 82.36 | 96.48 | CHANGED |
| [s_third_person_reticle](../../../scenarios/scripts/s_third_person_reticle.txt) | R#7704 | V#7991 | V#8075 | 99.02 | 99.4 | 99.0 | IMPROVED_VS_RETAIL |
| [s_triangle_pick_distance_scaling](../../../scenarios/scripts/s_triangle_pick_distance_scaling.txt) | R#5532 | V#7850 | V#8048 | 99.06 | 99.06 | 100.0 | IDENTICAL |
| [s_unlocked_fps_240hz_simulation_parity](../../../scenarios/scripts/s_unlocked_fps_240hz_simulation_parity.txt) | R#5540 | V#7852 | V#8050 | 93.83 | 93.83 | 100.0 | IDENTICAL |
| [s_walk](../../../scenarios/scripts/s_walk.txt) | R#5492 | V#7895 | V#8093 | 99.7 | 99.7 | 100.0 | IDENTICAL |
| [s_water_swim_horse](../../../scenarios/scripts/s_water_swim_horse.txt) | R#5822 | V#7854 | V#8052 | 74.0 | 74.0 | 99.99 | IDENTICAL |
| [s_wave2_crime_combat_havok](../../../scenarios/scripts/s_wave2_crime_combat_havok.txt) | R#5512 | V#7826 | V#8025 | 93.27 | 93.27 | 100.0 | IDENTICAL |
| [s_wave2_magic_vampire_shrine](../../../scenarios/scripts/s_wave2_magic_vampire_shrine.txt) | R#6949 | V#7974 | V#8026 | 88.09 | 87.81 | 96.82 | CHANGED |
| [s_wave2_services_progression_ui](../../../scenarios/scripts/s_wave2_services_progression_ui.txt) | R#5517 | V#7835 | V#8033 | 99.68 | 99.68 | 100.0 | IDENTICAL |
| [s_wave3_particles_magic_effects](../../../scenarios/scripts/s_wave3_particles_magic_effects.txt) | R#5848 | V#7829 | V#8030 | 94.75 | 94.75 | 99.99 | IDENTICAL |
| [s_wave3_persuasion_alchemy_crafting](../../../scenarios/scripts/s_wave3_persuasion_alchemy_crafting.txt) | R#5514 | V#7978 | V#8029 | 98.68 | 98.68 | 100.0 | IDENTICAL |
| [s_wave3_underwater_stealth_mounted](../../../scenarios/scripts/s_wave3_underwater_stealth_mounted.txt) | R#5507 | V#7839 | V#8037 | 90.69 | 90.69 | 100.0 | IDENTICAL |
| [s_wave4_bound_summon_fog_saveload](../../../scenarios/scripts/s_wave4_bound_summon_fog_saveload.txt) | R#5846 | V#8022 | V#8035 | 98.43 | 97.56 | 98.29 | CHANGED |
| [s_wave4_prison_crime_stats_menus](../../../scenarios/scripts/s_wave4_prison_crime_stats_menus.txt) | R#5524 | V#7981 | V#8041 | 88.48 | 87.4 | 96.31 | REGRESSED_VS_RETAIL |
| [s_wave4_traps_hinges_oblivion_shaders](../../../scenarios/scripts/s_wave4_traps_hinges_oblivion_shaders.txt) | R#5739 | V#8019 | V#8040 | 85.22 | 93.42 | 86.24 | IMPROVED_VS_RETAIL |
| [s_weather_dawn_cloudy_overcast_audio](../../../scenarios/scripts/s_weather_dawn_cloudy_overcast_audio.txt) | R#5546 | V#8023 | V#8056 | 98.78 | 98.78 | 99.95 | IDENTICAL |
| [s_wolf_death](../../../scenarios/scripts/s_wolf_death.txt) | R#5817 | V#7884 | V#8082 | 98.35 | 98.35 | 100.0 | IDENTICAL |
| [s_world_weather_cmds](../../../scenarios/scripts/s_world_weather_cmds.txt) | R#5801 | V#7980 | V#8028 | 98.6 | 98.6 | 99.38 | CHANGED |

### Fresh matched repeats

| Scenario | Retail | Main | Fix | Main vs Retail | Fix vs Retail | Direct | Classification |
|---|---:|---:|---:|---:|---:|---:|---|
| [s_actor_script_cmds](../../../scenarios/scripts/s_actor_script_cmds.txt) | R#5513 | V#8106 | V#8107 | 19.86 | 19.86 | 100.0 | IDENTICAL |
| [s_combat_knockback_ragdoll_block](../../../scenarios/scripts/s_combat_knockback_ragdoll_block.txt) | R#5487 | V#8118 | V#8119 | 92.0 | 92.0 | 100.0 | IDENTICAL |
| [s_crafting_spellmaking_enchant_sigil](../../../scenarios/scripts/s_crafting_spellmaking_enchant_sigil.txt) | R#5520 | V#8112 | V#8113 | 98.56 | 99.16 | 98.42 | CHANGED |
| [s_crime_bounty_jail_stolen_confiscation](../../../scenarios/scripts/s_crime_bounty_jail_stolen_confiscation.txt) | n/a | V#8104 | V#8105 | n/a | n/a | 57.71 | CHANGED |
| [s_economy_barter_haggle_services](../../../scenarios/scripts/s_economy_barter_haggle_services.txt) | R#5519 | V#8110 | V#8111 | 99.68 | 99.67 | 99.99 | IDENTICAL |
| [s_guard_arrest_jail](../../../scenarios/scripts/s_guard_arrest_jail.txt) | R#5816 | V#8134 | V#8135 | 96.0 | 96.0 | 100.0 | IDENTICAL |
| [s_guard_arrest_resist](../../../scenarios/scripts/s_guard_arrest_resist.txt) | R#5570 | V#8138 | V#8139 | 95.24 | 95.24 | 100.0 | IDENTICAL |
| [s_keep_leyawiin](../../../scenarios/scripts/s_keep_leyawiin.txt) | R#5565 | V#8130 | V#8131 | 99.56 | 99.56 | 100.0 | IDENTICAL |
| [s_save_load_menus](../../../scenarios/scripts/s_save_load_menus.txt) | R#5511 | V#8102 | V#8101 | 84.86 | 84.71 | 99.22 | CHANGED |
| [s_self_shadow_bias](../../../scenarios/scripts/s_self_shadow_bias.txt) | R#5778 | V#8124 | V#8125 | 93.07 | 93.07 | 99.98 | IDENTICAL |
| [s_shadow_fade_check](../../../scenarios/scripts/s_shadow_fade_check.txt) | R#6277 | V#8136 | V#8137 | 94.08 | 94.08 | 99.98 | IDENTICAL |
| [s_shop_wait](../../../scenarios/scripts/s_shop_wait.txt) | R#5566 | V#8132 | V#8133 | 98.65 | 98.65 | 100.0 | IDENTICAL |
| [s_spawn_guard_fp](../../../scenarios/scripts/s_spawn_guard_fp.txt) | R#5575 | V#8140 | V#8141 | 99.15 | 99.15 | 100.0 | IDENTICAL |
| [s_spells_ranged_summon](../../../scenarios/scripts/s_spells_ranged_summon.txt) | R#5528 | V#8120 | V#8121 | 92.76 | 92.76 | 100.0 | IDENTICAL |
| [s_swamp_telepe](../../../scenarios/scripts/s_swamp_telepe.txt) | R#5562 | V#8126 | V#8127 | 82.62 | 82.62 | 99.99 | IDENTICAL |
| [s_third_person_reticle](../../../scenarios/scripts/s_third_person_reticle.txt) | R#7704 | V#8128 | V#8129 | 99.66 | 99.66 | 100.0 | IDENTICAL |
| [s_wave2_magic_vampire_shrine](../../../scenarios/scripts/s_wave2_magic_vampire_shrine.txt) | R#6949 | V#8099 | V#8100 | 87.81 | 87.81 | 100.0 | IDENTICAL |
| [s_wave4_bound_summon_fog_saveload](../../../scenarios/scripts/s_wave4_bound_summon_fog_saveload.txt) | R#5846 | V#8108 | V#8109 | 97.51 | 97.83 | 97.53 | CHANGED |
| [s_wave4_prison_crime_stats_menus](../../../scenarios/scripts/s_wave4_prison_crime_stats_menus.txt) | R#5524 | V#8116 | V#8117 | 46.41 | 47.15 | 96.14 | CHANGED |
| [s_wave4_traps_hinges_oblivion_shaders](../../../scenarios/scripts/s_wave4_traps_hinges_oblivion_shaders.txt) | R#5739 | V#8114 | V#8115 | 33.96 | 33.96 | 100.0 | IDENTICAL |
| [s_weather_dawn_cloudy_overcast_audio](../../../scenarios/scripts/s_weather_dawn_cloudy_overcast_audio.txt) | R#5546 | V#8122 | V#8123 | 98.79 | 98.78 | 99.96 | IMPROVED_VS_RETAIL |
| [s_world_weather_cmds](../../../scenarios/scripts/s_world_weather_cmds.txt) | R#5801 | V#8098 | V#8103 | 74.0 | 73.88 | 95.13 | CHANGED |

### Reverse-order checks

| Scenario | Retail | Main | Fix | Main vs Retail | Fix vs Retail | Direct | Classification |
|---|---:|---:|---:|---:|---:|---:|---|
| [s_crafting_spellmaking_enchant_sigil](../../../scenarios/scripts/s_crafting_spellmaking_enchant_sigil.txt) | R#5520 | V#8151 | V#8150 | 99.15 | 99.16 | 99.54 | CHANGED |
| [s_crime_bounty_jail_stolen_confiscation](../../../scenarios/scripts/s_crime_bounty_jail_stolen_confiscation.txt) | n/a | V#8146 | V#8145 | n/a | n/a | 90.12 | CHANGED |
| [s_save_load_menus](../../../scenarios/scripts/s_save_load_menus.txt) | R#5511 | V#8147 | V#8144 | 84.71 | 84.71 | 100.0 | IDENTICAL |
| [s_wave4_bound_summon_fog_saveload](../../../scenarios/scripts/s_wave4_bound_summon_fog_saveload.txt) | R#5846 | V#8149 | V#8148 | 97.41 | 96.61 | 98.15 | CHANGED |
| [s_wave4_prison_crime_stats_menus](../../../scenarios/scripts/s_wave4_prison_crime_stats_menus.txt) | R#5524 | V#8153 | V#8152 | 46.41 | 47.15 | 96.14 | CHANGED |
| [s_weather_dawn_cloudy_overcast_audio](../../../scenarios/scripts/s_weather_dawn_cloudy_overcast_audio.txt) | R#5546 | V#8155 | V#8154 | 98.79 | 98.79 | 99.97 | CHANGED |
| [s_world_weather_cmds](../../../scenarios/scripts/s_world_weather_cmds.txt) | R#5801 | V#8143 | V#8142 | 74.02 | 73.87 | 95.14 | CHANGED |

### Original timing repeated with pinned Retail runs

| Scenario | Retail | Main | Fix | Main headline % | Fix headline % | Main visual % | Fix visual % |
|---|---:|---:|---:|---:|---:|---:|---:|
| [s_actor_script_cmds](../../../scenarios/scripts/s_actor_script_cmds.txt) | R#5513 | V#8167 | V#8157 | 97.61 | 97.61 | 95.29 | 95.29 |
| [s_guard_arrest_jail](../../../scenarios/scripts/s_guard_arrest_jail.txt) | R#5816 | V#8169 | V#8162 | 96.29 | 96.29 | 92.68 | 92.68 |
| [s_save_load_menus](../../../scenarios/scripts/s_save_load_menus.txt) | R#5511 | V#8168 | V#8158 | 92.8 | 92.8 | 92.66 | 92.66 |
| [s_wave4_bound_summon_fog_saveload](../../../scenarios/scripts/s_wave4_bound_summon_fog_saveload.txt) | R#5846 | V#8164 | V#8160 | 95.9 | 97.36 | 92.03 | 94.98 |
| [s_wave4_prison_crime_stats_menus](../../../scenarios/scripts/s_wave4_prison_crime_stats_menus.txt) | R#5524 | V#8165 | V#8159 | 86.43 | 88.3 | 89.82 | 93.56 |
| [s_wave4_traps_hinges_oblivion_shaders](../../../scenarios/scripts/s_wave4_traps_hinges_oblivion_shaders.txt) | R#5739 | V#8166 | V#8161 | 93.42 | 91.85 | 87.83 | 85.8 |
| [s_world_weather_cmds](../../../scenarios/scripts/s_world_weather_cmds.txt) | R#5801 | V#8163 | V#8156 | 98.6 | 98.6 | 97.32 | 97.31 |
