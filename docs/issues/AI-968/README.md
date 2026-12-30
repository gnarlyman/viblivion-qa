## What happens
The game broke the scene of "The Lady of Paranoia" for Veyra (G-214, a bug of the original game). The quest still points at the torture chamber, and Veyra came back for it 16 times within 54 game hours (`batch1_neutral_152` to `157`). Each new plan knew nothing of the visits before it.

## Cause
A spot that a script waits for is struck off once visited. A place that a quest only *points at* had no such memory: the survey, the offered move "Go on with the quest" and the journal's "travel â€¦ goes to that spot" sent the character there again.

## Fix
`quest_spots` counts the visits per quest and stage, kept with the storage state across sessions. After five without news the quest is left alone for 24 game hours, then one look a day. A new stage starts afresh. In 160 recordings one other quest took more than two visits; it moved on at the fourth.
