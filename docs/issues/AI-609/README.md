# AI-609: She left a house she was allowed to search, because it was locked

**AI Play** · fixed · seen in `rt_life_11`

Burd allowed Mazgra to search Jearl's house in Bruma. The door has an Average lock. She had 72 lockpicks, Security 29, and no crime warning at the door. She stood before it three times and left each time, once to report that there was nothing to report.

**Causes**

- On the way to a goal she opened only doors that are free or whose key she has.
- The walk ended "arrived" at the locked door, so the step "travel Jearl's Orders" counted as done.

**Fix**

- When only a lock is in the way, she picks it with Auto Attempt and goes on. This needs a door to another place, no crime or trespass warning, no fight, and enough picks for the lock.
- A walk that ends before a locked door is no arrival. The step stays open.

Tests: `tests/test_play_onward.py` (`test_a_lawful_lock_on_her_way_is_picked`), `tests/test_rt_play_life.py` (`test_a_locked_door_before_the_thing_is_no_arrival`).

**Seen in the game:** in `rt_life_12` she picked the lock 40 seconds after the start, killed both agents, took Jearl's Orders from the basement and showed them to Jauffre.
