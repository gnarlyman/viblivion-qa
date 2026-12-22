# S-29: `ModelLoader::CancelReference` Fails to Synchronize with `BackgroundCloneThread` (UAF on `QueuedReference::pRef`)

| Field | Value |
|---|---|
| **ID** | `S-29` |
| **Domain** | Game Issue (`viblivion`) / `64-bit / x64` |
| **Rule / Axes** | `PB-008` (`CONCURRENCY_LOCKFREE`, `RAW_PTR_LIFETIME`, `TEARDOWN_ORDER`) |
| **Severity** | `CRITICAL` |
| **PR Relation** | `NONE` |
| **Status** | **OPEN_REPRO_DEFERRED** — 2 attempts (`vib_run_13826` invalid cell, `vib_run_13830` `AnvilExterior01` 205 steps exited `0` under `--guard-heap 1`); likely needs 2-core affinity `0x3` + higher cycle count. |
| **Backlog** | [`docs/ISSUE_TRACKER.md`](../../ISSUE_TRACKER.md) |

## Summary & Static Proof
`QueuedReference` (`ModelLoader.h:784`) stores a raw `TESObjectREFR* pRef`. Once child model IO finishes on `IOManager`, `QueuedReference::CheckFinished()` (`ModelLoader.cpp:3465`) pushes non-actor tasks to `BackgroundCloneThread::pCloneReferencesQueue` (`ModelLoader.h:1082`), and `IOManager` marks the `BSTask` `BS_TASK_STATE_COMPLETED`. When `pRef` is subsequently destroyed or its cell is evicted, `ModelLoader::CancelReference` (`ModelLoader.cpp:2315-2323`) and `CancelReferencesForCell` call `IOManager::CancelTask`, which in `BS_TASK_STATE_COMPLETED` (`IOManager.cpp:231-236`) sets `BS_TASK_STATE_CANCELED` and returns immediately **without pausing or waiting for `BackgroundCloneThread`**. If `BackgroundCloneThread::ThreadUpdate()` (`ModelLoader.cpp:4279-4280`) has already entered `QueuedReference::BackgroundClone()`, `~TESObjectREFR` frees `pRef` on the main thread while `BackgroundClone()` dereferences `pRef` (`GetParentCell()`, `IsActor()`, `Load3D()`) on `BackgroundCloneThread`.

## Chronological Witness (`T0..Tk`)
- `T0` (`src/TESShared/ModelLoader.h:784`): `QueuedReference` caches raw `TESObjectREFR* pRef`.
- `T1` (`src/TESShared/ModelLoader.cpp:3465`): `CheckFinished()` enqueues `this` on `pCloneReferencesQueue`; `eState` becomes `BS_TASK_STATE_COMPLETED`.
- `T2` (`src/TESShared/ModelLoader.cpp:4279-4280`): `BackgroundCloneThread` passes `!GetTaskCanceled()` and enters `BackgroundClone()`.
- `T3` (`src/TESShared/ModelLoader.cpp:2318-2319`, `src/TESShared/IOManager.cpp:231-236`): Main Thread runs `CancelReference(pRef)` -> `CancelTask` returns immediately from `BS_TASK_STATE_COMPLETED` -> `~TESObjectREFR` frees `pRef`.
- `Tk` (`src/TESShared/ModelLoader.cpp:4231, 4246-4247`): `BackgroundClone()` dereferences freed `pRef` and invokes virtual `pRef->Load3D()`.

## Stage-4 Runtime Proof Plan (Standalone `Oblivion64.exe`)
- Run `Oblivion64.exe --guard-heap 1` at unlocked FPS; loop exterior `PlaceAtMe` of non-actor world objects followed 1-3 frames later by cell hop + `pcb` / deletion.
- **Confirming Oracle:** `0xC0000005` AV on `BackgroundCloneThread` in `QueuedReference::BackgroundClone` / `TESObjectREFR::Load3D`.

## Proposed Fix & Ripple Surface
- In `ModelLoader::CancelReference` and `CancelReferencesForCell`, pause `BackgroundCloneThread` (`PauseBackgroundCloning()` / `ResumeBackgroundCloning()`) whenever the canceled `QueuedReference` is in `BS_TASK_STATE_COMPLETED` (or track an active `pCloningRef` / per-task cloning state waited on by `CancelTask`).

- **Audit Unit / Packet:** `AU-0-1-2` / `PKT-au012-02` (`origin/main` @ `81c0ecd`, Tier-0 direct `Gemini Carbon (High)`)
