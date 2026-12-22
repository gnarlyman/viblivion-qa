## EVIDENCE_PACKET: PKT-au1a2-10

### Block 1: Header & Deduplication Metadata
- **Packet ID:** `PKT-au1a2-10`
- **Merged Stage-1 Leads:** `["AU-1A-2-L14"]`
- **Playbook Rule & Axes:** `PB-012` (`RAW_PTR_LIFETIME`)
- **Primary Location & Symbol:** `src/TESShared/TESDataHandler.cpp:1323-1326, 1352-1357` (`TESDataHandler::ConstructObject`) & `src/TESShared/TESDataHandler.cpp:2927-2935` (`TESDataHandler::CreateBarterContainer`)
- **Impact Class:** `NULL_DEREF_CRASH`
- **`pr_relation`:** `NONE` *(Untouched by PRs `#71`, `#147`, `#148` and `ISSUE_TRACKER.md`.)*

### Block 2: Defect Claim & Violated Engine Invariant
Two unchecked NULL dereferences in `TESDataHandler` survive multi-hop caller closure (while the other 4 Stage-1 `L14` sites are proven `FP-004` caller-guarded — see Block 4):
1. **`ConstructObject` null `pLastLoadedWorld` (`:1323-1326`, `:1352-1357`):** When loading a `ROAD` (`0x38`) or exterior `CELL` (`0x30`) record before any `WRLD` record exists in `listWorldSpaces`, `if (!pLastLoadedWorld) pLastLoadedWorld = (TESWorldSpace*)listWorldSpaces.m_item;` leaves `pLastLoadedWorld == nullptr` and immediately calls `pLastLoadedWorld->SetRoad(proad)` or `pLastLoadedWorld->AddCell(...)` (`0xC0000005`).
2. **`CreateBarterContainer` null `pActorlist` (`:2934-2935`):** `ExtraDataList::GetContainerChanges()` (`ExtraDataList.cpp:2419`) returns `nullptr` when a reference has no `EXTRA_CONTAINER_CHANGES`. Unlike the sibling `pmerchant` block 6 lines below (`if (pChanges)` at `:2940`), `:2935` unconditionally calls `pActorlist->CreateCopyofList(...)`, which immediately dereferences `this` in `GetOriginalContainer()` (`InventoryChanges.cpp:2417`) -> `0xC0000005`.

### Block 3: Verbatim Primary & Multi-Hop Code Slices

`src/TESShared/TESDataHandler.cpp:1311-1365`:
```cpp
    case 0x38:
    {
        bool badd = false;
        TESRoad* proad = (TESRoad*)pnewform;
        if (!proad)
        {
            proad = new TESRoad;
            badd = true;
        }
        TESDataHandler::LoadForm(proad, file);
        if (badd)
        {
            if (!pLastLoadedWorld)
                pLastLoadedWorld = (TESWorldSpace*)listWorldSpaces.m_item;
            pLastLoadedWorld->SetRoad(proad);
            proad->pParentWorld = pLastLoadedWorld;
        }
        return 1;
    }
    case 0x30:
    {
        bool bAddCell = false;
        TESObjectCELL* pcell = (TESObjectCELL*)pnewform;
        if (!pnewform)
        {
            pnewform = new TESObjectCELL;
            pcell = (TESObjectCELL*)pnewform;
            bAddCell = true;
        }
        TESDataHandler::LoadForm(pnewform, file);
        if (bSaveLoadGame)
            pnewform->SetAltered(true);
        pnewform->SetMaster(true);
        if (bAddCell)
        {
            if (((TESObjectCELL*)pnewform)->GetInterior())
            {
                arrayInteriorCells.SetAtGrow(arrayInteriorCells.GetSize(), pcell);
            }
            else
            {
                if (!pLastLoadedWorld)
                    pLastLoadedWorld = (TESWorldSpace*)listWorldSpaces.m_item;
                if (!pLastLoadedWorld->AddCell((TESObjectCELL*)pnewform))
                {
                    Warning("Error adding %scell (%08X) to world space (%08X). Cell will be destroyed.",
                        pnewform->TESForm::GetQuestObject() ? "Persistent " : "", pnewform->GetFormID(), pLastLoadedWorld->GetFormID());
                    delete pnewform;
                    pnewform = 0;
                }
            }
        }
        pLastLoadedCell = (TESObjectCELL*)pnewform;
        return 1;
    }
```

`src/TESShared/TESDataHandler.cpp:2927-2946`:
```cpp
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

`src/TESShared/ExtraDataList.cpp:2419-2423` & `src/TESShared/InventoryChanges.cpp:2415-2418`:
```cpp
InventoryChanges* ExtraDataList::GetContainerChanges()
{
    ExtraContainerChanges* pChanges = (ExtraContainerChanges*)GetExtraData(EXTRA_CONTAINER_CHANGES);
    return pChanges ? pChanges->pChanges : 0;
}
```
```cpp
void InventoryChanges::CreateCopyofList(InventoryChanges* apCopy, TESObjectREFR* apRef, bool bdontcopyquestitems)
{
    TESContainer* pContainer = GetOriginalContainer();
    for (BSSimpleList<ContainerObject*>* pEntry = &pContainer->objectList; pEntry; pEntry = pEntry->m_pkNext)
```

`src/Oblivion/Interface/Menus/ContainerMenu.cpp:570-574`:
```cpp
    if (abBarter)
    {
        ptile->Set(Tile::eUser8, 1.0f);
        pDataHandler->CreateBarterContainer(apContainer);
```

### Block 4: Complete Sink / Caller / Lock Audit Matrix
| Hop Role | Symbol & `file:lines` | Clears / Guards State? | Exact Observation |
|---|---|---|---|
| **Surviving #1** | `TESDataHandler::ConstructObject` (`:1325, 1354`) | `NO` | Null `pLastLoadedWorld` if `ROAD` or exterior `CELL` appears before any `WRLD` |
| **Surviving #2** | `ContainerMenu.cpp:573,885,997` -> `CreateBarterContainer` (`:2935`) | `NO` | No check for `apActor->GetExtra()->GetContainerChanges() != nullptr` |
| *Disproved (FP-004)* | `UnloadCell` (`:2895`) | `YES` | `TESObjectCELL::GetLand()` (`TESObjectCELL.cpp:2517-2526`) lazily allocates `pCellLand` for all non-persistent exterior cells; `pExteriorBuffer` never holds persistent (`0x400`) cells |
| *Disproved (FP-004)* | `GetCellByEditorID` (`:3138`) | `YES` | All `arrayInteriorCells` removals (`ReleaseForm:3883-3884`) immediately call `Compact()` (`:3829-3860`), leaving zero null slots |
| *Disproved (FP-004)* | `CompileFiles` (`:1080-1084`) | `YES` | `bSaveLoadGame` is initialized to `0` (`:465`) and never set `true` in `Oblivion64.exe` |
| *Disproved (FP-004)* | `FindEntryPoint` (`:3056, 3078`) | `YES` | `TESObjectCELL::BuildTeleportDoorList` (`TESObjectCELL.cpp:877`) filters `&& pref->GetTeleport()` before adding every door |

### Block 5: Step-by-Step Chronological Trigger Witness (`T0..Tk`)
- **T0 (`ConstructObject` trigger):** Load a standalone `.esm` (or first-in-load-order `.esp` without `Oblivion.esm` loaded yet, or malformed total-conversion `.esm`) containing a `ROAD` or exterior `CELL` record prior to any `WRLD` record.
- **T1:** `CompileFiles -> ConstructObjectList -> ConstructObject` hits `case 0x38` (`:1323`) or `case 0x30` (`:1352`). `pLastLoadedWorld` is `0` and `listWorldSpaces.m_item` is `0`.
- **T2:** `pLastLoadedWorld->SetRoad(proad)` (`:1325`) or `pLastLoadedWorld->AddCell(...)` (`:1354`) dereferences `nullptr` -> deterministic `0xC0000005`.
- **T3 (`CreateBarterContainer` trigger):** Open barter (`ContainerMenu::Create(apVendor, abBarter=true)`) on a merchant `TESObjectREFR*` whose `ExtraDataList` lacks `EXTRA_CONTAINER_CHANGES` (e.g., an empty/uninitialized vendor or scripted `ShowBarterMenu`/barter trigger on a ref without container changes).
- **T4:** `CreateBarterContainer` (`:2934-2935`) receives `pActorlist == nullptr` and calls `pActorlist->CreateCopyofList(...)` -> `GetOriginalContainer()` dereferences `this == nullptr` -> `0xC0000005`.

### Block 6: Sibling & Ripple-Surface Inventory
- **Horizontal Sibling:** `TESDataHandler::CreateBarterContainer` (`:2939-2944`) explicitly null-checks `if (pChanges)` for `pmerchant` right below the unchecked `pActorlist` call, and `ContainerMenu.cpp:519-520` explicitly null-checks `if (pinventory)` for `pPrisonContainer`, confirming `GetContainerChanges()` is legitimately nullable.

### Block 7: Best Counter-Arguments & Open Uncertainties for Stage-3 Review
1. **`ConstructObject`:** In normal play with `Oblivion.esm` loaded first, `Oblivion.esm` contains `WRLD` records before exterior `CELL`/`ROAD` records; only a malformed standalone `.esm`/total-conversion plugin triggers `listWorldSpaces.m_item == nullptr`.
2. **`CreateBarterContainer`:** In vanilla gameplay, active NPC actors typically acquire `ExtraContainerChanges` during `InitInventoryIfWorn` / 3D load / AI process promotion. Stage-3 should evaluate whether a merchant NPC with zero base items/equipment (or a freshly spawned/scripted barter target whose `ExtraContainerChanges` hasn't been lazily created yet) can reach `ContainerMenu::Create(..., abBarter=true)` with `GetContainerChanges() == nullptr`.
