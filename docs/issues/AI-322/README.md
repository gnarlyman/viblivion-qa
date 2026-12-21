# AI-322: the water refusal also refused its own way out

- **Domain:** AI Play Issue (`AI-*`), water handling (`src/vibqa/play/session.py` `_wedged_in_water`). Follows AI-315.
- **Session:** DeepSeek `20261219_162623_f7c3`, build 323. Ended `stalled` at model turn 139 in Anvil harbor.

## What happened

- After travel to the Anvil door timed out in the water, `_wedged_in_water` refused it with a hint to swim along the shore with `move` (turning first with `inspect`).
- `move` was one of the refused types, so each `move` (t132, t133, t135) was refused with the same hint. The refused turns kept the walk count up, and the session stalled.

## Fix (harness)

- Only route actions are refused: `go_to`, `travel`, `rejoin_path`, `snap_pathgrid` (`WEDGED_ROUTES`). `move` always runs.
- Turns whose outcome was `refused` do not count as walks.
- Test: `tests/test_play_care.py::test_walks_that_keep_stopping_in_the_water_are_refused` (extended).

## Status

Harness fix in place; live check pending.
