**AI Play Issue (harness).** Raw incident 311, `vanilla_new_good_028` and `_029` (Brienne), 2026-12-31. Follows AI-1084: the pillar of Vahtacen is open now (seen live, 028 step 75), but Brienne did not go down the stairs below it.

## What happened
Every walk to the door `0004B77E` at the foot of the stairs, 25 m away, led out of the hall to a hidden door at the other end of the ruin (`00099B1D`) and ended `same_blocked_route`, eight times.

## Cause
- Three invisible boxes (`CollisionBox01`, `000094B6`-`000094B8`) lie over the stairs so that nobody jumps in. The pillar's script takes them away with the fourth spell (`MG10PillarJumpProofingRef.Disable`).
- Our map of solid things (`play/solid.py`) shows a place as it was made and kept the boxes for good. So no way was found from the stairs to the paths, and the walk took the path point whose height is nearest to that of the door, 4,000 units away.

## Fix: "what stands here now?", owner `play/nav/cleared.py`
- A save marks each thing that the game has switched off. The map leaves those out, from the next save on.
- A room with a door that no path leads to has its floors looked at again without them, once for each change (3-4 s, for 2 to 5 rooms of each character).

## Checked
- `lab_pil7` from `vanilla_new_good_028_t01746` (first save after the puzzle): `go_to 0004B77E` arrived after 237 frames, then in Vahtacen Lorsel.
- On the save before the puzzle nothing changes.

## Open
- Things that a script switches **on** later are still missing on the map.
- When no way is known, a walk still goes to the path point of the nearest height, wherever that is.

## Came back on 2027-01-01, mended in #509

- `vanilla_new_good_059` was sent to the hidden door `00099B1D` twelve times and gave the quest up (incident 310).
- Since AI-1192 (#494) the map knows that the stairs are a part of the pillar that moves, shut at rest. So the way down counted as barred by something without a known switch.
- Now: if a thing that the game has switched off lay on that way, its script has opened the rest too. Checked with the save of 059: from three places the way leads down the stairs.
- Not seen live yet.
