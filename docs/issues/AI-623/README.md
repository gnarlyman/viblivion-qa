# AI-623: She took the wrong one of two doors with the same name

**AI Play** · fixed · seen in `rt_shara_21`, turns 1376 to 1580

In the Rending Halls Shara had two doors to "The Chaos Stronghold" to choose from. One leads up to the Sigil Stone (`0002B055`), one back to the ground floor (`0002B054`). She took the one to the ground floor and had to climb again.

**Cause, in two parts:**
- She had a list of the doors to take. A fight drove her back through one of them, and the list was dropped because it looked only at the doors still ahead.
- The two moves had the same text, so the decision model could not tell them apart.

**Fix:**
- The list is also searched backwards. It goes on from wherever she stands on it (`floorroute.pending`).
- While there is a list, each door move says whether it is the next door on her way, a later one, or not on her way (`moves.on_the_way`).

Tests: `tests/test_play_floorroute.py` (`test_pending_follows_progress_and_clears_on_arrival`), `tests/test_rt_play_life.py` (`test_two_doors_of_one_name_are_told_apart_by_the_way_she_is_on`).
