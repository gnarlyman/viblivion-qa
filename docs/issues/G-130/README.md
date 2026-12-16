# G-130 — On the #113+#115 stack, tree sway follows a different path at 120 FPS than at 60 FPS (`main` doesn't)

**Status:** Open candidate. Found 2026-12-15 by the G-124 motion lab check; not investigated.

**Domain:** Game Issue (high-FPS parity) / Rendering, SpeedTree wind. Introduced by fork PR gnarlyman/viblivion#16 (#113 + #115); not by the G-124 fix.

## Evidence
Motion lab, scratch home `E:\ViblivionQA\scratch\g124_motion_20261215`, fixture `tree_storm_canopy` (Bravil planter tree, noon, thunderstorm, looking up at −40), still camera, shim at 60 and 120 FPS.
- **`main`** (scratch build 8 = build 151): the canopy moves at about 2.2 px/s, and its 120 FPS path matches its 60 FPS path within 0.10 px.
- **#16 without the G-124 fix** (scratch build 9 = 161) and **#16 with the fix** (scratch build 10 = 175): the canopy moves at about 5.6 px/s at 120 FPS, and the path is 4.4 px off their own 60 FPS path. 161 and 175 are identical, so the cause is the stack itself, not the fix.
- There is no stutter or freeze, and no frozen or missing-flow frames. The motion is smooth but different.
- Run IDs are in the scratch DB (V#356–379, 2 runs per build per FPS). Per-run numbers are in `C:\Users\mschon\AppData\Local\Temp\claude\s\114935521174\scratchpad\w4\summary.md`.

## Likely area (unverified)
- #115 moves SpeedTree wind to the display rate while the simulation runs at 60 Hz. If wind time advances per rendered frame, the sway phase would depend on the frame rate.
- Next step: compare #113 alone and #115 alone in the same fixture to see which PR causes it.

## Not checked
- Whether a player would notice it: the movement is sub-pixel per frame.
- Retail parity.
