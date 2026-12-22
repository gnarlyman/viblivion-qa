# S-36: `IOManager::GetBucketForKey` Unclamped File-Index Math Routes `LipTask` (`GetFileIndex() == 3`) Into Bucket `3`, Causing `65,535`-Iteration Requeue Spin and Latent OOB

| Field | Value |
|---|---|
| **ID** | `S-36` |
| **Domain** | Game Issue (`viblivion`) / `64-bit / x64` |
| **Rule / Axes** | `PB-004` (`BUFFER_ARITHMETIC`, `CONCURRENCY_LOCKFREE`) |
| **Severity** | `HIGH` |
| **PR Relation** | `NONE` |
| **Status** | **OPEN — Stage-3 static proof confirmed; queued for Stage-4 runtime verification** |
| **Backlog** | [`docs/ISSUE_TRACKER.md`](../../ISSUE_TRACKER.md) |

## Summary & Static Proof
`IOManager` allocates `18` buckets (`6` priorities × `3` file indices `0..2`, `src/TESShared/IOManager.cpp:857`), and `IOManager::GetBucketForKey` (`src/TESShared/IOManager.h:216-219`) computes `(UInt8)(aiKey >> 16) * 3 + (UInt8)(aiKey >> 56)` with no `acFileIndex < 3` or `% iNumBuckets` clamp. `LipTask::GetFileIndex()` (`src/Oblivion/AI/LipSyncBackgroundManager.cpp:333`) returns `3`, placing `IO_TASK_PRIORITY_CRITICAL` (`0`) `LipTask`s into bucket `3` (`IO_TASK_PRIORITY_VERY_HIGH` slot `0`). When `RequeuePrioritiesToNewPriority(aeOldPriority, 0)` (`IOManager.cpp:1254-1276`) scans from bucket `(0 + 1) * 3 = 3` while workers are paused, it repeatedly removes and re-inserts the same priority-0 `LipTask` back into ascending bucket `3` with `usCount + 1 > iterator.LastKey`, spinning up to `65,535` iterations until `UInt16 usCount` wraps `0xFFFF -> 0x0000` (and would index `pBuckets[18]` / `pBucketCounts[18]` OOB if `LipTask` ever reached priority `5`).

## Chronological Witness (`T0..T4`)
- **T0 (`src/TESShared/IOManager.cpp:857`):** `pBuckets[18]` and `pBucketCounts[18]` allocated.
- **T1 (`src/Oblivion/AI/LipSyncBackgroundManager.cpp:333`, `IOManager.h:218`):** `LipTask` (`priority=0`, `fileIndex=3`) hashes to bucket `3`.
- **T2 (`src/TESShared/IOManager.cpp:1261`):** `RequeuePrioritiesToNewPriority(5, 0)` pauses IO and starts scanning at bucket `3`.
- **T3 (`src/TESShared/IOManager.cpp:1271,908-912`):** `LipTask->Requeue(0)` regenerates `Key_1 = Key_0 + 1` in bucket `3`.
- **T4 (`src/TESShared/IOManager.cpp:680-698`):** `GetNext(3, Key_0)` repeatedly visits `Key_k` until `UInt16 usCount` wraps `65,536`.

## Stage-4 Runtime Proof Plan (Standalone `Oblivion64.exe`)
- Queue BSA `LipTask` via NPC `Say` immediately prior to `coc` / door `LoadQueuedPriority(IO_TASK_PRIORITY_VERY_LOW)` under `--guard-heap 1`.
- **Oracle:** `RequeuePrioritiesToNewPriority` spins tens of thousands of node allocations per call until `usCount` wraps.

## Proposed Fix & Ripple Surface
- Clamp file index (`min((UInt8)(aiKey >> 56), 2)` or `% 3`) and priority (`< IO_TASK_PRIORITY_COUNT`) in `IOManager::GetBucketForKey` (`IOManager.h:216-219`), and short-circuit `IOManager::RequeueTask` / `RequeuePrioritiesToNewPriority` when `apTask->GetPriority() <= aeNewPriority`.

- **Audit Unit / Packet:** `AU-0-2` / `PKT-AU-0-2-03` (`origin/main` @ `81c0ecd`, Tier-0 direct `Gemini Carbon (High)`)
