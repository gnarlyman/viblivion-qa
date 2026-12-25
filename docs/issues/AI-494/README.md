# AI-494: The flooded shaft of the Test of Courage

**Status: FIXED on 2026-12-24, seen live.**

## Seen

`life_01_040` sank down the shaft, where every step turns, and lost the point at its foot, 500 below her. She swam on against the wall above
the tunnel. The trapdoor there lies flat, and its middle is 103 beside its hinge. She looked for it above that.

## Fix

- What counts as turning back is judged in height too.
- Under water she first goes to the depth of what she wants to use.
- A door as high as its own hinge lies in the floor or the ceiling, and is looked for there.
- The world index knows the height of the water in each cell.

Live: `life_01_042` swam through and took the Element (decisions 9 to 21).

`skills.py`, `vision.py`, `world.py`, `protocol.py`. Tests: `tests/test_play_swim.py`.
