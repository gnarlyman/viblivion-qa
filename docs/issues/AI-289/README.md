# AI-289: "arrived" at a door read as stopping short, so the agent never activated it

**AI Play Issue / navigation feedback.** Harness fix in place; live check pending.

## Problem

Haiku v17bm (`20261219_033035_8819`, model turns 4591-4602) was outside Chorrol and wanted to go back in. It sent `go_to` to the Town Gate (`0000092F`) six times, with `look` and short forward moves in between. Every `go_to` returned `arrived`, 63-76 units away, with the gate under the crosshair (turn 4593). Haiku's reasons read this as "go_to stopped 76 units short without moving". It never sent `activate`, and the session ended `stalled`.

## Change

`skills.go_to` (`src/vibqa/play/skills.py`): when the walk arrives at a DOOR and that door is under the crosshair, the result adds `next: "You are at this door and it is under the crosshair: activate it now."`.

## Verification

`tests/test_play_navgrid_interior.py::test_arriving_at_a_door_under_the_crosshair_says_to_activate_it`. Live check pending.