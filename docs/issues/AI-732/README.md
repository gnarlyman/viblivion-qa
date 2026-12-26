# AI-732: Walked off a drawn-back bridge and fell 4,000 units

**Type:** AI Play / Navigation. **Status:** fixed in code and tests, not yet seen in a run. Found on 2026-12-26 in `rt_shara_56` (turns 6765 to 6809).

**Seen:** In the plane behind the gate of Skingrad, Shara came out onto the balcony of a side tower and walked over the bridge to the main tower. It ended in the air. She fell from 4,117 to -80 and had 50 of 337 health left.

**Cause:** These bridges are drawn back at first. Each of the two side towers has a lever high up:

- The first lever used brings a bridge between the two side towers.
- The second one takes that bridge away again. From then on, whoever steps out of a side tower's lower door brings the two bridges to the main tower.

The game's path data runs over all three bridges as if they were always there, and the harness believed it. This plane is one of seven that a random gate can lead to.

**Fix, for every character and both drivers:**

- `levers._bridges` finds such bridges in the game data, with the levers that they need (`Gate.locks`, `Gate.until`).
- The ways over a bridge are taken out of the paths while it is drawn back, and put back once she has used the levers (`floorroute._draw`).
- The route search knows what each lever does. A lever is a step of the way like a door.
- The limit of 14 doors for one way went up to 26, because the way through this plane has 18 steps.
- At the door she waits once, 10 s, until the bridge is there (`levers._let_down`).

**Checked with the game's data:** from the tower portal the way now is: up the right tower, lever, over to the left tower, lever, down and out at the lower door, over the bridge, up to the Sigil Stone. It takes 0.01 s to find.

**Open:** Stepping out of the other side tower's lower door afterwards moves the bridges once more. The harness doesn't know that. Nothing on the way leads there.

**Tests:** `tests/test_play_great_gates.py`.
