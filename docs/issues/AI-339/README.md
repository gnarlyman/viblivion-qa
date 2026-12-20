# AI-339: retrying a bed the game refused because of enemies nearby

- **Domain:** AI Play Issue (`AI-*`), action checks (`session.py` `_bed_blocked_by_foes`).
- **Session:** DeepSeek `20261219_203034_35ac`, build 323, Grayrock Cave. `stop_reason: stalled` at t27.

## What happened

- DeepSeek wanted to sleep to take a pending level-up. t16, t18, t20, t23 and t26: activate on the bedroll opened the message "You cannot sleep with enemies nearby." (one option, Ok). It selected Ok and activated the bed again.
- The enemies were a Rat (`FF0026AA`, 4 HP) and an Imp (`FF0026AD`), about 2,000 units away in the cave. A survey "enemy" at t22 listed them; it still went back to the bed.

## Fix (harness)

- `PlaySession._bed_blocked_by_foes`: when the last activate showed that message, the crosshair is on the same bed, and live hostiles are still in `nearby`, activate is refused at once. The hint names the foes with their refs and says to kill them first and come back, or rest somewhere with no enemies.
- Test: `tests/test_play_retreat_chase.py::test_a_bed_is_refused_while_the_enemies_that_stopped_sleep_are_alive`.
