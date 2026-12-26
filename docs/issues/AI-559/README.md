# AI-559: Back to the same locked door, and off to a road sign

**AI Play / `rt-play`** · fixed in code and tests

- **The locked door.** In the Brina Cross Inn she walked to one locked room four times and opened its lock twice, only to close it again. The list said "Go through
  Wooden Door". A door she has found locked is now marked in what both models see, and is no longer offered as a way. Standing before it, the move says "Pick
  the lock" with her chances. When the game marks it as a crime it is not offered at all.
- **The road sign.** "Walk to Road sign: Bruma" was on the list, and was refused when she chose it. Signs are left out.

Tests: `tests/test_rt_play_life.py`, `tests/test_play_vision.py`.
