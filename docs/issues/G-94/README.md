# G-94: High-FPS Gameplay (`PlayerCharacter`, Audit B-1) — 3rd-Person Turn-In-Place Animation Scale 4x Too Small

- **Status:** **MERGED on `main` via [`new-coke/viblivion#100`](https://github.com/new-coke/viblivion/pull/100) (`f10f8d6`); re-checked on #115 `f896df4` on 2026-12-15: still fixed (see below)**
- **Domain:** Game Issue (`viblivion`)
- **Backlog:** [`docs/ISSUE_TRACKER.md`](../../ISSUE_TRACKER.md)

## Metadata

| Field | Value |
|---|---|
| **ID** | `G-94` (Static Audit `B-1`) |
| **Domain / Category** | Game Issue (`viblivion`) — Tier B Gameplay / Turn-In-Place Animation |
| **Status** | **MERGED on `main` via [`new-coke/viblivion#100`](https://github.com/new-coke/viblivion/pull/100) (`f10f8d6`); re-checked on #115 `f896df4` on 2026-12-15: still fixed (see below)** |
| **Evidence Level** | **Direct 240 Hz Before -> After Runtime Quantitative & Visual Proof** (`g94_v7_*` continuous sheathed mouse turn at 60 Hz `dx=32` vs 240 Hz `dx=8` on `tmp_main_pr88` vs `tmp_main_pr88_pr5` -> matching 60 Hz turning stride pose across all 22 shots & **`6,340 px` leg-crop delta** (`max-channel > 12` in the `90x140` inset) at `32.967s` vs `240 Hz Before`; plus `s_look_around` & `s_phys_ballistic_arrow_drop_push_cam` 6-rate parity) |
| **Source Location** | `src/Oblivion/AI/PlayerCharacter.cpp:5167-5170` |
| **Guarding Scenarios** | `s_look_around`, `s_phys_ballistic_arrow_drop_push_cam` |

## What the Player Sees

In 3rd-person view, turning in place with the mouse or right thumbstick triggers sluggish or barely-visible footwork animations at high framerates (**4x smaller turn-scale input at 240 FPS** than at 60 FPS).

## Root Cause & Fix

`fPCTurnScale = fabs(turn) / (fMouseSensitivity * 24.0)` divided per-frame yaw delta `turn` by a 60 Hz per-frame constant (`24.0`) without scaling by `(1/60) / afDelta`, making 3rd-person turn-in-place footwork animations **4x too slow/small at 240 FPS**. Normalized `turn` by `fRefStep / afDelta` when `afDelta > 0.0f && fRefStep - afDelta > 1e-3f` before clamping `<= 1.5f`.

## Standalone `Oblivion64.exe` Reproduction Steps

Verified on unshimmed `Oblivion64.exe` (`[Display] iPresentInterval=0`, `iMaxFPS=240` vs. `60`) from both Level-1 New Game and `weye` saves *(uses real-time mouse sweep or gamepad stick; OBSE `SetMouseSpeedX` quantizes to 64 Hz ticks and does not replicate smooth 240 Hz mouse turns)*:

- **(a) Setup sunlit 3rd-person view on Talos Bridge:** Toggle **3rd-person view (`R` if in 1st-person)** with weapons sheathed (`F` if raised). Open `` ` ``, paste the setup block (`zooms chase cam close via fVanityModeWheelMin` and spawns at `4.7124` rad West), wait `~1.5 s` (`close ` `` ` `` ` if your save started outdoors`), tap **`W` once** to snap the camera directly behind your heels, then sweep the mouse smoothly horizontally:
- **(b) Console commands (`Ctrl+V`) & action:**
  ```text
  stopquest Tutorials
  stopquest MQ01
  SetGS fVanityModeWheelMin 215
  player.PositionWorld 6200 63424 1024 4.7124 Tamriel
  fw 00038EEE 1
  set gamehour to 12
  ```
  Wait `~1.5 s` (`close ` `` ` `` ` if outdoors`), tap `W` briefly once to align the 3rd-person camera behind your feet (optional: paste `tm` + `Enter` to hide HUD), then sweep the mouse steadily left/right (or hold steady thumbstick deflection) while watching your character's feet/sandals on the flagstones.
- **(c) Observed results:**
  - **Before (`240 FPS`):** 3rd-person turn-in-place footwork plays **4x slower** / stalls in partial half-steps (`6,340 px` leg/sandal delta vs. After at `32.967 s`).
  - **After (`240 FPS`, matching `60 FPS`):** Feet step briskly stride-for-stride matching `60 Hz` across all `22/22` capture frames.

## Verification & Visual Evidence (`main #103` -> `PR #100 #110`, plus `b96 -> b102` Matrix)

- Isolated 3rd-person continuous `1920 px/s` sheathed mouse turn (`g94_v7_*`, `tm`, `SetGS fVanityModeWheelMin 215`, `Angle X 5`, `dx=32 px/frame` @ 60 Hz vs `dx=8 px/frame` @ 240 Hz): **`60 Hz` and `240 Hz After` match stride-pose-for-stride-pose across all 22 capture shots** (aside from a slight `3°` turn-start yaw phase offset between `60 Hz` `heading 132` and `240 Hz` `heading 129`), executing the exact same turning footwork cadence, while **`240 Hz Before` runs 4x slower** and stalls behind in mid-step (`6,340 px` leg/sandal crop diff at `max-channel > 12` inside the `90x140` inset vs `240 Hz After` at `32.967s`, both at `heading 129`). The updated triptych (`32.967s`) and 15-frame animated turn GIF (`1198x345`) pair the full third-person view with a sharp **`2.2x Legs & Sandals` zoom inset**. *(Shadow note: these `g94_v7_*` capture builds temporarily include open PR `#88` (`-2 ULP` `SIMPLESHADOW` depth bias) so ground shadows render cleanly without unrelated shadow Z-fighting; PR `#100` itself contains no shader edits.)*
- `s_look_around` (`V#7569`/`V#7570` on PR #100 `#110` and 6-rate `b102` matrix) passes cleanly across `60/90/120/144/240 Hz` + `VRR` with zero regressions across the 73-scenario 60 Hz sweep.
- See [high_fps_physics_report.md](../../reports/high_fps_physics_report.md) and [physics_fps_audit.md](../../reports/physics_fps_audit.md).

![Bug G-94 3rd-Person Turn-In-Place Footwork Triptych](triptych_3p_turn_in_place_240hz.png)
![Bug G-94 3rd-Person Turn-In-Place Footwork Animated Turn GIF](blink_3p_turn_in_place_240hz.gif)

## 2026-12-15: re-checked on #115 (`f896df4`): still fixed

#115 removes #100's workaround for this bug. Builds: `163` (`04cedf5` + #115) vs `164` (`main` `04cedf5`).

- **Test:** `s_look_around` (3rd person, 8 mouse turns in Weye), `--shim` at 240 and 60, 2 runs each. Each build's 240 FPS shots are compared with its 60 FPS shots (mean grey-level difference / pixels >40).
- **#115 (b163):** 0.33–1.89 / 0–33 px (V#9767, V#9773 vs V#9768, V#9774).
- **main (b164, with #100):** 1.19–2.52 / 65–286 px (V#9755, V#9761 vs V#9756, V#9762). Repeat runs are pixel-identical.
- **Verdict:** **still fixed on #115**; its 240 FPS turns are closer to 60 FPS than main's.
