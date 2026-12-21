# AI-300: a fast_travel destination under "claim" ended the run

- **Domain:** AI Play / driver validation (`src/vibqa/play/v3.py::validate_reply_v3`)
- **Status:** Harness fix in place; live check pending.
- **Seen in:** DeepSeek v15cy `20261219_084912_3e9d`, build 135, goal `kvatch_gear`. The run ended `driver_invalid` at turn 177.

## What happened

- DeepSeek replied `{"action":{"type":"fast_travel","claim":"Anvil"}, ...}` three times. The validator accepted `name`, `destination` and `target` as aliases for `query`, but not `claim` (the key of the `done` action). Three rejections ended the run.

## Fix

- `FAST_TRAVEL_ALIASES` adds `claim`, `place` and `to`. The first non-empty string becomes `query` and the alias keys are dropped.

## Verification

- `tests/test_play_v3.py::test_fast_travel_accepts_destination_and_reason_aliases` covers `claim`. Full suite: 2652 passed; ruff clean.
