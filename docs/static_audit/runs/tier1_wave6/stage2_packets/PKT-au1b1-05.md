## EVIDENCE_PACKET: PKT-au1b1-05

### Block 1: Header & Deduplication Metadata
- **Packet ID:** `PKT-au1b1-05`
- **Merged Stage-1 Leads:** `["AU-1B-1-L06"]`
- **Playbook Rule & Axes:** `PB-009` (`ITERATOR_INVALIDATION`, `RAW_PTR_LIFETIME`)
- **Primary Location & Symbol:** `src/TESShared/InventoryChanges.cpp:2344-2399` (`InventoryChanges::RunScripts`)
- **Impact Class:** `UAF_CRASH` (freed `ItemChange*` / `BSSimpleList` node UAF on equal-count mutation + re-entrant static `pTempRef` `ScriptLocals*` UAF)
- **`pr_relation`:** `NONE` *(Neither PR `#144` nor PR `#155` touches `RunScripts`; distinct from `S-2`, though re-entrancy triggers `S-2`'s `CopyList` aliasing on `pTempRef`. No duplicate in `G-154..G-175` or `S-1..S-56`.)*

### Block 2: Defect Claim & Violated Engine Invariant
`InventoryChanges::RunScripts()` walks `pListofChanges` (`pInvList`) and each item's `pExtraObjectList` (`pkFirst`) while invoking arbitrary synchronous item scripts via `script->Run(pTempRef, pextra->GetScriptLocals(), pOwner, 0)`. To detect container mutations during `script->Run`, it compares only the list lengths (`itempnumber == inumber` and `oldExtraCount == newExtraCount`). Any script that removes `pitem` (e.g., `RemoveMe` / `RemoveItem`) and adds another item (`AddItem`) within the same `script->Run` preserves `pListofChanges->ItemsInList()` (`itempnumber == inumber`), causing line `2381` (`pitem->pExtraObjectList->ItemsInList()`) to immediately dereference the freed `ItemChange* pitem` (and lines `2365`/`2358` to read `m_pkNext` from freed `BSSimpleList` nodes). Additionally, `pTempRef` is a single static `TESObjectREFR*` (`InventoryChanges.h:544`) whose `SetExtra(pextra)` aliases `pextra`'s live `ScriptLocals*` (`ExtraDataList::CopyList` -> `AddExtraCopy`); any synchronous re-entry into `RunScripts` calls `pTempRef->SetExtra(pextra2)` -> `RemoveAllCopyableExtra(true)` *before* the outer frame reaches `SetScriptLocals(0)` (`2382`), freeing the outer item's live `ScriptLocals*`.

### Block 3: Verbatim Primary & Multi-Hop Code Slices

```cpp
// src/TESShared/InventoryChanges.h:541-545
    BSSimpleList<ItemChange*>* pListofChanges; // 00. Name src: OR PDB
private:
    TESObjectREFR* pRef;           // 04. Name src: OR PDB
    // Dummy reference the inventory item scripts run on.
    // GLOBAL PC1.2.1 0x00B34428 XB1.2.1 0x82AF12B4 PC1.2 0x00B34428 PC1.1 0x00AEF2B8 PC1.0 0x00AD8588 XB1.0 ?. Name src: OR PDB
    static TESObjectREFR* pTempRef;
```

```cpp
// src/TESShared/InventoryChanges.cpp:2344-2399
bool InventoryChanges::RunScripts(TESObjectREFR* pOwner)
{
    if (!pOwner)
        return false;
    TESObjectCELL* pCell = pOwner->GetParentCell();
    BSSimpleList<ItemChange*>* pInvList = pListofChanges;
    int itempnumber = this->pListofChanges->ItemsInList();
    int inumber = pListofChanges->ItemsInList();
    if (!pCell)
        return false;
    bool bInvalidateCellList = false;
    pTempRef->SetParentCell(pCell);
    pTempRef->SetLocationOnReference(pOwner->GetData()->Location);
    for (; pInvList; pInvList = pInvList->m_pkNext)
    {
        ItemChange* pitem = pInvList->m_item;
        if (!pitem)
            break;
        BSSimpleList<ExtraDataList*>* pkFirst = pitem->pExtraObjectList;
        UInt32 oldExtraCount = pitem->pExtraObjectList->ItemsInList();
        UInt32 newExtraCount = 0;
        for (; pkFirst; pkFirst = pkFirst->m_pkNext)
        {
            ExtraDataList* pextra = pkFirst->m_item;
            if (!pextra)
                break;
            Script* script = pextra->GetScript();
            if (!script || !script->GetInitialized())
                continue;
            if (script->GetFormType() == SCPT_ID)
            {
                pTempRef->SetExtra(pextra);
                pTempRef->SetObjectReference(pitem->GetContainerObject());
                if (script->Run(pTempRef, pextra->GetScriptLocals(), pOwner, 0))
                    bInvalidateCellList = true;
                inumber = pListofChanges->ItemsInList();
                if (itempnumber == inumber)
                    newExtraCount = pitem->pExtraObjectList->ItemsInList();
                pTempRef->GetExtra()->SetScriptLocals(0);
                pTempRef->GetExtra()->RemoveAllCopyableExtra(1);
            }
            if (newExtraCount != oldExtraCount)
                break;
            if (itempnumber != inumber)
                break;
        }
        if (itempnumber != inumber)
        {
            pInvList = pListofChanges;
            itempnumber = pInvList->ItemsInList();
            inumber = itempnumber;
        }
    }
    pTempRef->SetParentCell(0);
    pTempRef->SetObjectReference(0);
    return bInvalidateCellList;
}
```

```cpp
// src/TESShared/InventoryChanges.cpp:6810-6823 (RemoveItem frees ItemChange* pitem)
    pitem = GetObjectInList(apObject, true, 0);
    if (pitem)
    {
        if (!bdonotdelete && !plevelextra
            && ((!pitem->iNumber && !iBase)
                || (pitem->pExtraObjectList && pitem->pExtraObjectList->IsEmpty() && !pitem->iNumber)))
        {
            Tile* pstat = (Tile*)Tile::GetMenuByClass(Interface::eContainerMenu);
            ContainerMenu* pmenu = pstat ? (ContainerMenu*)pstat->GetMenu() : 0;
            if (!pmenu || !pmenu->bIsBarter)
                pitem->DeleteAllExtra();
            pListofChanges->Remove(pitem);
            delete pitem;
        }
```

```cpp
// src/TESShared/TESObjectREFR.cpp:938-941 & src/TESShared/ExtraDataList.cpp:1442-1452
void TESObjectREFR::SetExtra(ExtraDataList* pextra)
{
    m_Extra.CopyList(pextra);
}

void ExtraDataList::CopyList(ExtraDataList* apCopy)
{
    RemoveAllCopyableExtra(true);
    BaseExtraList::ExtraCritSection.Enter("ExtraDataList::CopyList");
    if (apCopy)
    {
        for (BSExtraData* pwork = apCopy->pHead; pwork; pwork = pwork->GetNext())
            AddExtraCopy(pwork);
    }
    BaseExtraList::ExtraCritSection.Leave();
}
```

### Block 4: Complete Sink / Caller / Lock Audit Matrix
| Hop Role | Symbol & `file:lines` | Clears / Guards State? | Exact Observation |
|---|---|---|---|
| Sink 1 (Iterator/Item UAF) | `InventoryChanges::RunScripts` (`InventoryChanges.cpp:2358,2365,2376-2381`) | `NO` | Length check `itempnumber == inumber` fails whenever `script->Run` both removes `pitem` and adds another item (`delete pitem` at `6822`), causing immediate UAF read `pitem->pExtraObjectList` at `2381`. |
| Sink 2 (Re-entrant `pTempRef`) | `InventoryChanges::RunScripts` (`InventoryChanges.cpp:2374-2383`) + `ExtraDataList::CopyList` (`ExtraDataList.cpp:1444`) | `NO` | Single static `pTempRef` has no re-entrancy guard; inner `SetExtra` runs `RemoveAllCopyableExtra(true)` before outer `SetScriptLocals(0)`, freeing outer `ExtraScript`'s aliased `ScriptLocals*`. |
| Callers (Main Thread) | `TESObjectREFR::RunScripts` (`TESObjectREFR.cpp:1282`) <- `TESObjectCELL::RunScripts` (`TESObjectCELL.cpp:788`) <- `TES::RunScripts` (`TES.cpp:3571`) <- `Main` (`Main.cpp:2927`); `TESDataHandler::CreateBarterContainer` (`TESDataHandler.cpp:2942`) | `NO` | Runs every frame tick on every loaded container/actor (including player) and synchronously on barter container creation. |

### Block 5: Step-by-Step Chronological Trigger Witness (`T0..Tk`)
- **T0:** Player (or any loaded actor/container) holds a scripted item `ItemA` (`iBase == 0`, `iNumber == 1`) whose `GameMode` script swaps itself for another item (standard Oblivion token/quest/consumable script pattern: `player.AddItem ItemB 1` + `RemoveMe` or `player.RemoveItem ItemA 1`, where `ItemB` is not yet in `pListofChanges`).
- **T1:** On the main frame tick, `Main.cpp:2927` -> `TES::RunScripts` -> `TESObjectCELL::RunScripts` -> `TESObjectREFR::RunScripts` (`TESObjectREFR.cpp:1282`) -> `InventoryChanges::RunScripts(pPlayer)`.
- **T2:** `itempnumber` is recorded as `N` (`2350`). Loop enters `pitem = ItemA` (`2360`) and invokes `script->Run(pTempRef, ...)` (`2376`).
- **T3:** Inside `script->Run`, `AddItem ItemB 1` increases `pListofChanges` length to `N + 1`, and `RemoveItem ItemA 1` hits `InventoryChanges.cpp:6821-6822`, unlinking `ItemA` and executing `delete pitem;` (bringing `pListofChanges` length back to `N`).
- **T4:** `script->Run` returns to `InventoryChanges.cpp:2379`. `inumber = pListofChanges->ItemsInList()` evaluates to `N == itempnumber`.
- **T5:** Line `2380-2381` evaluates `if (itempnumber == inumber)` (TRUE!) and executes `pitem->pExtraObjectList->ItemsInList()`, dereferencing freed `ItemChange* pitem` -> deterministic `0xC0000005` UAF under `--guard-heap 1`.
- **T6 (Re-entrancy variant):** If an item script synchronously invokes a command that runs another `RunScripts` (e.g., `ShowBarterMenu` -> `CreateBarterContainer` -> `pChanges->RunScripts(pmerchant)` at `TESDataHandler.cpp:2942`), the inner `pTempRef->SetExtra(pextra2)` executes `RemoveAllCopyableExtra(true)` (`ExtraDataList.cpp:1444`), deleting the outer item's `ExtraScript` and its aliased `ScriptLocals*` before the outer frame reaches `SetScriptLocals(0)` (`2382`).

### Block 6: Sibling & Ripple-Surface Inventory
- **Horizontal Siblings:** `TESObjectCELL::RunScripts` (`TESObjectCELL.cpp:788`) handles cell reference list invalidation via the `bInvalidateCellList` boolean return, but `InventoryChanges::RunScripts` lacks any generation counter or pointer-survival re-validation for `pInvList`, `pitem`, or `pkFirst`.
- **Sink Call-Site Siblings:** Both `TESObjectREFR.cpp:1282` and `TESDataHandler.cpp:2942` call `InventoryChanges::RunScripts` and share the same static `InventoryChanges::pTempRef`.

### Block 7: Best Counter-Arguments & Open Uncertainties for Stage-3 Review
- **Explicitly Excluded Stage-1 Sub-Claim (`FP-011`):** Stage-1 also flagged line `2363` (`pitem->pExtraObjectList->ItemsInList()`) for lacking a null check on `pitem->pExtraObjectList`. Stage-2 verified `BSSimpleList<T>::ItemsInList()` (`BSSimpleList.inl:129-139`) is a non-virtual inline method whose body is `for (const BSSimpleList<T>* node = this; node; node = node->m_pkNext)`. On MSVC x64 (`Oblivion64.exe`), calling it on `nullptr` tests `node` without dereferencing `this` and returns `0` cleanly (same MSVC behavior as `FP-011` / `S-11`, though latent C++ UB on Clang/GCC). Do **not** cite line `2363` null deref as a Windows x64 crash.
- **Re-entrancy check:** Stage-3 should verify whether `ShowBarterMenu` or other script commands invoke `CreateBarterContainer` synchronously inside `script->Run` vs deferred to menu tick; however, **Sink 1 (`AddItem` + `RemoveMe`/`RemoveItem` keeping `itempnumber == inumber` -> freed `pitem->pExtraObjectList` UAF at line `2381`)** is 100% synchronous, requires zero re-entrancy, and faults deterministically on the first frame tick under `--guard-heap 1`.

---
