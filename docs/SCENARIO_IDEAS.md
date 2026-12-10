# Scenario Ideas Backlog (`2026-12-08` Review)

> Migrated from [`docs/ISSUE_TRACKER.md`](ISSUE_TRACKER.md) Section G.

## Section G — New Scenario Ideas (from the 2026-12-08 scenario review)

Each idea targets a finding above; none is written yet. Prefer deterministic setups (`tai`, `SetRestrained`, fixed `SetPos`, `tdetect`) so a difference means an engine difference, and log values through console shots, since Retail keeps no console text.

| Idea | Catches | Sketch |
|---|---|---|
| `s_still_water_float` | G-35 | `coc` or `SetPos` into deep still water, idle 300 frames, end save; compare rest Z (Retail `-95.27`). Run at 60 and 240 Hz. |
| `s_self_cast_timing` | G-36, G-41 | Quiet cell; self-cast Night Eye, Light, Shield, Chameleon with `C`; a shot every 6 frames for 60 frames after each cast. |
| `s_placeatme_settle_probe` | G-37 | `placeatme` a wolf, a guard and a crate at 85/90 u in several cells with AI off; `prid` + `getpos x/y/z` console shots at 0 and 30 frames. |
| `s_npc_schedule_after_load` | G-38 | Load `weye.ess`, wait 10 frames, save; diff off-screen NPC positions. Repeat at two game hours. |
| `s_grass_shore_vs_inland` | G-39, H-47 | Fixed camera, `set gamehour`, long settle, shots at a shoreline and 500 u inland; also OldBridgeExterior standing still at +60/+300 frames. |
| `s_knockback_direction_creature` | G-34 | `tgm`, one hostile creature placed in front, player still; per-frame displacement sign for the first 3 hits; same with a guard. |
| `s_thatch_eave_probe` | G-80 | Close-ups of the Weye eave from the front and from below at two GameHours; fixed weather. |
| `s_grass_chunk_probe` | H-158 | A fixed grassy spot; shots after the load, after `tg`/`tg`, and after a 90° turn, to separate which chunks get built from the RNG. |
| `s_alpha_two_sided_zoo` | G-80 | Hair, thatch, banners and leaves at fixed weather and time; tests the face-direction / cull hypothesis on other two-sided assets. |
| `s_obse_vanilla_overrides` | H-161 | GetDisease is the only vanilla command the in-tree OBSE replaces; pin its console output plus a few OBSE query commands. |
| `s_bound_weapon_quickload_probe` | G-81 | Bound sword then bound bow, F5/F9, shots every 10 frames after the load. |
| `s_spell_impact_light_decay_probe` | G-82 | One frost bolt into a dark interior wall, AI off, shots every 6 frames for 4 s. |
| `s_cloud_scroll_after_load_probe` | H-162, H-145 | `fw` pinned before the `coc`; sky shots at 1, 10 and 30 s after the load, to separate a constant offset from a scroll-rate difference. |
| `s_tree_seed_probe` | H-137 | Repeat the TelepeExterior `coc` while viewing one tree type, to test the seed mechanism. |
| `s_player_yaw_hold_under_attack` | worker w1 yaw snaps | Same setup; assert yaw never changes without mouse input. |
| `s_deterministic_melee` | wolf_death lost hits | God mode, a fixed non-leveled `SetRestrained` NPC, 5 punches, then `player.getav HandToHand` usage and `GetPos` probes. |
| `s_restrained_horse_mount` | water_swim_horse, H-24 | `SetRestrained` the horse at a fixed `SetPos`, `face`, mount, dismount; check the activation name (Retail "White Horse" vs viblivion "My White Horse"). |
| `s_quest_timer_phase` | H-62 | New game / idle, no loads; shots every 30 frames to log when quest-tick popups appear on each engine. |
| `s_persuasion_tutorial_wait` | H-62 | Open persuasion, hold 900 frames, shots every 30 frames. |
| `s_console_activate_container_bg` | G-42 | Open a container from the console and with Space; shoot both backgrounds. |
| `s_camera_fov_probe` | inn_roxey zoom | Static first-person shot repeated through console toggles and NPC greetings in a busy inn, with FOV logged by the shim. |
| `s_console_query_blocks` | s_script_actor_queries | The current query list split into blocks of 6 with a console-open shot after each, so Retail's values are recorded. |
| `s_enchanted_arrows_static_targets` | bow_staves noise | Today's `s_bow_staves` with `tai` after the spawns. |
| `s_wander_determinism` | H-63 | `coc` into a shop, wait without restraining anyone, save; compare each wanderer's position. |
| `s_menu_fade_edges` | G-42 | Open each console-launched menu (`ShowBirthSignMenu`, `ShowClassMenu`, `ShowRaceMenu`, `Activate player 1`) and close the console at exactly 14, 15 and 16 frames after Enter, a shot after each; catches every Retail-ms vs viblivion-hi-res timer edge in one place. |
| `s_restrained_npc_pinned` | H-63 | `coc`, restrain an NPC and `SetPos`/`SetAngle` it to fixed coordinates, then `moveto` the player onto it and take dialogue shots. |
| `s_forceweather_worldspace_change` | H-68, G-43 | `fw 00038EEE 1`, `coc` into the Imperial City worldspace, shots at +30/+120/+300 with no weather-sync pin. |
| `s_rng_draw_parity` | G-43, H-68 | The same loading door 3 times with an early loading-screen shot; measures RNG draw-count drift via the tip. |
| `s_place_label_lifetime` | H-47(c) | Shots every 15 frames after loading into a named location. |
| `s_rng_dialogue_probe` | G-43 | Place a guard, commit a crime, record the greeting 5 times (reload each time). |
| `s_chameleon_detection` | G-41, G-44 | 100% Chameleon on the player, a hostile placed at 300 u with AI on; shots every 30 frames. |
| `s_console_coc_single_frame` | H-70 | A short console command immediately followed by `coc`, so the cell changes on the single gameplay frame; checks `load_mark` emission. |
| `s_speedtree_seed_after_load` | H-69 | Two back-to-back exterior `coc`s into tree-dense cells with long Retail loads; end saves; compare created refs and tree shapes. |
| `s_disease_transfer` | w16 (Helljoint on Retail only) | `tgm`, `player.setav resistdisease 0`, a restrained wolf, ~20 bites, then `player.getisdiseased`. |
| `s_hit_recoil_camera` | w16 wolf_death camera tilt | A fixed NPC lands one unblocked hit; shots every 5 frames. |
| `s_poisoned_weapon_hit` | G-46 | An NPC with a poisoned weapon hits the player; check the effect icon and shader. |
| `s_litebrite_matrix` | G-45 | `tlb` on/off in an interior and an exterior with statics, a skinned NPC, trees and LOD; `SetLightingPasses` variants. |
| `s_quest_timer_menu_pause` | H-72 | `SetLevel`/`ModPCSkill`, keep the console open 10 s, close, save at +2 s and +8 s. |
| harness lint: pin-window overlap | H-73 | Flag scripts whose events fall inside weather-pin windows (775–923, post-teleport pins). |
| `s_gamehour_jump_offscreen` | G-38 | Interior; `set gamehour to 12`, wait 300 frames, end save; a twin without the jump. Compare the off-screen actor set (`0xA126`, `0xA127`, …). |
| `s_console_output_matrix` | Console / Script Dispatch | Run each query command once, then shoot the console history; compares command dispatch, parameter checks and output formatting. |
| `s_thunder_flash_window` | `Sky.cpp:1668-1699` RNG | Thunderstorm weather, a shot every 10 frames for 10 s; tests whether the random-number stream stays in step. |
| `s_timer_edge_matrix` | H-109, G-41, G-60, G-67 | With no loads, tap W for 5, 6 and 7 frames, then hold for 12, 30 and 60 frames, each at 3 different start phases (+0/+1/+2 frames). Log per-frame position; every "N frames vs N/60 s" edge shows whether the shim clock matches Retail's 16/17/17 ms steps. The first regression test for the H-109 parity clock. |
| `s_same_cell_fast_travel` | H-108, G-70 | Fast travel between two map markers in one exterior worldspace (Weye → Waterfront), then a second travel back, with `fw` pins after each and shots every 15 frames through the loading screen. Checks `load_mark jump` emission and the pause length. |
| `s_teleport_overlap_matrix` | G-54, G-68 (PR #47) | `player.moveto` onto a door, a gate, a horse (±120 u) and a statue in turn, `getpos x/y/z` console shots at +3/+30 frames after each. Run on `main` and on any build containing PR #47 to track the `&& bsupported` push-out difference. |
| `s_death_ragdoll_flat` | G-66 | Open flat interior floor, AI off, `player.kill`; per-frame rest position and an end save. Separates the ragdoll physics from the death-animation RNG pick. |
| `s_menu_close_timing` | H-102 | Open and close the inventory, map, journal and pause menus with fixed key frames, logging the first gameplay frame after each close on both engines. Isolates the one-frame menu-close difference. |
| `s_knockback_pause_carryover` | knockback (w25) | An arrow hits, the console opens mid-stagger, `SetPos` back, close; checks that residual knockback plays out the same. |
| `s_leveled_npc_spawn_determinism` | H-69, G-43 | `placeatme` the six `00069adX` forms while paused, end save at once; compares leveled-gear rolls without combat. |
| `s_placeatme_fadein_timing` | H-25 (w30) | Spawn an NPC, shots every 5 frames over its fade-in. |
| `s_moveto_offset_placement_z` | G-54, G-35 | `player.moveto <restrained actor> ±120` at stable and fence spots, log `getpos z` after 2 s. |
| `s_hdr_aa_msaa_shimmer` (viblivion only) | Issue #70 | `iMultiSample=4` vs 0 at 1080p, 1 px pans with pan-compensated frame-to-frame change on the bright pillars. |
| `s_spawn_3d_latency` | H-81 | `placeatme` one fixed (non-leveled) NPC, close the console, shots at +1/+2/+5 frames, log `GetDetected`/`IsInCombat`; catches a varying 3D-attach frame. |
| `s_summon_quit_teardown` | G-53 | A Conjurer summons a Scamp in combat; save and quit with the summon alive (run with `--guard-heap 2`). |
| `s_invalid_position_npc_sweep` | G-52 | `coc` into many cells, end save at once; list NPCs whose position differs from their editor placement (random path-grid placement on attach) so scenarios can pin them. |
| `s_dialogue_voice_tail` | G-57 | A voiced topic with no follow-up; measure mode-2 length from the click to the dialogue close on both engines. |
| `s_creature_hit_guard_heap` | G-55 | Place a creature, hit it with melee and an arrow, run with `--guard-heap 1`: catches other reference-as-base-form reads past the end on x64. |
