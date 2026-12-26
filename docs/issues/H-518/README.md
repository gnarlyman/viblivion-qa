# H-518: The game hung while loading a save

**Unknown whether game or harness** · open, seen once · 2026-12-26, `rt_life_19`, build 359

The session gave up because no first state came within 180 seconds (`obs_timeout`).

- `shim.log` ends at frame 102, while the save was loading. Other runs go on to frame 142 there.
- `freeze.dmp` shows the loader threads (IOManager, BackgroundClone) waiting, and no game code on the main thread's stack.
- The same save had loaded before, and has loaded since on build 377. `rt_life_16` took 124 seconds to start.

**Next:** when it happens again, compare the dumps. All AI sessions now run on build 377, so a second case there would show that the cause is not in one build.
