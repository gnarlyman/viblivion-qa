**Class:** AI Play Issue (harness, `rt_play/moves.py` + `rt_play/pilot.py`).

## Seen
`batch1_knight_222` (Urzara, Realm of Boethia), turns `77-89` and `96-103`: after `attack 00025644` failed/stuck behind the War Gate and entered quarantine cooldown (`quarantine.jsonl`), the session executed 21 consecutive `{"type": "wait", "ms": 500.0}` ("Observe until another move is safe") turns (46 of 86 turns total were `wait`).

## Root Cause
1. In `rt_play/moves.py:listed`, `_sole_fast_duel` (`any(r.action["type"] == "attack" for r in out)`) and `_door_chase_cost` (`has_fight_or_mend`) ran **before** `blocked(move)` quarantine filtering. A quarantined `attack 00025644` still suppressed `retreat`, `evade`, `survey_road_escape`, `past_enemies`, and door moves; `M.available(rows, blocked)` then stripped the quarantined `attack`, collapsing `rows` to `[wait 500 ms]`.
2. In `rt_play/pilot.py:_moves`, a quarantined `plan_1` stayed visible as `steps[0]`, and in `consult`, when `rows` collapsed to `[wait]`, `PLAN_REST_S` (`_plan_after`) delayed waking `PlannerMind` (`t=77..83`) and spun shield-down `wait 500 ms` turns while `self.planning` was running (`t=84..89`, `t=96..103`) instead of holding in `_stand_by`.

## Fix
- Pass `blocked` into `M.listed(...)` so quarantined attacks cannot suppress retreats/doors in `_sole_fast_duel` or `_door_chase_cost`.
- Skip quarantined plan steps in `pilot._moves` (setting `_wish` if `first` is blocked and stopping at `RESTS_ON`).
- Bypass `_plan_after` (when not failed) and hold in `_stand_by(until_unblocked=True)` when `rows` collapses to `[wait]` while a planner job is active.

## Fix (In Soak)
- **PR #496** (`da6d93c499b170cfbaf923a3b6ce016fddf6f388`, unverified live):
  - `moves.listed` now accepts `blocked` so quarantined attacks no longer suppress `retreat`/doors in `_sole_fast_duel` or `_door_chase_cost`.
  - `pilot._moves` skips quarantined plan steps (marking `_wish` unreachable only for a blocked first `attack`, preserving `AI-1154` `NO_MOVE`).
  - `pilot.consult` wakes the planner past `PLAN_REST_S` when moves collapse to quarantined `wait` (500 ms, even when `plan.open` is empty), then calls `_stand_by(until_unblocked=True)` while `planning` is active.
  - Verified: `ruff check src tests` (`All checks passed!`); 8 `tests/test_rt_play*.py` files (`501 passed, 1 warning in 9.50s`).
