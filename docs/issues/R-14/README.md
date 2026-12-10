# ~~R-14: `bhkCharacterStateProjectile.cpp:89` (`mul4(fFallTime)`) False Positive~~

- **Status:** ~~**NON-ISSUE (False Positive — callers already scale `fFallTime` by `afDelta`)**~~
- **Domain:** Non-Issue (`viblivion` High-FPS Audit)
- **Backlog:** [`docs/ISSUE_TRACKER.md`](../../ISSUE_TRACKER.md)

## Metadata

| Field | Value |
|---|---|
| **ID** | `R-14` |
| **Domain / Category** | Non-Issue (`viblivion` High-FPS Audit) — `BSHavok` Projectile Underwater/Cloud Drag |
| **Status** | ~~**NON-ISSUE (False Positive — callers already scale `fFallTime` by `afDelta`)**~~ |
| **Source Location** | `src/BSHavok/bhkCharacterStateProjectile.cpp:89`, `src/Oblivion/Magic/ArrowProjectile.cpp:1177`, `src/Oblivion/Magic/MagicFogProjectile.cpp:344` (contrast with real bugs in [G-86](../G-86/README.md)) |
| **Verification** | Line-by-line static audit ([physics_fps_audit.md](../../reports/physics_fps_audit.md)) + `s_phys_water_plunge_bob_arrow` / `s_phys_ballistic_arrow_drop_push_cam` across `60–240 Hz` + `VRR` (`build_id=102`) |

## Summary

Pre-spotted lead proved to be a **False Positive**: in `src/BSHavok/bhkCharacterStateProjectile.cpp:89`, every caller setting `fFallTime != 1.0f` (`ArrowProjectile.cpp:1177` underwater drag and `MagicFogProjectile.cpp:344`) **already computes an `afDelta`-scaled factor**. Applying `powf(fFallTime, dt / (1/60))` here would square `dt` and make underwater arrows travel 4x too far at 240 FPS.
