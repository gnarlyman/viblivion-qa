# AI-735: The map did not know "Imperial City, Green Emperor Way"

**Type:** AI Play / Travel. **Status:** fixed in code and tests, not yet seen in a run. Found on 2026-12-26 in `rt_shara_58`.

**Seen:** A goal named its place as "Imperial City, Green Emperor Way". The step `fast_travel` with that name ended with `no_match`.

**Cause:** The map has stops for the town and some of its districts. It has none with that name.

**Fix, for every character and both drivers:** When no stop has the name, `world_map._names` looks for the part before the comma, which is the town.

**Tests:** `tests/test_play_world_map.py`.
