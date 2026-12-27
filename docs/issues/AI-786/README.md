# AI-786: Stood before the Sigil Stone and could not reach it

**Type:** AI Play / Navigation. **Status:** fixed in code and tests. From a save shortly before the stone she took it at the first go (`stone_lab_1`). Found on 2026-12-26 in `batch1_neutral_025`.

**Seen:** in Sigillum Sanguis Veyra stopped 207 units from the Sigil Stone. A hand reaches 150. She looked for it from there again and again, for 13 decisions, until it counted as out of reach and the session ended as stalled. The next session started on the same spot and took it with the third move.

**Cause:** a low rim runs round the stone, and she had been stopped by it. For things like altars, whose own body keeps her at a distance, a blocked walk ends up to 210 units away and she aims from there. She did so here, too, and never tried to get over the rim.

**Fix, for every character:** when aiming from there finds nothing and the thing is more than 150 units away, she goes on trying to get closer, once, with the usual jumps and steps aside (`skills.go_to`).

**Tests:** `tests/test_play_walk_world.py` (fails without the fix).
