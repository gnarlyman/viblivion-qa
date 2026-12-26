# AI-720: Two fights of 45 seconds under a Mud Crab on a rock

**Type:** AI Play / Fights. **Status:** fixed in code and tests, not yet seen in the game.

**Seen:** `rt_life_47`, decisions 327 to 332. A Mud Crab sat on a rock 240 units above Mazgra. She stood right under it for two fights of 45 seconds and one walk that ended "stuck". Not one blow was struck.

**Cause:** an enemy on another level is left alone after eight seconds with nothing coming of it (`reach._stands_off`). That did not count for enemies nearer than 300 units, and this one was near, but straight up.

**Fix, for every character and both drivers:** one more than 200 units above or below her, and closer to straight up than to the side, counts as on another level too. No blade reaches so far. It stays left alone when she walks on, until it comes nearer by its own steps or is hurt.

**Check on recorded play:** in the last 45 sessions 36 enemies were in such a place for eight seconds. Within the next ten seconds one was hurt and two came to her. The rule lets such a one count again at once.

**Tests:** `tests/test_play_reach.py`.
