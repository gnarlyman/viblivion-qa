# AI-269: An opened gate that still blocks gets "walk through it now" forever

_Formerly H-465._

- **Domain:** Harness / QA Runner & Scripts / AI play navigation
- **Status:** Harness fix in place; live check pending.
- **Session:** DeepSeek v15at `20261218_170516_83a8`, stop_reason `stalled` at model turn 112.

## Evidence

The player was in exterior cell `0x0000A7E8` outside Skingrad, below Iron Gate `0002C786` (dz +63).
At about 40 units from the gate, `move` forward left the position unchanged several times
(-67182, 2669). In between, the model activated the gate and was shown "open: ... Walk through it
now". The model believed it was leaving Skingrad through this gate, but it was already outside.

## Cause

`skills.note_gate_toggle` marks a gate `shut` whenever a forward walk into it does not move the
player, even when the harness had just proven it `open`. The model then activated it again, which
really shut it, and the cycle repeated.

## Change

When a forward walk is stopped by a gate whose known state is `open`, `gate_blocked_open[ref]` is
counted. `swing_note` then reports: "not passable from here: ... the gate is not what blocks you (a
step, a ledge or its open leaf). Do not activate it again; take another route or exit."

Test: `tests/test_play_door_swing.py::test_a_gate_that_stops_you_after_you_opened_it_is_called_not_passable`.
