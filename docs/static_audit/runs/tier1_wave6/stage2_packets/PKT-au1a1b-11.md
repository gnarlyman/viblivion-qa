## EVIDENCE_PACKET: PKT-au1a1b-11

### Block 1: Header & Deduplication Metadata
- **Packet ID:** `PKT-au1a1b-11`
- **Merged Stage-1 Leads:** `["AU-1A-1b-L12"]`
- **Playbook Rule & Axes:** `PB-004`, `PB-012` (`BUFFER_ARITHMETIC`, `SAVELOAD_SYMMETRY`, `RAW_PTR_LIFETIME`)
- **Primary Location & Symbol:** `src/TESShared/TESSaveLoadGame.cpp:6861-6873` (`TESSaveLoadGame::SaveHeader`)
- **Impact Class:** `SAVE_CORRUPTION` / `NULL_DEREF_CRASH`
- **`pr_relation`:** `OVERLAPS_OPEN_PR(#71)_STILL_PRESENT` *(PR `#71` edits `SaveHeader`'s signature/version parameter at line `6837` and checks plugin filename `> UINT8_MAX`, and PR `#144` hardens `ReadSaveGameData` to reject non-NUL-terminated header names, but NEITHER PR fixes `SaveHeader`'s `UInt8` length truncation at `6862,6871` or unchecked `pPlayer->GetParentCell()->GetFormEditorID()` at `6868`. Note: Stage-1's second half `CleanupLoadSave:5045` `strlen(acName) - 4` is caller-guarded per `FP-004` because 100% of Windows callers pass a `".ess"`-terminated filename, so it is excluded from this claim.)*

### Block 2: Defect Claim & Violated Engine Invariant
`TESSaveLoadGame::SaveHeader` serializes length-prefixed NUL-terminated player and location strings into the `.ess` header (`UInt8 length`, followed by `length` bytes including trailing `'\0'`). Lines `6862` and `6871` assign `strlen(name) + 1` directly into `UInt8` without clamping to `<= 255`. Any modded/OBSE player or cell/location name of length `>= 255` wraps modulo `256`: at `255` chars, `cLength == 0` (silently dropping the name — which leaves `LoadMenu`/`SaveMenu` `pPlayername` uninitialized stack garbage on `main`); at `256+` chars, `SaveHeader` writes a truncated **non-NUL-terminated** byte prefix, corrupting the `.ess` header (causing `LoadMenu`/`SaveMenu` `sprintf` overread on `main`, and causing PR `#144`'s `!name[length - 1]` check to reject the game's own freshly saved `.ess` as corrupt!). Additionally, line `6868` calls `pPlayer->GetParentCell()->GetFormEditorID()` without null-checking `pPlayer->GetParentCell()` (unlike `GenerateSaveGameFileName:4827` which explicitly checks `if (pPlayer->GetParentCell())`).

### Block 3: Verbatim Primary & Multi-Hop Code Slices

```cpp
// src/TESShared/TESSaveLoadGame.cpp:6861-6873 (SaveHeader — UInt8 wrap + unchecked GetParentCell())
    const char* pPlayerName = pPlayer->GetFullName();
    UInt8 cPlayerNameLength = strlen(pPlayerName) + 1;
    UInt16 ilevel = pPlayer->GetLevel();
    BSStringT<char> mapname;
    pPlayer->GetMapNameForLocation(mapname);
    const char* pLocationName = mapname.m_data;
    if (!pLocationName)
        pLocationName = pPlayer->GetParentCell()->GetFormEditorID();
    UInt8 cLocationNameLength = 0;
    if (pLocationName)
        cLocationNameLength = strlen(pLocationName) + 1;
```

```cpp
// src/TESShared/TESSaveLoadGame.cpp:6938-6947 (SaveHeader — writes wrapped cLength bytes, omitting NUL)
    WriteFile(apFile, &cPlayerNameLength, 1);
    WriteFile(apFile, (void*)pPlayerName, cPlayerNameLength);
#ifdef XENON
    WriteFileEndian(apFile, &ilevel, 2, 2);
#else
    WriteFile(apFile, &ilevel, 2);
#endif
    WriteFile(apFile, &cLocationNameLength, 1);
    if (pLocationName)
        WriteFile(apFile, (void*)pLocationName, cLocationNameLength);
```

```cpp
// src/TESShared/TESSaveLoadGame.cpp:4825-4831 (GenerateSaveGameFileName — properly null-checks GetParentCell() for comparison)
    if (!pCellName)
    {
        if (pPlayer->GetParentCell())
            pCellName = pPlayer->GetParentCell()->GetFormEditorID();
        else
            pCellName = "";
    }
```

```cpp
// src/TESShared/TESSaveLoadGame.cpp:5038-5047 (CleanupLoadSave — excluded per FP-004: all Windows callers end in ".ess")
    const char* pName = apFile->pFileName;
    const char* pSep;
    while (pSep = strstr(pName, "\\"))
        pName = pSep + 1;
    strcpy(acName, pName);
    acName[strlen(acName) - 4] = 0;
    this->m_pMostRecentSaveGame = (char*)g_formHeap.AllocateMemory(strlen(acName) + 1, 1);
    strcpy(this->m_pMostRecentSaveGame, acName);
```

### Block 4: Complete Sink / Caller / Lock Audit Matrix
| Hop Role | Symbol & `file:lines` | Clears / Guards State? | Exact Observation |
|---|---|---|---|
| Caller | `TESSaveLoadGame::SaveGame` (`TESSaveLoadGame.cpp:933`) | `NO` | Invokes `SaveHeader` before `SaveGlobalData:7235` (which checks `!pworld && !pcell`). |
| Reader (`main`) | `TESSaveLoadGame::ReadSaveGameData` (`TESSaveLoadGame.cpp:6123-6146`) | `NO` | Reads `cPlayerNameLength` / `cLocationNameLength` raw bytes without NUL-termination; if `cPlayerNameLength == 0`, leaves `apPlayerName` uninitialized. |
| Reader (PR `#144`) | `TESSaveLoadGame::ReadSaveGameData` (`pr_diff_AU-1A-1.txt:1630-1633`) | `REJECTS` | `readName` checks `!name[length - 1]`, rejecting any `.ess` written by `SaveHeader` when `strlen >= 256` as corrupt! |
| Excluded (`FP-004`) | `TESSaveLoadGame::CleanupLoadSave` (`TESSaveLoadGame.cpp:5044-5045`) | `CALLER-GUARDED` | Every Windows caller (`SaveGame:1114`, `LoadGame:1387`) passes a `BSFile` from `PrepForLoadSave` or `BuildSaveGameList`, all guaranteed to end in `".ess"` (`strlen >= 4`). |

### Block 5: Step-by-Step Chronological Trigger Witness (`T0..Tk`)
- `T0`: A mod `.esp` defines a cell `FULL` name of `256` characters (or OBSE script runs `player.SetName <256-char string>` — `BSStringT<char>` supports up to 65,535 bytes).
- `T1`: Player executes `save test` -> `SaveGame` -> `SaveHeader:6862` (or `6871`).
- `T2`: `UInt8 cLength = 256 + 1` wraps modulo 256 to `1`; `SaveHeader:6939` writes `[0x01, name[0]]` — a 1-byte **non-NUL-terminated** string!
- `T3`: Open Load Menu (or run `load test`): on `origin/main`, `ReadSaveGameData:6125` copies 1 byte without NUL into uninitialized stack `char pPlayername[0x12C]`, causing `LoadMenu.cpp:145` `sprintf(TempString, ...)` to read/copy up to 300+ bytes of uninitialized stack memory and overflow `TempString[0x12C]`. On PR `#144`, `ReadSaveGameData` rejects the freshly created `.ess` as corrupt!

### Block 6: Sibling & Ripple-Surface Inventory
- **Horizontal Siblings:** `SavePluginList:4108` had the analogous `UInt8 ilength = strlen(pfileName)` truncation (addressed by PR `#71`), while `SaveHeader:6862,6871` remains unfixed.
- **Sink Call-Site Siblings:** `GenerateSaveGameFileName:4827` null-checks `pPlayer->GetParentCell()`, whereas `SaveHeader:6868` omits the check.

### Block 7: Best Counter-Arguments & Open Uncertainties for Stage-3 Review
- Vanilla character creation caps player names shorter than 255 chars and vanilla cell `FULL` names are `< 64` chars, so hitting `strlen >= 255` requires a modded `.esp` cell name or OBSE `SetName`/`SetCellFullName` (consistent with `PB-004`/`MOD_LIMITS` & `PB-011` OBSE runtime).
- `pPlayer->GetParentCell() == nullptr` during `SaveGame` is rare (normally only possible if console `save` is invoked while the player is detached from a parent cell before `SaveGlobalData:7235` would report `Error`).
- `CleanupLoadSave:5045` was rigorously checked and excluded (`FP-004` caller-enforced `.ess` suffix on Windows x64).
