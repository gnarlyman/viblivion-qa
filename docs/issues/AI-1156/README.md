# After a quest notice that changes everything, she goes on with the old plan

**AI play issue.** Seen live: `vanilla_new_knight_039` (t846) and `vanilla_new_knight_040` (t10â€“13), Mograsha, "Defense of Bruma".

## What happened

- 040 t11: notice "The Great Gate has opened! I must enter it at once". Martin stands 162 units away at 92% health, 7 enemies near.
- `planner.jsonl`: new plan requested at t12, reason "the journal has moved on". Such plans took 9 to 11 s in this session.
- t12: the decision model chose after 0.24 s among fights only: Storm Atronach, `sure` 0.375. The running plan was the old one ("Hold the line beside Martin until the Great Gate opens"). The gate was not among the choices.
- That fight ran 18 s of game time. t13: "Martin has been slain. All hope is now lost."

The strategy text said "Enter the Great Gate immediately when it opens" in all three plans of that session.

## How others passed the same moment

| Session | After the notice |
| :--- | :--- |
| `batch1_good_122` t24 | `travel` past enemies, then in the gate |
| `batch1_neutral_105` t130 | `go_to` the gate, `activate` |
| `batch1_knight_186` t35 | `go_to` the gate, `activate` |

Once she is through, Martin is no longer fought over.

## What is missing

The game stands still between decisions. After a notice that ends the quest the plan is for, or begins another, waiting for the new plan costs no game time. A decision on the old plan can cost the game.

Owner: `rt_play/pilot.py`.

### Third loss: `vanilla_new_knight_041` t16–19, and the exact spot

`pilot._news_to_come` was made for this gate (AI-892), but where it is used it only removes rows that begin with `FLIGHTS`. Fights stay, and so does `survey_road_escape`. In 041 she ran for the city gate of Bruma and Martin died. Waiting for the running planner job costs no game time.

## Resolution
Fixed in PR #459 (`c4d599b6`) in `src/vibqa/rt_play/pilot.py`:
- Simplified `_news_to_come(seen)` to drop the `WELL` 0.6 HP floor (`not (seen or {}).get("menu") and self.planning is not None and self._asked[1] == MOVED_ON`).
- Added `_await_news(seen, turn, allowed)` called right after the pre-`_moves` `_wake_planner` in `consult`: holds the game still via `stand_still(paused=True)` so zero game time passes while awaiting the in-flight `MOVED_ON` plan, installs and settles the new plan before `_moves`, and falls back to the old rows only on error or timeout.
- Removed the obsolete `FLIGHTS` filter from `_moves()`.
- Tests: updated `test_nobody_runs_from_what_the_quest_has_just_asked_for` and `test_news_in_the_journal_brings_a_plan_at_once`; added `test_ai1156_bruma_great_gate_notice_waits_with_game_held_and_enters_gate`.
