# AI-281: Harmless reply slips ended a session as driver_invalid

**AI Play Issue / driver protocol.** Harness fix in place; live check pending.

## Problem

Haiku v17bd (`20261219_005800_409d`, model turn 131, Fallen Rock Cave on the paid "Unfinished Business" contract) ended `driver_invalid` after three invalid replies in a row:

1. `unknown keys for go_to: ['stop_on_target']`
2. `note longer than 40 words`
3. `unknown keys for go_to: ['reason']`

Each action was otherwise valid. Each extra key only restated what `go_to` already does or explained the choice.

## Change

`validate_reply_v3` in `src/vibqa/play/v3.py` now repairs these slips:

- A note over 40 words keeps its first 40 words. The reason (`why`) was already trimmed this way.
- A `reason` inside any action except `give_up` is dropped. In `give_up`, `reason` is a real field.
- `stop_on_target` on `go_to` is dropped. `go_to` already stops at its target.

Keys that would change what an action does, such as `ref` on `activate`, are still rejected with the hint that shows the allowed shape.

## Verification

- `tests/test_play_v3.py::test_harmless_reply_slips_are_repaired_not_rejected`
- `tests/test_play_v3.py::test_long_why_and_long_note_are_trimmed`

Live check pending.
