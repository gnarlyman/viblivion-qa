# ~~R-15: `bhkWorld.cpp:2438` (`fDeltaTime > 166.66667f`) Vanilla Clamp~~

- **Status:** ~~**NON-ISSUE (Harmless vanilla clamp — leave intact)**~~
- **Domain:** Non-Issue (`viblivion` High-FPS Audit)
- **Backlog:** [`docs/ISSUE_TRACKER.md`](../../ISSUE_TRACKER.md)

## Metadata

| Field | Value |
|---|---|
| **ID** | `R-15` |
| **Domain / Category** | Non-Issue (`viblivion` High-FPS Audit) — `BSHavok` World Delta-Time Clamp |
| **Status** | ~~**NON-ISSUE (Harmless vanilla clamp — leave intact)**~~ |
| **Source Location** | `src/BSHavok/bhkWorld.cpp:2438` (`BSTimer` `0.166f * fGlobalTimeMultiplier` clamp & `SetDeltaTime` `isteps` cap) |
| **Verification** | Static audit ([physics_fps_audit.md](../../reports/physics_fps_audit.md)) + 73-scenario 60 Hz sweep & 408 multi-FPS matrix runs (`0` regressions) |

## Summary

`src/BSHavok/bhkWorld.cpp:2438` (`fDeltaTime > 166.66667f`) is a harmless vanilla ms-vs-s unit mix-up because `BSTimer` already clamps `fDelta <= 0.166f * fGlobalTimeMultiplier` and `SetDeltaTime` caps `isteps <= 3` (`<= 4` under `bFixedStepInterp`). Leaving `166.66667f` avoids clipping `PositionPlayer` (`0.16f`) or `fGlobalTimeMultiplier > 1`.
