# AI-700: No step to put on what a door asks for

**AI Play / Quests** · fixed in code and tests · found on 2026-12-26 in `rt_life_43`

Mazgra took the Bands of the Chosen from Kathutet. The door to the Forbidden Grotto opens only for somebody who wears them. The plan said so, but had no step for it, and the place counted as shut off. Mazgra walked to and fro for 110 seconds, until the decision model found the bands in the pack.

**Fix**, for every character and driver:

- When she uses a door that asks for something to be worn, and she carries it, she puts it on first.
- Such a place no longer counts as shut off. Only a thing that she does not have shuts it.
- What the game says about a thing she puts on ("The Bands glow red briefly...") is closed, so the pack does not stay open behind it.

Tests: `tests/test_play_told.py`, `tests/test_play_loot.py`.
