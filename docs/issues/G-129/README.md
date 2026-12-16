# G-129 — Chase camera still lags at 240 FPS after a console `SetAngle` whip on `main`; #115 fixes it

**Status:** Resolved pending the merge of [new-coke/viblivion#115](https://github.com/new-coke/viblivion/pull/115) (`f896df4`). It reopens if #115 is not merged.

**Domain:** Game Issue (`viblivion` high-FPS parity) / camera.

**Found:** 2026-12-15, while re-checking [G-95](../G-95/README.md) on #115 (the #100 chase-camera fix that #115 removes).

## What happens
- **Setup:** third person; the player is turned about 90° by `player.SetAngle Z`. Scenario [`s_phys_chase_cam_lerp`](../../../scenarios/scripts/s_phys_chase_cam_lerp.txt).
- **On `main` at 240 FPS** (build 164, `04cedf5`, which includes #100): the chase camera trails its 60 FPS position by about 25 px in the first shot after the whip. Over the whip shots, 240 vs 60 FPS differ by a mean of 7.4–28.9 (V#9753, V#9759 vs V#9754, V#9760). Repeat runs are pixel-identical.
- **Conclusion:** #100's fix covers mouse look, but apparently not a turn made by `SetAngle`.
- **On #115** (build 163): 240 vs 60 FPS differ by a mean of at most 1.09 (V#9765, V#9771 vs V#9766, V#9772), and the brazier sits in the same place.

## Not checked
- Whether a fast mouse whip on `main` shows the same lag; only the console turn was run.
- No standalone in-game repro written yet.
- The numbers come from the worker's report and the G-95 README. I did not open the screenshots for this row.
