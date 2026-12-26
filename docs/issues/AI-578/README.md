# AI-578: The logs did not say why she did a step

**AI Play / rt-play** · fixed in code and tests, in use · seen in all runs

A step said what she did, not why, so each odd scene had to be worked out from her positions.

- Each step of a walk now has `because`: the reason and what it is about. For example "at it: brings it under the crosshair" or "goes round the gate".
- Each session ends with `review.json`: where its time went, and what looks wrong. It lists looking in vain, turning back, doing the same again at the same place, standing still, and choices that took long.
- `vibqa rt-play review <session> [--limit N]` prints it, also for older sessions.

Tests: `tests/test_play_review.py`.
