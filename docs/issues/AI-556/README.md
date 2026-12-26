# AI-556: 24 clicks to look for something to repair

**AI Play / `rt-play`** · fixed in code and tests

In `rt_shara_08` the next step of the plan could not be done, because the shop was shut. The step after it, "repair", was offered instead. Nothing she wore
needed it, so she went through her whole pack for nothing. The check for that ([AI-551](../AI-551/README.md)) looked only at the first open step.

Every step of the plan has the same check now. A later one that would come to nothing is not offered, and stays in the plan for its turn.

Tests: `tests/test_rt_play_life.py`.
