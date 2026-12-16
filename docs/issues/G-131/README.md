# G-131 — `fCellAppTime` float32 precision: doors, activators and ambient animations slow down, then freeze, after long play (8× sooner at 240 FPS)

**Status:** Open. A fix is proposed in fork PR [gnarlyman/viblivion#17](https://github.com/gnarlyman/viblivion/pull/17) (`fix/cell-apptime-float32-precision` @ `3b8fd81`, opened 2026-12-16 05:20 UTC). It has not been verified in this harness.

**Domain:** Game Issue (original Oblivion bug, made worse at high FPS) / animation timing.

## The bug (from PR #17's description)
- **Where:** `TES::fCellAppTime` is a single-precision timer. `TES::UpdateCellAnimations` advances it every frame, and it is saved in `.ess` files. Door, container, activator and ambient particle animations in loaded cells run from it.
- **Speed drift:** once the timer's precision step reaches the frame time, animation speed drifts (about 1.875×). That happens after 72.8 h at 60 FPS, 18.2 h at 240 FPS and 4.5 h at 500 FPS.
- **Freeze:** once the step reaches twice the frame time, each frame's addition rounds away and the animations freeze completely. That happens after 145.6 h at 60 FPS and 36.4 h at 240 FPS.

## Fix proposed in #17
- Keep the rounding remainder in a `double` while accumulating.
- Rebase large values on load into `[64, 4160)`, staying save-compatible with Retail.
- Applied to both Viblivion and non-Viblivion builds.

## Connection to #115
- Checked 2026-12-16 with `git grep`: `origin/main` `04cedf5` and #115 `f896df4` both declare `float fCellAppTime;` at `src/TESShared/TES.cpp:1884` and add to it the same way at line 4228. So the bug is on `main`, and #115 neither causes nor changes it.
- The note in [`docs/reports/physics_fps_audit.md`](../../reports/physics_fps_audit.md) that PR #19 accumulates it in `double` under `TES4_FPS_UNLOCK` is stale for current `main`.

## Not checked
- No repro or harness run yet. A practical test would load a save with a large `fCellAppTime`, or set it directly, and watch a door's animation at 60 and 240 FPS.
- Retail parity of the load-time rebase.
