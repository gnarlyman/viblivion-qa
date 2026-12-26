# AI-754: The route over open land ended a session with an error

**Type:** AI Play / Navigation. **Status:** fixed in code and tests. Found on 2026-12-26 in `rt_shara_62`.

**Seen:** The session ended with `TypeError: '<' not supported between instances of 'int' and 'NoneType'` in `ground.py`.

**Cause:** The search for a way over open land sorts its next steps by cost, and by place when two cost the same. The goal had no place that can be compared. So the search failed whenever another step cost exactly as much, which happens when the goal lies right on a corner of the land.

**Fix:** The goal has a place that sorts like any other.

**Tests:** `tests/test_play_ground.py`.
