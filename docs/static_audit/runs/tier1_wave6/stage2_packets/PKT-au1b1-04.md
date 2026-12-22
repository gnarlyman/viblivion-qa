## EVIDENCE_PACKET: PKT-au1b1-04

### Block 1: Header & Deduplication Metadata
- **Packet ID:** `PKT-au1b1-04`
- **Merged Stage-1 Leads:** `["AU-1B-1-L05"]`
- **Playbook Rule & Axes:** `PB-012` (`RAW_PTR_LIFETIME`, `ITERATOR_INVALIDATION`)
- **Primary Location & Symbol:** `src/TESShared/InventoryChanges.cpp:2171-2189` (`InventoryChanges::RemoveAllItems`)
- **Impact Class:** `NULL_DEREF_CRASH` (plus secondary `UAF_CRASH` at line `2187`)
- **`pr_relation`:** `NONE` *(Neither PR `#144` nor PR `#155` touches `RemoveAllItems`; no duplicate in `G-154..G-175` or `S-1..S-56`.)*

### Block 2: Defect Claim & Violated Engine Invariant
In `InventoryChanges::RemoveAllItems`, clearing `pextra = 0` when stripping ownership from an ownership-only (or ownership+count) `ExtraDataList` must guard subsequent `pextra->GetCount()` dereferences (just as the second loop does at line `2266`). In the first (base-container) loop (`2171-2184`), line `2177` assigns `pextra = 0;` and lines `2182-2183` immediately dereference `pextra->GetCount()` twice with no null check, causing a deterministic `0xC0000005` null dereference whenever `abRemoveOwnership == true` (`TESObjectCELL::SaveGameTest` via console `TestAllCells 5` / `tac 5`). Additionally, line `2187` reads `pitem->pExtraObjectList` after `RemoveItem` without re-fetching `pitem` via `GetObjectInList`, risking UAF if `RemoveItem` deleted `pitem`.

### Block 3: Verbatim Primary & Multi-Hop Code Slices

```cpp
// src/TESShared/InventoryChanges.cpp:2158-2191 (Loop 1 — MISSING if (pextra) guard)
                    bool bRestart = false;
                    if (pitem->pExtraObjectList->CountItems() <= 1)
                        bDone = true;
                    else
                        bRestart = true;
                    TESForm* powner = GetTakeOwner(apRef);
                    if ((abStealing || abowner) && !TESContainer::IsGold(pObj) && !apRef->IsOwnerEvil(powner)
                        && pObj->GetFormType() != AMMO_ID)
                    {
                        if (!pextra->GetOwner())
                            pextra->SetOwnership(powner);
                    }
                    else if (abRemoveOwnership)
                    {
                        SInt32 iExtraItems = pextra->ItemsInList();
                        if (pextra->GetOwner() && ((pextra->GetCount() > 1 && iExtraItems <= 2) || iExtraItems <= 1))
                        {
                            pextra->RemoveOwnership();
                            pextra = 0;
                        }
                        else
                            pextra->RemoveOwnership();
                    }
                    inumberremove -= pextra->GetCount();
                    RemoveItem(apRef, pObj, abStealing, pextra->GetCount(), pextra, 0, apStolenContainer, 0, 0, 1, 0);
                    if (bDone)
                        break;
                    if (bRestart)
                        pList = pitem->pExtraObjectList;
                    else
                        pList = pList->m_pkNext;
```

```cpp
// src/TESShared/InventoryChanges.cpp:2255-2275 (Loop 2 — HAS if (pextra) AND re-fetches pitem)
                    else if (abRemoveOwnership)
                    {
                        SInt32 iExtraItems = pextra->ItemsInList();
                        if (pextra->GetOwner() && ((pextra->GetCount() > 1 && iExtraItems <= 2) || iExtraItems <= 1))
                        {
                            pextra->RemoveOwnership();
                            pextra = 0;
                        }
                        else
                            pextra->RemoveOwnership();
                    }
                    if (pextra)
                    {
                        inumberremove -= pextra->GetCount();
                        RemoveItem(apRef, pObj, abStealing, pextra->GetCount(), pextra, 0, apStolenContainer, 0, 0, 1, 0);
                    }
                    pListInv = pListofChanges;
                    pitem = GetObjectInList(pObj, true, 0);
                    if (!pitem)
                        break;
```

```cpp
// src/TESShared/TESObjectCELL.cpp:4317-4330 (Reachable caller passing abRemoveOwnership = 1)
void TESObjectCELL::SaveGameTest()
{
    CellRefLockEnter();
    for (BSSimpleList<TESObjectREFR*>* plist = &listReferences; plist; plist = plist->m_pkNext)
    {
        TESObjectREFR* pref = plist->m_item;
        if (!pref || pref == (TESObjectREFR*)pPlayer)
            continue;
        Actor* pactor = dynamic_cast<Actor*>(pref);
        InventoryChanges* pinventory = pref->GetExtra()->GetContainerChanges();
        if (pinventory)
            pinventory->RemoveAllItems(pref, (TESObjectREFR*)pPlayer, 0, 0, 1);
```

```cpp
// src/TESShared/TESSaveLoadGame.cpp:7291-7306
void TESSaveLoadGame::TestAllCells(UInt32 aiControl)
{
    char pfileName[260];
    if (aiControl != 4)
    {
        if (aiControl != 5)
            return;
        UInt32 uiCount = tes->GetExteriorBufferSize();
        if (tes->GetInterior())
            uiCount = 1;
        for (UInt32 i = 0; i < uiCount; i++)
        {
            TESObjectCELL* pcell = tes->GetInterior();
            if (pcell || (pcell = tes->GetExteriorBufferCellByIndex(i)) != 0)
                pcell->SaveGameTest();
        }
```

```cpp
// src/TESShared/TESScriptFunctions.cpp:1806-1818
bool Script::TestAllCellsFunction(SCRIPT_FUNCTION_ARGS)
{
    SInt32 itestValue = 0;
    if (!ParseParameters(apParameters, apCompiledParams, auiOffset, apRefObject,
            apContainer, apScript, apScriptLocals, &itestValue))
        return false;
    if (!itestValue)
        itestValue = -1;
    tes->TestAllCells(itestValue, 0);
    bool bRunning = tes->bRunningCellTests || tes->CellTestRunning2();
    Interface::PrintLine("TestAllCells %s", bRunning ? "running" : "stopped");
    return true;
}
```

### Block 4: Complete Sink / Caller / Lock Audit Matrix
| Hop Role | Symbol & `file:lines` | Clears / Guards State? | Exact Observation |
|---|---|---|---|
| Sink | `InventoryChanges::RemoveAllItems` (`InventoryChanges.cpp:2171-2189`) | `NO` | Sets `pextra = 0` (`2177`) then dereferences `pextra->GetCount()` (`2182`, `2183`); also reads `pitem->pExtraObjectList` (`2187`) without `GetObjectInList`. |
| Caller (abRemoveOwnership=1) | `TESObjectCELL::SaveGameTest` (`TESObjectCELL.cpp:4328`) | `NO` | Passes `abRemoveOwnership = 1` for every non-player reference with `InventoryChanges` in the cell. |
| Entry Point | `Script::TestAllCellsFunction` (`TESScriptFunctions.cpp:1806,12097`) -> `TES::TestAllCells` (`TES.cpp:4312,4500`) -> `TESSaveLoadGame::TestAllCells(5)` (`TESSaveLoadGame.cpp:7305`) | `NO` | Directly invocable from in-game console via `TestAllCells 5` / `tac 5` (and `iHarnessCellTest=5` in `FpsUnlock.cpp:1478`). |
| Other Callers | `PlayerCharacter.cpp:8121`, `ContainerMenu.cpp:521,1052`, `TESScriptFunctions.cpp:4032` | `YES` (for null deref) | Pass `abRemoveOwnership = 0` (so cannot hit `2177`, though still hit `2187` if `RemoveItem` deletes `pitem`). |

### Block 5: Step-by-Step Chronological Trigger Witness (`T0..Tk`)
- **T0:** Any container or NPC in a loaded cell has a base-container item (`pObj` in `GetOriginalContainer()->objectList`) whose `ItemChange` has an `ExtraDataList` containing only `EXTRA_OWNERSHIP` (or `EXTRA_OWNERSHIP` + `EXTRA_COUNT`, e.g., an item stolen from someone else and placed back into a container, or an owned stack transferred into an NPC/chest holding the same base item).
- **T1:** User runs console command `tac 5` (`TestAllCells 5`).
- **T2:** `TES::TestAllCells` -> `TESSaveLoadGame::TestAllCells(5)` -> `TESObjectCELL::SaveGameTest()` (`TESObjectCELL.cpp:4328`) calls `pinventory->RemoveAllItems(pref, pPlayer, 0, 0, 1)`.
- **T3:** In Loop 1 (`InventoryChanges.cpp:2171-2177`), `abRemoveOwnership` is `true`, `pextra->GetOwner()` is non-null, and `iExtraItems <= 1` (or `GetCount() > 1 && iExtraItems <= 2`). Line `2177` sets `pextra = 0`.
- **T4:** Line `2182` executes `inumberremove -= pextra->GetCount();` -> immediate deterministic `0xC0000005` null pointer dereference.

### Block 6: Sibling & Ripple-Surface Inventory
- **Horizontal Siblings:** Loop 2 of `InventoryChanges::RemoveAllItems` (`2255-2275`) already fixes BOTH bugs (`if (pextra)` before `GetCount()`/`RemoveItem`, and `pitem = GetObjectInList(pObj, true, 0); if (!pitem) break;` before reading `pitem->pExtraObjectList`).
- **Sink Call-Site Siblings:** Only `TESObjectCELL::SaveGameTest` (`TESObjectCELL.cpp:4328`) passes `abRemoveOwnership = 1`.

### Block 7: Best Counter-Arguments & Open Uncertainties for Stage-3 Review
- **Debug-command surface:** The sole caller passing `abRemoveOwnership = 1` is `TestAllCells 5` (`tac 5`), a console/debug command (same reachability class as `S-49`/`G-175` `srp` and `S-51`/`G-174` `sdt`, which are accepted and promoted game bugs in `Oblivion64.exe`).
- **Secondary UAF at `2187`:** In Loop 1, `pObj` is in `GetOriginalContainer()`, so `iBase` is normally `> 0` and `RemoveItem` (`6813`) only deletes `pitem` if `pitem->pExtraObjectList->IsEmpty() && !pitem->iNumber` (which is false when `bRestart` is true because `CountItems() > 1`) OR if `RemoveItem` zeroed `iBase` at line `6235` (scripted non-worn base item with surplus count) and `pitem->iNumber` reached `0`. Thus the primary deterministic crash is the null deref at line `2182`.

---

# Stage-2 Audit Results for `AU-1B-1` — Part 2 of 3 (`PKT-au1b1-05` .. `PKT-au1b1-07`)

---
