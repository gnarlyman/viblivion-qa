# AI-30 Offline breadcrumb audit counts a failed launcher as a model reply

_Formerly H-219._

**Harness / QA Runner and Scripts. Fixed locally.** On build 135 (`5a9f1a0`), the recorded exit verdict for `NG_v3_02` passed. The offline review then stopped with `missing or repeated model calls`.

## Evidence

In `E:\ViblivionQA\ai_sessions\NG_v3_02\driver_io.jsonl`, turn 223 call 0 had a `launch_failed` transport record with WinError 2. The next row contains a reply for the same turn and call. The session accounts for 246 decisions and three validation retries. The extra failed launch brought the journal to 250 rows for 249 model calls. No fallback action, reload or human input occurred. The cause of the OS error is unknown.

## Verification

The auditor now accounts separately for a failed CLI launch with the runner's precise transport fields, no payload, a matching next request and consecutive attempts within the retry limit. Every actual model reply, repaired action and physical observation still undergoes the same checks. The frozen batch used the original driver throughout. Its game results were unchanged.

The positive regression failed before the change. Controls reject a hidden payload, a different turn, a different call, a skipped retry number, a trailing failure, too many retries, empty output and a different source. The full suite passed 744 tests and Ruff passed. [The three original attempts](../AI-29/README.md#repeatability-results) now replay and score. The single recovered branch stays excluded.
