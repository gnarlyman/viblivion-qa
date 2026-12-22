# S-174: ProcessEscort / ProcessEscortOneHour queued-item loop passes freed ExtraDataList* plist to Actor::DropObject and omits pQueued null check

| Field | Value |
|---|---|
| **ID** | `S-174` |
| **Domain** | Game Issue (`viblivion`) / `AI / Ownership` |
| **Rule / Axes** | `PB-001` (`RAW_PTR_LIFETIME`) |
| **Severity** | `CRITICAL` |
| **PR Relation** | `NONE` |
| **Status** | **OPEN — Stage-3 static proof confirmed; queued for Stage-4 runtime verification** |
| **Backlog** | [`docs/ISSUE_TRACKER.md`](../../ISSUE_TRACKER.md) |

## Summary & Static Proof
In `MiddleHighProcess::ProcessEscortOneHour` (`src/Oblivion/AI/MiddleHighProcess.cpp:6092-6171`) and its horizontal siblings in `HighProcess` (`src/Oblivion/AI/HighProcess.cpp:6565-6598, 7690-7722`), `ExtraDataList* plist` (`:6094`) and `UInt32 id` (`:6097`) are initialized for the first item `pitem` and never reset inside `while (!ObjectList.IsEmpty())` (`:6134`). When `pitem` is a 1-count item with extra data dropped at a non-container marker, `Actor::DropObject` -> `InventoryChanges::RemoveItem` (`src/TESShared/InventoryChanges.cpp:6402, 6447`) deletes `plist`. Any subsequent queued item without an `ExtraDataList` (`pQueued->pExtraObjectList == nullptr`) skips `:6151` and passes the freed non-null `plist` to `Actor::DropObject` (`:6168`), crashing immediately at `Actor.cpp:4316` (`list->GetWorn(false)`). In addition, `ItemChange* pQueued = apActor->GetInventoryItem(...)` (`:6140`) is dereferenced at `:6146`, `:6150`, and `:6168` without a null check.

## Chronological Witness (`T0..Tk`)
- **T0 (`src/Oblivion/AI/MiddleHighProcess.cpp:6094-6127`):** `plist` is set to `pitem->pExtraObjectList->m_item`; `apActor->DropObject` frees `plist` via `InventoryChanges::RemoveItem` (`InventoryChanges.cpp:6402, 6447`).
- **T1 (`src/Oblivion/AI/MiddleHighProcess.cpp:6134-6151`):** `while (!ObjectList.IsEmpty())` fails to reset `plist = 0; id = 0;`, omits `if (!pQueued)`, and leaves `plist` holding the freed pointer when `pQueued->pExtraObjectList == nullptr`.
- **T2 (`src/Oblivion/AI/MiddleHighProcess.cpp:6168` -> `src/Oblivion/AI/Actor.cpp:4316`):** `apActor->DropObject(pQueued->pContainerObj, plist, ...)` calls `list->GetWorn(false)` on freed memory -> deterministic `0xC0000005` UAF under `--guard-heap 1`.

## Stage-4 Runtime Proof Plan (Standalone `Oblivion64.exe`)
- **Flags / Fixture:** `--guard-heap 1` + minimal `.esp` with an NPC running an Escort-Object weapon/combat-wear package to an `XMarker`, carrying one damaged/worn 1-count weapon and one pristine unworn 1-count weapon queued in `ObjectList`.
- **Repro:** `coc` to the test cell (or run 1-hour `Wait` off-screen) and let the NPC drop both weapons at the `XMarker`.
- **Pass/Fail Oracle:** Confirm `0xC0000005` UAF at `Actor::DropObject` (`Actor.cpp:4316`); falsified if 10/10 runs complete without faulting.

## Proposed Fix & Ripple Surface
- Inside `while (!ObjectList.IsEmpty())` in `MiddleHighProcess.cpp:6134-6170`, `HighProcess.cpp:6565-6598`, and `HighProcess.cpp:7690-7722`, guard `if (!pQueued) continue;` and initialize local `ExtraDataList* plist = pQueued->pExtraObjectList ? pQueued->pExtraObjectList->m_item : 0;` and `UInt32 id = (plist && plist->GetReferencePointer()) ? plist->GetReferencePointer()->GetFormID() : 0;` fresh on every iteration.

- **Audit Unit / Packet:** `AU-1C-5-2` / `PKT-w81c5mh-02` (`origin/main` @ `81c0ecd`, Wave 8 `Helium -> Neon -> Carbon`, Playbook `v1.5`)
- **Cross-Reference:** Consolidated with `PKT-w81c4hpb-04` (covers both `MiddleHighProcess::ProcessEscortOneHour` and `HighProcess::ProcessEscort`/`ProcessEscortOneHour` `ObjectList` loops).
