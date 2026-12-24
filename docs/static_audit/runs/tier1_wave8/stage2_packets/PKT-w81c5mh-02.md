## EVIDENCE_PACKET: PKT-w81c5mh-02

### Block 1: Header & Deduplication Metadata
- **Packet ID:** `PKT-w81c5mh-02`
- **Merged Stage-1 Leads:** `["w8_1c5_mh-L04"]`
- **Playbook Rule & Axes:** `PB-001`, `PB-012` (`RAW_PTR_LIFETIME`)
- **Primary Location & Symbol:** `src/Oblivion/AI/MiddleHighProcess.cpp:6092-6171` (`MiddleHighProcess::ProcessEscortOneHour`)
- **Impact Class:** `UAF_CRASH` (plus `NULL_DEREF_CRASH`)
- **`pr_relation`:** `NONE` *(Distinct from `S-121`, which is passing `nullptr` to `DropObject`; here `plist` is a **freed** non-null `ExtraDataList*` from the prior item, plus unchecked null `pQueued`.)*

### Block 2: Defect Claim & Violated Engine Invariant
In `MiddleHighProcess::ProcessEscortOneHour` (and identical copies in `HighProcess.cpp:6565-6598` and `7690-7722`), the `while (!ObjectList.IsEmpty())` queued-item delivery loop (1) never resets `ExtraDataList* plist` or `UInt32 id` across iterations after dropping the first item `pitem` (whose `DropObject` -> `InventoryChanges::RemoveItem` frees `pTaken` == `plist` via `delete pTaken`), so any subsequent unmodified queued item (`pQueued->pExtraObjectList == nullptr`) passes the **freed** `plist` into `Actor::DropObject` (guaranteed UAF), and (2) unconditionally dereferences `ItemChange* pQueued = apActor->GetInventoryItem(...)` at lines `6146`, `6151`, and `6168` without a null check.

### Block 3: Verbatim Primary & Multi-Hop Code Slices

`src/Oblivion/AI/MiddleHighProcess.cpp:6092-6172`
```cpp
            if (pitem)
            {
                ExtraDataList* plist = 0;
                if (pitem->pExtraObjectList)
                    plist = pitem->pExtraObjectList->m_item;
                UInt32 id = 0;
                if (plist && plist->GetReferencePointer())
                    id = plist->GetReferencePointer()->GetFormID();
                TESObjectREFR* pcont = pPack->pPackLoc->GetLocReference();
                if (!pcont)
                    pcont = (TESObjectREFR*)pGenericLocation;
                if (pcont && pcont->HasContainer())
                {
                    TESForm* pType = (TESForm*)pitem->GetContainerObject();
                    apActor->PutItemInReference((TESBoundObject*)pType, plist, pcont, pPack->pPackTarg->GetTargValue(), id);
                }
                else
                {
                    if (pitem->pExtraObjectList)
                        plist = pitem->pExtraObjectList->m_item;
                    NiPoint3* ppoint = 0;
                    if (ppackloc)
                    {
                        TESObjectREFR* pref = ppackloc->GetLocReference();
                        if (!pref)
                            pref = (TESObjectREFR*)pGenericLocation;
                        if (pref && (pref->GetObjectReference() == pXMarker || pref->GetObjectReference() == pXMarkerHeading))
                        {
                            NiPoint3 point = pref->GetLocationOnReference();
                            ppoint = new NiPoint3(point.x, point.y, point.z);
                        }
                    }
                    UInt32 uiCount = 1;
                    if (!ppacktarg->GetTargReference())
                        uiCount = pPack->pPackTarg->GetTargValue();
                    apActor->DropObject(pitem->pContainerObj, plist, uiCount, ppoint, 0);
                }
                delete pitem;
                UInt32 uiType = ppacktarg->GetTargObjectType();
                if (uiType == 0xD || (ppacktarg->GetTargObjectType() >= POTYPE_COMBATWEAR && ppacktarg->GetTargObjectType() <= POTYPE_WEAP_RANGED))
                {
                    // Hand over the queued items too, then put the default outfit back on.
                    while (!ObjectList.IsEmpty())
                    {
                        ObjectstoAquire* pFirst = ObjectList.m_item;
                        pAquireObject = (ObjectstoAquire*)pFirst;
                        ObjectList.Remove(pFirst);
                        SetTarget(((ObjectstoAquire*)pAquireObject)->pRef);
                        ItemChange* pQueued = apActor->GetInventoryItem(((ObjectstoAquire*)pAquireObject)->pObject, 0);
                        if (pAquireObject)
                            operator delete((void*)pAquireObject);
                        pAquireObject = 0;
                        if (pcont && pcont->HasContainer())
                        {
                            TESForm* pType = (TESForm*)pQueued->GetContainerObject();
                            apActor->PutItemInReference((TESBoundObject*)pType, plist, pcont, pPack->pPackTarg->GetTargValue(), id);
                        }
                        else
                        {
                            if (pQueued->pExtraObjectList)
                                plist = pQueued->pExtraObjectList->m_item;
                            NiPoint3* ppoint = 0;
                            if (ppackloc)
                            {
                                TESObjectREFR* pref = ppackloc->GetLocReference();
                                if (!pref)
                                    pref = (TESObjectREFR*)pGenericLocation;
                                if (pref && (pref->GetObjectReference() == pXMarker || pref->GetObjectReference() == pXMarkerHeading))
                                {
                                    NiPoint3 point = pref->GetLocationOnReference();
                                    ppoint = new NiPoint3(point);
                                }
                            }
                            UInt32 uiCount = 1;
                            if (!ppacktarg->GetTargReference())
                                uiCount = pPack->pPackTarg->GetTargValue();
                            apActor->DropObject(pQueued->pContainerObj, plist, uiCount, ppoint, 0);
                        }
                        delete pQueued;
                    }
```

`src/TESShared/InventoryChanges.cpp:6401-6403, 6445-6448` (`RemoveItem` called by `Actor::DropObject` frees `pTaken` == `apExtra`)
```cpp
                            pnewitem = 0;
                            delete pTaken;
```
```cpp
                            pnewitem = 0;
                            if (pTaken)
                                delete pTaken;
```

`src/Oblivion/AI/Actor.cpp:4312-4317` (immediate UAF deref of freed `apExtra`)
```cpp
TESObjectREFR* Actor::DropObject(TESObject* apobject, ExtraDataList* apExtra, SInt32 ainumber, NiPoint3* apPoint, NiPoint3* apRotate)
{
    ExtraDataList* pextra = (ExtraDataList*)apExtra;
    ExtraDataList* list = pextra;
    bool bworn = list ? list->GetWorn(false) : false;
```

### Block 4: Complete Sink / Caller / Lock Audit Matrix
| Hop Role | Symbol & `file:lines` | Clears / Guards State? | Exact Observation |
|---|---|---|---|
| Loop Init | `MiddleHighProcess::ProcessEscortOneHour` (`MiddleHighProcess.cpp:6094-6127`) | `NO` | Sets `plist = pitem->pExtraObjectList->m_item`; `DropObject` deletes `plist` via `InventoryChanges::RemoveItem` (`:6402,:6447`). |
| Loop Body | `MiddleHighProcess::ProcessEscortOneHour` (`MiddleHighProcess.cpp:6134-6170`) | `NO` | Never resets `plist = 0; id = 0;`; never checks `if (!pQueued)` before `:6146,:6151,:6168`. |
| Deref Sink | `Actor::DropObject` (`Actor.cpp:4316,4332`) & `InventoryChanges::RemoveItem` (`:6217`) | `NO` | Calls `list->GetWorn(false)`, `list->GetOwner()`, `apExtra->ItemsInList()` on freed `plist`. |
| Sibling 1 | `HighProcess.cpp:6565-6598` | `NO` | Identical unreset `plist`/`id` and unchecked `ItemChange* next`. |
| Sibling 2 | `HighProcess.cpp:7690-7722` | `NO` | Identical unreset `plist`/`id` and unchecked `ItemChange* next`. |

### Block 5: Step-by-Step Chronological Trigger Witness (`T0..Tk`)
- **T0:** An NPC runs an Escort-Object package targeting a weapon/armor category (`uiType == 0xD` or `POTYPE_COMBATWEAR..POTYPE_WEAP_RANGED`) to a non-container marker/location, with `pitem` having an `ExtraDataList` (e.g. worn/damaged/owned weapon) and at least one additional unmodified base item queued in `ObjectList` (`pQueued->pExtraObjectList == nullptr`).
- **T1:** During off-screen 1-hour simulation (`ProcessEscortOneHour`) or on-screen `HighProcess` (`6557`/`7681`), `DropObject(pitem->pContainerObj, plist, ...)` runs `InventoryChanges::RemoveItem`, which transfers `plist` (`pTaken`) to the dropped ref and calls `delete pTaken` (`InventoryChanges.cpp:6402, 6447`).
- **T2:** The `while (!ObjectList.IsEmpty())` loop dequeues the second item (`pQueued`). Because `pQueued->pExtraObjectList == nullptr`, line `:6151` leaves `plist` holding the freed pointer from T1.
- **T3:** Line `:6168` invokes `apActor->DropObject(pQueued->pContainerObj, plist, ...)`. `Actor.cpp:4316` immediately executes `list->GetWorn(false)` on freed memory -> deterministic `0xC0000005` UAF under `--guard-heap 1`.
- **T3 (Null Variant):** If any queued item in `ObjectList` was removed/consumed from `apActor`'s inventory before arrival, `GetInventoryItem` returns `nullptr` at `:6140`, faulting immediately at `:6146` or `:6151`.

### Block 6: Sibling & Ripple-Surface Inventory
- **Horizontal Siblings:** `HighProcess.cpp:6565-6598` and `HighProcess.cpp:7690-7722` (both verified verbatim in `var/audit_tree` with the exact same unreset `plist`/`id` and unchecked `next = GetInventoryItem(...)`).
- **Sink Call-Site Siblings:** In the container branch (`MiddleHighProcess.cpp:6147`, `HighProcess.cpp:6574,7698`), `PutItemInReference` ignores `apExtra` (`Actor.cpp:3919`) but uses stale `id` from `pitem` for `GetInventoryObject(apObject, aId)` (`Actor.cpp:3927`), silently dropping container transfer for queued items.

### Block 7: Best Counter-Arguments & Open Uncertainties for Stage-3 Review
- If `pitem` was a stacked item with count > `uiCount` so `RemoveItem` split/cloned `pTaken` instead of deleting `apExtra`, `plist` might survive T1; however, for any 1-count weapon/armor item (standard for `POTYPE_COMBATWEAR..POTYPE_WEAP_RANGED`), `pTaken == apExtra` is unconditionally deleted at `InventoryChanges.cpp:6402`/`6447`, making T3 a deterministic UAF.

---
