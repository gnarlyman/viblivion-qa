# G-138: under #115, the third-person camera ends a zoom-and-pan at a different pitch from Retail (60 FPS)

- **Domain:** Game Issue (`viblivion`) / Camera (third person). **Introduced by upstream #115** (`f896df4`); inherited by fork #16 (`10386f2`) and the full stack (build 207). Not on `main` and not on #113 alone.
- **Status:** **CLOSED 2026-12-16 — Non-Issue (floating-point precision boundary).** See "Cause" at the end. Found 2026-12-16 with the new scenario [`s_pr16_mouselook_pan`](../../../scenarios/scripts/s_pr16_mouselook_pan.txt). Cause not traced to a line.
- **Player-visible:** after the scenario's third-person zoom segment (key held while the mouse moves) and the pan that follows, the camera rests lower and further left than in Retail and on `main`; the framing stays different while the player stands still. The player's own position and yaw are the same on every build; the end pitch is 0.252 rad on #115 builds against 0.264 on `main` and Retail (about 0.7°).

## Evidence (60 FPS, `--shim --weather-sync`, Retail golden from the smoke run)
| Build | Runs | Mean pixel diff vs Retail at f2327 / f2427 |
|---|---|---|
| `main` 151 | V#10560, V#10708 (old shim), V#10709 | 0.9 / 1.0 |
| #113 alone 165 | V#10732 | about 0.9 |
| **#115 alone 147** | V#10734 | **15.9 / 14.6** |
| **#16 175** | V#10573, V#10707 (shot sync off), V#10710 (old shim) | **15.9 / 14.6–15.6** |
| **full stack 207** | V#10588 | **15.9 / 14.6** |

- **Not the harness:** the input logs (`IN f=` lines in `shim.log`) are identical on every build, the state track matches `main` with no frame offset, and #16 shows the same offset with the screenshot hold off and on the old shim.
- **Not latency:** a one-shot-per-frame burst around the end of the walking pan ([`s_pr16_mouselook_burst`](../../../scenarios/scripts/s_pr16_mouselook_burst.txt), R#10727, V#10726–10731) matches Retail frame by frame (best offset 0 on 30 of 32 frames) on every build, and the render thread on/off (165 vs 210) makes no difference there.
- Picture: [`zoom_f02327_retail_151_147_175_207.png`](zoom_f02327_retail_151_147_175_207.png) (Retail, `main`, #115 alone, #16).

## Likely area
#115's sub-tick look / display-rate camera path applies mouse look between ticks; the vertical component during the zoom segment seems to be accumulated or clamped differently from Retail. Next step: trace the pitch per frame through the zoom segment on 147 vs 151 (`shim_state.jsonl`) to find the first frame where it diverges, then read the #115 camera code for that input path.

## Not checked
- Whether a plain first-person pitch sweep shows the same loss (the first-person pans in the scenario match).
- 144/240 FPS: #115 builds beat `main` there overall, but this segment was not isolated.

## Cause (traced 2026-12-16): precision boundary, not a defect

- **Pitch matches until zoom mode starts.** The POV key goes down at f1503 and up at f1583 on every build (`shim.log`). From f1513, every frame sends `mouse dy=6` (+0.012 rad pitch) until the game enters the POV-hold zoom mode, after which mouse Y no longer changes pitch. Pitch and yaw are identical on all builds up to that point.
- **Last frame that changes pitch:**
  - `main` 151: f1534 (V#10560, V#10709), end pitch 0.264.
  - #115 147: f1533 (V#10734), end pitch 0.252.
  - #16 175: f1533 (V#10573, V#10707), end pitch 0.252.
  - The whole difference is one mouse step.
- **Why it moves by one frame.** `PlayerCharacter.cpp` adds `afDelta` to `g_fVanityModeTimer` and starts zoom mode once the timer reaches `fVanityModeDelay` (0.5, `AIFormulas.cpp:831`). This logic is the same on `main` and #115.
  - On `main` and Retail, `afDelta` is the frame time in whole milliseconds (16/17/17 ms). In float32, 30 frames add up to 0.49999994, so zoom mode starts on frame 31.
  - On #115, `afDelta` is `1.0f/60.0f` (`bhkWorld.cpp:270`). 30 ticks add up to 0.5000002, so zoom mode starts on tick 30. Checked with numpy float32.
- **Not #115's mouse-look code.** Its new code (`CapturePhysicsInput`, `GetPendingPhysicsLook`) is not involved.
- **Player impact:** a one-frame (16.7 ms) shift at a 0.5 s hold threshold, which Retail's own start frame also shifts by with frame rate. Not player-visible.
- **Scenario follow-up:** in `s_pr16_mouselook_pan`, start the `mouse_move 0 6` block about 35+ frames after `key_down 0x13`, so it avoids the boundary. This needs a new Retail golden.
- Diffs: `E:\ViblivionQA\scratch\g138\controls_115.diff`, `pc_115.diff` (local).