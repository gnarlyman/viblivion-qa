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
