# Refusals without a mover ahead trigger visual diagnosis and four 400 ms obstacle waits

**Domain:** Harness / AI play (`rt_play/pilot.py`).
**Reported by:** `@claude-lead` live observation across three careers (2026-12-31).

## Live Occurrences
- `batch1_good_209` `t844 -> t845-848`: `travel` -> `no_route` (`ActionStatus.IMPOSSIBLE`, `ActionCause.NO_ROUTE`), followed by 4x `"Watch for changes at the obstacle"` (`400 ms`).
- `batch1_knight_211` `t742 -> t743-746`: `travel` -> `locked_door` (`ActionStatus.IMPOSSIBLE`, `ActionCause.LOCKED`), followed by 4x `"Watch for changes at the obstacle"`.
- `batch1_knight_211` `t755 -> t756-759`: `travel` -> `locked_door`, followed by 4x `"Watch for changes at the obstacle"`.
- `vanilla_new_evil_058` `t502 -> t503-505`: `travel` -> `target_given_up` (`ActionStatus.IMPOSSIBLE`, `ActionCause.OUT_OF_REACH`), followed by 3x `"Watch for changes at the obstacle"`.
- `vanilla_new_evil_058` `t533 -> t534-537`: `attack` -> `refused` (`ActionStatus.IMPOSSIBLE`, `ActionCause.REFUSED`), followed by 4x `"Watch for changes at the obstacle"`.

## Root Cause
1. `RtPilot._observe_result` launched `VisualJob` (`self._diagnosing`) whenever `Arbiter.next` returned `request_vision=True` (any 2-strike failure), including `ActionStatus.IMPOSSIBLE` refusals (`no_route`, `locked_door`, `target_given_up`, `same_blocked_route`, `refused`, etc.) and non-walk actions (`attack`).
2. `RtPilot._visual_move` unconditionally emitted `M.Move("observe", "Watch for changes at the obstacle", {"type": "wait", "ms": 400.0}, "idle")` while `self._diagnosing` ran (`< 2.0 s`), even with no moving lift, opening/closing door, or living actor ahead.

## Planned Fix
- In `_observe_result`, keep `quarantine.fail` and `_publish()`, but only start `VisualJob` for local-walk failures (`move`, `walk`, `go_to`, `travel`) whose status is not `ActionStatus.IMPOSSIBLE`.
- In `_visual_move`, add `_mover_ahead(seen)` and offer the `400 ms` `"Watch for changes at the obstacle"` wait only while a non-`IMPOSSIBLE` walk diagnosis is pending and a moving lift, opening/closing door, or living actor is ahead.
