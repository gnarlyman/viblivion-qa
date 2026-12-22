## EVIDENCE_PACKET: PKT-au1b2-06

### Block 1: Header & Deduplication Metadata
- **Packet ID:** `PKT-au1b2-06`
- **Merged Stage-1 Leads:** `["AU-1B-2-L11"]`
- **Playbook Rule & Axes:** `PB-004` / `PB-012` (`BUFFER_ARITHMETIC`, `MOD_LIMITS`)
- **Primary Location & Symbol:** `src/TESShared/TESObjectREFR.cpp:7795-7801,7582-7586,6542-6565,6592-6613,4541-4572` (`Activate`, `ReplaceModel`, `InitAnimation`, `GetFormDetailedString`)
- **Impact Class:** `HEAP_STACK_OVERFLOW`
- **`pr_relation`:** `NONE` *(Checked `new-coke/viblivion#71`, `gnarlyman/viblivion#15`, and `ISSUE_TRACKER.md` — distinct from `G-166`/`G-169`/`G-174`/`S-43`/`S-52`.)*

### Block 2: Defect Claim & Violated Engine Invariant
**Violated Invariant:** All `sprintf`/`strcpy`/`strcat` formatting of plugin- or OBSE-controlled strings (`TESFullName`, `TESModel`, `NIFZ` filenames, `TESObjectCELL`/`TESWorldSpace` editor IDs) into fixed 260-byte (`MAX_PATH`) stack buffers must be length-bounded, and `strrchr(path, '\\')` on raw `TESModel::GetModel()` paths must be null-checked before `strcpy(pslash + 1, ...)`.
**Mechanism:** (1) `TESObjectREFR::Activate` (`7795-7801`) runs unbounded `sprintf` into `char tempString[MAX_PATH]` (`260` B) with two uncapped `TESFullName` strings whenever the activated reference is console-selected (`Interface::GetTargetREFR() == this`) -> deterministic `/GS` stack smash (`0xC0000409`); (2) `TESObjectREFR::ReplaceModel` (`7582-7586`) runs unbounded `strcpy` of uncapped `pcreature->GetModel()` into `char pfullPathFilename[260]` and immediately executes `strcpy(pslash + 1, pcreatureFileList->m_item)` with NO null check on `pslash = strrchr(..., '\\')` (writing to `0x1` -> `0xC0000005` on any backslash-free creature model path, or overflowing stack on long paths); (3) `InitAnimation` (`6542-6565`, `6592-6613`) and `GetFormDetailedString` (`4541-4572`) similarly perform unbounded `strcpy`/`strcat`/`sprintf` into `char[260]` stack buffers. *(Note: `strrchr` in `InitAnimation:6547,6596` is NOT null because `"Data\\Meshes\\"` is prepended.)*

### Block 3: Verbatim Primary & Multi-Hop Code Slices

```cpp
// src/TESShared/TESObjectREFR.cpp:7795-7801 (Activate — unbounded sprintf into char[MAX_PATH])
            if (Interface::GetTargetREFR() == this)
            {
                char tempString[MAX_PATH];
                sprintf(tempString, "'%s' activated %s '%s'", TESFullName::GetFullName(apActionRef->GetObjectReference()), GetObjectReference()->GetFormTypeString(),
                    TESFullName::GetFullName(GetObjectReference()));
                Interface::PrintLine(tempString);
            }
```

```cpp
// src/TESShared/TESObjectREFR.cpp:7582-7586 (ReplaceModel — unbounded strcpy + unchecked strrchr -> 0x1 write)
                char pfullPathFilename[260];
                strcpy(pfullPathFilename, pcreature->GetModel());
                char* pslash = strrchr(pfullPathFilename, '\\');
                strcpy(pslash + 1, pcreatureFileList->m_item);
```

```cpp
// src/TESShared/TESObjectREFR.cpp:6542-6565 (InitAnimation CREA — unbounded strcat/strcpy into char[260])
        char path[260];
        if (GetHealth() > 0.0f)
            pfileList = pModelLoader->BuildKFFileList(creature->GetModel(), 0);
        else
        {
            strcpy(path, "Data\\");
            strcat(path, "Meshes");
            strcat(path, "\\");
            strcat(path, TESModel::GetModel(GetObjectReference()));
            char* pslash = strrchr(path, '\\');
            strcpy(pslash, "\\Idle.KF");
            BSSimpleList<const char*>* pList = pModelLoader->BuildFileList(path, TESModel::GetModel(GetObjectReference()), 0);
            strcpy(pslash, "\\Death.KF");
            pfileList = pModelLoader->BuildFileList(path, TESModel::GetModel(GetObjectReference()), pList);
        }
        ...
        if (GetHealth() > 0.0f)
        {
            if (creature->HasKFFiles())
            {
                strcpy(path, creature->GetModel());
```

```cpp
// src/TESShared/TESObjectREFR.cpp:4541-4572 (GetFormDetailedString — unbounded sprintf into char[0x104])
void TESObjectREFR::GetFormDetailedString(BSStringT<char>& aString)
{
    char pbasestring[0x104];
    char pworldstring[0x104];
    char pcellstring[0x104];
    pbasestring[0] = 0;
    TESBoundObject*pbase = GetObjectReference();
    if (pbase)
        sprintf(pbasestring, " to %s form '%s' (%08X)", TESForm::GetFormTypeString(pbase->GetFormType()),
            pbase->GetFormEditorID(), pbase->GetFormID());
    pworldstring[0] = 0;
    TESObjectCELL* pcell = pParentCell;
    if (!pcell)
        pcell = GetSaveParentCell();
    if (pcell)
    {
        TESWorldSpace* pworld = pcell->GetWorldSpace();
        if (pworld)
            sprintf(pworldstring, " in WorldSpace '%s' (%08X)", pworld->GetFormEditorID(), pworld->GetFormID());
    }
    TESObjectCELL* pOwnCell = this->pParentCell;
    pcellstring[0] = 0;
    if (pOwnCell)
    {
        if (pOwnCell->GetInterior())
            { UInt32 uiID = pOwnCell->GetFormID(); sprintf(pcellstring, " in Cell '%s' (%08X)", pOwnCell->GetFormEditorID(), uiID); }
        else
        {
            sprintf(pcellstring, " in Cell '%s' (%08X) (%i, %i)", pOwnCell->GetFormEditorID(), pOwnCell->GetFormID(),
                pOwnCell->GetDataX(), pOwnCell->GetDataY());
        }
    }
    aString.SPrintF("%s Form '%s' (%08X)%s%s%s", TESForm::GetFormTypeString(cFormType), "", GetFormID(), pbasestring,
        pcellstring, pworldstring);
}
```

```cpp
// src/TESShared/TESFullName.cpp:31-35 & src/TESShared/TESModel.cpp:388-392 (Zero length cap on load)
    char* pMessage = (char*)_alloca(apFile->GetChunkSize());
    apFile->GetChunkData(pMessage, 0);
    apFullName->SetFullName(pMessage);
...
    char* pmessage = (char*)_alloca(apFile->GetChunkSize());
    apFile->GetChunkData(pmessage, 0);
    apModel->SetModel(pmessage);
```

### Block 4: Complete Sink / Caller / Lock Audit Matrix
| Hop Role | Symbol & `file:lines` | Clears / Guards State? | Exact Observation |
|---|---|---|---|
| Data Source 1 | `TESFullName::Load` (`TESFullName.cpp:32-34`) / OBSE `SetName` | `NO` | Passes `maxSize = 0` (uncapped) into `GetChunkData`; `BSStringT<char>` stores arbitrary length (`<= 65535`). |
| Data Source 2 | `TESModel::Load` (`TESModel.cpp:389-391`) | `NO` | Passes `maxSize = 0` (uncapped) into `GetChunkData`; no `MAX_PATH` or backslash enforcement. |
| Overflow Sink 1 | `TESObjectREFR::Activate` (`TESObjectREFR.cpp:7797-7800`) | `NO` | Unbounded `sprintf` into `char tempString[260]` when ref is console-selected (`prid` / click). |
| Null+Overflow Sink 2 | `TESObjectREFR::ReplaceModel` (`TESObjectREFR.cpp:7582-7586`) | `NO` | Unchecked `strrchr` -> `strcpy((char*)0x1, ...)` (`0xC0000005`) on backslash-free creature model path + unbounded `strcpy` stack smash (`0xC0000409`). |
| Overflow Sink 3 | `TESObjectREFR::InitAnimation` (`TESObjectREFR.cpp:6542-6565,6592-6613`) | `NO` | Unbounded `strcat`/`strcpy` of `TESModel` path into `char path[260]`. |
| Overflow Sink 4 | `TESObjectREFR::GetFormDetailedString` (`TESObjectREFR.cpp:4541-4572`) | `NO` | Unbounded `sprintf` of `TESObjectCELL`/`TESWorldSpace` EDIDs (which ARE retained in non-CS builds) into `char[260]`. |

### Block 5: Step-by-Step Chronological Trigger Witness (`T0..Tk`)
- **T0 (Standalone zero-`.esp` witness via `Activate`):** Launch `Oblivion64.exe` into any cell containing an activator/container/NPC `R`.
- **T1:** Select `R` in console (`prid <R>`) so `Interface::GetTargetREFR() == R`, and assign a `300`-character full name to `R`'s base object via OBSE console (`eval SetName "AAAA..."`) — or load a minimal `.esp` with a 300-char `FULL` record.
- **T2:** Activate `R` (press `Space`/interact or run `activate player` in console).
- **T3:** `TESObjectREFR::Activate` (`7795-7800`) formats `"'<player>' activated <type> '<300-char name>'"` into `char tempString[260]` via `sprintf`, smashing past the stack frame and `/GS` security cookie -> deterministic `0xC0000409` (`STATUS_STACK_BUFFER_OVERRUN`).
- **T0-alt (`ReplaceModel` null+1 write):** Load a minimal `.esp` defining a `CREA` with `MODL = "skeleton.nif"` (no `'\\'`) and a `NIFZ` entry; spawn it via `player.placeatme` -> `ReplaceModel` (`7584-7585`) calls `strcpy((char*)0x1, ...)` -> immediate `0xC0000005`.

### Block 6: Sibling & Ripple-Surface Inventory
- **Horizontal Siblings:** `TESObjectREFR::InitAnimation` `NPC__ID` branch (`6592-6613`) duplicates the exact `CREA_ID` `char path[260]` overflow; `G-166` (`MagicShaderHitEffect.cpp:290`), `G-169` (`ExpressionEvaluator.cpp`), `G-174` (`Main.cpp` `DisplayDebugText`), `S-43` (`ModelLoader.cpp`), and `S-52` (`Main.cpp`) are parallel fixed-stack-buffer overflows in other units.

### Block 7: Best Counter-Arguments & Open Uncertainties for Stage-3 Review
1. **Console selection gate on `Activate`:** `TESObjectREFR::Activate:7795` requires `Interface::GetTargetREFR() == this` (an active console target, same debugging-UI reachability class as promoted `G-174`/`S-51` `sdt 0` + `tdt`). Meanwhile, `ReplaceModel` (`7582-7586`) and `InitAnimation` (`6542-6565`) require NO console interaction at all (triggered directly on loading any modded creature/NPC).
2. **`GetFormDetailedString` (`4541-4572`):** Non-CS `TESForm::GetFormEditorID()` returns `""` for base forms (`pbasestring` cannot overflow), but `TESObjectCELL` (`TESObjectCELL.cpp:997`) and `TESWorldSpace` (`TESDataHandler.cpp:2483`) DO retain full editor IDs in `Oblivion64.exe`, so `pcellstring[260]` and `pworldstring[260]` remain reachable on warning paths (`PackageList.cpp:120`, `TESParameters.cpp:153-199`).

---
