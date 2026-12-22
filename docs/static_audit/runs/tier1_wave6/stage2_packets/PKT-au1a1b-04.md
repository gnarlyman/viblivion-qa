## EVIDENCE_PACKET: PKT-au1a1b-04

### Block 1: Header & Deduplication Metadata
- **Packet ID:** `PKT-au1a1b-04`
- **Merged Stage-1 Leads:** `["AU-1A-1b-L04"]`
- **Playbook Rule & Axes:** `PB-004` (`BUFFER_ARITHMETIC`, `SAVELOAD_SYMMETRY`)
- **Primary Location & Symbol:** `src/TESShared/TESSaveLoadGame.cpp:4815-4870` (`TESSaveLoadGame::GenerateSaveGameFileName`)
- **Impact Class:** `INFINITE_LOOP_HANG` / `HEAP_STACK_OVERFLOW`
- **`pr_relation`:** `COVERED_BY_OPEN_PR(#144)` *(Open PR `#144` fixes this exact defect: widens `acSuffix` to `char[16]`, adds `%s` to the format string, and converts both `acName` and `acPath` to `snprintf` with bounds checks. Passed forward per Stage-2 contract while `#144` remains unmerged.)*

### Block 2: Defect Claim & Violated Engine Invariant
`GenerateSaveGameFileName` uses a retry loop (`do { ... iTry++; } while (!bFree);`) to disambiguate colliding save filenames by appending `acSuffix` (`" #2"`, `" #3"`, ...). At line `4850`, the `sprintf` format string has **7** conversion specifiers for **8** arguments, silently dropping `acSuffix`. Consequently, if `acPath` collides with any pre-existing `.ess` file on `iTry == 0`, `acName` and `acPath` remain byte-for-byte identical on every iteration forever — hanging until `iTry == 99999`, when `sprintf(acSuffix, " #%d", 100000)` writes 9 bytes (`" #100000\0"`) into the 8-byte stack buffer `char acSuffix[8]` and smashes the stack. Independently, `sprintf(acName, ...)` into `char acName[0x104]` is unbounded for long player/cell names.

### Block 3: Verbatim Primary & Multi-Hop Code Slices

```cpp
// src/TESShared/TESSaveLoadGame.cpp:4815-4870 (GenerateSaveGameFileName)
void TESSaveLoadGame::GenerateSaveGameFileName(char* apFileName)
{
    if (!apFileName)
        return;
    BSStringT<char> sMapName;
    char acSuffix[8];
    int iTry = 0;
    const char* pFullName = pPlayer->GetFullName();
    pPlayer->GetMapNameForLocation(sMapName);
    const char* pCellName = sMapName.m_data;
    if (!pCellName)
    {
        if (pPlayer->GetParentCell())
            pCellName = pPlayer->GetParentCell()->GetFormEditorID();
        else
            pCellName = "";
    }
    char acName[0x104];
    char acPath[MAX_PATH];
    bool bFree;
    do
    {
        if (iTry == 0)
            acSuffix[0] = 0;
        else
            sprintf(acSuffix, " #%d", iTry + 1);
        UInt32 uiPlayTime = pPlayer->GetTotalPlayingTime();
        UInt32 uiHours = uiPlayTime / 3600000;
        uiPlayTime %= 3600000;
        UInt32 uiMinutes = uiPlayTime / 60000;
        uiPlayTime %= 60000;
        UInt32 uiSeconds = uiPlayTime / 1000;
        if (!m_iNextSaveNumber)
            GetNextSaveNumber();
        UInt32 uiNumber = this->m_iNextSaveNumber;
        sprintf(acName, "Save %i - %s - %s, Level %i, Playing Time %02i.%02i.%02i", uiNumber, pFullName, pCellName,
            (SInt32)pPlayer->GetLevel(), uiHours, uiMinutes, uiSeconds, acSuffix);
        for (char* pBad = strpbrk(acName, "\\/:*<>?|\""); pBad; pBad = strpbrk(pBad, "\\/:*<>?|\""))
        {
            *pBad = (*pBad == '"' ? 0x27 : 0x20);
            pBad++;
        }
#if defined(VIBLIVION) && (defined(__SWITCH__) || defined(__APPLE__))
        // Player and cell names are in the game's code page; these file systems take only UTF-8 names.
        for (char* p = acName; *p; p++)
        {
            if ((UInt8)*p >= 0x80)
                *p = '_';
        }
#endif
        sprintf(acPath, "%s%s%s.ess", BSUtilities::pPersonalPath, sLocalSavePath.uValue.str, acName);
        bFree = (FileFinder::pFinder ? FileFinder::pFinder->Exist(acPath, 0, 0, 0xFFFFFFFF) : FileFinder::NOTFOUND) == FileFinder::NOTFOUND;
        iTry++;
    } while (!bFree);
    strcpy(apFileName, acName);
}
```

```cpp
// src/TESShared/TESSaveLoadGame.cpp:2530-2535 (Caller: PrepForLoadSave)
    else
    {
        if (!asFileName)
            GenerateSaveGameFileName(sTempName);
        else
            strcpy(sTempName, asFileName);
```

```cpp
// src/TESShared/TESSaveLoadGame.cpp:2365-2405 (GetNextSaveNumber — reads header save number, not filename number)
UInt32 TESSaveLoadGame::GetNextSaveNumber()
{
...
    UInt32 uiHighest = 0;
    if (pNode)
    {
        do
        {
            if (pNode->IsEmpty())
                break;
            BSFile* pSave = pNode->m_item;
            UInt32 uiNumber;
            GetSaveGameDisplayData(pSave, &uiNumber, 0, 0, 0);
            if (uiNumber > uiHighest)
                uiHighest = uiNumber;
            pNode = pNode->m_pkNext;
        } while (pNode);
    }
    ...
    m_iNextSaveNumber = uiHighest + 1;
    return uiHighest + 1;
}
```

### Block 4: Complete Sink / Caller / Lock Audit Matrix
| Hop Role | Symbol & `file:lines` | Clears / Guards State? | Exact Observation |
|---|---|---|---|
| Caller (UI) | `SaveMenu` (`SaveMenu.cpp:1109,1124,1207,1220`) | `NO` | Calls `pSaveLoadGame->SaveGame(0, 0, false)` (or overwrite existing `Save N`), reaching `PrepForLoadSave(0, 0, ACTION_SAVE)`. |
| Caller | `TESSaveLoadGame::PrepForLoadSave` (`TESSaveLoadGame.cpp:2532`) | `NO` | Calls `GenerateSaveGameFileName(sTempName)` whenever `asFileName == nullptr`. |
| Number Source | `TESSaveLoadGame::GetNextSaveNumber` (`TESSaveLoadGame.cpp:2365-2405`) | `NO` | Computes `uiHighest + 1` from `.ess` **header** `isavegameNumber`, NOT filenames; a renamed quicksave/autosave (header number `0`) or copied/corrupt file named `Save 1 - ...` leaves `m_iNextSaveNumber == 1` and collides immediately. |

### Block 5: Step-by-Step Chronological Trigger Witness (`T0..Tk`)
- `T0`: `Saves\` contains a file named `Save 1 - Bendu Olo - Imperial Prison, Level 1, Playing Time 00.00.05.ess` whose internal header `isavegameNumber` is `0` (e.g., a renamed `quicksave.ess` / `autosave.ess`, or any pre-existing file matching the next save name).
- `T1`: User clicks "New Save" in the Save menu (`SaveMenu.cpp:1109` -> `SaveGame(0, 0, false)` -> `PrepForLoadSave:2532` -> `GenerateSaveGameFileName`).
- `T2`: `GetNextSaveNumber()` scans `.ess` headers (`uiHighest == 0`), setting `m_iNextSaveNumber = 1`.
- `T3`: `iTry == 0` formats `acPath` to the existing filename; `FileFinder::Exist(acPath)` returns found (`bFree == false`).
- `T4`: `iTry == 1..99998` formats `" #2"`..`" #99999"` into `acSuffix`, which `sprintf(acName, ...)` drops because `%s` is missing; `acPath` never changes, freezing the game loop across 100,000 filesystem `Exist` checks.
- `T5`: At `iTry == 99999`, `sprintf(acSuffix, " #%d", 100000)` writes 9 bytes into `char acSuffix[8]` -> deterministic stack buffer overflow (`0xC0000409` `/GS` crash).

### Block 6: Sibling & Ripple-Surface Inventory
- **Horizontal Siblings:** `GenerateSaveGameFileName:4850` (`acName[0x104]`) and `4865` (`acPath[MAX_PATH]`) also lack bounds checks (see `PKT-au1a1b-05`).
- **Sink Call-Site Siblings:** No other save-name generator exists on Windows (`BuildSaveContentNames` is `#ifdef XENON` only).

### Block 7: Best Counter-Arguments & Open Uncertainties for Stage-3 Review
- Requires a filename collision on `acPath` (which does not happen on a clean sequentially-numbered `Saves\` folder, but happens deterministically whenever a colliding filename exists with a lower/zero header save number or stale `m_iNextSaveNumber`, e.g. renamed/copied saves or two saves in the same second if `m_iNextSaveNumber` didn't increment).
- Fully fixed by open PR `#144` (`COVERED_BY_OPEN_PR(#144)`).

---
