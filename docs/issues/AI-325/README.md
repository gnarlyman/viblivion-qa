# AI-325: indoor attacks pushed at a wall between the player and the foe

- **Domain:** AI Play Issue (`AI-*`), combat tooling (`src/vibqa/play/skills.py` `attack`).
- **Session:** Haiku `20261219_170827_0d7d`, Fort Urasek, build 323, model turns 62-63.

## What happened

- A Goblin was 430 units away. `attack` closes in by walking straight at the foe. Over skill turns 791-854 the player's position stayed at about (226, -3420) while the distance grew from 362 to 552.
- The blocked check ran two of its sidestep detours, which a corridor wall does not get round, then the attack timed out after 10 seconds with 0 swings. The same happened on the next turn.

## Fix (harness)

- Indoors (`start_interior`) in a new game, once one detour has failed and the attack is still blocked out of reach, `attack` returns `no_path` with `NO_PATH_HINT`. The hint says to `go_to` the ref first, which walks the pathgrid round walls, and attack again once close.
- Outdoors the escalating detours stay as they were.
- Test: `tests/test_play_guarded_feedback.py::test_indoors_a_wall_between_you_and_the_foe_hands_back_to_go_to` (fails on the old code).

## Status

Harness fix in place; live check pending.
