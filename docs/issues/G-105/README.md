# G-105: Loading Screen Stays Up After a Teleport at 240 FPS (Intermittent)

| Field | Value |
|---|---|
| **ID** | `G-105` |
| **Domain** | Game Issue (candidate) / UI / Menu (Loading Screen) |
| **Category / Title** | Loading Screen Stays Up After a Teleport at 240 FPS (Intermittent) |
| **Status** | **OPEN — intermittent; root cause not confirmed** |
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
