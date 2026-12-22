# S-32: `BSTreeManager::CreateTreeForReference` Initializes `BSTreeModel` Unlocked & `ResetTreeLODLimits` Walks `pModelMap` Without `TreeCritSection`

| Field | Value |
|---|---|
| **ID** | `S-32` |
| **Domain** | Game Issue (`viblivion`) / `Rendering / Vulkan / Shader` |
| **Rule / Axes** | `PB-008` (`CONCURRENCY_LOCKFREE`, `RAW_PTR_LIFETIME`, `RENDER_RESOURCE`) |
| **Severity** | `HIGH` |
| **PR Relation** | `NONE` |
| **Status** | **OPEN — Stage-3 static proof confirmed; queued for Stage-4 runtime verification** |
| **Backlog** | [`docs/ISSUE_TRACKER.md`](../../ISSUE_TRACKER.md) |

## Summary & Static Proof
`BSTreeManager::GetModel` (`BSTreeManager.cpp:540-577`) publishes an uninitialized `new BSTreeModel` into `pModelMap` and releases `TreeCritSection` before `CreateTreeForReference` (`830-850`) calls `InitFromBase` and `CreateArt` (neither of which acquires `TreeCritSection` or `g_kTreeModelLock`). When `QueuedTreeModel::Run` (`ModelLoader.cpp:3815`, IO thread) and `TESBoundTreeObject::Clone3D` (`TESObject.cpp:161`, Main thread) concurrently build the same `TESObjectTREE*`, `GetRefCount() > 2` either dispatches `InitAsInstance` against a half-initialized `BSTreeModel` (`pSpeedTree` set at `BSTreeModel.cpp:560` before `Compute`/`CreateGeometry`/`CreateArt` complete) or causes both threads to skip `InitFromBase` altogether. Separately, `BSTreeManager::ResetTreeLODLimits` (`BSTreeManager.cpp:488-501`) iterates `pModelMap` without `TreeCritSection`.

## Chronological Witness (`T0..Tk`)
- `T0` (`src/TESShared/SpeedTree/BSTreeManager.cpp:569-575`): IO thread inserts uninitialized `BSTreeModel` into `pModelMap` and leaves `TreeCritSection`.
- `T1` (`src/TESShared/SpeedTree/BSTreeModel.cpp:560`): IO thread sets `pSpeedTree = pspeedtree` inside `InitFromBase` before geometry computation finishes.
- `T2` (`src/TESShared/SpeedTree/BSTreeManager.cpp:826-833`): Main thread calls `CreateTreeForReference` for the same tree form, receives `spbasemodel` with `RefCount == 3 > 2`, and enters `InitAsInstance(spbasemodel)`.
- `Tk` (`src/TESShared/SpeedTree/BSTreeModel.cpp:998-1051`): `InitAsInstance` calls `pSpeedTree->MakeInstance()` and reads geometry arrays concurrently with IO thread `Compute`/`CreateGeometry`/`DeleteBranchGeometry`/`CreateArt`.

## Stage-4 Runtime Proof Plan (Standalone `Oblivion64.exe`)
- Run `Oblivion64.exe --guard-heap 1` under 2-core affinity (`0x3`), hopping into forest cells after `pcb` while issuing `player.placeatme` on matching `TESObjectTREE` forms.
- **Confirming Oracle:** `0xC0000005` crash in `BSTreeModel::InitAsInstance` / `CSpeedTreeRT` or failed tree 3D creation.

## Proposed Fix & Ripple Surface
- Hold `g_kTreeModelLock` (or a per-model initialization lock) across `InitFromBase` + first base `CreateArt` and test `spbasemodel->bInitialized` / `eType != BTMT_NONE` rather than `GetRefCount() > 2`; acquire `BSTreeManager::TreeCritSection` in `ResetTreeLODLimits` (and re-check `pModelMap` after locking in `ClearModelCache`).

- **Audit Unit / Packet:** `AU-0-1-2` / `PKT-au012-05` (`origin/main` @ `81c0ecd`, Tier-0 direct `Gemini Carbon (High)`)
