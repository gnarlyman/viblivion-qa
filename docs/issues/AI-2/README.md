# AI-2 AI play proof of concept, session 1 (`vibqa play`)

_Formerly H-191._

**Harness / QA Shim and QA Runner & Scripts. Working; session 1 delivered on build 135 (`main-5a9f1a0-play`, upstream main `5a9f1a0`). Spec: [AI_PLAY_POC_SPEC.md](../../AI_PLAY_POC_SPEC.md) (deviations in its section 13).**

A model plays one headless `Oblivion64.exe` from `weye.ess`, one bounded physical action per frozen turn, through the shim's turn gate and the existing synthetic SDL input path. No console commands, teleports or state writes. A private judge decides whether it left the Weye house through the front door. Each session writes a self-refreshing `timeline.html` under `E:\ViblivionQA\ai_sessions\<id>\`.

```powershell
uv run vibqa play start --build-id 135 --goal weye_exit --driver claude-cli --model claude-opus-5-5 --start-seed 3
uv run vibqa play start --build-id 135 --driver external      # then: uv run vibqa play act <id> '<json>'
uv run vibqa play status|pause|resume|stop <id>
```

## Developer QA from New Game

See [the current objective and decision rules](../../AI_PLAY_POC_SPEC.md#guided-developer-qa). Build 135 has a verified [fresh start](../AI-8/README.md) and a separate chain of model checkpoints through the [prison scene](../AI-9/README.md), [Natural Caverns and the drop](../AI-15/README.md), [Sanctum entrance](../AI-16/README.md) and [the barred gate](../AI-17/README.md). The [first crossing to City Isle](../AI-19/README.md) came after a [navigation detour](../AI-18/README.md). [Name entry](../AI-20/README.md) now checks the value before continuing. Keep guided probes, model continuations and continuous results distinct. Port parity and incremental function coverage require separate evidence.

## Acceptance (sessions under `E:\ViblivionQA\ai_sessions`)

| # | Result | Evidence |
|---|---|---|
| T1 | passed | `T1_nopdb` `pdb_missing`; `T1_wrongpdb` `pdb_mismatch` (build 134's PDB). Refused before launch. |
| T2 | passed | `T2_a`: 30 frames, x/y/yaw unchanged, z +0.034 settle, frames written. |
| T3 | passed | `T3_a`: yaw −60.046°, `mouse_dx` −524, no-op 0.0°. |
| T4 | passed (no shift) | `T4_h{0,0.5,2,10}_r{1,2,3}`: all 12 traces identical in every turn (x, y, z, yaw, frames). |
| T5 | passed | `T5_b`: +91.6 units; key up inside the turn; 2.77 units deceleration on no-op 1, 0.00 on no-op 2. |
| T6 | passed | `T6_a`: 20 turns, every `IN` line maps to one compiled input at its offset; 0 duplicates; 0 `forced_release`. |
| T7 | passed | `T7_a`: 300.6 s hold, window `Responding` throughout; result identical to T3. |
| T8 | passed | `T8_a`: stop 62 frames into a 180-frame W hold; `released=1`; clean quit 0.4 s. |
| T9 | passed | `T9_a`: game exited 0.46 s after the session was killed (`owner_died`). |
| T10 | passed | `T10_a`: three invalid replies rejected before any act file; `driver_invalid`. |
| T11 | passed | `T11_none_b` exits; `T11_s1..s5` all fail. |
| T12 | passed | `T12_{none,1..5}`: zero exits. |
| T13 | passed | `T13_s1..s5`: 0/5 (stale real model). |
| T14 | 13/20 (target 14/20, uncalibrated) | `T14_s{1..5}_r{1..4}`: per seed 4, 3, 2, 1, 3 passes. Every seed passes at least once; T11 misses all five. Seven failures are `max_turns`; no run activated anything but the door. $19.90, 994 model turns. |

Frames from `T14_s1_r1` (12 turns, $0.20): [door under the crosshair](t14_s1_r1_door.png), [outside](t14_s1_r1_outside.png), [timeline](timeline_t14_s1_r1.png).

Scripted runs are unchanged by the shim: `s_walk` V#8290 (old shim) vs V#8291 (new) identical in shots, `IN` lines and the per-frame state log; `s_third_person_reticle` V#8293 (new) state-identical to V#8294 (old), with V#8292 (old) diverging from both at the same line (run noise, H-31).

## Findings from session 1

- **Loading menu treated as a menu** (fixed in the shim and judge, D2/D3): the first `T11_none` judged a correct exit unverified.
- **CLI replaced mid-run**: `claude.exe` was rewritten by an update during `T13_s3_cliupdate` (WinError 216); launch failures counted as invalid replies. Fixed: transport failures are retried (3×, 10 s) and end the session `driver_error`, never `driver_invalid`.
- **`driver_cwd` not created** before the first call (`T13_s1_cwdbug`, WinError 267). Fixed.
- **Mojibake in model text**: the CLI's JSON output carried `°` as `Â°` in `why`/`note` (`T13_s3_cliupdate` turn 0). Cosmetic; the note goes back to the model as written.
- **Host contention**: other sessions' physics and Motion Lab jobs started during the T14 screen; 14 runs were refused `host_busy` (kept in `_refused_host_busy\`) and rerun once the host was idle. `T14_s1_r2` and `T14_s4_r4` overlapped other jobs.
- H-189 (`hp`/`mp` never reported) and AI-1 (dark first frame after load) found here.

## Session 2

Proposal (not approved): [spec section 14](../../AI_PLAY_POC_SPEC.md#14-session-2-proposal-how-the-model-knows-where-to-go) gives the model the compass quest markers, a nearby-object list and `go_to` / `attack` skills, with a door rerun gate before any Go Fish (`SQ09`) step.

The 20-run screen is done here. Open items: failures are blind search (the observation only shows objects within reach under the crosshair) — a screenshot or nearby-object read needs owner sign-off; stale-session detection and sandbox cleanup after a hard kill (D15); menu actions; WebUI page; API driver.

## Session 2, part 1: senses v2, `go_to` and Gate R1 (14 December 2026)

Spec: [section 15](../../AI_PLAY_POC_SPEC.md). Run with `--senses 2` and `VIBQA_SHIM_DLL=E:\ViblivionQA\shims\play_s2\vib_sdl2_shim.dll`. Same build 135 and the same five seeded starts as T14 (checked: identical pre-roll end positions; seed 4 uses attempt 1, `1004`, in both).

| Check | Result | Evidence |
|---|---|---|
| Scripted proof, interior `nearby` | passed | `S2_proof_none`: 44 refs read from cell `000313B2`; names match the HUD ("Door to Weye", "Clay Plate", "Cheese Wedge"); `hp` 60, `mp` 150 now present. |
| Scripted proof, exterior `nearby` | passed | `R1_s3_r1` after the exit: loaded-grid walk lists `00185FE1` `NPC_` "Aelwin Merowald" (`life` 0, not hostile), "Door to Weye", "Wooden Gate". The HUD names the same ref ([frame](r1_s3_r1_outside.png)). |
| Control 2: no-model bot (`goto_door`) | 5/5 seeds | `S2_bot_s1..s5`: 2 decisions each; `go_to` arrived in 10 / 2 / 10 / 5 / 8 steps; first person, door under the crosshair ([frame](s2_bot_s4_door_first_person.png)). |
| **Gate R1** (`claude-opus-5-5`, 5 seeds × 4) | **passed: 20/20**, median 2 model turns, 0 exploration turns | `R1_s{1..5}_r{1..4}`: every run is `go_to` the door → `arrived` → `activate` → exit. No other activations. $0.54 for 40 model turns; 23–40 s wall per run. |
| Control 1: session 1 observation, same seeds | 13/20 (recorded) | T14 above: median 60 model turns, $19.90. |

**What this shows, plainly.** On this goal, the model does no better than the no-model bot, as section 14.6 says to report. Once the door is named in `nearby` and `go_to` walks to it, leaving the house needs no judgement beyond picking the only door. R1 proves the senses and the skill are correct (names, bearings, walking, aiming, first person), not that the model can play. Gates R2–R4 (dialogue, water, combat, counting) are where the model has to add something.

**Not verified yet.** The compass markers are read but not shown to the model (no targets at the Weye start). `hp` follows the engine formula, but no in-game number has been compared. `in_view` assumes the sandbox's 4:3 resolution.

## Session 2, part 2: senses v3 and Go Fish (14 December 2026)

Spec: [section 16](../../AI_PLAY_POC_SPEC.md). Run with `--senses 3 --goal go_fish` and `VIBQA_SHIM_DLL=E:\ViblivionQA\shims\play_s3\vib_sdl2_shim.dll`, from the seed save `weye_fish.ess` ([s_play_seed_go_fish](../../../scenarios/scripts/s_play_seed_go_fish.txt), run `vib_run_8481`).

Hand-driven exploration (`X3_explore1..13`, external driver) proved each step on build 135: Aelwin found and talked to (lines clicked through into `heard`); "How can I help?", "About those scales..." set stage 10; map key, "Current quests tab", "Go Fish" made it the active quest; `go_to marker` routed from Weye to the lake; `attack` killed a Rumare Slaughterfish Spawn in 8 swings; `go_to` the corpse, `activate`, "Take All" gave the first scale (stage 15). `X3_explore13` reached 12 scales (stage 90) and died on the way back.

**Results** (details in [spec 16.3–16.4](../../AI_PLAY_POC_SPEC.md)):

| Goal | Driver | Passed | Notes |
|---|---|---|---|
| Go Fish | bot, final walker (X3_v3full1/2, X4_bot1) | 3/3 | 105–106 turns, about 160 s |
| Go Fish | Sonnet 5.5, final walker (S5_full_r1, S6_full_r1..r4) | 4/5 | 123–201 turns, $1.46–$2.42 per pass. S6_full_r3 failed: it had no live fish to find once the only marker was spent ([AI-7](../AI-7/README.md)) |
| Go Fish | Sonnet 5.5, wider sight + `dead` on the target (S8_full_r1..r5, S9_full_r1) | **6/6** | 115–156 turns, $1.34–$1.90; one trapped run recovered in 256 turns (AI-7, PR #15) |
| Go Fish, return trip from node `X3_bot9_t02555` | bot (X3_node2), Sonnet (S4_ret_r1) | 2/2 | 9 and 12 turns |
| A Venerable Vintage (SQ08) | bot (V1_bot1) | 1/1 | 7 turns, 26 s; inside the inn on the interior pathgrid |
| A Venerable Vintage (SQ08) | Sonnet 5.5 (V1_sonnet_r1..r3, V2_sonnet_r1..r3) | **6/6** | 8–10 turns, about $0.10 each. V2 has the routed outdoor `go_to {ref}`: no `stuck` walks |

![Nerussa pays for the wine, V1_bot1](v1_bot1_nerussa.png)

### Findings and fixes, session 2 part 2

- **Long start leg through a wall** (`X3_explore10/11`): the route linked the player straight to a pathgrid node 620 units away, across Aelwin's yard wall, and `go_to marker` ended `stuck`. Fixed: start legs past 200 units (but the nearest) cost double, and a waypoint the walk gets stuck short of is dropped from the next plan.
- **Game paused at the marker** (`X3_explore12`): `go_to marker` already at the marker took no frames, so the quest script (every few seconds of game time) never ran and the marker never moved on. Fixed: `already_here` lets 3 s pass.
- **Corpse off its reference position**: a dead fish floats; its reference `z` can be above the eye while the body is below. Fixed: creatures aimed low, a vertical sweep if the aim points miss, and the target confirmed over 6 still frames (one activate in `X3_explore13` hit a corpse that had drifted off the crosshair).
- **Drowning while waiting** (`X3_explore13`, about 200 health): `already_here` idled under water. Fixed: it surfaces first; the prompt says never to wait under water.
- **Fixture health** (`X3_explore12`, `X3_explore13`): 460 health ran out at 9 scales, 1059 with 12 on the way back. The seed now has 3000 (spec F1).
- **Test isolation**: `test_goto_door_bot_exits_with_skill_turns` failed in the full suite only, because pytest imported `test_play_session` under two module names and the test patched the wrong one. Fixed in the test.

## Status and next steps

[AI play tests Viblivion against Retail](../../AI_PLAY_DESIGN.md#what-ai-play-tests). The quest passes above show which interactions the bots and models reached. The [current plan](../../AI_PLAY_POC_SPEC.md#current-priority-from-the-owner) starts at New Game and uses ordinary play to find missing interactions, identify which functions they exercise and add repeatable scenarios to full sweeps.

The deferred [wine comparison](../../AI_PLAY_POC_SPEC.md#proposed-first-qa-check) starts from the prepared wine save. Replay the hand-in on Viblivion, then perform the same exchange on Retail. Compare the dialogue, six bottles removed and 1,000 gold received. This leaves bottle acquisition outside the test. Replay and Retail parity remain unverified.

