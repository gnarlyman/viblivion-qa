# H-69: QA Shim — Virtual Clock Covers Only the Main Thread for `GetTickCount`/QPC and Does Not Track Retail's Load Length

| Field | Value |
|---|---|
| **ID** | `H-69` |
| **Domain** | Harness / QA |
| **Category / Title** | QA Shim — Virtual Clock Covers Only the Main Thread for `GetTickCount`/QPC and Does Not Track Retail's Load Length |
| **Status** | **OPEN — from code (workers a4, w12); runtime effect unproven** |
| **Backlog** | [`docs/ISSUE_TRACKER.md`](../../ISSUE_TRACKER.md) |

## Summary & Triage Log

Retail stand-in (`tools/retail_standins/binkw32.cpp:40-49`): one virtual clock for every thread (`100 s + frame*16667 µs`), advancing 20 µs on each repeat read within a frame, across `GetTickCount`, QPC, `timeGetTime` and FILETIME. viblivion shim (`tools/vib_shim/vib_sdl2_shim.cpp`): FILETIME is a pure function of the frame plus the world-anchor offset (`:664-676`, no intra-frame drift); `HkGetTickCount`/`HkQPC` are virtual only on the main thread (`:632`, `:623`), so worker threads see real time; and the clock is pinned to Retail only at world entry, so after a load that is shorter on viblivion (e.g. `s_swamp_telepe`: Retail 113 frames, viblivion 28) its `time()` lags by the difference (worker w12: second 121 vs 120 at load end). The game seeds `rand()` from `time(0)` (`GlobalFunc.cpp:166`, SpeedTree `TreeEngine.cpp:131`), so this can change tree shapes and random spawns after loads (w12 T1/T2 in `s_swamp_telepe`: repeatable foliage and created-ref differences, sheets `workers\w12\tp_tree.png`, `tp_blob.png`; caveat: Weye has the same lag and matches). It cannot make RNG outcomes equal on its own (G-43). **Possible fixes:** virtual time on all threads; carry Retail's load length in each `load_mark` and advance the shim clock by it. **Run to prove:** `s_swamp_telepe` b53 ×2 with `VIBQA_FILETIME_WORLD_FRAME` = 742+85 (needs a runner change). **`s_swamp_telepe` (build 53, 2026-12-08):** the shim paused only 28 frames for a 113-frame Retail load, so the shim's clock ends about 85 frames (1.4 s) behind Retail. SpeedTree seeds from `time(0)`. Retail's own grass changes with input timing (`R#3572` vs `R#3602` at f2817). The remaining tree and grass gap is likely from this (inferred).
