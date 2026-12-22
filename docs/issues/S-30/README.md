# S-30: `ModelLoader::~ModelLoader` Frees `Model*` / `KFModel*` Before Draining `BackgroundCloneThread` and `IOManager` (Quit Write-After-Free)

| Field | Value |
|---|---|
| **ID** | `S-30` |
| **Domain** | Game Issue (`viblivion`) / `64-bit / x64` |
| **Rule / Axes** | `PB-010` (`TEARDOWN_ORDER`, `RAW_PTR_LIFETIME`, `CONCURRENCY_LOCKFREE`) |
| **Severity** | `CRITICAL` |
| **PR Relation** | `NONE` |
| **Status** | **OPEN_REPRO_DEFERRED** — 2 attempts (`vib_run_13825` `--guard-heap 1`, `vib_run_13827` `--guard-heap 2`, both quit 3 frames after `coc ICWaterfront02` and exited `0` with no `GuardHeap.log`). |
| **Backlog** | [`docs/ISSUE_TRACKER.md`](../../ISSUE_TRACKER.md) |

## Summary & Static Proof
`Model::DecRefCount()` (`ModelLoader.h:481`) and `KFModel::DecRefCount()` only decrement `iRefCount` without self-deleting; `ModelLoader` owns `Model` / `KFModel` deletion. However, `QueuedReference::spModel` (`ModelLoader.h:786`), `QueuedModel::spModel` (`ModelLoader.h:967`, including `QueuedDistantLOD`), and `QueuedKF::spKFModel` (`ModelLoader.h:891`) hold `NiPointer<Model>` / `NiPointer<KFModel>`. During shutdown (`TES.cpp:4986-4990`), `ModelLoader::~ModelLoader()` (`ModelLoader.cpp:5506-5555`) deletes every remaining `Model*` and `KFModel*` in `pModelMap` / `pKFModelMap` (lines `5518, 5532, 5544`) **before** deleting `pQueuedReferencesMap` (`5553`), **before** stopping/deleting `pBackgroundCloneThread` and `pCloneReferencesQueue` (`5554`), and **before** `TES::~TES()` deletes `pIOManager` (`TES.cpp:4989`). Destroying any remaining tasks in those queues/maps runs `~NiPointer`, executing `InterlockedDecrement(&iRefCount)` on already-freed `Model` / `KFModel` memory.

## Chronological Witness (`T0..Tk`)
- `T0` (`src/TESShared/ModelLoader.h:786, 891, 967`): In-flight `QueuedReference`, `QueuedDistantLOD`, `QueuedModel`, or `QueuedKF` tasks hold `NiPointer<Model>` / `NiPointer<KFModel>`.
- `T1` (`src/TESShared/TES.cpp:4986-4989`): `TES::~TES()` calls `delete pModelLoader` before `delete pIOManager`.
- `T2` (`src/TESShared/ModelLoader.cpp:5518, 5532, 5544`): `ModelLoader::~ModelLoader()` `delete`s all `Model*` and `KFModel*` instances still in `pModelMap` / `pKFModelMap`.
- `Tk` (`src/TESShared/ModelLoader.cpp:5553-5554`, `src/TESShared/TES.cpp:4989`): Deleting `pQueuedReferencesMap`, `pBackgroundCloneThread` (`pCloneReferencesQueue`), and `pIOManager` (`pPostProcessQueue` / `TaskMap`) destroys those tasks, executing `InterlockedDecrement` on freed `Model` / `KFModel` blocks.

## Stage-4 Runtime Proof Plan (Standalone `Oblivion64.exe`)
- Launch `Oblivion64.exe --guard-heap 1` (and `--guard-heap 2`), hop two exterior cells (`coc AnvilExterior01` -> `coc ICWaterfront02`) and immediately run `qqq` mid-stream.
- **Confirming Oracle:** `0xC0000005` AV on `InterlockedDecrement` during `~ModelLoader` / `~IOManager` (and `GuardHeap.log` `write after free` under `--guard-heap 2`).

## Proposed Fix & Ripple Surface
- Stop/cancel `IOManager` and `BackgroundCloneThread` (and drain `pCloneReferencesQueue`, `pPostProcessQueue`, `pAttachDistant3DTaskQueue`, and `pQueued*Map`) **before** `pDataHandler->ClearData()` and **before** `ModelLoader::~ModelLoader()` frees remaining `pModelMap` / `pKFModelMap` entries.

- **Audit Unit / Packet:** `AU-0-1-2` / `PKT-au012-03` (`origin/main` @ `81c0ecd`, Tier-0 direct `Gemini Carbon (High)`)
