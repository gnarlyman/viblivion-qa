# S-87: `InventoryChanges::RemoveAllItems` Loop 1 Null `pextra` Dereference on `TestAllCells 5` & Unchecked `pitem` Reuse

| Field | Value |
|---|---|
| **ID** | `S-87` |
| **Domain** | Game Issue (`viblivion`) / `Console / Script Dispatch` |
| **Rule / Axes** | `PB-012` (`RAW_PTR_LIFETIME`, `ITERATOR_INVALIDATION`) |
| **Severity** | `MEDIUM` |
| **PR Relation** | `NONE` |
| **Status** | **OPEN — Stage-3 static proof confirmed; queued for Stage-4 runtime verification** |
| **Backlog** | [`docs/ISSUE_TRACKER.md`](../../ISSUE_TRACKER.md) |

## Summary & Static Proof
In `InventoryChanges::RemoveAllItems` (`src/TESShared/InventoryChanges.cpp:2171-2189`), Loop 1 (iterating base-container items) handles `abRemoveOwnership` by stripping ownership from ownership-only (or ownership+count) `ExtraDataList` nodes and setting `pextra = 0;` (`2177`), then unconditionally dereferences `pextra->GetCount()` at lines `2182-2183`. Loop 2 (`2255-2275`) in the exact same function guards lines `2266-2270` with `if (pextra)` and re-fetches `pitem = GetObjectInList(pObj, true, 0)` before reading `pitem->pExtraObjectList` (which Loop 1 also omits at `2187`).

## Chronological Witness (`T0..Tk`)
- **T0 (`InventoryChanges.cpp:2171`):** A container/NPC in the current cell holds a base-container item with an `ExtraDataList*` carrying `EXTRA_OWNERSHIP` (`iExtraItems == 1`).
- **T1 (`TESScriptFunctions.cpp:1814` -> `TESSaveLoadGame.cpp:7305` -> `TESObjectCELL.cpp:4328`):** Console `tac 5` (`TestAllCells 5`) runs `SaveGameTest()`, calling `RemoveAllItems(pref, pPlayer, 0, 0, 1)`.
- **T2 (`InventoryChanges.cpp:2176-2177`):** Loop 1 calls `pextra->RemoveOwnership()` and sets `pextra = 0;`.
- **T3 (`InventoryChanges.cpp:2182`):** `inumberremove -= pextra->GetCount();` dereferences `nullptr` (`0xC0000005`).

## Stage-4 Runtime Proof Plan (Standalone `Oblivion64.exe`)
- **Flags / Fixture:** `--guard-heap 1`, `NONE` (pure vanilla assets).
- **Steps:** In `coc AnvilMorvaynsPeacemakers`, steal 1 owned Repair Hammer (`0000000C`), place it into a container whose base inventory includes `0000000C`, and run `tac 5`.
- **Oracle:** Deterministic `0xC0000005` AV at `InventoryChanges::RemoveAllItems` (`2182`) vs clean completion of `tac 5`.

## Proposed Fix & Ripple Surface
- Mirror Loop 2 (`2266-2275`) in Loop 1 (`2182-2189`): wrap `inumberremove -= pextra->GetCount(); RemoveItem(...);` in `if (pextra)` and re-fetch `pitem = GetObjectInList(pObj, true, 0); if (!pitem) break;` before `pList = pitem->pExtraObjectList;`.

- **Audit Unit / Packet:** `AU-1B-1` / `PKT-au1b1-04` (`origin/main` @ `81c0ecd`, Wave 6 `Helium -> Neon -> Carbon`, Playbook `v1.4`)
