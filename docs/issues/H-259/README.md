# H-259 · Per-frame worker wait times out repeatedly

**Harness / QA Shim. Open on build 135.**

`L5_terra_02` started from `L5_terra_01_t00992` with the dedicated play proxy. The character followed Pinarus through the west gate of Anvil and fought the four mountain lions. Starting at frame 11122 the [worker drain](../../../tools/vib_shim/vib_sdl2_shim.cpp) in `shim.log` hit its 200 ms limit for at least 667 consecutive frames. The first timeout showed three live workers in single-handle waits and the busy trace identified worker 2. In `turns.jsonl` the 60-frame healing step at turn 390 took 12.528 wall seconds. Turn 395 took 12.551 seconds. The world continued to advance.

These are waits inside game execution. The model was not making a decision during either step. The log does not distinguish a stale wake indication from other reasons for the busy classification. Check the worker's wait generation, wake indication and handle state before changing the [drain policy](../H-170/README.md). Preserve the full wait for genuinely runnable workers. Keep this run separate from performance comparisons.

The burst ended on its own at frame 12058, after 937 consecutive timeouts. The timeouts alone accounted for at least 187.4 seconds. Turn 410 subsequently ran 120 frames in 0.278 seconds in the same process. A check of 38 recent play logs across training, guild work and Kvatch found this burst in `L5_terra_02` only. Frequency and cause remain unknown.
