# AI-315: DeepSeek swam against Anvil's harbor wall for 40 walks until the session stalled

- **Domain:** AI Play Issue (`AI-*`), play harness (`src/vibqa/play/session.py`).
- **Session:** DeepSeek v15ds `20261219_150623_28a4`, build 323. Ended `stalled` at model turn 198.

## What happened

- At night DeepSeek headed for Anvil. Fast travel was refused (a vampire would arrive after sunrise), so it walked, and the route ran through the harbor. From t156 to t197 it sent `travel`, `go_to`, raw `move`, `snap_pathgrid` and `surface`; every walk ended `timeout` with the door 1748 units away, at (-187722, -35499) by the harbor wall.
- `timeout` read as slow progress, and the circling check counts only move, go_to and rejoin_path, not travel.

## Fix (harness)

- `PlaySession._wedged_in_water`: while swimming, if 6 of the last 8 model turns were walks (travel included) and they stayed within 500 units, a further walk is refused. The hint says the bank is too steep to climb and to swim along the shore to a low bank or steps first.
- Replayed on the recorded turns, the first refusal comes at t164.

## Verification

- `tests/test_play_care.py::test_walks_that_keep_stopping_in_the_water_are_refused`. Live check pending.
