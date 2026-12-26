# AI-593: She walked to her chest and stored nothing

**AI Play** · fixed · seen in `rt_shara_15`, 193 to 221 s

The plan said "stash Northwind, Witsplinter, robe and spare amulets". She crossed Chorrol to the Fighters Guild tower where her chest is, and left again with all of it.

**Cause**

`rt-play` had no step for it. The planner could only write "travel" to the tower, and that was done on arrival. It also did not know which chest is hers, or what is in it.

**Fix**

- `stash` is a step of its own: go to her storage, go to the chest, put the spare gear in. Arriving does not end it.
- The planner sees `your_stash`: where it is, what it holds, and what would go in.
- The step is dropped with a reason when she has no storage or nothing to put away. Things that are for sale stay with her.

Tests: `tests/test_stash.py` (the last three), `tests/test_rt_play_life.py` (`test_a_step_to_store_things_walks_there_first_and_ends_with_the_deposit`).
