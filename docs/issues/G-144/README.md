# G-144: creatures the player walks into turn too far at high FPS

- **Domain:** Game Issue (`viblivion` High-FPS Parity; original-engine code) / Havok character controller (`bhkCharacterController::ApplyRotationModifier`). Present on `main` `04cedf5`. Not present on #115 or #16, whose fixed 1/60 s tick gives 60 FPS values at 240 FPS.
- **Status** — **Covered by [#115](https://github.com/new-coke/viblivion/pull/115)** (`769d55b`). [fork #32](https://github.com/gnarlyman/viblivion/pull/32) closed. Fixed ticks keep horse push turns near the 60 FPS angles. Earlier #115 and stack builds gave −71.45° and +60.86° at 240 FPS.
- **What players see:** walking into a horse (or another four-legged creature) gives it a 0.2 s push turn. At 240 FPS it ends up turned about 20° further on one side and 9° less on the other than at 60 FPS.

| `main` 60 FPS (V#11151) | `main` 240 FPS (V#11150) | fix 240 FPS (V#11153) |
|:---:|:---:|:---:|
| ![](push_main_60_v11151.png) | ![](push_main_240_v11150.png) | ![](push_fix_240_v11153.png) |

## Cause

- `ApplyRotationModifier` (`bhkCharacterController.cpp:1612`) lowers the push turn rate `fRotMod` by 0.05 on every call, which is every frame, instead of by elapsed time.
- At 240 FPS the rate therefore changes 4× as fast within the 0.2 s window.

## Fix

- Under `#ifdef VIBLIVION`, frames shorter than 15 ms take the 0.05 step once per 1/60 s of push time crossed.
- Longer frames run the original line, so 60 FPS is unchanged.

## Verification

- **Repro:** walk 1.5 s into the White Horse (`0004E28E`) at Talos Bridge. Side A touches the horse ahead of its middle, side B behind it. Scripts: [`horse_push3p_60.txt`](horse_push3p_60.txt), [`_144`](horse_push3p_144.txt), [`_240`](horse_push3p_240.txt).
- The table shows how far the horse turns.

| Build | FPS | A turn | B turn | Runs |
|---|---|---|---|---|
| `main` 164 | 60 | −71.5° | +59.6 / +61.1 / +60.8° | V#11147, V#11149, V#11151 |
| `main` 164 | 144 | −81.4° | +57.8° | V#11155, V#11160 |
| `main` 164 | 240 | −91.0 to −91.3° | +51.3 to +52.4° | V#11148, V#11150, V#11157 |
| fix 236 (`a47e2b6`) | 60 | identical digits to `main` | identical digits to `main` | V#11167 (= V#11151), V#11168 (= V#11149) |
| fix 235/236 | 240 | −79.8° | +62.7° | V#11153, V#11156, V#11169, V#11170 |
| #115 147 / #16 175 | 240 | −71.45° | +60.86° | V#11171, V#11172, V#11173 |

- **Side A leftover:** about 8° remains at 240 FPS. Two possible causes, both unverified:
  - an idle frame per 0.2 s cycle (`:1614-1615`)
  - the push distance itself, G-88 (−10 u at 240 FPS against −29 u at 60), which #115 fixes
- **60 FPS regression check** (164 vs 235): `s_creature_brawl`, `s_water_horse_moveto_probe` and `s_push_self_heading` match within noise (V#11161–V#11166).
- **Other frame-counted windows** checked in the same audit were either already time-based or invisible: the crosshair info refresh, combat sight stages, the path test cadence and the menu focus-hide delays. Notes: `E:\ViblivionQA\scratch\framecount\NOTES.md` (local).