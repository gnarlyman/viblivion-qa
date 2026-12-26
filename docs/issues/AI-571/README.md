# AI-571: She pressed a gate's button again and shut the gate

**AI Play / `rt-play`** · fixed in code and tests

In Xedilian the button opened the gate and `rt_life_01` walked through. The plan then sent her back to press it again, which shut the gate.

What changed:

- **A step to a switch whose gate stands open** counts as done, and the planner is told why.
- **A gate itself is no place to go.** She walked up to one twice and found nothing to use there.
- Looking at a gate or at a used switch no longer offers to activate it.

Tests: `tests/test_play_levers.py`, `tests/test_rt_play_life.py`.
