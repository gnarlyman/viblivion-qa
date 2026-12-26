# AI-752: Held up by rubble that no map shows

**Type:** AI Play / Navigation. **Status:** fixed in code and tests, not yet seen in a run. Found on 2026-12-26 in `rt_life_51`.

**Seen:** In Hrota Cave Mazgra went into a dead end for a mushroom and set off a rockfall. The boulders lay between Mazgra and the way out. Eight walks ended there, each "stuck", until the session gave up after 25 minutes.

**Cause:** The boulders are loose, so they are not on the map of solid things. The look at the ground found the right way out, led against a boulder, and then looked for ways round a spot that the map called free. In 45 sessions, 75 of 105 such looks ended held up three times in a row on level ground.

**Fix, for every character:** When she is held up on level ground, she jumps in the direction she wants to go, before looking again. The second time she also tries a step to the left and to the right first. She does not jump where a wall stands or where the ground ahead drops by more than 90 units. Each jump is written to `footings.jsonl` as `jumped`.

**The trap itself:** [AI-756](../AI-756/README.md).

**Tests:** `tests/test_play_solid.py`.
