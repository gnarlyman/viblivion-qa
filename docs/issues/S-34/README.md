# S-34: `IOManager::UpdateQueue` Dispatches `PostProcess()` on Canceled Tasks in `pPostProcessQueue`, Evicting Replacement Map Entries and Arming `BipedAnim`/`AnimIdle` UAF

| Field | Value |
|---|---|
| **ID** | `S-34` |
| **Domain** | Game Issue (`viblivion`) / `64-bit / x64` |
| **Rule / Axes** | `PB-002` (`TEARDOWN_ORDER`, `CONCURRENCY_LOCKFREE`, `RAW_PTR_LIFETIME`) |
| **Severity** | `CRITICAL` |
| **PR Relation** | `NONE` |
| **Status** | **OPEN_REPRO_DEFERRED** — 2 attempts (`vib_run_13828` invalid cell, `vib_run_13838` `ICWaterfront02` 140 steps exited `0` under `--guard-heap 1` + `iPostProcessMilliseconds=0`); likely needs helmet/idle churn or 2-core affinity `0x3`. |
| **Backlog** | [`docs/ISSUE_TRACKER.md`](../../ISSUE_TRACKER.md) |

## Summary & Static Proof
`BSTaskManager::FinishTask` (`src/TESShared/IOManager.cpp:156-158`) runs `apTask->Finish()` (pushing `NiPointer<IOTask>(this)` into `pPostProcessQueue`) before setting `eState = BS_TASK_STATE_COMPLETED`. When `BSTaskManager::CancelTask` (`IOManager.cpp:225-230`) cancels a task in `COMPLETED` state, it flips `eState` to `BS_TASK_STATE_CANCELED` and calls `Cancel(true)` without removing the task from `pPostProcessQueue`. Unlike `BackgroundCloneThread::ThreadUpdate` (`ModelLoader.cpp:4281`), `IOManager::UpdateQueue` (`IOManager.cpp:1037`) calls `sptask->PostProcess()` without checking `!sptask->GetTaskCanceled()`. In `QueuedHelmet::PostProcess` (`ModelLoader.cpp:3009`), `QueuedAnimIdle::PostProcess` (`ModelLoader.cpp:3343`), and `ExteriorCellLoaderTask::PostProcess` (`ExteriorCellLoader.cpp:488`), map-removal executes unconditionally outside `if (!GetTaskCanceled())`, evicting any newly queued replacement task for the same key so owner destruction fails to cancel the replacement task and leaves dangling raw `pBipedAnim` / `pAnimIdle` pointers (`QueuedDistantLOD::PostProcess` and `SkyTask::PostProcess` also lack `GetTaskCanceled()` checks completely).

## Chronological Witness (`T0..T5`)
- **T0 (`src/TESShared/IOManager.cpp:156-158`):** Worker thread pushes `Task1` to `pPostProcessQueue` and sets `BS_TASK_STATE_COMPLETED`.
- **T1 (`src/TESShared/IOManager.cpp:225-230`):** Main thread calls `CancelTask(Task1)`, transitioning `Task1` to `BS_TASK_STATE_CANCELED` while `Task1` remains in `pPostProcessQueue`.
- **T2 (`src/TESShared/ModelLoader.cpp:4368-4370`):** Main thread inserts replacement `Task2` under the same `pRef` / `pAnimIdle` / cell key.
- **T3 (`src/TESShared/IOManager.cpp:1037`):** `UpdateQueue()` pops canceled `Task1` and calls `Task1->PostProcess()`.
- **T4 (`src/TESShared/ModelLoader.cpp:3009,3343`):** `Task1->PostProcess()` unconditionally removes `pRef` / `pAnimIdle` from the tracking map, orphaning `Task2`.
- **T5 (`src/TESShared/ModelLoader.cpp:3007,3342`):** Owner `BipedAnim` / `AnimIdle` is destroyed without finding `Task2` to cancel; `Task2->PostProcess()` dereferences freed `pBipedAnim` / `pAnimIdle` (`0xC0000005`).

## Stage-4 Runtime Proof Plan (Standalone `Oblivion64.exe`)
- Run `Oblivion64.exe` with `--guard-heap 1` and 2-core affinity (`0x3`), throttling post-process budget (`iPostProcessMilliseconds=0`) while cycling NPC helmet equip/idle/unload or rapid exterior `coc` hops.
- **Oracle:** `0xC0000005` AV in `QueuedHelmet::PostProcess` / `QueuedAnimIdle::PostProcess`.

## Proposed Fix & Ripple Surface
- Guard `if (!sptask->GetTaskCanceled()) sptask->PostProcess();` in `IOManager::UpdateQueue()` (`IOManager.cpp:1037`), and audit `ModelLoader::UpdateAttachDistant3DQueue` (`ModelLoader.cpp:4087`) and `ExteriorCellLoader::PostProcessFinishedTasks` (`ExteriorCellLoader.cpp:302`) for matching `BS_TASK_STATE_CANCELED` filtering.

- **Audit Unit / Packet:** `AU-0-2` / `PKT-AU-0-2-01` (`origin/main` @ `81c0ecd`, Tier-0 direct `Gemini Carbon (High)`)
