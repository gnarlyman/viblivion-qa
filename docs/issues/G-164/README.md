# G-164: `ModelMap` Clears `Data` Before Unlink CAS and Stores `pDeleteHead` in `Data` (Multi-Threaded Node/Key Leak)

| Field | Value |
|---|---|
| **ID** | `G-164` |
| **Domain** | Game Issue (code audit / candidate) / lock-free containers & memory lifetime |
| **Category / Title** | `ModelMap` (`pModelMap`, `pKFModelMap`, `pBackgroundLoadedTreeMap`) clears `Data = 0` before unlink CAS in `RemoveAt` and stores `pDeleteHead` in `Data` |
| **Status** | **OPEN — code-audit finding (2026-12-21, Carbon High); not reproduced in-game** |
| **Backlog** | [`docs/ISSUE_TRACKER.md`](../../ISSUE_TRACKER.md) |

## Summary & Evidence

Found during the 2026-12-21 Gemini Carbon (High) audit of `fork/fix/g56-refmap-x64-delete` (`gnarlyman/viblivion#42`).

`ModelMap` (`LockFreeMap<char const*, Model*>`, which also backs `pKFModelMap` and `BSTreeManager::pBackgroundLoadedTreeMap` = `LockFreeMap<TESObjectREFR*, BSTreeNode*>`) is **still unfixed on `origin/main` (`81c0ecd`)** and keeps both lock-free deletion defects removed from `TaskMap` by [`9147eb3`](https://github.com/new-coke/viblivion/commit/9147eb387f53bff26fcec5b45a4378b59c40f4c4) and from `RefMap` by [fork #42](https://github.com/gnarlyman/viblivion/pull/42) (`aaf465c`):

1. **`RemoveAt` clears `Data = 0` before unlink CAS:** `src/TESShared/SpeedTree/BSTreeManager.cpp:1161` writes `Current.GetPointer()->Data = 0;` after marking `pNext` and before attempting the unlink CAS on `pPrev`. Because `Data` is a raw pointer (not `NiPointer`), it cannot double-decrement a refcount; however, `pModelMap`, `pKFModelMap`, and `pBackgroundLoadedTreeMap` are shared across the IO worker thread (`QueuedModel::Finish`, `QueuedKF::Finish`, `AddBackgroundLoadedTree`) and main/clone threads. If `RemoveAt` is preempted after marking `pNext` and another thread's `Find` unlinks the node and calls `DeleteNode` (which sets `apNode->Data = (Model*)pDeleteHead`), `RemoveAt` resuming and writing `Data = 0` **severs the other thread's `pDeleteHead` list**, leaking older parked nodes and heap-allocated `char*` keys.
2. **`DeleteNode` / `ScanForDeletedNodes` reuse `Data` for `pDeleteHead`:** `src/TESShared/ThreadSafeStructures.h:1615` and `src/TESShared/ModelLoader.cpp:6472, 6478` store the deleted-list link in `apNode->Data`. `ModelMap::GetAt` (`ModelLoader.cpp:6505-6507`) and `GetFirst` (`ModelLoader.cpp:6585-6587`) can read `(Model*)pDeleteHead` into `arData` without clearing `arData = 0` when returning `false` on a marked node (benign today only because 1.2 callers check the `bool` return before reading `arData`).

## Proposed Fix

Port the same `#ifdef VIBLIVION` `pDeletedNext` pattern from `9147eb3` / fork `#42` to `ModelMap::HashListNode`, `DeleteNode`, `ScanForDeletedNodes`, and `RemoveAt` (and clear `arData = 0` when returning `false` on a marked node in `GetAt`/`GetFirst`).

## Reproduction Status

Not yet reproduced in `Oblivion64.exe` (code-audit finding only; leak/latent hazard rather than an observed crash).
