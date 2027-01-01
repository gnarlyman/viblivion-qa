# A lunge in a fight wedges the character behind a leaning plank

**Class:** AI play (harness). **Seen:** `batch1_neutral_218` (Veyra, Vilverin, cell `0001663A`), 12:07:16-12:10:38 UTC, incident #578.

## What happened
- Step 9786-9792: `duel_swing_follow` (forward + run) went west after a bandit, up to 75 units a step, and ended at (-3043, -4290, -1742). That is the gap between the wall and the leaning plank wall `0006BF6E` (`MPlankWall02`).
- From step 9793 to the end the character stayed within 18 x 3 units. About 430 steps with the forward key, in all directions, 28 of them straight back the way in (largest move 4 units), and 19 with a jump.
- 15 failed decisions followed, then `stalled`. The next session (219) loaded an earlier save and is free.

## What is known
- The floor map shows no standing room at that spot (`solid.surfaces`: no height at x <= -3040, y -4260 to -4300). The fight steps do not ask it: only falls, lava and traps are guarded.
- No key gets out of it, so more ways to wriggle will not help.

## Ideas
1. A fight step does not run on to a place without standing room on the floor map.
2. When every direction has been tried without moving, say so at once (`stalled`) and not after 3.5 minutes.

Seen once. Not fixed yet.
