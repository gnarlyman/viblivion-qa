**Classification:** AI Play Issue (not a game bug)

## What happens
"Corruption and Conscience", stage 90. The character has read the Suspicious Letter (`0003C37F`) in Ulrich's quarters and needs to bring it to Garrus.
- `batch1_knight_038`, turn 94: she stands before the letter, the game offers "Take", and our rule writes "Taking is unavailable. Choose Exit to leave the book here."
- Turn 106: `loot 0003C37F` from beside the letter gives `skipped: {"owned": 1}`.
- `batch1_knight_038`, `_046`, `_047`: Garrus answers "I don't see anything here we could use to incriminate Ulrich. You must return with something more tangible." `ask` reports `needs_item: Suspicious Letter`.

The other 24 `loot` tries at the letter ended `out of reach` (AI-821). With AI-821 fixed, every character would come to this refusal next.

## Cause
A quest's own thing may be taken unseen (`quest_things.to_take`, AI-495, AI-553). `quest_things` learns what a quest waits for from scripts only. Garrus's line `0003C33A` asks for it in its conditions instead: `GetStage MS10 >= 90`, `GetItemCount MS10UlrichLetter == 1`. For this quest `quest_things.load` has nothing at all.

In the master file 79 quests have a line that asks for a thing and sets a stage, and for 47 of them at least one such thing is unknown to the rule. Some of those are ordinary goods (gold, bear pelts), which should stay out.

For a lawful character there is a second obstacle. She steals only when the quest has no other way on, and these count as other ways although they are none:
- line `0003C350` (stage >= 80), which the game never gets to at stage 90, because the earlier line `0003C34C` of the same topic always answers first
- the deaths of Ulrich, Garrus, Llevana and Aldos

## Fix (PR #96)

- `quest_things` reads what a line of dialogue asks for, for things the game marks as quest items.
- Another way on no longer counts when an earlier line of the same topic always answers first, or when somebody who starts no fight would have to die for it.
- Beside such a thing `rt-play` offers "Take", which takes it unseen if it is somebody else's. Before, it offered only to walk to it and to open it.

Checked with the real master file and map: all three characters may take the letter at stage 90.
