# AI-736: She walked from the Imperial City to Kvatch

**Type:** AI Play / Travel. **Status:** fixed, seen in `rt_shara_59`. Found on 2026-12-26 in `rt_shara_58`.

**Seen:** Shara was to see Savlian Matius in the Great Hall of Castle Kvatch, 190,000 units away. She set out on foot, though she had the stop "Kvatch" on her map. That is more than ten minutes of walking.

**Cause:** The map is used when it spares a long walk. The walk is worked out backwards from the goal through gates between lands. The courtyard of Castle Kvatch has no such gate: one gets there through a passage, which is a house. So the walk was unknown, and an unknown walk counted as no walk at all.

**Fix, for every place, every character and both drivers:**

- `world._through_houses`: when no gate leads on, the search goes through houses to the next land. The way inside a house is not counted.
- When there is no known way on foot from where she is, but there is one from a stop on the map, the map is used.

**Checked with the game data:** 192,000 units on foot from the Imperial City, 22,000 from the stop "Kvatch".

**Tests:** `tests/test_play_world.py`.
