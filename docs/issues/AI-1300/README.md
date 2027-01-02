# After waiting at a locked door nobody looks whether it is open now

**Class:** AI Play Issue (`rt_play`, plan and moves)

`vanilla_new_good_073`, steps 77-97 (incident #816, second half). The plan: "ask Kishashi Pod Pits". Kishashi's house is locked; the lock note is right: by the game data it is open 00:00-07:00 and 09:00-21:00.

| Step | After `wait_hour` | What was there | What was done |
| --- | --- | --- | --- |
| 77 | 00:02 | Kishashi 6 units away | dropped a hammer, then waited until 15:00 (plan 12) |
| 82 | 00:12 | Kishashi under the crosshair | "detour": moved back, then survey |
| 87 | 00:19 | the door under the crosshair, **not locked** | survey for Ranarr-Jo (plan 13) |
| 96 | 09:27 | locked again | waited until 10:00 |

The session ended `stalled` after step 97.

**Cause.** The step that failed with `locked_door` starts a new plan. That plan is written while the character waits, with the state from before the wait ("wait until 15:00"), and takes over when the wait ends. `ask_Kishashi` was among the moves (0.11) but nothing said that this is what the wait was for.

**Idea (rule, for every character).** A wait that was chosen for a lock or for a person belongs to the step it is for: when it ends and the door is open or the person is there, go on with that step before a plan from before the wait. Owner: `rt_play/pilot.py`, `moves.py`, `commitment.py` (agy).

**Also seen.** The door was still locked at 09:17 and 09:39, though the data say it opens at 09:00.

## Fix (gnarlyman/viblivion-qa#604)
- Bound `wait_hour` chosen for a locked door or waiting person to the step it serves via `_WaitGoal` in `src/vibqa/rt_play/pilot.py`.
- When the wait ends and the door unlocks/opens or the person appears: retires pre-wait `wait_hour`/redundant `survey` steps (preserving an open `drop` ahead while over-encumbered), clears pre-wait visual detours and lock/time failures in `lately`/`_strikes`, drops in-flight pre-wait `stuck loop` / `locked_door` plans (also detecting unlocked closed doors under the crosshair and arrived NPCs), and emits single-option `just_found` targets directly as `plan_1` (gated behind all combat/safety guards).
- Tests: `tests/test_rt_play_wait_resume.py` (4 unit tests); `ruff check` clean; `pytest` `534 passed` across `test_play_architecture_guard.py` + `test_rt_play*.py` (re-verified `6 passed` after duplicate dict-key lint fix).
- Zero changes to `src/vibqa/play/**` or `_CHECKED_BY`.
