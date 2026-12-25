# AI-443: Silence was taken for an answer

**Status: FIXED on 2026-12-24 in code and tests. Live evidence is still to come.**

## Seen

In 14 conversations of these careers nobody said a word when she spoke to them. Three were asleep and only woke up. Others were in motion
and had left the crosshair as she pressed the key. Every time `ask` ended with "greeting_only", and often she drew a wrong conclusion:

- `shara_after_043`, 57: "Burd offered no lead".
- `shara_after_014` and `onward_try_010`: "Pinarus offered no follow-up", after the lions of A Rat Problem.
- `life_01_034`, 202: Bittneld was asleep. She spoke to him again by hand, and he had the last testimony.

## Fix

Up to three times she walks up and speaks again, unless the person has gone through a door. If that does not help, the answer says that they
did not hear her.

`talk.ask`. Test: `tests/test_play_talk.py`.
