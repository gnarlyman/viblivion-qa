# G-56: Write After Free on a `DistantLODLoaderTask` Reference Count During the Jail Teleport (`s_crime_bounty_jail_stolen_confiscation`, `--guard-heap 2`)

| Field | Value |
|---|---|
| **ID** | `G-56` |
| **Domain** | Game Issue (candidate) / task reference counting |
| **Category / Title** | Write After Free on a `DistantLODLoaderTask` Reference Count During the Jail Teleport (`s_crime_bounty_jail_stolen_confiscation`, `--guard-heap 2`) |
| **Status** | **OPEN — 1 of 12 guard-heap-2 runs; writer unproven** |
| **Backlog** | [`docs/ISSUE_TRACKER.md`](../../ISSUE_TRACKER.md) |

## Summary & Triage Log

`V#3195` (build 53) `GuardHeap.log`: `Write after free: block … size 72, first bad byte at offset 8; allocated from (rva): 104b8b b4ef7 b809f bb85a b5cd5 3a428e`; dump `Oblivion64.exe.4512.dmp`. Worker w40 (cdb, build-53 PDB): allocated in `DistantLODLoader::QueueCellLoad` (`DistantLODLoader.cpp:958-995`) ← `GridDistantArray::UpdateDistant3DForWorld` (`GridDistant.cpp:508`) ← `TES::LeaveInterior` ← `PositionPlayer`; of its two 0x48-byte allocations only `DistantLODLoaderTask` has a counter at +8 (`iRefCount`), and the damage is exactly one decrement on poison (`dddddddd'dddddddc`). Its quarantine neighbours with the same allocation stack were all freed by `IOManager::UpdateQueue+0xf3` (the `NiPointer` release, `IOManager.cpp:988-1000`) during `PlayerCharacter::PayFine` → `LeaveInterior` → `LoadQueuedPriority`, so the task was most likely deleted normally and released once more afterwards. The block's own freeing stack is lost because `CanaryHeap::Free` overwrites `aapFreedBy[uiQNext]` before reporting (`MemoryHeap.cpp:827-834`). Hypotheses (unproven): workers take a reference after reading a raw `Data` pointer from the lock-free `TaskMap`/`LODMap` (`IOManager.cpp:500`, `DistantLODLoader.cpp:666/694`) racing the main thread's last release, or an extra release in the cancel path (`DistantLODLoaderTask::Cancel`, `RemoveCell`). Not 64-bit (layouts check out); Retail comparison not done (`UpdateQueue`, `LODMap::GetNext`/`GetAt` `0x00642BF0`/`0x0043E3E0`, `Cancel` `0x004BCCB0`). Not G-53/G-47/G-55. Nothing upstream (`3af1a55`, PR #57 already in build 53). Next: canary-heap diagnostics that keep the outgoing block's freeing stack and assert on a non-positive `DecRefCount` (a `.. iblivion` change, needs a user decision).
