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

## Third case: Brienne 054 in Miscarcand, Morimath (raw incident #598, main quest)

During the fight of turn 751 Brienne stepped backwards between two stone blocks at (-1127, 5770, -1597). From 14:08:50 on no step moved them by more than 2 units: 13 `travel`, 3 `rejoin_path`, 2 `go_to`, 1 `retreat`, 1 `move back`. A Dread Zombie stood before the gap. Three fights against it ended as `hopeless` after 6 blows, although they dealt 133 and took 21: it heals 4.5 per half second, and only what comes into reach can be hit from there.

Earlier cases: Veyra in Vilverin (#578) and at the bridge blades of Fanacas (3126, -480).

## 2027-01-01: who is wedged ends the session (#495)
`strand.py`: keys pressed to five of eight sides, 60 s in all, without leaving 24 units → `wedged`; the session ends and the career goes on from a save made before the spot. Not when over-encumbered. Checked on about 1,500 recorded chapters: three cases end, all real ones; nobody who got free alone (longest after 43 s) is ended. In soak, unverified live.

Open: a drop into a pocket without room to stand is not yet seen as a hole beforehand (`edges.py`; 3 cases in 1,500 chapters).
