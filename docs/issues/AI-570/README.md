# AI-570: She looked for a quest's title as if it were a place

**AI Play / `rt-play`** · fixed in code and tests

In `rt_life_01` the plan said "travel A Better Mousetrap: follow the quest marker" five times. That is the title of the quest, there is no marker, and the search found
nothing.

What changed:

- **The search says so** and quotes the journal, which names what to look for: the Focus Crystals.
- **The planner is told** to name the person, thing or place the journal is about.

Tests: `tests/test_play_quest_things.py`.
