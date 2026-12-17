# G-106: Activating Thin-Branched Alchemy Plants Rapidly Flickers Crosshair Indicator Between Plant and Nothing

| Field | Value |
|---|---|
| **ID** | `G-106` |
| **Domain** | Game Issue (candidate) / UI & World Picking (Crosshair Activation) |
| **Category / Title** | Activating Thin-Branched Alchemy Plants Rapidly Flickers Crosshair Indicator Between Plant and Nothing |
| **Status** | **OPEN — NOT REPRODUCED 2026-12-16: `main` matches Retail frame for frame on held and swept aim at 60/240 FPS; needs the user's exact setup** |
| **Backlog** | [`docs/ISSUE_TRACKER.md`](../../ISSUE_TRACKER.md) |

## Summary & Triage Log

User-reported 2026-12-12: trying to activate alchemy plants (`TESFlora` / harvestable `TESObjectACTI` flora) in the exterior world and caves can be difficult on plants with thin protruding branches/stems. When placing the crosshair over those thin parts, the activation prompt/indicator switches rapidly back and forth between the plant and nothing, differing from expected Retail `1.2.0416` behavior.

Candidate areas to check against Retail `1.2.0416`:
- Crosshair activation raycast / Havok phantom or Gamebryo `NiPick` mode (`BOUND_INTERSECT` vs `TRIANGLE_INTERSECT`, sub-pixel/animation sway, or Havok `bhkSimpleShapePhantom` / raycast hit filtering on animated flora meshes).
- Recent picking changes on `main` ([PR #34](https://github.com/new-coke/viblivion/pull/34) / `G-22` `NiCollisionTraversals` triangle-pick distance scaling; [PR #76](https://github.com/new-coke/viblivion/pull/76) / `I-07` console picking).
- High-FPS (`TES4_FPS_UNLOCK`) per-frame raycast / flora wind-animation interaction or `InterfaceManager` target-retention hysteresis.

## Evidence & References

Reported 2026-12-12; check relation to [PR #34](https://github.com/new-coke/viblivion/pull/34) (`G-22`) and [PR #76](https://github.com/new-coke/viblivion/pull/76) (`I-07`).

## 2026-12-16 investigation: not reproduced; `main` matches Retail frame for frame

- **Paired scenario:** `s_g106_wisp_burst` holds still for 40 frames, then sweeps the mouse 1 px per frame across two Wisp Stalks, with a screenshot every frame (181 shots).
  - The prompt pattern is identical frame for frame on Retail (R#10930, R#10932) and `main` 164 (V#10929, V#10931).
  - Each stalk gives one clean 3-frame "Wisp Stalks" prompt and no on/off flicker.
- **Per-frame crosshair-target checks** (`@expect GetCrosshairRef`):
  - Lavender, Wormwood, St. Jahn's Wort, Lady's Smock and Wisp Stalks, indoors and outdoors, with AI on and off, at 60 and 240 FPS: V#10910, V#10917, V#10918, V#10919, V#10936, V#10937.
  - Every hold and sweep is a single unbroken hit or miss.
- **60 vs 240 FPS:**
  - At 240 FPS the right stalk is selectable over a smaller aim range (about 0.5° against 2.2°).
  - An instrumented build (224, not pushed) shows the hit depends on the triangle at the edge of the cap and flips once at camera height ≈ 7113.65. At 240 FPS the first-person camera seemed to start about 0.2 u higher after the pitch change. **Correction:** that was a script artifact. The exploration used frame waits, so at 240 FPS the pitch changed 0.21 s after `SetPos` against 0.83 s at 60, while the player was still settling. With game-time waits, 60 and 240 FPS match within 0.01 u (V#10995/V#10998 vs V#10996/V#10999), and `player.GetPos Z` is identical on `main` 164 (V#11001 vs V#11002).
  - This gives one clean switch, not flicker. The 0.2 u camera offset is not traced.
- **Most likely explanation (code reading, original-game behaviour):** `HUDInfoMenu::SetInfoForRef` fades the name fully out on any one-frame miss before it fades back in, and the fade is timed in seconds. A ray grazing a thin branch while walking or turning blinks the prompt, in Retail too.
- **Not tested:** walking head-bob. Without the user's FPS cap, location, plant and motion, the issue stays open as unreproduced.
- **Not related to G-132:** crosshair picking uses `ViewCaster::activatePick`, not the console pick.
- Scratch files: `E:\ViblivionQA\scratch\g106\` (local).