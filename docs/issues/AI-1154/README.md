**AI Play Issue.** `batch1_neutral_213` (Veyra) ended "stalled" at turn 671 after 64 minutes, at full health beside Mirili Ulven, with open quests.

## Cause
Turns 667-671 are five times "Wait a second: there is nothing you can do right now", 5 seconds in all. `Progress.observe` leaves waits for a plan out only when the decision comes from "idle". `M.Move("wait", ...)` at `rt_play/pilot.py:1731` has the source "here", so the fifth equal wait counts as a stall and ends the session.

## Proposed fix (owner of `pilot.py`: Team 1)
- Give that move the source "idle", like `stand_by` at line 1479 and the wait in `moves.py:559`.
- Make sure a new plan is being asked for whenever that move is offered, or else the character would wait without end.
