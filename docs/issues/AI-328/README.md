# AI-328: a plan with one extra key ended the session

- **Domain:** AI Play Issue (`AI-*`), reply handling (`src/vibqa/play/session.py` `_keep_goals`).
- **Session:** Haiku `20261219_172117_e542`, Sideways Cave, build 323. Ended `driver_invalid` at model turn 258.

## What happened

- t257 call 0: a planning turn; Haiku sent `survey`, which was refused ("Planning turn. Submit plan ...").
- t257 call 1: Haiku sent a full plan with five goals plus `"claim"` on the action. It was rejected: `unknown keys for plan: ['claim']`.
- The plan never went through, so the next turn (t258) was a planning turn again and its `survey` was refused: the third invalid reply in a row ended the session, at full health.

## Fix (harness)

- `_keep_goals` drops any key other than `type` and `goals` from a `plan` action before validation.
- Test: `tests/test_play_care.py::test_a_plan_with_an_extra_key_is_kept_not_rejected`.

## Status

Harness fix in place; live check pending.
