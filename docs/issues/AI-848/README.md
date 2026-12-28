# AI-848: The escape from a fight outdoors leads into the dungeon she was on her way to

Classified as an **AI play issue**, all characters. Found in the death of `batch1_good_059` (build 398).

## What happened
Quest "Revenge Served Cold", on the way to the Exhausted Mine:

| Turn | Place | Health (of 399) | Choice |
|---|---|---|---|
| 236 | outside, on the road | 399 to 356 | travels on, stopped by `hp_drop` |
| 237 | outside | 329 to 293 | "Break contact along surveyed pathgrid route to Revenge Served Cold" |
| 238 | at the mine | 293 to 275 | goes in through the Wood Door |
| 240 | in the mine | 275 to 176 | travels on past enemies, 1,641 frames |
| 241 | in the mine | 176 to 0 | fights a Goblin Warlord with 741 health |

Nothing was done for her health between turns 237 and 240.

## Cause
`situation_v1/options.py`, `escape_via_travel`: the option takes the first row of the last survey. It is offered outdoors only ("never travel deeper into indoor dungeons"), but it does not look at where that row leads. Here it was the quest's target, inside the mine.

## Fix to make
- An escape goes only to places in the open or to a safe interior. A row that lies behind the door of a place with enemies is no escape.
- After an escape through a door, heal before going on.

## Fix 2026-12-27, first part
Merged in PR #110 (`7521b702`). An escape from a fight outdoors no longer counts the door of a dungeon as its way out; it takes the road or another outdoor place. Covered by `tests/test_situation_v1.py`, not replayed in the game.

**Still open:** healing after an escape through a door, before going deeper.

## Fix 2026-12-28, second part
Turns 238 to 240 were not decided by anybody: the automatic follow-through (`onward`) went on. The run past enemies held for the whole journey and turned off its brakes (a tenth of the health lost, half of it gone, a pursuer). It now ends behind the door, and she decides anew there, with healing among the choices.

Recorded careers: 75 such runs went on behind a door, and 14 of them lost 35 health or more. Unit tests, not replayed in the game.
