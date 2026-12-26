# AI-751: The way through the doors was searched anew for every quest

**Type:** AI Play / Speed. **Status:** fixed in code and tests, not yet timed in a run. Found on 2026-12-26 with a profile of `rt_life_51`.

**Seen:** Of 200 seconds, the harness itself computed for 15. Half of that was one search: which doors lead to the place of a quest. The list of goals asked it again for each quest in the log, 3 to 8 ms each time.

**Fix, for every character:** The search stays open for the last 12 spots it was asked from. The next question from the same spot goes on where the last one stopped. It starts anew when the doors, or the way she came in, change.

**Check:** 300 routes picked at random were the same before and after.

**Tests:** `tests/test_play_planes.py`.
