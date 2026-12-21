# AI-351: A reply with a note but no `why` ended the session on turn 1

**Classification:** AI Play Issue / reply validation (`src/vibqa/play/v3.py`).
**Status:** Harness fix in place; live check pending.

## Evidence

DeepSeek `20261219_233650_a9aa` (build 323, from `20261219_232724_a9d4_t01197`) stopped with `driver_invalid`: "3 consecutive invalid replies: reply.action and reply.why are required". `driver_io.jsonl` shows three `plan` replies, each with a full `action` and a top-level `note` ("Skingrad West Weald Inn 22:26 HP 176/178 lvl8. Plan: wait indoors to morning ..."), and no `why`.

## Fix

`validate_reply_v3`: when `why` is missing and `note` is a non-empty string, the note is used as `why`. A reply with neither is still invalid.

Test: `tests/test_play_v3.py::test_a_reply_with_a_note_and_no_why_uses_the_note`.