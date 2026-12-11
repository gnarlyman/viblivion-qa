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

Verified on unshimmed `Oblivion64.exe` (`[Display] iPresentInterval=0`, `iMaxFPS=240` vs. `60`) from both Level-1 New Game and `weye` saves:

1. **Teleport to dry Talos Bridge:** Open `` ` `` and paste (`Ctrl+V`):
   ```text
   stopquest Tutorials
   stopquest MQ01
   tai
   fw 00038EEE 1
   set gamehour to 12
   player.PositionWorld 6797 63424 1024 270 Tamriel
   ```
   Wait `~1.5 s` with `` ` `` closed for `"Loading area..."` to finish.
2. **Spawn Aelwin & run hands-free push:** Reopen `` ` `` and paste (`Ctrl+V`, normalizes movement speed and places peaceful Aelwin Merowald `00185fe1` dead-center ahead at `X = 6725`, then starts running straight into him via `HoldKey 17`):
   ```text
   player.SetPos X 6797
   player.SetPos Y 63424
   player.SetPos Z 1024
   player.SetAngle Z 270
   player.SetAngle X 0
   player.SetAV Speed 40
   player.SetAV Athletics 0
   SetGS fMoveNoWeaponMult 1.0
   SetGS fMoveRunAthleticsMult 0.0
   SetGS fMoveEncumEffect 0.0
   SetGS fMoveEncumEffectNoWea 0.0
   prid 00185fe1
   enable
   moveto player
   SetPos X 6725
   SetPos Y 63424
   SetPos Z 1024
   HoldKey 17
   ```
   Close `` ` `` and let your character push Aelwin along the bridge for **`~1.5 s`**, then reopen `` ` `` and paste (`Ctrl+V`, stops movement and prints Aelwin's final `X`):
   ```text
   ReleaseKey 17
   prid 00185fe1
   GetPos X
   ```
3. **Observed results:**
   - **Before (`240 FPS`, `120+ FPS` & VRR):** Aelwin is pushed `~30–42%` shorter distance down the bridge (`X ~ 6670–6679` vs. `6630` over `~1.5 s`, or `6705.4` vs. `6694.5–6695.2` over `1.2 s` at `fMoveRunMult=1.5`; `123.05 u` vs. `212.27 u` in `s_phys_ballistic_arrow_drop_push_cam`).
   - **After (`240 FPS`, matching `60 FPS`):** Pushes Aelwin smoothly at full `60 Hz` speed (`X = 6629.5–6630.1` over `1.5 s`, `209.90 u` vs. `212.27 u` in `s_phys_ballistic_arrow_drop_push_cam`).

## Verification & Visual Evidence (`Base #107` -> `PR #92 #108`, plus `b96 -> b102` Matrix)

- **Isolated PR #92 `240 Hz` NPC push (`s_phys_ballistic_arrow_drop_push_cam`):** `Base #107` (`V#7577`) stalls Aelwin at `GetPos: X = 6647.36 -> 6601.95` (`105,198 px` vs Retail at `f05220`); `PR #92 #108` (`V#7581`) pushes cleanly to `X = 6560.50 -> 6515.10` (`49,123 px` vs Retail, matching `60 Hz` `212.27 u` push distance at `209.90 u`).

- **Baseline (`build_id=96`) NPC distance pushed (`0.90s`):** **212.27 u (60 Hz) / 211.27 u (90 Hz) -> drops sharply to 148.52 u (120 Hz) / 145.76 u (144 Hz) / 123.05 u (240 Hz) / 172.25 u (VRR)** (`max_pos_drift = 89.11 u`, **FAIL**).
- **Fixed (`build_id=102`) NPC distance pushed:** **212.27 u (60 Hz) / 211.27 u (90 Hz) / 210.72 u (120 Hz) / 210.79 u (144 Hz) / 209.90 u (240 Hz) / 212.73 u (VRR)** — **PASS across all 6 rates including VRR!**

![Bug G-88 Actor Pushing Trajectory & Step-Drop Chart](plot_actor_pushing_distance.png)
![Bug G-88 Actor Pushing Talos Bridge Triptych](triptych_actor_push_240hz.png)
![Bug G-88 Actor Pushing Talos Bridge Blink GIF](blink_actor_push_240hz.gif)
