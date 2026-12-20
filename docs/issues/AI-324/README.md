# AI-324: guarded attacks cancelled their own blows

- **Domain:** AI Play Issue (`AI-*`), combat tooling (`src/vibqa/play/skills.py` `attack`).
- **Session:** DeepSeek `20261219_165604_192d`, build 323. Died to a Boar (100 health) at model turn 42.

## What happened

- Guarded `attack` alternates `block` (right button held) and `swing` (left button tapped, then 30 frames).
- Per-step health in skill turns 1321-1404:
  - Swing 1332, then swing 1333: the Boar went 67 to 55.9 during 1333.
  - Swing 1335, then the attack ended: the Boar went 55.9 to 50.3 by 1338.
  - Swing 1402, then block 1403, then swing 1404: no damage. DeepSeek went 55 to 17.
- The strike lands more than 30 frames after the press. Raising the shield on the next step cancels a swing still under way, so guarded swings that a block followed did nothing.

## Fix (harness)

- In guarded style a swing step lasts `GUARDED_SWING_FRAMES = 54` frames, so the strike lands before the shield goes up. Other styles keep 30.
- Test: `tests/test_play_guarded_feedback.py::test_a_guarded_swing_lasts_until_its_blow_lands_before_the_next_block`.

## Status

Harness fix in place; live check pending. The 54-frame figure comes from one session's timings; check per-swing damage live.
