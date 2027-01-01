# AI-play: a flooded corridor beyond the last path point, and a ranged spell under water

**Domain:** AI play (harness), not a game bug. Raw incidents 624, 628.

**Seen:** `vanilla_new_evil_089`, `_090` (Nornal, `0001664D`, quest "The Coldest Sleep"). Sunken Chest `0001755B` lies 1,000 units beyond the last path point, behind locked Gate `00025D59`.

1. "No connected path down" from every spot of the hall, and no way out of the pool (walks to the key in Nornal Ageasel pushed at the gate).
2. Auto Attempt closed the lock menu and cast *Open Average Lock* six times. The game refuses it: `Actor::CheckCast` lets nobody who swims cast a spell with a target effect.

**Fix:**
1. `nav/near.py` `_through_water`: where an end of the way lies in water without a path point at its level, the way goes to the nearest path point that lies in the water, and from there she swims. Measured over all flooded interiors: 26 of 780 ways change, none gets lost.
2. `quests/struck.py` `spells`: who swims has only touch spells.

**Open:** with 3 picks the lock is still "not worth a try" (37 %, the limit is 50 %); the way is then the Rusty Key in Nornal Ageasel.

## Second part: the way out (#508, 2027-01-01)

- With #507 the way in worked, the way out of the pool hung at x = -3310.7. A thin arch lies over the passage there, and the height for a swimmer was taken from above it.
- `footing.opening` now follows all passages with room from column to column and leaves out those above the water line.
- Not seen live yet.

## Seen live (2027-01-01)

`vanilla_new_evil_096` t172-212: in and out of the pool of Nornal several times. The chest is not reached yet: a hidden door before it, see AI-1207.
