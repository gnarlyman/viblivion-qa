# {ID}: Urzara ran and jumped at the wall of Haskill's room for plants outside

**Domain:** AI Play / Gathering. Seen by the user on 2026-12-28 in `batch1_knight_100`, decisions 43 and 44.

## What happened
After the talk with Haskill, `gather` went for the Withering Moon 180 units away. It stands on the other side of the wall. 116 steps and 1,419 frames later it ended `stuck`. The next `gather` tried two more plants behind the same wall: 43 steps, 686 frames. Then Urzara left by the door to Cyrodiil, as planned.

## Cause
- The room is a closed room, but in the game's data it is a part of the open land of the Shivering Isles (cell `00019A52`). The plants of that land count as near, and there are no paths on the map there that would show the wall.
- A walk to a plant used every trick there is for getting past an obstacle, as for a quest door.
- What stopped the walk to one plant was not remembered for the next one behind it.

## Fix
A walk to a plant ends after the usual tries. What stands beside a plant that could not be reached, or behind it where the map has no paths, is left alone.
