## EVIDENCE_PACKET: PKT-au1a1b-05

### Block 1: Header & Deduplication Metadata
- **Packet ID:** `PKT-au1a1b-05`
- **Merged Stage-1 Leads:** `["AU-1A-1b-L05"]`
- **Playbook Rule & Axes:** `PB-005` (`BUFFER_ARITHMETIC`, `X64_PORT_ABI`)
- **Primary Location & Symbol:** `src/TESShared/TESSaveLoadGame.cpp:5773-5783` (`TESSaveLoadGame::BuildSaveGameList`), `src/TESShared/TESSaveLoadGame.cpp:7351-7354` (`TESSaveLoadGame::ConvertPCSaveGames`), `src/TESShared/TESSaveLoadGame.cpp:4865` (`TESSaveLoadGame::GenerateSaveGameFileName`), siblings `PrepForLoadSave:2535-2558` & `SaveStats::PrintStats:720-721`
- **Impact Class:** `HEAP_STACK_OVERFLOW`
- **`pr_relation`:** `OVERLAPS_OPEN_PR(#144)_STILL_PRESENT` *(PR `#144` fixes `GenerateSaveGameFileName:4865` and `PrepForLoadSave:2535-2558` with `snprintf` / `std::string` length checks, but leaves `BuildSaveGameList:5773-5783`, `ConvertPCSaveGames:7351-7354`, and `SaveStats::PrintStats:720-721` completely unfixed. Distinct from `S-52` which tracks `Main.cpp` `MAX_PATH` overflows.)*

### Block 2: Defect Claim & Violated Engine Invariant
Concatenating `BSUtilities::pPersonalPath` (`char[260]`, unclamped user profile path), `sLocalSavePath.uValue.str` (user-configurable INI string), and a `WIN32_FIND_DATAA::cFileName` (up to 259 bytes) or save name into a fixed `char[260]` (`MAX_PATH`) stack buffer requires bounded formatting (`snprintf` / length checks). `BuildSaveGameList` (`5773-5783`), `ConvertPCSaveGames` (`7351-7354`), `GenerateSaveGameFileName` (`4865`), `PrepForLoadSave` (`2535-2558`), and `SaveStats::PrintStats` (`720-721`) all perform unbounded `lstrcpyA`/`lstrcatA`/`sprintf` into `char[260]` stack buffers. Any `.ess` file in `Saves\` whose filename exceeds `~200` bytes (standard Windows Documents path is ~55 bytes), or a custom `sLocalSavePath` INI entry, smashes the stack immediately upon entering the Main Menu, Load Menu, or Save Menu.

### Block 3: Verbatim Primary & Multi-Hop Code Slices

```cpp
// src/TESShared/TESSaveLoadGame.cpp:5768-5789 (BuildSaveGameList — #else / Windows x64 branch)
    char szSearchFilename[260];
    char sFileNameAndPath[260];
    WIN32_FIND_DATAA data;
    if (m_pSaveGameList)
        DeleteSaveGameList();
    m_pSaveGameList = new BSSimpleList<SaveGameFile*>();
    lstrcpyA(szSearchFilename, BSUtilities::pPersonalPath);
    lstrcatA(szSearchFilename, sLocalSavePath.uValue.str);
    lstrcatA(szSearchFilename, "*.ess");
    HANDLE handle = FindFirstFileA(szSearchFilename, &data);
    if (handle != INVALID_HANDLE_VALUE)
    {
        do
        {
            if (data.nFileSizeHigh || data.nFileSizeLow)
            {
                sprintf(sFileNameAndPath, "%s%s%s", BSUtilities::pPersonalPath, sLocalSavePath.uValue.str, data.cFileName);
                m_pSaveGameList->Insert(new SaveGameFile(sFileNameAndPath, NiFile::READ_ONLY, 0x20000), TESSaveLoadGame::SaveGameCompare);
            }
        } while (FindNextFileA(handle, &data));
        FindClose(handle);
    }
```

```cpp
// src/TESShared/TESSaveLoadGame.cpp:7334-7358 (ConvertPCSaveGames)
bool TESSaveLoadGame::ConvertPCSaveGames()
{
    char acBuffer[0xAA000];
    char acDest[260];
    char acSearch[260];
    char acSource[260];
    WIN32_FIND_DATAA kFind;
    bool bResult = false;
    lstrcpyA(acSearch, "XBoxSaves\\*.*");
    HANDLE hFind = FindFirstFileA(acSearch, &kFind);
    if (hFind != INVALID_HANDLE_VALUE)
    {
        do
        {
            if (!kFind.nFileSizeHigh && !kFind.nFileSizeLow)
                continue;
            bResult = true;
            sprintf(acSource, "XBoxSaves\\%s", kFind.cFileName);
            BSFile* pIn = new BSFile(acSource, NiFile::READ_ONLY, 0x20000, false);
            pIn->Open(false, false);
            sprintf(acDest, "%s%s%s.ess", BSUtilities::pPersonalPath, sLocalSavePath.uValue.str, kFind.cFileName);
```

```cpp
// src/TESShared/TESSaveLoadGame.cpp:718-722 (SaveStats::PrintStats sibling)
    char szFileName[MAX_PATH];
    lstrcpyA(szFileName, apFileName);
    lstrcatA(szFileName, ".txt");
```

```cpp
// src/TESShared/TESSaveLoadGame.cpp:2535-2558 (PrepForLoadSave sibling — fixed in PR #144, active on main)
        sprintf(sFileAndPath, "%s%s%s.ess", BSUtilities::pPersonalPath, sLocalSavePath.uValue.str, sTempName);
        if (!aeAction)
        {
            char psavesDirectory[260];
            strcpy(psavesDirectory, BSUtilities::pPersonalPath);
            strcat(psavesDirectory, sLocalSavePath.uValue.str);
...
            for (SInt32 iBackup = isavegameBackupCount - 1; iBackup >= 0; iBackup--)
            {
                strcpy(sbackupFileAndPath, BSUtilities::pPersonalPath);
                strcat(sbackupFileAndPath, sLocalSavePath.uValue.str);
                strcat(sbackupFileAndPath, sTempName);
                for (SInt32 i = 0; i < iBackup; i++)
                    strcat(sbackupFileAndPath, ".bak");
```

### Block 4: Complete Sink / Caller / Lock Audit Matrix
| Hop Role | Symbol & `file:lines` | Clears / Guards State? | Exact Observation |
|---|---|---|---|
| Caller | `MainMenu` (`MainMenu.cpp:487,566,657`) | `NO` | Calls `pSaveLoadGame->BuildSaveGameList()` automatically on Main Menu load/interaction. |
| Caller | `LoadMenu` (`LoadMenu.cpp:383,385,389,532`) | `NO` | Calls both `BuildSaveGameList()` and `ConvertPCSaveGames()` when opening the Load menu. |
| Caller | `SaveMenu` (`SaveMenu.cpp:1003,1052,1055`) | `NO` | Calls both `ConvertPCSaveGames()` and `BuildSaveGameList()` when opening the Save menu. |
| Caller | `Script::SaveGame` (`TESScriptFunctions.cpp:645-656`) | `NO` | Passes `szFilename` (up to `0x104` chars) to `SaveGame` -> `PrepForLoadSave` -> `SaveStats::PrintStats` (if `iflag != 0`). |

### Block 5: Step-by-Step Chronological Trigger Witness (`T0..Tk`)
- `T0`: User sets `sLocalSavePath=Saves\...` in `Oblivion.ini` (or has a long Windows profile path / long `.ess` filename in `Saves\`, e.g., a 215-byte filename under `C:\Users\<user>\Documents\My Games\Oblivion\Saves\`, which is legal on NTFS/Windows 10+ LongPaths or via `sLocalSavePath` INI value).
- `T1`: Launch `Oblivion64.exe` and open Load/Save menu (or reach Main Menu).
- `T2`: `BuildSaveGameList:5783` executes `sprintf(sFileNameAndPath, "%s%s%s", BSUtilities::pPersonalPath, sLocalSavePath.uValue.str, data.cFileName)`, writing `>= 260` bytes into `char sFileNameAndPath[260]` -> deterministic stack buffer overflow (`0xC0000409` `/GS` crash).
- `T3` (Alternative standalone console trigger): Run `save <210-char-name>` (`PrepForLoadSave:2535` overflows `sFileAndPath[260]` on `main`, and `BuildSaveGameList:5783` overflows even with PR `#144` if a 210-char `.ess` exists in `Saves\` or `XBoxSaves\`).

### Block 6: Sibling & Ripple-Surface Inventory
- **Horizontal Siblings:** `BSUtilities::pPersonalPath` (`BSShared/BSUtilities.cpp:92`) is copied unchecked into `char[260]` across `TESSaveLoadGame.cpp:2535,2539,2549,4865,5773,5783,7354` and `SaveStats::PrintStats:720-721`. (`Main.cpp` sites are already tracked under `S-52`.)
- **Sink Call-Site Siblings:** `ConvertPCSaveGames` (`7336`) also allocates `char acBuffer[0xAA000]` (~680 KB) directly on the stack (stack-probe risk on small thread stacks, though main thread default stack is 1 MB+).

### Block 7: Best Counter-Arguments & Open Uncertainties for Stage-3 Review
- On Windows without `LongPathsEnabled`, `FindFirstFileA`/`FindNextFileA` only enumerates files whose full ANSI path is `< 260` chars unless `sLocalSavePath` is relative/long or `LongPathsEnabled` is enabled; however, `sLocalSavePath` in `Oblivion.ini` can trivially push `lstrcpyA/lstrcatA` (`szSearchFilename[260]`) past 260 bytes even before `FindFirstFileA` is called! And `ConvertPCSaveGames:7354` concatenates `BSUtilities::pPersonalPath + sLocalSavePath + kFind.cFileName + ".ess"` where `kFind.cFileName` came from the short relative path `"XBoxSaves\\*.*"`, easily exceeding 260 bytes on default Windows without `LongPathsEnabled`!

---
