# G-141: first-person arms animate at 60 Hz above 60 FPS on #115

- **Domain** — Non-Issue / Harness settings on #115 and fork #16.
- **Status:** **CLOSED 2026-12-16 — Non-Issue (harness artifact, [H-501](../H-501/README.md)).** Originally: OPEN, minor. Found 2026-12-16 while fixing [G-127](../G-127/README.md).
- **Original observations**
  - In [G-127's original repro](../G-127/g127_repro.txt), the "every 4th pair identical" pattern came from the first-person hands, not a flame.
  - With the open-fire repro at 240 FPS, the hand region of 15 consecutive shot pairs is unchanged in 4 on #16 b175 (V#10853) and on the G-127 fix b223 (V#10901). On `main` b164 (V#10862) it is unchanged in 0.

## Resolution (2026-12-16)

- **Cause:** the old harness wrote `[HAVOK] bPhysicsInterpolation=0` for every viblivion run (`src/vibqa/sandbox.py`, `VIBLIVION_PARITY_SETTINGS`). QA commit `8ffc07d` restored the game default of 1 (`FpsUnlock.cpp:196`).
- **With interpolation on,** b175 shows 0/15 unchanged hand pairs at 240 FPS (V#10933, V#10934), against 4/15 with it off (V#10853, V#10861).
- **The first-person skeleton is already interpolated:** `PopulateSimPlayerState` sets `firstPerson3D`, `CaptureTick` captures it and `PresentEntity` interpolates every bone.
- **G-127 is different:** its fire still steps with interpolation on (4/15 on V#10933, V#10939). The G-127 fix gives 0/15 there (V#10941, V#10942), so G-127 stands.