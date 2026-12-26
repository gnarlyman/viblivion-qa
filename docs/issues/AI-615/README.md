# AI-615: She looked for Martin where the last save had him, four times

**AI Play** · fixed · seen in `rt_life_12`, turns 8288 to 8457

The last save had Martin asleep in the West Wing of Cloud Ruler Temple. By the time Mazgra came he was up. She went in and out of that wing four times. Then she asked for "Martin" once more, got Martina Floria, and travelled to the Arcane University.

**Causes**

- Outside the room, the save was believed again. Nothing noted that he was not there.
- A name counted as found when it began with what was asked.

**Fix**

- One who is not where the news had them is looked for elsewhere: first where she last saw them, then where they spend this hour of the day. If neither helps, they are "not known here", and that place is worth another look three game hours later.
- What she saw after a save is newer than the save.
- For people, the whole word must fit. "Necromancers" still finds the necromancer.

Tests: `tests/test_play_whereabouts.py` (`test_who_is_not_where_the_save_had_them_is_looked_for_elsewhere`).
