# S-89: `InventoryChanges::CleanUpBadData` Freed `BSSimpleList` Node UAF & Stale `pWorn` Pollution During `LoadGame`

| Field | Value |
|---|---|
| **ID** | `S-89` |
| **Domain** | Game Issue (`viblivion`) / `Save / Serialization` |
| **Rule / Axes** | `PB-009` (`ITERATOR_INVALIDATION`, `RAW_PTR_LIFETIME`, `SAVELOAD_SYMMETRY`) |
| **Severity** | `CRITICAL` |
| **PR Relation** | `NONE` |
| **Status** | **OPEN — Stage-3 static proof confirmed; queued for Stage-4 runtime verification** |
| **Backlog** | [`docs/ISSUE_TRACKER.md`](../../ISSUE_TRACKER.md) |

## Summary & Static Proof
In `InventoryChanges::CleanUpBadData()` (`src/TESShared/InventoryChanges.cpp:762-812`), invoked unconditionally by `InventoryChanges::LoadGame()` (`2832`), the worn enchanted/leveled `AMMO_ID` merge loop (`787-810`) pre-fetches `pNode = pNode->m_pkNext` (`792`) and then calls `pInventoryItem->pExtraObjectList->RemoveAll()` (`806`) without breaking out of the `for` loop. `BSSimpleList<T>::RemoveAll()` (`src/TESShared/BSSimpleList.inl:73-83`) deletes all `m_pkNext` tail nodes, so the next iteration dereferences freed `pNode->m_item` (`789`). Compounding this, the `pPlayer` ownership-strip loop (`766-775`) reuses `ExtraDataList* pWorn` and never resets `pWorn = 0`, causing `RemoveAll()` to fire on iteration 1 on `pPlayer` with only 2 non-default `ExtraDataList` nodes (and on iteration 2 on NPCs with >= 3 nodes), while also leaking unmerged `ExtraDataList` instances.

## Chronological Witness (`T0..Tk`)
- **T0 (`src/TESShared/InventoryChanges.cpp:2832`):** `InventoryChanges::LoadGame` loads an actor's `ItemChange` entries and calls `CleanUpBadData()`.
- **T1 (`src/TESShared/InventoryChanges.cpp:766-775`):** On `pPlayer` with 2 non-default `ExtraDataList*` nodes `[N0(worn), N1(leveled)]` for a base-container `AMMO_ID`, the ownership loop leaves `pWorn = E1` (non-null).
- **T2 (`src/TESShared/InventoryChanges.cpp:787-792`):** Iter 1 reads `E0` from `N0` and advances `pNode = N1`.
- **T3 (`src/TESShared/InventoryChanges.cpp:806` & `BSSimpleList.inl:78`):** Non-null `pWorn` causes `pExtraObjectList->RemoveAll()` to execute `delete N1` (or `delete N2` on an NPC's 3-node list) without `break;`.
- **T4 (`src/TESShared/InventoryChanges.cpp:789`):** Iter 2 reads `pNode->m_item` from freed `N1` -> deterministic `0xC0000005` UAF.

## Stage-4 Runtime Proof Plan (Standalone `Oblivion64.exe`)
1. Enable a minimal `.esp` adding `0x0003BF9E` (count 10) and a `TESLevItem` resolving to `0x0003BF9E` (count 10) to `Player` (`0x00000007`) base `TESContainer`.
2. Launch `Oblivion64.exe --guard-heap 1`, start a new game, run `player.equipitem 0003BF9E`, and run `save ammo_cleanup_uaf`.
3. Run `load ammo_cleanup_uaf`.
- **Confirming Oracle:** Immediate `0xC0000005` access violation at `InventoryChanges::CleanUpBadData` (`InventoryChanges.cpp:789-791`).
- **Falsifying Oracle:** Clean load across 10/10 `--guard-heap 1` runs when `.ess` contains >= 2 non-default `ExtraDataList` nodes on the worn base-container ammo.

## Proposed Fix & Ripple Surface
- Reset `pWorn = 0;` after line `776` before line `781`, delete discarded `ExtraDataList*` instances other than `pWorn` before `RemoveAll()`, and `break;` (or merge all extra lists first, then collapse `pExtraObjectList` once outside the loop).
- Audit sibling `BSSimpleList<ExtraDataList*>` mutation loops in `CleanUpBadData` Pass 2 (`910-1140`), `RemoveNonStolenItems` (`7381-7435`), and `RemoveStolenItems` (`7441-7512`).

- **Audit Unit / Packet:** `AU-1B-1` / `PKT-au1b1-06` (`origin/main` @ `81c0ecd`, Wave 6 `Helium -> Neon -> Carbon`, Playbook `v1.4`)
