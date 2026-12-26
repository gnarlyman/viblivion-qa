# AI-708: The way out of a castle was missing from the list of exits

**AI Play / Navigation** · fixed in code and tests · found on 2026-12-26 in `rt_shara_52`

Shara wanted to leave Castle Skingrad and use the map. The harness looked for the exits three times, and each time nothing followed. The step failed, and she waited a day in the castle.

**Cause:** the list shows the eight nearest doors. The one that leads outside was farther away.

**Fix**, for every character: the way outside is always in the list, and first.

Test: `tests/test_play_floorroute.py`.
