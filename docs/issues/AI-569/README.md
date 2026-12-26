# AI-569: Nobody knew that the quest had put its book into a desk

**AI Play** · fixed in code and tests

"Bruma Recommendation" needs the Manual of Spellcraft from Jeanne's desk. The quest's script puts it there when the quest begins, so the game data shows only a copy in a
test room. `rt_shara_09` went round the guild in circles, then flew to Cloud Ruler Temple, where another copy lies.

What changed:

- **What a quest's script puts into a chest is known** to be there. That is the case for 31 of 168 things that quests ask for.
- **A search for the thing by name** finds the quest's own copy first.
- **What lies in a merchant's chest** is no longer offered. Nobody can open that chest.
- J'skar also shows himself to someone who casts Dispel on him. Nothing in the game says so, so that no longer counts as another way to go on.

Tests: `tests/test_play_quest_things.py`.
