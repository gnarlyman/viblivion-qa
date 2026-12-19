# AI-6 AI play sessions waiting for a game slot blocked each other; save-tree nodes could be torn or cross-build

_Formerly H-195._

**Domain:** Harness / QA Runner (AI play admission and save tree). No `Oblivion64.exe` defect.

## What was wrong

1. **Waiting sessions held slots.** `store.slots_in_use` counted every active session, including those still `starting` or `waiting_slot`. With one slot left, two sessions that started together each counted the other, so neither was admitted until something else ended or both timed out (`host_busy` after `slot_wait_s`, 30 minutes by default).
2. **Check-then-launch race** (Fable's review of AI-3). Nothing serialized "count the slots" with "this session now holds one", so with the counting above fixed, two sessions could both take the last slot.
3. **A paused quicksave write could become a node.** `checkpoints.commit` accepted the quicksave once its size held for one 500 ms wait. A save the game paused in the middle of writing passed that check.
4. **Nodes were not checked when loaded.** `--from-node` accepted a node saved on another build without saying so, and did not check `save.ess` against its recorded sha256.

## Fixes (`src/vibqa/play/`)

- `store.UNADMITTED_STATES` (`starting`, `waiting_slot`) no longer count toward `in_use`. `slots_in_use` lists them as `waiting_sessions`.
- A new state, `admitted`, is written under `store.AdmissionLock`, an `O_EXCL` file `_admission.lock` under the sessions root. A lock is broken when its owner process is dead or it is more than 30 s old. The lock is held only for one slot count and one status line. A session started with `--skip-idle-check` also writes `admitted`, so it still counts.
- `commit` waits until size and mtime are unchanged across one wait **and** the save parses whole (`parse_ess`). It then checks that the copy's sha256 matches the source. If the save never completes, the result is `quicksave incomplete`.
- `checkpoints.load(..., verify=True)` checks the sha256. A node from another build is refused unless `--cross-build` is given; a cross-build start is recorded as `checks.node_build` in the verdict.

## A stuck lock file, found by the test

The first version of the lock swallowed a failed delete. On Windows the delete fails while a waiter has the file open to read its owner's pid. The file then outlived its holder, and every waiter stalled until the file was 30 s old and counted as stale. The admission test failed 2 times in 4 full-suite runs: one thread was still waiting when the test checked.

Fix (`AdmissionLock._remove`):
- Retry the delete for up to 2 s.
- Treat `PermissionError` on create (a delete still pending) as "busy, retry".

The test now runs 8 rounds, each of which must finish in under 5 s with no lock file left. Control, a single delete attempt: failed 3 of 3 times (30–34 s). With the fix: passed 3 of 3 times (about 5 s).

## NTFS metadata lag (checked, not a defect here)

Fable warned that NTFS directory metadata lags for files another process holds open. A probe on this host (`E:`, 18 checks while a second process appended every 250 ms) found `os.stat` by path current in 18 of 18 checks and `os.scandir` entry stats stale in 18 of 18. Every freshness check in `vibqa.play` and `web/ai.py` stats by path, so they are not affected.

## Evidence

| Test (`tests/`) | With fix | Control |
|---|---|---|
| `test_play_admission.py::test_concurrent_admission_fills_cap_exactly`: 6 sessions, 3 free slots | 3 admitted, 3 `host_busy` | Old counting: **0 admitted** (deadlock). No lock: **more than 3 admitted** (race). |
| `test_play_admission.py::test_waiting_sessions_hold_no_slot` | `in_use` 2 of 4 active | — |
| `test_play_admission.py::test_admission_lock_excludes_and_breaks_stale` | second holder times out; a dead holder's lock is broken | — |
| `test_play_checkpoints.py::test_commit_waits_out_a_half_written_save` | the node holds the whole save | Without the parse check: **fails** (the half file became the node) |
| `test_play_checkpoints.py::test_node_from_another_build_needs_cross_build`, `test_node_whose_save_changed_is_refused` | refused with a clear message | — |
