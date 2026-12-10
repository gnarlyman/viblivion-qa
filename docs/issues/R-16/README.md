# ~~R-16: Unbounded Disabling of `bhkCharacterController.cpp:2830` `SUPPORT2` `OutVelocity(2) = 0`~~

- **Status:** ~~**NON-ISSUE / REJECTED NAIVE FIX (causes steep-slope fall-through; use bounded G-93 window)**~~
- **Domain:** Non-Issue (`viblivion` High-FPS Audit)
- **Backlog:** [`docs/ISSUE_TRACKER.md`](../../ISSUE_TRACKER.md)

## Metadata

| Field | Value |
|---|---|
| **ID** | `R-16` |
| **Domain / Category** | Non-Issue / Rejected Naive Fix (`viblivion` High-FPS Audit) — `BSHavok` Steep-Slope `SUPPORT2` Landing |
| **Status** | ~~**NON-ISSUE / REJECTED NAIVE FIX (causes steep-slope fall-through; superseded by bounded [G-93](../G-93/README.md) window)**~~ |
| **Source Location** | `src/BSHavok/bhkCharacterController.cpp:2830`, `src/BSHavok/bhkCharacterStateOnGround.cpp:84-87` |
| **Verification** | Experimental failure caught immediately by `s_phys_jump_slope_fall_damage` (steep `>47°` embankment drop-through); bounded `fHighFpsLandingTime` window in [G-93](../G-93/README.md) passes (`0.00 u` flat touchdown, `0.01 u` steep parking) |

## Summary

Experimentally preserving negative `OutVelocity(2)` *indefinitely* whenever `pp->getManifold().getSize() == 0` caused characters to slide/fall past `> 47°` `SUPPORT2`-only steep embankment faces in `s_phys_jump_slope_fall_damage`. Replaced with the bounded `fHighFpsLandingTime <= 1/60s - dt` landing window in [G-93](../G-93/README.md), which fixes flat midair hover-ooze (`0.00 u` touchdown error) while keeping steep-embankment parking within `0.01 u`.
