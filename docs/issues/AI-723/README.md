# AI-723: A stand-off a step short of the enemy

**Type:** AI Play / Fights, Navigation. **Status:** fixed in code and tests, not yet seen in a run. Found on 2026-12-26 in `rt_life_48`.

**Seen:** Mazgra stood on a rock about 100 above a bear. Both held their guard, 171 apart with a reach of 181. Nobody moved for 361 steps, and later for another 110. The fight cost about 150 health.

**Causes:**

1. The guard against falls (AI-703) left out every step forward. The map had floors below the land there: the faces of the rock deep in the ground. So a drop of 100 looked like one of 250.
2. In a fight, any drop higher than a jump was refused, even one with an easy way back up.
3. The duel strikes from 20 units inside its reach. When it was held up between that line and its reach, it neither struck nor noticed that it was stuck.

**Fix, for every character and both drivers:**

- `solid.py`: there is no floor under the land. This also holds for the route search. The kept crossings of the planes and towns are worked out anew (`crossings.py`, version 4).
- `edges.py`: in a fight she goes forward down a drop that does not hurt (up to 500) when a way leads back up from where she lands. Steps back and aside stay as they were.
- `duel.py`: held up within her reach for 20 frames, she strikes from where she stands.

**Checked** with the recorded stops of four sessions: the steps toward the bear are free now. The stops at the lava and in the Sigil Keep stay, for no way leads back up there.

**Tests:** `tests/test_play_edges.py`, `tests/test_duel_kinds.py`.
