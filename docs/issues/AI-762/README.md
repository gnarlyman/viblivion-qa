# AI-762: She waited at the cell gate until the run counted as stalled, and missed the spot under the window

**Type:** AI Play / Tutorial, walking. **Status:** both fixed in code and tests. Found on 2026-12-26 in `start_02_001` and `start_03_001`.

## Waiting at the gate

**Seen:** `start_02_001` ended after 58 seconds as "stalled". She stood at the gate and waited for the prisoner across the hall, who was already talking.

**Causes:**
- He began to speak while the lesson on walking was open. His line was on the screen, but not among the *new* lines.
- That the lesson had come up was noted in a place that is never asked while a notice is open.
- Up to 14 waits of one second were allowed. Seven in a row already count as a stalled run.

**Fix:** What is on the screen counts too, the lesson is noted when it comes up, and there are five waits at most (`creation.py`).

## Past the spot

**Seen:** `start_03_001` was sent to the spot under the window where the guards want her, reported "arrived", and ran 50 units past it. That happened twice, and the guards kept ordering her back. It cost about 60 seconds.

**Cause:** In real time a walking step keeps the key down until the next step. That keeps walks smooth. When the walk ends there, she runs on until the next action.

**Fix, for every walk to an exact spot** (also onto pressure plates): within 90 units of it she turns first, walks as far as it is, and lets go of the key (`skills.close_step`). She learns her own pace from the first of these steps.

**Tests:** `tests/test_play_creation.py`, `tests/test_play_walk_world.py` (a small world where the game runs on between two steps).
