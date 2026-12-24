## EVIDENCE_PACKET: PKT-w81c4hpb-04

### Block 1: Header & Deduplication Metadata
- **Packet ID:** `PKT-w81c4hpb-04`
- **Merged Stage-1 Leads:** `["w8_1c4_hpb-L05"]`
- **Playbook Rule & Axes:** `PB-001`, `PB-012` (`RAW_PTR_LIFETIME`)
- **Primary Location & Symbol:** `src/Oblivion/AI/HighProcess.cpp:6564-6597` (`HighProcess::ProcessEscort`) & `src/Oblivion/AI/HighProcess.cpp:7688-7721` (`HighProcess::ProcessEscortOneHour`)
- **Impact Class:** `UAF_CRASH`
- **`pr_relation`:** `NONE` *(Distinct from `S-121` / `RIP-268` / `RIP-398`, which tracks passing `plist == nullptr` into `Actor::DropObject` at `Actor.cpp:4339`. This packet covers the unchecked `ItemChange* next` null deref AND stale/freed `ExtraDataList* plist` reuse across iterations when `next->pExtraObjectList == nullptr`.)*

### Block 2: Defect Claim & Violated Engine Invariant
In both `HighProcess::ProcessEscort` (`6564-6597`) and `HighProcess::ProcessEscortOneHour` (`7688-7721`), the `while (ObjectList.m_pkNext || ObjectList.m_item)` delivery loop has two distinct pointer-safety bugs:
1. **Unchecked `ItemChange* next` null dereference:** Line `6569`/`7693` calls `ItemChange* next = apActor->GetInventoryItem(...)`, which returns `nullptr` (`TESObjectREFR.cpp:2322-2329`) if the queued item was removed/pickpocketed/consumed before arrival, then unconditionally dereferences `next->GetContainerObject()` (`6574`), `next->pContainerObj` (`7698, 6594, 7718`), and `next->pExtraObjectList` (`6577, 7701`) (contrast line `6497`/`7649` which guards `if (pitem)`).
2. **Stale/freed `ExtraDataList* plist` reuse in `DropObject` branch:** `ExtraDataList* plist` is declared outside the loop (`6499`/`7651`). After Item 0's `plist` is consumed/deleted or transferred to a dropped world ref by `Actor::DropObject` -> `InventoryChanges::RemoveItem` (`InventoryChanges.cpp:6216-6221` deletes empty `apExtra` or detaches `pExtraList` into dropped ref), if Item 1 (`next`) has `next->pExtraObjectList == nullptr`, lines `6577-6578`/`7701-7702` skip updating `plist` (no `else plist = 0;`) and pass Item 0's **freed/transferred `ExtraDataList*`** to `Actor::DropObject(next->pContainerObj, plist, ...)` (`6594`/`7718`), causing UAF (`Actor.cpp:4316, 4332-4342`) under `--guard-heap 1`. *(Note: `Actor::PutItemInReference` at `Actor.cpp:3919-3945` ignores `apExtra`, so stale `plist` only faults in the `else` `DropObject` branch.)*

### Block 3: Verbatim Primary & Multi-Hop Code Slices
```cpp
// src/Oblivion/AI/HighProcess.cpp:6497-6505, 6557-6597 (identical twin at 7649-7657, 7681-7721)
            if (pitem)
            {
                ExtraDataList* plist = 0;
                if (pitem->pExtraObjectList)
                    plist = pitem->pExtraObjectList->m_item;
                UInt32 id = 0;
                if (plist && plist->GetReferencePointer())
                    id = plist->GetReferencePointer()->GetFormID();
                // ...
                    apActor->DropObject(pitem->pContainerObj, plist, inumber, ppoint, 0);
                }
                this->bactivateAnim = 0;
                delete pitem;
                if (ppacktarg->GetTargObjectType() == POTYPE_WEAP
                    || ((SInt32)ppacktarg->GetTargObjectType() >= POTYPE_COMBATWEAR && (SInt32)ppacktarg->GetTargObjectType() <= POTYPE_WEAP_RANGED))
                {
                    while (ObjectList.m_pkNext || ObjectList.m_item)
                    {
                        pAquireObject = (ObjectstoAquire*)ObjectList.m_item;
                        ObjectList.Remove((ObjectstoAquire*)pAquireObject);
                        SetTarget(((HighProcessGiveEntry*)pAquireObject)->target);
                        ItemChange* next = apActor->GetInventoryItem((TESBoundObject*)(((HighProcessGiveEntry*)pAquireObject)->item), 0);
                        if (pAquireObject)
                            operator delete((void*)pAquireObject);
                        pAquireObject = 0;
                        if (pref && pref->HasContainer())
                            apActor->PutItemInReference(next->GetContainerObject(), plist, pref, pPack->pPackTarg->GetTargValue(), id);
                        else
                        {
                            if (next->pExtraObjectList)
                                plist = next->pExtraObjectList->m_item;
                            NiPoint3* ppoint = 0;
                            if (ppackloc)
                            {
                                TESObjectREFR* pcont = ppackloc->GetLocReference();
                                if (!pcont)
                                    pcont = (TESObjectREFR*)pGenericLocation;
                                if (pcont && (pcont->GetObjectReference() == pXMarker || pcont->GetObjectReference() == pXMarkerHeading))
                                {
                                    NiPoint3 point = pcont->GetLocationOnReference();
                                    ppoint = new NiPoint3(point);
                                }
                            }
                            SInt32 inumber = 1;
                            if (!ppacktarg->GetTargReference())
                                inumber = pPack->pPackTarg->GetTargValue();
                            apActor->DropObject(next->pContainerObj, plist, inumber, ppoint, 0);
                        }
                        delete next;
                    }
```
```cpp
// src/TESShared/TESObjectREFR.cpp:2322-2329
ItemChange* TESObjectREFR::GetInventoryItem(TESBoundObject* apObject, UInt32 aId)
{
    InventoryChanges* pinventory = m_Extra.GetContainerChanges();
    ItemChange* pResult = 0;
    if (pinventory)
        pResult = pinventory->GetInventoryItem(apObject, aId);
    return pResult;
}
```
```cpp
// src/Oblivion/AI/Actor.cpp:4312-4342
TESObjectREFR* Actor::DropObject(TESObject* apobject, ExtraDataList* apExtra, SInt32 ainumber, NiPoint3* apPoint, NiPoint3* apRotate)
{
    ExtraDataList* pextra = (ExtraDataList*)apExtra;
    ExtraDataList* list = pextra;
    bool bworn = list ? list->GetWorn(false) : false;
    // ...
    if (!list || !list->GetOwner() || (list->GetOwner() && IsDead(false)))
    {
        if (list && IsDead(false))
            list->RemoveOwnership();
        if (GetParentCell() && GetParentCell()->GetOwner())
        {
            if (TESValueForm::GetFormValue(apobject) <= fValueofItemForNoOwnership.uValue.f || IsDead(false))
                list->SetOwnership(pPlayer->GetObjectReference());
        }
    }
    TESObjectREFR* pdroppedref = RemoveItem((TESBoundObject*)apobject, apExtra, ainumber, 0, 1, 0, apPoint, apRotate, 1, 0);
```
```cpp
// src/TESShared/InventoryChanges.cpp:6216-6222 (InventoryChanges::RemoveItem)
    if (apExtra && !apExtra->ItemsInList())
    {
        if (pitem && pitem->pExtraObjectList)
            pitem->pExtraObjectList->Remove(apExtra);
        delete apExtra;
        apExtra = 0;
    }
```

### Block 4: Complete Sink / Caller / Lock Audit Matrix
| Hop Role | Symbol & `file:lines` | Clears / Guards State? | Exact Observation |
|---|---|---|---|
| Lookup | `TESObjectREFR::GetInventoryItem` (`TESObjectREFR.cpp:2322-2329`) | Returns `0` | Returns `nullptr` if actor no longer possesses the queued item or has no `InventoryChanges`. |
| Deref Sink 1 | `HighProcess::ProcessEscort` (`HighProcess.cpp:6569-6595`) | `NO` | Unchecked `next->GetContainerObject()`/`next->pExtraObjectList`/`next->pContainerObj`; does not reset `plist = 0` when `next->pExtraObjectList == nullptr`. |
| Deref Sink 2 | `HighProcess::ProcessEscortOneHour` (`HighProcess.cpp:7693-7719`) | `NO` | Identical unchecked `next` and stale `plist` reuse. |
| Free/Transfer Sink | `Actor::DropObject` -> `InventoryChanges::RemoveItem` (`Actor.cpp:4316-4342`, `InventoryChanges.cpp:6216-6222`) | Frees/transfers `apExtra` | Deletes empty `apExtra` or transfers `ExtraDataList*` to dropped world ref; next iteration reads freed `plist` at `Actor.cpp:4316` (`list->GetWorn(false)`). |

### Block 5: Step-by-Step Chronological Trigger Witness (`T0..Tk`)
- **T0:** An NPC runs a multi-item Escort/Deliver package (`POTYPE_WEAP` or `POTYPE_COMBATWEAR..POTYPE_WEAP_RANGED`) with >= 2 queued items in `ObjectList` (`HighProcessGiveEntry`).
- **T1 (Null-deref path):** Before arriving at the delivery target, item #2 is removed from the NPC's inventory (pickpocketed, disarmed, or `RemoveItem` script). Upon arrival, `ProcessEscort:6569` returns `next == nullptr` and line `6574`/`6577`/`6594` immediately crashes (`0xC0000005`).
- **T2 (UAF path):** If delivering to a non-container marker (`!pref || !pref->HasContainer()`), item #1 (`pitem`) has an `ExtraDataList* plist` (e.g., worn or damaged weapon) that `Actor::DropObject` (`6557`) deletes/transfers into the dropped ref (`RemoveItem:6220` or world-ref transfer), while item #2 (`next`) is an unmodified base item (`next->pExtraObjectList == nullptr`). Line `6577` leaves `plist` pointing to item #1's freed `ExtraDataList*`, and `Actor::DropObject` (`6594` -> `Actor.cpp:4316`) dereferences freed `plist` -> `0xC0000005` under `--guard-heap 1`.

### Block 6: Sibling & Ripple-Surface Inventory
- **Horizontal Siblings:** `HighProcess::ProcessEscortOneHour` (`HighProcess.cpp:7688-7721`) is a byte-for-byte duplicate of `ProcessEscort` (`6564-6597`).
- **Overlap Note:** `S-121` (`RIP-268`/`RIP-398`) tracks the separate null-`plist` dereference inside `Actor::DropObject` (`Actor.cpp:4339`); fixing `S-121` alone does NOT fix either unchecked `next` or stale `plist` reuse here.

### Block 7: Best Counter-Arguments & Open Uncertainties for Stage-3 Review
- For the stale-`plist` UAF path, `InventoryChanges::RemoveItem` (`6216-6221`) only deletes `apExtra` immediately when `!apExtra->ItemsInList()` (an empty extra list) or later when `RemoveItem` transfers/destroys the extra data list during full-stack drop (`abDropWorld == true`). Stage-3 should note that even if `plist` was transferred to the dropped `TESObjectREFR` rather than freed, `next` passes Item 0's live `ExtraDataList*` into Item 1's `DropObject`, mutating Item 0's extra data (and `RemoveItem` won't match `pExtraList != apExtra` on Item 1). Meanwhile, the unchecked `ItemChange* next == nullptr` crash (`6569->6574/6577/6594` and `7693->7698/7701/7718`) is unconditional and immediate.

---
