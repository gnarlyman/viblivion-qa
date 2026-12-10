# ~~R-13: `bhkCharacterStateSwimming.cpp:118` (`fFactor = 0.0166f`) False Positive~~

- **Status:** ~~**NON-ISSUE (False Positive — leave `0.0166f` untouched)**~~
- **Domain:** Non-Issue (`viblivion` High-FPS Audit)
- **Backlog:** [`docs/ISSUE_TRACKER.md`](../../ISSUE_TRACKER.md)

## Metadata

| Field | Value |
|---|---|
| **ID** | `R-13` |
| **Domain / Category** | Non-Issue (`viblivion` High-FPS Audit) — `BSHavok` Character Swimming Sink Velocity |
| **Status** | ~~**NON-ISSUE (False Positive — leave `0.0166f` untouched)**~~ |
| **Source Location** | `src/BSHavok/bhkCharacterStateSwimming.cpp:49, 118` (contrast with real bugs at lines `43, 78` in [G-87](../G-87/README.md)) |
| **Verification** | Line-by-line static audit ([physics_fps_audit.md](../../reports/physics_fps_audit.md)) + `s_water_swim_horse` / `s_phys_water_plunge_bob_arrow` across `60–240 Hz` + `VRR` (`build_id=102`) |

## Summary

Pre-spotted lead proved to be a **False Positive**: in `src/BSHavok/bhkCharacterStateSwimming.cpp:118`, `hkCharacterMovementUtil::calculateMovement` (`m_gain = 1.0f`) resets `OutVelocity(2)` to `Direction(2)` every frame (line 49), so `kGravity * fGravity * 0.0166f` acts as a constant **FPS-invariant terminal sink velocity**, not an accumulated acceleration. Scaling `0.0166f` by `dt` would make heavy underwater actors sink 4x slower at 240 FPS.
