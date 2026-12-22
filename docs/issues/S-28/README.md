# S-28: `RefMap` Clears `NiPointer` `Data` Before Unlink CAS and Aliases `pDeleteHead` Inside `Data`

| Field | Value |
|---|---|
| **ID** | `S-28` |
| **Domain** | Game Issue (`viblivion`) / `64-bit / x64` |
| **Rule / Axes** | `PB-007` (`CONCURRENCY_LOCKFREE`, `RAW_PTR_LIFETIME`, `X64_PORT_ABI`) |
| **Severity** | `CRITICAL` |
| **PR Relation** | `COVERED_BY_OPEN_PR(fork#42)` |
| **Status** | **OPEN — Stage-3 static proof confirmed; covered by open `gnarlyman/viblivion#42`** |
| **Backlog** | [`docs/ISSUE_TRACKER.md`](../../ISSUE_TRACKER.md) |

## Summary & Static Proof
On `origin/main`, `LockFreeMap<TESObjectREFR*, NiPointer<QueuedReference>>` (`RefMap`, which also backs `pQueuedHelmetMap`, `pQueuedAnimIdleMap`, and `LipMap` via `reinterpret_cast`) still lacks the `pDeletedNext` fix landed for `TaskMap` in `9147eb3` and proposed in `gnarlyman/viblivion#42`. `RefMap::LockFreeMapInterface::RemoveAt` (`DistantLODLoader.cpp:1262`) assigns `Current.GetPointer()->Data = 0` before the unlink CAS on `pPrev`, while `DeleteNode` (`ModelLoader.cpp:6818`) overwrites `*(HashListNode**)&apNode->Data = pDeleteHead` inside `NiPointer<QueuedReference>::m_pObject`. Concurrent unlinking or hazard-protected readers invoke `NiPointer::IncRefCount()` / `DecRefCount()` on a raw `HashListNode*` (`pDeleteHead`) or double-drop the task reference and sever `pDeleteHead`.

## Chronological Witness (`T0..Tk`)
- `T0` (`src/TESShared/ThreadSafeStructures.h:846-856`): `RefMap::HashListNode` aliases the deleted-list link inside `NiPointer<QueuedReference> Data`.
- `T1` (`src/TESShared/DistantLODLoader.cpp:1259-1261`): Thread A marks `Current->pNext` in `RemoveAt` and is preempted before `Current->Data = 0`.
- `T2` (`src/TESShared/ModelLoader.cpp:6751, 6817-6818`): Thread B's `Find` unlinks `Current` and calls `DeleteNode(Current)`, releasing `Data` and writing `pDeleteHead` (`HashListNode*`) into `Current->Data`.
- `Tk` (`src/TESShared/DistantLODLoader.cpp:1262`): Thread A resumes and executes `Current->Data = 0`, calling `DecRefCount()` / virtual `DeleteThis()` on `pDeleteHead` (`HashListNode*`) and zeroing Thread B's deleted-list link.

## Stage-4 Runtime Proof Plan (Standalone `Oblivion64.exe`)
- Run `Oblivion64.exe` with `--guard-heap 1` under 2-core affinity (`0x3`) executing rapid exterior `coc` + `pcb` streaming loops.
- **Confirming Oracle:** `0xC0000005` AV in `RefMap::LockFreeMapInterface::RemoveAt` / `GetAt` / `NiPointer::operator=`.

## Proposed Fix & Ripple Surface
- Merge `gnarlyman/viblivion#42` (`HashListNode* pDeletedNext` on `RefMap::HashListNode`, removing pre-unlink `Data = 0` in `RemoveAt`), keep `LipMap::HashListNode` layout synchronized, and address sibling `G-164` (`ModelMap`) and `G-165` (atomic/locked `NiPointer` reader retention).

- **Audit Unit / Packet:** `AU-0-1-2` / `PKT-au012-01` (`origin/main` @ `81c0ecd`, Tier-0 direct `Gemini Carbon (High)`)
