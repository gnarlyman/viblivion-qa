# G-105: Loading Screen Stays Up After a Teleport at 240 FPS (Intermittent)

| Field | Value |
|---|---|
| **ID** | `G-105` |
| **Domain** | Game Issue / UI / Loading screen |
| **Category / Title** | Loading Screen Stays Up After a Teleport at 240 FPS (Intermittent) |
| **Status** | **Merged** [#125](https://github.com/new-coke/viblivion/pull/125) (`e4a1ef2`). Close a second loading screen opened while the previous teleport is still fading. Stuck in 6/6 controls and 0/16 on build 226. |
| **Found by** | [`H-187`](../H-187/README.md) repro scripts |
| **Backlog** | [`docs/ISSUE_TRACKER.md`](../../ISSUE_TRACKER.md) |

## Summary

After `player.PositionWorld` (a teleport with a loading screen), the loading screen sometimes never closes. Its bar is full and the world is loaded and drawn behind it (the sky and the player's hands show at the edges), but menu `1007` (`LoadingMenu`) stays open, so the game stays in menu mode. The repro runner waits 60 s, then stops and saves `Repro_stopped.png`. The one inspected showed the loading-screen art with its tip text and a full bar. Around the frame were the outdoor sky and the first-person hands. That run folder was reused by a later batch, so the picture was not kept; the next one should be copied here.

## Where It Was Seen

- 4 of about 130 repro-script runs, each with 8 to 12 games at once. Every one was a `@fps 240` run, on the script's first `PositionWorld` load:
  - `after_5_g93b_240`, `after_7_g86_240`, `after_8_g87_240` (an earlier batch, which reported "a menu is open")
  - `base_8_g87` (`2026-12-11 01:48`, "menu 1007 is open"; the picture described above)
- It happens with and without PR `#92`, so `#92` does not cause it.
- It has not been seen at 60 FPS. It has not been tried with a single game in the foreground.

## Leading Hypothesis (Unconfirmed)

The loading screen is closed in one place only: `Main::Swap` (`Main.cpp`, about line 3358). It counts frames while the fade-to-black is fully visible:
- Frame 1 calls `tes->ShowLoadingMenu(false)`.
- Frame 10 removes the fader.

If anything opens the loading screen again after frame 1 has passed, nothing closes it. Candidates:
- `TES.cpp` `ShowLoadingMenu(true)` callers while background cells or models finish (lines 1216, 2926, 3553).
- `g_bShowLoadingAfterWait` (`Main.cpp:2656`).

At 240 FPS the ten frames go by in 42 ms instead of 167 ms. A late background load is then more likely to land after that window. The picture fits this: the fader is gone, so the world shows, but the menu remains.

## Standalone Repro

Not yet reliable on demand. The closest:
1. Set `iMaxFPS=240`.
2. Load the `weye` save.
3. Run `player.PositionWorld 3650 64600 -25 4.9742 Tamriel` from the console, many times.

The repro scripts that hit it are [`docs/repro/pr92/8_g87.txt`](../../repro/pr92/8_g87.txt) and [`5_g93b.txt`](../../repro/pr92/5_g93b.txt).

## Next Steps

- Log `ShowLoadingMenu(true/false)` calls together with `g_iFadeFrame` in a scratch build, and loop `PositionWorld` at 240 FPS to catch one.
- If it is confirmed, the fix probably closes the loading screen whenever the fader is fully visible and a loading menu is open, not only on frame 1.

## Cause and fix (2026-12-16)

- **The cause, an original-game bug:**
  - After each load, `Main::Swap` (`Main.cpp:3356-3388`) holds the screen black for 10 frames. Frame 1 closes the loading menu (1007), and frame 10 removes the fader.
  - A teleport that starts in frames 2–10 opens a new loading menu (`TES::ShowLoadingMenu(true)`, `TES.cpp:2251`). Its `FaderManager::CreateFader` returns early (`FaderManager.cpp:131-134`), because the fader is already fully black.
  - So frame 1 never comes round again. Frame 10 then removes the fader from in front of a loading menu that nothing closes.
- **Retail has the same logic:** `0x0040D522`–`0x0040D5E7`, `RemoveFader` `0x572EC0` and `CreateFader` `0x5732D0` match the port. viblivion does not scale the 10-frame window.
- **Diagnostic proof:** scratch build 225 (`03af9ca`, not pushed), run V#10961.
  - Frame 1 of the previous load's black screen is at frame 425.
  - `PositionWorld` runs at fade frame 5 and opens menu 1007. `CreateFader` returns early, and the fader is removed with the menu still open.
- **On-demand repro:** start an `@repro` script during the load's black frames with `--ini "General:sHarnessConsole=0:repro <script>"` (delay 0, not 0.5).
  - Build 164 stuck in 6/6 runs (V#10960, V#10968, V#10969 at 60 FPS, V#10970, V#10980, V#10981). Build 225 stuck in 2/2.
  - It is not specific to 240 FPS.
  - Scripts: [`g105_fast.txt`](g105_fast.txt) (20 teleports, 240 FPS), [`g105_fast60.txt`](g105_fast60.txt), [`g105_window.txt`](g105_window.txt) (frame sweep).
  - With the normal 0.5 s start, `@repro` cannot reach the window after a teleport: 0/7 runs. Only the save load at the start of a run leaves the window open.
- **The fix:** fork branch `fix/g105-loading-reopen` `8bb16a0` (build 226). Under `#ifdef VIBLIVION`, if the loading menu is open after frame 1 has passed, the frame count restarts, so that load gets its own close and its own black frames. 8 lines.
  - **Stall gone:** 0/16 stuck (V#10963–10965, V#10971–10975, V#10979, V#10982–10984), plus V#10985, V#10988 and V#10990.
  - **Loading unchanged:** at 60 FPS, 20-teleport timings match within one frame (base V#10986 vs fix V#10987).
- Stuck screen: ![V#10960](g105_v10960_stuck.png)
- **Unverified:**
  - A by-hand `Oblivion64.exe` repro (V#10989, V#10991 did not trigger it).
  - Why the original batch hit it with the 0.5 s start (likely host-load pauses).