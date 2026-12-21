# AI-342: retrying a bed the game refused for an enemy out of sight

- **Domain:** AI Play Issue (`AI-*`), action checks (`session.py` `_bed_blocked_by_foes`). Follows [AI-339](../AI-339/README.md).
- **Session:** DeepSeek `20261219_211319_2134`, build 323, Grayrock Cave. `stop_reason: stalled` at model turn 15.

## What happened

- t8-t14: activate on Bedroll `00088357` opened "You cannot sleep with enemies nearby." each time. DeepSeek clicked Ok and tried again ("Imp is dead; retry sleeping").
- No live hostile was in the `nearby` list. AI-339's refusal only applies while one is, so it let every retry through. The enemy the game counts was out of the agent's sight.

## Fix (harness)

- `_bed_blocked_by_foes`: when no hostile is in sight but the game has already refused the same bed twice in the last 12 turns, activate is refused with a hint. The hint says an enemy is somewhere in the area out of view: survey `enemy` and kill it, or leave and sleep in another bed.
- Test: `tests/test_play_retreat_chase.py::test_a_bed_refused_twice_with_no_enemy_in_sight_is_refused_again`.

## Live check

- **Passed.** DeepSeek `20261219_211839_5c6f`, Grayrock Cave, ran into the same refusal at t77 and t79. At t81 the bed was refused with the new hint. It then surveyed (t82-t83), met the hidden foe (t86 `go_to` ended `hostile_near`) and killed it (t87 `attack` ended `killed`).
