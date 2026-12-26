# AI-580: Steps that went well counted as failed

**AI Play / rt-play** · fixed in code and tests, not yet seen in the game · seen in `rt_shara_11`

A step of the plan that ended with `gained`, `restored`, `closed`, `foe_gone` and the like was counted as a failure, and the planner was asked for a new plan.
These endings now count as done.

Tests: `tests/test_rt_play_life.py`.
