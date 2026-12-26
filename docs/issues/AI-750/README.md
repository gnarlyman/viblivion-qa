# AI-750: The planner read the last result twice

**Type:** AI Play / Tokens. **Status:** fixed in code and tests, not yet seen in a run. Found on 2026-12-26 in four sessions.

**Seen:** 140 of 144 requests to the planner held the result of the last action twice: in the list of past actions, and in the look. Past actions also came with counts that only the harness uses (steps, frames, replans). The readiness card listed every piece of bonus gear she always wears and has on.

**Fix, for every character:** The planner gets each of these once or not at all. Bonus gear is named when it is not worn. This is about 1,000 of 18,000 characters a request.

**Tests:** `tests/test_rt_play_life.py`.
