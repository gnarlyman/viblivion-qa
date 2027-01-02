# A thing that takes what she carries, and that the quest only counts, was never named

**Domain:** Harness / AI play (`play/quest_uses.py`). Not a game bug.

## Seen
`vanilla_new_knight_067`, steps 12-38, "Unearthing Mehrunes Razor" (`04000ED9`), with both Enchanted Bezoars in the pack.
The way into the Excavated Ruin is shut by a barrier until each of the two Enchanted Pedestals (`04002534`, `0400202C`)
has got one. At step 20 they stood 68 units from the first pedestal, did not use it, walked into the barrier, and went up
and down the whole tower to look for another way in. The planner found the pedestals by itself after about seven minutes.

## Cause
The pedestal takes the bezoar and sets a variable of the quest (`set DL9MehrunesQuest.Bezoar01placed to 1`). `offers` read
only scripts that set a stage.

## Extent (all things in the game data that take something carried and set a quest variable)
Thadon's Wine and Meal (Ritual of Mania), the Sap Pumps (The Hist), the Shackled Skeleton (The Forlorn Watchman), and the
two pedestals. The Gatekeeper's parts (Rebuilding the Gatekeeper) are a choice, and stay with the character.

## Fix
`offers` gives those too, with an endless stage ("one of several"), as `read` does for clues. Each counts as done once used,
since a pump leaves the pipe in the pack.
