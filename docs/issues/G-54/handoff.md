# G-54 hand-off: PR #47's frame-rate rescales also change 60 FPS physics

> **Outcome:** handed off 2026-12-08; open upstream as [PR #92](https://github.com/new-coke/viblivion/pull/92). Kept as the record of the diagnosis.


**Status:** root cause found and fix verified locally. No upstream PR yet.
**Fixes three tracker issues:**

| Issue | Symptom on viblivion `main` | Retail |
|---|---|---|
| G-54 | After a teleport onto overlapping geometry or actors, the player is pushed out to a different spot | (see repros) |
| G-35 | A still swimmer sinks to Z −102.42 | −95.27 |
| G-68 | After a moveto next to a horse, the player rests at a different height | (see repros) |

**Domain:** Game Issue. Havok character controller. A viblivion `TES4_FPS_UNLOCK` change; not x64.
**Fix:** [`tol_fix.diff`](tol_fix.diff). Made against `589d9b0`; applies to current `main` `3ece977` with `git apply --ignore-whitespace` (the source files are CRLF).

## Root cause
[PR #47](https://github.com/new-coke/viblivion/pull/47) (merged, `284b74c`) added four `TES4_FPS_UNLOCK` gates to the character controller. Each is meant to apply only above 60 FPS, but each also fires on steps of 1/60 s or longer:

| # | File | Gate | When it fires on `main` |
|---|---|---|---|
| 1 | `bhkCharacterStateInAir::Update` | air-gain rescale `fGain = 1 - powf(1 - fGain, dt/(1/60))` | any dt ≠ 1/60, including `PlayerCharacter::PositionPlayer`'s 0.16 s settle steps and 16/17 ms steps |
| 2 | `bhkCharacterController::Move` | jump-arc pre/post shift | dt < 1/60 (1e-6 tolerance) |
| 3 | `bhkCharacterController::Move` | still-skip `&& bsupported` | every dt, so a still, unsupported (swimming) character keeps integrating instead of freezing |
| 4 | `bhkCharacterStateOnGround::Update` | stationary gravity `max(dt, 1/60)` | dt < 1/60 |

**How it was traced:** a per-iteration cdb trace of `PositionPlayer`'s settle loop (Retail `0x0066EAF0`: `MobileObject::Move(0.16f, 0)` up to 100 times, until |Δz| < 0.1):
- Retail and viblivion are bit-identical through iteration 1.
- viblivion's horizontal velocity going into iteration 2 is 0.7696 × Retail's, which is gate 1 rescaling a 0.16 s step.
- So the push-out lands somewhere else.

## Fix
Make all four gates require `dt < 1/60 − 1 ms`. Steps of 16/17 ms and 0.16 s then run the vanilla code, while frame rates above about 64 FPS keep PR #47's calibration. Three files, five lines: [`tol_fix.diff`](tol_fix.diff).

**Untested:** the high-FPS jump and air behaviour PR #47 was written for. No 120/240 Hz jump test was run with the fix. Between 60 and 64 FPS the calibration is skipped.

## Verification
- **Local build:** build 76, `g54d-tol-589d9b0-TEST-INSTRUMENTED-no-sweeps` (exe sha `fdf029f4…67aac0` = `589d9b0` + this diff).
- **Two-pass sweep of 11 scenarios** vs build 63 (`main-589d9b0-v0.0.4-src`), runs V#5741–5762 vs V#5580–5712:

| Scenario | Headline before → after | What changed |
|---|---|---|
| `s_unlocked_fps_240hz_simulation_parity` | 93.97 → 97.40 | position drift 7.91 → 0.63 u |
| `s_wave3_underwater_stealth_mounted` | 88.76 → 93.18 | swimmer drift 0.00 |
| `s_water_swim_horse` | 76.55 → 81.85 | G-68 cured |
| `s_walk`, `s_strafe` (controls) | identical | |
| `s_coast_fort`, `s_havok_alchemy_traps` | | drift lower |

- **Bit-exact to Retail on WarehouseLock:** V#5542 and V#5543 rest at `44BE7871 451AD1F4 45DC9B4B`.
- **Bit-identical to pre-PR #47 `main`** on all four ±120 moveto offsets.
- **Two shots looked like regressions but aren't caused by the fix:**
  - `s_combat_knockback_ragdoll_block` f4056 depends on host load (H-170).
  - The guard's facing at `s_wave2_crime_combat_havok` f5851 is chance; it differs between runs of the same build.
- **Combined build 81** (this fix + G-80 + the G-77 calendar fix): no confirmed regression across all 69 confirmed scenarios.

**Not fixed by this diff (behaviour on `main` before PR #47 too):**
- the Imperial City marketplace slide (`s_hdr_aa_ic_marketplace`);
- G-78, a slide after a `coc`;
- a residual 0.65 / 0.56 u horse drift in the ±120 cases.

## Standalone repro (`Oblivion64.exe` only)
1. **WarehouseLock push-out (G-54):** `coc WarehouseLock`, then `player.moveto 0002B5C7`. Close and reopen the console, then `player.getpos x` and `player.getpos y`.
   - Retail and `main` before PR #47: **1523.76 / 2477.12**.
   - Current `main`: **1522.71 / 2473.63**.
2. **Still swimmer (G-35):** `coc ICTalosBridge03`, then wait about 10 s without input, then `player.getpos z`.
   - Retail: **−95.27**.
   - Current `main`: **−102.42**.

## Reproduced by (viblivion-qa)
| Scenario | Shows |
|---|---|
| [`s_g54_warehouse_moveto_probe`](https://github.com/gnarlyman/viblivion-qa/blob/9fd43cb9e28138755a536d2ec20d4520951f1cb7/scenarios/scripts/s_g54_warehouse_moveto_probe.txt) | WarehouseLock push-out: R#3463 = build 39 V#3464; build 40 (PR #47 only) V#3465 |
| [`s_moveto_offset_placement_z`](https://github.com/gnarlyman/viblivion-qa/blob/9fd43cb9e28138755a536d2ec20d4520951f1cb7/scenarios/scripts/s_moveto_offset_placement_z.txt) | ±120 offsets beside the horse (G-68 family) |
| [`s_water_swim_horse`](https://github.com/gnarlyman/viblivion-qa/blob/9fd43cb9e28138755a536d2ec20d4520951f1cb7/scenarios/scripts/s_water_swim_horse.txt) | still swimmer + horse moveto; 76.55 → 81.85 |
| [`s_wave3_underwater_stealth_mounted`](https://github.com/gnarlyman/viblivion-qa/blob/9fd43cb9e28138755a536d2ec20d4520951f1cb7/scenarios/scripts/s_wave3_underwater_stealth_mounted.txt) | still swimmer; 88.76 → 93.18 |
| [`s_unlocked_fps_240hz_simulation_parity`](https://github.com/gnarlyman/viblivion-qa/blob/9fd43cb9e28138755a536d2ec20d4520951f1cb7/scenarios/scripts/s_unlocked_fps_240hz_simulation_parity.txt) | 93.97 → 97.40 |
| [`s_wave2_crime_combat_havok`](https://github.com/gnarlyman/viblivion-qa/blob/9fd43cb9e28138755a536d2ec20d4520951f1cb7/scenarios/scripts/s_wave2_crime_combat_havok.txt) | arrow-into-water shots (G-35) |

**Bisect:** build 39 is plain `main` `16ea3e9` before PR #47; build 40 is PR #47 alone.
- WarehouseLock: build 39 matches Retail (V#3471, V#3475); build 40 is 2.2 u off (V#3479, V#3485).
- Still swimmer: build 39 V#3566 rests at Retail's −95.27; build 40 V#3568 at −102.42.

Full history: the G-54, G-35 and G-68 rows in [`docs/ISSUE_TRACKER.md`](../../ISSUE_TRACKER.md).
