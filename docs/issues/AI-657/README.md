# AI-657: Steps without the thing they are for, and quests with nowhere to go

**AI Play / Planning** · fixed in code and tests, not yet seen in the game · found on 2026-12-26 in `rt_life_23`

- The plan said "travel Martin", and in words "once the stone is secured". She did not have the stone, and rode to Martin without it.
- "Go on with the quest The Antipodean Hammer" was chosen four times, twice in the middle of Oblivion. Those who can tell of it live in the Shivering Isles, so each time she only looked for the title and found nothing.

**Fix, for every character:**

- A step can name what she must carry for it (`needs`). Without that thing the step is left out, and the planner is told why. A name that is no thing in the game holds nothing up.
- A quest is offered only when there is a way on from where she is.

Tests: `tests/test_rt_play_life.py`, `tests/test_play_codex_driver.py`.
