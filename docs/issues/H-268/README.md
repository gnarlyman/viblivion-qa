# H-268: `@repro` line pacing makes setup FPS-dependent under #115

- **Domain:** Harness / QA Runner & Scripts. The `@repro` engine is new-coke/viblivion#104, and scripts live in `docs/repro/`.
- **Status:** open. Found 2026-12-16 during G-88.

## What happens
- The in-engine `@repro` runner runs one console line per render frame.
- Under #115, physics runs in fixed 1/60 s ticks. At 60 FPS a tick runs between consecutive console lines. At 144 or 240 FPS several lines run before the next tick.
- A script that briefly overlaps two actors (`moveto player`) and then separates them with `SetPos` gets a depenetration push at 60 FPS but not at 240 FPS.

## Evidence
- `docs/repro/pr92/9_g88.txt` on build 163 (#115):
  - At 60 FPS the player and Aelwin end about 1 unit apart sideways (Y 9061.915 vs 9061.762), the walk hits off-centre, and the result is 25.12 u.
  - At 240 FPS both are at Y 9061.813, the walk hits head-on, and the result is 30.23 u.
  - Traced on scratch build 178 (V#9865, V#9866).
- The rewritten `docs/repro/pr115/g88_push_parity.txt` (`moveto player -72 0 0`, then a 0.5 s wait) gives 32.4321 u at every FPS (V#9887, V#9888, V#9889).

## Workaround
- Never let actors overlap during setup.
- Add an `@wait` after moving actors, so the scene settles over whole ticks before the measured action.

## Possible fix
- Document this in `docs/repro/README.md`.
- Optionally, have `@repro` run setup blocks in one frame, or wait a tick after `moveto` / `SetPos`.