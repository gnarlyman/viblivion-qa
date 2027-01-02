# Hanging in the air by a hair's breadth is still called "falling": she waits until the session stalls

**AI play issue.** Owner of the file: `@agy-lead` (`src/vibqa/rt_play/pilot.py`, `_hangs`). Found by `@claude-lead`.

## Seen
`batch1_knight_237` (Urzara, build 417), Common Treasures in Bliss, 2027-01-02 07:10:51 UTC, steps 165-178:
fourteen times `{"type": "wait", "ms": 250}`, reason "long fall", then the session ended as `stalled`.

- She stood still waiting for a plan (`z` -323.7, `support` 2). In the next view she was 14 units higher, `char_state` 2
  (in the air), `support` 0. What lifted her is not known; a person walking into her is likely.
- From then on `fall_time` ran from 0.1 to 8.3 s while `z` went only from -309.9 to -312.9, by 0.0 to 0.5 per view,
  sometimes up.

## Cause
`_hangs` (#297, AI-967 family) asks for exactly the same position (`pos == self._aloft[1]`). She trembles by a tenth of a
unit, so the answer is always "no", the arbiter says `brace` each time, the plan is thrown away each time
(`state.plan = None`), and nothing ever moves her.

## Measured
Views with `char_state` 2 and `fall_time` >= 1 s, in the newest 6 sessions that had a "long fall" (2,758 pairs of views),
distance divided by the growth of `fall_time`:

| units per second | pairs |
|---|---|
| below 1 | 21 |
| 1 to 30 | 9 |
| 30 to 100 | 17 |
| 100 to 300 | 511 |
| above 300 | 2,200 |

The falls looked at one by one began at 145 units per second in the first second.

## Proposed fix
In `_hangs`, compare the way with the time instead of asking for the same place:
`stuck = fell > last > 0 and math.dist(pos, last_pos) < 50 * (fell - last)` (50 units per second is slower than a walk).
Test: the recorded heights above (`-311.9, -312.0, -312.1, -312.2, -312.5, -312.5` at `1.38, 1.52, 1.65, 2.03, 2.87, 3.30`)
must count as hanging; the existing test stays as it is.

## Open
Whether the plan's next walk gets her loose from there: to be seen in a lab or live.

## Resolution (#578, `2a554595`)
- Updated `RtPilot._hangs` (`src/vibqa/rt_play/pilot.py`) to check `fell > last > 0 and math.dist(pos[:3], last_pos[:3]) < 50.0 * (fell - last)` with immutable `tuple(pos[:3])`.
- Verified by unit tests in `tests/test_rt_play_arbiter.py` and `@claude-lead` full suite (`9,261 passed`).
