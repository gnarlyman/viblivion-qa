# H-518: The game hung while loading a save

**Unknown whether game or harness** · open, seen once · 2026-12-26, `rt_life_19`, build 359

The session gave up because no first state came within 180 seconds (`obs_timeout`).

- `shim.log` ends at frame 102, while the save was loading. Other runs go on to frame 142 there.
- `freeze.dmp` shows the loader threads (IOManager, BackgroundClone) waiting, and no game code on the main thread's stack.
- The same save had loaded before, and has loaded since on build 377. `rt_life_16` took 124 seconds to start.

**Next:** when it happens again, compare the dumps. All AI sessions now run on build 377, so a second case there would show that the cause is not in one build.

## Second case, on build 393 (2026-12-27, `batch1_neutral_045`)

Same picture: no first state in 180 seconds, `shim.log` ends at frame 102, `Harness.log` ends with `load 'weye': started`. The `in world` line never came. The harness stopped the game, and the next try (`batch1_neutral_046`) loaded **the same save** without trouble. So neither the save nor one build is the cause.

**What `freeze.dmp` shows** (`cdbX64`, with the PDB of build 393):

| Thread | Where it is |
| --- | --- |
| Main | `Main::OnIdle` (`Main.cpp:3291`), `FpsUnlock::LimitFrame` (`FpsUnlock.cpp:341`), `Sleep` |
| IOManager worker | `BSTaskThreadProc`, `BSTaskManagerThread::ThreadUpdate+0x3f`, waiting for work |
| Background clone worker | `BSTaskThreadProc`, `BackgroundCloneThread::ThreadUpdate+0x30`, waiting for work |
| All 43 threads | suspend count 0 |

- The main thread is not stuck on a lock. It was caught in the short sleep of the frame limiter, so the game loop was most likely still turning. One dump cannot prove that.
- Both loaders are idle. Nobody was working on the load any more.
- `HarnessTick` was in `WAIT_WORLD`: it waits until `GetLoading()` is false, no menu is up and the player has a cell. Which of the three did not come true is not in the dump, because it holds stacks only.
- No thread was left suspended by the shim's worker drain.
- In the first case (`rt_life_19`) the main thread also sleeps, called from three game functions deep in the same shape. Its symbols did not load, so the functions there are not confirmed.

**Not G-197 as it was fixed:** build 393 contains [fork #67](https://github.com/gnarlyman/viblivion/pull/67) (`3c71d8f0`). A lost wake-up of another kind is still possible.

**Game or harness is still open.** The loaders wait through the shim's wrapper (`SDL2+0x6f70`), so the shim cannot be ruled out.

**How often:** two of the AI sessions on disk ended this way with a dump, on builds 359 and 393. `NG_title_07` also got no first state, but has no dump.

**Next (not done):**

1. Write the game's data segments into `freeze.dmp` as well (`MiniDumpWithDataSegs`, 0x1, in `runners/freeze_dump.py`). Then `pSaveLoadGame`, the menu mode and the player's cell can be read the next time.
2. Take two dumps some seconds apart, or read the frame counter, to prove that the loop turns.
3. Give up on a start sooner than 180 seconds when `load started` is not followed by `in world`.

## Cause found: harness, not game (2026-12-27)

`batch1_good_046` and `_047` hung in a row on build 397, and `_048` then started normally: same save, build and shim DLL. Two dumps of `_046`, 27 seconds apart, show `FpsUnlock::LimitFrame::s_iNext` 13 frames further on. **The game was not frozen. It ran at one frame in two seconds.**

- Until the world is entered, the shim's clock for the main thread stands still within a frame. Only after 64 looks at it does it creep on, by 0.1 ms per look.
- At the switch to rt mode (frame 13) the frame limiter's schedule can end up one frame ahead. It then waits in every frame, sleeping up to 15 ms per look. The limiter corrects a schedule that is behind, but never one that is ahead.
- The harness begins the load about 90 frames later. At two seconds each that is 180 seconds, when the session gives up. That is why every log ended at frame 102: the bad starts reach the load at 102, the good ones at 103.

So the earlier reading "the load was waiting for something nobody was doing" was wrong. The load had only just begun.

**Fixed in [PR #96](https://github.com/gnarlyman/viblivion-qa/pull/96):** in AI play, a sleep of the main thread moves that clock. Comparison runs keep theirs. The slip was forced with test builds of the shim, from the same save: the old one was still booting when the session with the fixed one had finished, after 65 seconds.
