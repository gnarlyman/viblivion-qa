# AI-763: Found armor stayed in the pack because a lesson came up over the inventory

**Type:** AI Play / Gear. **Status:** fixed in code and tests. Found on 2026-12-26 in `start_03_001`.

**Seen:** Mirelle took a Rusty Iron Cuirass and Greaves from the first chest of the tutorial, and fought on in sack cloth. Her planner wrote "equip the Rusty Iron Cuirass and Greaves" into six plans, and no step did it.

**Cause:** She did open her inventory at once. In a new game the first look brings up a lesson over it. The harness took the lesson for an inventory that does not show the armor. Such a piece is left alone for some hours, so that she doesn't look for it after every flower (AI-637).

**Fix, for every character:**
- A lesson over the inventory is closed, and she goes on with what she opened it for (`loot.open_pack`).
- A piece counts as "not shown" only when the inventory really was open.
- The same lesson no longer stops the other places that close a lone message (`care._close_message`).

**Tests:** `tests/test_play_loot.py`, `tests/test_play_bonuses.py`.
