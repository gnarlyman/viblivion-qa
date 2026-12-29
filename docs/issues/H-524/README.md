# {ID}: ops.sqlite is 8.9 GB, streamed chat text is stored again and again

**Harness / QA Issue.** `E:\ViblivionQA\db\ops.sqlite` was 8,960,241,664 bytes on 2026-12-29. A full text search in it did not finish in two minutes.

`ops_events` had 184,306 rows. The newest ones are `chat_delta` events, and each holds the whole message so far, not the new piece. A long answer is therefore stored once per streamed step.

**Proposal:** store only the new piece or none (the finished text is in `chat_messages`), delete `chat_delta` rows after a day, then `VACUUM`. Which share of the file these rows take was not measured.
