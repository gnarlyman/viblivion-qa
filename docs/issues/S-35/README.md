# S-35: `BSTaskManager::AddTask` / `IOManager::AddTask` Missing `NiPointer` Keep-Alive Across `SetAt` Causes UAF on Fast Worker Completion or Collision

| Field | Value |
|---|---|
| **ID** | `S-35` |
| **Domain** | Game Issue (`viblivion`) / `64-bit / x64` |
| **Rule / Axes** | `PB-007` (`CONCURRENCY_LOCKFREE`, `RAW_PTR_LIFETIME`) |
| **Severity** | `CRITICAL` |
| **PR Relation** | `NONE` |
| **Status** | **OPEN — Stage-3 static proof confirmed; queued for Stage-4 runtime verification** |
| **Backlog** | [`docs/ISSUE_TRACKER.md`](../../ISSUE_TRACKER.md) |

## Summary & Static Proof
`IOManager::AddTask` (`src/TESShared/IOManager.cpp:995-1004`) and `BSTaskManager<T>::AddTask` (`IOManager.cpp:121-131`) accept a raw `BSTask*` without pinning a local `NiPointer<BSTask<T>>`. After `SetAt(apTask->Key, apTask, false)` (`line 124`) publishes the task into `TaskMap` and destroys its by-value `NiPointer` parameter, lines `126-128` still dereference `apTask->Key` and invoke virtual `GetThreadForTask(apTask)` (and `pBucketCounts` is incremented *after* publication). When `pThreads[0]` is already awake in `ThreadUpdate()`, it can claim, run, and finish a non-post-processed task (`LipTask::Finish` at `LipSyncBackgroundManager.cpp:303` removes the `LipMap` ref, and `FinishTask -> RemoveTask` removes the `TaskMap` ref, dropping `iRefCount` to `0` and deleting `apTask`) before Main thread executes lines `126-128`. In addition, for `iRefCount == 0` callers (`SkyTextureManager.cpp:192`), a `SetAt(..., false)` key collision destroys `pioTask` (`0 -> 1 -> 0`) before `pioTask->IncrementCounter()` runs at `IOManager.cpp:1001`.

## Chronological Witness (`T0..T3`)
- **T0 (`src/Oblivion/AI/LipSyncBackgroundManager.cpp:342-345`):** Main thread allocates raw `LipTask* pnewtask`, inserts into `LipMap` (`iRefCount == 1`), and calls `pIOManager->AddTask(pnewtask)`.
- **T1 (`src/TESShared/IOManager.cpp:124`):** `SetAt` links `apTask` into `TaskMap` (`iRefCount == 2`); Main thread is preempted prior to line `126`.
- **T2 (`src/TESShared/IOManager.cpp:104,154-159`):** Awake worker `pThreads[0]` completes `LipTask`, removing both `LipMap` and `TaskMap` references (`iRefCount -> 0 -> delete apTask`).
- **T3 (`src/TESShared/IOManager.cpp:126-128`):** Main thread resumes and reads `apTask->Key` and `apTask` vtable from freed memory (`0xC0000005`).

## Stage-4 Runtime Proof Plan (Standalone `Oblivion64.exe`)
- Run `Oblivion64.exe` under `--guard-heap 1` with 2-core affinity (`0x3`) and loop rapid `Say` / `SayTo` dialogue dispatch during active background asset streaming.
- **Oracle:** `0xC0000005` AV at `BSTaskManager<__int64>::AddTask` / `IOManager::AddTask`.

## Proposed Fix & Ripple Surface
- Pin `NiPointer<BSTask<__int64>> spTask(apTask);` at entry to `IOManager::AddTask`, `BSTaskManager::AddTask`, and `BSTaskManager::RequeueTask` (caching `taskKey` and thread index before `SetAt`), and hold `NiPointer<LipTask>` + check `LipMap.SetAt` return value in `LipSyncBackgroundManager::BuildLipSynicFile` (`LipSyncBackgroundManager.cpp:342-345`) and `SkyTextureManager::LoadTextureInBackground` (`SkyTextureManager.cpp:192`).

- **Audit Unit / Packet:** `AU-0-2` / `PKT-AU-0-2-02` (`origin/main` @ `81c0ecd`, Tier-0 direct `Gemini Carbon (High)`)
