# G-106: Activating Thin-Branched Alchemy Plants Rapidly Flickers Crosshair Indicator Between Plant and Nothing

| Field | Value |
|---|---|
| **ID** | `G-106` |
| **Domain** | Game Issue (candidate) / UI & World Picking (Crosshair Activation) |
| **Category / Title** | Activating Thin-Branched Alchemy Plants Rapidly Flickers Crosshair Indicator Between Plant and Nothing |
| **Status** | **OPEN — user-reported; needs Retail parity & picking raycast/collision check** |
| **Backlog** | [`docs/ISSUE_TRACKER.md`](../../ISSUE_TRACKER.md) |

## Summary & Triage Log

User-reported 2026-12-12: trying to activate alchemy plants (`TESFlora` / harvestable `TESObjectACTI` flora) in the exterior world and caves can be difficult on plants with thin protruding branches/stems. When placing the crosshair over those thin parts, the activation prompt/indicator switches rapidly back and forth between the plant and nothing, differing from expected Retail `1.2.0416` behavior.

Candidate areas to check against Retail `1.2.0416`:
- Crosshair activation raycast / Havok phantom or Gamebryo `NiPick` mode (`BOUND_INTERSECT` vs `TRIANGLE_INTERSECT`, sub-pixel/animation sway, or Havok `bhkSimpleShapePhantom` / raycast hit filtering on animated flora meshes).
- Recent picking changes on `main` ([PR #34](https://github.com/new-coke/viblivion/pull/34) / `G-22` `NiCollisionTraversals` triangle-pick distance scaling; [PR #76](https://github.com/new-coke/viblivion/pull/76) / `I-07` console picking).
- High-FPS (`TES4_FPS_UNLOCK`) per-frame raycast / flora wind-animation interaction or `InterfaceManager` target-retention hysteresis.

## Evidence & References

Reported 2026-12-12; check relation to [PR #34](https://github.com/new-coke/viblivion/pull/34) (`G-22`) and [PR #76](https://github.com/new-coke/viblivion/pull/76) (`I-07`).
