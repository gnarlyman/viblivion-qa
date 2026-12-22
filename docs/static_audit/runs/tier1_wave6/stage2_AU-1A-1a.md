### Part 1: Disposition Summary Fence

```json
{
  "cluster_id": "au1a1a",
  "killed_leads": [
    {
      "lead_id": "AU-1A-1a-L05",
      "status": "KILLED_STAGE2",
      "reason": "FP_MATCH",
      "fp_filter_id": "FP-004",
      "dormant_shunt": true,
      "kill_proof": "src/TESShared/TESDataHandler.h:379 (TESFile* pFileIndex[255]) and src/TESShared/TESDataHandler.cpp:1138-1152,2135-2146 enforce iNumCompile < 0xFF (calling fatal Error(\"Too many selected files to compile!\") at iNumCompile >= 0xFF and returning nullptr from GetCompiledFile(index) for index > 0xFE). Even at icount == 255, for (UInt8 i = 0; i < 255; i++) terminates cleanly at i == 255 without wrapping. On Windows NTFS/FAT32, single leaf filenames returned by TESFile::GetFilename() cannot exceed 255 bytes, so UInt8 ilength = strlen(pfileName) cannot wrap. Note: PR #71 replaces SavePluginList with PluginSaveMap::Write only because #71 itself lifts the 255-plugin ceiling."
    },
    {
      "lead_id": "AU-1A-1a-L08",
      "status": "KILLED_STAGE2",
      "reason": "GUARD_PROVEN",
      "fp_filter_id": null,
      "dormant_shunt": false,
      "kill_proof": "src/TESShared/TESSaveLoadGame.h:883-890 defines ACTION_READ = 2 (ACTION_LOAD = 1). In src/TESShared/TESSaveLoadGame.cpp:2598-2600 (#ifndef XENON), PrepForLoadSave case 2 executes 'apFile->Open(false, false); return apFile;'—so pNewFile == apFile identically on every Windows x64 call to GetSaveGameData(apFile, ..., false). Stage-1 misread case 1 (ACTION_LOAD, lines 2592-2597) as ACTION_READ. All PC callers (GetSaveGameDisplayData:2927, LoadMenu.cpp:144, SaveMenu.cpp:825) pass non-null SaveGameFile* from m_pSaveGameList."
    },
    {
      "lead_id": "AU-1A-1a-L11",
      "status": "KILLED_STAGE2",
      "reason": "FP_MATCH",
      "fp_filter_id": "FP-004",
      "dormant_shunt": true,
      "kill_proof": "Exhaustive audit of all 4 non-null writers of m_pCurrentlyLoadingFormHeader (src/TESShared/TESSaveLoadGame.cpp:863 LoadForm, :1776 LoadGame) and m_pCurrentlySavingFormHeader (:1017 SaveGame, :5872 UnloadForm) proves pheader->iFormID always belongs to the live, registered TESForm* currently in pAllForms (and the pointer is unconditionally cleared to 0 on exit at :870, :1035, :1779, :5912). TESForm::GetFormByNumericID(pheader->iFormID) cannot return nullptr at any reachable invocation of LOG_SAVE_SIZE, LOG_SAVE_GAME, LOAD_BLOCK_BEGIN[_OUTER], or LOAD_BLOCK_END[_NORETURN]."
    },
    {
      "lead_id": "AU-1A-1a-L12",
      "status": "KILLED_STAGE2",
      "reason": "GUARD_PROVEN",
      "fp_filter_id": null,
      "dormant_shunt": false,
      "kill_proof": "src/TESShared/TESSaveLoadGame.cpp:484-490 (GetLoading) reads bit 0 (m_iSaveLoadStates & 1) strictly on the main thread and bit 18 ((m_iSaveLoadStates >> 18) & 1) on non-main threads. Clearing bit 0 on the main thread at :1759 and :1812 is invisible to background threads (which never read bit 0 and never saw bit 18 set). Moreover, LoadGame calls RenderThreadTouch(RT_TOUCH_GENERAL) at :1329 and brackets the form loop with pIOManager->Pause() (:1426) .. pIOManager->Resume() (:1836), and no off-main thread writes m_iSaveLoadStates during LoadGame."
    }
  ],
  "survived_packets": [
    "PKT-au1a1a-01",
    "PKT-au1a1a-02",
    "PKT-au1a1a-03",
    "PKT-au1a1a-04",
    "PKT-au1a1a-05",
    "PKT-au1a1a-06",
    "PKT-au1a1a-07",
    "PKT-au1a1a-08"
  ]
}
```

---

### Part 2: Self-Contained 7-Block Evidence Packets

---

## EVIDENCE_PACKET: PKT-au1a1a-01

### Block 1: Header & Deduplication Metadata
- **Packet ID:** `PKT-au1a1a-01`
- **Merged Stage-1 Leads:** `["AU-1A-1a-L01"]`
- **Playbook Rule & Axes:** `PB-012` (`RAW_PTR_LIFETIME`, `SAVELOAD_SYMMETRY`)
- **Primary Location & Symbol:** `src/TESShared/TESSaveLoadGame.cpp:1765-1770` (`TESSaveLoadGame::LoadGame`)
- **Impact Class:** `NULL_DEREF_CRASH` (and `SAVE_CORRUPTION` / load stream desynchronization when `pFile != nullptr`)
- **`pr_relation`:** `OVERLAPS_OPEN_PR(#144)_STILL_PRESENT` *(PR `#144` edits `TESSaveLoadGame::LoadGame` lines 1333–1837 for header validation and `outgoingIDs`, but leaves line 1768 `pFile->Seek(...)` untouched. Not tracked in `G-154..G-175` or `S-1..S-56`.)*

### Block 2: Defect Claim & Violated Engine Invariant
During `TESSaveLoadGame::LoadGame(BSFile* pFile, const char* apFileName, bool abLogStats)`, `PrepForLoadSave(pFile, apFileName, ACTION_LOAD)` allocates and opens a brand-new `BSFile* pNewFile`, leaving caller parameter `pFile` either `nullptr` (Quickload, console `load`, OBSE `LoadGameEx`, Repro) or an unopened `SaveGameFile*` from `m_pSaveGameList` (`LoadgameMenu`, `MainMenu`). When `InitObject(pform, iresetobject, true)` deletes the reset form and returns `false`, line 1768 executes `pFile->Seek(header.iSize, NiFile::ms_iSeekCur)` instead of `pNewFile->Seek(...)`, causing an immediate `0xC0000005` null dereference when `pFile == nullptr`, or seeking the wrong unopened `BSFile` handle and leaving `pNewFile` unadvanced at the skipped record's payload when `pFile != nullptr` (corrupting every subsequent `LoadFormHeader` read), while `continue` also skips restoring `m_cCurrentVersion = m_cMinorVersion` and removing old changes from `m_pChanges`.

### Block 3: Verbatim Primary & Multi-Hop Code Slices

#### 1. Wrong `pFile->Seek` on `!InitObject` in `TESSaveLoadGame::LoadGame` (`src/TESShared/TESSaveLoadGame.cpp:1347, 1740-1774, 1827-1830`, active PC x64)
```cpp
    BSFile* pNewFile = TESSaveLoadGame::PrepForLoadSave(pFile, apFileName, ACTION_LOAD);
```
```cpp
                UInt32 iresetobject = (UInt16)curFlags & (UInt16)~header.iFlags & 0xFFF;
                if (iresetobject)
                {
                    if (dynamic_cast<TESObjectREFR*>(pform))
                    {
                        iresetobject &= ~0x800;
                        if (dynamic_cast<Actor*>(pform))
                            iresetobject &= ~0x40;
                    }
                    if (iresetobject && pform != pPlayer && !pDataHandler->IsFormIDCreated(pform->GetFormID()))
                    {
                        if (pDataHandler->IsFormIDCreated(pform->GetFormID()))
                            Warning("Created form %08X with type %s is going to be reset due to flags: %08X.  Header flags: %08X  Current Flags: %08X",
                        pform->GetFormID(), pform->GetFormTypeString(), iresetobject, header.iFlags, curFlags);
                        ResetObject(pform, iresetobject, header.iFlags);
                        bool wasLoading = GetLoading();
                        if (pform->GetFormType() == CELL_ID)
                        {
                            if (GetCurrentThreadId() == appMain->GetThread())
                                m_iSaveLoadStates &= ~1;
                            else
                                m_iSaveLoadStates &= ~0x40000;
                        }
                        pform->InitItem();
                        SetLoading(wasLoading);
                        if (!InitObject(pform, iresetobject, true))
                        {
                            Warning("InitObject deleted form %08X with type %i.  Continuing should be possible.", header.iFormID, header.cFormType);
                            pFile->Seek(header.iSize, NiFile::ms_iSeekCur);
                            continue;
                        }
                    }
                }
                m_pNewChanges->SetChanges(pform->GetFormID(), header.iFlags);
```
```cpp
            m_cCurrentVersion = m_cMinorVersion;
        }
    }
```

#### 2. `PrepForLoadSave` `ACTION_LOAD` (`case 1`) allocates separate `pNewFile` (`src/TESShared/TESSaveLoadGame.cpp:2520-2529, 2590-2597`, active `#ifndef XENON`)
```cpp
    char sbackupFileAndPath[260];
    char sFileAndPath[260];
    char sbackupFileAndPath2[260];
    char sTempName[260];
    if (apFile)
    {
        strcpy(sFileAndPath, apFile->pFileName);
    }
```
```cpp
    case 1:
    {
        BSFile* pNewFile = new BSFile(sFileAndPath, NiFile::READ_ONLY, 0x20000, false);
        pNewFile->Open(false, false);
        return pNewFile;
    }
```

#### 3. `InitObject` return-`false` path and `ChangeProcessLevel` implementations (`src/TESShared/TESSaveLoadGame.cpp:5453-5463`, `src/Oblivion/Magic/MagicProjectile.cpp:92-102`, `src/Oblivion/AI/Actor.cpp:1716-1763`)
```cpp
// src/TESShared/TESSaveLoadGame.cpp:5453-5463
bool TESSaveLoadGame::InitObject(TESForm* apForm, UInt32 aiResetObject, bool abLoading)
{
    TESObjectREFR* pref = dynamic_cast<TESObjectREFR*>(apForm);
    MobileObject* pmob = dynamic_cast<MobileObject*>(apForm);
    if (pmob && !pmob->GetCurrentAIProcess())
    {
        pmob->pCurrentProcess = new LowProcess();
        if (!pmob->ChangeProcessLevel())
            return false;
    }
```
```cpp
// src/Oblivion/Magic/MagicProjectile.cpp:92-102
bool MagicProjectile::ChangeProcessLevel()
{
    bool result = true;
    if (!tes->IsCellLoaded(GetParentCell(), true))
    {
        if (this)
            delete this;
        result = false;
    }
    return result;
}
```
```cpp
// src/Oblivion/AI/Actor.cpp:1716-1763
bool Actor::ChangeProcessLevel()
{
    if (!GetCurrentAIProcess())
        return false;
    UInt32 eoldLevel = this->pCurrentProcess->GetProcessLevel();
    UInt32 enewLevel = GetDesiredProcessLevel();
    if (eoldLevel == enewLevel)
        return true;
    if (!eoldLevel && pCurrentProcess->GetFadeState())
    {
        if (pCurrentProcess->GetFadeState() == BaseProcess::FADE_OUT_DELETE)
        {
            delete this;
            return false;
        }
        if (pCurrentProcess->GetFadeState() == BaseProcess::FADE_OUT_DISABLE)
        {
            TESObjectREFR::Disable();
            return false;
        }
    }
    switch (enewLevel)
    {
    case 0:
        MovetoHigh();
        break;
    case 1:
        MovetoMiddleHigh();
        break;
    case 2:
#if OBLIVION_VERSION >= OBLIVION_1_2_0214
        if (CheckSummonedActor())
        {
            delete this;
            return false;
        }
#endif
        MovetoMiddleLow();
        break;
```

#### 4. Reachable callers passing `pFile == nullptr` vs unopened `pFile` (`src/TESShared/TESSaveLoadGame.cpp:2204-2216`, `src/TESShared/TESScriptFunctions.cpp:1003-1013`, `src/Oblivion/Interface/Menus/LoadMenu.cpp:72-86`)
```cpp
// src/TESShared/TESSaveLoadGame.cpp:2204-2216
bool TESSaveLoadGame::Quickload()
{
    bool bResult = true;
    m_bQuickloading = true;
    Interface::ShowText(sQuickLoading.uValue.str, 0, 1, 1.0f);
    if (!LoadGame(0, "quicksave", false))
    {
        Interface::ShowText(sFileNotFound.uValue.str, 0, 1, 1.0f);
        bResult = false;
    }
    this->m_bQuickloading = false;
    return bResult;
}
```
```cpp
// src/TESShared/TESScriptFunctions.cpp:1006
    if (pSaveLoadGame->LoadGame(0, szFilename, btemp))
        Interface::PrintLine("Game Loaded");
```
```cpp
// src/Oblivion/Interface/Menus/LoadMenu.cpp:72-80
    BSFile* entry = pme->pSavedFile;
    if (!entry)
    {
        pme->bBusy = 0;
        Interface::CreateMessageMenu(sSaveGameNoLongerAvailable.uValue.str, 0, 0, "", 0);
        return;
    }
    if (cbutton != 2 && pSaveLoadGame->LoadGame(entry, 0, 0))
```

### Block 4: Complete Sink / Caller / Lock Audit Matrix
| Hop Role | Symbol & `file:lines` | Clears / Guards State? | Exact Observation |
|---|---|---|---|
| Caller (`pFile == nullptr`) | `TESSaveLoadGame::Quickload` (`TESSaveLoadGame.cpp:2209`) | `NO` | Passes `pFile = 0`, `apFileName = "quicksave"`; line 1768 dereferences null `pFile` (`0xC0000005`). |
| Caller (`pFile == nullptr`) | `Script::LoadGame` (`TESScriptFunctions.cpp:1006`), `OBSE/Commands_Game.cpp:847`, `FpsUnlock.cpp:1442`, `Repro.cpp:1769` | `NO` | All pass `pFile = 0` (`NULL`); line 1768 dereferences null `pFile`. |
| Caller (`pFile != nullptr`) | `LoadgameMenu::ConfirmLoadGame` (`LoadMenu.cpp:79`), `MainMenu.cpp:349` | `NO` | Pass unopened `SaveGameFile*` from `m_pSaveGameList`; `PrepForLoadSave(..., ACTION_LOAD)` opens `pNewFile`, never `pFile`. Line 1768 seeks wrong handle, leaving `pNewFile` at skipped record's payload. |
| Callee (return `false`) | `TESSaveLoadGame::InitObject` (`TESSaveLoadGame.cpp:5453-5462`) | `NO` | Allocates `new LowProcess()` when `pmob && !pmob->GetCurrentAIProcess()` and returns `false` if `!pmob->ChangeProcessLevel()`. |
| Callee (delete + `false`) | `MagicProjectile::ChangeProcessLevel` (`MagicProjectile.cpp:92-102`) | `NO` | Deletes `this` and returns `false` whenever `!tes->IsCellLoaded(GetParentCell(), true)`. |
| Callee (delete + `false`) | `Actor::ChangeProcessLevel` (`Actor.cpp:1716-1763`) | `NO` | Deletes `this` and returns `false` if `enewLevel == 2` and `CheckSummonedActor()`. |

### Block 5: Step-by-Step Chronological Trigger Witness (`T0..Tk`)
- **T0:** A non-created (`< 0xFF000000`) `MobileObject` form (e.g., an ESP-placed `MagicProjectile` or an ESP-placed `Actor` flagged as summoned) has current change flags with bits in `0xFFF` (excluding `0x800` / `0x40`) that are absent from the incoming save's `header.iFlags`, and has `pCurrentProcess == nullptr` after `ResetObject` + `InitItem()` (`TESSaveLoadGame.cpp:1754-1763`).
- **T1:** The player triggers Quickload (`F9` -> `TESSaveLoadGame::Quickload` at `TESSaveLoadGame.cpp:2209`) or console `load <name>` (`TESScriptFunctions.cpp:1006`), calling `LoadGame(nullptr, name, false)`.
- **T2:** `PrepForLoadSave(nullptr, name, ACTION_LOAD)` (`TESSaveLoadGame.cpp:2592-2597`) opens and returns `pNewFile`, while `pFile` remains `nullptr`.
- **T3:** In the changed-forms loop (`TESSaveLoadGame.cpp:1749-1765`), `iresetobject != 0` triggers `ResetObject`, `pform->InitItem()`, and `InitObject(pform, iresetobject, true)`.
- **T4:** `InitObject` (`TESSaveLoadGame.cpp:5457-5461`) creates a `LowProcess` and calls `pmob->ChangeProcessLevel()`. `MagicProjectile::ChangeProcessLevel()` (`MagicProjectile.cpp:95-100`, unloaded cell) or `Actor::ChangeProcessLevel()` (`Actor.cpp:1756-1760`, `enewLevel == 2 && CheckSummonedActor()`) deletes `pform` and returns `false`.
- **T5:** `LoadGame` enters `if (!InitObject(...))` (`TESSaveLoadGame.cpp:1765-1770`) and executes `pFile->Seek(header.iSize, NiFile::ms_iSeekCur)` (`:1768`) on `pFile == nullptr`, faulting immediately with `0xC0000005`. (If loaded from `LoadgameMenu`/`MainMenu`, `pFile` is the unopened `SaveGameFile*`, so `pNewFile` never skips `header.iSize` bytes and subsequent `LoadFormHeader` reads parse payload bytes as form headers, corrupting/crashing the load.)

### Block 6: Sibling & Ripple-Surface Inventory
- **Horizontal Siblings:** All other skip branches in `TESSaveLoadGame::LoadGame` (`:1478`, `:1607`, `:1674`, `:1730`) correctly call `pNewFile->Seek(header.iSize, NiFile::ms_iSeekCur)`. Line 1768 is the sole typo using `pFile->Seek`.
- **Sink Call-Site Siblings:** `RevertCurrentChanges` (`TESSaveLoadGame.cpp:6456+`) also calls `InitObject`, without seeking any file stream.

### Block 7: Best Counter-Arguments & Open Uncertainties for Stage-3 Review
- **Reachability of `!InitObject` for non-created forms:** Line 1749 requires `!pDataHandler->IsFormIDCreated(pform->GetFormID())` (so runtime `0xFFxxxxxx` summoned actors and spawned magic projectiles do not enter this block). For normal ESP-placed `Actor`s, `InitObject` assigns `new LowProcess()` (`eoldLevel == 3`), so `Actor::ChangeProcessLevel()` hits `if (eoldLevel == enewLevel) return true` if `enewLevel == 3`, and only returns `false` on `enewLevel == 2 && CheckSummonedActor()`. Thus reaching line 1768 requires either a plugin/save with a non-`0xFF` `MagicProjectile` in an unloaded cell, or a non-`0xFF` `Actor` whose `CheckSummonedActor()` is true with `enewLevel == 2` and `pCurrentProcess == nullptr` after `ResetObject`/`InitItem()`.
- **Line-level bug certainty:** Regardless of trigger rarity, `pFile->Seek` at line 1768 is an unambiguous copy-paste/typo bug (guaranteed null deref on `Quickload`/`load` and guaranteed stream desync on menu load whenever the branch is entered).

---

## EVIDENCE_PACKET: PKT-au1a1a-02

### Block 1: Header & Deduplication Metadata
- **Packet ID:** `PKT-au1a1a-02`
- **Merged Stage-1 Leads:** `["AU-1A-1a-L02"]`
- **Playbook Rule & Axes:** `PB-004` (`BUFFER_ARITHMETIC`, `SAVELOAD_SYMMETRY`)
- **Primary Location & Symbol:** `src/TESShared/TESSaveLoadGame.cpp:2520-2589` (`TESSaveLoadGame::PrepForLoadSave`)
- **Impact Class:** `HEAP_STACK_OVERFLOW` (and `NULL_DEREF_CRASH` at line 2576)
- **`pr_relation`:** `COVERED_BY_OPEN_PR(#144)` *(PR `#144` replaces the `#ifndef XENON` body of `PrepForLoadSave` under `#ifdef VIBLIVION` with `std::string` path assembly, `MAX_PATH` checks in `PrepForLoadSave` and `OpenPendingSave`, and null-safe `SaveLeafName`. Tracked per policy because `#144` is unmerged; distinct from `S-52` in `Main.cpp`. Sibling sites `BuildSaveGameList:5783`, `ConvertPCSaveGames:7354`, and `Script::SaveGame:649` remain unfixed even with `#144`.)*

### Block 2: Defect Claim & Violated Engine Invariant
`TESSaveLoadGame::PrepForLoadSave` formats `BSUtilities::pPersonalPath + sLocalSavePath + asFileName + ".ess"` and up to 10 chained `".bak"` extensions (+40 bytes) into fixed `char[260]` stack buffers using unbounded `strcpy`, `strcat`, and `sprintf`. Neither `sLocalSavePath` (INI setting) nor console `save <name>` (`Script::SaveGame` parses up to 512 bytes) enforces that the combined path plus backup suffixes fits in 260 bytes, enabling deterministic `/GS` (`0xC0000409`) stack buffer overflows on `Oblivion64.exe` (`origin/main` `81c0ecd`). Additionally, overwriting an existing save (`apFile != nullptr`, `ACTION_SAVE`) executes `strcpy(sFileName, strrchr(apFile->pFileName, '\\') + 1)` without checking `strrchr` for `nullptr`.

### Block 3: Verbatim Primary & Multi-Hop Code Slices

#### 1. Unbounded `char[260]` writes and unchecked `strrchr + 1` in `PrepForLoadSave` (`src/TESShared/TESSaveLoadGame.cpp:2520-2590`, active `#ifndef XENON`)
```cpp
    char sbackupFileAndPath[260];
    char sFileAndPath[260];
    char sbackupFileAndPath2[260];
    char sTempName[260];
    if (apFile)
    {
        strcpy(sFileAndPath, apFile->pFileName);
    }
    else
    {
        if (!asFileName)
            GenerateSaveGameFileName(sTempName);
        else
            strcpy(sTempName, asFileName);
        sprintf(sFileAndPath, "%s%s%s.ess", BSUtilities::pPersonalPath, sLocalSavePath.uValue.str, sTempName);
        if (!aeAction)
        {
            char psavesDirectory[260];
            strcpy(psavesDirectory, BSUtilities::pPersonalPath);
            strcat(psavesDirectory, sLocalSavePath.uValue.str);
            CreateDirectoryA(psavesDirectory, 0);
            SInt32 isavegameBackupCount = iSaveGameBackupCount.uValue.i;
            if (Repro::IsRecoverySave(asFileName))
                isavegameBackupCount = 0;
            if (isavegameBackupCount > 10)
                isavegameBackupCount = 10;
            for (SInt32 iBackup = isavegameBackupCount - 1; iBackup >= 0; iBackup--)
            {
                strcpy(sbackupFileAndPath, BSUtilities::pPersonalPath);
                strcat(sbackupFileAndPath, sLocalSavePath.uValue.str);
                strcat(sbackupFileAndPath, sTempName);
                for (SInt32 i = 0; i < iBackup; i++)
                    strcat(sbackupFileAndPath, ".bak");
                strcpy(sbackupFileAndPath2, sbackupFileAndPath);
                strcat(sbackupFileAndPath2, ".bak");
                if (!iBackup)
                    strcpy(sbackupFileAndPath, sFileAndPath);
                if (FileFinder::pFinder && FileFinder::pFinder->Exist(sbackupFileAndPath, 0, 0, 0xFFFFFFFF))
                {
                    DeleteSaveGame(sbackupFileAndPath2);
                #ifdef VIBLIVION_OBSE
    OBSEHooks::RenameGame(sbackupFileAndPath, sbackupFileAndPath2);
#endif
    rename(sbackupFileAndPath, sbackupFileAndPath2);
                }
            }
        }
    }

    switch (aeAction)
    {
    case 0:
        if (apFile)
        {
            char sFileName[260];
            strcpy(sFileName, strrchr(apFile->pFileName, '\\') + 1);
            UInt32 ilength = strlen(sFileName);
            if (ilength > 4)
            {
                char* plastslash = &sFileName[ilength - 4];
                if (!_strnicmp(plastslash, ".ess", 4))
                    *plastslash = 0;
            }
            DeleteSavegame(apFile, 0);
            if (_strnicmp(sFileName, "Save ", 5) && !strstr(sFileName, "autosave"))
                return TESSaveLoadGame::PrepForLoadSave(0, sFileName, ACTION_SAVE);
            return TESSaveLoadGame::PrepForLoadSave(0, 0, ACTION_SAVE);
        }
        return new BSFile(sFileAndPath, NiFile::WRITE_ONLY, 0x20000, false);
```

#### 2. Console `save` caller passes up to 259-char (or overflowing 512-char) `szFilename` (`src/TESShared/TESScriptFunctions.cpp:635-657`)
```cpp
bool Script::SaveGame(SCRIPT_FUNCTION_ARGS)
{
    SInt32 iflag = 0;
    char szFilename[0x104];
    char pfilename[0x200];
    if (!ParseParameters(apParameters, apCompiledParams, auiOffset, apRefObject,
            apContainer, apScript, apScriptLocals, pfilename, &iflag))
        return false;
    lstrcpyA(szFilename, "");
    char* pext = strchr(pfilename, '.');
    if (pext)
    {
        *pext = 0;
        lstrcatA(szFilename, pfilename);
        lstrcatA(szFilename, ".ess");
        *pext = '.';
    }
    else
    {
        lstrcatA(szFilename, pfilename);
    }
    if (pSaveLoadGame->SaveGame(0, szFilename, iflag != 0))
```

#### 3. `BSUtilities::pPersonalPath` population (`src/Oblivion/Misc/Main.cpp:4818-4824`)
```cpp
        SHGetFolderPathA(0, CSIDL_PERSONAL, 0, 0, acPath);
        strcat(acPath, "\\My Games\\");
        CreateDirectoryA(acPath, 0);
        strcat(acPath, "Oblivion\\");
        CreateDirectoryA(acPath, 0);
        strcpy(BSUtilities::pPersonalPath, acPath);
```

### Block 4: Complete Sink / Caller / Lock Audit Matrix
| Hop Role | Symbol & `file:lines` | Clears / Guards State? | Exact Observation |
|---|---|---|---|
| Caller (console `save`) | `Script::SaveGame` (`TESScriptFunctions.cpp:635-656`) | `NO` | Parses up to 512 chars into `pfilename[0x200]`, copies unchecked into `szFilename[0x104]`, passes to `SaveGame(0, szFilename, ...)`. |
| Caller (console `load`) | `Script::LoadGame` (`TESScriptFunctions.cpp:985-1006`) | `NO` | Same unchecked `pfilename[0x200]` -> `szFilename[0x104]` -> `LoadGame(0, szFilename, ...)`. |
| Caller (UI Save) | `SaveMenu` (`SaveMenu.cpp:1109,1124,1207,1220`) | `NO` | Calls `SaveGame(0, 0, false)` -> `GenerateSaveGameFileName(sTempName)` (also unbounded `sprintf` on long player+cell names) or `SaveGame(pNode->m_item, 0, false)`. |
| Sink (`sprintf`/`strcat`) | `TESSaveLoadGame::PrepForLoadSave` (`TESSaveLoadGame.cpp:2534-2556`) | `NO` | Unbounded `sprintf` into `sFileAndPath[260]`; unbounded `strcat` of up to 10 `".bak"` (+40 bytes) into `sbackupFileAndPath[260]` and `sbackupFileAndPath2[260]`. |
| Sink (`strrchr + 1`) | `TESSaveLoadGame::PrepForLoadSave` (`TESSaveLoadGame.cpp:2576`) | `NO` | Dereferences `(char*)1` if `apFile->pFileName` lacks `'\\'`. |
| Open PR Fix | PR `#144` (`TESSaveLoadGame.cpp` diff lines 902–940, 2890–2997) | `YES` (in PR) | Replaces PC `PrepForLoadSave` with `std::string`, `MAX_PATH` bounds checks (including `backups * 4` / `.obse` / `.recovered`), and `SaveLeafName`. |

### Block 5: Step-by-Step Chronological Trigger Witness (`T0..Tk`)
- **T0:** Launch unmodified `Oblivion64.exe` (`81c0ecd`) on a normal Windows profile where `BSUtilities::pPersonalPath` + `sLocalSavePath` (`"Saves\\"`) is ~55 bytes (e.g., `C:\Users\player\Documents\My Games\Oblivion\Saves\`).
- **T1:** Open console and execute `save AAAA...AAAA` with a 215-character save name (fits inside `Script::SaveGame`'s `szFilename[260]`, so `Script::SaveGame` itself does not smash first).
- **T2:** `TESSaveLoadGame::SaveGame(0, szFilename, false)` calls `PrepForLoadSave(0, asFileName, ACTION_SAVE)` (`TESSaveLoadGame.cpp:928`).
- **T3:** `PrepForLoadSave` copies 215 bytes into `sTempName[260]` (`:2534`) and executes `sprintf(sFileAndPath, "%s%s%s.ess", ...)` (`:2535`), writing `55 + 215 + 4 + 1 = 275` bytes into `char sFileAndPath[260]`, overflowing 15 bytes past the buffer onto the stack frame.
- **T4:** If `iSaveGameBackupCount` is 10 (`Oblivion.ini`), `:2549-2555` writes up to `55 + 215 + 40 + 1 = 311` bytes into `sbackupFileAndPath2[260]`, smashing the `/GS` stack cookie and terminating with `0xC0000409` (`STATUS_STACK_BUFFER_OVERRUN`) upon function return.

### Block 6: Sibling & Ripple-Surface Inventory
- **Horizontal Siblings (in `TESSaveLoadGame.cpp` AU-1A-1b):**
  - `TESSaveLoadGame::GenerateSaveGameFileName` (`:4851, 4865`) — fixed by PR `#144` (`snprintf` + bounds check).
  - `TESSaveLoadGame::BuildSaveGameList` (`:5773-5783`) — `lstrcpyA`/`lstrcatA`/`sprintf` into `char[260]`, **STILL UNFIXED even in PR `#144`**.
  - `TESSaveLoadGame::ConvertPCSaveGames` (`:7354`) — `sprintf(acDest, ...)` into `char[260]`, **STILL UNFIXED even in PR `#144`**.
- **Sink Call-Site Siblings (outside `TESSaveLoadGame.cpp`):**
  - `Script::SaveGame` (`TESScriptFunctions.cpp:649`) and `Script::LoadGame` (`TESScriptFunctions.cpp:999`) copy `pfilename[0x200]` into `szFilename[0x104]` via `lstrcatA` — **STILL UNFIXED even in PR `#144`**.
  - `Main.cpp:4818-4830` (`BSUtilities::pPersonalPath` init) — tracked in `S-52`.

### Block 7: Best Counter-Arguments & Open Uncertainties for Stage-3 Review
- **PR `#144` coverage:** PR `#144` completely fixes `PrepForLoadSave` (`lines 2520-2589`) under `#ifdef VIBLIVION` (and `GenerateSaveGameFileName`). Per audit policy, `COVERED_BY_OPEN_PR(#144)` survives to Stage 3 for tracking until `#144` merges.
- **Line 2576 (`strrchr + 1`):** Under `bUseMyGamesDirectory=1` (default), `pPersonalPath` ends with `'\\'`; even under `bUseMyGamesDirectory=0`, `pPersonalPath` is `".\\"` and `sLocalSavePath` defaults to `"Saves\\"`, so `apFile->pFileName` only lacks `'\\'` if an INI overrides `sLocalSavePath` using forward slashes (or empty string with no backslash). The `char[260]` stack overflow at `:2535, :2549-2555` needs no INI edit at all.

---

## EVIDENCE_PACKET: PKT-au1a1a-03

### Block 1: Header & Deduplication Metadata
- **Packet ID:** `PKT-au1a1a-03`
- **Merged Stage-1 Leads:** `["AU-1A-1a-L03"]`
- **Playbook Rule & Axes:** `PB-004` (`BUFFER_ARITHMETIC`, `SAVELOAD_SYMMETRY`, `MOD_LIMITS`)
- **Primary Location & Symbol:** `src/TESShared/TESSaveLoadGame.cpp:1018-1033` (`TESSaveLoadGame::SaveGame`) and sibling `:5873-5908` (`TESSaveLoadGame::UnloadForm`)
- **Impact Class:** `HEAP_STACK_OVERFLOW` & `SAVE_CORRUPTION`
- **`pr_relation`:** `OVERLAPS_OPEN_PR(#144)_STILL_PRESENT` *(Both PR `#71` and PR `#144` edit `TESSaveLoadGame::SaveGame`, but neither touches lines 1018–1033 or `UnloadForm:5873-5908`. Distinct from `S-1`, which tracks wraparound inside `ExtraDataList::GetSaveSize()` itself; this defect overflows even when `GetSaveSize()` returns an unwrapped `UInt16` in `[65492..65535]`.)*

### Block 2: Defect Claim & Violated Engine Invariant
Every saved or unloaded form's per-form heap slab (`CreateBuffer(isize)`) and `.ess` record size header (`LoadFormHeader::iSize`) must accommodate the exact sum `pform->GetSaveSize(flags) + GetInitialDataSaveSize(pform, flags)`. Both `TESSaveLoadGame::SaveGame` (`:1018-1019`) and `TESSaveLoadGame::UnloadForm` (`:5873-5874`) perform this addition in 16-bit `UInt16` precision with zero overflow check. Whenever `pform->GetSaveSize(flags)` is in `[0xFFD4..0xFFFF]` (65,492..65,535 bytes — completely valid and unwrapped on its own) and `GetInitialDataSaveSize` returns up to `0x2C` (44) bytes (`0x24` created ref, `0x2C` moved ref, `0x1C` repositioned ref, `4`/`6` cell), `isize` wraps modulo 65,536 to `[0..43]`. Wrapping to `0` silently drops the form's saved data; wrapping to `1..43` allocates a 1..43 byte heap slab via `CreateBuffer(isize)` and immediately overwrites ~64 KB past the end of the heap allocation during `SaveInitialData` + `pform->SaveGame` (deterministic `0xC0000005` under `--guard-heap 1`) while writing a corrupt truncated `isize` into the `.ess` file.

### Block 3: Verbatim Primary & Multi-Hop Code Slices

#### 1. Unchecked `UInt16` addition & undersized `CreateBuffer` in `TESSaveLoadGame::SaveGame` (`src/TESShared/TESSaveLoadGame.cpp:1017-1035`)
```cpp
            m_pCurrentlySavingFormHeader = &header;
            UInt16 isize = pform->GetSaveSize(header.iFlags);
            isize += GetInitialDataSaveSize(pform, header.iFlags);
#ifdef XENON
            WriteFileEndian(pNewFile, &isize, 2, 2);
#else
            WriteFile(pNewFile, &isize, 2);
#endif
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
            this->m_pCurrentlySavingFormHeader = 0;
```

#### 2. `GetInitialDataSaveSize` returns up to `0x2C` (44) bytes (`src/TESShared/TESSaveLoadGame.cpp:3272-3292`)
```cpp
UInt16 TESSaveLoadGame::GetInitialDataSaveSize(TESForm* apForm, UInt32 aiFlags)
{
    if (!dynamic_cast<TESObjectREFR*>(apForm))
    {
        if (dynamic_cast<TESObjectCELL*>(apForm))
        {
            if (aiFlags & 0x4000000)
                return 4;
            return (aiFlags & 0x2000000) ? 6 : 0;
        }
    }
    else
    {
        if (aiFlags & 2)
            return 0x24;
        if (aiFlags & 0xC)
            return (aiFlags & 0x80000000) ? (UInt16)0x2C : (UInt16)0x1C;
        if (aiFlags & 0x800000)
            return 4;
    }
    return 0;
}
```

#### 3. Identical twin bug (`RIP-002`) in `TESSaveLoadGame::UnloadForm` (`src/TESShared/TESSaveLoadGame.cpp:5872-5910`)
```cpp
    SetCurrentlySavingFormHeader(&saveFormHeader);
    UInt16 isize = apForm->GetSaveSize(iflags);
    isize += GetInitialDataSaveSize(apForm, iflags);
    bufferHeader.iSize = isize;
    if (iflags & 0x80000002)
    {
        TESObjectREFR* pref = dynamic_cast<TESObjectREFR*>(apForm);
        if (pref)
        {
            TESObjectCELL* pParentCell = pref->GetParentCell();
            if (pParentCell && pParentCell->GetInterior())
            {
                m_pInteriorCellMap->AddReference(pParentCell->GetFormID(), pref->GetFormID());
            }
            else
            {
                UInt32 uiFormID = pref->GetFormID();
                UInt32 uiWorldID = pref->GetWorldSpace()->GetFormID();
                m_pExteriorCellMap->AddReference(uiWorldID, uiFormID, pref->GetLocationOnReference());
            }
            if (iflags & 0x80000000)
                m_MovedReferencesList.AddHead(pref->GetFormID());
        }
        TESObjectCELL* pcell = dynamic_cast<TESObjectCELL*>(apForm);
        if (pcell && (iflags & 4))
        {
            UInt32 uiCellID = pcell->GetFormID();
            UInt32 uiWorldID = pcell->GetWorldSpace()->GetFormID();
            SInt32 iY = pcell->GetDataY();
            m_pCreatedExteriorCells->AddCell(uiWorldID, uiCellID, pcell->GetDataX(), iY);
        }
    }
    UInt8* pBuffer = (UInt8*)CreateBuffer(isize + 4);
    pSaveLoadGame->SaveGameData(&bufferHeader, 4);
    SaveInitialData(apForm, iflags);
    apForm->SaveGame(iflags);
    if (pBuffer + 4 + isize != m_pBuffer)
        MessageHandler::pHandler->Assert("SaveGame() call did not properly fill buffer.");
```

### Block 4: Complete Sink / Caller / Lock Audit Matrix
| Hop Role | Symbol & `file:lines` | Clears / Guards State? | Exact Observation |
|---|---|---|---|
| Caller / Primary Sink | `TESSaveLoadGame::SaveGame` (`TESSaveLoadGame.cpp:1018-1033`) | `NO` | Adds `UInt16` `GetSaveSize` + `GetInitialDataSaveSize` without widening to `UInt32`; allocates wrapped `isize`, then overwrites ~64 KB past heap slab. |
| Twin Sink (AU-1A-1b) | `TESSaveLoadGame::UnloadForm` (`TESSaveLoadGame.cpp:5873-5908`) | `NO` | Identical `UInt16` wrap before `CreateBuffer(isize + 4)`; triggers during normal cell eviction / `pcb` without even saving! |
| Helper | `TESSaveLoadGame::GetInitialDataSaveSize` (`TESSaveLoadGame.cpp:3272-3292`) | `NO` | Returns `0x2C` (moved ref), `0x24` (created ref), `0x1C` (ref pos change), `6`/`4` (cell/Oblivion flag). |
| Write Sink | `TESSaveLoadGame::SaveGameData` (`TESSaveLoadGame.cpp:540-546`) | `NO` | Raw `memcpy(m_pBuffer, apData, aiSize); AdvanceBuffer(aiSize);` with zero slab-end bounds check. |

### Block 5: Step-by-Step Chronological Trigger Witness (`T0..Tk`)
- **T0:** Spawn a created container/actor (`player.placeatme`, `flags & 2`, so `GetInitialDataSaveSize == 0x24` = 36 bytes) or move an existing container/actor across cells (`flags & 0x8000000C`, so `GetInitialDataSaveSize == 0x2C` = 44 bytes).
- **T1:** Populate the reference's inventory/extra-data (e.g., via `additem` of distinct forms/enchanted items) so that `pform->GetSaveSize(flags)` returns an **exact, unwrapped** `UInt16` value of `65,510` (`0xFFE6`).
- **T2:** Run `save test` (or leave the cell and run `pcb` to trigger `UnloadForm`).
- **T3:** `TESSaveLoadGame::SaveGame` (`:1018-1019`) computes `UInt16 isize = 0xFFE6; isize += 0x24;` -> wraps modulo 65,536 to **`isize = 0x000A` (10 bytes)**!
- **T4:** Line 1023 writes `10` as the record length to `.ess`. Line 1027 calls `CreateBuffer(10)`, allocating a 10-byte heap block.
- **T5:** Line 1028 (`SaveInitialData`) immediately writes 36 bytes into the 10-byte heap block, and line 1029 (`pform->SaveGame`) writes 65,510 more bytes past it — causing an immediate `0xC0000005` heap buffer overflow under `--guard-heap 1` (or silent heap corruption + truncated `.ess` record in release builds).

### Block 6: Sibling & Ripple-Surface Inventory
- **Horizontal Siblings:** `TESSaveLoadGame::UnloadForm` (`TESSaveLoadGame.cpp:5873-5908`, `RIP-002` in AU-1A-1b) has the exact same `UInt16` wraparound and heap overflow.
- **Related Tracked Candidates:** `S-1` (`AU-1C-1b / PKT-extradata-03`) tracks `UInt16` wraparound inside `ExtraDataList::GetSaveSize()`. Fixing `S-1` alone leaves `TESSaveLoadGame::SaveGame:1018-1019` and `UnloadForm:5873-5874` vulnerable for all forms whose unwrapped `GetSaveSize()` falls in `[65492..65535]`.

### Block 7: Best Counter-Arguments & Open Uncertainties for Stage-3 Review
- **On-disk `.ess` format constraint:** `LoadFormHeader::iSize` on disk is a 2-byte `UInt16` (Retail `.ess` binary format). Fixing the heap overflow requires widening the sum to `UInt32` and either cleanly refusing/reporting the save failure (analogous to PR `#71`'s `ReportSaveLimit` for `> 65,535` globals) or extending the versioned save header rather than writing ~64 KB into a 10-byte heap buffer.
- **Reachability:** Any container/actor with ~1,500–3,000 distinct inventory item stacks or script/extra-data entries hits `GetSaveSize() ~ 65,500` bytes; exact targeting of the 36–44 byte wrap window is trivial via `additem` in a `@repro` script.

---

## EVIDENCE_PACKET: PKT-au1a1a-04

### Block 1: Header & Deduplication Metadata
- **Packet ID:** `PKT-au1a1a-04`
- **Merged Stage-1 Leads:** `["AU-1A-1a-L04"]`
- **Playbook Rule & Axes:** `PB-003` (`SAVELOAD_SYMMETRY`)
- **Primary Location & Symbol:** `src/TESShared/TESSaveLoadGame.cpp:2315-2357` (`TESSaveLoadGame::LoadCreatedBaseObjects`)
- **Impact Class:** `SAVE_CORRUPTION`
- **`pr_relation`:** `OVERLAPS_OPEN_PR(#71)_STILL_PRESENT` *(PR `#71` modifies `LoadCreatedBaseObjects` to set `pfile->SetCompileIndex(PluginFormID::Created)` and call `pform->ClearFiles()`, but leaves line 2356 `else pfile->SetOffset(formData.length + ioffset);` completely unchanged. Not tracked in `G-*` or `S-*`.)*

### Block 2: Defect Claim & Violated Engine Invariant
`TESSaveLoadGame::LoadCreatedBaseObjects` iterates `icount` serialized `FORM` records (`sizeof(FORM) == 0x14` bytes header followed by `formData.length` payload bytes) directly from `apFile`. When `!pDataHandler->IsFormIDCreated(formData.iFormID)`, the `else` branch must position `apFile` at the exact start of the next record (`ioffset + sizeof(FORM) + formData.length`). Instead, line 2356 calls `pfile->SetOffset(formData.length + ioffset)`, which has a **compound defect**: (1) it omits `+ sizeof(FORM)` (`0x14`), seeking 20 bytes early into the tail of the skipped record's payload; and (2) `TESFile::SetOffset` is not a raw stream seek — it immediately invokes `GetTESForm()`, which calls `ReadFormHeader()` (+20 bytes, parsing the skipped record's last 20 bytes as a bogus `FORM` header) AND `ReadChunkHeader()` (+6 bytes, advancing `apFile` **6 bytes past** the start of the next record's header, or invoking `DecompressCurrentForm()` on bogus payload bytes if bit `0x40000` is set in the tail bytes), permanently desynchronizing `apFile` for the rest of `LoadCreatedBaseObjects` and `LoadGame`.

### Block 3: Verbatim Primary & Multi-Hop Code Slices

#### 1. Broken skip offset in `TESSaveLoadGame::LoadCreatedBaseObjects` (`src/TESShared/TESSaveLoadGame.cpp:2302-2361`)
```cpp
void TESSaveLoadGame::LoadCreatedBaseObjects(BSFile* apFile)
{
    m_CreatedBaseObjectsList.RemoveAll();
    UInt32 icount;
#ifdef XENON
    ReadFileEndian(apFile, &icount, 4, 4);
#else
    ReadFile(apFile, &icount, 4);
#endif
    if (!icount)
        return;
    SetLoadingCreatedBaseObjects(true);
    TESFile* pfile = new TESFile(0, 0, (NiFile::OpenMode)0);
    pfile->SetFile(apFile);
    for (UInt32 i = 0; i < icount; i++)
    {
        UInt32 ioffset = apFile->Tell();
        FORM formData;
        ReadFile(apFile, &formData, sizeof(formData));
        pfile->SetOffset(ioffset);
#ifdef XENON
        EndianConvert(&formData, sizeof(formData), 4);
#endif
        if (pDataHandler->IsFormIDCreated(formData.iFormID))
        {
            UInt32 uiFormID = formData.iFormID;
            ClearFormID(uiFormID);
            bool breset = pDataHandler->GetSaveLoad();
            pDataHandler->SetSaveLoad(true);
            pDataHandler->ConstructObject(pfile, 0);
            pDataHandler->SetSaveLoad(breset);
            UInt32 ilength = apFile->Tell() - ioffset;
            TESForm* pform = TESForm::GetFormByNumericID(formData.iFormID);
            if (pform)
            {
                BSSimpleList<TESFile*>* pMods = pform->GetFileList();
                if (pMods)
                    pMods->RemoveAll();
                pform->InitItem();
                AddCreatedBaseObject(pform);
                if (m_pSaveLoadStats)
                {
                    LoadFormHeader header;
                    header.cFormType = pform->GetFormType();
                    header.iFormID = pform->GetFormID();
                    header.iSize = (UInt16)ilength;
                    header.iFlags = 0;
                    m_pSaveLoadStats->AddStats(&header);
                }
            }
            else
                Warning("Could not construct created base object with form ID %08X", formData.iFormID);
        }
        else
            pfile->SetOffset(formData.length + ioffset);
    }
    pfile->SetFile(0);
    delete pfile;
    SetLoadingCreatedBaseObjects(false);
}
```

#### 2. `FORM` header definition confirming `length` excludes the 20-byte header (`src/TESShared/TESForm.h:64-71`)
```cpp
struct FORM
{
    UInt32 form;            // 00. Name src: OR PDB
    UInt32 length;          // 04 size of the data after the header. Name src: OR PDB
    UInt32 flags;           // 08. Name src: OR PDB
    UInt32 iFormID;         // 0C. Name src: OR PDB
    UInt32 iVersionControl; // 10. Name src: OR PDB
};
```

#### 3. `TESFile::SetOffset`, `GetTESForm`, and `ReadChunkHeader` advance `m_pFile` by `20 + 6` bytes (`src/TESShared/TESFile.cpp:1321-1363, 945-961`)
```cpp
// src/TESShared/TESFile.cpp:1321-1363
bool TESFile::SetOffset(UInt32 newoffset)
{
    FreeDecompressedBuffer();
    m_fileoffset = newoffset;
    if ((UInt32)newoffset >= m_filesize)
    {
        memset(&m_currentform, 0, sizeof(FORM));
        return false;
    }
    m_pFile->Seek((UInt32)newoffset, NiFile::ms_iSeekSet);
    this->m_fileoffset = m_pFile->Tell();
    if (this->m_fileoffset == 0xFFFFFFFF)
    {
        ...
        return false;
    }
    m_formoffset = 0;
    m_chunkoffset = 0;
    memset(&m_currentform, 0, sizeof(FORM));
    GetTESForm();
    return true;
}

ENUM_FORM_ID TESFile::GetTESForm()
{
    if (!m_currentform.form)
    {
        if (!ReadFormHeader())
            return NO_FORM;
        m_currentchunkID = NO_CHUNK;
        m_actualChunkSize = 0;
        ReadChunkHeader();
    }
    return TESForm::GetFormTypeFromFormString(m_currentform.form);
}
```
```cpp
// src/TESShared/TESFile.cpp:945-961
bool TESFile::ReadChunkHeader()
{
    CHUNK tempchunk;
    memset(&tempchunk, 0, sizeof(tempchunk));
    if (!IsCurrentFormCompressed())
    {
        if (!TESFile_ReadRaw(m_pFile, &tempchunk, sizeof(tempchunk)))
        {
            ClearCurrentChunk();
            return false;
        }
    }
    else
    {
        UInt32 ichunkoffset = m_formoffset;
        if (!pDecompressedFormBuffer)
            DecompressCurrentForm();
```

#### 4. `IsFormIDCreated` rejects pre-1.2.0416 created FormIDs (`src/TESShared/TESDataHandler.cpp:393, 1654-1657`)
```cpp
// src/TESShared/TESDataHandler.cpp:393
    // 1.0 - 1.2.0214 created ids still carry the save's compile index; 1.2.0416 moved them to 0xFF.
```
```cpp
// src/TESShared/TESDataHandler.cpp:1654-1657
bool TESDataHandler::IsFormIDCreated(UInt32 aiFormID)
{
    return aiFormID >= 0xFF000000;
}
```

### Block 4: Complete Sink / Caller / Lock Audit Matrix
| Hop Role | Symbol & `file:lines` | Clears / Guards State? | Exact Observation |
|---|---|---|---|
| Caller | `TESSaveLoadGame::LoadGlobalData` (`TESSaveLoadGame.cpp:7490+`) | `NO` | Calls `LoadCreatedBaseObjects(apFile)` directly on the open `.ess` stream before loading subsequent global blocks and form records. |
| Primary Sink | `TESSaveLoadGame::LoadCreatedBaseObjects` (`TESSaveLoadGame.cpp:2356`) | `NO` | Calls `pfile->SetOffset(formData.length + ioffset)` instead of `apFile->Seek(ioffset + sizeof(FORM) + formData.length, NiFile::ms_iSeekSet)`. |
| Callee | `TESFile::SetOffset` -> `GetTESForm` (`TESFile.cpp:1321-1363`) | `NO` | Seeks to `ioffset + formData.length`, then reads 20 bytes (`ReadFormHeader`) + 6 bytes (`ReadChunkHeader`), leaving `apFile` at `ioffset + formData.length + 26` (6 bytes past the next record start) or invoking `DecompressCurrentForm()` on arbitrary payload bytes. |
| Writer Guard | `TESSaveLoadGame::AddCreatedBaseObject` (`TESSaveLoadGame.cpp:4362-4378`) | `YES` (1.2.0416 only) | Rejects `< 0xFF000000` on save creation in 1.2.0416, but pre-1.2.0416 Retail saves (`< 0xFF000000` compile-indexed created forms) and modded/edited `.ess` saves legitimately contain non-`0xFF` IDs in this section. |

### Block 5: Step-by-Step Chronological Trigger Witness (`T0..Tk`)
- **T0:** Load a pre-1.2.0416 `.ess` save containing a created potion/spell/enchanted item (whose `iFormID` has compile index `< 0xFF` instead of `0xFF`), or a sandbox `.ess` whose created-base-objects section has a record with `iFormID = 0x01000800` (`!IsFormIDCreated`) followed by subsequent records/global blocks.
- **T1:** `LoadCreatedBaseObjects(apFile)` captures `ioffset = apFile->Tell()` (`:2317`) and reads the 20-byte `FORM` header (`:2319`). The next record/section starts at `ioffset + 20 + formData.length`.
- **T2:** `pDataHandler->IsFormIDCreated(formData.iFormID)` (`:2325`) returns `false` (`0x01000800 < 0xFF000000`).
- **T3:** Line 2356 calls `pfile->SetOffset(formData.length + ioffset)`. `TESFile::SetOffset` seeks `apFile` to `ioffset + formData.length`, then `GetTESForm()` reads 20 payload bytes as `m_currentform` and 6 bytes of the NEXT record's header as `tempchunk`.
- **T4:** `apFile` is now misaligned by +6 bytes (or crashed inside `DecompressCurrentForm()` if the bogus `flags` had bit `0x40000`). Every remaining created base object and all subsequent global blocks (`LoadGlobalData` -> `LoadGame`) read misaligned garbage, corrupting or crashing the load.

### Block 6: Sibling & Ripple-Surface Inventory
- **Horizontal Siblings:** `SaveCreatedBaseObjects` (`TESSaveLoadGame.cpp:2220-2295`) writes raw `TESForm::pFormBuffer` (`sizeof(FORM) + length` bytes per record). No other function in `TESSaveLoadGame.cpp` uses `TESFile::SetOffset` to skip records on a `.ess` stream.
- **Sink Call-Site Siblings:** `TESFile::SetOffset` is used elsewhere on `.esm`/`.esp` files (e.g., `FindInFileFast`) where callers intentionally seek to a known `FORM` header offset and expect `GetTESForm()` to prime `m_currentform` and `m_currentchunkID`.

### Block 7: Best Counter-Arguments & Open Uncertainties for Stage-3 Review
- **Modern 1.2.0416 save reachability:** Saves produced exclusively by `Oblivion` v1.2.0416 / `Oblivion64.exe` pass `AddCreatedBaseObject` which enforces `IsFormIDCreated(formID)` (`>= 0xFF000000`). Thus line 2356 is only reached on legacy Retail v1.0–1.2.0214 saves (where created IDs used the active compile index) or externally edited/corrupted `.ess` files. However, the `else` branch exists specifically to handle non-created IDs cleanly and instead deterministically corrupts the stream position by +6 bytes (or invokes zlib on arbitrary data).

---

## EVIDENCE_PACKET: PKT-au1a1a-05

### Block 1: Header & Deduplication Metadata
- **Packet ID:** `PKT-au1a1a-05`
- **Merged Stage-1 Leads:** `["AU-1A-1a-L06"]`
- **Playbook Rule & Axes:** `PB-004` (`BUFFER_ARITHMETIC`)
- **Primary Location & Symbol:** `src/TESShared/TESSaveLoadGame.cpp:3068-3123` (`TESSaveLoadGame::RetrieveSaveGameData`)
- **Impact Class:** `HEAP_STACK_OVERFLOW` (deterministic `0xC0000005` / `0xC0000409` stack smash on opening Load/Save menu)
- **`pr_relation`:** `OVERLAPS_OPEN_PR(#144)_STILL_PRESENT` *(PR `#144` patches lines 3071–3072 to use `SaveLeafName(apFile->pFileName)`, fixing the `strrchr + 1` null deref, but leaves the catastrophic negative-length `strncpy(acLevel, pcPrevious, iLevelLength)` and OOB `acLevel[iLevelLength] = 0` at lines 3098–3108 completely unfixed! Not tracked in `G-*` or `S-*`.)*

### Block 2: Defect Claim & Violated Engine Invariant
`TESSaveLoadGame::RetrieveSaveGameData` parses any `.ess` filename in the `Saves\` directory starting with `"Save "` and containing `"-"`, `"Playing Time"`, and at least two commas (invoked automatically for every save file when opening `LoadgameMenu` or `SaveMenu`). In the `apLevel` branch (`:3101-3107`), `pcPrevious` is incremented by 2 and then advanced forward until `' '` with **no check that `pcPrevious <= pcLast`**. Whenever the substring between the second-to-last comma (`pcPrevious`) and last comma (`pcLast`) lacks a space after `pcPrevious + 2` (or has `< 2` chars, e.g., `Save 1 - X, Y,Playing Time.ess`), `pcPrevious` walks past `pcLast`, producing a **negative `int iLevelLength = pcLast - pcPrevious`**. Passing a negative `int` to `strncpy(acLevel, pcPrevious, (size_t)iLevelLength)` wraps the length to `~0xFFFFFFFFFFFFFFFF` (18 exabytes), zero-filling past the stack frame until an immediate `0xC0000005` AV (and `acLevel[iLevelLength] = 0` writes before `acLevel`).

### Block 3: Verbatim Primary & Multi-Hop Code Slices

#### 1. Unbounded `pcPrevious` scan & negative `strncpy` in `RetrieveSaveGameData` (`src/TESShared/TESSaveLoadGame.cpp:3068-3123`)
```cpp
bool TESSaveLoadGame::RetrieveSaveGameData(BSFile* apFile, UInt32* apSaveGameNumber, char* apLevel, char* apTotalPlayingTime)
{
    char acNumber[260];
    char acLevel[260];
    const char* pcSlash = strrchr(apFile->pFileName, '\\');
    const char* pfileName = pcSlash + 1;
    const char* pplayingTime = strstr(pfileName, "Playing Time");
    const char* pfileNameDash = strstr(pfileName, "-");
    if (!pplayingTime || !pfileNameDash || strncmp(pfileName, "Save ", 5))
        return false;

    if (apSaveGameNumber)
    {
        int iLength = pfileNameDash - pfileName - 5;
        strncpy(acNumber, pfileName + 5, iLength);
        acNumber[iLength] = 0;
        *apSaveGameNumber = atoi(acNumber);
    }
    if (apLevel || apTotalPlayingTime)
    {
        const char* pcLast = 0;
        const char* pcPrevious = 0;
        const char* pcomma = strstr(pfileName + 1, ",");
        while (pcomma)
        {
            pcPrevious = pcLast;
            pcLast = pcomma;
            pcomma = strstr(pcLast + 1, ",");
        }
        if (!pcPrevious || !pcLast)
            return false;
        if (apLevel)
        {
            pcPrevious += 2;
            UInt32 uiLength = strlen(pfileName);
            while (*pcPrevious != ' ' && pcPrevious < pfileName + uiLength)
                pcPrevious++;
            int iLevelLength = pcLast - pcPrevious;
            strncpy(acLevel, pcPrevious, iLevelLength);
            acLevel[iLevelLength] = 0;
            sprintf(apLevel, "%s%s", sMenuDisplayLevelString.uValue.str, acLevel);
        }
        if (apTotalPlayingTime)
        {
            strcpy(apTotalPlayingTime, pplayingTime + 13);
            char* pess = strstr(apTotalPlayingTime, ".ess");
            if (pess)
                *pess = 0;
            for (UInt32 i = 0; i < strlen(apTotalPlayingTime); i++)
            {
                if (apTotalPlayingTime[i] == '.')
                    apTotalPlayingTime[i] = ':';
            }
        }
    }
    return true;
}
```

#### 2. Callers in `GetSaveGameDisplayData`, `LoadgameMenu::AddSaveGame`, and `SaveMenu::AddSaveGame` (`src/TESShared/TESSaveLoadGame.cpp:2920-2928`, `src/Oblivion/Interface/Menus/LoadMenu.cpp:422-441`, `src/Oblivion/Interface/Menus/SaveMenu.cpp:929-949`)
```cpp
// src/TESShared/TESSaveLoadGame.cpp:2920-2928
void TESSaveLoadGame::GetSaveGameDisplayData(BSFile* apFile, UInt32* apSaveGameNumber, char* apFileName,
    char* apLevel, char* apTotalPlayingTime)
{
    if (apFileName)
        *apFileName = 0;
    if (RetrieveSaveGameData(apFile, apSaveGameNumber, apLevel, apTotalPlayingTime))
        return;
    GetSaveGameData(apFile, apSaveGameNumber, 0, apLevel, 0, 0, 0, apTotalPlayingTime, 0, false);
```
```cpp
// src/Oblivion/Interface/Menus/LoadMenu.cpp:422-440
Tile* LoadgameMenu::AddSaveGame(char* apName, SInt32 aiIndex, BSFile* apFile, SInt32 saves)
{
    char sLevel[0x100];
    char sTotalTimePlayed[0x100];
    char sFileName[0x100];
    UInt32 isaveGameNumber;
    ...
    if (apFile)
    {
        pSaveLoadGame->GetSaveGameDisplayData(apFile, &isaveGameNumber, sFileName, sLevel, sTotalTimePlayed);
```
```cpp
// src/Oblivion/Interface/Menus/SaveMenu.cpp:929-948
void SaveMenu::AddSaveGame(char* apName, SInt32 aiIndex, BSFile* apFile, SInt32 saves)
{
    char sLevel[0x100];
    char sTotalTimePlayed[0x100];
    char sFileName[0x100];
    ...
    if (apFile)
    {
        UInt32 isavegameNumber;
        pSaveLoadGame->GetSaveGameDisplayData(apFile, &isavegameNumber, sFileName, sLevel, sTotalTimePlayed);
```

### Block 4: Complete Sink / Caller / Lock Audit Matrix
| Hop Role | Symbol & `file:lines` | Clears / Guards State? | Exact Observation |
|---|---|---|---|
| Entry (Menu) | `LoadgameMenu::Create` -> `AddSaveGame` (`LoadMenu.cpp:397, 439`) | `NO` | Enumerates every non-empty `*.ess` in `Saves\` via `BuildSaveGameList()` and passes non-null `sLevel[0x100]`, `sTotalTimePlayed[0x100]`. |
| Entry (Menu) | `SaveMenu::Create` -> `AddSaveGame` (`SaveMenu.cpp:1059, 947`) | `NO` | Same: enumerates every `*.ess` in `Saves\` and calls `GetSaveGameDisplayData`. |
| Middle Hop | `TESSaveLoadGame::GetSaveGameDisplayData` (`TESSaveLoadGame.cpp:2925`) | `NO` | Immediately invokes `RetrieveSaveGameData` before reading any file header. |
| Primary Sink | `TESSaveLoadGame::RetrieveSaveGameData` (`TESSaveLoadGame.cpp:3101-3107`) | `NO` | `pcPrevious += 2` and `while (*pcPrevious != ' ' ...)` are not bounded by `pcLast`; `iLevelLength = pcLast - pcPrevious` goes negative -> `strncpy(..., ~SIZE_MAX)` smashes the entire stack. |
| Secondary Sink | `TESSaveLoadGame::RetrieveSaveGameData` (`TESSaveLoadGame.cpp:3071-3072`) | `YES` in PR `#144` / `NO` on `main` | `strrchr(apFile->pFileName, '\\') + 1` dereferences `(char*)1` if no `'\\'`. |

### Block 5: Step-by-Step Chronological Trigger Witness (`T0..Tk`)
- **T0:** A non-empty `.ess` file exists in `Documents\My Games\Oblivion\Saves\` named `Save 1 - Hero - Test, Level1, Playing Time 00.01.00.ess` (or created via console `save "Save 1 - A, B,Playing Time"` — no space inside `, Level1,` or a player/location name containing commas after `Playing Time`, e.g., a console-named save or renamed save file).
- **T1:** The player opens the Load Game or Save Game menu (`LoadgameMenu::Create` at `LoadMenu.cpp:387-397`).
- **T2:** `BuildSaveGameList()` (`TESSaveLoadGame.cpp:5776-5786`) finds the non-empty `.ess` file and inserts it into `m_pSaveGameList`.
- **T3:** `LoadgameMenu::AddSaveGame` (`LoadMenu.cpp:439`) calls `GetSaveGameDisplayData` -> `RetrieveSaveGameData` (`TESSaveLoadGame.cpp:3068`).
- **T4:** `pfileName` starts with `"Save "` and contains `"-"` and `"Playing Time"`. The comma loop sets `pcPrevious` to `", Level1, ..."` and `pcLast` to `", Playing Time..."`.
- **T5:** At `:3101-3104`, `pcPrevious += 2` points to `'L'` of `"Level1,"`. There is no space before `pcLast`, so the `while (*pcPrevious != ' ' ...)` loop advances `pcPrevious` past `pcLast` to the space after `','` (`pcLast + 1`).
- **T6:** Line 3105 computes `int iLevelLength = pcLast - pcPrevious` = `-1`. Line 3106 calls `strncpy(acLevel, pcPrevious, (size_t)-1)` (`0xFFFFFFFFFFFFFFFF`), immediately smashing the entire thread stack until faulting with `0xC0000005`!

### Block 6: Sibling & Ripple-Surface Inventory
- **Horizontal Siblings:** Note two Stage-1 sub-claims in `RetrieveSaveGameData` that are **NOT** separately exploitable on `*.ess` files: (a) `pfileNameDash - pfileName - 5` (`:3078`) is always `>= 0` and `< 255` because `strncmp(pfileName, "Save ", 5) == 0` guarantees no `'-'` in bytes `0..4` and `BSFile::pFileName` is `char[260]`; (b) `pplayingTime + 13` (`:3112`) stays in-bounds for `*.ess` files from `BuildSaveGameList` because `".ess"` adds 4 bytes after `"Playing Time"` (`12 + 4 = 16 >= 13`). By contrast, the negative `iLevelLength` `strncpy` at `:3101-3107` is 100% deterministic and crashes on both `main` (`81c0ecd`) AND PR `#144`.
- **Sink Call-Site Siblings:** `GetNextSaveNumber` (`TESSaveLoadGame.cpp:2391`) calls `GetSaveGameDisplayData(pSave, &uiNumber, 0, 0, 0)` with `apLevel == nullptr`, so it skips `:3101-3107`; `LoadgameMenu` and `SaveMenu` pass non-null `sLevel`.

### Block 7: Best Counter-Arguments & Open Uncertainties for Stage-3 Review
- **Naturally generated save names:** `GenerateSaveGameFileName` writes `"Save %i - %s - %s, Level %i, Playing Time %02i.%02i.%02i"`, which puts `"Level "` (with a space) between the last two commas — EXCEPT if a player or mod cell/location name contains a comma, or if the player uses the console `save` command with a custom name, or renames a save file in `Saves\` (a routine user action in Oblivion). Notably, `save "Save 1 - X,Y,Playing Time"` works directly from the in-game console with zero external tools!

---

## EVIDENCE_PACKET: PKT-au1a1a-06

### Block 1: Header & Deduplication Metadata
- **Packet ID:** `PKT-au1a1a-06`
- **Merged Stage-1 Leads:** `["AU-1A-1a-L07"]`
- **Playbook Rule & Axes:** `PB-004` (`BUFFER_ARITHMETIC`, `SAVELOAD_SYMMETRY`)
- **Primary Location & Symbol:** `src/TESShared/TESSaveLoadGame.cpp:3736-3743` (`TESSaveLoadGame::GetNumericIDFromArray`) and inline sibling `:8652-8653` (`TESSaveLoadGame::PurgeSavedDataForLocation`)
- **Impact Class:** `HEAP_STACK_OVERFLOW` (4-byte heap buffer over-read; `0xC0000005` under `--guard-heap 1`)
- **`pr_relation`:** `COVERED_BY_OPEN_PR(#144)` *(PR `#144` replaces `GetNumericIDFromArray` with `ResolveSavedID(*m_pNumericIDArray, aiFormIDIndex)` using `index < ids.m_uiSize` and changes `PurgeSavedDataForLocation:8653` to call `GetNumericIDFromArray`. Tracked per policy because `#144` is unmerged. Not tracked in `G-*` or `S-*`.)*

### Block 2: Defect Claim & Violated Engine Invariant
`TESSaveLoadGame::GetNumericIDFromArray(UInt32 aiFormIDIndex)` checks `if (aiFormIDIndex > m_pNumericIDArray->m_uiSize) return 0;` instead of `>=`, creating an off-by-one 4-byte out-of-bounds read at `m_pBase[m_uiSize]` when `aiFormIDIndex == m_uiSize` (Bethesda fixed the identical off-by-one in sibling `GetWorldSpaceIDFromArray` at `:3583` for v1.2, but missed `GetNumericIDFromArray` and `PurgeSavedDataForLocation:8653`). Because `m_pNumericIDArray` is initialized with `(maxSize=100, growBy=50)` and `SetAtGrow` grows to `uiIndex + 50`, any save whose numeric ID array count is `100 + 50*k` (`100, 150, 200, ...`) has **zero allocation slack (`m_uiSize == m_uiMaxSize`)**, turning `m_pBase[m_uiSize]` into a true heap buffer over-read (and a deterministic `0xC0000005` page-fault under `--guard-heap 1`).

### Block 3: Verbatim Primary & Multi-Hop Code Slices

#### 1. Off-by-one `>` bound vs Bethesda's v1.2 `>=` fix in sibling (`src/TESShared/TESSaveLoadGame.cpp:3580-3589, 3736-3743`)
```cpp
// src/TESShared/TESSaveLoadGame.cpp:3580-3589
UInt32 TESSaveLoadGame::GetWorldSpaceIDFromArray(UInt16 aiWorldSpaceIDIndex)
{
    NiTLargeArray<UInt32>* pArray = m_pWorldSpaceIDArray;
#if OBLIVION_VERSION >= OBLIVION_1_2_0214
    if (aiWorldSpaceIDIndex >= pArray->m_uiSize)
#else
    if (aiWorldSpaceIDIndex > pArray->m_uiSize)  // 1.0/1.1 off-by-one bound, fixed in 1.2
#endif
        return 0;
    return pArray->m_pBase[aiWorldSpaceIDIndex];
}
```
```cpp
// src/TESShared/TESSaveLoadGame.cpp:3736-3743
UInt32 TESSaveLoadGame::GetNumericIDFromArray(UInt32 aiFormIDIndex)
{
    if (pDataHandler->IsFormIDCreated(aiFormIDIndex))
        return aiFormIDIndex;
    if (aiFormIDIndex > m_pNumericIDArray->m_uiSize)
        return 0;
    return m_pNumericIDArray->m_pBase[aiFormIDIndex];
}
```

#### 2. `m_pNumericIDArray` allocation (`100, 50`) and `LoadNumericIDArrays` (`src/TESShared/TESSaveLoadGame.cpp:8402-8403, 6331-6354`, `src/Gamebryo2.0/CORELIBS/NiMain/NiTLargeArray.inl:75-82`)
```cpp
// src/TESShared/TESSaveLoadGame.cpp:8402-8403
    m_pNumericIDArray = new NiTLargeArray<UInt32>(100, 50);
    m_pNumericIDArray->SetAtGrow(0, 0);
```
```cpp
// src/TESShared/TESSaveLoadGame.cpp:6331-6354
void TESSaveLoadGame::LoadNumericIDArrays(BSFile* apFile)
{
    char ptemp[260];
    UInt32 isize;
    UInt32 isize2;
    m_pNumericIDArray->RemoveAll();
    m_pWorldSpaceIDArray->RemoveAll();
#ifdef XENON
    ReadFileEndian(apFile, &isize, 4, 4);
#else
    ReadFile(apFile, &isize, 4);
#endif
    for (UInt32 i = 0; i < isize; i++)
    {
        UInt32 iformID;
#ifdef XENON
        ReadFileEndian(apFile, &iformID, 4, 4);
#else
        ReadFile(apFile, &iformID, 4);
#endif
        iformID = ConvertNumericID(iformID);
        m_pNumericIDArray->SetAtGrow(i, iformID);
    }
```
```cpp
// src/Gamebryo2.0/CORELIBS/NiMain/NiTLargeArray.inl:75-82
template <class T>
UInt32 NiTLargeArray<T>::SetAtGrow(UInt32 uiIndex, const T& element)
{
    if (uiIndex >= m_uiMaxSize)
        SetSize(uiIndex + m_uiGrowBy);
    SetAt(uiIndex, element);
    return uiIndex;
}
```

#### 3. Inline off-by-one duplicate in `PurgeSavedDataForLocation` (`src/TESShared/TESSaveLoadGame.cpp:8652-8654`)
```cpp
            if (!pDataHandler->IsFormIDCreated(ilocationID))
                ilocationID = ilocationID > m_pNumericIDArray->m_uiSize ? 0 : m_pNumericIDArray->m_pBase[ilocationID];
```

#### 4. Reachable unguarded call sites in `LoadGame` (`src/TESShared/TESSaveLoadGame.cpp:1554-1561, 1683-1694`)
```cpp
                    CreatedReferenceData createdData;
                    pSaveLoadGame->ReadFile(pNewFile, &createdData, 0x24);
                    createdData.iBoundID = GetNumericIDFromArray(createdData.iBoundID);
                    createdData.RefData.iLocationID = GetNumericIDFromArray(createdData.RefData.iLocationID);
```
```cpp
                ChangeData* pchange;
                if (!pform && (pchange = m_pChanges->GetChanges(header.iFormID)) != 0 && (pchange->GetFlags() & 0x80000000) && pchange->GetBuffer())
                {
                    MovedReferenceData movedData;
                    memcpy(&movedData, (UInt8*)pchange->GetBuffer() + 4, sizeof(movedData));
                    movedData.iOriginalLocationID = GetNumericIDFromArray(movedData.iOriginalLocationID);
                    movedData.RefData.iLocationID = GetNumericIDFromArray(movedData.RefData.iLocationID);
```

### Block 4: Complete Sink / Caller / Lock Audit Matrix
| Hop Role | Symbol & `file:lines` | Clears / Guards State? | Exact Observation |
|---|---|---|---|
| Init / Alloc | `TESSaveLoadGame::TESSaveLoadGame` (`:8402`) + `LoadNumericIDArrays` (`:6336-6353`) | `NO` | Allocates `m_pNumericIDArray` with `(100, 50)`; `RemoveAll()` keeps `m_uiMaxSize`. Any save with `isize == 100 + 50*k` fills `m_pBase` completely (`m_uiSize == m_uiMaxSize`). |
| Primary Sink | `TESSaveLoadGame::GetNumericIDFromArray` (`TESSaveLoadGame.cpp:3740-3742`) | `NO` | Checks `>` instead of `>=`; reads `m_pBase[m_uiSize]` (4 bytes past allocation end when `m_uiSize == m_uiMaxSize`). |
| Sibling Sink | `TESSaveLoadGame::PurgeSavedDataForLocation` (`TESSaveLoadGame.cpp:8653`) | `NO` | Identical inline `ilocationID > m_pNumericIDArray->m_uiSize` off-by-one. |
| Cross-Save Caller | `LoadGame` (`:1692-1693`) & `RevertCurrentChanges` (`:6506-6507`) | `NO` | Calls `GetNumericIDFromArray` with an index from the **outgoing** save's `ChangeData` buffer AFTER `LoadNumericIDArrays` has already overwritten `m_pNumericIDArray` with the **incoming** save's smaller table — can hit `index == incoming_m_uiSize` purely in vanilla gameplay! |
| Open PR Fix | PR `#144` (`TESSaveLoadGame.cpp` diff lines 1561–1566, 4184, 9286) | `YES` (in PR) | Uses `index < ids.m_uiSize` in `ResolveSavedID`, preserves `outgoingIDs` across `LoadGame`/`RevertCurrentChanges`, and delegates `:8653` to `GetNumericIDFromArray`. |

### Block 5: Step-by-Step Chronological Trigger Witness (`T0..Tk`)
- **T0 (Pure gameplay cross-save OR crafted `.ess`):** Save A has an unloaded moved reference whose `MovedReferenceData::iOriginalLocationID` (or `RefData.iLocationID`) is index `100` (valid in Save A, which has `>= 101` numeric IDs). Save B has exactly `isize == 100` numeric IDs (or a crafted `.ess` with `isize == 100` and a record referencing index `100`).
- **T1:** Load Save A, then load Save B (`TESSaveLoadGame::LoadGame`).
- **T2:** `LoadNumericIDArrays` (`:6336-6353`) loads `isize == 100` entries into `m_pNumericIDArray` (freshly allocated at `m_uiMaxSize = 100`, or `100 + 50*k` matching the high-water `m_uiMaxSize`), so `m_uiSize == m_uiMaxSize == 100`.
- **T3:** `LoadGame:1692` or `RevertCurrentChanges:6506` (or `LoadGame:1560` on a crafted `.ess`) calls `GetNumericIDFromArray(100)`.
- **T4:** `100 > 100` (`:3740`) evaluates to `false`, and `:3742` reads `m_pNumericIDArray->m_pBase[100]` — 4 bytes past the end of the `new UInt32[100]` heap allocation, faulting immediately with `0xC0000005` under `--guard-heap 1`.

### Block 6: Sibling & Ripple-Surface Inventory
- **Horizontal Siblings:**
  - `TESSaveLoadGame::PurgeSavedDataForLocation` (`TESSaveLoadGame.cpp:8653`): exact same `>` off-by-one (also fixed by PR `#144`).
  - `TESSaveLoadGame::GetWorldSpaceIDFromArray` (`TESSaveLoadGame.cpp:3583`): already fixed by Bethesda in v1.2 (`>=`).
- **Null-pointer note:** `m_pNumericIDArray` and `m_pWorldSpaceIDArray` are allocated in `TESSaveLoadGame::TESSaveLoadGame()` (`:8402-8404`) and only freed in `~TESSaveLoadGame()` (`:8425-8434`), so neither array pointer is null during normal execution.

### Block 7: Best Counter-Arguments & Open Uncertainties for Stage-3 Review
- **High-water `m_uiMaxSize` slack:** `NiTLargeArray::RemoveAll()` (`NiTLargeArray.inl:93-99`) resets `m_uiSize = 0` without shrinking `m_uiMaxSize`. Therefore, in a cross-save transition from a larger Save A (`m_uiMaxSize >= 150`) to a smaller Save B (`isize == 100`), `m_pBase[100]` still lies inside `m_pBase`'s existing allocation (reading a zeroed stale slot rather than faulting). To trigger a true heap buffer over-read (`0xC0000005` under `--guard-heap 1`), Save B's `isize` must equal `m_uiMaxSize` (`100 + 50*k` >= session high-water mark), which occurs immediately on the first load of a crafted `.ess` with `isize == 100` (or `150`, `200`, ...) and an index equal to `isize`.
- **PR `#144` coverage:** Fully fixed by PR `#144`; retained for Stage 3 per `COVERED_BY_OPEN_PR(#144)` policy.

---

## EVIDENCE_PACKET: PKT-au1a1a-07

### Block 1: Header & Deduplication Metadata
- **Packet ID:** `PKT-au1a1a-07`
- **Merged Stage-1 Leads:** `["AU-1A-1a-L09"]`
- **Playbook Rule & Axes:** `PB-004` (`BUFFER_ARITHMETIC`, `SAVELOAD_SYMMETRY`)
- **Primary Location & Symbol:** `src/TESShared/TESSaveLoadGame.cpp:1451-1695, 1805-1821` (`TESSaveLoadGame::LoadGame`) and sibling `:4631-4643` (`TESSaveLoadGame::LoadCellReferences` / reconstruct)
- **Impact Class:** `HEAP_STACK_OVERFLOW` (up to 43-byte heap buffer over-read on truncated saved records; `0xC0000005` under `--guard-heap 1`) & `SAVE_CORRUPTION`
- **`pr_relation`:** `OVERLAPS_OPEN_PR(#144)_STILL_PRESENT` *(PR `#144` adds file-level size checks for header/plugin/numeric-ID table in `LoadGame` and `outgoingIDs` at `:1689`, but does NOT validate `header.iSize` or `BufferHeader::iSize` against `0x2C`/`0x24`/`4/6/0xC`/`5` at `:1451-1695`, `:1805-1821`, or `:4636`. Not tracked in `G-*` or `S-*`.)*

### Block 2: Defect Claim & Violated Engine Invariant
When `TESSaveLoadGame::LoadGame` reads a per-form record with `LoadFormHeader::iSize`, it never validates that `header.iSize` is at least as large as the fixed-size initial-data header implied by `header.iFlags` (`0x2C` for moved ref, `0x24` for created ref, `4`/`6`/`0xC` for created cell, `5` for `0xFEFFFFFF`). Consequently: (1) for an unloaded moved-ref (`iFlags & 0x80000000`), `LoadGame` (`:1805-1821`) allocates a heap buffer of `header.iSize + 4` bytes (as small as 5 bytes when `header.iSize == 1`), stores it in `m_pNewChanges`, and subsequent cell-load reconstruction (`:4636`) or the next `LoadGame` (`:1688`) unconditionally executes `memcpy(&movedData, (UInt8*)pchange->GetBuffer() + 4, 0x2C)`, over-reading up to 43 bytes past the heap allocation (`0xC0000005` under `--guard-heap 1`); (2) for a loaded form (`:1774-1778`), `CreateBuffer(header.iSize)` allocates an undersized slab before `LoadInitialData` reads `0x2C`/`0x24` bytes from it; and (3) `0xFEFFFFFF` (`:1451-1472`) unconditionally reads 5 bytes ignoring `header.iSize`.

### Block 3: Verbatim Primary & Multi-Hop Code Slices

#### 1. Unchecked `0xFEFFFFFF` read and peek-and-seek-back branches (`src/TESShared/TESSaveLoadGame.cpp:1451-1472, 1625-1635`)
```cpp
#if OBLIVION_VERSION >= OBLIVION_1_2_0214
        if (itempID == 0xFEFFFFFF)
        {
            bool binSEWorld = false;
            float fSECrimeGold = 0.0f;
            {
                UInt32 componentSize = 1;
                pNewFile->BinaryRead(&binSEWorld, 1, &componentSize, 1);
            }
            {
                UInt32 componentSize = 1;
                pNewFile->BinaryRead(&fSECrimeGold, 4, &componentSize, 1);
            }
#ifdef XENON
            EndianConvert(&fSECrimeGold, 4, 4);
#endif
            pPlayer->bInSEWorld = binSEWorld;
            pPlayer->fCrimeGoldSE = fSECrimeGold;
            continue;
        }
#endif
```
```cpp
            if (header.iFlags & 0x80000000)
            {
                // Reference that changed cells.
                MovedReferenceData movedData;
                pSaveLoadGame->ReadFile(pNewFile, &movedData, 0x2C);
#ifdef XENON
                movedData.Endian();
#endif
                movedData.iOriginalLocationID = GetNumericIDFromArray(movedData.iOriginalLocationID);
                movedData.RefData.iLocationID = GetNumericIDFromArray(movedData.RefData.iLocationID);
                pNewFile->Seek(-0x2C, NiFile::ms_iSeekCur);
```

#### 2. Unchecked `memcpy(&movedData, ..., 0x2C)` from `ChangeData` buffer (`src/TESShared/TESSaveLoadGame.cpp:1683-1695`)
```cpp
                ChangeData* pchange;
                if (!pform && (pchange = m_pChanges->GetChanges(header.iFormID)) != 0 && (pchange->GetFlags() & 0x80000000) && pchange->GetBuffer())
                {
                    MovedReferenceData movedData;
                    memcpy(&movedData, (UInt8*)pchange->GetBuffer() + 4, sizeof(movedData));
#ifdef XENON
                    movedData.Endian();
#endif
                    movedData.iOriginalLocationID = GetNumericIDFromArray(movedData.iOriginalLocationID);
                    movedData.RefData.iLocationID = GetNumericIDFromArray(movedData.RefData.iLocationID);
```

#### 3. Undersized `ChangeData` buffer creation in `LoadGame` (`src/TESShared/TESSaveLoadGame.cpp:1801-1823`)
```cpp
            else
            {
                // The form is not loaded: keep its changes for the next save.
                if (header.iSize)
                {
                    BufferHeader bufferHeader;
                    bufferHeader.iSize = header.iSize;
                    bufferHeader.cFormType = header.cFormType;
                    bufferHeader.cVersion = header.cVersion;
                    UInt8* data = (UInt8*)CreateBuffer(header.iSize + sizeof(bufferHeader));
                    if (GetCurrentThreadId() == appMain->GetThread())
                        m_iSaveLoadStates &= ~1;
                    else
                        m_iSaveLoadStates &= ~0x40000;
                    pSaveLoadGame->SaveGameData(&bufferHeader, sizeof(bufferHeader));
                    if (GetCurrentThreadId() == appMain->GetThread())
                        m_iSaveLoadStates |= 1;
                    else
                        m_iSaveLoadStates |= 0x40000;
                    ReadFile(pNewFile, m_pBuffer, header.iSize);
                    m_pNewChanges->SetChangeBuffer(header.iFormID, header.iFlags, data);
                }
```

#### 4. Sibling unchecked `memcpy(&movedData, ..., 0x2C)` when entering cell (`src/TESShared/TESSaveLoadGame.cpp:4630-4643`)
```cpp
    else if (pchange->GetFlags() & 0x80000000)
    {
        UInt8* pbuffer = (UInt8*)pchange->GetBuffer();
        if (!pbuffer)
            return;
        MovedReferenceData movedData;
        pbuffer += 4;
        memcpy(&movedData, pbuffer, sizeof(movedData));
#ifdef XENON
        movedData.Endian();
#endif
        movedData.iOriginalLocationID = GetNumericIDFromArray(movedData.iOriginalLocationID);
        movedData.RefData.iLocationID = GetNumericIDFromArray(movedData.RefData.iLocationID);
```

### Block 4: Complete Sink / Caller / Lock Audit Matrix
| Hop Role | Symbol & `file:lines` | Clears / Guards State? | Exact Observation |
|---|---|---|---|
| Buffer Producer | `TESSaveLoadGame::LoadGame` (`TESSaveLoadGame.cpp:1805-1821`) | `NO` | Allocates `header.iSize + 4` bytes and caches in `m_pNewChanges` without checking `header.iSize >= 0x2C` for `iFlags & 0x80000000` (or `0x24` for `iFlags & 2`). |
| Heap Over-Read Sink #1 | `TESSaveLoadGame::LoadGame` (`TESSaveLoadGame.cpp:1688`) | `NO` | `memcpy(&movedData, (UInt8*)pchange->GetBuffer() + 4, 0x2C)` ignores `BufferHeader::iSize`; over-reads up to 43 bytes past heap allocation. |
| Heap Over-Read Sink #2 | `TESSaveLoadGame` cell-ref reconstruct (`TESSaveLoadGame.cpp:4636`) | `NO` | Identical unchecked `memcpy(&movedData, pbuffer, 0x2C)` when the destination cell later loads (and sibling `createdData` right above at `:4614`). |
| Heap Over-Read Sink #3 | `TESSaveLoadGame::LoadGame` (`TESSaveLoadGame.cpp:1774-1778`) | `NO` | Allocates `CreateBuffer(header.iSize)` for a loaded form, then calls `LoadInitialData(pform, header.iFlags)` which reads up to `0x2C` bytes without checking `header.iSize`. |
| Stream Desync Sink | `TESSaveLoadGame::LoadGame` (`TESSaveLoadGame.cpp:1451-1472`) | `NO` | `0xFEFFFFFF` reads 5 bytes regardless of `header.iSize`. |

### Block 5: Step-by-Step Chronological Trigger Witness (`T0..Tk`)
- **T0:** Construct a truncated/malformed `.ess` fixture containing one changed-form record for an unloaded reference (e.g., `iFlags = 0x8000000C`, `header.iSize = 4`, payload = 4 bytes, followed by valid remaining records so the 44-byte peek at `:1627` reads valid location IDs from following bytes and seeks back `-0x2C`).
- **T1:** Load the `.ess` in `Oblivion64.exe` under `--guard-heap 1`.
- **T2:** Because the destination cell is unloaded, `pform` is set to `0` (`:1657`) and the reference is queued in `m_pInteriorCellMap`/`m_pExteriorCellMap` (`:1661-1668`).
- **T3:** At `:1805-1821`, `LoadGame` allocates `CreateBuffer(4 + 4)` = **8 bytes** (end-aligned to a guard page under `--guard-heap 1`), writes `BufferHeader`, reads 4 bytes, and stores the 8-byte buffer in `m_pNewChanges` (`m_pChanges` after swap).
- **T4:** When the player subsequently enters that cell (`coc` -> `:4636`) OR loads another save containing a non-moved record for the same `FormID` (`:1688`), `memcpy(&movedData, pbuffer + 4, 0x2C)` reads **40 bytes past the 8-byte heap allocation**, immediately faulting with `0xC0000005`.

### Block 6: Sibling & Ripple-Surface Inventory
- **Horizontal Siblings:**
  - `TESSaveLoadGame.cpp:4614` (created-ref reconstruct): copies `0x24` bytes from `pchange->GetBuffer() + 4` without checking `BufferHeader::iSize >= 0x24`.
  - `TESSaveLoadGame.cpp:6501` (`RevertCurrentChanges`): copies `0x2C` bytes from `pchange->GetBuffer() + 4` without checking `BufferHeader::iSize >= 0x2C`.
  - `TESSaveLoadGame.cpp:8606-8640` (`PurgeSavedDataForLocation`): reads `0x24`/`0x2C`/`0x1C` from `m_pBuffer` without checking `bufferHeader.iSize`.
- **Sink Call-Site Siblings:** `LoadForm` (`TESSaveLoadGame.cpp:855-868`) also calls `LoadInitialData(apForm, iflags)` on `pchange->GetBuffer()` without verifying `bufferHeader.iSize`.

### Block 7: Best Counter-Arguments & Open Uncertainties for Stage-3 Review
- **Valid Retail `.ess` files:** Uncorrupted `.ess` saves written by `Oblivion.exe` / `Oblivion64.exe` always write `header.iSize == GetSaveSize + GetInitialDataSaveSize >= sizeof(MovedReferenceData)` (unless `PKT-au1a1a-03` `UInt16` wraparound occurred!) and `size == 5` for `0xFEFFFFFF`. However, just as with `S-17`/`G-170`, `S-18`/`G-171`, `S-19`, and `S-20`, parsing a truncated or corrupted save file (or a save corrupted by `PKT-au1a1a-03` wrapping `header.iSize` to `1..43`) directly produces deterministic heap buffer over-reads (`0xC0000005` under `--guard-heap 1`) even with PR `#144`'s save-hardening checks applied.

---

## EVIDENCE_PACKET: PKT-au1a1a-08

### Block 1: Header & Deduplication Metadata
- **Packet ID:** `PKT-au1a1a-08`
- **Merged Stage-1 Leads:** `["AU-1A-1a-L10"]`
- **Playbook Rule & Axes:** `PB-012` / `PB-004` (`SAVELOAD_SYMMETRY`, `BUFFER_ARITHMETIC`)
- **Primary Location & Symbol:** `src/TESShared/TESSaveLoadGame.cpp:3783-3791, 3899-3916` (`TESSaveLoadGame::SaveFileName` / `TESSaveLoadGame::LoadFileName`)
- **Impact Class:** `UNINIT_STACK_READ` & `HEAP_STACK_OVERFLOW` (over-read from temp-effects slab / `UInt8` length truncation)
- **`pr_relation`:** `NONE` *(Untouched by PRs `#71`, `#115`, `#144`, and not tracked in `G-*` or `S-*`.)*

### Block 2: Defect Claim & Violated Engine Invariant
`TESSaveLoadGame::SaveFileName` and `LoadFileName` serialize decal texture paths for `BSTempEffectDecal` and `BSTempEffectGeometryDecal` inside the `LoadFinalData` temp-effects buffer. Both callers (`BSTempEffectDecal::LoadGame:184-186`, `BSTempEffectGeometryDecal::LoadGame:242-244`) pass an **uninitialized** stack buffer `char ptextureFileName[0x104]` and guard `tes->CreateTextureImage(ptextureFileName, 0, 0)` solely on `if (pSaveLoadGame->LoadFileName(ptextureFileName))`. When `SaveFileName(nullptr)` legitimately saves `clength = 0` (when `pDecalData->spDecalTexture == nullptr`), `LoadFileName` skips `memset(apFileName, 0, MAX_PATH)` because `if (clength)` is false, executes `memcpy(result, pos, 0)`, and returns **non-null `apFileName` pointing to uninitialized stack garbage**, which both callers immediately pass to `tes->CreateTextureImage` as a NUL-terminated path! Additionally, `LoadFileName` reads up to 255 bytes from `m_pBuffer` without checking remaining `LoadFinalData` slab bounds (heap over-read on truncated temp-effects buffers), and `SaveFileName` truncates paths `>= 256` chars to `UInt8`. *(Note: Stage-1's `MAX_PATH` overflow and `memcpy(nullptr, pos, 0)` sub-claims are disproven because both callers pass non-null `char[0x104]` == `260` == `MAX_PATH`.)*

### Block 3: Verbatim Primary & Multi-Hop Code Slices

#### 1. `SaveFileName` and `LoadFileName` (`src/TESShared/TESSaveLoadGame.cpp:3783-3791, 3899-3916`)
```cpp
// src/TESShared/TESSaveLoadGame.cpp:3783-3791
void TESSaveLoadGame::SaveFileName(const char* apFileName)
{
    UInt8 clength = 0;
    if (apFileName)
        clength = strlen(apFileName);
    SaveGameData(&clength, 1);
    if (clength)
        SaveGameData((void*)apFileName, clength);
}
```
```cpp
// src/TESShared/TESSaveLoadGame.cpp:3899-3916
char* TESSaveLoadGame::LoadFileName(char* apFileName)
{
    UInt8 clength = *(UInt8*)m_pBuffer; m_pBuffer = (UInt8*)m_pBuffer + 1;
    char* result = apFileName;
    if (clength)
    {
        if (!apFileName)
        {
            result = (char*)FormHeap_Allocate(clength + 1);
            memset(result, 0, clength + 1);
        }
        else
            memset(apFileName, 0, MAX_PATH);
    }
    void*& pos = pSaveLoadGame->m_pBuffer;
    memcpy(result, pos, clength);
    pos = (UInt8*)pos + clength;
    return result;
}
```

#### 2. Caller #1: `BSTempEffectDecal::SaveGame` & `LoadGame` (`src/TESShared/TempEffects/BSTempEffectDecal.cpp:128-135, 180-188`)
```cpp
// src/TESShared/TempEffects/BSTempEffectDecal.cpp:128-135
    NiSourceTexture* pTexture = pDecalData->spDecalTexture;
    const char* pFileName;
    if (pTexture)
        pFileName = pTexture->GetFilename();
    else
        pFileName = 0;
    pSaveLoadGame->SaveFileName(pFileName);
```
```cpp
// src/TESShared/TempEffects/BSTempEffectDecal.cpp:180-188
    bool bvalid = BSTempEffect::LoadGame();
    pDecalData = new DECAL_DATA();
    char ptextureFileName[0x104];
    if (pSaveLoadGame->LoadFileName(ptextureFileName))
        pDecalData->spDecalTexture = tes->CreateTextureImage(ptextureFileName, 0, 0);
    if (!pDecalData->spDecalTexture)
        bvalid = false;
```

#### 3. Caller #2: `BSTempEffectGeometryDecal::SaveGame` & `LoadGame` (`src/TESShared/TempEffects/BSTempEffectGeometryDecal.cpp:177-184, 238-246`)
```cpp
// src/TESShared/TempEffects/BSTempEffectGeometryDecal.cpp:177-184
    NiSourceTexture* pTexture = pDecalData->spDecalTexture;
    const char* pFileName;
    if (pTexture)
        pFileName = pTexture->GetFilename();
    else
        pFileName = 0;
    pSaveLoadGame->SaveFileName(pFileName);
```
```cpp
// src/TESShared/TempEffects/BSTempEffectGeometryDecal.cpp:238-246
    bool bvalid = BSTempEffect::LoadGame();
    pDecalData = new DECAL_DATA();
    char ptextureFileName[0x104];
    if (pSaveLoadGame->LoadFileName(ptextureFileName))
        pDecalData->spDecalTexture = tes->CreateTextureImage(ptextureFileName, 0, 0);
    if (!pDecalData->spDecalTexture)
        bvalid = false;
```

#### 4. `LoadFinalData` exact-size slab allocation (`src/TESShared/TESSaveLoadGame.cpp:5822-5839`)
```cpp
        if (isize)
        {
            if (m_pSaveLoadStats)
                m_pSaveLoadStats->AddExtraStat(isize, "Temp Effects List");
            m_pBuffer = (UInt8*)g_formHeap.AllocateMemory(isize, 1);
            if (!m_pBuffer)
                Error("Could not create save buffer, out of memory.");
            UInt8* ptempBuffer = (UInt8*)m_pBuffer;
            if (pSaveLoadGame->m_cCurrentVersion >= 0x5E)
            {
                ReadFile(apFile, ptempBuffer, isize);
                g_processManager.LoadTempEffectsList();
            }
            if (pSaveLoadGame->m_cCurrentVersion < 0x5E)
                AdvanceBuffer(isize);
            if (ptempBuffer + isize != m_pBuffer)
                MessageHandler::pHandler->Assert("LoadTempEffectsList() call did not properly empty buffer.  See Warnings.txt for more info.");
            g_formHeap.FreeIfNotNull(ptempBuffer);
            m_pBuffer = 0;
        }
```

### Block 4: Complete Sink / Caller / Lock Audit Matrix
| Hop Role | Symbol & `file:lines` | Clears / Guards State? | Exact Observation |
|---|---|---|---|
| Save Caller #1 | `BSTempEffectDecal::SaveGame` (`BSTempEffectDecal.cpp:130-134`) | `NO` | Explicitly passes `pFileName = 0` when `spDecalTexture == nullptr`, writing `clength = 0`. |
| Save Caller #2 | `BSTempEffectGeometryDecal::SaveGame` (`BSTempEffectGeometryDecal.cpp:179-183`) | `NO` | Identically passes `pFileName = 0` when `spDecalTexture == nullptr`, writing `clength = 0`. |
| Load Caller #1 | `BSTempEffectDecal::LoadGame` (`BSTempEffectDecal.cpp:184-186`) | `NO` | Uninitialized `char ptextureFileName[0x104]`; calls `tes->CreateTextureImage(ptextureFileName, 0, 0)` whenever `LoadFileName` returns non-null (always true since `apFileName != nullptr`). |
| Load Caller #2 | `BSTempEffectGeometryDecal::LoadGame` (`BSTempEffectGeometryDecal.cpp:242-244`) | `NO` | Identical uninitialized stack buffer passed to `CreateTextureImage` on `clength == 0`. |
| Primary Sink | `TESSaveLoadGame::LoadFileName` (`TESSaveLoadGame.cpp:3901-3915`) | `NO` | Skips `memset` when `clength == 0` and returns non-null `apFileName`; does not bounds-check `clength` against `LoadFinalData` slab end. |
| Truncation Sink | `TESSaveLoadGame::SaveFileName` (`TESSaveLoadGame.cpp:3787`) | `NO` | `UInt8 clength = strlen(apFileName)` wraps lengths `256..259` modulo 256. |

### Block 5: Step-by-Step Chronological Trigger Witness (`T0..Tk`)
- **Path A (Uninitialized stack read on `clength == 0`):**
  - **T0:** A `BSTempEffectDecal` or `BSTempEffectGeometryDecal` with `spDecalTexture == nullptr` (or empty filename `""`) is saved via `SaveFileName(0)` -> writes `clength = 0` into the temp-effects section of `.ess` (or a crafted `.ess` temp-effects entry has `clength = 0`).
  - **T1:** On `LoadGame` -> `LoadFinalData` -> `g_processManager.LoadTempEffectsList()` -> `BSTempEffectDecal::LoadGame()` (`BSTempEffectDecal.cpp:184`), `char ptextureFileName[0x104]` is allocated uninitialized on the stack.
  - **T2:** `LoadFileName(ptextureFileName)` (`TESSaveLoadGame.cpp:3901-3915`) reads `clength == 0`, skips `if (clength)` (no `memset`), executes `memcpy(ptextureFileName, pos, 0)`, and returns `ptextureFileName` (non-null).
  - **T3:** `if (pSaveLoadGame->LoadFileName(ptextureFileName))` evaluates `true` and invokes `tes->CreateTextureImage(ptextureFileName, 0, 0)` on uninitialized stack memory (reading arbitrary stack bytes until a stray `0x00` byte, potentially past `ptextureFileName[0x104]`, and attempting filesystem/BSA lookup on garbage).
- **Path B (Heap buffer over-read on truncated temp-effects buffer):**
  - **T0:** A truncated/malformed `.ess` temp-effects block (`LoadFinalData` `isize` = e.g. 20 bytes) contains a decal record with `clength = 255` near the end of the 20-byte `m_pBuffer` slab.
  - **T1:** `LoadFileName` (`:3913`) executes `memcpy(result, pos, 255)`, reading ~240 bytes past the end of `m_pBuffer` and faulting immediately with `0xC0000005` under `--guard-heap 1`.

### Block 6: Sibling & Ripple-Surface Inventory
- **Horizontal Siblings:** Exhaustive grep confirmed `BSTempEffectDecal` and `BSTempEffectGeometryDecal` are the only two callers of `SaveFileName` / `LoadFileName` across `src/`.
- **Sink Call-Site Siblings:** `LoadFileName` itself has an `if (!apFileName)` allocation branch (`:3905-3909`) that is dead across current callers; if ever called with `nullptr` and `clength == 0`, it invokes UB `memcpy(nullptr, pos, 0)` (not counted as a crash here per `FP-004`).

### Block 7: Best Counter-Arguments & Open Uncertainties for Stage-3 Review
- **Severity of Path A (`clength == 0`):** If the uninitialized stack frame happens to contain a `0x00` byte within the first 260 bytes (very common on Windows x64), `CreateTextureImage` simply fails to find the garbage texture path, returns `nullptr`, and sets `bvalid = false` without crashing — though if `ptextureFileName` has no NUL byte in the 260 bytes (e.g., dirty stack memory) or triggers an inner `strcpy` into a fixed `char[260]` path buffer inside `CreateTextureImage` / `FileFinder`, it can overflow or crash.
- **Reachability of `spDecalTexture == nullptr`:** In vanilla gameplay, decals normally have a loaded texture; reaching `clength == 0` requires a decal whose texture failed to load or a crafted `.ess` temp-effects entry (and Path B requires a truncated `.ess` temp-effects section).
