# H-271: the motion-lab tree storm fixture starts in random weather

- **Domain:** Harness / QA Runner & Scripts (`tools/motion_lab`, `tree_storm` and `tree_storm_canopy`).
- **Status:** open. Found 2026-12-16 during G-130.

## Problem
- The fixture plays about 6 s before its first console opens. Only inside that console are the clear-weather pin and the storm applied.
- During those seconds the game is in a randomly picked weather. SpeedTree's wind phase is a running total of wind speed over time, so the phase at capture depends on that pick.
- The pick changes with frame rate, build and run. Sway-path comparisons between runs are therefore unreliable unless both runs started in the same weather.

## Evidence
- G-130 traces (scratch V#416–421): the starting wind speed was 0.0980, 0.1451 or 0.0745 depending on the run, and the phase at capture differed by up to 0.44.
- `main` 164 differed from its own 60 FPS path by 1.53 px at 240 FPS, and two `main` 60 FPS runs differed by 2.0 px.

## Fix options
1. Set `fw` / `sw` for the weather in the fixture's INI, or in the first frames, before gameplay starts.
2. Or measure from a reset: capture only after the storm has run for a fixed time, and compare relative motion rather than absolute phase.
3. Interim: a comment on `tree_storm_canopy` (`tools/motion_lab/terrain.py`) says to compare sway only between runs with the same starting weather.