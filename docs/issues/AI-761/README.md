# AI-761: Leaving the sewers did not end the tutorial in rt-play

**Type:** AI Play / Career. **Status:** fixed, seen in `start_03_001` (ended as `exited` with a save outside). Found on 2026-12-26 in `start_01_002`.

**Seen:** Elara left the sewers by the gate, and the session went on as "tutorial". The next session of her career would have begun in the sewers again.

**Causes:**
- The proof of the exit accepts only the character's own steps. It knew the sources `model` and `onward`, but not the three of `rt-play`: `decision`, `obvious` and `reflex`.
- It compares the keys that were sent. In `rt-play` a turn also has the lines `hold 0` and `shot 0`, and these counted as something else than opening a door.
- A quicksave by the harness broke the chain of steps.

**Fix, for every character:**
- All sources of her own steps count, and the harness's saves and pauses do not break the proof (`judge.py`).
- The session ends as soon as she stands outside, and saves there.
- A career whose last save is already outside goes on with the next part (`career.outside`).

**Tests:** `tests/test_play_exit_transition.py`, `tests/test_play_career.py`. The recorded `start_01_002` now counts from its step 415 on.
