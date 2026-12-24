# AI-454: No model could say until when to wait

**Status: FIXED on 2026-12-24 in code and tests. Live evidence is still to come.**

## Seen

While adding `on_foot` (AI-453). `wait_hour` has taken `until` since the shops were given their hours, and `do_now` offers it for a shop
that is shut. In none of the recorded decisions of the last sessions was it used.

## Cause

The schema that a model's reply has to follow lists every field. `until` was missing there, and the driver leaves out what the schema does
not have. Only scripts and tests could send it.

## Fix

The field is in the schema. A test now compares the fields of all actions with the schema.

`v3.reply_schema_v3`. Test: `tests/test_play_onward.py`.
