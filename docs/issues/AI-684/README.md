# AI-684: Called walkable hillsides too steep

**AI Play / Navigation** · fixed in code and tests · found on 2026-12-26 in `rt_shara_44` and `rt_shara_45`

The map of the ground measured a slope between points 64 units apart. The land itself is made of triangles, two to each square of 128 units, always split along the same diagonal. So the map called some slopes too steep that she can walk, and the other way round.

**Fix**, for every character: `ground.py` and `solid.py` use the real triangles and the engine's own limit of 47 degrees. Her speed uphill comes from recorded walks: full speed on the flat, 40 percent at 45 degrees.

This closes the open part of [AI-648](../AI-648/README.md).

Tests: `tests/test_play_ground.py`, `tests/test_play_solid.py`.
