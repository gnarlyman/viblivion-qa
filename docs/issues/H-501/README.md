# H-501: the harness disables #115's frame interpolation on every run

- **Domain:** Harness / QA Runner & Scripts (parity settings). This ID is chosen high to avoid the other session's H-281+ range.
- **Status:** OPEN, found 2026-12-16 while checking G-141.
- **Finding:**
  - `src/vibqa/sandbox.py` `VIBLIVION_PARITY_SETTINGS` writes `[HAVOK] bPhysicsInterpolation=0` into every viblivion sandbox.
  - On #115/#16 builds that makes `bhkWorld::bFixedStepInterp` false, so `SimInterp` presents every tick unblended. Camera, actors and first-person arms step at 60 Hz above 60 FPS, which players with the default setting never see.
- **Impact:**
  - [G-141](../G-141/README.md) (first-person arms at 60 Hz) was this artifact.
  - Any high-FPS cadence or motion finding on #115 builds made with harness defaults is suspect until re-run with `--ini HAVOK:bPhysicsInterpolation=1`.
  - [G-127](../G-127/README.md) was re-checked and stands: its fire steps with interpolation on as well.
  - `s_*` parity sweeps at 60 FPS are unaffected: every frame runs a tick there.
- **Options:**
  - Keep the parity default (it makes 60 FPS state comparisons with Retail exact), but default to interpolation on for `@repro` and high-FPS cadence runs.
  - Or add a `--game-defaults` switch, and record the effective value in the run summary.