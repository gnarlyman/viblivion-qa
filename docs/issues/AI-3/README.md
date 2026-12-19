# AI-3 • Watching an AI session could end it

_Formerly H-192._

**Domain:** Harness / QA Runner (AI play). **Status:** fixed in `viblivion-qa` by a redesign of the session store (uncommitted, 2026-12-14). Design reviewed by Fable. No game defect.

## What happened

* **X3_bot3, turn 140:** `PermissionError: [WinError 5] Access is denied: 'status.json.tmp' -> 'status.json'`. The WebUI was reading `status.json` while the session renamed over it.
* **X3_bot4, turn 115:** the same failure on `turns.jsonl`. The session rewrote the whole file, 2 MB and growing, after every model turn, and a monitor script was reading it.

On Windows, renaming over a file that another process holds open fails. Opening a file can fail too, if a reader opened it with no write sharing. The old store replaced `status.json` several times per turn, rewrote `turns.jsonl` every turn (O(n²) writes), re-rendered `timeline.html` on every step, and renamed `mailbox/` and `frames/` between attempts. So any reader could end a session: the WebUI, another agent's script, an antivirus scanner or the search indexer. A retry around the rename (the first fix) only narrowed the window.

## The design: the session never renames, replaces or deletes a file a reader can see

| File | How it is written |
|---|---|
| `status.jsonl` | Append-only. The last line is the current state: about 400 bytes, written on a state or turn change and at most 4 per second otherwise, with `pid` + `pid_started` for liveness. |
| `events.jsonl` | Append-only. One line per model turn, including the observation the model sees next. |
| `turns.jsonl` | Append-only. A record is written once, when it is complete. `store.load_turns` orders records by `turn`, because dialogue sub-steps land before their parent. |
| `driver_io.jsonl` | Append-only. |
| `manifest.json` | Written once, before admission. Facts learnt later go to `result.json` under `"run"`. |
| `result.json` | Written once, at the end. |
| `timeline.html` | Rendered once, at the end. The WebUI is the live view. |
| `frames/tNNNN.png` | Written once each, numbered across launch attempts. |
| `mailbox/`, `mailbox_attemptN/`, `shim_attemptN.log` | One per launch attempt, created fresh. Nothing is moved. |
| `control.jsonl` | The CLI appends `pause`, `resume` and `stop`. The session reads complete lines past a byte offset. A read error changes nothing (before, it resumed a paused session), and `stop` is final. |
| `pending_<turn>_<call>.json`, `reply_<turn>_<call>.json` | External driver. Created under fresh names and never renamed or deleted. |

* **Held handles.** The journals (`vibqa.play.journal.Journal`) are opened once and held for the whole session. A write through a held handle cannot be blocked by a reader, and each record is a single `write()` of a complete line. Readers ignore a torn last line.
* **The one rename left** is the mailbox act file, which the shim must see appear whole. It goes through `store.replace_retry`, and no viewer reads the mailbox.
* **Readers.** `store.current_status` reads the last 64 KB of `status.jsonl` only when the file's size changes, and falls back to `status.json` for older sessions. The WebUI, `/api/active`, sweep sizing and play admission all use it. A session whose owner pid is dead, or reused by another process, counts as `lost`.
* **Shared database rejected.** A table in the shared `vibqa.sqlite` was ruled out: a sweep's write lock (`busy_timeout` 30 s) could stall a game turn.

## Verification

* `tests/test_play_journal.py::test_session_survives_exclusive_readers`: a thread opens every session file with **no sharing** (`CreateFileW`, `dwShareMode=0`) throughout a fake-game session, and the session passes. **Control:** with the old `status.json` replace patched back in, the same test fails within 0.2 s.
* `test_no_renames_or_deletes_of_session_files`: no rename, replace or delete in `vibqa.play` outside an allowlist.
* Further tests: torn tails, `load_turns` order, a reused pid counting as lost, control lines and read errors, and the external driver round trip.
* Full suite: 365 passed.

### Follow-up on the external driver

During the New Game work, `test_external_driver_round_trip` raised `PermissionError` while reading a newly visible reply on Windows. `test_external_reply_briefly_locked` reproduced this with a read denied once. It failed before the fix. The external driver now retries that read up to five times, checks cancellation between attempts and still raises on persistent denial. Both external driver tests passed after the change.
* Live: X3_bot6 ran with the WebUI service and a monitor reading throughout (see AI-2).
