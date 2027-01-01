**Domain:** AI play (harness). Not a game bug.

**Seen by the user** in `vanilla_new_knight_055` (Mograsha, Swampy Cave, Dry Rock Run, 2027-01-01 12:41-12:46): running in circles.

**What happened:** `attack 0004D079` three times in a row (steps 173, 174, 176), each `timeout` after 2,700+ frames, no blow struck. She ran a ring of about 150 units around (-6740, -100) while the troll idled 2,400 units away behind rock.

**Cause:** the troll stands in a part of the cave that the path grid does not join to hers (474 nodes against 101). One gets there only over a ledge and down a drop. The chase of the duel knows the path grid alone. Without a way it took the last path point plus a straight line of 2,500 units through the rock for a route, hit the wall, was sent back to the point, and so on. `travel` to the same troll found the way at once, because the walker knows drops.

**Fix:** `play/approach.py`: an enemy far off, out of sight and not joined by the paths is walked to by the walker first; the fight begins on arrival.

**Lab** `lab_cir1` from `vanilla_new_knight_055_t07308`, the same order: killed after 1,345 frames, 25 health lost.
