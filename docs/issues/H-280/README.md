# H-280 (was G-135): under the shim, `@fps` repro scripts stall on #113 builds (PR115-6 ragdoll repro)

**Classification:** Harness / QA Issue: `QA Shim` (`vib_sdl2_shim.cpp` virtual clock), triggered by builds that contain [new-coke/viblivion#113](https://github.com/new-coke/viblivion/pull/113) (render thread). **Not a game hang:** `Oblivion64.exe` passes the same script when it runs without the shim.

**Status:** open (harness). Not fixed. No game PR is needed.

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

## Standalone Oblivion64.exe repro

None. In-game the script passes on build 175 (V#10024 and V#10028, no shim), so there is no game defect to reproduce.
