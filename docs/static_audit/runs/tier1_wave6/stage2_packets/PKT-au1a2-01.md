## EVIDENCE_PACKET: PKT-au1a2-01

### Block 1: Header & Deduplication Metadata
- **Packet ID:** `PKT-au1a2-01`
- **Merged Stage-1 Leads:** `["AU-1A-2-L01"]`
- **Playbook Rule & Axes:** `PB-006` (`MOD_LIMITS`, `BUFFER_ARITHMETIC`)
- **Primary Location & Symbol:** `src/TESShared/TESDataHandler.cpp:1120-1153` (`TESDataHandler::CompileFiles`)
- **Impact Class:** `PREMATURE_SILENT_EXIT` *(Stage-1 overclaimed `HEAP_STACK_OVERFLOW` — see Block 2 & Block 7)*
- **`pr_relation`:** `COVERED_BY_OPEN_PR(#71)` *(PR `#71` expands `pFileIndex[0xFFFFF]`, widens `cCompileIndex` to `UInt32`, and moves the slot-exhaustion check before storing with `return false`.)*

### Block 2: Defect Claim & Violated Engine Invariant
`TESDataHandler::pFileIndex[255]` (`TESDataHandler.h:384`) and `TESDataHandler::GetCompiledFile` (`index <= 0xFE`, `TESDataHandler.cpp:2144`) allocate **255** valid plugin compile slots (`0x00..0xFE`, reserving `0xFF` for runtime-created forms). In `TESDataHandler::CompileFiles`, the registration loop stores `loadedFiles[iNumCompile] = pfile`, post-increments `iNumCompile++`, and immediately tests `if (iNumCompile >= 0xFF) Error("Too many selected files to compile!");` without breaking/returning. On Windows x64 (`OBLIVION_VERSION >= 1.1`), `Error()` dispatches through global `g_kMessageHandler` to `MessageHandler::Error()`, which calls `ExitProcess(0)` with no log or dialog. Thus: (1) Stage-1's claimed OOB write to `pFileIndex[255]` cannot execute while `g_kMessageHandler` is live because `ExitProcess(0)` fires at `iNumCompile == 254 -> 255`; (2) however, selecting **255** valid plugins (`0x00..0xFE`, the nominal 255-plugin ceiling) hits `iNumCompile == 255 >= 0xFF` on the 255th plugin and silently kills `Oblivion64.exe` with exit code `0` (effective ceiling reduced to 254).

### Block 3: Verbatim Primary & Multi-Hop Code Slices

`src/TESShared/TESDataHandler.h:382-398`:
```cpp
private:
    UInt32 iNumCompile;             // 8D0 number of loaded files. Name src: OR PDB
    TESFile* pFileIndex[255];       // 8D4 loaded files by compile index. Name src: OR PDB
    bool bMasterSave;              // CD0 Name src: OR PDB. Name src: OR PDB
    bool bSaveLoadGame;            // CD1 Name src: OR PDB. Name src: OR PDB
#if OBLIVION_VERSION < OBLIVION_1_2_0214
    bool bSaveLoad;                 // CCA in 1.0/1.1. Name src: inferred
#endif
    bool bAutoSaving;            // CD2 Name src: OR PDB. Name src: OR PDB
    bool bExportingPlugin;       // CD3 Name src: OR PDB. Name src: OR PDB
    bool bClearingData;             // CD4 Name src: OR PDB. Name src: OR PDB
    bool bHasDesiredFiles;       // CD5 Name src: OR PDB. Name src: OR PDB
    bool bCheckingModels;        // CD6 Name src: OR PDB. Name src: OR PDB
    bool bLoadingFiles;          // CD7 Name src: OR PDB. Name src: OR PDB
```

`src/TESShared/TESDataHandler.cpp:1120-1153`:
```cpp
    TESFile** loadedFiles = (TESFile**)pFileIndex;
    for (BSSimpleList<TESFile*>* node = pList; node; node = node->m_pkNext)
    {
        TESFile* pfile = node->m_item;
        if (!pfile)
            break;
        if (!pfile->GetChecked())
            continue;
        if (!pfile->GetMaster() && !bMasterSave && pfile->MastersChanged())
        {
            warned = true;
            Warning(sMasterMismatch.uValue.str, pfile->GetFilename());
        }
        if (pfile->GetActive())
        {
            pActiveFile = pfile;
            continue;
        }
        loadedFiles[iNumCompile] = pfile;
        pfile->SetCompileIndex((UInt8)iNumCompile++);
        if (iNumCompile >= 0xFF)
            Error("Too many selected files to compile!");
    }
    iNextID = 0xFF000800;
    if (warned)
        Warning(sGMMismatch.uValue.str);
    MessageHandler::SetDisableWarningMessageBox(savedWarnings);
    if (pActiveFile)
    {
        loadedFiles[iNumCompile] = (TESFile*)pActiveFile;
        ((TESFile*)pActiveFile)->SetCompileIndex((UInt8)iNumCompile++);
        if (iNumCompile >= 0xFF)
            Error("Too many selected files to compile!");
    }
```

`src/TESShared/TESDataHandler.cpp:2142-2147`:
```cpp
TESFile* TESDataHandler::GetCompiledFile(SInt32 index)
{
    if (index >= 0 && (UInt32)index <= 0xFE)
        return ((TESFile**)pFileIndex)[index];
    return 0;
}
```

`src/Oblivion/AI/PlayerCharacter.cpp:527-532`:
```cpp
void Error(const char* format, ...)
{
    va_list args;
    va_start(args, format);
    MessageHandler::VSend(M_ERROR, format, args);
}
```

`src/TESShared/MessageHandler.cpp:284-293` & `830-845`:
```cpp
void MessageHandler::Error(const char* apMessage)
{
#if OBLIVION_VERSION < OBLIVION_1_1_425
    // 1.0: log and show the error before exiting; 1.1.511 and 1.2 just exit.
    WriteFile(GetWarningFileName(), apMessage, false);
    OutputDebugStringA(apMessage);
    DoMessageBox(apMessage, "Error", 0x2010);
#endif
    ExitProcess(0);
}
```
```cpp
    if (pHandler)
    {
        SInt32 iLength = vsprintf(acBuffer, apMessage, aList);
        if (iLength >= 0)
        {
            if (acBuffer[iLength - 2] != '\r' || acBuffer[iLength - 1] != '\n')
                strcat(acBuffer, "\r\n");
            switch (aeType)
            {
            case M_ERROR:
                pHandler->Error(acBuffer);
                break;
```

### Block 4: Complete Sink / Caller / Lock Audit Matrix
| Hop Role | Symbol & `file:lines` | Clears / Guards State? | Exact Observation |
|---|---|---|---|
| Entry caller | `Main::Init` (`Main.cpp:3259`) | `NO` | Loads `Plugins.txt` and calls `pDataHandler->CompileFiles(false, false)` |
| Reload caller | `TESSaveLoadGame::RevertCurrentChanges` (`TESSaveLoadGame.cpp:6447`) | `NO` | Calls `CompileFiles(false, false)` |
| Global handler | `g_kMessageHandler` (`Defines.cpp:17`, `MessageHandler.cpp:346`) | `YES` (terminates) | Sets `MessageHandler::pHandler = &g_kMessageHandler` before `WinMain`; no subclass overrides `Error` |
| Fatal sink | `MessageHandler::Error` (`MessageHandler.cpp:284-293`) | `YES` (`ExitProcess(0)`) | Prevents OOB write to `loadedFiles[255]`, but aborts silently on the 255th valid plugin (`0xFE`) |

### Block 5: Step-by-Step Chronological Trigger Witness (`T0..Tk`)
- **T0:** Configure `Plugins.txt` with `Oblivion.esm` + 254 minimal dummy `.esp` plugins (total 255 plugins, occupying valid compile indices `0x00..0xFE`).
- **T1:** Launch `Oblivion64.exe`. `Main.cpp:3259` invokes `TESDataHandler::CompileFiles(false, false)`.
- **T2:** On the 255th plugin (`iNumCompile == 254`), `TESDataHandler.cpp:1138-1139` writes `loadedFiles[254] = pfile` (valid last slot of `pFileIndex[255]`) and increments `iNumCompile` to `255` (`0xFF`).
- **T3:** `TESDataHandler.cpp:1140` evaluates `if (iNumCompile >= 0xFF)` -> `true` (`255 >= 255`), invoking `Error("Too many selected files to compile!")`.
- **T4:** `Error()` -> `MessageHandler::VSend(M_ERROR, ...)` -> `MessageHandler::Error()` (`MessageHandler.cpp:292`) calls `ExitProcess(0)`, silently terminating `Oblivion64.exe` with exit code `0` and zero diagnostics instead of loading the 255th slot (`0xFE`).

### Block 6: Sibling & Ripple-Surface Inventory
- **Horizontal Siblings:** `TESDataHandler.cpp:1149-1152` (`pActiveFile` branch) has the exact same post-increment `>= 0xFF` check (dormant in `Oblivion64.exe` since `pActiveFile == nullptr`). `TESDataHandler.cpp:2144` (`GetCompiledFile`) permits `index <= 0xFE` (255 entries), confirming `0xFE` was intended to be valid.
- **Open PR `#71` Diff Verification:** PR `#71` replaces `pFileIndex[255]` with `pFileIndex[0xFFFFF]`, widens `cCompileIndex` to `UInt32`, and checks `slot == PluginFormID::Invalid` *before* storing, returning `false` cleanly.

### Block 7: Best Counter-Arguments & Open Uncertainties for Stage-3 Review
1. **No memory corruption on Windows x64:** Because `g_kMessageHandler` sets `MessageHandler::pHandler` during static init and `MessageHandler::Error()` unconditionally calls `ExitProcess(0)`, Stage-1's claimed OOB write to `pFileIndex[255]` / `bMasterSave..bLoadingFiles` is unreachable on `Oblivion64.exe`.
2. **Vanilla intentional 254-plugin behavior vs bug:** Retail 1.2.0416 has the identical `if (iNumCompile >= 0xFF)` check after `iNumCompile++` (Wait: 255 plugins `0x00..0xFE` triggers it on vanilla too, leaving `0xFE` unusable because `iNumCompile` becomes `255` right after assigning index `254`!). Stage-3 should decide whether this off-by-one silent `ExitProcess(0)` at 255 plugins merits a `COVERED_BY_OPEN_PR(#71)` `S-n` row (mod-limit ceiling `PB-006`) or `REJECT` as vanilla behavior.

---
