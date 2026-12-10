# H-24 (`P2`): `sHarnessShots` `%.6g` Round-Up Past Same-Frame `key_up 0x13` (`bVanityMode` Exit) & `face 0004e28f` Horse Heading Drift (`s_wave3_underwater_stealth_mounted`)

| Field | Value |
|---|---|
| **ID** | `H-24` |
| **Domain** | Harness / QA |
| **Category / Title** | `sHarnessShots` `%.6g` Round-Up Past Same-Frame `key_up 0x13` (`bVanityMode` Exit) & `face 0004e28f` Horse Drift (`s_wave3_underwater_stealth_mounted`) |
| **Status** | **PARTLY RESOLVED: shot rounding fixed (`69d1141`, verified vs `R#1394`); horse drift remains (`4–19 u`, run-to-run, `H-31`)** |
| **Backlog** | [`docs/ISSUE_TRACKER.md`](../../ISSUE_TRACKER.md) |

## Summary & Triage Log

In `s_wave3_underwater_stealth_mounted` (`R#1008` vs `V#1010` / 60 Hz `V#996`), `horse_3p_orbit @6894` (`f07494`) shares its frame with `key_up 0x13`; `viblivion_runner.py:906` formats `6535/60 = 108.916666...s` via `%.6g` as `108.917s`, firing 1 frame *after* `R` release snaps `bVanityMode 1->0` (`targetPos.z: +100 -> +fEyeHeight`, shifting player `+42 px` down and cutting off feet, and pitching towers `-25 px` up; scale `0.94x`, not wall collision). Separately, `face 0004e28f` aims at wandering `My Bay Horse` (`+0.0436 rad` yaw -> `~16-17u` south along bridge wall). **Fix:** stop rounding `sHarnessShots` up past the target frame / move `@6894` to `@6892`, and replace `face 0004e28f` with deterministic `tai`/`setangle`

## Evidence & References

[viblivion_runner.py:906](../../../src/vibqa/runners/viblivion_runner.py#L906), [s_wave3_underwater_stealth_mounted.txt:29,291-321](../../../scenarios/scripts/s_wave3_underwater_stealth_mounted.txt#L29), [R#1008 retail_f07494.png](<artifacts_root>/golden/s_wave3_underwater_stealth_mounted/run_1008/retail_f07494.png), [V#1010 vib_f07494.png](<artifacts_root>/artifacts/vib_run_1010/vib_f07494.png), [V#996 vib_f07494.png](<artifacts_root>/artifacts/vib_run_996/vib_f07494.png)

## Detailed Notes (Section D2 — Open Harness / QA / Oracle Items (`H-21`..`H-30`, Strictly in `viblivion-qa`))

- **H-24 (`P2`): `sHarnessShots` `%.6g` Round-Up Past Same-Frame `key_up 0x13` (`bVanityMode` Exit) & `face 0004e28f` Horse Heading Drift (`s_wave3_underwater_stealth_mounted`)** — **OPEN (`viblivion-qa` only, related to `H-22`)**:
  - **Root Diagnosis (`R#1008` vs `V#1010` 240 Hz & `V#996` 60 Hz):**
    1. **1-frame `sHarnessShots` round-up past `key_up 0x13` ([viblivion_runner.py:906](../../../src/vibqa/runners/viblivion_runner.py#L906), [s_wave3_underwater_stealth_mounted.txt:29,317-321](../../../scenarios/scripts/s_wave3_underwater_stealth_mounted.txt#L317-L321)):** `# shot: horse_3p_orbit @6894` (`f07494`) is scheduled on the exact same frame as `key_up 0x13` (releasing `R` after a 42-frame / `0.70 s` hold > `fVanityModeDelay = 0.5 s`). `viblivion_runner.py:906` formats `6535 / 60 = 108.916666... s` with `f"{s:.6g}"` as `108.917 s` (`+0.333 ms` after `rel=26140`), so Viblivion processes `R` release (`bVanityMode 1 -> 0`, `bSnapChaseCamera = true`) 1 frame *before* `HarnessShot_108.917.png`. In `PlayerCharacter::UpdateCamera`, `targetPos.z` snaps from `player.z + 100.0` (chest centered, feet visible) to `player.z + fEyeHeight` (~`+120`, head centered, shifting player **`+42 px` down** and cutting off feet), and pitch snaps from `vanityModePos.x` (`0.0 rad`) to `fLooking` (`+0.06 rad`, shifting distant towers **`-25..-28 px` up**). Player silhouette scale is `0.94x` (confirming it is **not** camera wall collision), `f07452` matches `0 px`, `f07612` 1st-person vertical tower shift is `0 px`, and the earlier 3P orbit `f02355` (`1500 / 60 = 25.0 s`, exact `"25"`) matches `0 px` with feet visible ([R#1008 retail_f07494.png](<artifacts_root>/golden/s_wave3_underwater_stealth_mounted/run_1008/retail_f07494.png) vs [V#1010 vib_f07494.png](<artifacts_root>/artifacts/vib_run_1010/vib_f07494.png) / [V#996 vib_f07494.png](<artifacts_root>/artifacts/vib_run_996/vib_f07494.png)).
    2. **Phase 3 `face 0004e28f` wandering-horse heading drift ([s_wave3_underwater_stealth_mounted.txt:291](../../../scenarios/scripts/s_wave3_underwater_stealth_mounted.txt#L291)):** Phase 3 resets player position via `coc WeyeExterior` + `SetPos 3456 62850 220` (`dXY = 0.00` at frame `6341`, so underwater drift does not carry over), but `0004e28f` (`My Bay Horse`) walks away on its `Travel` package before `face 0004e28f` runs, producing `+0.0436 rad` (`+2.5°`) yaw drift (`-2.667` vs `-2.624 rad`) and `~16–17 u` southward drift along the bridge wall (`Y = 62909.42` Retail vs `62893.55` `V#1010` / `62892.11` `V#996`, `-18 px` horizontal shift).
  - **Status (2026-12-07):**
    - **Part 1, shot rounding: FIXED (`69d1141`).**
      - **Change:** `_fmt_sec_floor` floors shot times to their frame. Unit-tested to `600 s`.
      - **Against the old golden:** `V#1238`/`V#1239` matched Retail framing at `f07494`.
      - **Against the new golden `R#1394`** (captured with the edited script): `R#1394`, `V#1654` and `V#1465` show identical third-person framing at `f07517` (`horse_3p_orbit`, feet visible). [side-by-side](<artifacts_root>/artifacts/evidence/h24_f07517_R1394_V1654_V1465.png)
      - **Script-intent note:** the player stands on the shore, not mounted, at the `horse_3p_orbit` shot, in Retail too. The runs agree, but the scenario may not capture what the label says.
    - **Part 2, horse drift: NOT FIXED by `tai` (kept; harmless).**
      - **Evidence:** against `R#1394` (end `Y 62923`), four runs end `4 / 19 / 5 / 14 u` off (`V#1465` / `V#1591` / `V#1654` / `V#1717`). Pre-edit it was `11–17 u`.
      - **Conclusion:** the drift varies between runs, which is consistent with `H-31` mechanism 2 (AI / physics timing), not with the `face` heading.
  - **Suggested Fixes (Strictly in `viblivion-qa`):**
    1. **Fix `sHarnessShots` rounding / race (`viblivion_runner.py:906` + `s_wave3_underwater_stealth_mounted.txt:29`):** Stop rounding `sHarnessShots` timestamps up past the target frame boundary (e.g., higher precision / floor-truncate slightly before the next frame boundary, or move shots onto the barrier-anchored script clock under `H-23`), and/or move `# shot: horse_3p_orbit` 1–2 frames before `key_up 0x13` (e.g., `@6892`) so it never races vanity-mode release.
    2. **Stabilize Phase 3 heading (`s_wave3_underwater_stealth_mounted.txt:291`):** Replace `face 0004e28f` on the wandering horse with `tai` or explicit `player.SetAngle Z ...` to eliminate the `~16–17 u` `WeyeExterior` position drift.
