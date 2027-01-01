**AI Play Issue.** `batch1_neutral_213` (Veyra) ended "stalled" at turn 671 after 64 minutes, at full health beside Mirili Ulven, with open quests.

## Cause
Turns 667-671 are five times "Wait a second: there is nothing you can do right now", 5 seconds in all. `Progress.observe` leaves waits for a plan out only when the decision comes from "idle". `M.Move("wait", ...)` at `rt_play/pilot.py:1731` has the source "here", so the fifth equal wait counts as a stall and ends the session.

## Proposed fix (owner of `pilot.py`: Team 1)
- Give that move the source "idle", like `stand_by` at line 1479 and the wait in `moves.py:559`.
- Make sure a new plan is being asked for whenever that move is offered, or else the character would wait without end.

## Resolution
Fixed in PR #457 (`5043c1a5`) in `src/vibqa/rt_play/pilot.py`:
- Changed the empty-moves fallback `Move("wait", ..., "here")` to `"idle"` so `Progress.observe` skips 1s waits while resting between plans.
- Added `self._idle_wait` (initialized/reset in `__init__`, `invalidate_planning`, `_wake_planner`, `_take_plan`) and allowed `_why_plan` to wake on `self._idle_wait` even when `turn - plan.turn < AFRESH` with non-empty `plan.open`.
- In `consult`, wake the planner once when `rows` contains only `"wait"` (skipping duplicate wake when the pre-`_moves` wake already ran for an empty/missing plan or active idle wait).
- In `_in_doubt`, handle `move.key == "wait"` before `if seen.get("menu"):`, setting `_idle_wait` only when `self.planning is None`.
- Tests: `test_ai1154_empty_moves_wait_is_idle_and_does_not_stall_progress`, `test_ai1154_fresh_plan_idle_wait_and_menu_wait_wake_planner`.
