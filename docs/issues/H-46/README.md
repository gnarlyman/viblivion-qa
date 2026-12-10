# ~~H-46: WebUI / QA Runner — Shots Missing Because the Game Exited Early Looked Like Black Frames~~

| Field | Value |
|---|---|
| **ID** | `H-46` |
| **Domain** | ~~Harness / QA~~ |
| **Category / Title** | WebUI / QA Runner — Shots Missing Because the Game Exited Early Looked Like Black Frames |
| **Status** | **RESOLVED IN `viblivion-qa` (`harness/next-fixes`)** |
| **Backlog** | [`docs/ISSUE_TRACKER.md`](../../ISSUE_TRACKER.md) |

## Summary & Triage Log

Reported as "black screens on the viblivion side" in `s_world_weather_cmds`. Cause: on build `16` the game quits at frame ~`4750` (`G-01`), so the last `5` of `12` shots do not exist; the run was still a plain `ok` (exit `0`), and Compare drew the missing side as an empty black pane labelled `NEW_DIFF`. Now: runs that exit `0` without their scripted quit and with shots missing record `summary.stopped_early` and a diagnostic with the exit frame, shot count and last console line (`early_stop_note`, [viblivion_runner.py](../../../src/vibqa/runners/viblivion_runner.py)); Compare shows a "stopped early" banner (also for older runs, from `clean_quit` and shot counts) and draws a missing shot as an outlined pane that says which side is missing and where the run stopped. Verified: build-`16` `V#2633` records `game exited (code 0) at frame 4749 before the scenario's end: 7/12 shots; last console line: Bye.`; screenshots checked in Chromium. Out-of-date build — the game bug itself is already fixed on `main` by PR #9.

## Evidence & References

test `test_early_stop_note_explains_runs_that_quit_before_their_last_shot`
