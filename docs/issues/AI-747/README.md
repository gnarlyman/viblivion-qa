# AI-747: A request about the old plan replaced the new one

**Type:** AI Play / rt-play planner. **Status:** fixed in code and tests, not yet seen in a run. Found on 2026-12-26 in `rt_life_51`.

**Seen:** Margarte had agreed to hire the three men of the Fighters Guild. The plan was: brew, then tell Vantus Prelius in Leyawiin. After the brewing Mazgra left for Modryn Oreyn in Chorrol. The visit to Vantus was gone, and she came back for it eight minutes later, after a locked door in Chorrol.

**Cause:** While the new plan was being written, she began the last step of the old one. That set the request "the last steps are under way: plan only what comes after them". The new plan arrived, and the request stayed. Two moves later the planner was asked for what comes after the new plan, and its answer replaced the open step.

**Fix, for every character:** When a new plan is taken over, requests that were about the old one are dropped: "the last steps are under way", "the plan no longer fits", "no move stood out", and "a step failed" unless the new plan has the same step. Requests about the shop she stands in, her load and an answer she waits for stay.

**Tests:** `tests/test_rt_play_life.py`.
