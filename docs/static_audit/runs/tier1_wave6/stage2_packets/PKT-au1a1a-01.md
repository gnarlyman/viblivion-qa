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
