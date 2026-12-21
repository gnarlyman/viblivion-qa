# AI-320: a door into a place that beat you carried no warning

- **Domain:** AI Play Issue (`AI-*`), danger memory (`src/vibqa/play/session.py` `_flag_dangerous_places`).
- **Session:** DeepSeek `20261219_161230_b8e0`, build 323. Died at Fort Strand (cell `00015E3C`) at model turn 98.

## What happened

- Marauders in Fort Strand had killed DeepSeek in `20261219_153810_b8fa` and `20261219_155804_5538`. `fight_memory.json` held three Marauder kinds with cell `00015E3C`.
- Restarted from a save outside, DeepSeek took the fort's door at t12 to get out of the sun (it is a vampire), fought, and died again.
- The "beat you here before" warning was put only on `survey` rows whose cell matched. The door in `nearby` or under the crosshair had no warning.

## Fix (harness)

- `_flag_dangerous_places` also checks `nearby` and `target` doors. A door whose `world.door_destination` is a danger cell gets the same `danger` text.
- Test: `tests/test_play_care.py::test_a_door_into_a_place_that_beat_you_carries_the_danger`.

## Status

Harness fix in place; live check pending.
