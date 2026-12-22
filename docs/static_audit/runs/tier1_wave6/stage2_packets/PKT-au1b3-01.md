## EVIDENCE_PACKET: PKT-au1b3-01

### Block 1: Header & Deduplication Metadata
- **Packet ID:** `PKT-au1b3-01`
- **Merged Stage-1 Leads:** `["AU-1B-3-L01"]`
- **Playbook Rule & Axes:** `PB-002` (`TEARDOWN_ORDER`, `RAW_PTR_LIFETIME`)
- **Primary Location & Symbol:** `src/TESShared/TESObjectCELL.cpp:4848-4886` (`TESObjectCELL::ClearRefList`)
- **Impact Class:** `UAF_CRASH`
- **`pr_relation`:** `COVERED_BY_OPEN_PR(gnarlyman/viblivion#15)` *(fork `#15` moves `plist->RemoveHead()` before `delete pref`, adds `UnlinkReference`, and clears `pPlayer->GetExtra()->SetPersistentCell(0)` on `0x400` persistent cells; related to `G-125` macOS quit-teardown crash; passed forward per Stage-2 rule never to kill `COVERED_BY_OPEN_PR`)*

### Block 2: Defect Claim & Violated Engine Invariant
A container teardown loop must unlink the head node from `listReferences` **before** invoking `delete pref` (whose destructor can re-enter `RemoveReference` on the same list), and must clear every back-pointer (`ExtraPersistentCell`) pointing to the dying cell for references that outlive it (such as `pPlayer`). In `TESObjectCELL::ClearRefList()`, `delete pref` runs at lines 4867 and 4875 while `pref` is still at the head of `listReferences`, and `plist->RemoveHead()` runs only afterward at line 4877; when `this` is a persistent cell (`0x400`) torn down with `!pDataHandler->GetClearingData()`, `~TESObjectREFR()` removes `pref` from `this->listReferences` first, so line 4877 pops the **next** reference (`pref2`) without deleting it, leaving `pref2` leaked with a dangling `ExtraPersistentCell` pointing to the freed `TESObjectCELL`. Additionally, when `pref == pPlayer` on a `0x400` persistent cell (lines 4879-4883), `ClearRefList()` clears `SetParentCell(0)` but fails to clear `pPlayer->GetExtra()->SetPersistentCell(0)`, leaving a dangling `TESObjectCELL*` on `pPlayer` until `delete pPlayer`.

### Block 3: Verbatim Primary & Multi-Hop Code Slices

1. `src/TESShared/TESObjectCELL.h:927-935` (field declaration):
```cpp
    TESObjectLAND* pCellLand;       // 40. Name src: OR PDB
    TESPathGrid* pCellGrid;         // 44. Name src: OR PDB
    BSSimpleList<TESObjectREFR*> listReferences; // 48. Name src: OR PDB
    union                           // 50: same slot in Get/SetWorldSpace and SetTempDataOffset (interior flag picks)
    {
        TESWorldSpace* pWorldSpace;  // exterior. Name src: OR PDB
        UInt32 iTempDataOffset;      // interior. Name src: OR PDB
    };
    NiPointer<NiNode> spCell3D;               // 54. Name src: OR PDB
```

2. `src/TESShared/TESObjectCELL.cpp:4848-4886` (`TESObjectCELL::ClearRefList` — delete-before-unlink & missing `SetPersistentCell(0)` on `pPlayer`):
```cpp
void TESObjectCELL::ClearRefList()
{
    CellRefLockEnter();
    BSSimpleList<TESObjectREFR*>* plist = &listReferences;
    for (BSSimpleList<TESObjectREFR*>* node = &this->listReferences; node; node = &this->listReferences)
    {
        if (node->IsEmpty())
            break;
        TESObjectREFR* pref = node->m_item;
        if (pref != pPlayer)
        {
            bool bpersistentremoved = false;
            if ((GetFormFlags() & 0x400) && pDataHandler && !pDataHandler->GetClearingData())
                bpersistentremoved = true;
            if (pref->GetRefPersists() && !GetInterior() && !bpersistentremoved)
            {
                if (this->GetFormFlags() & 0x400)
                {
                    if (pref)
                        delete pref;
                }
                else
                    pref->SetParentCell(0);
            }
            else
            {
                pref->SetParentCell(0);
                delete pref;
            }
            plist->RemoveHead();
        }
        else
        {
            plist->RemoveHead();
            pref->SetParentCell(0);
        }
    }
    CellRefLockLeave();
}
```

3. `src/TESShared/TESObjectREFR.cpp:3250-3265` (`~TESObjectREFR` re-entrant `RemoveReference` on `pParentCell` and persistent `pSaveCell`):
```cpp
    SetDelete(true);
    ClearData();
    if (pParentCell)
        this->pParentCell->RemoveReference(this);
    if (GetRefPersists() && pDataHandler && !pDataHandler->GetClearingData())
    {
        TESObjectCELL* pSaveCell = GetSaveParentCell();
        if (pSaveCell)
            pSaveCell->RemoveReference(this);
    }
```

4. `src/TESShared/TESObjectCELL.cpp:2877-2898` (`TESObjectCELL::RemoveReference`) & `src/Oblivion/AI/ModifierList.cpp:854-877` (`BSSimpleList::Remove`):
```cpp
void TESObjectCELL::RemoveReference(TESObjectREFR* apRef)
{
    if (!apRef)
        return;
    CellRefLockEnter();
    listReferences.Remove(apRef);
    CellRefLockLeave();
    if (GetFormFlags() & 0x400)
    {
        apRef->GetExtra()->SetPersistentCell(0);
        TESWorldSpace* pworld = GetWorldSpace();
        if (pworld)
            pworld->RemoveFromPersistentRefData(apRef);
    }
    else
    {
        apRef->SetParentCell(0);
        if (!apRef->GetTemporary() && !apRef->GetRefPersists() && !pDataHandler->GetClearingData())
            SetAltered(true);
    }
}
```
```cpp
template <class T>
void BSSimpleList<T>::Remove(T item)
{
    if (!item)
        return;
    if (!m_pkNext && !m_item)
        return;
    BSSimpleList<T>* node = this;
    BSSimpleList<T>* prev = this;
    for (; node; node = node->m_pkNext)
    {
        if (node->m_item == item)
        {
            if (node == this)
                RemoveHead();
            else
            {
                prev->m_pkNext = node->m_pkNext;
                delete node;
            }
            return;
        }
        prev = node;
    }
}
```

5. `src/TESShared/TESWorldSpace.cpp:552-579` & `src/TESShared/TESDataHandler.cpp:1903-1928` (teardown order: exterior cells -> `pPersistentCell` -> `pPlayer`):
```cpp
TESWorldSpace::~TESWorldSpace()
{
    if (pLastFoundWorld == this)
        pLastFoundWorld = 0;
    ClearPersistentRefData();
    TESForm::ClearData();
    FreeSubSpaceList();
    ClearCellMap();
#ifdef VIBLIVION
    {
        ScopedCellMapLock kCellMapLock;
        if (pCellMap)
            delete this->pCellMap;
        pCellMap = 0;
    }
#else
    if (pCellMap)
        delete this->pCellMap;
    pCellMap = 0;
#endif
    if (pPersistentCell)
        delete this->pPersistentCell;
    pPersistentCell = 0;
```
```cpp
    while (item = (TESForm*)listWorldSpaces.m_item)
    {
        listWorldSpaces.RemoveHead();
        if (item)
            delete item;
    }
    ...
    if (pPlayer)
```

### Block 4: Complete Sink / Caller / Lock Audit Matrix
| Hop Role | Symbol & `file:lines` | Clears / Guards State? | Exact Observation |
|---|---|---|---|
| Caller (dtor) | `TESObjectCELL::~TESObjectCELL` (`TESObjectCELL.cpp:2959`) | `NO` | Sole caller of `ClearRefList()`. |
| Teardown Sink 1 | `TESObjectCELL::ClearRefList` (`TESObjectCELL.cpp:4862-4877`) | `NO` | Calls `delete pref` BEFORE `plist->RemoveHead()`; on `0x400` with `GetClearingData()` omits `SetParentCell(0)`. |
| Teardown Sink 2 | `TESObjectCELL::ClearRefList` (`TESObjectCELL.cpp:4879-4883`) | `NO` | On `pref == pPlayer`, calls `pref->SetParentCell(0)` but never clears `ExtraPersistentCell` when `GetFormFlags() & 0x400`. |
| Re-entrant dtor | `TESObjectREFR::~TESObjectREFR` (`TESObjectREFR.cpp:3253-3260`) | `NO` | Removes `this` from `pParentCell`, and when `!GetClearingData()` removes `this` from `GetSaveParentCell()` (the same `0x400` cell!), causing double `RemoveHead()`. |
| Lock | `TESObjectCELL::CellRefObjectThreadLock` (`ObjectThreadLock.cpp:125-130`) | `RE-ENTRANT` | Same-thread recursive lock allows `~TESObjectREFR` -> `RemoveReference` to mutate `listReferences` mid-loop. |
| World Teardown | `TESWorldSpace::~TESWorldSpace` (`TESWorldSpace.cpp:560-575`) | `PARTIAL` | Deletes exterior cells (`ClearCellMap`, which zeroes `pParentCell`) before `delete pPersistentCell`; `pPlayer` is deleted later in `TESDataHandler::ClearData` (`TESDataHandler.cpp:1927`). |

### Block 5: Step-by-Step Chronological Trigger Witness (`T0..Tk`)
- **T0 (Quit teardown with `pPlayer` in `pPersistentCell`):** During gameplay in Tamriel, `pPlayer` is present in `pPersistentCell->listReferences` (with `ExtraPersistentCell == pPersistentCell`).
- **T1:** User exits (`qqq`). `TES::~TES()` (`TES.cpp:4934`) sets `SetClearingData(true)` and calls `pDataHandler->ClearData()` (`TES.cpp:4984`).
- **T2:** `TESDataHandler::ClearData` (`TESDataHandler.cpp:1912-1916`) deletes `TESWorldSpace` -> `TESWorldSpace::~TESWorldSpace()` deletes `pPersistentCell` -> `TESObjectCELL::ClearRefList()` (`TESObjectCELL.cpp:4879-4883`).
- **T3:** For `pref == pPlayer`, `ClearRefList()` pops `pPlayer` and calls `pPlayer->SetParentCell(0)` but leaves `pPlayer->GetExtra()->GetPersistentCell()` pointing to the freed `pPersistentCell`. `pPersistentCell` is freed.
- **T4 (Non-clearing persistent-cell delete, or `fork#15` unlinking during clearing):** If `ClearRefList()` runs on a `0x400` persistent cell when `!GetClearingData()` (e.g., `ClearData` with flag reset or cell deletion outside `~TES`), `bpersistentremoved` is `true`; `delete pref` (`:4875`) invokes `~TESObjectREFR` -> `pSaveCell->RemoveReference(pref)` -> `listReferences.RemoveHead()`, shifting `pref2` to head. Returning to `:4877`, `plist->RemoveHead()` drops `pref2` without deleting it, leaking `pref2` with a dangling `ExtraPersistentCell` pointing to the freed `TESObjectCELL`.

### Block 6: Sibling & Ripple-Surface Inventory
- **Horizontal Siblings:** `TESObjectCELL::UnLoadAllTempData` (`TESObjectCELL.cpp:1666-1681`) properly unlinks (`plastlist->Remove(pref)` or `plist->RemoveHead()`) and calls `pref->SetParentCell(0)` **before** `delete pref` — proving the safe pattern used elsewhere in the same class.
- **Sink Call-Site Siblings:** `TESObjectCELL::ClearRefList` is called only from `~TESObjectCELL` (`TESObjectCELL.cpp:2959`), which is invoked from `TESDataHandler::ClearData` (`TESDataHandler.cpp:1909`), `TESWorldSpace::ClearCellMap` (`TESWorldSpace.cpp:1208`), and `TESWorldSpace::~TESWorldSpace` (`TESWorldSpace.cpp:575`).

### Block 7: Best Counter-Arguments & Open Uncertainties for Stage-3 Review
1. During normal `qqq` shutdown on `main` (`81c0ecd`), `TES::~TES()` sets `pDataHandler->SetClearingData(true)` (`TES.cpp:4934`), so `~TESObjectREFR()` skips `pSaveCell->RemoveReference(this)` at `TESObjectREFR.cpp:3255` (the double-pop path only fires when `!GetClearingData()`, or if `pref->pParentCell == this`, or after a change like `fork#15` makes `~TESObjectREFR` unlink during clearing).
2. On the `pPlayer` dangling `ExtraPersistentCell` path, `TESDataHandler::ClearData` sets `GetClearingData() == true` before deleting `pPlayer`, so `~TESObjectREFR` skips `GetSaveParentCell()->RemoveReference(pPlayer)` at line 3255; Stage-3 should verify whether any `~PlayerCharacter()` / `~Actor()` / `~Character()` code dereferences `GetPersistentCell()` before `pPlayer` finishes destruction.
3. Because `gnarlyman/viblivion#15` directly patches `ClearRefList` (and tracks `G-125`), Stage-3 should classify this as `COVERED_BY_OPEN_PR(gnarlyman/viblivion#15)` if confirmed, or `OPEN` if the `!GetClearingData()` double-pop / `pPlayer` dangling pointer stands independently.

---
