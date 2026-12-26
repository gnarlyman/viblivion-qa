# AI-572: She looked for the same thing three times in a row

**AI Play / `rt-play`** · fixed in code and tests

`rt_life_01` looked for "Grummite Shaman" three times running, with both results already before her. Of the two shamans one was dead, and the list did not say so to the
decision model. The plan also said "loot" again and again in a building she had emptied.

What changed:

- **Right after a search, its results are offered**, and not the search again.
- **Of several with the same name the living one is meant.** The list says who is dead.
- **"Loot" in an emptied building** counts as done.

Tests: `tests/test_rt_play_life.py`.
