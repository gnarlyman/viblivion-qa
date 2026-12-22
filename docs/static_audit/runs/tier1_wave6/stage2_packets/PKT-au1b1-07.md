## EVIDENCE_PACKET: PKT-au1b1-07

### Block 1: Header & Deduplication Metadata
- **Packet ID:** `PKT-au1b1-07`
- **Merged Stage-1 Leads:** `["AU-1B-1-L08"]`
- **Playbook Rule & Axes:** `PB-001` (`RAW_PTR_LIFETIME`, `TEARDOWN_ORDER`, `SAVELOAD_SYMMETRY`)
- **Primary Location & Symbol:** `src/TESShared/InventoryChanges.cpp:2472-2599, 4701-4773`; `src/TESShared/TESDataHandler.cpp:422-426, 728-731, 2927-2950, 4295-4345` (`InventoryChanges::CreateCopyofList`, `InventoryChanges::ClearAllChangeItems`, `TESDataHandler::pBarterContainer`)
- **Impact Class:** `UAF_CRASH` (double-free / UAF of aliased `ExtraDataList*` and dangling raw `TESObjectREFR*` in `ExtraOriginalReference`, plus `SetCount(0)` quantity corruption)
- **`pr_relation`:** `NONE` *(Neither PR `#144` nor PR `#155` touches barter container copying/clearing; no duplicate in `G-154..G-175` or `S-1..S-56`.)*

### Block 2: Defect Claim & Violated Engine Invariant
`TESDataHandler::pBarterContainer` must not alias raw owning `ExtraDataList*` pointers from live merchant/chest inventories or retain unscrubbed raw `TESObjectREFR*` pointers (`ExtraOriginalReference`) across reference deletion, container transfers, or process/data teardown. In `InventoryChanges::CreateCopyofList` (`2472-2483`, `2512-2520`, `2571-2572`), raw `ExtraDataList*` nodes from the merchant actor/chest are appended directly into `pBarterContainer` (without cloning) and mutated in-place with raw `ExtraOriginalReference(apRef)`. Four distinct invariant violations follow: (1) `TESDataHandler::~TESDataHandler()` (`TESDataHandler.cpp:730`) calls raw `delete pBarterContainer` -> `InventoryChanges::~InventoryChanges()` (`556`) -> `pitem->DeleteAllExtra()`, unconditionally deleting aliased `ExtraDataList*` pointers still owned by merchant inventories (or already freed during teardown); (2) `ClearAllChangeItems()` (`4724-4757`) only checks whether an aliased `pextra` still lives in `pref` or `pPlayer`, freeing it if moved to a third container (UAF/double-free); (3) neither `~TESObjectREFR`, cell eviction (`pcb`), nor `LoadGame`/`Revert` clears `pBarterContainer` or scrubs `ExtraOriginalReference`, so deleting/evicting a merchant/chest/loose shop item while `pBarterContainer` is populated leaves a dangling `TESObjectREFR* pref` dereferenced by `ClearAllChangeItems` (`4716`: `pref->HasContainer()`) and `RemoveItemBarterContainer` (`TESDataHandler.cpp:4302`); (4) `CreateCopyofList:2585` calls `pNewExtra->SetCount(preturnitem->iNumber)` while `preturnitem->iNumber` is still `0` (assigned at `2589`), corrupting barter stack counts to `1`.

### Block 3: Verbatim Primary & Multi-Hop Code Slices

```cpp
// src/TESShared/InventoryChanges.cpp:2470-2483 & 2510-2595 (Raw ExtraDataList* aliasing + raw apRef + SetCount(0))
        if (pitem && pitem->GetScript())
        {
            BSSimpleList<ExtraDataList*>* plist = pitem->pExtraObjectList;
            while (plist && plist->m_item)
            {
                plist->m_item->SetOriginalReferenceExtra(apRef);
                preturnitem->pExtraObjectList->Append(plist->m_item);
                plist = plist->m_pkNext;
            }
            apCopy->AddChangeItem(preturnitem, true);
            continue;
        }
        ...
        if (pitem->GetExtraTotalCount())
        {
            SInt32 inumb = 0;
            BSSimpleList<ExtraDataList*>* plist = pitem->pExtraObjectList;
            while (plist && plist->m_item)
            {
                ExtraDataList* pNewExtra = plist->m_item;
                pNewExtra->SetOriginalReferenceExtra(apRef);
                preturnitem->pExtraObjectList->AddHead(pNewExtra);
                inumb += pNewExtra->GetCount();
                plist = plist->m_pkNext;
            }
            ...
        }
        else
        {
            ...
            if (pcurextra)
            {
                if (!preturnitem->pExtraObjectList)
                    preturnitem->pExtraObjectList = new BSSimpleList<ExtraDataList*>;
                pcurextra->SetOriginalReferenceExtra(apRef);
                preturnitem->pExtraObjectList->AddHead(pcurextra);
                if (!preturnitem->GetWorn(false) && inumb < pitem->iNumber)
                {
                    ExtraDataList* pNewExtra = new ExtraDataList;
                    pNewExtra->SetOriginalReferenceExtra(apRef);
                    pNewExtra->SetCount((UInt16)pitem->iNumber - (UInt16)inumb);
                    preturnitem->pExtraObjectList->AddHead(pNewExtra);
                }
            }
            else
            {
                ExtraDataList* pNewExtra = new ExtraDataList;
                pNewExtra->SetOriginalReferenceExtra(apRef);
                pNewExtra->SetCount(preturnitem->iNumber);
                preturnitem->pExtraObjectList->AddHead(pNewExtra);
            }
            preturnitem->pContainerObj = pitem->pContainerObj;
            preturnitem->iNumber = pitem->iNumber;
```

```cpp
// src/TESShared/InventoryChanges.cpp:4701-4771 (ClearAllChangeItems)
void InventoryChanges::ClearAllChangeItems()
{
    BSSimpleList<ItemChange*>* pkFirst = pListofChanges;
    ItemChange* pitem;
    while (pkFirst && (pitem = pkFirst->m_item) != 0)
    {
        while (pitem->pExtraObjectList && pitem->pExtraObjectList->GetItem())
        {
            ExtraDataList* pextra = pitem->pExtraObjectList->GetItem();
            pitem->pExtraObjectList->RemoveHead();
            if (!pextra)
                continue;
            TESObjectREFR* pref = pextra->GetOriginalReference();
            if (!pref)
                continue;
            if (pref->HasContainer())
            {
                pextra->RemoveOriginalReferenceExtra();
                if (pextra->ItemsInList() < 2 && pextra->GetCount())
                    pextra->RemoveCount();
                pitem->pExtraObjectList->Remove(pextra);
                InventoryChanges* pchangeref = pref->GetExtra()->GetContainerChanges();
                bool bdelete = true;
                if (pchangeref)
                {
                    ItemChange* pChange = pchangeref->GetObjectInList(pitem->pContainerObj, true, 0);
                    if (pChange && pChange->pExtraObjectList)
                    {
                        BSSimpleList<ExtraDataList*>* ptempObj = pChange->pExtraObjectList;
                        do
                        {
                            if (!ptempObj->m_item || !bdelete)
                                break;
                            if (ptempObj->m_item == pextra)
                                bdelete = false;
                            else
                                ptempObj = ptempObj->m_pkNext;
                        } while (ptempObj);
                    }
                }
                pchangeref = pPlayer->GetExtra()->GetContainerChanges();
                if (pchangeref)
                {
                    ItemChange* pChange = pchangeref->GetObjectInList(pitem->pContainerObj, true, 0);
                    if (pChange && pChange->pExtraObjectList)
                    {
                        BSSimpleList<ExtraDataList*>* ptempObj = pChange->pExtraObjectList;
                        do
                        {
                            if (!ptempObj->m_item || !bdelete)
                                break;
                            if (ptempObj->m_item == pextra)
                                bdelete = false;
                            else
                                ptempObj = ptempObj->m_pkNext;
                        } while (ptempObj);
                    }
                }
                if (!bdelete)
                    continue;
            }
            else
            {
                pextra->RemoveOriginalReferenceExtra();
                if (pextra->GetScript())
                    continue;
            }
            delete pextra;
        }
        pkFirst->Remove(pitem);
        delete pitem;
    }
}
```

```cpp
// src/TESShared/InventoryChanges.cpp:547-567 & src/TESShared/TESDataHandler.cpp:728-733
InventoryChanges::~InventoryChanges()
{
    BSSimpleList<ItemChange*>* pkFirst = pListofChanges;
    while (pkFirst)
    {
        if (!pkFirst->GetItem())
            break;
        ItemChange* pitem = pkFirst->m_item;
        pkFirst = pkFirst->m_pkNext;
        pitem->DeleteAllExtra();
        if (pitem->pExtraObjectList)
            pitem->pExtraObjectList->RemoveAll();
        operator delete(pitem->pExtraObjectList);
        pitem->pExtraObjectList = 0;
        operator delete(pitem);
    }
    this->pListofChanges->RemoveAll();
    if (pRef)
        this->pRef->RemoveChange(CHANGE_REFR_INVENTORY);
    operator delete(pListofChanges);
}

TESDataHandler::~TESDataHandler()
{
    delete pBarterContainer;
    ClearFileList();
    delete pObjectList;
```

```cpp
// src/TESShared/TESDataHandler.cpp:2927-2950
void TESDataHandler::CreateBarterContainer(TESObjectREFR* apActor)
{
    if (!pBarterContainer)
        pBarterContainer = new InventoryChanges(0);
    else
        pBarterContainer->ClearAllChangeItems();
    ExtraDataList* pList = apActor->GetExtra();
    InventoryChanges* pActorlist = pList->GetContainerChanges();
    pActorlist->CreateCopyofList(pBarterContainer, apActor, false);
    TESObjectREFR* pmerchant = pList->GetMerchantContainer();
    if (pmerchant)
    {
        InventoryChanges* pChanges = pmerchant->GetExtra()->GetContainerChanges();
        if (pChanges)
        {
            pChanges->RunScripts(pmerchant);
            pChanges->CreateCopyofList(pBarterContainer, pmerchant, false);
        }
    }
    TESObjectCELL* pcell = apActor->GetParentCell();
    if (pcell)
        pcell->FillBarterContainer(apActor, pBarterContainer);
}
```

### Block 4: Complete Sink / Caller / Lock Audit Matrix
| Hop Role | Symbol & `file:lines` | Clears / Guards State? | Exact Observation |
|---|---|---|---|
| Creator / Aliaser | `InventoryChanges::CreateCopyofList` (`InventoryChanges.cpp:2472-2483,2512-2520,2571-2572,2585-2589`) | `NO` | Appends raw merchant `ExtraDataList*` pointers into `pBarterContainer`, attaches raw `TESObjectREFR* apRef` (`ExtraOriginalReference`), and calls `SetCount(preturnitem->iNumber)` while `iNumber == 0`. |
| Creator (Loose Refs) | `TESObjectCELL::FillBarterContainer` (`TESObjectCELL.cpp:5233-5249`) | `NO` | Stores raw cell item `TESObjectREFR* pref` in `ExtraOriginalReference` and calls `CreateCopyofList` on owned shop containers. |
| Scrubber Check | Whole-tree grep for `ClearBarterContainer` / `pBarterContainer` / `EXTRA_ORIGINAL_REFERENCE` | `NO` | `ClearBarterContainer()` is ONLY called in `ContainerMenu.cpp:365,883,996,1082` and `CreateBarterContainer:2932` — NEVER on `~TESObjectREFR`, `pcb`, `LoadGame`, `Revert`, or `~TESDataHandler`. |
| Teardown Sink | `TESDataHandler::~TESDataHandler` (`TESDataHandler.cpp:730`) -> `~InventoryChanges` (`556`) | `NO` | Calls raw `delete pBarterContainer` -> `DeleteAllExtra()` instead of `ClearAllChangeItems()`, unconditionally double-freeing aliased `ExtraDataList*` if `pBarterContainer` is non-empty at exit (`qqq` while barter open). |
| Cleanup Sink | `InventoryChanges::ClearAllChangeItems` (`4713-4767`) & `TESDataHandler::RemoveItemBarterContainer` (`4295-4345`) | `NO` | Dereferences raw `pref->HasContainer()` on potentially freed `TESObjectREFR*`, and deletes aliased `pextra` if transferred to any 3rd container (neither `pref` nor `pPlayer`). |

### Block 5: Step-by-Step Chronological Trigger Witness (`T0..Tk`)
- **T0:** Player opens barter with any merchant who owns items with `ExtraDataList` entries (e.g., damaged/scripted/owned items in merchant chest or loose items in the shop cell). `TESDataHandler::CreateBarterContainer` (`TESDataHandler.cpp:2927`) populates `pBarterContainer` with raw aliased `ExtraDataList*` pointers and raw `ExtraOriginalReference(pref)` pointers.
- **T1 (Variant A — `qqq` / exit while barter is open):** User runs `qqq` from console while `ContainerMenu` is open (or any exit path that runs `~TESDataHandler` before `ContainerMenu::~ContainerMenu` clears `pBarterContainer`). `TESDataHandler::~TESDataHandler()` (`730`) runs `delete pBarterContainer;` -> `InventoryChanges::~InventoryChanges()` (`556`) -> `pitem->DeleteAllExtra()`, deleting aliased `ExtraDataList*` pointers still owned by the merchant's `InventoryChanges`. When `delete pObjectList;` (`732`) subsequently destroys the merchant/container `TESObjectREFR`s, their `InventoryChanges::~InventoryChanges()` double-frees the same `ExtraDataList*` -> `0xC0000005` under `--guard-heap 1`.
- **T1' (Variant B — `LoadGame` / `coc`+`pcb` while barter is open, or 3rd-container transfer):** While barter menu is open, console `load <save>` (or `coc` + `pcb` evicting a temporary `0xFFxxxxxx` merchant/shop item, or script/console moving a merchant item to a 3rd chest via `RemoveAllItems`/`RemoveItem`), then closing barter or opening barter with another merchant: `ClearAllChangeItems()` (`4716`) either dereferences freed `TESObjectREFR* pref` or deletes the `ExtraDataList*` still live in the 3rd container -> `0xC0000005` UAF under `--guard-heap 1`.
- **T1'' (Variant C — `SetCount(0)` quantity bug):** Merchant holds an item in `pListofChanges` with `iNumber > 1` whose `pExtraObjectList` has no `IsExtraDefaultforContainer(false)` stack (e.g., only a non-default extra list with `GetExtraTotalCount() == 0`). `CreateCopyofList:2585` calls `pNewExtra->SetCount(0)` before setting `preturnitem->iNumber = pitem->iNumber` at `2589`, leaving `pNewExtra->GetCount() == 1`.

### Block 6: Sibling & Ripple-Surface Inventory
- **Horizontal Siblings:** `TESDataHandler::RemoveItemBarterContainer` (`TESDataHandler.cpp:4275-4360`) duplicates the exact same `pref` + `pPlayer`-only ownership probe (`4311-4340`) as `ClearAllChangeItems` (`4724-4757`), sharing both the dangling `ExtraOriginalReference` `pref` UAF and the 3rd-container double-free.
- **Sink Call-Site Siblings:** `TESObjectCELL::FillBarterContainer` (`TESObjectCELL.cpp:5238,5248`) feeds both loose cell refs and owned containers into the same `pBarterContainer`.

### Block 7: Best Counter-Arguments & Open Uncertainties for Stage-3 Review
- **Menu close guard in normal gameplay:** In normal un-interrupted UI flow, `ContainerMenu::~ContainerMenu()` (`ContainerMenu.cpp:365`) and button `0x21` (`1082`) call `ClearBarterContainer()`, which avoids deleting `pextra` if it stayed in `pref` or `pPlayer`. Stage-3 should verify the exact `WinMain` shutdown order between `InterfaceManager` (which destroys open `ContainerMenu` instances) and `delete pDataHandler` (`~TESDataHandler`) for Variant A (`qqq` while barter open), AND verify whether `LoadGame` closes `ContainerMenu` *before* or *after* reverting/freeing `0xFFxxxxxx` refs for Variant B. Variant B via console `RemoveItem` to a 3rd container while barter is open (followed by closing barter) and Variant C (`SetCount(0)` at `2585`) require no shutdown-order assumptions at all.

---

# Stage-2 Audit Results for `AU-1B-1` — Part 3 of 3 (`PKT-au1b1-08` .. `PKT-au1b1-10`)

---
