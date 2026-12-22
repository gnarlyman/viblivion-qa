## EVIDENCE_PACKET: PKT-au1b1-06

### Block 1: Header & Deduplication Metadata
- **Packet ID:** `PKT-au1b1-06`
- **Merged Stage-1 Leads:** `["AU-1B-1-L07"]`
- **Playbook Rule & Axes:** `PB-009` (`ITERATOR_INVALIDATION`, `RAW_PTR_LIFETIME`, `SAVELOAD_SYMMETRY`)
- **Primary Location & Symbol:** `src/TESShared/InventoryChanges.cpp:764-812` (`InventoryChanges::CleanUpBadData`)
- **Impact Class:** `UAF_CRASH` (`LoadGame` deterministic UAF on freed `BSSimpleList<ExtraDataList*>` node)
- **`pr_relation`:** `NONE` *(Neither PR `#144` nor PR `#155` touches `CleanUpBadData`; no duplicate in `G-154..G-175` or `S-1..S-56`.)*

### Block 2: Defect Claim & Violated Engine Invariant
Iterating a `BSSimpleList<ExtraDataList*>` must not continue advancing a node iterator after calling `RemoveAll()`, which frees all chained `m_pkNext` nodes. Inside `InventoryChanges::CleanUpBadData()` (called unconditionally on every `InventoryChanges::LoadGame()` at line `2832`), the enchanted-ammo merge loop (`789-810`) pre-fetches `pNode = pNode->m_pkNext` (`794`) and then executes `pInventoryItem->pExtraObjectList->RemoveAll()` (`808`), deleting `pNode` and all remaining tail nodes while continuing the `for` loop to read `pNode->m_item` (`791`) from freed memory. Compounding this, lines `766-775` (for `pThis->pRef == pPlayer`) assign the local `pWorn` variable inside the ownership-stripping loop and **never reset `pWorn = 0`** before line `789`, so on `pPlayer` even **2** `ExtraDataList*` nodes trigger `RemoveAll()` on iteration 1 and fault on iteration 2 (on NPCs, `>= 3` nodes fault on iteration 3).

### Block 3: Verbatim Primary & Multi-Hop Code Slices

```cpp
// src/TESShared/InventoryChanges.cpp:762-814
            if (pObj->GetFormType() == AMMO_ID)
            {
                ExtraDataList* pWorn = 0;
                if (pThis->pRef == pPlayer)
                {
                    for (BSSimpleList<ExtraDataList*>* pNode = pInventoryItem->pExtraObjectList; pNode;)
                    {
                        if (!pNode->m_item)
                            break;
                        pWorn = pNode->m_item;
                        pNode = pNode->m_pkNext;
                        pWorn->RemoveOwnership();
                    }
                }
                if (pInventoryItem->GetWorn(false) && !pInventoryItem->IsEnChanted())
                {
                    if (pInventoryItem->iNumber > 0 && pInventoryItem->iNumber >= pList->m_item->i_count)
                        pInventoryItem->iNumber = 0;
                }
                else if (pInventoryItem->GetWorn(false) && pInventoryItem->IsEnChanted())
                {
                    if (pInventoryItem->iNumber < 0)
                        pInventoryItem->SetWorn(false, false, true);
                    if (pInventoryItem->GetAmountNonDefaultExtra() > 1)
                    {
                        for (BSSimpleList<ExtraDataList*>* pNode = pInventoryItem->pExtraObjectList; pNode;)
                        {
                            ExtraDataList* pExtraList = pNode->m_item;
                            if (!pExtraList)
                                break;
                            pNode = pNode->m_pkNext;
                            if (pExtraList->GetWorn(false))
                            {
                                if (!pWorn)
                                {
                                    pWorn = pExtraList;
                                    continue;
                                }
                            }
                            else if (!pWorn)
                                continue;
                            pWorn->RemoveAll(true);
                            pWorn->DuplicateExtraListForContainer(pExtraList);
                            pWorn->SetWorn(true, false);
                            pInventoryItem->pExtraObjectList->RemoveAll();
                            pInventoryItem->pExtraObjectList->AddHead(pWorn);
                        }
                    }
                    if (pInventoryItem->iNumber < pInventoryItem->GetExtraTotalCount())
                        pInventoryItem->iNumber = pInventoryItem->GetExtraTotalCount();
                }
```

```cpp
// src/TESShared/BSSimpleList.inl:73-83
template <class T> BSSIMPLELIST_REMOVEALL_INLINE
void BSSimpleList<T>::RemoveAll()
{
    while (m_pkNext)
    {
        BSSimpleList<T>* pkSave = m_pkNext->m_pkNext;
        delete m_pkNext;
        m_pkNext = pkSave;
    }
    m_item = 0;
}
```

```cpp
// src/TESShared/InventoryChanges.cpp:2815-2834 (Unconditional LoadGame caller)
void InventoryChanges::LoadGame()
{
    LOAD_BLOCK_BEGIN_OUTER(OBLIVION_SRC_LINE(0x2154, 0x214C, 0x2138), "..\\TES Shared\\InventoryChanges.cpp");
    UInt16 icount;
    pSaveLoadGame->LoadGameData(&icount, 2);
    for (SInt32 i = 0; i < icount; i++)
    {
        ItemChange* pchange = new ItemChange;
        pchange->LoadGame();
        if (pchange->pContainerObj)
            pListofChanges->AddHead(pchange);
        else
        {
            pchange->DeleteAllExtra();
            delete pchange;
        }
    }
    CleanUpBadData();
    LOAD_BLOCK_END(OBLIVION_SRC_LINE(0x2167, 0x215F, 0x214B), "..\\TES Shared\\InventoryChanges.cpp");
}
```

### Block 4: Complete Sink / Caller / Lock Audit Matrix
| Hop Role | Symbol & `file:lines` | Clears / Guards State? | Exact Observation |
|---|---|---|---|
| Sink (UAF) | `InventoryChanges::CleanUpBadData` (`InventoryChanges.cpp:789-810`) | `NO` | Calls `pInventoryItem->pExtraObjectList->RemoveAll()` (`808`) after advancing `pNode = pNode->m_pkNext` (`794`), freeing `pNode`, then reads `pNode->m_item` (`791`) on next iteration. |
| Compounding Bug | `InventoryChanges::CleanUpBadData` (`InventoryChanges.cpp:766-775`) | `NO` | Reuses `pWorn` without resetting it to `0` after the `pPlayer` ownership-strip loop, so `pWorn` enters `789` already non-null (triggering `RemoveAll()` on iteration 1 with only 2 extra lists!). |
| Alloc/Free | `BSSimpleList<T>::RemoveAll` (`BSSimpleList.inl:73-83`) | `NO` | Deletes every node in `m_pkNext` chain (`delete m_pkNext`). |
| Caller | `InventoryChanges::LoadGame` (`InventoryChanges.cpp:2832`) | `NO` | Invoked unconditionally for every loaded actor/container with `CHANGE_REFR_INVENTORY` during `LoadGame`. |

### Block 5: Step-by-Step Chronological Trigger Witness (`T0..Tk`)
- **T0:** An NPC (e.g., archer/guard/bandit whose base `TESNPC` container includes an enchanted arrow `AMMO_ID`, or a modded player base container with enchanted ammo) has that ammo equipped (`GetWorn(false) == true`, `IsEnChanted() == true`) with `>= 3` non-default `ExtraDataList*` nodes (`[N0(worn), N1, N2]`, e.g., worn + quick-keyed/owned/leveled stacks; or on `pPlayer`, just `2` nodes `[N0, N1]`!).
- **T1:** Game saves and loads that `.ess` (`InventoryChanges::LoadGame` -> `CleanUpBadData()` at `InventoryChanges.cpp:2832`).
- **T2 (NPC path, 3 nodes `[N0, N1, N2]`):**
  - Iter 1 (`pNode = N0`): advances `pNode = N1`; `pExtraList->GetWorn(false)` is true -> sets `pWorn = E0`, `continue`.
  - Iter 2 (`pNode = N1`): advances `pNode = N2` (heap-allocated node); `pWorn` is non-null -> executes `pInventoryItem->pExtraObjectList->RemoveAll()` (`808`), calling `delete N1` and **`delete N2`**!
  - Iter 3 (`pNode = N2`, FREED!): `pNode != nullptr` -> line `791` reads `pNode->m_item` -> **immediate `0xC0000005` UAF under `--guard-heap 1`**!
- **T2' (Player path, only 2 nodes `[N0, N1]`):** Lines `766-775` leave `pWorn = E1` (non-null!). Iter 1 (`pNode = N0`) advances `pNode = N1`, falls through directly to `808` `RemoveAll()` (calling `delete N1`), and Iter 2 reads freed `N1->m_item` at line `791` -> **immediate `0xC0000005` UAF**! (Bonus: `pExtraList` objects other than `pWorn` are also leaked when `RemoveAll()` drops them.)

### Block 6: Sibling & Ripple-Surface Inventory
- **Horizontal Siblings:** Note that `ItemChange::IsEnChanted()` (`InventoryChanges.h:103`) actually tests `HasLeveledItem()` (as noted in header comment!), meaning ANY worn base-container `AMMO_ID` carrying `EXTRA_LEVELITEM` (standard on vanilla leveled archer NPCs!) enters `else if (pInventoryItem->GetWorn(false) && pInventoryItem->IsEnChanted())` at line `781`!
- **Sink Call-Site Siblings:** `CleanUpBadData()` Pass 2 (`910-1140`) does not duplicate this `RemoveAll()`-mid-loop pattern.

### Block 7: Best Counter-Arguments & Open Uncertainties for Stage-3 Review
- **Precondition check (`IsEnChanted()` and `GetAmountNonDefaultExtra() > 1`):** Requires an `AMMO_ID` item present in the actor's base `TESContainer` (`GetOriginalContainer()->GetObjectList()`) that is currently worn (`GetWorn(false)`), satisfies `IsEnChanted()` (which in `InventoryChanges.h:103` checks `HasLeveledItem()` — common on leveled archers/guards), and has `GetAmountNonDefaultExtra() > 1` (at least 2 non-default `ExtraDataList` stacks on `pPlayer`, or 3 on an NPC, e.g., worn leveled ammo + a stolen or separately-owned/leveled stack of the same arrow type in `.ess`). Once those 2–3 stacks exist in the save, the UAF on `LoadGame` is 100% deterministic.

---
