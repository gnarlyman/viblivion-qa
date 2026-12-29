# {ID}: Veyra slid off the rock into the lava of the Forbidden Grotto in a fight

**Domain:** AI Play / Fighting, footing. Not a game bug. Found on 2026-12-28 in `batch1_neutral_105`, decision 319, cell `0003AF13`.

## What happened
1. Guarded fight with an Ascended Immortal and a Daedroth on the path, height -2.
2. In the fight Veyra went down the side of the rock: -108, -145, -179, -210. The lowest path of the cave is at -55.
3. A healing spell was cast there, and Veyra fell from -210 to -617 (turns 9383 to 9391). The lava stands at -512.
4. `rejoin_path` was "stuck" with 0 steps twice, and the session ended as stalled. The career went on from `batch1_neutral_105_t09215`, about ten decisions before.

No health was lost: a swimmer keeps the head above it.

## Cause
- Indoors the land has no height, so `lava.mind` does not stop a step toward the lava (known since AI-616). Nothing says in a fight that she has left the rock with the paths and is on its slope.
- `lava.observe` took a place in the middle of the fall for the last dry one: `_dry` was straight above her. The walk back to it was over before it began.

There was no way out in this case: `lava._way_out` finds none within 3,500 units, and the paths are 450 units up. Going back to the save was right.

## Wanted
- In a fight indoors, no step onto a slope that leads down to lava, by the shapes that `footing` already knows.
- `_dry` is a place where she stood, not one she fell through.
- Where there is no way out: say so, and load at once.
