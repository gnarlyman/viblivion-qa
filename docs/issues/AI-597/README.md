# AI-597: She read about the choice when it was already made

**AI Play** · fixed · seen in `rt_life_09`, 1034 to 1270 s

In the Mythic Dawn's caverns Harrow asks for everything she carries. She gave it. Five minutes later she stood at the altar in a robe with a silver dagger, against five agents, and died.

**Causes**

- The quest guide says that she can refuse Harrow, but only in the step after the choice. Before it she read "tell the Doorkeeper: Greet the new day" and nothing else.
- At the altar Decision 2 was 82 percent sure of taking the Mysterium Xarxes. It also said that the plan no longer fits, so she stood by for a new plan. In 74 of 295 such waits it had been at least 60 percent sure of a move.

**Fix**

- The guide tells a choice before she is in it: "You choose next. …". This works for all quests with two ways (14 of them have such a point).
- The entry for the Dagon Shrine says what each way costs, which key opens the shrine, and where the way out is. Checked with the quest's own scripts, doors and keys.
- When Decision 2 is at least 60 percent sure of a move, she makes it. The new plan is written meanwhile.

Tests: `tests/test_play_quest_guide.py` (`test_a_choice_is_told_before_she_is_in_it`), `tests/test_rt_play_life.py` (`test_a_clear_choice_does_not_wait_for_the_new_plan`).
