# AI-288: Travel to beds behind locked inn rooms ended "stuck" twelve times

**AI Play Issue / navigation.** Harness fix in place; live check pending.

## Problem

Haiku v17bl (`20261219_030653_c4a7`, model turns 144-156) was upstairs in the West Weald Inn. Its level-up was ready and it wanted to sleep. Every bed in the survey sits in a private room behind a locked **Reinforced Door** (`0002EEDF`, `0002EEE0`, lock "Hard", crime warning). Haiku had not rented a room: no rent payment shows in its trades. Still, it called the bed "the legal rented bed".

It sent `travel` (and `rejoin_path` in between) to those beds twelve times. Every walk ended `stuck`. Each walk met a locked door prompt at some step. But only some walks ended with it under the crosshair, and `stuck` said nothing about a lock.

## Change

In `skills.travel` and `skills.go_to` (`src/vibqa/play/skills.py`), a walk records every locked door that crosses the crosshair. If it then runs out of unstuck steps, it ends as `locked_door` with `blocked_by` and a hint:

> A locked door blocks this route, so walking there again will fail the same way. An inn room opens only after you rent it from the innkeeper (Rent in their dialogue). Otherwise use its key, or pick another destination.

The existing `locked_door` returns in `go_to` now carry the same hint.

## Verification

`tests/test_play_navgrid_interior.py::test_a_walk_stuck_after_meeting_a_locked_door_says_locked_door` (go_to and travel). Live check pending.