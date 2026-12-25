# AI-458: What people want to see is forgotten, and the search does not find it

**Status: FIXED on 2026-12-24, seen live.**

## Seen

`shara_after_056`, after AI-456. Carius' menu now said that Gelebourne's Journal is not in her pack, and she set out for it (decisions 6, 23
and 43). The search offered one copy, in a test cell nobody can walk to. She went to the inn by herself, and there she followed the quest
log back to Carius without the journal (decisions 15 and 35).

## Cause

- What a person wants to see was only told while the menu was open.
- The journal lies in Raynil's room, but the quest switches it on. The search index leaves out everything that is switched off at the start.
- A place she has searched is not searched again. A book that was read and left counted as such a place.

## Fix

- Who wants to see what is written down when the menu shows it, saved with the game, and crossed out once the person has seen it. The goal
  names it until then, and the thing on the list of what is near says who waits for it.
- When such a thing lies near, belongs to nobody and no enemy is about, she takes it without asking the model, once per session.
- Quest things that are switched off at the start are in the index, with "only once its quest has got that far". There are 24. They are not
  counted as supplies or skill books.
- A loose thing that still lies there can be taken, also when she has looked at it before.
- The driver was told more clearly that walking a known way on foot is for when the road itself matters. `life_01_036` walked across the
  province to a place it knew.

Live: `shara_after_057`, decisions 10 to 28. The search led to the journal in Raynil's room. She took it back to Carius at once.

`sought.note`, `sought.says`, `sought.annotate`, `sought.step`, `world._Record.later`, `loot.loot`. Tests: `tests/test_play_sought.py`,
`tests/test_play_world.py`, `tests/test_play_loot.py`.
