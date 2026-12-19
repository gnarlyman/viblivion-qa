# G-88: High-FPS Physics (`bhkCharacterController`, Audit A-4) — NPC Pushing 30–42% Slower >100 FPS & `fRotMod` 4x Decay

- **Status:** **FIXED BY #115 `f896df4` (pending merge). The 2026-12-15 gap was a repro-setup artifact. See the 2026-12-16 entry below.**
- **Domain:** Game Issue (`viblivion`)
- **Backlog:** [`docs/ISSUE_TRACKER.md`](../../ISSUE_TRACKER.md)

## Metadata

| Field | Value |
|---|---|
| **ID** | `G-88` (Static Audit `A-4`) |
| **Domain / Category** | Game Issue (`viblivion`) — `BSHavok` Character Interaction & Rotation Modifier (Tier A) |
| **Status** | **FIXED BY #115 `f896df4` (pending merge). See the 2026-12-16 entry below.** |
| **Evidence Level** | **Direct 240 Hz Before -> After Runtime Quantitative & Visual Proof** for NPC pushing (`s_phys_ballistic_arrow_drop_push_cam`: `Base #107` `V#7577` `X = 6601.95` / `123.05 u` pushed -> `PR #92 #108` `V#7581` `X = 6515.10` / `209.90 u` pushed, `f05220` Retail diff `105,198 -> 49,123 px`, plus 6-rate matrix); static algebraic proof for `ApplyRotationModifier` `fRotMod` decay |
| **Source Location** | `src/BSHavok/bhkCharacterController.cpp:1617-1628, 1805-1820` |
| **Guarding Scenarios** | `s_phys_ballistic_arrow_drop_push_cam` |

## What the Player Sees

Walking or running into a peaceful NPC blocking a hallway, bridge, or tavern doorway pushes the NPC **30% slower at 120–144 FPS**, **42% slower at 240 FPS**, and **19% slower under VRR**, with a sharp step-drop right across the **100 FPS (`dt = 0.01s`)** boundary (`60 Hz` and `90 Hz` push at full speed, `120+ Hz` feels sluggish/stuck). Additionally, `ApplyRotationModifier` decayed `fRotMod` by fixed `0.05f` per frame (4x faster at 240 FPS and able to invert sign).

## Root Cause & Surgical Fix

- **Root Cause:** `bhkCharacterController::characterInteractionCallback` called `pcc->SetVelocityModifier(mod, 0.01f)`. Inside `SetVelocityModifier`, `VelocityMod = mod / afTime` is only accepted when `nvm.lengthSquared3() > VelocityMod.lengthSquared3()`. Above **100 FPS** (`dt < 10 ms`), `fVelocityTime` (`10 ms`) survives across 2–3 frames, rejecting new refreshes and applying only the decaying leftover fraction. Separately, `ApplyRotationModifier` subtracted unscaled `0.05f` per frame.
- **Fix (`#ifdef TES4_FPS_UNLOCK`, commit `f9696bb`):** Pass `fPushTime = min(StepInfo.m_deltaTime * 0.25f, 0.01f)` when `(1/60) - dt > 1e-3f` so every contact frame delivers `1.0 * mod` and clears cleanly at frame end; scale `0.05f` in `ApplyRotationModifier` by `afDeltaTime / fRefStep` without sign inversion.

## Standalone `Oblivion64.exe` Reproduction Steps

Verified on unshimmed `Oblivion64.exe` (`[Display] iPresentInterval=0`, `iMaxFPS=240` vs. `60`) from both Level-1 New Game (even with Fortify Speed/Athletics buffs) and `weye` saves (`2+`-line blocks auto-execute on `Ctrl+V` when PR `#102` is present):

- **(a) Warp to dry Talos Bridge, spawn Aelwin (`00185fe1`) ahead, & push hands-free for `1.5 s`:** Open `` ` ``, paste Block 1, wait `~1.5 s` (`close ` `` ` `` ` if your save started outdoors`), then paste Block 2 (`normalizes movement stats, unrestrains Aelwin, moves him to X = 6725, and runs straight through him via HoldKey 17`), let push run `~1.5 s`, then paste Block 3:
- **(b) Console commands (`Ctrl+V`):**
  ```text
  stopquest Tutorials
  stopquest MQ01
  tai
  player.PositionWorld 6797 63424 1024 4.7124 Tamriel
  fw 00038EEE 1
  set gamehour to 12
  ```
  Wait `~1.5 s` (`close ` `` ` `` ` if outdoors`), reopen `` ` ``, and paste:
  ```text
  player.SetPos X 6797
  player.SetPos Y 63424
  player.SetPos Z 1024
  player.SetAngle Z 270
  player.SetAngle X 0
  player.ForceAV Speed 40
  player.ForceAV Athletics 0
  SetGS fMoveNoWeaponMult 1.0
  SetGS fMoveRunMult 1.5
  SetGS fMoveRunAthleticsMult 0.0
  SetGS fMoveEncumEffect 0.0
  SetGS fMoveEncumEffectNoWea 0.0
  SetGS fMoveSneakMult 1.0
  prid 00185fe1
  enable
  SetRestrained 0
  moveto player
  SetPos X 6725
  SetPos Y 63424
  SetPos Z 1024
  HoldKey 17
  ```
  Close `` ` `` and let your character push Aelwin for **`~1.5 s`**, then reopen `` ` `` and paste:
  ```text
  ReleaseKey 17
  prid 00185fe1
  GetPos X
  ```
- **(c) Observed results:**
  - **Before (`240 FPS`, `120+ FPS` & VRR):** Aelwin is pushed `~34–45%` shorter distance down the bridge (`X = 6699.69` Level-1 / `6704.20` `weye`, only `~21–25 u` push in `1.5 s`; `123.05 u` vs. `212.27 u` in `s_phys_ballistic_arrow_drop_push_cam`).
  - **After (`240 FPS`, matching `60 FPS`):** Pushes Aelwin smoothly at full `60 Hz` speed (`X = 6686.43–6686.48` at `240 Hz` matching `6685.90` at `60 Hz`, `~38.6 u` pushed — `+52%` faster; `209.90 u` vs. `212.27 u` in `s_phys_ballistic_arrow_drop_push_cam`).

## Verification & Visual Evidence (`Base #107` -> `PR #92 #108`, plus `b96 -> b102` Matrix)

- **Isolated PR #92 `240 Hz` NPC push (`s_phys_ballistic_arrow_drop_push_cam`):** `Base #107` (`V#7577`) stalls Aelwin at `GetPos: X = 6647.36 -> 6601.95` (`105,198 px` vs Retail at `f05220`); `PR #92 #108` (`V#7581`) pushes cleanly to `X = 6560.50 -> 6515.10` (`49,123 px` vs Retail, matching `60 Hz` `212.27 u` push distance at `209.90 u`).

- **Baseline (`build_id=96`) NPC distance pushed (`0.90s`):** **212.27 u (60 Hz) / 211.27 u (90 Hz) -> drops sharply to 148.52 u (120 Hz) / 145.76 u (144 Hz) / 123.05 u (240 Hz) / 172.25 u (VRR)** (`max_pos_drift = 89.11 u`, **FAIL**).
- **Fixed (`build_id=102`) NPC distance pushed:** **212.27 u (60 Hz) / 211.27 u (90 Hz) / 210.72 u (120 Hz) / 210.79 u (144 Hz) / 209.90 u (240 Hz) / 212.73 u (VRR)** — **PASS across all 6 rates including VRR!**

![Bug G-88 Actor Pushing Trajectory & Step-Drop Chart](plot_actor_pushing_distance.png)
![Bug G-88 Actor Pushing Talos Bridge Triptych](triptych_actor_push_240hz.png)
![Bug G-88 Actor Pushing Talos Bridge Blink GIF](blink_actor_push_240hz.gif)

## 2026-12-15: tested against new-coke/viblivion#115

- `#92` and `#99`, which carried the earlier fix, were closed without merge on 2026-12-15. [#115](https://github.com/new-coke/viblivion/pull/115) (fixed-60 Hz simulation) replaces them.
- Builds: `163` = `main` `04cedf5` + `#115` `f896df4`; control `164` = `main` `04cedf5`. `s_repro_idle_long`, `--shim` at the script's FPS.
- **Result:** **OPEN — NOT FIXED BY [#115](https://github.com/new-coke/viblivion/pull/115) `f896df4`** (`#92` closed unmerged). Push is still FPS-dependent, now the other way: `30.23 u` at 144 and 240 FPS vs `25.12 u` at 60 (+20%; `main` 240 `17.44 u`). Same value on 3 runs.
- **Runs:** [`9_g88.txt`](../../repro/pr92/9_g88.txt): #115 V#9626/V#9692/V#9696 (240), V#9700 (144), V#9677 (60); main V#9625/V#9697 (240), V#9701 (144), V#9673 (60)
- **Re-verify on merge:** rerun on the merged `main` when `#115` merges or its head changes.

## 2026-12-16: the #115 gap comes from the repro setup, not the push. Fixed by #115.

- **Status:** **FIXED BY [#115](https://github.com/new-coke/viblivion/pull/115) `f896df4` (pending merge).** The 25.12 vs 30.23 u gap is a repro-script artifact (class: Harness / QA Issue, `QA Runner & Scripts`). It is not an `Oblivion64.exe` defect. No game PR was opened, because there is nothing to fix.
- **#115 head:** `f896df4` (checked with `gh pr view 115`), so build `163` (`main` `04cedf5` + `#115`) was reused. Control: build `164` = `main` `04cedf5`.
- **Trace (scratch build `178`, `163` + logging only, never pushed):** logged every `characterInteractionCallback`, `ApplyVelocityMod` and `Move` for the player and Aelwin.
  - **60 FPS (`V#9865`) and 240 FPS (`V#9866`) push the same way on every tick.** Each one is a 1/60 s simulation tick, with `StepInfo.m_deltaTime = 0.01667`, `SetVelocityModifier(mod, 0.01)`, then `Move(t = 0.01667)` applies `mod` once and clears it. There are no calls outside a tick and no real-time expiry.
  - **So `f9696bb`'s fix would do nothing on #115:** its gate `(1/60) - dt > 1e-3` is never true at a fixed 1/60 step.
- **Root cause of the gap is the line timing in `9_g88.txt`.** `moveto player` puts Aelwin on top of the player, and the next lines move him with `SetPos`. The repro runner runs one console line per render frame.
  - **At 60 FPS** a physics tick runs between `moveto` and `SetPos X`. The overlap pushes the two characters about 0.15 Havok units (~1 u) apart sideways (player Y 9061.915, Aelwin 9061.762). The walk then hits him off-centre: the contact normal gains a Y part and he slides sideways.
  - **At 144/240 FPS** the lines run between ticks with no overlap tick, so the hit is head-on (both Y 9061.813) and he is pushed further along X.
  - **This is fixed-step timing between script lines,** not the push. A player walking into an NPC never goes through it.
- **New repro: [`docs/repro/pr115/g88_push_parity.txt`](../../repro/pr115/g88_push_parity.txt).** It uses `moveto player -72 0 0` (no overlap) and waits 0.5 s before the walk. It expects `32.43 +- 1` u, the #115 60 FPS value.

| Build | 60 FPS | 144 FPS | 240 FPS |
|---|---|---|---|
| `163` #115 `f896df4` | 32.4321 (V#9877, V#9887) PASS | 32.4321 (V#9878, V#9888) PASS | 32.4321 (V#9879, V#9889) PASS |
| `164` `main` `04cedf5` (failing control) | 32.4321 (V#9890) PASS | 24.4390 (V#9892) **FAIL** | 21.3916 (V#9880, V#9891) **FAIL** |

- **#115 is identical to 4 decimals at all three rates.** It also matches `main` at 60 FPS. `main` without #115 still shows the original bug (-25% at 144, -34% at 240), so the new script catches it.
- **Limitations:**
  - These are virtual-clock `--shim` runs only, and VRR was not run.
  - The `fRotMod` decay part of the original fix was not measured. It also runs once per 1/60 tick under #115.
  - The runner's one-line-per-render-frame pacing makes any `@fps` script that relies on line spacing (overlap, then move) FPS-dependent under #115. That belongs to the repro engine (`#104`), not G-88.
