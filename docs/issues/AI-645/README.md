# AI-645: Walked at somebody over the rocks though doors lead there

**AI Play / Navigation** · fixed in code and tests · found on 2026-12-26 in `rt_life_16`, `17`, `18` and `21`

Farwil Indarys stands on another terrace of the plane outside Cheydinhal, and two caves lead to him. Mazgra set out over the rocks in four runs and got wedged at the same place each time.

**Two causes:**

- `go_to` asked whether doors lead to the target only when the target was a door itself. For a person it asked after she was stuck.
- The mapped path from the gate ends 205 units before the next one begins, on clear land. No link was known across that gap, so the way over the rocks looked better.

**Fix, for every character and place:**

- `skills._go_to` looks for the chain of doors before the first step, for any target more than 600 units away on another terrace.
- `floorroute.close_gaps` links the end of a path outdoors to the next path when it is at most 900 units off, the slope is gentle and the land between is clear. That gives 401 links in Tamriel (752 separate parts became 380), and 19 other lands gain links too.

**Checked:** the whole decision was replayed from all 188 places where Mazgra had been in those four runs. It names the right cave door each time.

**Open:** the search over open land knows heights, not rocks or other objects on the land.

Tests: `tests/test_play_floorroute.py`, `tests/test_play_walk_world.py`.
