# Two rooms send her back and forth: a room is measured differently from inside and from next door

**Class:** AI Play Issue (harness), not a game issue. From planner reports #72 and #68 (`ops.sqlite` `raw_incidents`).

**Seen:** `batch1_knight_131` (Urzara) t36-42, Castle Skingrad: courtyard, County Hall, courtyard, County Hall, on the way to
Janus Hassildor. `batch1_neutral_135` (Veyra) t46: House of Mania and Mania Garden through `0004FEA2` and `0004FEA6`.

**Cause (`play/nav/plan.py`, `Reach._land`):** the room she is in was measured along its paths, every other room by the
straight line. From the courtyard the walk through the hall counted 1,837, in the hall 4,247. So each side sent her to
the other.

**How often:** random trips over 2 to 9 doors, followed door by door on the installed game data: old code 17 of 150 came
back to a door already used (11 %), new code 0 of 117.

**Fix:** every room is measured along its paths, from wherever one looks at it.

## Fixed by PR #246 (`5e2075d8`)

New test `test_two_rooms_send_her_the_same_way`. One thing to watch live: planner reports about going back and forth.
