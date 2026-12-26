# AI-746: Pull ropes counted as out of reach

**Type:** AI Play / Navigation. **Status:** fixed in code and tests, not yet seen in a run. Found on 2026-12-26 in `rt_shara_59`.

**Seen:** The last two vampires in the Gutted Mine are behind a rock wall. Shara stood 1,200 units from the Pull Rope that opens it, and heard "No lever for it is known on this side. Leave this one alone and go on." She left the mine. In `rt_shara_60` the planner looked for the rope by itself and opened the wall.

**Cause:** A lever counts as usable when a point of the path grid is at most 170 units below it. A rope has its position at the ceiling, 190 to 410 units above the floor.

**Fix, for every character:** The height of a rope is measured from the floor below it, up to 450 units. All six such ropes in the game are now known. Two push blocks remain without a path point near them.

**Tests:** `tests/test_play_levers.py`.
