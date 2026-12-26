# AI-564: Finished steps of the plan came back

**AI Play / `rt-play`** · fixed in code and tests

Seen in the tower of `rt_shara_08`:

- The plan said "travel to the Rending Halls, then go to the second door, then to the next door". She went through the second door, and "travel to the Rending
  Halls" was the next step again, because she was no longer there. That rule is for things to do at a place, like searching a body. A door she has gone through
  now ends it.
- "Heal" stood before "travel to the Fury Spike". She was in the tower already and at full health. Healing nothing counted as a failed step, and the travel step
  behind it stayed open, so she left the tower to enter it again. Healing is now done when her health is full, and it does not hide the step behind it.
- "Brew" came up in nearly every plan. With no two ingredients that go together, it is now done at once.

Tests: `tests/test_rt_play_life.py`.
