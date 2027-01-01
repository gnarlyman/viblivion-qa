**Class:** AI play issue (quests, searching bodies). Its cause is the game issue G-218.

### What happened
`vanilla_new_evil_025` (Veyrala) went back to the wreck of the Emma May four times in 26 minutes for the Small Key of Gable the Traitor (`000366BB`), which "The Forlorn Watchman" waits for. Gable is dead, and the body has sunk through the ground (G-218). The search said "wrong floor", the way there said "no safe route", and the news went on that "By the game data Gable the Traitor has it".

### Checked in the game
`lab_sunk2`, from the save `vanilla_new_evil_024_t22159`: at the place of death, where the game still says that Gable is, there is nothing to see or to search.

### Fix
One question with one owner, `play/sunken.py`: can anybody still get at this body? It compares where the limbs lie with the land there, or with the lowest path of a room. The answer is kept with the save and asked anew whenever the body is drawn near.
- A walk or a search for such a body ends at once and says why.
- The survey marks it as out of reach.
- A quest that waits for what only such a body had is left, and the planner hears why.

On twelve recorded sessions with 90 torn bodies it names exactly the 9 that sink.

### Still to see
A character that leaves such a quest, in a live career.

## Verified live (2026-12-31, `vanilla_new_evil_060` turn 35)

- Upon reading `sunken.WHY` for Gable the Traitor (`000366BB`, **G-218**), Veyrala immediately set `"The Forlorn Watchman"` aside (`"Gable's body is inaccessible. Leave the Watchman for now."`) instead of returning to the wreck, and moved on to Alteration training and alchemy (`raw_incident #476` deduplicated to `G-218`).
