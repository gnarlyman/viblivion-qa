# AI-290: A lower full breath on dry land read as "underwater" for 4,800 turns

**AI Play Issue / body state.** Harness fix in place; live check pending.

## Problem

Haiku v17bo (`20261219_042739_e85a`) was marked `underwater` from turn 98 to the end of the run (about 4,800 turns), although the game's `in_water` flag stayed 0 the whole time.

`_derive_body` treats the player as underwater when breath is below the highest value seen this session. Out of water, the game holds the breath timer at its full value. At turn 98 that full value fell from 22.9 to 19.9 (Endurance-based, so probably an Endurance change) and stayed there. Breath never got back to 22.9, so `underwater` stayed 1.

Near the Chorrol walls the model then sent `surface`, `look` up and forward moves for dozens of turns ("underwater at 87% breath"). Every `surface` timed out, and the session ended `stalled`.

## Change

`PlaySession._derive_body` (`src/vibqa/play/session.py`): when the game says the player is not in water (`in_water` 0), the current breath is the full value, so `breath_max` is reset to it. Underwater detection works as before while in water.

## Verification

`tests/test_play_new_game.py::test_a_lower_full_breath_out_of_water_is_not_underwater`. Live check pending.