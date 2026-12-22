# S-33: Uninitialized `pReferencedNodes` Hazard Arrays in `TaskMap` and `LockFreeQueue` Leak Nodes and Hang Teardown Drain Loops

| Field | Value |
|---|---|
| **ID** | `S-33` |
| **Domain** | Game Issue (`viblivion`) / `64-bit / x64` |
| **Rule / Axes** | `PB-007` (`CONCURRENCY_LOCKFREE`, `TEARDOWN_ORDER`, `RAW_PTR_LIFETIME`) |
| **Severity** | `HIGH` |
| **PR Relation** | `OVERLAPS_OPEN_PR(fork#42)_STILL_PRESENT` |
| **Status** | **OPEN — Stage-3 static proof confirmed; queued for Stage-4 runtime verification** |
| **Backlog** | [`docs/ISSUE_TRACKER.md`](../../ISSUE_TRACKER.md) |

## Summary & Static Proof
`TaskMap::LockFreeMap` (`src/TESShared/IOManager.cpp:625`) and `LockFreeQueue<T>::LockFreeQueue` (`src/TESShared/ThreadSafeStructures.inl:256`) allocate `pReferencedNodes` via `new void*[auiMaxThreads * 3]` / `new LockFreeQueueNode*[auiMaxThreads * 2]` without zero-initialization (`()` or `memset`), and `AllocateInterface` (`IOManager.cpp:1198-1203`) never zeroes the hazard slots either. Unregistered thread slots and `Push`-only queue threads' `*ppHazardNext` slots remain uninitialized while `ScanForDeletedNodes()` (`IOManager.cpp:509, 1138`) `memcpy`s the entire array. When a recycled `MemoryHeap` `SmallFreeList` block supplies stale 64-bit slab addresses in `pReferencedNodes` that later match a parked `pNode`, `pNode` is retained forever and `while (uiDeletedCount) ScanForDeletedNodes()` (`ThreadSafeStructures.inl:233`, `IOManager.cpp:1232`) deadlocks at 100% CPU during `CancelAllTasks()` or `~IOManager()`.

## Chronological Witness (`T0..T3`)
- **T0 (`src/TESShared/IOManager.cpp:625`, `ThreadSafeStructures.inl:256`):** `pReferencedNodes` allocated without zeroing from dirty `MemoryHeap` free list.
- **T1 (`src/TESShared/ModelLoader.cpp:5966-6000`):** Producer thread's `*ppHazardNext` and unused thread slots remain untouched.
- **T2 (`src/TESShared/IOManager.cpp:523,1150`):** `ScanForDeletedNodes()` matches parked `pNode` against stale address in `ppSnapshot[i]`.
- **T3 (`src/TESShared/IOManager.cpp:1124,1232`):** Teardown `while (iDeleteCount) ScanForDeletedNodes()` spins infinitely.

## Stage-4 Runtime Proof Plan (Standalone `Oblivion64.exe`)
- Stress `coc` + `load` (`CancelAllFiles -> RemoveAll(0)`) + `qqq` loops in unmodified `Oblivion64.exe`.
- **Oracle:** Infinite spin in `ScanForDeletedNodes` at teardown/reload.

## Proposed Fix & Ripple Surface
- Value-initialize (`new void*[auiMaxThreads * 3]()` / `memset(..., 0, ...)`) `pReferencedNodes` in `LockFreeMap` and `LockFreeQueue` constructors (and zero hazard cells in `AllocateInterface`), and replace mismatched scalar `delete` / `operator delete` with `delete[]` on `ppSnapshot` and `pReferencedNodes` across all `LockFreeMap`/`LockFreeQueue` specializations.

## Cross-Unit Corroboration (`AU-0-2` + `AU-0-1-2`)

Merged duplicate findings `PKT-AU-0-2-04, PKT-au012-06` (`AU-0-2` `IOManager.cpp:625,1198-1203` + `AU-0-1-2` `ThreadSafeStructures.{h,inl}` all `LockFreeMap`/`LockFreeQueue` constructors). `gnarlyman/viblivion#42` does not zero-initialize `pReferencedNodes`.

