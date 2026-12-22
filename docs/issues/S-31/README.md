# S-31: `ModelLoader` Lock-Free `Model` / `KFModel` Cache TOCTOU UAF & `UInt16 Model::GetRefCount()` Wraparound

| Field | Value |
|---|---|
| **ID** | `S-31` |
| **Domain** | Game Issue (`viblivion`) / `64-bit / x64` |
| **Rule / Axes** | `PB-007` (`CONCURRENCY_LOCKFREE`, `RAW_PTR_LIFETIME`, `MOD_LIMITS`) |
| **Severity** | `CRITICAL` |
| **PR Relation** | `NONE` |
| **Status** | **OPEN — Stage-3 static proof confirmed; queued for Stage-4 runtime verification** |
| **Backlog** | [`docs/ISSUE_TRACKER.md`](../../ISSUE_TRACKER.md) |

## Summary & Static Proof
In 1.2 (`Oblivion64.exe`), `ModelLoader` replaced 1.1's `pLock`-guarded string maps with lock-free `pModelMap` and `pKFModelMap` (`ModelLoader.h:432-433`). `FindModel` (`ModelLoader.cpp:508-514`) and `FindKFModel` (`3525-3539`) return raw `Model*` / `KFModel*` without atomically retaining `iRefCount`. When `QueuedModel::Run()` (`ModelLoader.cpp:3560`) or `QueuedKF::Run()` (`3580`) looks up a model on the IO worker thread concurrently with main-thread `ReleaseModel` -> `TryAndRemoveModel` (`453-462`) or `ClearUnusedModels` (`680-715`), the main thread sees `GetRefCount() == 0`, unlinks the entry, and `delete`s the `Model`/`KFModel` before (or immediately after) the worker thread's `NiPointer` assignment increments `iRefCount`. Additionally, `Model::GetRefCount()` (`ModelLoader.h:472`) truncates `SInt32 iRefCount` to `UInt16`, wrapping to `0` at `65,536` live references (and `ReleaseModel` at `526` truncates `UInt32 aiNumDecrements` to `-(SInt16)`).

## Chronological Witness (`T0..Tk`)
- `T0` (`src/TESShared/ModelLoader.h:468-482`): `Model* M` in `pModelMap` drops to `iRefCount == 0`.
- `T1` (`src/TESShared/ModelLoader.cpp:3560, 508-514`): IO thread `QueuedModel::Run()` obtains raw `Model* M` from `FindModel()`.
- `T2` (`src/TESShared/ModelLoader.cpp:455-461`): Main thread `TryAndRemoveModel` (or `ClearUnusedModels`) sees `M->GetRefCount() == 0`, removes `M` from `pModelMap`, and `delete`s `M`.
- `Tk` (`src/TESShared/ModelLoader.cpp:3560, 4247`): IO thread executes `M->IncRefCount()` on freed `M` and clones `M->GetModel()` (`0xC0000005`).

## Stage-4 Runtime Proof Plan (Standalone `Oblivion64.exe`)
- Run `Oblivion64.exe --guard-heap 1` pinned to 2 cores (`0x3`) at unlocked FPS, cycling background NIF loads against main-thread model release/purge.
- **Confirming Oracle:** `0xC0000005` AV in `Model::IncRefCount` / `KFModel::IncRefCount` or `QueuedReference::BackgroundClone` reading freed `Model`.

## Proposed Fix & Ripple Surface
- Guard `Model`/`KFModel` lookup-and-retain (`FindModel`/`QueueModel`/`FindKFModel` returning `NiPointer<Model>`/`NiPointer<KFModel>`) and check-zero-and-unlink (`TryAndRemoveModel`/`ReleaseKF`/`ClearUnusedModels`) under a cache lock (or CAS `iRefCount` with a dead-sentinel state), and widen `Model::GetRefCount()` / `ModRefCount()` from 16-bit to 32-bit `SInt32`.

- **Audit Unit / Packet:** `AU-0-1-2` / `PKT-au012-04` (`origin/main` @ `81c0ecd`, Tier-0 direct `Gemini Carbon (High)`)
