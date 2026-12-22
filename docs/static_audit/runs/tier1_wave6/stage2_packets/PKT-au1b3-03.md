## EVIDENCE_PACKET: PKT-au1b3-03

### Block 1: Header & Deduplication Metadata
- **Packet ID:** `PKT-au1b3-03`
- **Merged Stage-1 Leads:** `["AU-1B-3-L03"]`
- **Playbook Rule & Axes:** `PB-003` (`SAVELOAD_SYMMETRY`, `BUFFER_ARITHMETIC`, `RAW_PTR_LIFETIME`)
- **Primary Location & Symbol:** `src/TESShared/TESObjectCELL.cpp:1741-1804` (`TESObjectCELL::GetSaveSize` / `TESObjectCELL::SaveGame`)
- **Impact Class:** `SAVE_CORRUPTION` (and `NULL_DEREF_CRASH`)
- **`pr_relation`:** `NONE` *(untouched by PRs `#71`, `#105`, `fork#15`; distinct from `S-1` which covers `ExtraDataList::GetSaveSize` `UInt16` wraparound)*

### Block 2: Defect Claim & Violated Engine Invariant
`TESObjectCELL::GetSaveSize(aiFlags)` and `TESObjectCELL::SaveGame(aiFlags)` must compute and write the exact same byte count for every change flag, and must tolerate null optional sub-objects (`pCellGrid`) that `UnLoadAllTempData()` and `LoadGame()` explicitly leave null while change flags remain set. Two concrete defects break this invariant: (1) Under `CHANGE_CELL_FULLNAME`, `GetSaveSize` adds `1 + strlen(GetFullName())` while `SaveGame` truncates `UInt8 clength = strlen(pfullname)` and writes only `1 + clength` bytes — any cell name `>= 256` bytes (reachable via vanilla `SetCellFullName` `char[0x200]` or OBSE `SetNameEx`) causes a `256`-byte size/write mismatch, failing `SaveGame() call did not properly fill buffer`, writing 256 bytes of uninitialized heap garbage into the `.ess` record, and desynchronizing `LoadGame`; (2) Under `CHANGE_CELL_PATHGRID_MODIFIED` (set by `TESPathGrid::EnableLinkedPoints`), `UnLoadAllTempData` (`pcb` / cell eviction) deletes `pCellGrid` and sets `pCellGrid = 0` without clearing `CHANGE_CELL_PATHGRID_MODIFIED`, causing `GetSaveSize` (`:1762`) and `SaveGame` (`:1802`) to unconditionally dereference null `pCellGrid`.

### Block 3: Verbatim Primary & Multi-Hop Code Slices

1. `src/TESShared/TESObjectCELL.cpp:1741-1804` (`GetSaveSize` & `SaveGame` — `strlen` vs `UInt8 clength` + unchecked `pCellGrid` & `GetSeenData()`):
```cpp
UInt16 TESObjectCELL::GetSaveSize(UInt32 aiFlags)
{
    UInt16 isize = 0;
    if (aiFlags & CHANGE_CELL_DETACHTIME)
        isize = 4;
    isize += TESForm::GetSaveSize(aiFlags);
    UInt16 base = isize;
    if (pSaveLoadGame->UseSaveGameBlocks())
        isize += 6;
    if (aiFlags & CHANGE_CELL_FLAGS)
        isize += 1;
    if (aiFlags & CHANGE_CELL_SEENDATA)
        isize += ExtraData.GetSeenData()->GetSaveSize(0);
    if (aiFlags & CHANGE_CELL_FULLNAME)
    {
        isize += 1;
        isize += strlen(GetFullName());
    }
    if (aiFlags & CHANGE_CELL_OWNERSHIP)
        isize += 4;
    if (aiFlags & CHANGE_CELL_PATHGRID_MODIFIED)
        isize += pCellGrid->GetSaveSize();
    LOG_SAVE_SIZE(isize - base, OBLIVION_SRC_LINE(0x313A, 0x31A8, 0x317D), "..\\TES Shared\\TESObjectCELL.cpp");
    return isize;
}

void TESObjectCELL::SaveGame(UInt32 aiFlags)
{
    if (aiFlags & CHANGE_CELL_DETACHTIME)
    {
        SInt32 idetachTime = ExtraData.GetDetachTime();
        SaveGameData(&idetachTime, 4);
    }
    TESForm::SaveGame(aiFlags);
    SAVE_BLOCK_BEGIN_LOG();
    if (aiFlags & CHANGE_CELL_FLAGS)
    {
        UInt8 ctempCellFlags = (cCellFlags & 0x60) | cCellGameFlags;
        SaveGameData(&ctempCellFlags, 1);
    }
    if (aiFlags & CHANGE_CELL_SEENDATA)
        this->ExtraData.GetSeenData()->SaveGame(0);
    if (aiFlags & CHANGE_CELL_FULLNAME)
    {
        const char* pfullname = GetFullName();
        UInt8 clength = strlen(pfullname);
        SaveGameData(&clength, 1);
        if (clength)
            SaveGameData((void*)pfullname, clength);
    }
    if (aiFlags & CHANGE_CELL_OWNERSHIP)
    {
        TESForm* powner = ExtraData.GetOwner();
        UInt32 iownerID = 0;
        if (powner)
            iownerID = powner->GetFormID();
        SaveNumericID(&iownerID, 4);
    }
    if (aiFlags & CHANGE_CELL_PATHGRID_MODIFIED)
        pCellGrid->SaveGame();
    SAVE_BLOCK_END(OBLIVION_SRC_LINE(0x3174, 0x31E2, 0x31B7), "..\\TES Shared\\TESObjectCELL.cpp");
}
```

2. `src/TESShared/TESScriptFunctions.cpp:7299-7310` (vanilla script/console command accepting up to 511-char cell names and setting `CHANGE_CELL_FULLNAME`):
```cpp
bool Script::SetCellFullNameFunction(SCRIPT_FUNCTION_ARGS)
{
    char pMessage[0x200];
    TESObjectCELL* pcell = 0;
    if (!ParseParameters(apParameters, apCompiledParams, auiOffset, apRefObject,
            apContainer, apScript, apScriptLocals, &pcell, pMessage))
        return false;
    if (pcell)
    {
        pcell->SetFullName(pMessage);
        pcell->AddChange(CHANGE_CELL_FULLNAME);
    }
    return true;
}
```

3. `src/TESShared/TESSaveLoadGame.cpp:1018-1035` (caller writes full `isize` including unwritten garbage bytes into `.ess` after assert):
```cpp
            UInt16 isize = pform->GetSaveSize(header.iFlags);
            isize += GetInitialDataSaveSize(pform, header.iFlags);
            WriteFile(pNewFile, &isize, 2);
            if (isize)
            {
                UInt8* buffer = (UInt8*)CreateBuffer(isize);
                SaveInitialData(pform, header.iFlags);
                pform->SaveGame(header.iFlags);
                if (buffer + isize != m_pBuffer)
                    MessageHandler::pHandler->Assert("SaveGame() call did not properly fill buffer.");
                SaveBuffer(pNewFile, buffer, isize);
                DestroyBuffer(buffer);
            }
```

4. `src/TESShared/TESPathGrid.cpp:900-913` (`CHANGE_CELL_PATHGRID_MODIFIED` setter) & `src/TESShared/TESObjectCELL.cpp:1691-1698` (`UnLoadAllTempData` deletes `pCellGrid` without removing change flag) & `src/TESShared/TESObjectCELL.cpp:2309-2319` (`LoadGame` tolerates null `pCellGrid`):
```cpp
// TESPathGrid.cpp:900-913
void TESPathGrid::EnableLinkedPoints(TESObjectREFR* apRef, bool abEnable)
{
    BSSimpleList<TESPathGridPoint*>* plist = 0;
    if (LinkedPoints.GetAt(apRef, plist))
    {
        bool bmodifiedPoint = false;
        for (BSSimpleList<TESPathGridPoint*>* pNode = plist; pNode && !pNode->IsEmpty(); pNode = pNode->m_pkNext)
        {
            pNode->m_item->SetDisabled(!abEnable);
            bmodifiedPoint = true;
        }
        if (!abEnable && bmodifiedPoint)
            ((TESForm*)pParentCell)->AddChange(0x1000000);
    }
}
```
```cpp
// TESObjectCELL.cpp:1691-1698 (UnLoadAllTempData)
    if (pCellGrid)
    {
        TESFile* pFile = pCellGrid->GetFile(-1);
        if ((!pFile || pFile->GetMaster()) && pCellGrid)
        {
            delete pCellGrid;
            pCellGrid = 0;
        }
    }
```
```cpp
// TESObjectCELL.cpp:2309-2319 (LoadGame)
    if (aiFlags & CHANGE_CELL_PATHGRID_MODIFIED)
    {
        if (pCellGrid)
            pCellGrid->LoadGame();
        else
        {
            pCellGrid = new TESPathGrid;
            pCellGrid->LoadGame();
            delete pCellGrid;
            pCellGrid = 0;
        }
    }
```

### Block 4: Complete Sink / Caller / Lock Audit Matrix
| Hop Role | Symbol & `file:lines` | Clears / Guards State? | Exact Observation |
|---|---|---|---|
| Write Site 1 | `Script::SetCellFullNameFunction` (`TESScriptFunctions.cpp:7299-7310`) | `NO` | Copies up to 511-byte string (`char pMessage[0x200]`) into `TESFullName::cFullName` (`BSStringT<char>`) and sets `CHANGE_CELL_FULLNAME`. |
| Write Site 2 | `TESPathGrid::EnableLinkedPoints` (`TESPathGrid.cpp:900-913`) | `NO` | Sets `CHANGE_CELL_PATHGRID_MODIFIED` (`0x1000000`) when a ref linked to pathgrid points is disabled. |
| Nullifier 1 | `TESObjectCELL::UnLoadAllTempData` (`TESObjectCELL.cpp:1691-1698`) | `NO` | Deletes `pCellGrid` and sets `pCellGrid = 0` on cell eviction/`pcb`, leaving `CHANGE_CELL_PATHGRID_MODIFIED` set in `TESSaveLoadGame`! |
| Nullifier 2 | `TESObjectCELL::LoadGame` (`TESObjectCELL.cpp:2314-2318`) | `NO` | On loading an unloaded cell with `CHANGE_CELL_PATHGRID_MODIFIED`, constructs temp `TESPathGrid`, loads, deletes it, and leaves `pCellGrid = 0` while `CHANGE_CELL_PATHGRID_MODIFIED` remains in change list! |
| Crash/Corrupt Sinks | `TESObjectCELL::GetSaveSize` (`:1754-1763`) & `SaveGame` (`:1785-1803`) | `NO` | `strlen` vs `UInt8 clength` desyncs `.ess` record; `pCellGrid->GetSaveSize()` / `SaveGame()` dereferences null `pCellGrid`. |

### Block 5: Step-by-Step Chronological Trigger Witness (`T0..Tk`)
- **Witness A (`CHANGE_CELL_FULLNAME` `.ess` corruption):**
  - **T0:** In console or `.esp` script, execute `SetCellFullName <Cell> "<256-char string>"` (calling `TESScriptFunctions.cpp:7299-7310`). `cFullName` stores 256 bytes and sets `CHANGE_CELL_FULLNAME`.
  - **T1:** Execute `save test`. `TESSaveLoadGame::SaveGame` (`TESSaveLoadGame.cpp:1018`) calls `GetSaveSize`, which returns `base + 1 + 256` bytes.
  - **T2:** `TESObjectCELL::SaveGame` (`TESObjectCELL.cpp:1788`) computes `UInt8 clength = (UInt8)256 = 0` and writes only 1 byte (`0x00`), leaving `m_pBuffer` 256 bytes short of `buffer + isize`.
  - **T3:** `TESSaveLoadGame.cpp:1031` trips `Assert("SaveGame() call did not properly fill buffer.")` and writes `isize` bytes (including 256 bytes of uninitialized heap tail) to `test.ess`. Reloading `test.ess` reads `clength == 0` (losing the name) and shifts subsequent fields/leaves 256 unconsumed bytes.
- **Witness B (`CHANGE_CELL_PATHGRID_MODIFIED` null deref crash):**
  - **T0:** In a cell with pathgrid-linked references (e.g., collapsible bridge/gate/barricade), disable the linked ref so `TESPathGrid::EnableLinkedPoints(ref, false)` (`TESPathGrid.cpp:912`) calls `pParentCell->AddChange(CHANGE_CELL_PATHGRID_MODIFIED)`.
  - **T1:** Move away (`coc`) and trigger `pcb` (or cell eviction), running `TESObjectCELL::UnLoadAllTempData` (`TESObjectCELL.cpp:1691-1697`), which deletes `pCellGrid` and sets `pCellGrid = 0` (OR save and reload while outside that cell, hitting `LoadGame` lines 2315-2318 which leaves `pCellGrid = 0`).
  - **T2:** Execute `save test2`. `TESSaveLoadGame::SaveGame` calls `pCell->GetSaveSize(aiFlags)` -> line 1762 executes `pCellGrid->GetSaveSize()` with `this == nullptr` -> deterministic `0xC0000005` crash!

### Block 6: Sibling & Ripple-Surface Inventory
- **Horizontal Siblings:** `TESActorBase::GetSaveSize` / `SaveGame` (check `SetActorFullNameFunction` at `TESScriptFunctions.cpp:7314` which also uses `char pMessage[0x200]`); `TESObjectCELL::Revert` (`:1823`) properly guards `if ((aiFlags & CHANGE_CELL_PATHGRID_MODIFIED) && pCellGrid)`, confirming `pCellGrid` is legitimately null when the flag is set.
- **Sink Call-Site Siblings:** `TESSaveLoadGame::SaveForm` (`TESSaveLoadGame.cpp:5873-5910`, invoked during cell unload to buffer changes in memory) hits the exact same `GetSaveSize` / `SaveGame` calls and assert on `pBuffer + 4 + isize != m_pBuffer`.

### Block 7: Best Counter-Arguments & Open Uncertainties for Stage-3 Review
1. On Witness B, `TESObjectCELL::UnLoadAllTempData` is typically preceded by `TESSaveLoadGame::SaveForm(cell)` (which saves the cell into `m_pChanges` buffer *while* `pCellGrid` is still alive and might clear live changes — Stage-3 should note that if `SaveForm` removes `cell` from `m_pChanges`'s active dirty set or buffers it, the `UnLoadAllTempData` path may require `LoadGame` lines 2315-2318 or a second dirty flag/save on the evicted cell to re-invoke `GetSaveSize` with `pCellGrid == 0`). However, Witness A (`CHANGE_CELL_FULLNAME` 256-byte `UInt8` truncation via `SetCellFullName`) has ZERO lifecycle preconditions and triggers unconditionally on the very next `save`!
2. On `ExtraData.GetSeenData()` (`:1753, :1784`), `ClearSeenData()` (`:6153-6155`) clears `CHANGE_CELL_SEENDATA` when nulling `SeenData`, so `GetSeenData()` is normally non-null when `CHANGE_CELL_SEENDATA` is set (unlike `pCellGrid` and `CHANGE_CELL_FULLNAME`).

---
