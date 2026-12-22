## EVIDENCE_PACKET: PKT-au1a1b-10

### Block 1: Header & Deduplication Metadata
- **Packet ID:** `PKT-au1a1b-10`
- **Merged Stage-1 Leads:** `["AU-1A-1b-L11"]`
- **Playbook Rule & Axes:** `PB-004` (`BUFFER_ARITHMETIC`)
- **Primary Location & Symbol:** `src/TESShared/TESSaveLoadGame.cpp:4909-4911` (`TESSaveLoadGame::DisplayDebugText`), `src/TESShared/TESSaveLoadGame.cpp:727-793` (`SaveStats::PrintStats`), & `src/TESShared/TESSaveLoadGame.cpp:7987-8330` (`TESSaveLoadGame::BuildChangesString`)
- **Impact Class:** `HEAP_STACK_OVERFLOW`
- **`pr_relation`:** `NONE` *(Untouched by PRs `#71`, `#115`, `#144`. Distinct from `S-51` / `G-174` which tracks `Main::DisplayDebugText` `acText[200]` in `Main.cpp`.)*

### Block 2: Defect Claim & Violated Engine Invariant
`TESSaveLoadGame::BuildChangesString(char* apString, ...)` appends every set change-flag description via unbounded `strcat`, yet BOTH of its callers pass a fixed 500-byte stack buffer:
1. `TESSaveLoadGame::DisplayDebugText` (`4909-4910`, directly reachable in unmodified `Oblivion64.exe` via console `sdt 29` + `tdt` per `Main.cpp:2330`) passes `char acBuffer[500]` with `abVerbose = true`. For a `Character` (`ucType == 0x32`), the verbose flag strings sum to **893 bytes** (+ NUL = 894 bytes), overflowing `acBuffer[500]` once ~17 flags are set.
2. `SaveStats::PrintStats` (`727-793`, directly reachable via console `save <name> 1`) passes `char changesString[500]` with `abVerbose = false`, where `CHANGES_APPEND_PADDED()` pads **every single flag** to `>= 26` characters (`20` flags = `520` bytes, max `~780` bytes -> overflows `changesString[500]`), and then formats `"  %08X %5i %08X %2i %-40s- %s\r\n"` (`>= 67` prefix bytes) into `char message[520]` — overflowing `message[520]` at just **17 flags**! *(Note: Stage-1's secondary concern about `tempString[50]` at line `8264` was disproved: `PackageTypeNames[33]` max length is 22 chars `"Summon Creature Defend"`, producing `<= 38` bytes.)*

### Block 3: Verbatim Primary & Multi-Hop Code Slices

```cpp
// src/Oblivion/Misc/Main.cpp:2329-2331 (Main::DisplayDebugText — reachable via console `sdt 29` + `tdt`)
    case 29:
        TESSaveLoadGame::DisplayDebugText(Main::pDebugTextReference, iLine, &iYLeft, &iYRight);
        break;
```

```cpp
// src/TESShared/TESSaveLoadGame.cpp:4879-4916 (TESSaveLoadGame::DisplayDebugText)
void TESSaveLoadGame::DisplayDebugText(TESObjectREFR* apRef, SInt32 aiLineHeight, SInt32* apY, SInt32* apX)
{
...
    else
    {
        char acBuffer[500];
        pSaveLoadGame->BuildChangesString(acBuffer, pRef, uiFlags, pRef->GetFormType(), true);
        Interface::Print(acBuffer, (float)iDebugTextLeftRightOffset.uValue.i, (float)iY, 1, -1);
    }
```

```cpp
// src/TESShared/TESSaveLoadGame.cpp:727-795 (SaveStats::PrintStats — reachable via console `save <name> 1`)
    char message[520];
    char header[22];
    char changesString[500];
...
            pSaveLoadGame->BuildChangesString(changesString, pform, pheader->iFlags, pheader->cFormType, false);
            const char* pname = 0;
            TESFullName* pfullName = dynamic_cast<TESFullName*>(pform);
            TESObjectREFR* pref = dynamic_cast<TESObjectREFR*>(pform);
            if (pform)
            {
                if (pref)
                    pname = pref->GetFullName();
                if (pfullName && (!pname || !strcmp(pname, "")))
                {
                    pname = pfullName->GetFullName();
                }
                if (!pname || !strcmp(pname, ""))
                    pname = pform->GetFormEditorID();
                sprintf(message, "  %08X %5i %08X %2i %-40s- %s\r\n", pheader->iFormID, pheader->iSize,
                    pheader->iFlags, pheader->cVersion, pname, changesString);
            }
```

```cpp
// src/TESShared/TESSaveLoadGame.cpp:7961-7988 (BuildChangesString macros — unbounded strcat & 26-char padding)
#define CHANGES_APPEND_PADDED()                         \
    {                                                   \
        while (strlen(tempString) < 25)                   \
            strcat(tempString, " ");                      \
        strcat(tempString, " ");                          \
        strcat(apString, tempString);                     \
    }

#define CHANGES_ENTRY(mask, name, label)                                    \
    if (aiFlags & (mask))                                                   \
    {                                                                       \
        if (abVerbose)                                                      \
            strcat(apString, name);                                         \
        else                                                                \
        {                                                                   \
            sprintf(tempString, label, CHANGES_SAVE_SIZE(mask));              \
            CHANGES_APPEND_PADDED();                                        \
        }                                                                   \
    }

void TESSaveLoadGame::BuildChangesString(char* apString, TESForm* apForm, UInt32 aiFlags, UInt8 acFormType,
    bool abVerbose)
```

### Block 4: Complete Sink / Caller / Lock Audit Matrix
| Hop Role | Symbol & `file:lines` | Clears / Guards State? | Exact Observation |
|---|---|---|---|
| Caller 1 | `Main::DisplayDebugText` (`Main.cpp:2330`) -> `TESSaveLoadGame::DisplayDebugText` (`TESSaveLoadGame.cpp:4909-4910`) | `NO` | Passes `char acBuffer[500]` to `BuildChangesString(..., true)` (max output 894 bytes for `Character`). |
| Caller 2 | `Script::SaveGame` (`TESScriptFunctions.cpp:656`, `iflag != 0`) -> `SaveGame` -> `SaveStats::PrintStats` (`TESSaveLoadGame.cpp:727-793`) | `NO` | Passes `char changesString[500]` (`abVerbose = false`, 26 B/flag -> max ~780 B), then `sprintf` into `char message[520]` (overflows at just 17 flags!). |

### Block 5: Step-by-Step Chronological Trigger Witness (`T0..Tk`)
- `T0` (Fastest repro — `SaveStats::PrintStats`): Load any mid-game save (or accumulate 17+ change flags on an NPC/Player via gameplay/console: move, scale, inventory, equipment, modifiers, crime gold, persuasion, disposition, package, disable/enable, etc.).
- `T1`: Run console command `save stattest 1` (`TESScriptFunctions.cpp:656` passes `abLogStats = true`).
- `T2`: `SaveGame` invokes `m_pSaveLoadStats->PrintStats(...)` (`TESSaveLoadGame.cpp:779-793`).
- `T3`: `BuildChangesString(changesString, ..., false)` writes `>= 468` bytes into `changesString[500]` (overflowing `changesString[500]` at 20 flags), and `sprintf(message, "  %08X %5i %08X %2i %-40s- %s\r\n", ...)` writes `>= 535` bytes into `char message[520]` -> deterministic stack buffer overflow (`0xC0000409` `/GS` crash).
- `T4` (Second repro — `DisplayDebugText`): Select that actor in console (`prid <refid>`), run `sdt 29`, then `tdt` -> `DisplayDebugText:4910` writes `> 500` bytes into `char acBuffer[500]` -> stack smash.

### Block 6: Sibling & Ripple-Surface Inventory
- **Horizontal Siblings:** `TESSaveLoadGame::DisplayDebugText` (`4886`) also lacks a null check on `apRef` if `Main::pDebugTextReference` is null (Wait: check `Main::DisplayDebugText` top guard before claiming — not claimed here). `SaveStats::PrintStats:720-721` also overflows `char szFileName[MAX_PATH]` (covered in `PKT-au1a1b-05`).
- **Sink Call-Site Siblings:** Every caller of `BuildChangesString` (only 2 in the entire codebase: `779` and `4910`) passes `char[500]`, so both are vulnerable.

### Block 7: Best Counter-Arguments & Open Uncertainties for Stage-3 Review
- Requires a single actor to accumulate ~17+ simultaneous change flags (`SaveStats::PrintStats` `message[520]` overflows at 17 flags, `changesString[500]` at 20 flags, `DisplayDebugText` `acBuffer[500]` at ~17 verbose flags). In a real playthrough (especially on `PlayerCharacter` or frequently interacted NPCs, or trivially via console commands), 17+ flags on an actor is realistic (`FORM_FLAGS`, `MOVE`, `HAVOK_MOVE`, `CELL_CHANGED`, `SCALE`, `ANIMATION`, `INVENTORY`, `SCRIPT`, `EQUIPMENT`, `GAME/SCRIPT/MAGIC_MODIFIERS`, `DISPOSITION`, `PERSUASION`, `CRIMEGOLD`, `LIFESTATE`, `PACKAGE` flags, `OBLIVION_ENTRY`, `INVESTMENTGOLD`).
- `tempString[50]` at line `8264` is NOT a bug for valid `PackageTypeNames` (max 22 chars) and is explicitly excluded from the claim.

---
