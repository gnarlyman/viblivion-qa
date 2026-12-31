# A search by the name of a quest led to what the quest has yet to bring

- **Domain:** Harness / AI play (`quest_things`, `vision`), all characters
- **Seen:** `batch1_good_205` (Elara), quest "No Stone Unturned", turns 230-240 (raw incident #292).

## What happened
The quest waits for Lithnilian's Research Notes. The game data has them in two places: a chest in Deep Bramblepoint Cave, and the Imperial Bridge Inn, where they lie only once the quest has got that far. The search listed both, the nearer one first, though its row said "only once its quest has got that far". The way led to the inn, and from there back to the cave: about 10 turns.

## Fix
What is not in the world yet comes after what is, in the list of a quest's things (`quest_things.rows`, which also gives the text of the goal) and in every search (`vision._survey`).
