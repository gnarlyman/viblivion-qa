# G-88: High-FPS Physics (`bhkCharacterController`, Audit A-4) — NPC Pushing 30–42% Slower >100 FPS & `fRotMod` 4x Decay

- **Status:** **OPEN UPSTREAM ([`new-coke/viblivion#92`](https://github.com/new-coke/viblivion/pull/92), branch `fix/havok-fps-unlock-gates` @ `8adf67d`, folded from `gnarlyman/viblivion#3`)**
- **Domain:** Game Issue (`viblivion`)
- **Backlog:** [`docs/ISSUE_TRACKER.md`](../../ISSUE_TRACKER.md)

## Metadata

| Field | Value |
|---|---|
| **ID** | `G-88` (Static Audit `A-4`) |
| **Domain / Category** | Game Issue (`viblivion`) — `BSHavok` Character Interaction & Rotation Modifier (Tier A) |
| **Status** | **OPEN UPSTREAM ([`new-coke/viblivion#92`](https://github.com/new-coke/viblivion/pull/92), branch `fix/havok-fps-unlock-gates` @ `8adf67d`, folded from `gnarlyman/viblivion#3`)** |
| **Evidence Level** | **Direct 240 Hz Before -> After Runtime Quantitative & Visual Proof** for NPC pushing (`s_phys_ballistic_arrow_drop_push_cam`: `Base #107` `V#7577` `X = 6601.95` / `123.05 u` pushed -> `PR #92 #108` `V#7581` `X = 6515.10` / `209.90 u` pushed, `f05220` Retail diff `105,198 -> 49,123 px`, plus 6-rate matrix); static algebraic proof for `ApplyRotationModifier` `fRotMod` decay |
| **Source Location** | `src/BSHavok/bhkCharacterController.cpp:1617-1628, 1805-1820` |
| **Guarding Scenarios** | `s_phys_ballistic_arrow_drop_push_cam` |

## What the Player Sees

Walking or running into a peaceful NPC blocking a hallway, bridge, or tavern doorway pushes the NPC **30% slower at 120–144 FPS**, **42% slower at 240 FPS**, and **19% slower under VRR**, with a sharp step-drop right across the **100 FPS (`dt = 0.01s`)** boundary (`60 Hz` and `90 Hz` push at full speed, `120+ Hz` feels sluggish/stuck). Additionally, `ApplyRotationModifier` decayed `fRotMod` by fixed `0.05f` per frame (4x faster at 240 FPS and able to invert sign).

## Root Cause & Surgical Fix

- **Root Cause:** `bhkCharacterController::characterInteractionCallback` called `pcc->SetVelocityModifier(mod, 0.01f)`. Inside `SetVelocityModifier`, `VelocityMod = mod / afTime` is only accepted when `nvm.lengthSquared3() > VelocityMod.lengthSquared3()`. Above **100 FPS** (`dt < 10 ms`), `fVelocityTime` (`10 ms`) survives across 2–3 frames, rejecting new refreshes and applying only the decaying leftover fraction. Separately, `ApplyRotationModifier` subtracted unscaled `0.05f` per frame.
- **Fix (`#ifdef TES4_FPS_UNLOCK`, commit `f9696bb`):** Pass `fPushTime = min(StepInfo.m_deltaTime * 0.25f, 0.01f)` when `(1/60) - dt > 1e-3f` so every contact frame delivers `1.0 * mod` and clears cleanly at frame end; scale `0.05f` in `ApplyRotationModifier` by `afDeltaTime / fRefStep` without sign inversion.

## Standalone `Oblivion64.exe` Reproduction Steps

1. Launch `Oblivion64.exe` with `iPresentInterval=0` and `iMaxFPS=240`.
2. Open the console (`` ` ``) from any save or New Game and run:
   ```text
   coc ICTalosBridge03
   tai
   player.SetPos X 6797
   player.SetPos Y 63424
   player.SetPos Z 1024
   player.SetAngle Z 270
   prid 00185fe1
   enable
   moveto player
   SetPos X 6725
   SetPos Y 63424
   SetPos Z 1024
   ```
3. Close the console and hold `W` (Run forward) straight into Aelwin Merowald for 1–2 seconds along the bridge.
4. **Broken behavior (before fix):** Above 100 FPS (`iMaxFPS=120` or `240`), Aelwin is pushed ~30–42% less distance down the bridge than at 60 or 90 FPS (`iMaxFPS=60`).

## Verification & Visual Evidence (`Base #107` -> `PR #92 #108`, plus `b96 -> b102` Matrix)

- **Isolated PR #92 `240 Hz` NPC push (`s_phys_ballistic_arrow_drop_push_cam`):** `Base #107` (`V#7577`) stalls Aelwin at `GetPos: X = 6647.36 -> 6601.95` (`105,198 px` vs Retail at `f05220`); `PR #92 #108` (`V#7581`) pushes cleanly to `X = 6560.50 -> 6515.10` (`49,123 px` vs Retail, matching `60 Hz` `212.27 u` push distance at `209.90 u`).

- **Baseline (`build_id=96`) NPC distance pushed (`0.90s`):** **212.27 u (60 Hz) / 211.27 u (90 Hz) -> drops sharply to 148.52 u (120 Hz) / 145.76 u (144 Hz) / 123.05 u (240 Hz) / 172.25 u (VRR)** (`max_pos_drift = 89.11 u`, **FAIL**).
- **Fixed (`build_id=102`) NPC distance pushed:** **212.27 u (60 Hz) / 211.27 u (90 Hz) / 210.72 u (120 Hz) / 210.79 u (144 Hz) / 209.90 u (240 Hz) / 212.73 u (VRR)** — **PASS across all 6 rates including VRR!**

![Bug G-88 Actor Pushing Trajectory & Step-Drop Chart](plot_actor_pushing_distance.png)
![Bug G-88 Actor Pushing Talos Bridge Triptych](triptych_actor_push_240hz.png)
![Bug G-88 Actor Pushing Talos Bridge Blink GIF](blink_actor_push_240hz.gif)
