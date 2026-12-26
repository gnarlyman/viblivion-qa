# AI-726: "Put on the amulet" only opened the pack

**Type:** AI Play / Decisions. **Status:** fixed in code and tests, not yet seen in a run. Found on 2026-12-26 in `rt_life_48`.

**Seen:** Mazgra had the move "Open your pack: put on Phylactery of Litheness". It opened the pack and nothing more. The decision model went on to the mortar and mixed a potion by hand: nine moves for nothing. In the last 30 sessions this move was chosen six times, and never was anything put on.

**Causes:**

1. The move was offered for every piece with a bonus that she did not wear, also when its place was taken, and also for clothes that are only for one job.
2. With two amulets for an empty neck, neither went on. The choice was left to the planner, which has no way to put one on.

**Fix, for every character:** the move is gone (`rt_play/moves.py`). An empty place for a ring or an amulet is filled with the best one. What helps with one job only, such as Speechcraft, counts a third (`play/bonuses.py`).

**Tests:** `tests/test_play_bonuses.py`, `tests/test_rt_play_life.py`.
