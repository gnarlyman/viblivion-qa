# AI-500: asked for a bed in somebody's house, the search led to the somebody

**AI Play / Search** · fixed in `src/vibqa/play/world.py` (`spelled`)

## What happened

- `onward_try_050` had the Dreamworld Amulet and was to sleep in the spare bed in Henantier's house (Through A Nightmare,
  Darkly). It searched for "Bed in Henantier's House".
- Nothing has that name. The search then looks for a person with one of the words in their name, as it should for "Captain
  Burd" (AI-418). It found Henantier.
- The way led to the sleeping Henantier. She looked around him for the bed for 25 decisions and left the quest.
- `life_01_038` had searched for "Bed" in the same room. It lay down after three decisions.

## Fix

- Words after "in", "inside", "at", "near", "from", "beside" or "behind" say where something is. A name in the genitive says
  whose it is. Neither is what is asked for, so neither is taken for a person any more.
- "Bed in Henantier's House" now goes on to the plainer "Bed", which lists the beds, the nearest first.

Test: `tests/test_play_world.py` (`test_a_name_is_found_as_the_game_spells_it`).

## Still open

- The beds in that house are listed as "someone else's: a crime". Kud-Ei allows the spare one, and sleeping in it was no crime
  for `life_01`. The model used it all the same because she had said so.
