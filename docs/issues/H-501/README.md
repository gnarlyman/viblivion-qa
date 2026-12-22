# H-501 — Sandbox disabled frame interpolation

- **Domain** — Harness / QA Runner & Scripts / Parity settings.
- **Fixed** in [QA #31](https://github.com/gnarlyman/viblivion-qa/pull/31) (`8ffc07d`). [Sandbox defaults](../../../src/vibqa/sandbox.py) set `[HAVOK] bPhysicsInterpolation=1`. The [INI generation test](../../../tests/test_sandbox.py) passed on 2026-12-20.

## Earlier captures

Before this change, the harness set interpolation to zero. On #115 and fork #16 that made the camera, actors and first-person arms advance in 60 Hz steps. In the [open-fire repro](../G-127/g127_repro.txt) at 240 FPS, [G-141](../G-141/README.md) recorded 4/15 unchanged hand pairs with interpolation off (V#10853/10861) and 0/15 with it on (V#10933/10934).

Check the effective setting before relying on older high-FPS captures. [G-127](../G-127/README.md) still reproduced with interpolation on. At 60 FPS each frame already ran a simulation tick.