# S-91: `InventoryChanges::RemoveNonStolenItems` & `RemoveStolenItems` Freed List-Node and Freed `ItemChange*` UAF After `RemoveItem`

| Field | Value |
|---|---|
| **ID** | `S-91` |
| **Domain** | Game Issue (`viblivion`) / `AI / Ownership` |
| **Rule / Axes** | `PB-009` (`ITERATOR_INVALIDATION`, `RAW_PTR_LIFETIME`) |
| **Severity** | `CRITICAL` |
| **PR Relation** | `NONE` |
| **Status** | **OPEN — Stage-3 static proof confirmed; queued for Stage-4 runtime verification** |
| **Backlog** | [`docs/ISSUE_TRACKER.md`](../../ISSUE_TRACKER.md) |

## Summary & Static Proof
In `InventoryChanges::RemoveNonStolenItems` (`src/TESShared/InventoryChanges.cpp:7381-7435`, called on jail release at `PlayerCharacter.cpp:7793`), two iterator/lifetime violations occur across `RemoveItem`:
1. **Node-count vs item-count bug + freed `plistextra` / `pInventoryItem` UAF (`7407-7429`):** When `pextra->GetOwner()` belongs to another NPC, line `7409` computes `inumber = GetAmountNonDefaultExtra() + GetAmountDefaultExtra()` (counting *nodes*, not summed stack counts!) and calls `RemoveItem(..., iNumber - inumber, apExtra=0)` (`7411`). If `EXTRA_OWNERSHIP` is counted in `GetExtraTotalDefaultCount()`, `RemoveItem` calls `RemoveHead()` (which executes `delete m_pkNext` at `BSSimpleList.inl:120`, freeing the node `plistextra` points to on Iter 2 before line `7429` reads `plistextra->m_pkNext`). If `EXTRA_OWNERSHIP` is not counted in `GetExtraTotalDefaultCount()`, `RemoveItem` drains `pInventoryItem->iNumber` while leaving all `ExtraDataList*` nodes intact, so a subsequent non-stolen stack (`uiStacks >= 2` -> `bReset = true`) drops `pitem->iNumber` to `0` (`!pitem->iNumber && !iBase` -> `delete pitem` at `6821`) and line `7426` reads freed `pInventoryItem->pExtraObjectList`.
2. **Sibling missing `GetObjectInList` re-fetch (`7496`):** `RemoveStolenItems` (`7496`, `bMore` branch) also reads `pInventoryItem->pExtraObjectList` after `RemoveItem` without checking whether `RemoveItem:6821` freed `pInventoryItem`.

## Chronological Witness (`T0..Tk`)
- **T0 (`PlayerCharacter.cpp:7793`):** Jail release runs `pPrisonContainer->GetContainerChanges()->RemoveNonStolenItems(pPrisonContainer, pPlayer)` (`iBase == 0`).
- **T1 (`InventoryChanges.cpp:7409-7411`):** Owned stack with `count > 1` passes `iNumber - nodeCount` to `RemoveItem(..., apExtra=0)`.
- **T2 (`InventoryChanges.cpp:6595, 6821`):** Either `RemoveHead()` frees `N2` (while `plistextra == N2`) or `iNumber` drains to `0` on the next `bReset` stack and `RemoveItem:6821` executes `delete pitem`.
- **T3 (`InventoryChanges.cpp:7426, 7429`):** Dereferences freed `pInventoryItem->pExtraObjectList` (`7426`) or freed `plistextra->m_pkNext` (`7429`) -> deterministic `0xC0000005` UAF.

## Stage-4 Runtime Proof Plan (Standalone `Oblivion64.exe`)
1. Launch `Oblivion64.exe --guard-heap 1`, create 3 stacks of 2 Lockpicks owned by 3 NPCs and 2 stacks of 2 Repair Hammers owned by `NPC_A` and `Player` (`0x00000007`) in player inventory.
2. Run `player.setcrimegold 100`, submit to a guard (`Go to Jail`), run `<EvidenceChestRef>.RemoveAllItems <PrisonChestRef>` in console, and activate the jail bedroll to serve sentence.
- **Confirming Oracle:** Immediate `0xC0000005` UAF in `InventoryChanges::RemoveNonStolenItems` (`InventoryChanges.cpp:7426` or `7429`).
- **Falsifying Oracle:** Clean jail release across 10/10 `--guard-heap 1` runs with stolen stacks retained in `pPrisonContainer`.

## Proposed Fix & Ripple Surface
- In `RemoveNonStolenItems:7409`, sum actual extra stack counts (`GetExtraTotalCount()` / owned stack counts) when removing loose unowned count (once, not per owned node!) and re-fetch `pInventoryItem = GetObjectInList(pObj, true, 0)` after every `RemoveItem` call in `RemoveNonStolenItems` (`7411, 7419`), `RemoveStolenItems` (`7487`), and `RemoveAllItems` Loop 1 (`2187`).

- **Audit Unit / Packet:** `AU-1B-1` / `PKT-au1b1-08` (`origin/main` @ `81c0ecd`, Wave 6 `Helium -> Neon -> Carbon`, Playbook `v1.4`)
