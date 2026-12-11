# High-FPS Physics, Movement & Havok Audit, Surgical Fixes & Multi-FPS Regression Report

- **Staged Engine Branch (`viblivion`):** `E:\ViblivionQA\worktrees\wt_high_fps_physics` (branch `fix/high-fps-physics-audit` @ `6259d1d`) + **4 upstream PRs on `new-coke/viblivion`** (all forked from `gnarlyman/viblivion` on `main` `0b778b1`; superseded fork preview PRs `#3..#6` closed):
  - `fix/havok-fps-unlock-gates` @ `8adf67d` ([`new-coke/viblivion#92`](https://github.com/new-coke/viblivion/pull/92), draft, `gnarlyman/viblivion#3` folded directly in — omits `G-91` `bhkCharacterStateFlying.cpp`)
  - `fix/high-fps-havok-ragdoll-spring` @ `1f824bb` ([`new-coke/viblivion#99`](https://github.com/new-coke/viblivion/pull/99), draft, promoted from `gnarlyman/viblivion#4`)
  - `fix/high-fps-traps-camera-turn` @ `1d5173b` ([`new-coke/viblivion#100`](https://github.com/new-coke/viblivion/pull/100), draft, promoted from `gnarlyman/viblivion#5`)
  - `fix/high-fps-facegen-frustum-cache` @ `98983d9` ([`new-coke/viblivion#101`](https://github.com/new-coke/viblivion/pull/101), draft, promoted from `gnarlyman/viblivion#6`)
- **QA Worktree (`viblivion-qa`):** `E:\ViblivionQA\worktrees\wt_qa_high_fps_physics` (branch `qa/high-fps-physics-evidence`)
- **Registered QA Builds:** Combined matrix `build_id=96` -> `102`; isolated verification `build_id=103` (`main` `0b778b1`), `build_id=107` (`preview/pr92-havok-gates-base`), `build_id=108` (`PR #92` unified tree `100b06d` == `8adf67d`, also tested against Retail `build_id=100` on `s_g54_warehouse_moveto_probe` `V#7700`/`V#7701`), `build_id=109` (`PR #99`), `build_id=110` (`PR #100`, plus temporary `tmp_main_pr88` / `tmp_main_pr88_pr5` shadow-clean captures for `G-94`/`G-95`), `build_id=111` (`PR #101`) vs Retail `build_id=100`.
- **Static Audit Companion:** [`docs/reports/physics_fps_audit.md`](./physics_fps_audit.md)

---

## 1. Executive Summary

We audited every physics, Havok character controller, rigid-body blend/ragdoll, projectile, trap, water, mounted-horse, camera, and timing subsystem in `viblivion` for framerate-dependent behavior across **60 / 90 / 120 / 144 / 240 FPS** and **Variable Refresh Rate (VRR)** under both shipping **`HAVOK:bPhysicsInterpolation=1`** (`bhkWorld::bFixedStepInterp = true`, fixed 60 Hz Havok world with `hkSweptTransform` render interpolation) and **`HAVOK:bPhysicsInterpolation=0`** (raw per-frame Havok stepping).

- **12 cataloged engine bug groups (9 Tier A `A-1..A-9` physics/character/landing/slope/trap/water/ragdoll + 3 Tier B `B-1..B-3` gameplay/camera/frustum, covering 20 distinct code defects — tracked in [`G-85`](../issues/G-85/README.md)..[`G-96`](../issues/G-96/README.md))** were identified, surgically fixed under `#ifdef TES4_FPS_UNLOCK` with one-sided `(1.0f / 60.0f) - dt > 1e-3f` gates (`17 files changed, +351 / -8 lines` across 4 subsystem commits), and verified across **408 multi-FPS matrix runs (`17 scenarios x 6 rates x 2 interp modes`)**, a **73-scenario 60 Hz Retail parity sweep + A/B build comparison**, and **394,000+ uncapped Tier-0 benchmark frames**.
- **4 suspected/pre-spotted leads were proven to be Non-Issues / False Positives** ([`R-13`](../issues/R-13/README.md), [`R-14`](../issues/R-14/README.md), [`R-15`](../issues/R-15/README.md), [`R-16`](../issues/R-16/README.md)) where naive "fixes" would have introduced 4x underwater/slope bugs (`bhkCharacterStateSwimming.cpp:118` `0.0166f`, `bhkCharacterStateProjectile.cpp:89` `mul4(fFallTime)`, `bhkWorld.cpp:2438` `166.66667f`, and unbounded removal of `bhkCharacterController.cpp:2830` `SUPPORT2` steep-slope `ON_GROUND` zeroing).
- **Multi-FPS QA harness traps** were fixed strictly in `viblivion-qa` (auto-gating `VIBQA_RETAIL_CLOCK` off above 60 Hz / VRR [[`H-183`](../issues/H-183/README.md)], time-normalized `active_t_sec` trajectory alignment `compare_multi_fps_trajectories` across constant & variable `dt` with `100 u` teleport handling and sub-frame raw candidate windowing [[`H-184`](../issues/H-184/README.md)], deterministic `VIBQA_SHIM_JITTER` VRR cycle in `vib_sdl2_shim.cpp` [[`H-185`](../issues/H-185/README.md)], and `bPhysicsInterpolation=0/1` matrix orchestration with stale-script cache invalidation).

---

## 2. Plain-English Bug Catalog, Visual Evidence & Standalone In-Game Reproduction Steps

Every reproduction sequence below depends **only on `Oblivion64.exe`** (from any save or a New Game — zero `vibqa`, `--shim`, or Retail tools required). To run `Oblivion64.exe` above 60 FPS on any monitor, set `iPresentInterval=0` and `iMaxFPS=240` under `[Display]` in `Oblivion.ini` (with default `[HAVOK] bPhysicsInterpolation=1` or `0`).

---

### Bug A-1 ([`G-85`](../issues/G-85/README.md)) — Continuous Gas, Lava & Barrier Traps Deal Up to 75% Less Damage and 4x Weaker Pushback at High FPS
- **Classification:** **Game Issue** (`Oblivion/AI` vs `BSHavok` fixed-step desync — Tier A, Commit `3abaeb8`, `src/Oblivion/AI/Actor.cpp:11364-11435`)
- **What the player sees:** Standing inside continuous Ayleid poison-gas traps (`ARTrapGasCloud01`), magical damage barriers (`FXMQ09Barrier01`), or pushback hazard volumes drains **only 25% of expected health per second at 240 FPS** (`50%` at 120 FPS) under default `bPhysicsInterpolation=1` (and `33%` at 240 FPS under `bPhysicsInterpolation=0`), making lethal gas chambers harmless at high framerates and cutting continuous trap pushback velocity to `1/4` strength.
- **Root cause:** `TESTrapListener::Update` only runs inside `bhkWorld::Update()` on frames where Havok actually steps (`bhkWorld::iSteps > 0` — 60 Hz under `bPhysicsInterpolation=1`, or 80 Hz at 240 FPS under `bPhysicsInterpolation=0`). However, `Actor::DoTrap` multiplied continuous trap DPS and pushback by `appTimer.GetSeconds()` (`1/240s` single render-frame delta) instead of `bhkWorld::QDeltaTime()` (`1/60s` Havok step delta), dropping 3 out of 4 frames of damage and latching a 4x smaller `0.5s` `SetVelocityModifier` pushback.
- **Runtime proof (`s_phys_traps_dps_pushback_ragdoll` & `g85_vis7_*`):**
  - `ARTrapGasCloud01` (`bPhysicsInterpolation=1`, `s_phys_traps_dps_pushback_ragdoll`): Baseline **6.06 HP (60 Hz) -> 4.04 HP (90 Hz) -> 3.03 HP (120 Hz) -> 2.52 HP (144 Hz) -> 1.51 HP (240 Hz) -> 3.93 HP (VRR)**; Fixed: **6.06 / 6.06 / 6.06 / 6.06 / 6.06 / 6.06 HP** (`0.00 HP` error across every framerate).
  - `ARTrapGasCloud01` (`bPhysicsInterpolation=0`): Baseline **6.06 -> 6.07 -> 4.04 -> 3.03 -> 2.02 -> 4.49 HP**; Fixed: **6.06 / 6.07 / 6.06 / 6.05 / 6.06 / 6.06 HP**.
  - **Low-HP HUD bar visual capture (`g85_vis7_*`, `HarnessShot_19.563.png`, `10.00 HP` max):** `60 Hz` drains **70.5%** (`10.00 -> 2.95 HP`, `23 px` red bar left), `240 Hz Before` (`main #103`) drains only **23.5%** (`10.00 -> 7.65 HP`, `56 px` bar left), and `240 Hz After` (`PR #100 #110`) restores **70.4%** drain (`10.00 -> 2.96 HP`, `23 px` bar left), shown with a `2.8x` HUD Health Bar zoom inset.
- **Standalone `Oblivion64.exe` Repro Steps (`G-85`, verified from Level-1 New Game + Fortify buffs and `weye` saves; `2+`-line blocks auto-run on `Ctrl+V` with PR `#102`):**
  - **(a) Normalize HP to `10.00`, warp to `Weye`, spawn 6 stacked gas clouds, & wait `3.2 s`:** Ensure `tgm` is OFF, paste Block 1, paste Block 2 once Weye loads, wait `~3.2 s` watching HUD red bar, then paste Block 3:
  - **(b) Console commands (`Ctrl+V`):**
    ```text
    stopquest MQ01
    stopquest Tutorials
    player.ForceAV Endurance 1
    player.SetAV Health 8
    player.ResetHealth
    player.ForceAV Health 10
    coc Weye
    ```
    Once Weye loads, reopen `` ` `` and paste:
    ```text
    player.placeatme 0004BC74 6 0 0
    player.GetAV Health
    ```
    Close `` ` `` for `~3.2 s`, then reopen `` ` `` and paste:
    ```text
    player.GetAV Health
    tgm
    ```
  - **(c) Before (`240 Hz`) vs. After (`240 Hz` / `60 Hz`):** **Before:** drains only `~25%` (`10.00 -> 7.47`, `7.65` in `g85_vis7_*`), bar mostly full. **After:** drains **`~75%`** (`10.00 -> 2.56` matching `2.48–2.49` at `60 Hz`; `2.96` vs. `2.95` in `g85_vis7_*`).
- **Guarding QA Scenarios:** `s_phys_traps_dps_pushback_ragdoll`, `s_havok_alchemy_traps`

![Bug G-85 Continuous Trap DPS Chart](../issues/G-85/plot_continuous_traps_dps.png)
![Bug G-85 Gas Trap HUD Triptych](../issues/G-85/triptych_gas_trap_dps_240hz.png)
![Bug G-85 Gas Trap HUD Blink GIF](../issues/G-85/blink_gas_trap_dps_240hz.gif)

---

### Bug A-3 ([`G-87`](../issues/G-87/README.md)) — Water Surface Buoyancy Settles 4x Slower, Pitched Surface Swimming Drifts & High-Speed Cliff Dives Brake 4x Too Fast at 240 FPS
- **Classification:** **Game Issue** (`BSHavok` Character Swimming State — Tier A, Commit `f9696bb`, `src/BSHavok/bhkCharacterStateSwimming.cpp:43, 78-92`)
- **What the player sees:**
  1. When entering water slightly above the treading-water float depth, cresting a surface bob hands-off, or swimming at the surface while looking slightly up or down (`Angle X != 0`), the player character sinks down to equilibrium **4x slower at 240 FPS**, floating ~`10 u` too high above the water surface after `1.3s` and drifting during shore-exit swimming.
  2. When plunging off a high bridge or cliff into deep water, per-frame `m_maxVelocityDelta = 100.0f` brakes downward entry velocity **4x faster per second at 240 FPS**.
- **Root cause:** In `bhkCharacterStateSwimming::UpdateVelocity`, `hkCharacterMovementUtil::calculateMovement` (`m_gain = 1.0f`) followed by `if (rVelocity(2) > 0) OutVelocity(2) = 0` resets `OutVelocity(2)` on **every single frame** across all camera pitches. Line 78 then set `fFactor = C->StepInfo.m_deltaTime`, yielding a 4x slower downward settle speed `v_z = g * dt` at 240 FPS instead of the 60 Hz equilibrium velocity step `g * (1/60s)`. Meanwhile, line 43 left `muInput.m_maxVelocityDelta = 100.0f` unscaled per frame.
- **Runtime proof (`s_water_swim_horse` & `s_phys_water_plunge_bob_arrow`):**
  - Surface hands-off settle (`1.33s` from `Z = -20` in Lake Rumare): 60 Hz settled to `Z = -34.27 u`; Baseline 240 Hz stalled at `Z = -24.19 u` (**`+10.08 u` error**); Fixed 240 Hz settled to **`Z = -34.35 u` (`-0.08 u` delta)**.
  - Pitched shore-exit surface swimming (`SetAngle X -15` in `s_phys_water_plunge_bob_arrow`): 240 Hz `GetPos: X` converged to **`3607.54` (`0.15 u` vs 60 Hz `3607.39`)**, and the full `1,557.0 u` plunge + dive + underwater shot trajectory passes all 6 rates (`60..240 Hz` + `VRR`) with `0.21–1.37 u` end drift (`< 0.09%`).
- **Standalone `Oblivion64.exe` Repro Steps (`G-87`, verified on Level-1 New Game + Fortify buffs and `weye` saves on unobstructed sandy beach):**
  - **(a) Warp into open water in 1st-person, normalize stats, & swim hands-free onto the open beach:** Stay in **1st-person view (`R` if in 3rd-person)** so camera sits clear facing the unobstructed beach (`285°` = `4.9742` rad). Open `` ` ``, paste Block 1, wait `~1.5 s` (`close ` `` ` `` ` if outdoors`), paste Block 2 (`HoldKey 17`), watch `~2.4 s`, then paste Block 3:
  - **(b) Console commands (`Ctrl+V`):**
    ```text
    stopquest Tutorials
    stopquest MQ01
    tgm
    player.PositionWorld 3650 64600 -25 4.9742 Tamriel
    fw 00038EEE 1
    set gamehour to 12
    ```
    Wait `~1.5 s` (`close ` `` ` `` ` if outdoors`), reopen `` ` ``, and paste *(for vertical hands-off settle, use `player.SetPos X 3650 / Y 64600 / Z -20` & `Angle X 0` without `HoldKey 17`)*:
    ```text
    player.SetAngle Z 285
    player.SetAngle X -15
    player.ForceAV Speed 40
    player.ForceAV Athletics 0
    SetGS fMoveRunMult 1.0
    SetGS fMoveRunAthleticsMult 0.0
    SetGS fMoveNoWeaponMult 1.0
    SetGS fMoveEncumEffect 0.0
    SetGS fMoveEncumEffectNoWea 0.0
    SetGS fMoveSneakMult 1.0
    HoldKey 17
    ```
    Close `` ` ``, swim hands-free for `~2.4 s`, then reopen `` ` `` and paste:
    ```text
    ReleaseKey 17
    player.GetPos X
    player.GetPos Y
    ```
  - **(c) Before (`240 Hz`) vs. After (`240 Hz` / `60 Hz`):** **Before:** settles 4x slower (`Z = -23.87 u` at `1.47 s` vs. `-33.09 u` Retail `60 Hz`) and drifts `~18–20 u` farther west (`3478.90, 64666.76` Level-1 / `3463.71, 64674.42` `weye`, `Z = -58..-64`). **After:** settles promptly (`-33.19 u` at surface) and reaches `(3498.40, 64671.36)` Level-1 / `(3481.58, 64678.79)` `weye`, matching `60 Hz` (`3498.84, 64676.45`; `0.15 u` parity in `s_phys_water_plunge_bob_arrow`).
- **Guarding QA Scenarios:** `s_water_swim_horse`, `s_phys_water_plunge_bob_arrow`

![Bug G-87 Water Surface Settle & Dive Plot](../issues/G-87/plot_water_surface_settle_dive.png)
![Bug G-87 Water Surface Settle Triptych](../issues/G-87/triptych_water_surface_settle_240hz.png)
![Bug G-87 Water Surface Settle Blink GIF](../issues/G-87/blink_water_surface_settle_240hz.gif)

---

### Bug A-4 ([`G-88`](../issues/G-88/README.md)) — Pushing Past NPCs in Corridors/Doorways Slows Down by ~30–42% Above 100 FPS & Under VRR (& `fRotMod` Decays 4x Faster)
- **Classification:** **Game Issue** (`BSHavok` Character Interaction & Rotation Modifier — Tier A, Commit `f9696bb`, `src/BSHavok/bhkCharacterController.cpp:1612-1620, 1808-1818`)
- **What the player sees:** Walking or running into a peaceful NPC blocking a hallway, bridge, or tavern doorway pushes the NPC **30% slower at 120–144 FPS**, **42% slower at 240 FPS**, and **19% slower under VRR**, with a sharp step-drop occurring right across the **100 FPS (`dt = 0.01s`)** boundary (`60 Hz` and `90 Hz` push at full speed, `120+ Hz` feels sluggish/stuck). Additionally, `ApplyRotationModifier` decayed `fRotMod` by fixed `0.05f` per frame (4x faster at 240 FPS).
- **Root cause:** `bhkCharacterController::characterInteractionCallback` called `pcc->SetVelocityModifier(mod, 0.01f)` (`10 ms` fixed timer). Inside `SetVelocityModifier`, `VelocityMod = mod / afTime` is only accepted when `nvm.lengthSquared3() > VelocityMod.lengthSquared3()`. At 60 Hz (`16.67 ms`) and 90 Hz (`11.11 ms`), `fVelocityTime` (`10 ms`) expires at the end of every frame, zeroing `VelocityMod` so the next frame's push is accepted at `100%` strength. Above **100 FPS** (`dt < 10 ms`, e.g. `8.33 ms` at 120 Hz or `4.17 ms` at 240 Hz), `fVelocityTime` remains `> 0` across 2–3 frames, rejecting new `SetVelocityModifier` refreshes and applying only the decaying leftover fraction `(0.01 - k*dt) / 0.01`.
- **Runtime proof (`s_phys_ballistic_arrow_drop_push_cam` — `0.90s` head-on push of peaceful Aelwin Merowald `00185fe1`):**
  - Baseline (`build_id=96`) NPC distance pushed: **212.27 u (60 Hz) / 211.27 u (90 Hz) -> drops sharply to 148.52 u (120 Hz) / 145.76 u (144 Hz) / 123.05 u (240 Hz) / 172.25 u (VRR)** (`max_pos_drift = 89.11 u`, **FAIL**).
  - Fixed (`build_id=102`) NPC distance pushed: **212.27 u (60 Hz) / 211.27 u (90 Hz) / 210.72 u (120 Hz) / 210.79 u (144 Hz) / 209.90 u (240 Hz) / 212.73 u (VRR)** — **PASS across all 6 rates including VRR!**
- **Standalone `Oblivion64.exe` Repro Steps (`G-88`, verified on Level-1 New Game + Fortify buffs and `weye` saves):**
  - **(a) Warp to dry Talos Bridge, spawn Aelwin (`00185fe1`) ahead, & push hands-free for `1.5 s`:** Open `` ` ``, paste Block 1, wait `~1.5 s` (`close ` `` ` `` ` if outdoors`), paste Block 2, let push run `~1.5 s`, then paste Block 3:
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
    Close `` ` `` for `~1.5 s`, then reopen `` ` `` and paste:
    ```text
    ReleaseKey 17
    prid 00185fe1
    GetPos X
    ```
  - **(c) Before (`240 Hz`, `>100 FPS` & VRR) vs. After (`240 Hz` / `60 Hz`):** **Before:** Aelwin moves `~34–45%` shorter (`6699.69–6704.20`, `~21–25 u` in `1.5 s`; `123.05 u` vs. `212.27 u` in `s_phys_ballistic_arrow_drop_push_cam`). **After:** pushes smoothly matching `60 Hz` (`6686.43–6686.48` vs. `6685.90` at `60 Hz`, `~38.6 u` pushed; `209.90 u`).
- **Guarding QA Scenarios:** `s_phys_ballistic_arrow_drop_push_cam`

![Bug G-88 Actor Pushing Trajectory & Step-Drop Chart](../issues/G-88/plot_actor_pushing_distance.png)
![Bug G-88 Actor Pushing Talos Bridge Triptych](../issues/G-88/triptych_actor_push_240hz.png)
![Bug G-88 Actor Pushing Talos Bridge Blink GIF](../issues/G-88/blink_actor_push_240hz.gif)

---

### Bug A-9 ([`G-93`](../issues/G-93/README.md)) — High-FPS Midair Landing Hover-Ooze (`0.7–1.05s` Air Cushion) & Walkable Uphill/Downhill Slope Speed Drift
- **Classification:** **Game Issue** (`BSHavok` Character Landing & OnGround Slope Integration — Tier A, Commit `f9696bb`, `src/BSHavok/bhkCharacterController.h/.cpp:2830-2965`, `src/Oblivion/AI/MiddleHighProcess.cpp:3178`, `src/BSHavok/bhkCharacterStateOnGround.cpp:74-98`)
- **What the player sees:**
  1. **Midair landing hover-ooze:** At 120–240 FPS, landing from any jump or drop off a ledge slams on invisible brakes **`~6–8.7 u` (`~12 cm`) in midair above the floor** and slowly oozes down over **`0.7–1.05 seconds`** before the camera and feet finally settle onto the ground.
  2. **Walkable slope speed drift:** Running or riding a horse up a `25–35°` hill or ramp climbs noticeably **faster at 240 FPS than at 60 FPS** (`+11.63 u` drift over a `1.5s` climb; correspondingly slower going downhill).
- **Root cause:**
  1. `hkCharacterProxy::refreshManifold` (`hkCharacterProxy.cpp:378-380`) queries `m_shapePhantom->getClosestPoints` up to `1.25 m` (`~8.75 Ni u`), setting `SUPPORT2` (`0x200`) and switching `HK_CHARACTER_IN_AIR -> HK_CHARACTER_ON_GROUND` while `bsupported == false` (still airborne). At 60 Hz, that transition frame integrates `OutVelocity(2)` across a full `1/60s` (`16.67 ms`) step to reach the floor; at 240 Hz it only integrates `1/240s` (`4.17 ms`), and on the next frame `if (bStill && GetState() != 2) OutVelocity(2) = 0.0f` zeroes falling velocity `6–8.7 u` in midair. Carrying a bounded `fHighFpsLandingTime = 1/60s - dt` window across unsupported `SUPPORT2` transition substeps (cleared immediately on true floor contact, `SetPosition`, or `SetLinearVelocity`) eliminates the midair hover-ooze without disturbing `> 47°` steep-embankment `SUPPORT2` parking.
  2. In `bhkCharacterStateOnGround::Update`, `calculateMovement` (`m_gain = 1.0f`) outputs slope-tangent velocity `(V cos θ, 0, V sin θ)`, but line 80 overwrites `OutVelocity(2) = muInput.m_currentVelocity(2)` (`V_prev sin θ`) and adds `g * dt`. Projecting back onto the slope plane in `hkSimplexSolverSolve` yields steady-state speed `V_steady(dt) = V - |g| * (sin θ / cos^2 θ) * dt`. Preserving `fGravStep = 1/60s` on walkable slopes (`bMovingInput && bTrulySupported && fabsf(fSlopeDesiredVelZ) > 1e-3f`) above 60 Hz restores exact 60 Hz uphill/downhill speed.
- **Runtime proof (`s_phys_hover_ooze_landing`, `s_phys_slope_uphill_drift`, `s_phys_jump_slope_fall_damage`, `s_phys_mounted_horse_gallop_turn_jump_slope`):**
  - `Z = 1950 -> 1023.90` fall onto Talos Bridge (`s_phys_jump_slope_fall_damage` / `s_phys_hover_ooze_landing`): Baseline 240 Hz braked in midair at `Z = 1032.56 u` (`1.04 s` hover, `dZ = +8.41 u` at `1.5 s`); Fixed 240 Hz touches down cleanly onto **`Z = 1023.90 u` (`0.00 u` touchdown error, `153,652 px` improvement vs Before)**.
  - Unobstructed Weye hillside foot climb (`s_phys_slope_uphill_drift`, `4.0 s` climb at `Speed 40, Athletics 0`, `f03174`): Retail `60 Hz` (`R#7741`), Base `60 Hz` (`V#7742`), and PR `#92` `60 Hz` (`V#7744`) all finish at **`(1953.33, 64911.66, 431.18)`**; Base `240 Hz BEFORE` (`V#7743`) overshoots uphill to **`(1935.25, 64901.94, 444.39)`** (**`+18.08 u` X / `+13.21 u` Z**); PR `#92` `240 Hz AFTER` (`V#7745`) eliminates **`93.1%` X / `95.6%` Z drift**, landing at **`(1952.08, 64912.05, 431.76)`** (`+1.25 u` X / `+0.58 u` Z, `210,570 px` visual shift vs BEFORE).
  - Mounted horse `28–32°` hill climb (`s_phys_mounted_horse_gallop_turn_jump_slope`): Baseline drift climbed monotonically **`4.12 u` (90 Hz) -> `7.60 u` (120 Hz, FAIL) -> `9.34 u` (144 Hz, FAIL) -> `11.63 u` (240 Hz, FAIL)**; Fixed converged to **`0.39 / 1.45 / 1.09 / 1.27 / 1.14 u` (PASS across all 6 rates + VRR, ~9x reduction)**.
- **Standalone `Oblivion64.exe` Repro Steps (verified on Level-1 New Game + Fortify buffs and `weye` saves):**
  1. **Midair landing hover-ooze (`G-93a`):**
     - **(a) Warp onto dry sunlit Talos Bridge flagstones, drop from `Z = 1950`, & observe landing:** Open `` ` ``, paste Block 1, wait `~1.5 s` (`close ` `` ` `` ` if outdoors`), then paste Block 2 (`optionally paste Block 3 after ~1.75 s for live GetPos Z`):
     - **(b) Console commands (`Ctrl+V`):**
       ```text
       stopquest Tutorials
       stopquest MQ01
       tgm
       player.PositionWorld 6140 63424 1030 4.7124 Tamriel
       fw 00038EEE 1
       set gamehour to 12
       ```
       Wait `~1.5 s` (`close ` `` ` `` ` if outdoors`), reopen `` ` ``, paste, and close `` ` `` hands-off:
       ```text
       player.SetPos Z 1950
       player.SetAngle Z 270
       ```
       *(Optional after `~1.75 s` free-fall:)*
       ```text
       player.GetPos Z
       player.GetPos X
       ```
     - **(c) Before (`240 Hz`) vs. After (`240 Hz` / `60 Hz`):** **Before:** stops `~6–8.7 u` midair (`Z = 1029.48` at `1.75 s`; `Z = 1032.56` in `s_phys_hover_ooze_landing`) and oozes down for `~1.04 s`. **After:** drops cleanly onto `1023.90` at `1.75 s` (`240 Hz` & `60 Hz`) with `0.00 s` hover.
  2. **Walkable uphill slope drift (`G-93b` — wide-open Weye grassy hillside, zero walls/piers/rocks):**
     - **(a) Warp to bottom of unobstructed Weye hillside, normalize stats, & climb `4 s` hands-free:** Toggle **3rd-person (`R` if in 1st-person)**. Open `` ` ``, paste Block 1, wait `~2 s` (`close ` `` ` `` ` if outdoors`), paste Block 2, let climb run `~4 s`, then paste Block 3:
     - **(b) Console commands (`Ctrl+V`):**
       ```text
       stopquest Tutorials
       stopquest MQ01
       tgm
       player.ForceAV Speed 40
       player.ForceAV Athletics 0
       SetGS fMoveNoWeaponMult 1.0
       SetGS fMoveRunMult 1.5
       SetGS fMoveRunAthleticsMult 0.0
       SetGS fMoveEncumEffect 0.0
       SetGS fMoveEncumEffectNoWea 0.0
       SetGS fMoveSneakMult 1.0
       player.PositionWorld 2280 64900 175 4.7124 Tamriel
       fw 00038EEE 1
       set gamehour to 12
       ```
       Wait `~2 s` (`close ` `` ` `` ` if outdoors`), reopen `` ` ``, and paste:
       ```text
       player.SetAngle Z 270
       player.SetAngle X 8
       HoldKey 17
       ```
       Let your character climb hands-free for `~4 s` toward Weye cottage, then reopen `` ` `` and paste:
       ```text
       ReleaseKey 17
       player.GetPos X
       player.GetPos Z
       ```
     - **(c) Before (`240 Hz`) vs. After (`240 Hz` / `60 Hz`):** **Before:** overshoots uphill (`1935.25, Z=444.39` lockstep `V#7743`; `1915.74–1916.15, Z=453.34–453.49` live). **After:** restores `60 Hz` slope speed (`1952.08, Z=431.76` lockstep `V#7745` vs. `1953.33, Z=431.18`; `1933.90–1934.26, Z=440.79–441.00` live vs. `1932.51, Z=441.80`).
- **Guarding QA Scenarios:** `s_phys_hover_ooze_landing`, `s_phys_slope_uphill_drift`, `s_phys_jump_slope_fall_damage`, `s_phys_mounted_horse_gallop_turn_jump_slope`

![Bug G-93 Midair Landing Hover-Ooze Triptych](../issues/G-93/triptych_hover_ooze_240hz.png)
![Bug G-93 Midair Landing Hover-Ooze Blink GIF](../issues/G-93/blink_hover_ooze_240hz.gif)
![Bug G-93 Uphill Slope Drift Triptych](../issues/G-93/triptych_slope_uphill_240hz.png)
![Bug G-93 Uphill Slope Drift Blink GIF](../issues/G-93/blink_slope_uphill_240hz.gif)
![Bug G-93 Midair Landing Hover-Ooze & Walkable Slope Drift](../issues/G-93/plot_landing_hover_ooze_and_slope.png)

---

### Bug A-2 ([`G-86`](../issues/G-86/README.md)) — Long-Range Arrow & Ballistic Projectile Drop Drift (`bhkCharacterStateProjectile`)
- **Classification:** **Game Issue** (`BSHavok` Projectile Character Controller — Tier A, Commit `f9696bb`, `src/BSHavok/bhkCharacterController.cpp:2854-2874`, `src/BSHavok/bhkCharacterStateProjectile.cpp:78-87, 109-113`)
- **What the player sees:** Over long high-arc bow shots (`~18.76 s` flight across `~7,288 u`), arrows drop `~18.1 u` lower vertically (`~4.85 u` shorter horizontal reach at `-75.0°` descent) at 240 FPS than at 60 FPS, missing the target beam completely (and guided/acrobatics projectile gain `0 < m_gain < 1` steers ~4x faster).
- **Root cause:** `bhkCharacterStateProjectile::Update` skips gravity on Frame 1 (`fVelocityX < -1e8f`), integrating `z(T) = v_{z0}*T + 0.5*g*T*(T - dt)`. PR #47 compensated `HK_CHARACTER_IN_AIR` (`!bStateOnly`) but missed the `bStateOnly` (`QProjectile()`) branch in `bhkCharacterController::Move`. Pre-shifting `rVelocity(2)` by `-0.5f * fGravZ * fGravity * (1/60 - dt)` during `MoveAsProjectile(dt)` above `fWaterHeight` and restoring `rVelocity(2)` afterward algebraically matches the 60 Hz ballistic parabola at all framerates while preserving exact velocity for impact/drag.
- **Runtime proof (`s_phys_arrow_long_drop`, `Base #107` -> `PR #92 #108` & `s_phys_ballistic_arrow_drop_push_cam`):**
  - High-arc `7,288 u` (`T ~ 18.76 s`, `Angle X -75.0`) full-draw bow shot onto a 100% static `TargetHeavy01` (`00000CED`) archery frame at `(4300, 63424, 1024)` (`s_phys_arrow_long_drop` `f05468`): Retail 60 Hz (`R#7717`) and PR #92 60 Hz (`V#7720`) stick cleanly into the center of the top wooden beam (`0 px` ROI diff) above `y = 272`; Base 240 Hz (`V#7718`) loses `~18.1 u` elevation (`~4.85 u` shorter reach), **misses the entire top beam completely** (`0` arrow pixels above `y = 272`, `989 px` diff vs `R#7717`), and drops onto the bridge cobblestones inside the window below `y = 272`; PR #92 240 Hz (`V#7719`) restores the shot back onto the center of the top beam at exact 60 Hz parity (`x_mean = 328.96 vs 328.93 px` — `0.03 px` lateral delta vs `V#7720`, `841 px` restoration vs `V#7718`). Interactive standalone `Oblivion64.exe` (`Display:iMaxFPS=240`, real `SDL2.dll`, no `--shim`) confirms the same binary miss on `#107` (`g86_standalone_107`) vs center-beam hit on `#108` (`g86_standalone_108`), and unshimmed `tier0` (`V#7721`) spawns `00000CED` cleanly inside `ICTalosBridge03`.
  - `s_phys_ballistic_arrow_drop_push_cam` (`f05220`): PR #92 `#108` (`V#7581`) reduces Retail drift from `105,198 px` (`V#7577`) to `49,123 px`, while `660 u` ballistic bow shots (`SetAngle X -3.6`) hit persistent NPC `000281b2` identically across all 6 rates (`GetAV Health = 4995.78 / 4995.81 / 4995.74 / 4995.79 / 4995.76 / 4995.76 HP` from `5000.0 HP`).
- **Standalone `Oblivion64.exe` Repro Steps (`G-86`, verified on Level-1 New Game and `weye` saves; streamlined 2-paste setup + 1 inspect paste):**
  - **(a) Equip bow (`tgm` OFF), place target at `X = 4300`, aim `-75.0°` from `X = 11649`, & fire full-draw shot:** Ensure 1st-person view (`R` if in 3rd-person) and `tgm` OFF. Open `` ` ``, paste Block 1, wait `~1.5 s` (`close ` `` ` `` ` if outdoors`), paste Block 2, draw/release LMB (`>= 2.5 s`), wait `~20.5 s`, then paste Block 3:
  - **(b) Console commands (`Ctrl+V`) & action:**
    ```text
    stopquest Tutorials
    stopquest MQ01
    tai
    player.additem 000733d9 1
    player.additem 00017829 30
    player.equipitem 000733d9
    player.equipitem 00017829
    player.SetAV Marksman 0
    player.SetAV Luck 0
    player.PositionWorld 4300 63424 1024 4.7124 Tamriel
    fw 00038EEE 1
    set gamehour to 12
    ```
    Wait `~1.5 s` (`close ` `` ` `` ` if outdoors`), reopen `` ` ``, and paste:
    ```text
    player.SetPos X 4300
    player.SetPos Y 63424
    player.SetPos Z 1024
    player.SetAngle Z 0
    player.SetAngle X 0
    player.placeatme 00000CED 1 0 0
    player.SetPos X 11649
    player.SetPos Y 63424
    player.SetPos Z 1024
    player.SetAngle Z 270
    player.SetAngle X -75.0
    ```
    Close `` ` `` and wait `~1.5 s` for `"Loading area..."`. Raise Steel Bow (`press F once ONLY if sheathed`), hold **Left Mouse Button for `>= 2.5 s`** without moving mouse, release, wait `~20.5 s`, then reopen `` ` `` and paste:
    ```text
    player.SetPos X 4354
    player.SetPos Y 63424
    player.SetPos Z 1024
    player.SetAngle Z 270
    player.SetAngle X 22
    ```
  - **(c) Before (`240 Hz`) vs. After (`240 Hz` / `60 Hz`):** **Before:** arrow drops short/low underneath the top wooden beam (`steel arrowhead dangling in empty air beneath beam`). **After:** Iron Arrow impales squarely into the top face of the upper wooden beam (`Iron Arrow` prompt active; `0 px` `60 Hz` diff vs. `R#7717` in `s_phys_arrow_long_drop`).
- **Guarding QA Scenarios:** `s_phys_arrow_long_drop`, `s_phys_ballistic_arrow_drop_push_cam`, `s_bow_staves`, `s_phys_water_plunge_bob_arrow`

![Bug A-2 Long-Range Arrow Drop Triptych](../issues/G-86/triptych_arrow_long_drop_240hz.png)
![Bug A-2 Long-Range Arrow Drop Blink GIF](../issues/G-86/blink_arrow_long_drop_240hz.gif)

---

### Bug A-5 ([`G-89`](../issues/G-89/README.md)) — Character Stillness Deadzone Freezes Slow Creep Movement Up to `2.4 u/s` at 240 FPS
- **Classification:** **Game Issue** (`BSHavok` Character Stillness Gate — Tier A, Commit `f9696bb`, `src/BSHavok/bhkCharacterController.cpp:2713-2722`)
- **What the player sees:** Light analog-stick tilt or heavy over-encumbrance creeping between `0.6 u/s` and `2.4 u/s` freezes the character completely in place at 240 FPS (`4.8 u/s` at 480 FPS).
- **Root cause:** `CloseTo(Displacement, NiPoint3::ZERO, 0.0099999998f)` tested per-frame displacement `v * dt < 0.01 u` against an unscaled 60 Hz distance constant (`0.01 u / (1/60s) = 0.6 u/s`). Scaling the tolerance by `ftotalTime / (1/60s)` above 60 Hz preserves the exact `0.6 u/s` velocity deadzone at all framerates.
- **Runtime proof (`s_phys_slow_creep_stillness`, `Base #107` -> `PR #92 #108`, `f03640`):** Over `18.4 s` at `1.5–1.8 u/s`, `60 Hz` (`V#7542`/`V#7544`) walks `dX = -33.33 u`; Base `240 Hz` (`V#7543`) freezes at `dX = -4.99 u` (`156,389 px` vs Retail `R#7522`), while PR #92 `240 Hz` (`V#7547`) restores **`dX = -33.98 u`** (`48,253 px` vs Retail, `155,594 px` improvement vs BEFORE).
- **Standalone `Oblivion64.exe` Repro Steps (`G-89`, verified on Level-1 New Game + Fortify buffs and `weye` saves; zero manual walk guesswork):**
  - **(a) Warp onto dry Talos Bridge in 3rd-person, normalize to `1.5 u/s` creep, & measure `3 s` walk:** Switch to **3rd-person (`R` if in 1st-person)**. Open `` ` ``, paste Block 1, wait `~1.5 s` (`close ` `` ` `` ` if outdoors`), paste Block 2 (`hands-free 1.5 u/s HoldKey 17`), watch `~3 s`, then paste Block 3:
  - **(b) Console commands (`Ctrl+V`):**
    ```text
    stopquest Tutorials
    stopquest MQ01
    tgm
    player.PositionWorld 6500 63424 1030 4.7124 Tamriel
    fw 00038EEE 1
    set gamehour to 12
    ```
    Wait `~1.5 s` (`close ` `` ` `` ` if outdoors`), reopen `` ` ``, and paste:
    ```text
    player.SetPos X 6500
    player.SetPos Y 63424
    player.SetAngle Z 270
    player.SetAngle X 55
    player.ForceAV Speed 40
    player.ForceAV Athletics 0
    SetGS fMoveCharWalkMin 1.5
    SetGS fMoveCharWalkMax 1.5
    SetGS fMoveNoWeaponMult 1.0
    SetGS fMoveRunMult 1.0
    SetGS fMoveRunAthleticsMult 0.0
    SetGS fMoveEncumEffect 0.0
    SetGS fMoveEncumEffectNoWea 0.0
    SetGS fMoveSneakMult 1.0
    player.GetPos X
    HoldKey 17
    ```
    Close `` ` `` and watch the cobblestone seams for `~3 s` hands-free, then reopen `` ` `` and paste:
    ```text
    ReleaseKey 17
    player.GetPos X
    ```
  - **(c) Before (`240 Hz`) vs. After (`240 Hz` / `60 Hz`):** **Before:** dead-frozen (`6500.00 -> 6499.91–6500.00` in `3 s`; `dX = -4.99 u` over `18.4 s`). **After:** creeps smoothly (`6500.00 -> 6494.62` at `240 Hz` vs. `6494.52` at `60 Hz` in `3 s`; `dX = -33.98 u` over `18.4 s`).
- **Guarding QA Scenarios:** `s_phys_slow_creep_stillness`, `s_walk`, `s_g54_warehouse_moveto_probe`, `s_unlocked_fps_240hz_simulation_parity`

![Bug A-5 Slow Creep Stillness Triptych](../issues/G-89/triptych_slow_creep_240hz.png)
![Bug A-5 Slow Creep Stillness Blink GIF](../issues/G-89/blink_slow_creep_240hz.gif)

---

### Bug A-6 ([`G-90`](../issues/G-90/README.md)) — Ragdoll Knockdown Impulses Drop to Zero on 3/4 Frames at 240 FPS & Blend Rigid-Body Velocity Collapses Under `bPhysicsInterpolation=0`
- **Classification:** **Game Issue** (`BSHavok` Ragdoll / Blend Collision Sync — Tier A, Commit `bbf74f5`, `src/BSHavok/bhkBlendController.cpp:373-385`, `src/BSHavok/bhkBlendCollisionObject.cpp:486-501`)
- **What the player sees:**
  1. Fatigue collapse, paralysis, or melee knockdown (`DoKnockDown`) on weapon-bearing actors sees `bhkWorld::fDeltaTime == 0.0f` on **75% of frames at 240 FPS** (`bPhysicsInterpolation=1`) or **50% of frames** (`bPhysicsInterpolation=0`), zeroing the `0x1600` weapon force and misaligning knockdown collapse.
  2. Under `bPhysicsInterpolation=0` at >120 FPS, animated blend ragdoll bones fall back to `finvDelta = 1.0f` (120x collapse) on non-stepping frames right before the next Havok step.
- **Root cause:** `bhkBlendController::DoKnockDown` passed `bhkWorld::fDeltaTime` (`0.0f` on non-stepping render frames!) to `ApplyForce`, and `bhkBlendCollisionObject::hktoNiTransform` fell back to `finvDelta = 1.0f` whenever `fdelta == 0.0f && !bFixedStepInterp`. Passing `bhkWorld::QFixedStep()` in `DoKnockDown` and `1.0f / (bhkWorld::QFixedStep() * 0.5f)` for sub-60 Hz zero-step blend frames restores consistent knockdown physics.
- **Runtime proof (`s_phys_knockdown_ragdoll`, `main #103` -> `PR #99 #109`, `f02503` visual collapse & `f02470` peak throw):** On a deterministic `forceav fatigue -50` knockdown of a sword-bearing Bandit (`0003DC47` + `00000C0C`), `main 240 Hz` (`V#7531` `interp=1` & `V#7532` `interp=0`) flings the NPC violently midair (`(-0.63, -24.81)` / `(-9.15, -25.95)`, **`27,139 px`** vs Retail `R#7527` at `f02503`, `46,930 px` at `f02470`). `PR #99 #109` (`V#7534` / `V#7535`) restores clean in-place knee collapse (`(3.41, -22.97)` / `(3.47, -22.93)`, **`12,226 px`** vs Retail & **`27,634 px`** shift vs BEFORE at `f02503`; `12,278 px` vs Retail at `f02470`). *(Note: `s_combat_knockback_ragdoll_block`'s earlier `27.33 u -> 0.08 u` Phase-3 metric reflected live combat RNG swing rolls rather than deterministic `DoKnockDown` parity; `s_phys_knockdown_ragdoll` isolates `DoKnockDown` cleanly without RNG.)*
- **Standalone `Oblivion64.exe` Repro Steps (`G-90`, verified on Level-1 New Game and `weye` saves under default `bPhysicsInterpolation=1` as well as `=0`; zero mouse clicking required):**
  - **(a) Warp to sunlit Talos Bridge, spawn/aggro armed Aelwin (`00185fe1`), & trigger `DoKnockDown`:** Toggle **1st-person (`R` if in 3rd-person)**, paste Block 1, wait `~1.5 s` (`close ` `` ` `` ` if outdoors`), paste Block 2 & close `` ` `` for `~1 s` so he draws his sword, then paste Block 3:
  - **(b) Console commands (`Ctrl+V`):**
    ```text
    stopquest Tutorials
    stopquest MQ01
    tgm
    player.PositionWorld 6200 63424 1024 4.7124 Tamriel
    fw 00038EEE 1
    set gamehour to 12
    ```
    Wait `~1.5 s` (`close ` `` ` `` ` if outdoors`), reopen `` ` ``, and paste:
    ```text
    player.SetPos X 6200
    player.SetPos Y 63424
    player.SetPos Z 1024
    player.SetAngle Z 270
    player.SetAngle X 0
    prid 00185fe1
    enable
    SetRestrained 0
    moveto player
    SetPos X 6060
    SetPos Y 63424
    SetPos Z 1024
    SetAngle Z 90
    additem 00000C0C 1
    equipitem 00000C0C
    forceav health 5000
    startcombat player
    ```
    Close `` ` `` for `~1 s` so Aelwin draws his Iron Longsword, then reopen `` ` ``, paste Block 3, and close `` ` `` right away:
    ```text
    prid 00185fe1
    forceav fatigue -50
    ```
  - **(c) Before (`240 Hz`, `interp=1` or `=0`) vs. After (`240 Hz` / `60 Hz`):** **Before:** Aelwin violently flings high midair (`27,139 px` vs. `R#7527`). **After:** collapses straight onto his knees in place.
- **Guarding QA Scenarios:** `s_phys_knockdown_ragdoll`, `s_combat_knockback_ragdoll_block`, `s_phys_traps_dps_pushback_ragdoll`

![Bug A-6 Knockdown Ragdoll Triptych](../issues/G-90/triptych_knockdown_ragdoll_240hz.png)
![Bug A-6 Knockdown Ragdoll Blink GIF](../issues/G-90/blink_knockdown_ragdoll_240hz.gif)

---

### Bug A-7 ([`G-91`](../issues/G-91/README.md)) — Flying Creature Acceleration, Steering Gain & Landing Impulse (`bhkCharacterStateFlying` — Omitted From PR #92)
- **Classification:** **Game Issue** (`BSHavok` Flying State — Staged in `wt_high_fps_physics` @ `f9696bb`, **omitted from `new-coke/viblivion#92`**)
- **Scope note:** Vanilla `Oblivion.esm` has **0 runtime callers** entering `HK_CHARACTER_FLYING` (even winged vanilla creatures use ground/air states), so `bhkCharacterStateFlying.cpp` was intentionally excluded from `fix/havok-fps-unlock-gates` (`new-coke/viblivion#92`) rather than shipping untested code without runtime proof.
- **Guarding QA Scenarios:** `s_exotic_creatures_weapons` (60 Hz parity), static algebraic verification only.

---

### Bug A-8 ([`G-92`](../issues/G-92/README.md)) — Quadratic Wind Catch-Up Gusts & Stiff Sub-60 Hz Grab / Telekinesis Spring (`bhkWindListener` & `hkMouseSpringAction`)
- **Classification:** **Game Issue** (`BSHavok` Wind Listener & Havok MouseSpring — Tier A, Commit `bbf74f5`, `src/BSHavok/bhkWindListener.cpp:38-45`, `src/Havok/sdk/include/physics/hkutilities/mousespring/hkMouseSpringAction.cpp:121-168`)
- **What the player sees:**
  1. Under `bPhysicsInterpolation=1`, whenever a frame hitch triggers `N >= 2` Havok catch-up substeps (`afTime = N/60s`), `bhkWindListener` multiplied wind force by `N + 1` *on top of* `applyForce(afTime, ...)`, causing a sudden quadratic `N*(N+1)` wind spike on hanging signs and ragdolls.
  2. Under `bPhysicsInterpolation=0` above 120 FPS (when Havok steps at `dt = 1/120s`), Z-key object grabbing and Telekinesis (`hkMouseSpringAction`) applied unscaled per-step `m_objectDamping`, `m_springElasticity * invDt`, and `m_springDamping`, making grabbed clutter sag noticeably lower and over-damp compared to 60 Hz / `bPhysicsInterpolation=1`.
- **Runtime proof (`s_phys_zgrab_spring_stiffness`, `main #103` -> `PR #99 #109`, `f02990`):** Lifting an Iron Cuirass (`0001C6D1`) via `Z`-grab under `bPhysicsInterpolation=0` at 240 FPS sags sharply on `main #103` (`V#7539`, **`5,372 px`** vs Retail `R#7523`, `5,317 px` vs 60 Hz `V#7537`), while `PR #99 #109` (`V#7545`) lifts cleanly back to Retail/60 Hz parity (**`2,653 px`** vs Retail, **`5,116 px`** vs BEFORE, and **`0 px`** diff vs `bPhysicsInterpolation=1` `V#7541`). *(Note: A live `iMaxFPS=12` / `5`-substep thunderstorm `fw 00038EF2 1` check outside `WeyeExterior` on `signwawnetinn.nif` — confirmed `iFlags = 1` `WIND` in `Oblivion - Meshes.bsa` — showed no observable quadratic sign blow-out between `main #103` and `PR #99 #109`, leaving `bhkWindListener`'s `fscale = 1.0f` fix algebraically verified.)*
- **Standalone `Oblivion64.exe` Repro Steps (`G-92`, verified on Level-1 New Game and `weye` saves with `[HAVOK] bPhysicsInterpolation=0`):**
  - **(a) Warp onto dry sunlit Talos Bridge, drop Iron Cuirass (`0001C6D1`), & lift via `Z`-grab:** Ensure `bPhysicsInterpolation=0` under `[HAVOK]`. Open `` ` ``, paste Block 1, wait `~1.5 s` (`close ` `` ` `` ` if outdoors`), paste Block 2, close `` ` ``, hold `Z` and pitch upward `~2–3 s`:
  - **(b) Console commands (`Ctrl+V`) & action:**
    ```text
    stopquest Tutorials
    stopquest MQ01
    tai
    tgm
    player.PositionWorld 6200 63424 1024 4.7124 Tamriel
    fw 00038EEE 1
    set gamehour to 12
    ```
    Wait `~1.5 s` (`close ` `` ` `` ` if outdoors`), reopen `` ` ``, paste, and close `` ` ``:
    ```text
    player.placeatme 0001C6D1 1 75 0
    player.SetAngle X 55
    ```
    Wait `~0.5 s` to settle, hold `Z` (Grab) dead-center on the Iron Cuirass, pitch upward (`~2–3 s`), then release `Z`.
  - **(c) Before (`240 Hz, bPhysicsInterpolation=0`) vs. After (`240 Hz` / `60 Hz` / `bPhysicsInterpolation=1`):** **Before:** Iron Cuirass sags lower while lifting (`5,372 px` vs. `R#7523`, `5,317 px` vs. `60 Hz`). **After:** lifts smoothly at exact `60 Hz` height (`0 px` diff vs. `bPhysicsInterpolation=1`).
- **Guarding QA Scenarios:** `s_phys_zgrab_spring_stiffness`, `s_havok_alchemy_traps`, `s_wave4_traps_hinges_oblivion_shaders`

![Bug A-8 Z-Grab Spring Stiffness Triptych](../issues/G-92/triptych_zgrab_spring_240hz.png)
![Bug A-8 Z-Grab Spring Stiffness Blink GIF](../issues/G-92/blink_zgrab_spring_240hz.gif)

---

### Bugs B-1 ([`G-94`](../issues/G-94/README.md)), B-2 ([`G-95`](../issues/G-95/README.md)) & B-3 ([`G-96`](../issues/G-96/README.md)) — 3rd-Person Turn Animation Scale, Camera/Horse-Pitch Euler Lerps, NPC Head/Eye Tracking & Frustum Cache
- **Classification:** **Game Issue** (Tier B Gameplay / Camera / FaceGen / Render Smoothing — Commits `3abaeb8` / `1d5173b` `new-coke/viblivion#100` & `6259d1d` / `98983d9` `new-coke/viblivion#101`)
  - **B-1 ([`G-94`](../issues/G-94/README.md), `src/Oblivion/AI/PlayerCharacter.cpp:5167-5170`):** `fPCTurnScale = fabs(turn) / (fMouseSensitivity * 24.0)` divided per-frame yaw delta `turn` by a 60 Hz constant without scaling by `(1/60) / afDelta`, making 3rd-person turn-in-place footwork 4x slower at 240 FPS. Verified on shadow-clean `tmp_main_pr88` vs `tmp_main_pr88_pr5` (`g94_v7_*`, continuous sheathed turn `dx=32` @ 60 Hz vs `dx=8` @ 240 Hz, `tm`, `Angle X 5`): `60 Hz` and `240 Hz After` match stride-pose-for-stride-pose across all 22 capture shots (aside from a slight `3°` turn-start yaw offset) while `240 Hz Before` runs 4x slower (`6,340 px` leg/sandal crop diff at `max-channel > 12` inside the `90x140` inset vs `240 Hz After` at `32.967s`), shown with a `2.2x Legs & Sandals` zoom inset and 15-frame animated turn GIF. *(Captures temporarily include open PR `#88` `-2 ULP` depth bias for shadow clarity; PR `#100` contains zero shader files.)*
  - **B-2 ([`G-95`](../issues/G-95/README.md), `src/Oblivion/AI/PlayerCharacter.cpp:8388-8398, 8720-8750, 10861-10868`, `src/Oblivion/AI/MobileObject.cpp:923-933`):** Converted 1st-person arm follow (`10 * dt`), 3rd-person chase camera XY lag (`4 * dt`), dead eye-height drop (`0.25 * dt`), and horse slope pitch (`1.0 * dt`) from linear Euler steps to exact exponential decay `1 - powf(1 - g60, dt / (1/60))` above 60 Hz. Measured on shadow-clean `tmp_main_pr88` vs `tmp_main_pr88_pr5` (`g95_pr88_*` at `23.613s`): during a sharp 90° whip, the brazier flame shifts from `cx=263.00 px` (`60 Hz`) to `280.13 px` (**`+17.1 px` brazier / `+21 px` full-scene lag**, `240 Hz Before`) and snaps cleanly back to **`262.70 px` (`-0.3 px` / `-1 px` scene)** on `240 Hz After` (`1.8x` brazier zoom inset; captures include PR `#88` temporarily for shadow clarity).
  - **B-3 ([`G-96`](../issues/G-96/README.md), `src/TESShared/GlobalFunc.cpp:1327-1334`, `src/Oblivion/Misc/Main.cpp:789-794`, `src/TESShared/FaceGen/BSFaceGenNiNode.cpp:421-457`):**
    - *Everyday player effect (continuous 64 Hz NPC head/eye tracking stutter):* When walking or strafing past NPCs above 60 FPS, `BSFaceGenNiNode` froze head/eye updates for 3–4 frames (`25/33` = **`75.8%`** of frames at `0.000°` in a live Tier-0 `240.0 FPS` `4.17 ms` Win32 `UpdateEyeTracking` trace over a `-12° -> -45°` strafe past Skingrad Guard `0002937e`) and snapped up to **`3.67°`/frame** at 64 Hz; switching to `appTimer.GetSeconds()` above 60 Hz reduces frozen frames to **`0/33` (`0%`)** with smooth `~0.955°` steps (`max 1.52°`).
    - *Internal `NodeInFrustum` check (does NOT affect screen rendering or pop-in):* `NodeInFrustum` does not cause rendered geometry or shadows to pop in/out on screen (`Main::DrawWorld` already renders with current camera matrices); it only gates internal AI/script visibility checks (`player.GetLOS`) and frustum-culled animation/fade checks. Keying on `Main::QFrameCount()` fixes `5/5` dense snaps (`10/25` queries) + `3/3` `+4 ms` visual snaps failing `player.GetLOS 00185fe1` (`+4..+12 ms` on `main #103`) -> `5/5` + `3/3` (`100%`) passing immediately on `PR #101 #111`.
- **Standalone `Oblivion64.exe` Repro Steps (verified on Level-1 New Game + Fortify buffs and `weye` saves):**
  1. **3rd-person turn (`G-94`) & chase-cam lerp (`G-95`):**
     - **(a) Setup sunlit 3rd-person view on Talos Bridge:** Toggle **3rd-person (`R` if in 1st-person)** with weapons sheathed (`F` for `G-94`). Open `` ` ``, paste the setup block (`zooms chase cam close`), wait `~1.5 s` (`close ` `` ` `` ` if outdoors`), tap **`W` once** to align behind character, then sweep smoothly (`G-94`) or whip `~90°` (`G-95`):
     - **(b) Console commands (`Ctrl+V`) & action:**
       ```text
       stopquest Tutorials
       stopquest MQ01
       SetGS fVanityModeWheelMin 215
       player.PositionWorld 6200 63424 1024 4.7124 Tamriel
       fw 00038EEE 1
       set gamehour to 12
       ```
       *(Use `player.PositionWorld 6140 63424 1024 4.7124 Tamriel` for `G-95` near the braziers.)* Wait `~1.5 s` (`close ` `` ` `` ` if outdoors`), tap `W` once, then sweep mouse horizontally (`G-94`) or whip `~90°` (`G-95`).
     - **(c) Before (`240 Hz`) vs. After (`240 Hz` / `60 Hz`):** **Before:** 3rd-person footwork plays `4x` slower (`6,340 px` leg delta) & chase-cam whip lags `+17.1 px` brazier / `+21 px` scene. **After:** exact `60 Hz` stride cadence (`22/22` frames) & `-0.3 px` brazier / `-1 px` scene alignment.
  2. **Continuous NPC head/eye tracking (`G-96a`, immediately visible):**
     - **(a) Setup in 1st-person & strafe hands-free past Aelwin (`00185fe1`):** Toggle **1st-person (`R`)**, paste Block 1 above (`PositionWorld 6200 ...`), wait `~1.5 s` (`close ` `` ` `` ` if outdoors`), paste Block 2 (`HoldKey 32`), watch Aelwin's eyes/head for `~1.2 s`, then paste Block 3:
     - **(b) Console commands (`Ctrl+V`):**
       ```text
       player.SetPos X 6200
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
       moveto player
       SetRestrained 1
       SetPos X 6060
       SetPos Y 63424
       SetPos Z 1024
       SetAngle Z 90
       HoldKey 32
       ```
       Close `` ` `` and watch Aelwin's eyes/head track you for `~1.2 s`, then reopen `` ` `` and paste:
       ```text
       ReleaseKey 32
       player.GetPos Y
       ```
     - **(c) Before (`240 Hz`) vs. After (`240 Hz`):** **Before:** `75.8%` frozen frames & `3.67°` snaps. **After:** `0%` freezes, smooth `4.17 ms` eye/head updates (`Y: 63424 -> ~63543.5`).
  3. **Internal `NodeInFrustum` / `GetLOS` `4–12 ms` check (`G-96b`):**
     - **(a) Warp outside Weye Cottage, pin Aelwin, close console briefly (`>=1` unpaused frame) between turns, & query `GetLOS`:** Open `` ` ``, paste Block 1, wait `~1.5 s` (`close ` `` ` `` ` if outdoors`), paste Block 2 & close `` ` `` briefly (`~0.2 s`), then paste Block 3, close `~0.2 s`, and paste Block 4:
     - **(b) Console commands (`Ctrl+V`):**
       ```text
       stopquest Tutorials
       stopquest MQ01
       tai
       player.PositionWorld 490 63205 965 2.705 Tamriel
       fw 00038EEE 1
       set gamehour to 12
       ```
       Wait `~1.5 s` (`close ` `` ` `` ` if outdoors`), reopen `` ` ``, paste, and close `` ` `` briefly (`~0.2 s` unpaused render frame):
       ```text
       prid 00185fe1
       enable
       SetRestrained 1
       MoveTo player
       SetPos X 570
       SetPos Y 63033
       SetPos Z 960
       SetAngle Z 335
       player.SetPos X 490
       player.SetPos Y 63205
       player.SetPos Z 965
       player.SetAngle Z 155
       ```
       Reopen `` ` ``, paste Block 3 (`prints "<name> sees Aelwin Merowald"` & turns away), close `` ` `` briefly (`~0.2 s`):
       ```text
       player.GetLOS 00185fe1
       player.SetAngle Z 335
       ```
       Reopen `` ` `` and paste Block 4 (`prints "<name> can't see Aelwin Merowald"` & faces Aelwin again; screen rendering unaffected):
       ```text
       player.GetLOS 00185fe1
       player.SetAngle Z 155
       ```
     - **(c) Before (`240 Hz`) vs. After (`240 Hz`):** **Before:** stale `cullPlanes` fail `5/5` snaps (`+4..+12 ms`) on per-frame `GetLOS` checks. **After:** `5/5` (`100%`) Frame-1 pass.
- **Guarding QA Scenarios:** `s_phys_chase_cam_lerp`, `s_look_around`, `s_phys_ballistic_arrow_drop_push_cam`, `s_phys_mounted_horse_gallop_turn_jump_slope`, `s_facegen_racemenu_chargen`

![Bug B-1 3rd-Person Turn-In-Place Footwork Triptych](../issues/G-94/triptych_3p_turn_in_place_240hz.png)
![Bug B-1 3rd-Person Turn-In-Place Footwork Animated Turn GIF](../issues/G-94/blink_3p_turn_in_place_240hz.gif)
![Bug B-2 Chase Camera Follow Triptych](../issues/G-95/triptych_chase_camera_lag_240hz.png)
![Bug B-2 Chase Camera Follow Blink GIF](../issues/G-95/blink_chase_camera_lag_240hz.gif)
![Bug B-3 NPC Head & Eye Tracking 240 FPS Staircase](../issues/G-96/chart_facegen_head_tracking_240hz.png)
![Bug B-3 NodeInFrustum +4 ms Snap Triptych](../issues/G-96/triptych_frustum_stale_los_240hz.png)
![Bug B-3 NodeInFrustum +4 ms Snap Blink GIF](../issues/G-96/blink_frustum_stale_los_240hz.gif)
![Bug B-3 NodeInFrustum Stale Culling Timeline](../issues/G-96/chart_frustum_stale_los_240hz.png)

---

### Audited Non-Issues & False Positives Ruled Out (Do NOT "Fix")
1. **`bhkCharacterStateSwimming.cpp:118` (`fFactor = 0.0166f`) — Non-Issue ([`R-13`](../issues/R-13/README.md), False Positive):** `calculateMovement` (`m_gain = 1.0f`) overwrites `OutVelocity(2)` every frame, so `kGravity * fGravity * 0.0166f` is a constant **FPS-invariant terminal sink velocity**, not an accumulated acceleration. Scaling `0.0166f` by `dt` would make heavy underwater actors sink 4x slower at 240 FPS.
2. **`bhkCharacterStateProjectile.cpp:89` (`OutVelocity.mul4(fFallTime)`) — Non-Issue ([`R-14`](../issues/R-14/README.md), False Positive):** Every caller (`ArrowProjectile.cpp:1177` underwater drag `(fWaterSpeed - afDelta) / fWaterSpeed` and `MagicFogProjectile.cpp:344` `1.0f - afDelta * rate`) **already scales `fFallTime` by `afDelta`**. Raising `fFallTime` to `dt / (1/60)` would square `dt` and make underwater arrows travel 4x too far.
3. **`bhkWorld.cpp:2438` (`fDeltaTime > 166.66667f`) — Non-Issue ([`R-15`](../issues/R-15/README.md)):** Harmless vanilla ms-vs-seconds clamp; `BSTimer` already clamps `fDelta <= 0.166f * fGlobalTimeMultiplier`, and `SetDeltaTime` caps `isteps <= 3` (`<= 4` under `bFixedStepInterp`).
4. **Unbounded disabling of `bhkCharacterController.cpp:2830` (`if (bStill && GetState() != 2) OutVelocity(2) = 0.0f;` on steep `SUPPORT2` slopes) — Non-Issue ([`R-16`](../issues/R-16/README.md); Use Bounded [`G-93`](../issues/G-93/README.md) `(1/60s - dt)` Landing Window Instead):** Preserving negative `OutVelocity(2)` *indefinitely* whenever `getManifold().getSize() == 0` causes characters to fall past `> 47°` `SUPPORT2`-only steep embankment faces in `s_phys_jump_slope_fall_damage`; our bounded `fHighFpsLandingTime <= 1/60s - dt` window fixes flat landings (`0.00 u` error) while keeping steep embankment parking within `0.01 u`.

---

## 3. Full 17-Scenario Multi-FPS + VRR Parity Matrix (`build_id=96` Baseline vs `build_id=102` Fixed)

All **408 matrix runs** (`204/204` Baseline `build_id=96` + `204/204` Fixed `build_id=102`, across `60 / 90 / 120 / 144 / 240 Hz` + deterministic `VRR` `60,144,240,90,120,200,75,165 Hz` and `HAVOK:bPhysicsInterpolation = 1` & `0`) completed with `status = ok` (`0` crashes, `0` hangs, `0` RHI errors). Values show time-aligned end-position drift (in Oblivion units `u`) relative to the 60 Hz reference run (`Gate = max(2.0 u, 1% of travel distance)`). **13 / 17 scenarios (100% of deterministic physics scenarios) pass every single FPS and VRR gate under both `bPhysicsInterpolation=1` and `bPhysicsInterpolation=0`** (up from `11 / 17` on Baseline `b96`).

### 3A. Shipping Default (`HAVOK:bPhysicsInterpolation = 1`, Fixed-60 Hz Havok + Render Interp)

| Scenario | Travel (u) | Gate (u) | 60 Hz vs Retail | 90 Hz (`b96` -> `b102`) | 120 Hz (`b96` -> `b102`) | 144 Hz (`b96` -> `b102`) | 240 Hz (`b96` -> `b102`) | VRR (`b96` -> `b102`) | Matrix Status |
|---|---:|---:|---|---|---|---|---|---|---|
| `s_g54_warehouse_moveto_probe` | 0.7 | 2.00 | NEAR_MATCH (`0.00u`) | `0.04` -> **`0.04`** | `0.04` -> **`0.04`** | `0.04` -> **`0.04`** | `0.04` -> **`0.04`** | `0.04` -> **`0.04`** | **PASS** |
| `s_g60_roxey_hearth_probe` | 291.8 | 2.92 | NEAR_MATCH (`0.03u`) | `1.75` -> **`1.15`** | `0.86` -> **`0.94`** | `0.74` -> **`0.81`** | `0.65` -> **`0.68`** | `1.18` -> **`1.46`** | **PASS** |
| `s_unlocked_fps_240hz_simulation_parity` | 2976.7 | 29.77 | PARTIAL (`0.00u`) | `5.40` -> **`5.40`** | `0.17` -> **`0.17`** | `1.29` -> **`1.29`** | `0.66` -> **`0.64`** | `6.13` -> **`6.12`** | **PASS** |
| `s_phys_jump_slope_fall_damage` | 1403.0 | 14.03 | PARTIAL (`0.00u`) | `0.57` -> **`0.57`** | `0.02` -> **`0.03`** | `0.02` -> **`0.02`** | `0.01` -> **`0.01`** | `0.02` -> **`0.01`** | **PASS** (Max `8.3->4.0u`) |
| `s_phys_water_plunge_bob_arrow` | 1557.0 | 15.57 | PARTIAL (`0.25u`) | `0.69` -> **`0.21`** | `0.88` -> **`0.43`** | `0.93` -> **`0.63`** | `0.69` -> **`1.37`** | `0.16` -> **`1.31`** | **PASS** |
| `s_phys_mounted_horse_gallop_turn_jump_slope` | 688.9 | 6.89 | PARTIAL (`0.00u`) | `4.12` -> **`0.39`** | `7.60` -> **`1.45`** | `9.34` -> **`1.09`** | `11.63` -> **`1.27`** | `6.27` -> **`1.14`** | **PASS** (`b96` FAIL -> PASS) |
| `s_havok_alchemy_traps` | 474.6 | 4.75 | NEAR_MATCH (`0.01u`) | `0.51` -> **`1.72`** | `0.07` -> **`1.92`** | `0.25` -> **`2.07`** | `0.21` -> **`2.42`** | `2.50` -> **`2.33`** | **PASS** |
| `s_phys_traps_dps_pushback_ragdoll` | 459.1 | 4.59 | PARTIAL (`0.00u`) | `0.01` -> **`0.01`** | `0.01` -> **`0.01`** | `0.01` -> **`0.01`** | `0.01` -> **`0.01`** | `0.01` -> **`0.01`** | **PASS** (DPS `1.51->6.06 HP`) |
| `s_bow_staves` | 0.5 | 2.00 | PARTIAL (`0.00u`) | `0.20` -> **`0.20`** | `0.28` -> **`0.28`** | `0.28` -> **`0.28`** | `0.28` -> **`0.28`** | `0.28` -> **`0.28`** | **PASS** |
| `s_spells_ranged_summon` | 119.9 | 2.00 | PARTIAL (`0.00u`) | `0.05` -> **`0.04`** | `0.09` -> **`0.05`** | `0.10` -> **`0.05`** | `0.24` -> **`0.06`** | `0.07` -> **`0.05`** | **PASS** |
| `s_phys_ballistic_arrow_drop_push_cam` | 978.7 | 9.79 | `0.001u` vs Retail | `1.42` -> **`1.42`** | `2.28` -> **`2.28`** | `2.31` -> **`2.31`** | `2.73` -> **`2.73`** | `2.79` -> **`2.79`** | **PASS** (Max `89.1->4.9u`) |
| `s_broadphase_transition_crash` | 216.5 | 2.17 | NEAR_MATCH (`0.00u`) | `0.11` -> **`0.19`** | `0.84` -> **`0.76`** | `0.84` -> **`0.79`** | `0.52` -> **`0.68`** | `0.20` -> **`0.27`** | **PASS** |
| `s_triangle_pick_distance_scaling` | 2.5 | 2.00 | PARTIAL (`0.09u`) | `0.33` -> **`0.33`** | `0.02` -> **`0.02`** | `0.05` -> **`0.05`** | `0.10` -> **`0.10`** | `0.37` -> **`0.38`** | **PASS** |
| `s_combat_knockback_ragdoll_block` | 68.7 | 2.00 | `0.16u` | `0.01` -> **`0.00`** | `27.33` -> **`0.08`** | `39.97` -> **`18.80`**\* | `27.26` -> **`0.01`** | `27.20` -> **`0.05`** | **4/5 rates `<0.08u`**\* |
| `s_walk` | 472.6 | 4.73 | NEAR_MATCH (`0.00u`) | `4.41` -> **`4.39`** | `4.73` -> **`4.67`** | `1.35` -> **`1.35`** | `5.41` -> **`1.04`**\* | `0.79` -> **`0.79`** | **5/5 end `<=4.67u`**\* |
| `s_strafe` | 398.2 | 3.98 | NEAR_MATCH (`0.00u`) | `4.11` -> **`4.11`**\* | `6.22` -> **`6.22`**\* | `1.23` -> **`1.24`** | `15.90` -> **`15.91`**\* | `9.04` -> **`9.04`**\* | Weye clutter/NPC\* |
| `s_water_swim_horse` | 1359.8 | 13.60 | PARTIAL (`25.89u`)\* | `60.22` -> **`4.63`** | `81.02` -> **`24.26`**\* | `62.22` -> **`19.18`**\* | `69.51` -> **`24.21`**\* | `33.53` -> **`22.73`**\* | Swim `-0.08u`; AI horse\* |

*\*Notes on non-bug scene variance in the 4 pre-existing live-AI/clutter scenarios:*
1. `s_combat_knockback_ragdoll_block`: Phase 3 enables live `startcombat` where per-tick AI `rand()` selects melee swings (`144 Hz` rolled an extra step; `90/120/240/VRR` shifts reflected combat RNG rather than deterministic `DoKnockDown` parity — `s_phys_knockdown_ragdoll` isolates deterministic `DoKnockDown` cleanly without combat RNG).
2. `s_walk` & `s_strafe`: Run inside Weye Inn with live wandering NPC Aelwin Merowald and dynamic North-wall barrels (`s_walk` end-position drift is now **`0.79–4.67 u` across all 5 rates**, below `4.73 u` end gate, failing only intermediate `max_pos_drift` during live barrel collisions).
3. `s_water_swim_horse`: Unrestrained White Horse wanders under live AI for 70 frames before mounting (`25.89 u` drift even on 60 Hz vs Retail, documented upstream as H-76/H-79); the water-swimming phase itself improved from **`+10.08 u` error to `-0.08 u`**, and deterministic horse physics are cleanly guarded by `s_phys_mounted_horse_gallop_turn_jump_slope` (`0.39–1.45 u` across all rates & VRR).

### 3B. Raw Per-Frame Step (`HAVOK:bPhysicsInterpolation = 0`, QA Default)

| Scenario | Travel (u) | Gate (u) | 90 Hz (`b96` -> `b102`) | 120 Hz (`b96` -> `b102`) | 144 Hz (`b96` -> `b102`) | 240 Hz (`b96` -> `b102`) | VRR (`b96` -> `b102`) | Matrix Status |
|---|---:|---:|---|---|---|---|---|---|
| `s_g54_warehouse_moveto_probe` | 0.7 | 2.00 | `0.04` -> **`0.04`** | `0.04` -> **`0.04`** | `0.04` -> **`0.04`** | `0.04` -> **`0.04`** | `0.04` -> **`0.04`** | **PASS** |
| `s_g60_roxey_hearth_probe` | 291.8 | 2.92 | `1.75` -> **`1.80`** | `0.86` -> **`0.94`** | `1.70` -> **`0.63`** | `0.70` -> **`0.66`** | `1.14` -> **`1.47`** | **PASS** |
| `s_unlocked_fps_240hz_simulation_parity` | 2976.7 | 29.77 | `5.40` -> **`5.40`** | `0.17` -> **`0.17`** | `1.29` -> **`1.29`** | `0.66` -> **`0.64`** | `6.13` -> **`6.12`** | **PASS** |
| `s_phys_jump_slope_fall_damage` | 1403.0 | 14.03 | `0.57` -> **`0.57`** | `0.02` -> **`0.03`** | `0.02` -> **`0.02`** | `0.01` -> **`0.01`** | `0.02` -> **`0.01`** | **PASS** (Max `8.3->4.0u`) |
| `s_phys_water_plunge_bob_arrow` | 1557.0 | 15.57 | `0.69` -> **`0.21`** | `0.88` -> **`0.43`** | `0.93` -> **`0.63`** | `0.69` -> **`1.37`** | `0.16` -> **`1.31`** | **PASS** |
| `s_phys_mounted_horse_gallop_turn_jump_slope` | 688.9 | 6.89 | `4.12` -> **`0.39`** | `7.60` -> **`1.45`** | `9.34` -> **`1.09`** | `11.63` -> **`1.27`** | `6.27` -> **`1.14`** | **PASS** (`b96` FAIL -> PASS) |
| `s_havok_alchemy_traps` | 474.6 | 4.75 | `0.27` -> **`0.28`** | `2.25` -> **`1.17`** | `0.13` -> **`0.14`** | `0.06` -> **`0.13`** | `1.26` -> **`1.20`** | **PASS** |
| `s_phys_traps_dps_pushback_ragdoll` | 445.8 | 4.46 | `0.01` -> **`0.01`** | `0.01` -> **`0.01`** | `0.01` -> **`0.01`** | `0.01` -> **`0.01`** | `0.01` -> **`0.01`** | **PASS** (DPS `2.02->6.06 HP`) |
| `s_bow_staves` | 0.5 | 2.00 | `0.20` -> **`0.20`** | `0.28` -> **`0.28`** | `0.28` -> **`0.28`** | `0.28` -> **`0.28`** | `0.28` -> **`0.28`** | **PASS** |
| `s_spells_ranged_summon` | 119.9 | 2.00 | `0.05` -> **`0.04`** | `0.09` -> **`0.05`** | `0.10` -> **`0.05`** | `0.24` -> **`0.06`** | `0.07` -> **`0.05`** | **PASS** |
| `s_phys_ballistic_arrow_drop_push_cam` | 978.7 | 9.79 | `1.42` -> **`1.42`** | `2.28` -> **`2.28`** | `2.31` -> **`2.31`** | `2.73` -> **`2.73`** | `2.79` -> **`2.79`** | **PASS** (Max `89.1->4.9u`) |
| `s_broadphase_transition_crash` | 216.5 | 2.17 | `0.11` -> **`0.19`** | `0.84` -> **`0.76`** | `0.84` -> **`0.79`** | `0.52` -> **`0.68`** | `0.20` -> **`0.27`** | **PASS** |
| `s_triangle_pick_distance_scaling` | 2.5 | 2.00 | `0.33` -> **`0.33`** | `0.02` -> **`0.02`** | `0.05` -> **`0.05`** | `0.10` -> **`0.10`** | `0.38` -> **`0.38`** | **PASS** |
| `s_combat_knockback_ragdoll_block` | 68.7 | 2.00 | `0.01` -> **`0.00`** | `27.33` -> **`0.08`** | `39.97` -> **`18.80`**\* | `27.25` -> **`0.01`** | `27.25` -> **`0.05`** | **4/5 rates `<0.08u`**\* |
| `s_walk` | 472.6 | 4.73 | `4.41` -> **`4.39`** | `4.73` -> **`4.67`** | `1.35` -> **`1.35`** | `5.41` -> **`1.04`** | `0.79` -> **`0.79`** | **5/5 end `<=4.67u`**\* |
| `s_strafe` | 398.2 | 3.98 | `4.11` -> **`4.11`** | `6.22` -> **`6.22`** | `1.23` -> **`1.24`** | `15.90` -> **`15.91`** | `9.04` -> **`9.04`** | Weye clutter/NPC\* |
| `s_water_swim_horse` | 1359.8 | 13.60 | `42.42` -> **`23.95`**\* | `66.73` -> **`24.15`**\* | `64.38` -> **`24.59`**\* | `63.17` -> **`3.69`** | `63.79` -> **`24.99`**\* | Swim `-0.08u`; AI horse\* |

---

## 4. 60 FPS Retail Parity Sweep & Uncapped Tier-0 Performance Gates

### 4A. Full 73-Scenario 60 FPS Retail Parity Sweep & Head-to-Head A/B (`build_id=96` vs `build_id=102`)
- **60 Hz Sweep (`E:\ViblivionQA\reports\sweep_fixed_b102_60hz.json`):**
  - **73 / 73 confirmed scenarios ran `status = ok`** (`0` crashes, `0` hangs, `0` RHI errors; **`100.00%` `stability_rhi_pct`**).
  - Mean `state_memory_pct`: **`98.04%`** | Mean `headline_pct`: **`95.05%`** | Mean `visual_pct`: **`92.19%`**.
- **60 Hz Build-to-Build A/B (`vibqa compare-builds 96 102 --shim --weather-sync`, `E:\ViblivionQA\reports\compare_b96_vs_b102_60hz.json`):**
  - **`REGRESSED_VS_RETAIL: 0`**, **`NEW_CRASH: 0`**, **`BOTH_FAILED: 0`**, **`MISSING_RUNS: 0`**, `IDENTICAL: 33`, `IMPROVED_VS_RETAIL: 28`, `CHANGED: 12` (all 12 within `<= 0.96 pp` normal visual variance). Every single one-sided `(1.0f / 60.0f) - dt > 1e-3f` gate is provably inert at 60 Hz (`dt >= 0.016s`).

### 4B. Uncapped Tier-0 Performance A/B (`build_id=96` vs `build_id=102`, Interleaved Sequential Zero-Contention)

Measured via `FPSFrames.csv` and `FPSPhases.csv` (`in_world == 1`) with `--fps 0 --weather-sync --ini Display:iPresentInterval=0 --ini HAVOK:bPhysicsInterpolation=1` (`E:\ViblivionQA\reports\tier0_perf_b96_vs_b102.json`):

| Scenario | World Frames (`b96` / `b102`) | Avg FPS (`b96` -> `b102`) | Median FPS (`b96` -> `b102`) | Mean Frame ms (`b96` -> `b102`) | p99 Frame ms (`b96` -> `b102`) | Mean AI+Physics ms (`b96` -> `b102`) |
|---|---:|---:|---:|---:|---:|---:|
| `s_look_around` | 22,613 / 21,933 | `1222.29` -> **`1185.54`** (`+25 µs`) | `1256.28` -> **`1194.17`** | `0.8181` -> **`0.8435`** | `1.0612` -> **`1.0564`** | `0.1444` -> **`0.1465`** |
| `s_walk` | 17,154 / 18,006 | `1415.64` -> **`1485.96`** (`+5.0%`) | `1463.91` -> **`1543.69`** | `0.7064` -> **`0.6730`** | `1.0635` -> **`1.0715`** | `0.2180` -> **`0.2249`** |
| `s_havok_alchemy_traps` | 116,029 / 122,743 | `2856.63` -> **`3021.94`** (`+5.8%`) | `3354.58` -> **`3512.47`** | `0.3501` -> **`0.3309`** | `0.8554` -> **`0.8165`** | `0.0873` -> **`0.0834`** |
| `s_water_swim_horse` | 38,590 / 37,296 | `1035.97` -> **`1001.22`** (`+33 µs`) | `1100.47` -> **`1039.83`** | `0.9653` -> **`0.9988`** | `1.5676` -> **`1.5689`** | `0.3135` -> **`0.3203`** |

---

## 5. Upstream Draft PRs (`new-coke/viblivion`) & QA Evidence Branch (`gnarlyman/viblivion-qa`)

### `viblivion` (`new-coke/viblivion`, Head Branches on `gnarlyman/viblivion`)
- **Upstream Draft `new-coke/viblivion#92` (`fix/havok-fps-unlock-gates` @ `8adf67d`, base `main` `0b778b1` with `gnarlyman/viblivion#3` folded directly in & closed):** Combines the >64 Hz one-sided `(1/60) - dt > 1e-3f` Havok character-controller gates (`G-54` `PositionPlayer` `0.16s` push-out, `G-35` still-water swimmer sink, `G-68` horse `moveto` hover — `s_g54_warehouse_moveto_probe` `V#7700` 60 Hz `99.92%` Retail state memory & `V#7701` 240 Hz `0.281 u` max drift) with character controller landing, walkable slope gravity, long-range arrow Frame-1 gravity, water settle & plunge braking, NPC push modifier carry-over & `fRotMod`, and `bStill` creep deadzone (`G-86`, `G-87`, `G-88`, `G-89`, `G-93`; **`G-91` `bhkCharacterStateFlying.cpp` omitted**, zero vanilla runtime callers).
- **Upstream Draft `new-coke/viblivion#99` (`fix/high-fps-havok-ragdoll-spring` @ `1f824bb`, base `main` `0b778b1`; superseded fork `gnarlyman/viblivion#4` closed):** `bhkBlendController::DoKnockDown` `QFixedStep()`, `bhkBlendCollisionObject::hktoNiTransform` sub-60 Hz delta, `bhkWindListener` hitch-gust fix, and `hkMouseSpringAction` Z-grab spring scaling (`G-90`, `G-92`).
- **Upstream Draft `new-coke/viblivion#100` (`fix/high-fps-traps-camera-turn` @ `1d5173b`, base `main` `0b778b1`; superseded fork `gnarlyman/viblivion#5` closed):** `Actor::DoTrap` continuous trap DPS & pushback, `PlayerCharacter` 3rd-person `fPCTurnScale`, and exponential arm/chase-cam/death-eye/horse-pitch smoothing (`G-85`, `G-94`, `G-95`).
- **Upstream Draft `new-coke/viblivion#101` (`fix/high-fps-facegen-frustum-cache` @ `98983d9`, base `main` `0b778b1`; superseded fork `gnarlyman/viblivion#6` closed):** `BSFaceGenNiNode::UpdateDownwardPass` smooth 240 Hz NPC head/eye tracking and `NodeInFrustum` keyed on `Main::QFrameCount()` (`G-96`).

### `viblivion-qa` (`E:\ViblivionQA\worktrees\wt_qa_high_fps_physics`, branch `qa/high-fps-physics-evidence`)
- Multi-FPS harness fixes (`VIBQA_RETAIL_CLOCK` >60 Hz/VRR auto-off [[`H-183`](../issues/H-183/README.md)], deterministic `VIBQA_SHIM_JITTER` in `vib_sdl2_shim.cpp` [[`H-185`](../issues/H-185/README.md)], time-normalized `active_t_sec` cross-FPS & VRR trajectory alignment `compare_multi_fps_trajectories` in `state_diff.py` [[`H-184`](../issues/H-184/README.md)], plus restored 36 `owner_note` strings in `scenarios/index.json`).
- 12 deterministic high-FPS physics scenarios (`s_phys_jump_slope_fall_damage`, `s_phys_water_plunge_bob_arrow`, `s_phys_mounted_horse_gallop_turn_jump_slope`, `s_phys_traps_dps_pushback_ragdoll`, `s_phys_ballistic_arrow_drop_push_cam`, plus `s_phys_arrow_long_drop`, `s_phys_slow_creep_stillness`, `s_phys_zgrab_spring_stiffness`, `s_phys_hover_ooze_landing`, `s_phys_slope_uphill_drift`, `s_phys_chase_cam_lerp`, `s_phys_knockdown_ragdoll`), visual generators (`tools/generate_high_fps_physics_visuals.py` & `tools/generate_pr_evidence_visuals.py`), static audit (`docs/reports/physics_fps_audit.md`), and this report (`docs/reports/high_fps_physics_report.md`).
