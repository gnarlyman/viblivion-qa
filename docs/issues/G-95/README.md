# G-95: High-FPS Camera/Mount (`PlayerCharacter` / `MobileObject`, Audit B-2) — Linear Euler Arm, Chase Cam & Horse Pitch Lerps

- **Status:** **MERGED on `main` via [`new-coke/viblivion#100`](https://github.com/new-coke/viblivion/pull/100) (`f10f8d6`); re-checked on #115 `f896df4` on 2026-12-15: still fixed (see below)**
- **Domain:** Game Issue (`viblivion`)
- **Backlog:** [`docs/ISSUE_TRACKER.md`](../../ISSUE_TRACKER.md)

## Metadata

| Field | Value |
|---|---|
| **ID** | `G-95` (Static Audit `B-2`) |
| **Domain / Category** | Game Issue (`viblivion`) — Tier B Camera / Arm / Mount Smoothing |
| **Status** | **MERGED on `main` via [`new-coke/viblivion#100`](https://github.com/new-coke/viblivion/pull/100) (`f10f8d6`); re-checked on #115 `f896df4` on 2026-12-15: still fixed (see below)** |
| **Evidence Level** | **Direct 240 Hz Before -> After Chase-Camera Quantitative & Visual Proof** (`g95_pr88_*` on shadow-clean `tmp_main_pr88` vs `tmp_main_pr88_pr5` + `s_phys_chase_cam_lerp` on PR #100 `#110` — at `23.613s` during a 90° whip, `240 Hz Before` lags **`+17.1 px` brazier / `+21 px` full scene** right of `60 Hz` (`cx=263.00 px -> 280.13 px`), while `240 Hz After` snaps cleanly back to **`-0.3 px` (`262.70 px`) / `-1 px` scene**) |
| **Source Location** | `src/Oblivion/AI/PlayerCharacter.cpp:8388-8398, 8720-8750, 10861-10868`, `src/Oblivion/AI/MobileObject.cpp:923-933` |
| **Guarding Scenarios** | `s_phys_chase_cam_lerp`, `s_phys_mounted_horse_gallop_turn_jump_slope`, `s_phys_ballistic_arrow_drop_push_cam`, `s_look_around` |

## What the Player Sees

Linear Euler smoothing `x += (target - x) * (k * dt)` (`10 * dt` 1st-person attack/block arm follow, `4 * dt` 3rd-person chase camera XY lag, `0.25 * dt` dead camera eye-height drop, and `1.0 * dt` mounted horse slope pitch) drifts slightly between discrete 60 Hz Euler steps `(1 - k/60)^(60t)` and continuous high-FPS steps `(1 - k*dt)^(t/dt)`.

## Root Cause & Fix

Converted 1st-person attack/block arm follow (`10 * dt`), 3rd-person chase camera XY lag (`4 * dt`), dead camera eye-height drop (`0.25 * dt`), and horse slope pitch (`1.0 * dt`) from linear Euler steps `x += (target - x) * (k * dt)` to exact exponential decay `1.0f - powf(1.0f - g60, dt / fRefStep)` when `0 < g60 < 1` and `fRefStep - dt > 1e-3f`, matching 60 Hz smoothing trajectories identically across all framerates.

## Standalone `Oblivion64.exe` Reproduction Steps

Verified on unshimmed `Oblivion64.exe` (`[Display] iPresentInterval=0`, `iMaxFPS=240` vs. `60`) from both Level-1 New Game and `weye` saves:

- **(a) Setup sunlit 3rd-person view beside Talos Bridge braziers & whip `~90°`:** Toggle **3rd-person view (`R` if in 1st-person)**. Open `` ` ``, paste the setup block, wait `~1.5 s` (`close ` `` ` `` ` if your save started outdoors`), tap **`W` once** to align the camera behind your shoulders framing both stone braziers and gatehouse, then whip the mouse quickly `~90°`:
- **(b) Console commands (`Ctrl+V`) & action:**
  ```text
  stopquest Tutorials
  stopquest MQ01
  SetGS fVanityModeWheelMin 215
  player.PositionWorld 6140 63424 1024 4.7124 Tamriel
  fw 00038EEE 1
  set gamehour to 12
  ```
  Wait `~1.5 s` (`close ` `` ` `` ` if outdoors`), tap `W` once to snap the chase camera behind you, then whip the mouse briskly `~90°` toward a bridge brazier/pillar (`or optionally paste player.SetAngle Z 0` then close `` ` `` and tap `W`; also applies to 1st-person weapon-arm swings and horse slope pitch).
- **(c) Observed results:**
  - **Before (`240 FPS`):** Linear Euler `4 * dt` chase-cam smoothing lags behind `60 Hz` discrete curves (`+17.1 px` brazier / `+21 px` scene shift at `23.613 s`).
  - **After (`240 FPS`, matching `60 FPS`):** Exact exponential decay `1 - powf(1 - g60, dt / (1/60))` aligns within `-0.3 px` brazier / `-1 px` scene of `60 Hz`.

## Verification & Visual Evidence (`main #103` -> `PR #100 #110`, plus `b96 -> b102` Matrix)

- **Honest magnitude assessment:** With `Oblivion.esm`'s `fChase3rdPersonXYMult = 4.0`, linear Euler `4 * dt` vs exponential `1 - powf(1 - 4/60, dt / (1/60))` differs by `~0.94%` (`~0.85°` yaw / `17–21 px` screen shift during a sharp 90° whip) — a subtle follow-timing refinement rather than a game-breaking bug.
- **Measured runtime proof (`g95_pr88_*` at `HarnessShot_23.613.png`):** During a sudden 90° Talos Bridge camera whip, the brazier flame sits at **`cx = 263.00 px`** at `60 Hz`, lags rightwards to **`280.13 px` (`+17.1 px` brazier / `+21 px` full-scene lag)** on `240 Hz Before`, and snaps cleanly back to **`262.70 px` (`-0.3 px` / `-1 px` full-scene)** on `240 Hz After`, shown clearly in the triptych and blink GIF with a **`1.8x` brazier zoom inset (`Brazier X=263`)** and `X=263` reference line. *(Shadow note: these `g95_pr88_*` capture builds temporarily include open PR `#88` (`-2 ULP` `SIMPLESHADOW` depth bias) so ground shadows render cleanly without unrelated shadow Z-fighting; PR `#100` itself contains no shader edits.)*
- `s_phys_mounted_horse_gallop_turn_jump_slope` (`V#7591`/`V#7592` on PR #100 `#110`), `s_phys_chase_cam_lerp` (`V#7564`/`V#7566`), and `s_look_around` (`V#7569`/`V#7570`) pass with zero regressions.
- See [high_fps_physics_report.md](../../reports/high_fps_physics_report.md) and [physics_fps_audit.md](../../reports/physics_fps_audit.md).

![Bug G-95 Chase Camera Follow Triptych](triptych_chase_camera_lag_240hz.png)
![Bug G-95 Chase Camera Follow Blink GIF](blink_chase_camera_lag_240hz.gif)

## 2026-12-15: re-checked on #115 (`f896df4`): still fixed

#115 removes #100's workaround for this bug. Builds: `163` (`04cedf5` + #115) vs `164` (`main` `04cedf5`).

- **Test:** `s_phys_chase_cam_lerp` (3rd-person 90° whip on Talos Bridge), `--shim` at 240 and 60, 2 runs each. Each build's 240 FPS shots are compared with its 60 FPS shots.
- **#115 (b163):** mean difference ≤1.09 (V#9765, V#9771 vs V#9766, V#9772); the brazier sits in the same place.
- **main (b164, with #100):** mean difference 7.4–28.9 (V#9753, V#9759 vs V#9754, V#9760). On main at 240 FPS the camera still trails the 60 FPS position by about 25 px in the first shot after the whip. Repeat runs are pixel-identical.
- **Verdict:** **still fixed on #115**, and better than main. The gap on main means #100's fix does not fully cover this console `SetAngle` whip; since tracked as [G-129](../G-129/README.md), resolved pending the merge of #115.
