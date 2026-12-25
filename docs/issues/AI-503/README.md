# AI-503: the Ring of Burden pinned her at the bottom of a well

**AI Play / Looting** · fixed in `src/vibqa/play/loot.py`

## What happened

- The Cheydinhal Recommendation asks for the Ring of Burden in a well. It weighs 150. `life_01` had room for 46.
- What a quest names was always taken, whatever it weighs. Over the limit the game lets her neither walk nor swim. She took it
  twice, could not move, and dropped it.
- The quest went on without the ring.

## Fix

A quest's thing that weighs more than she can take on stays where it is. The result says what it weighs, how much she can take
on, and to put weight away first.

Test: `tests/test_play_loot.py` (`test_a_quests_thing_she_could_not_move_with_is_left_and_said`).
