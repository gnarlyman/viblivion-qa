# {ID}: ops.sqlite is 8.9 GB, streamed chat text is stored again and again

**Harness / QA Issue.** `E:\ViblivionQA\db\ops.sqlite` was 8,960,241,664 bytes on 2026-12-29. A full text search in it did not finish in two minutes.

`ops_events` had 184,306 rows. The newest ones are `chat_delta` events, and each holds the whole message so far, not the new piece. A long answer is therefore stored once per streamed step.

**Proposal:** store only the new piece or none (the finished text is in `chat_messages`), delete `chat_delta` rows after a day, then `VACUUM`. Which share of the file these rows take was not measured.

## 2026-12-29 | Retention merged, rollout pending

[QA PR #176](https://github.com/gnarlyman/viblivion-qa/pull/176) (`6221fd18`) retains the latest 2,000 Ops events. The upgraded chat owner removes older rows in batches of 32. In an isolated test, 6,000 old events plus 588 concurrent writes left exactly IDs 4,589 through 6,588. The suite passed with 7,381 tests and two skips.

Follow the [idle-only cutover](https://github.com/gnarlyman/viblivion-qa/blob/6221fd18d334e1ed4e7025dee3866c80affa4b92/src/vibqa/ops/chat_service.py#L6-L19) before verifying the live backlog. SQLite reuses free pages. Shrinking the file requires separate maintenance.
