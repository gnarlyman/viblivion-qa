# S-86: `InventoryChanges::RemoveWorn` Deletes `pExtra` Without Unlinking From `pExtraObjectList` When `SInt16` Count Wrap Empties `pCurrent`

| Field | Value |
|---|---|
| **ID** | `S-86` |
| **Domain** | Game Issue (`viblivion`) / `AI / Ownership` |
| **Rule / Axes** | `PB-009` (`ITERATOR_INVALIDATION`, `RAW_PTR_LIFETIME`, `BUFFER_ARITHMETIC`) |
| **Severity** | `HIGH` |
| **PR Relation** | `NONE` |
| **Status** | **OPEN — Stage-3 static proof confirmed; queued for Stage-4 runtime verification** |
| **Backlog** | [`docs/ISSUE_TRACKER.md`](../../ISSUE_TRACKER.md) |

## Summary & Static Proof
In `InventoryChanges::RemoveWorn()` (`src/TESShared/InventoryChanges.cpp:5606-5618`), when an unequipped item's `ExtraDataList* pExtra` merges into an existing stack `pCurrent` via `pCurrent->SetCount(pCurrent->GetCount() + (SInt16)aiNumber)` (`5608`) and `pCurrent->IsExtraListEmpty()` becomes `true` (`5609`), lines `5611-5612` remove and delete `pCurrent` and skip `else pchangeItem->pExtraObjectList->Remove(pExtra);`—yet line `5616` unconditionally executes `delete pExtra;`, leaving freed `pExtra` linked inside `pchangeItem->pExtraObjectList`. Because neither `InventoryChanges::AddItem` (`5432`) nor `RemoveWorn` (`5520-5608`) clamps `SInt16` stack arithmetic and `ExtraDataList::CompareListForContainer(pCurrent)` (`ExtraDataList.cpp:395-415`) is asymmetric (checking only `pCurrent`'s extras and skipping `EXTRA_COUNT`), any multi-extra `pExtra` merging into a wrapped count-only stack (`ExtraCount::iCount == -1` at `65,535` items, or `(SInt16)aiNumber == -1`) hits `SetCount(0)` -> `pCurrent->IsExtraListEmpty() == true` and corrupts `pExtraObjectList` with a dangling pointer.

## Chronological Witness (`T0..Tk`)
- **T0 (`InventoryChanges.cpp:5432`):** Player has 1 equipped sword `pExtra` (`EXTRA_WORN` + `EXTRA_HEALTH` + `EXTRA_QUICK_KEY`/`EXTRA_POISON`) and an unworn stack `pCurrent` of `65,535` swords (`30000 + 30000 + 5535` -> `EXTRA_COUNT(-1)`).
- **T1 (`Actor.cpp:11920` -> `InventoryChanges.cpp:5595`):** `RemoveWorn` (`aiNumber = 1`) clears `EXTRA_WORN`; `pExtra` retains 2 extras (`ItemsInList() == 2 > 1`).
- **T2 (`InventoryChanges.cpp:5606-5608`):** `pExtra->CompareListForContainer(pCurrent)` returns `false`; `pCurrent->SetCount((-1) + 1)` deletes `EXTRA_COUNT`, emptying `pCurrent`.
- **T3 (`InventoryChanges.cpp:5609-5616`):** `pCurrent` is unlinked and deleted; `pExtra` is **not** unlinked, then `delete pExtra;` frees `pExtra` in place.
- **T4 (`InventoryChanges.cpp:3033`):** `save` or `InventoryMenu` walks `pExtraObjectList` and faults on freed `pExtra` (`0xC0000005`).

## Stage-4 Runtime Proof Plan (Standalone `Oblivion64.exe`)
- **Flags / Fixture:** `--guard-heap 1`, `NONE` (pure vanilla assets).
- **Steps:** Equip 1 Iron Longsword (`0001C603`), damage its health (`player.ModEquippedCurrentHealth -5`) and hotkey or poison it; run `player.additem 0001C603 30000`, `player.additem 0001C603 30000`, `player.additem 0001C603 5535`; run `player.unequipitem 0001C603` then `save repro_au1b1_03`.
- **Oracle:** Deterministic `0xC0000005` UAF AV walking `pchangeItem->pExtraObjectList` vs clean unequip and save.

## Proposed Fix & Ripple Surface
- Unconditionally call `pchangeItem->pExtraObjectList->Remove(pExtra);` before `delete pExtra;` at `InventoryChanges.cpp:5609-5616` regardless of `pCurrent->IsExtraListEmpty()`, enforce symmetric `CompareListForContainer` checks (`!pExtra->CompareListForContainer(pCurrent) && !pCurrent->CompareListForContainer(pExtra)`), and clamp `SInt16` `ExtraCount` arithmetic in `AddItem` (`5432`) and `RemoveWorn` (`5608`).

- **Audit Unit / Packet:** `AU-1B-1` / `PKT-au1b1-03` (`origin/main` @ `81c0ecd`, Wave 6 `Helium -> Neon -> Carbon`, Playbook `v1.4`)
