# She walks into the lake for a chest that is reached through Wellspring Cave

**AI Play** · `batch1_knight_058` and `_059`, quest "A Mage's Staff", 2026-12-27

**Seen:** the Unfinished Staff lies in the Stone Chest `00099A10`. Urzara took the map to Wellspring Cave, went in, came out by the same door, walked over land and ended in the water of Lake Rumare (`_059`, turns 46-57, `entered_liquid`). The session before it did the same again and again.

**What the game data says:** the cave has two doors to the open.

| Door in the cave | Comes out at | To the chest |
|---|---|---|
| `000156D9` | (64486, 60088) | 11,300 units, with water between |
| `00053FB5` | (54751, 54322) | 1,900 units |

**What the harness told her** (turn 51, in the cave): the way out is `000156D9`, with 11,271 units to walk from there. It never named `00053FB5`.

**To find out:** why `World._routes` prefers the first door, and whether the walk after it is known to cross water. Saves: `batch1_knight_058_t03895`, `_t04521`.

Related: AI-590 (the way to that cave).

## Cause and fix, 2026-12-28
- `_outward` counted at most 6,000 units of the ground outside, so the door beside her won, although no path leads from there to the chest.
- `_interior_detour` skipped the chest, because the game itself listed it, and it only looked within 110 units of a door.
- All three are fixed. The way through a cave is now also found from a distance, when there is water between.

Replay `lab_ai852b` from `batch1_knight_058_t07688`, build 398: through the cave to the chest in 8 actions, no swimming, 338 of 338 health. `lab_ai852`, without the rule for the distance: stuck below the cliff.
