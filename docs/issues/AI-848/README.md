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
