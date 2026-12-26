# AI-604: She went to her storage twice and put nothing in

**AI Play** · fixed · seen in `rt_shara_16`, 691 to 708 s and 862 to 911 s

Shara was to store spare jewelry in her guild tower. She walked in, and straight out again. Later she did the same once more: about 65 seconds for nothing.

**Cause:** a walk may end with a door, and using a door has no outcome of its own. No outcome counted as "done", so the step was over inside the tower door, before the chest.

**Fix:** a walk that serves another step (store, talk, search) never ends that step. Only the thing itself does.

Test: `tests/test_rt_play_life.py` (`test_a_step_to_store_things_walks_there_first_and_ends_with_the_deposit`).
