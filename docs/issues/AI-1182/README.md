**Classification:** AI play issue (`rt_play/pilot.py`, `_go_on`)

## What happened
Veyrala died in Fallen Rock Cave in `vanilla_new_evil_069` and again in `070`. Session `071` began from an earlier save, in an inn in Skingrad. The note said: "That makes 2 times. Leave this place for later: do something else".

| turn | clock | what |
|---|---|---|
| 0-9 | 11:01:29 to 11:02:06 | the old plan's step "travel Unfinished Business": out of the inn, fast travel, into Fallen Rock Cave, up to an enemy |
| 10 | 11:02:08 | the new plan takes over: "Leave Fallen Rock Cave for later; its wraith has killed us twice" |

The planner needed 13 seconds. The old plan had put the character back at the place of both deaths by then. (`situation/plans.jsonl`, first row: `taken_over` 10. `situation/plan_state.jsonl`, first row: old steps under the note to leave.)

## Cause
`_go_on` takes up the steps that stood when the save was made, and puts the note of the death in front of their strategy. It drops them only when the first step is an `attack`. It does not ask whether the steps lead to the place that the note says to leave.

## Idea
When the loss says to leave a place for later, take up the strategy, focus and expedition, but not the open steps of the quest that led there. Wait for the new plan, or do harmless things until it comes. After a first death the old steps may stay as they are.

## Fix (2027-01-01, PR #487, `20a296fa`, unverified live)

Merged [PR #487](https://github.com/gnarlyman/viblivion-qa/pull/487) (`20a296fa49c8cfcf1fb5d28d5a2d785eaaf1b877`):
- `src/vibqa/rt_play/pilot.py`: added `_LEAVE_PLACE` / `_LOST_WHERE` and `RtPilot._steps_away_from_loss(...)` so `_go_on` keeps strategy/focus/expedition when `lost_before` says to leave this place for later, drops open steps leading back there (and trailing steps), and keeps harmless local prefixes, first deaths, and unrelated saves intact. Updated `_why_plan` to return `self._wish` when `not plan.open`.
- `tests/test_rt_play_commitment.py`: added 3 regression tests (`vanilla_new_evil_071` repro, inside-expedition second death, and safe-retention cases).
- Verification: `ruff check src tests` passed; 8-file `test_rt_play*.py` suite `494 passed, 1 warning in 12.46s`.
- No games, WebUI, or chat services touched.
