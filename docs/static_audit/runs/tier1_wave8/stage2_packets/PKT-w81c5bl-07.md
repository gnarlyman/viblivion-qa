## EVIDENCE_PACKET: PKT-w81c5bl-07

### Block 1: Header & Deduplication Metadata
- **Packet ID:** `PKT-w81c5bl-07`
- **Merged Stage-1 Leads:** `["w8_1c5_bl-L13"]`
- **Playbook Rule & Axes:** `PB-001` (`RAW_PTR_LIFETIME`)
- **Primary Location & Symbol:** `src/Oblivion/AI/LowProcess.cpp:2080-2146` (`LowProcess::EvaluateReferenceforAquire`) -> `src/Oblivion/AI/MiddleHighProcess.cpp:4044-4102` (`MiddleHighProcess::ProcessBuyObject`)
- **Impact Class:** `UAF_CRASH`
- **pr_relation:** `NONE` *(Checked `open_prs.json` and `dedup_snapshot.md`; `viblivion` already applied `#ifdef VIBLIVION` `Tes4LiveBuyExtra` to `HighProcess.cpp:3334,3402,3412` for this exact UAF, but missed `MiddleHighProcess.cpp:4094`.)*

### Block 2: Defect Claim & Violated Engine Invariant
`LowProcess::EvaluateReferenceforAquire` (`LowProcess.cpp:2084, 2142`) caches raw un-refcounted `ExtraDataList*` pointers—either a ground reference's `apRef->GetExtra()` or an inventory stack's `pitem->GetExtraDataList()->GetItem()`—in `ObjectstoAquire::pExtra`. These entries persist across frames in `ObjectList` / `pAquireObject` / `pSavedAquireObject` while the actor travels to buy the item, and `ClearObjectFromAquireList` never scrubs `pExtra` when a seller's inventory item is sold, eaten, equipped, or merged. While `viblivion` explicitly fixed this exact UAF crash in `HighProcess::ProcessBuyObject` via `#ifdef VIBLIVION` `Tes4LiveBuyExtra` (`HighProcess.cpp:3331-3350`), **`MiddleHighProcess::ProcessBuyObject` (`MiddleHighProcess.cpp:4044-4102`) remains completely unpatched—and worse, executes `pRef->Activate(...)` (`:4080`) or `pact->RemoveItem(...)` (`:4085`) *before* passing the raw `pAquireObject->pExtra` to `Script::SetActionFlag` (`:4094`)**, guaranteeing a same-tick UAF whenever `Activate`/`RemoveItem` frees or moves the item's `ExtraDataList` in addition to the cross-frame merge/consume UAF window.

### Block 3: Verbatim Primary & Multi-Hop Code Slices

1. **Raw `ExtraDataList*` field declaration — `src/Oblivion/AI/LowProcess.h:51-67`:**
```cpp
struct ObjectstoAquire
{
    ObjectstoAquire() throw();

    TESObjectREFR* pRef;    // 00. Name src: OR PDB
    TESBoundObject* pObject;  // 04. Name src: OR PDB
    SInt32 istealvalue;           // 08. Name src: OR PDB
    SInt32 ikillvalue;           // 0C. Name src: OR PDB
    SInt32 iamount;         // 10. Name src: OR PDB
    SInt32 iWantValue;           // 14. Name src: OR PDB
    ExtraDataList* pExtra;  // 18. Name src: OR PDB
    AQUIRE_TYPE eType;           // 1C. Name src: OR PDB
};
```

2. **Creation / raw `pExtra` capture — `src/Oblivion/AI/LowProcess.cpp:2077-2087, 2121-2146`:**
```cpp
    if (badd)
    {
        ObjectstoAquire* pObject = new ObjectstoAquire;
        pObject->pObject = apRef->GetObjectReference();
        pObject->pRef = apRef;
        pObject->iamount = apRef->GetExtra()->GetCount();
        pObject->eType = AQUIRE_TYPE_NOOWNED_GROUND;
        pObject->pExtra = apRef->GetExtra();
        pProcess->TempObjectList.Append(pObject);
    }
```
```cpp
    SInt32 iamount = apRef->GetInventoryCount(false);
    for (SInt32 i = 0; i < iamount; i++)
    {
        ItemChange* pitem = apRef->GetInventoryItem(i, false);
        if (!pitem)
            continue;
        if (!pitem->GetWorn(false) && ((pProcess->eFormType && TESPackage::FormMatchesPackageObjectType(pitem->GetContainerObject(), (PACKAGE_OBJECT_TYPE)pProcess->eFormType)) || (pProcess->pObjecttoAquire && (TESForm*)pProcess->pObjecttoAquire == pitem->GetContainerObject()) || (!pProcess->eFormType && !pProcess->pObjecttoAquire))
            && apRef->GetSpace() == actor->GetSpace())
        {
            ObjectstoAquire* pObject = new ObjectstoAquire;
            pObject->pObject = pitem->GetContainerObject();
            pObject->pRef = apRef;
            pObject->eType = AQUIRE_TYPE_NOOWNED_CONTAINER;
            if (TESContainer* refContainer = apRef->HasContainer())
            {
                InventoryChanges* pchange = InventoryChanges::GetInventoryChanges(apRef, refContainer);
                if (pchange)
                    pObject->iamount = pchange->GetObjectCount(pObject->pObject);
            }
            else
                pObject->iamount = 1;
            pProcess->TempObjectList.Append(pObject);
            if (pitem->GetExtraDataList())
                pObject->pExtra = pitem->GetExtraDataList()->GetItem();
        }
        delete pitem;
    }
```

3. **Unpatched UAF consumer (executes `Activate`/`RemoveItem` BEFORE `SetActionFlag(..., pExtra)`) — `src/Oblivion/AI/MiddleHighProcess.cpp:4070-4102`:**
```cpp
        if (!DidPathingFail())
        {
            Actor* pact = 0;
            if (!((ObjectstoAquire*)pAquireObject)->pRef->IsActor())
            {
                TESNPC* npc = dynamic_cast<TESNPC*>(((ObjectstoAquire*)pAquireObject)->pRef->GetOwner());
                if (npc)
                    pact = g_processManager.GetActorRefInHigh((TESNPC*)npc);
                ((ObjectstoAquire*)pAquireObject)->pRef->Activate(apActor, 0, ((ObjectstoAquire*)pAquireObject)->pObject, 1);
            }
            else
            {
                pact = (Actor*)pTarget;
                pact->RemoveItem(((ObjectstoAquire*)pAquireObject)->pObject, 0, 1, 0, 0, apActor, 0, 0, 1, 0);
            }
            if (pact)
            {
                SInt32 ivalue = TESValueForm::GetFormValue((TESForm*)((ObjectstoAquire*)pAquireObject)->pObject);
                apActor->PayGoldToActor(apActor, ivalue * ((ObjectstoAquire*)pAquireObject)->iamount);
            }
            Script::SetActionFlag(pact, ((ObjectstoAquire*)pAquireObject)->pExtra, 0x4000);
        }
        if (pAquireObject)
            ::operator delete((void*)pAquireObject);
        pTarget = 0;
        pAquireObject = 0;
        this->bCompleteMovement = 0;
        return;
```

4. **Viblivion's own proof-of-bug patch in `HighProcess.cpp:3331-3350, 3401-3417` (missing `MiddleHighProcess.cpp:4094`):**
```cpp
#ifdef VIBLIVION
// The buy entry's extra list, if it still belongs to the seller: the stack it came from can be sold, eaten or merged
// while the buyer walks over, and a freed list crashed the script action flag.
static ExtraDataList* Tes4LiveBuyExtra(ObjectstoAquire* apEntry)
{
    ExtraDataList* pExtra = apEntry->pExtra;
    TESObjectREFR* pRef = apEntry->pRef;
    if (!pExtra || !pRef)
        return 0;
    if (pExtra == pRef->GetExtra())
        return pExtra;
    InventoryChanges* pInventory = pRef->GetExtra()->GetContainerChanges();
    ItemChange* pItem = pInventory ? pInventory->GetObjectInList(apEntry->pObject, true, 0) : 0;
    for (BSSimpleList<ExtraDataList*>* p = pItem ? pItem->pExtraObjectList : 0; p; p = p->m_pkNext)
        if (p->m_item == pExtra)
            return pExtra;
    fprintf(stderr, "AI: buy target's extra list is gone (%08x), action flag skipped\n", pRef->GetFormID());
    return 0;
}
#endif
...
#ifdef VIBLIVION
                Script::SetActionFlag(pact, Tes4LiveBuyExtra((ObjectstoAquire*)pAquireObject), 0x4000);
#else
                Script::SetActionFlag(pact, ((ObjectstoAquire*)pAquireObject)->pExtra, 0x4000);
#endif
                pact->RemoveItem(((ObjectstoAquire*)pAquireObject)->pObject, 0, 1, 0, 0, apActor, 0, 0, 1, 0);
```

### Block 4: Complete Sink / Caller / Lock Audit Matrix
| Hop Role | Symbol & `file:lines` | Clears / Guards State? | Exact Observation |
|---|---|---|---|
| Writer | `LowProcess::EvaluateReferenceforAquire` (`LowProcess.cpp:2084, 2142`) | `NO` | Stores raw `apRef->GetExtra()` or `ItemChange::pExtraObjectList->m_item` into `ObjectstoAquire::pExtra`. |
| Teardown scrub | `LowProcess::ClearObjectFromAquireList` (`LowProcess.cpp:898-975`) | `NO` | Only matches `pobj->pRef`, never tracks or clears `pobj->pExtra` when inventory stacks are removed/consumed/merged. |
| Fixed consumer | `HighProcess::ProcessBuyObject` (`HighProcess.cpp:3334, 3402, 3412`) | `YES` (`#ifdef VIBLIVION`) | Re-validates `pExtra` via `Tes4LiveBuyExtra` *before* calling `Activate` / `RemoveItem`. |
| Unfixed crash consumer | `MiddleHighProcess::ProcessBuyObject` (`MiddleHighProcess.cpp:4074-4095`) | `NO` | Calls `Activate` (`:4080`) / `RemoveItem` (`:4085`) *before* passing raw `pAquireObject->pExtra` directly into `Script::SetActionFlag` (`:4094`) with no `Tes4LiveBuyExtra` validation. |
| Other consumer | `HighProcess::CreateWeaponAquireList` (`HighProcess.cpp:1484-1488`) | `YES` (same-tick) | Uses `pitem->pExtra` synchronously right after `EvaluateOrderAquireList` (same frame). |

### Block 5: Step-by-Step Chronological Trigger Witness (`T0..Tk`)
- **T0:** An NPC in `MiddleHighProcess` runs an Acquire/Eat/Find package (`MiddleHighProcess::SetTargetForPackage` -> `LowProcess::EvaluateReferenceforAquire`, `LowProcess.cpp:2084` or `2142`) targeting an owned item (ground item `R` or inventory item with `ExtraDataList* E` on seller `S`), storing `pAquireObject->pExtra = E` (`eType == AQUIRE_TYPE_BUY_NPC`).
- **T1 (Cross-frame UAF):** While the buyer walks to `S`, `E` is freed because the item is sold, eaten, consumed, or merged in `S`'s `InventoryChanges` (exact scenario documented in `HighProcess.cpp:3332-3333`).
- **T1' (Same-tick UAF even without external interference):** Buyer arrives at `S` in `MiddleHighProcess::ProcessBuyObject` (`MiddleHighProcess.cpp:4070`). Line `:4080` (`pRef->Activate(apActor, 0, ...)`, picking up/deleting a ground item ref) or line `:4085` (`pact->RemoveItem(..., apActor, ...)`, deleting/transferring the seller's `ExtraDataList*` stack when count drops to 0 or merges into buyer's stack) frees `E` (`pAquireObject->pExtra`).
- **T2:** Line `:4094` unconditionally calls `Script::SetActionFlag(pact, ((ObjectstoAquire*)pAquireObject)->pExtra, 0x4000)` on the freed `ExtraDataList*` -> immediate `0xC0000005` UAF under `--guard-heap 1`.

### Block 6: Sibling & Ripple-Surface Inventory
- **Horizontal Siblings:**
  - `src/Oblivion/AI/HighProcess.cpp:3334, 3402, 3412` (`HighProcess::ProcessBuyObject`) — ALREADY PATCHED under `#ifdef VIBLIVION` (`Tes4LiveBuyExtra`), confirming the exact UAF occurred in real gameplay!
  - `src/Oblivion/AI/HighProcess.cpp:1486` (`HighProcess::CreateWeaponAquireList`) — synchronous same-frame use (check caller lifetime of returned `ItemChange*` in `HighProcess` slice).
- **Sink Call-Site Siblings:** `MiddleHighProcess.cpp:4091` also contains a bonus vanilla logic bug (`apActor->PayGoldToActor(apActor, ...)` paying itself instead of `pact`).

### Block 7: Best Counter-Arguments & Open Uncertainties for Stage-3 Review
- For Path T1' (ground ref `Activate` at `:4080`), `TESObjectREFR::Activate` on a pickup item calls `SetDelete(true)` (deferred delete, not immediate `delete`), whereas `pact->RemoveItem` (`:4085`) can synchronously free a merged/emptied `ExtraDataList*` node in `InventoryChanges`. Regardless, Path T1 (cross-frame item sale/consumption/merge while the buyer walks over) is **already empirically proven** by the repo's own `#ifdef VIBLIVION` `Tes4LiveBuyExtra` fix in `HighProcess.cpp:3331-3350`—and `MiddleHighProcess.cpp:4094` is the exact unpatched twin of that fix.
