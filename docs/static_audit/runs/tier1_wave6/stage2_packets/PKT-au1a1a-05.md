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
