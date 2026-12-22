## EVIDENCE_PACKET: PKT-au1b1-03

### Block 1: Header & Deduplication Metadata
- **Packet ID:** `PKT-au1b1-03`
- **Merged Stage-1 Leads:** `["AU-1B-1-L04"]`
- **Playbook Rule & Axes:** `PB-009` (`ITERATOR_INVALIDATION`, `RAW_PTR_LIFETIME`, `BUFFER_ARITHMETIC`)
- **Primary Location & Symbol:** `src/TESShared/InventoryChanges.cpp:5600-5622` (`InventoryChanges::RemoveWorn`)
- **Impact Class:** `UAF_CRASH` (dangling freed `ExtraDataList*` retained in `pchangeItem->pExtraObjectList`)
- **`pr_relation`:** `NONE` *(Neither PR `#144` nor PR `#155` touches `RemoveWorn`; no duplicate in `G-154..G-175` or `S-1..S-56`.)*

### Block 2: Defect Claim & Violated Engine Invariant
Every `ExtraDataList*` deleted by `InventoryChanges::RemoveWorn()` must first be unlinked from `pchangeItem->pExtraObjectList`. At `InventoryChanges.cpp:5606-5618`, when an unequipped `pExtra` merges into a compatible stack `pCurrent` via `pCurrent->SetCount(pCurrent->GetCount() + (SInt16)aiNumber)` and `pCurrent->IsExtraListEmpty()` becomes `true` (because `ExtraDataList::SetCount(0)` or `SetCount(1)` removes `EXTRA_COUNT` from a count-only `ExtraDataList`), the `if` branch removes and deletes `pCurrent` and skips `else pchangeItem->pExtraObjectList->Remove(pExtra);`—yet line `5616` unconditionally executes `delete pExtra;`, leaving the freed `ExtraDataList*` linked inside `pchangeItem->pExtraObjectList`.

### Block 3: Verbatim Primary & Multi-Hop Code Slices

```cpp
// src/TESShared/InventoryChanges.cpp:5595-5625
            pExtra->SetWorn(false, ableft);
            if (pExtra->ItemsInList() <= 1)
                pExtra->SetCount(0);
            if (!pExtra->IsExtraListEmpty())
            {
                BSSimpleList<ExtraDataList*>* pkItemExtraObjectFirst = pchangeItem->pExtraObjectList;
                while (pkItemExtraObjectFirst && pkItemExtraObjectFirst->m_item && bResult)
                {
                    ExtraDataList* pCurrent = pkItemExtraObjectFirst->m_item;
                    if (pExtra && !pExtra->CompareListForContainer(pCurrent) && pExtra != pCurrent)
                    {
                        pCurrent->SetCount(pCurrent->GetCount() + (SInt16)aiNumber);
                        if (pCurrent->IsExtraListEmpty())
                        {
                            pchangeItem->pExtraObjectList->Remove(pCurrent);
                            delete pCurrent;
                        }
                        else
                            pchangeItem->pExtraObjectList->Remove(pExtra);
                        delete pExtra;
                        pExtra = 0;
                        bResult = false;
                    }
                    else
                        pkItemExtraObjectFirst = pkItemExtraObjectFirst->m_pkNext;
                }
            }
            else
            {
                pchangeItem->pExtraObjectList->Remove(pExtra);
                delete pExtra;
                bResult = false;
            }
```

```cpp
// src/TESShared/ExtraDataList.cpp:395-417
bool ExtraDataList::CompareListForContainer(ExtraDataList* apCompare)
{
    BaseExtraList::ExtraCritSection.Enter("ExtraDataList::CompareListForContainer");
    for (BSExtraData* work = apCompare->pHead; work; work = work->GetNext())
    {
        if (work->GetExtraType() == EXTRA_SCRIPT || work->GetExtraType() == EXTRA_OWNERSHIP)
        {
            BaseExtraList::ExtraCritSection.Leave();
            return true;
        }
        if (work->GetExtraType() == EXTRA_COUNT)
            continue;
        UInt8 type = work->GetExtraType();
        BSExtraData* mine = GetExtraData(type);
        if (!mine || mine->Compare(work))
        {
            BaseExtraList::ExtraCritSection.Leave();
            return true;
        }
    }
    BaseExtraList::ExtraCritSection.Leave();
    return false;
    BaseExtraList::ExtraCritSection.Leave();
    return true;
}
```

```cpp
// src/TESShared/ExtraDataList.cpp:2709-2719
void ExtraDataList::SetCount(SInt16 aiCount)
{
    ExtraCount* pcount = (ExtraCount*)GetExtraData(EXTRA_COUNT);
    if (aiCount == 0 || aiCount == 1)
    {
        if (pcount)
            RemoveExtra(pcount, true);
    }
    else if (pcount)
        pcount->iCount = aiCount;
    else
        AddExtra(new ExtraCount(aiCount));
}
```

```cpp
// src/TESShared/ExtraDataList.h:203
    bool IsExtraListEmpty() { return !this->pHead; }
```

### Block 4: Complete Sink / Caller / Lock Audit Matrix
| Hop Role | Symbol & `file:lines` | Clears / Guards State? | Exact Observation |
|---|---|---|---|
| Sink | `InventoryChanges::RemoveWorn` (`InventoryChanges.cpp:5606-5618`) | `NO` | `if (pCurrent->IsExtraListEmpty())` skips `pchangeItem->pExtraObjectList->Remove(pExtra)` then unconditionally calls `delete pExtra`. |
| Helper | `ExtraDataList::CompareListForContainer` (`ExtraDataList.cpp:395-417`) | `NO` | Only walks `apCompare` (`pCurrent`) and skips `EXTRA_COUNT`, returning `false` ("equal") for any count-only `pCurrent` regardless of `pExtra`'s remaining extras (e.g., `EXTRA_COUNT`, `EXTRA_HEALTH`, `EXTRA_POISON`). |
| Helper | `ExtraDataList::SetCount` (`ExtraDataList.cpp:2709-2719`) | `NO` | Passing `aiCount == 0` or `aiCount == 1` deletes `EXTRA_COUNT`, making a count-only `pCurrent` satisfy `pCurrent->IsExtraListEmpty() == true`. |
| Callers | `Actor::UnEquipObject` (`Actor.cpp:11949`), `TESObjectREFR::RemoveWornItem` (`TESObjectREFR.cpp:1766`), `InventoryChanges::RemoveAllItems` (`2101,2232`) | `NO` | Pass `SInt32 aiNumber` (which `5608` narrows to `SInt16`), including arrow stack counts `>= 32768` (`(SInt16)65535 == -1`) or script-supplied `aiNumber`. |

### Block 5: Step-by-Step Chronological Trigger Witness (`T0..Tk`)
- **T0:** Player holds an arrow/stackable equippable `ItemChange` with two `ExtraDataList` nodes: (a) `pCurrent` containing only `EXTRA_COUNT(2)` (e.g., from a 2-arrow stack added via `AddItem`), and (b) `pExtra` containing `EXTRA_WORN` + `EXTRA_COUNT(65535)` (or `EXTRA_WORN` + `EXTRA_QUICK_KEY` + `EXTRA_COUNT`, with `aiNumber = 65535`, i.e., `player.additem 00017829 65535`).
- **T1:** Player unequips the stack (`Actor::UnEquipObject` -> `InventoryChanges::RemoveWorn` with `aiNumber = 65535`).
- **T2:** Line `5595` clears `EXTRA_WORN`. Because `pExtra` still holds `EXTRA_COUNT` (or `EXTRA_QUICK_KEY` / `EXTRA_HEALTH`, `ItemsInList() >= 2` or `pExtra->IsExtraListEmpty() == false`), execution enters line `5600`.
- **T3:** At line `5606`, `pExtra->CompareListForContainer(pCurrent)` skips `EXTRA_COUNT` on `pCurrent` and returns `false` ("compatible").
- **T4:** Line `5608` computes `pCurrent->GetCount() + (SInt16)aiNumber = 2 + (-1) = 1` and calls `pCurrent->SetCount(1)`. `ExtraDataList::SetCount(1)` deletes `EXTRA_COUNT`, leaving `pCurrent->pHead == nullptr`.
- **T5:** `pCurrent->IsExtraListEmpty()` (`5609`) is `true` -> lines `5611-5612` remove and delete `pCurrent`, skipping `else pchangeItem->pExtraObjectList->Remove(pExtra)`, and line `5616` executes `delete pExtra;`.
- **T6:** The freed `ExtraDataList* pExtra` remains linked in `pchangeItem->pExtraObjectList`. Opening inventory, saving (`ItemChange::GetSaveSize`/`SaveGame`), or calling `GetWorn` dereferences freed `pExtra` -> deterministic `0xC0000005` under `--guard-heap 1`.

### Block 6: Sibling & Ripple-Surface Inventory
- **Horizontal Siblings:** `InventoryChanges::AddItem` (`InventoryChanges.cpp:5426-5457`) uses the same `CompareListForContainer` + `SetCount` + `if (pCurrent->IsExtraListEmpty())` pattern, but there `pList` is NOT yet inserted into `pFoundItem->pExtraObjectList`, so deleting `pList` at line `5453` does not leave a dangling node. `RemoveWorn` uniquely already has `pExtra` linked inside `pchangeItem->pExtraObjectList`.
- **Sink Call-Site Siblings:** All 4 call sites (`Actor.cpp:11949`, `TESObjectREFR.cpp:1766`, `InventoryChanges.cpp:2101,2232`) flow through `RemoveWorn:5606-5618`.

### Block 7: Best Counter-Arguments & Open Uncertainties for Stage-3 Review
- **Reaching `pCurrent->IsExtraListEmpty()`:** Requires `pCurrent` to hold ONLY `EXTRA_COUNT` (which `AddItem` lines `5472-5480` legitimately creates when `ainumber > 1` on a new `ItemChange`, e.g., picking up a world stack of 2 arrows) AND `(SInt16)(pCurrent->GetCount() + (SInt16)aiNumber)` to equal `0` or `1` (requiring either `SInt16` wraparound via large arrow stack `65535`/`65536 - count`, or negative `aiNumber`, or `pCurrent` having `iCount = -1` from a leveled item). Also check whether `pExtra` can have `ItemsInList() > 1` after `SetWorn(false)` — yes, e.g. `EXTRA_COUNT` + `EXTRA_QUICK_KEY`, or `EXTRA_HEALTH` + `EXTRA_POISON`, or `EXTRA_COUNT` alone when `ItemsInList() == 1`? Wait: at lines `5596-5597`, `if (pExtra->ItemsInList() <= 1) pExtra->SetCount(0);` clears `EXTRA_COUNT` if it was the *only* remaining extra, so `pExtra` needs at least 2 remaining extras (e.g., `EXTRA_COUNT` + `EXTRA_QUICK_KEY` or `EXTRA_HEALTH` + `EXTRA_COUNT`) to stay non-empty at line `5600` — and because `CompareListForContainer(pCurrent)` only checks extras present on `pCurrent` (asymmetric!), `pExtra` having `EXTRA_QUICK_KEY` or `EXTRA_HEALTH` STILL matches count-only `pCurrent`!

---
