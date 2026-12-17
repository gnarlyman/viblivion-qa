# H-280 (was G-135): the shim's frame clock is wrong on #113 render-thread builds: `@fps` repros stall, and state and screenshots are one frame off

**Classification:** Harness / QA Issue: `QA Shim` (`vib_sdl2_shim.cpp` virtual clock), triggered by builds that contain [new-coke/viblivion#113](https://github.com/new-coke/viblivion/pull/113) (render thread). **Not a game hang:** `Oblivion64.exe` passes the same script when it runs without the shim.

**Status:** **FIXED IN QA** on branch `qa/shim-main-thread-sampling` (`b79e94c`), 2026-12-16; see "Fix" below. No game PR is needed.

## Summary

[`docs/repro/pr115/6_ragdoll_corpse_fireball_blast.txt`](../../repro/pr115/6_ragdoll_corpse_fireball_blast.txt) (on `origin/main`, from `b2aee29`) stops making progress right after `player.SelectPlayerSpell 000A97E9` under `--shim`. It stops on every build that contains #113 (165, 175, 180) and never on builds without it (163, 164).

The process does not deadlock or crash. It keeps running at about **0.2 frames per real second**, about 5 s per frame, so the script's next `@wait 1.2s` (72 frames at 60 FPS) cannot finish before the 180 s / 600 s timeout. The game clock still reads a steady 16.67 ms per frame (`FPSFrames.csv`), and the player keeps falling slowly in `shim_state.jsonl`.

The same script **passes** on build 175 in three cases:

- without the shim (real clock), at both 60 and 240 FPS;
- with the shim, after the `@fps` line is removed;
- with the shim, in a minimal `@fps 60` + `SelectPlayerSpell` + cast script.

## Runs (all `s_repro_idle_long`, `--no-load-pause --no-retail-clock`)

| Run | Build | Mode | Script | Result |
|---|---|---|---|---|
| V#9954, V#9980 | 175 (fork #16 `10386f2`) | shim 240 | original (`@fps 240`) | stalled at frame 1180, timeout |
| V#9956, V#9981 | 175 | shim 60 | `@fps 60` copy | stalled at frame 309, timeout |
| V#9967, V#9986 | 180 (#16 + #17 `c4d8085`) | shim 240 | original | stalled at frame 1180, timeout |
| V#9968, V#9987 | 180 | shim 60 | `@fps 60` copy | stalled at frame 309, timeout |
| V#10020 | 175 | shim 60 | `@fps 60` copy | stalled at frame 309, timeout (stack dump below) |
| V#10018, V#10027 | 165 (#113 alone `45bbd7e`) | shim 60 | `@fps 60` copy | **stalled** at frame 308/309, timeout |
| V#10017, V#10025 | 164 (`main` `04cedf5`) | shim 60 | `@fps 60` copy | **PASS** 4/4 |
| V#10019, V#10026 | 163 (`main` + #115 `f896df4`) | shim 60 | `@fps 60` copy | **PASS** 4/4 |
| V#10021 | 175 | shim 60 | `@fps` line removed | **PASS** 4/4 |
| V#10023 | 165 | shim 60 | `@fps` line removed | **PASS** 4/4 |
| V#10022 | 175 | shim 60 | minimal: `@fps 60`, AddSpell, SelectPlayerSpell, cast | **PASS** 1/1 |
| V#10024 | 175 | tier-0, no shim | `@fps 60` copy | **PASS** 4/4 |
| V#10028 | 175 | tier-0, no shim | original (`@fps 240`) | **PASS** 4/4 |

Scripts used are in `E:\ViblivionQA\scratch\g135\` (`6_ragdoll_240.txt` = origin/main copy, `6_ragdoll_60.txt`, `6_ragdoll_nofps.txt`, `g135_min_select.txt`).

Earlier passing runs: the DB holds no harness run of `6_ragdoll_corpse_fireball_blast` before V#9954. The pr115 README states that the scripts are meant to run in unshimmed `Oblivion64.exe`, and that is the mode that passes here.

**Introduced by:** #113 (build 165), in combination with the shim. #115 alone (163) and `main` (164) pass. #17 makes no difference: 175 and 180 behave the same.

## Evidence

- **Wall clock vs game clock (V#9956 `manifest.json` throughput):** 87 fps until frame 175, then a steady 0.2 fps from frame 278. `RHI.log` measures real time and reports `frame 5255.92 ms` and `frame 5206.04 ms` at frames 280 and 286. `FPSFrames.csv`, which reads the virtual clock, shows 16.67 ms for every frame. No crash dump; `RT watchdog` never fires, because main is not waiting on the render thread.
- **Stack dump (V#10020, build 175, `cdb -pv`, [stacks_V10020_b175_stalled.txt](stacks_V10020_b175_stalled.txt)):** main thread `KERNELBASE!SleepEx <- Oblivion64!FpsUnlock::LimitFrame+0x142 <- Main::OnIdle+0xd4 <- WinMain`. The render thread (`RenderThreadMain+0x7b`) sits idle on its condition variable; the RHI and pipeline workers are idle too. `!runaway`: main has 1.5 s of user time in total, so it is asleep, not spinning.
- **Screenshots:** the unshimmed build-175 run produces both expected frames. [Tempest blast](b175_noshim_V10024_tempest_flung.png), [Fire Ball kill-launch](b175_noshim_V10024_fireball_launch.png), and the shim passes [175 without @fps](b175_shim_nofps_V10021_tempest_flung.png) and [164](b164_shim_V10017_tempest_flung.png). The stalled runs never reach a screenshot.

## Likely mechanism

1. `@fps N` sets `[Display] iMaxFPS = N` (`Repro.cpp` `SetFps`), which turns on `FpsUnlock::LimitFrame()` at the top of `Main::OnIdle`. That code is the same on `main` and #113. It sleeps until `QueryPerformanceCounter` reaches `s_iNext`, then adds one period to `s_iNext`.
2. Under the shim, main-thread QPC is virtual and advances only when `g_frame` increments, inside the `vkQueuePresentKHR` hook. Within a frame it advances only through the spin-wait safety valve: 0.1 ms per call after the 64th call in the same frame (`HkQPC`, `vib_sdl2_shim.cpp` around line 1495).
3. Before #113, the present happens on main before the next `LimitFrame`, so virtual time has always moved one period and the limiter returns at once. With #113, `Swap` and the present run on the render thread. If main reaches `LimitFrame` with no present due (the render thread is idle, as in the dump), virtual time cannot move except through the valve. Main then works through roughly 150 `Sleep(remaining - 1.5 ms)` real sleeps to step virtual time forward 0.1 ms at a time, which comes to about 1 s or more of real time per stalled main iteration.
4. Something in the full scene (placed and killed actors, ragdolls, the disabled bandit; not `SelectPlayerSpell` itself, see V#10022) moves the main/present phase into this state, and the limiter's `s_iNext += period` schedule keeps it there for the rest of the run.

## Doubts / not verified

- The trigger in step 4 is inferred. I did not measure per-iteration present counts or the value of `s_iNext`; it is a function static with no PDB symbol. Why the minimal script does not stall is unexplained.
- The 5 s per frame figure was not derived exactly from the valve arithmetic. The 240 FPS runs stall at about 2.5 s per frame.
- The unshimmed passes (V#10024, V#10028) are single tier-0 runs at real-clock speed. Their timing is not deterministic.
- Possible harness fixes, not implemented: have the shim advance virtual time in its `Sleep`/`SleepEx` hooks on the main thread, or make the repro runner force `iMaxFPS = 0` under `--shim`, since the shim already paces frames. A game-side note for #113, also not a bug in real time: `LimitFrame` assumes one present per main iteration on the main thread.

## Second symptom: state and screenshots one frame off (found 2026-12-16 in the #16 sweep)
- On #113 builds the shim recorded menu opens one frame late (175: 619 of 661 opens at +1 against #115-only 147; `main` 151: 1 of 543), while closes matched and the game clock stayed within one frame. The comparator counts unpaused frames, so every console use added one frame of misalignment: state-track scores fell to 25–50 % (`s_console_world_cmds` V#10105 50 % vs V#8947 100 % on the same Retail golden R#5821) and sweeps reported false STATE/SYSTEM FAILURE verdicts.
- Harness screenshots were usually taken by the render thread's previous frame, so shots during motion or right after an input were one frame early (`s_spawn_guard_fp` f775 still in third person; `s_look_around` f1516 about 17° off).
- Same root as the stall: #113 presents gameplay frames from its render thread, and the shim ended its frame at every present. Menu, loading and autosave frames still present on the main thread.

## Fix (`b79e94c`)
- The runner also resolves `WinMain` from the PDB (`main_loop`, `main_loop_size`). When the main loop's `SDL_PumpEvents` (return address inside `WinMain`) closes a frame that had no main-thread present, the shim ends the frame there, before the next frame's input. The first such frame switches the shim into "rt mode"; render-thread presents then only show the image. Builds that present every frame on the main thread never switch.
- In rt mode the shim holds `HarnessTick` until the render thread has presented every frame handed to it, so a screenshot requested in frame N is taken by frame N's present. Trade-off: under the shim, the main thread's update no longer overlaps drawing of the previous frame after `HarnessTick`. Each wait times out after 1 s and the hold turns itself off after 5 timeouts (0 seen).
- Switches: `VIBQA_MAIN_THREAD_CLOCK=0` turns the change off; `VIBQA_RT_SHOT_SYNC=0` turns off only the shot hold. The run summary gains `shim_main_thread_clock`.

## Fix verification (isolated DLLs via `VIBQA_SHIM_DLL`, existing Retail goldens)
| Scenario (build 175) | Old shim: run, track %, visual % | New shim: run, track %, visual % | `main` 151 visual % |
|---|---|---|---|
| `s_console_world_cmds` | V#10232, 50, 95.3 | V#10260, 100, 95.0 | 94.6 |
| `s_door_exit` | V#10234, 84, 86.5 | V#10266, 98.9, 95.3 | 99.3 |
| `s_havok_alchemy_traps` | V#10233, 25, 98.5 | V#10261, 98.0, 98.9 | 99.1 |
| `s_look_around` | V#10235, 100, 71.0 | V#10267, 100, 97.7 | 98.2 |
| `s_spawn_guard_fp` | V#10236, 100, 90.1 | V#10269, 100, 98.1 | 96.7 |
| `s_world_weather_cmds` | V#10231, 25, 96.1 | V#10259, 98.5, 95.4 | 97.3 |

- Menu-open shift on 175 is gone (all opens at +0 against 151); closes stay aligned.
- `main` 151 with the new shim (V#10273–V#10280): the clock never switches; frames, modes and shot pixels match the old shim apart from scenes that already vary run to run.
- **Stall:** with the new shim, V#10281 (175, `@fps 60` ragdoll repro) finished `ok`, 4/4, both screenshots written. Old-shim control V#10282 stalled at frame 332 and timed out. The main thread now advances the clock once per frame before the frame limiter runs.
- Pictures: [`skew_spawn_guard_f775.png`](skew_spawn_guard_f775.png), [`skew_look_around_f1516.png`](skew_look_around_f1516.png).
- **Not verified:** #113 alone (143/165) with the new shim (`WinMain` resolves there, same code path); one run per build and shim pair. If a future build moves the main loop out of `WinMain`, the shim stays on the old clock, and the run summary then shows rt mode off on a #113 build.
- Remaining 175-vs-151 differences (`s_door_exit` f1323 torch light and f1853–1953 foliage, `s_world_weather_cmds` f2364 sky) show the same frame with different lighting, so they are rendering differences between builds, not frame offsets. Not investigated.

## Standalone Oblivion64.exe repro

None. In-game the script passes on build 175 (V#10024 and V#10028, no shim), so there is no game defect to reproduce.
