# G-165: Non-Atomic `NiPointer` Copy in `RefMap` / `TaskMap` Readers Races `DeleteNode`

| Field | Value |
|---|---|
| **ID** | `G-165` |
| **Domain** | Game Issue (code audit / candidate) / lock-free containers & task lifetime |
| **Category / Title** | `RefMap` / `TaskMap` readers copy `NiPointer` non-atomically while `DeleteNode` clears `apNode->Data = 0` (UAF / double-free window) |
| **Status** | **OPEN — code-audit finding (2026-12-21, Carbon High); remains even with `9147eb3` and fork #42** |
| **Backlog** | [`docs/ISSUE_TRACKER.md`](../../ISSUE_TRACKER.md) |

## Summary & Evidence

Found during the 2026-12-21 Gemini Carbon (High) audit of `fork/fix/g56-refmap-x64-delete` (`gnarlyman/viblivion#42`).

Even **with** both [`9147eb3`](https://github.com/new-coke/viblivion/commit/9147eb387f53bff26fcec5b45a4378b59c40f4c4) (`TaskMap`) and [fork #42](https://github.com/gnarlyman/viblivion/pull/42) (`RefMap`, `aaf465c`), the hazard-pointer slots (`pReferencedNodes[0..2]`) only defer `delete pNode` in `ScanForDeletedNodes()` — they do **not** defer `apNode->Data = 0` in `DeleteNode()`.

- In `RefMap`: `GetAt` (`src/TESShared/ModelLoader.cpp:6884`), `GetFirst` (`6617`), `GetNext` (`7097, 7114`), and `FindValue` (`6785`) execute `arData = Current.GetPointer()->Data;`, which loads `other.m_pObject` non-atomically and then calls `m_pObject->IncRefCount()` (`NiSmartPointer.h:82-84`).
- If the remover thread unlinks `Current`, executes `DeleteNode` (`apNode->Data = 0`), and releases the task's last external reference between the reader's load of `m_pObject` and its `IncRefCount()`, the reader performs:
  1. `IncRefCount()` on freed memory (write-after-free), followed by
  2. `DecRefCount()` (`1 -> 0`) when `arData` leaves scope (double-free / virtual call on a poisoned vtable).
- Minor companion issue: `RefMap::LockFreeMapInterface::GetAt` (`ModelLoader.cpp:6885-6886`) does not clear `arData = 0` when `Current->GetMark()` sets `bResult = false`.

## Affected Multi-Threaded Maps

- `IOManager` `TaskMap` (post-`9147eb3`)
- `ModelLoader::pQueuedReferencesMap`, `ModelLoader::pQueuedHelmetMap`, `LipSyncBackgroundManager::LipMap` (post-fork `#42`)

## Reproduction Status

Not yet reproduced in `Oblivion64.exe` (code-audit finding only; narrow race window between pointer load and `IncRefCount()`).
