# AI-731: "Travel to the Sigil Stone" was ticked off with half of the tower to go

**Type:** AI Play / Navigation, Planning. **Status:** fixed in code and tests, not yet seen in a run. Found on 2026-12-26 in `rt_shara_56`.

**Seen:** In the plane behind the gate of Skingrad, Shara went from the Anguish Keep through the next hall and came out in the keep again, on a higher floor. There the harness stopped. The plan's step "travel Sigil Stone" counted as done, and she set out for Count Hassildor, who was to be asked after the gate was closed. She went back through three doors before a new plan put that right (about 70 s).

**Causes:**

1. `onward` took every place that it met a second time for a sign of walking in a ring, and gave up. A tower's way up often leads through one hall twice, on two floors.
2. When `onward` stops behind a door, the last thing that happened is "arrived" or nothing at all. The plan took both for "she is there".

**Fix, for every character and both drivers:**

1. A ring is now the same *door* a second time, from either side. After a switch on the way the count begins anew, because the way back from a switch is no ring.
2. When a way ends early, `onward` says what she had set out for (`not_there_yet`). The step stays open then, and the planner sees it too.

**Tests:** `tests/test_play_onward.py`, `tests/test_rt_play_life.py`.
