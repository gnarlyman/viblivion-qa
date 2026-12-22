## EVIDENCE_PACKET: PKT-au1a2-08

### Block 1: Header & Deduplication Metadata
- **Packet ID:** `PKT-au1a2-08`
- **Merged Stage-1 Leads:** `["AU-1A-2-L12"]`
- **Playbook Rule & Axes:** `PB-006` (`MOD_LIMITS`)
- **Primary Location & Symbol:** `src/TESShared/TESDataHandler.cpp:1028-1051` (`TESDataHandler::BuildFileList`)
- **Impact Class:** `INFINITE_LOOP_HANG`
- **`pr_relation`:** `OVERLAPS_OPEN_PR(#147, #148)_STILL_PRESENT` *(PR `#147` only swaps `FindFirstFileA` -> `port::FindFirstFileModA`; PR `#148` adds cycle detection in `ApplyLoadOrder()` inside `CompileFiles()`, which runs AFTER `BuildFileList()` has ALREADY hung forever at `:1028-1051`, even for unchecked/unlisted `.esm` files in `Data\`!)*

### Block 2: Defect Claim & Violated Engine Invariant
`TESDataHandler::BuildFileList()` topologically reorders all `.esm` files present in `Data\` by moving any master `pmaster` appearing at or after `pNode` to the head of `pNode` and **not advancing `pNode` whenever `bMoved == true`**. Because `pNode->IsInList(pmaster)` includes `pNode->m_item` itself (`pmaster == pfile`) and there is no visited set or iteration bound:
1. Any `.esm` in `Data\` listing itself in `MAST` removes and re-inserts itself at `pNode`, setting `bMoved = true` on every iteration -> deterministic startup infinite loop.
2. Any cyclic pair/chain of `.esm` files in `Data\` (`A.esm` depends on `B.esm`, `B.esm` depends on `A.esm`) ping-pongs `[A, B] -> [B, A] -> [A, B]` forever -> deterministic startup infinite loop.
3. Because `BuildFileList` scans ALL `.esm` files in `Data\` before `Plugins.txt` or PR `#148`'s `Loadorder.ini` is consulted, even an **unchecked/disabled** `.esm` in `Data\` hangs `Oblivion64.exe` before the main menu loads.
*(Secondary defects in `BuildFileList`: `:909` `pNode->RemoveHead()` leaks rejected `TESFile*`; `:1021` `delete pfile` runs with `bClearingData == false`, so `CloseTES()` returns early at `TESFile.cpp:694` without freeing `m_pFile`/`pDecompressedFormBuffer`.)*

### Block 3: Verbatim Primary & Multi-Hop Code Slices

`src/TESShared/TESDataHandler.cpp:1028-1057`:
```cpp
    for (BSSimpleList<TESFile*>* pNode = GetFileList(); pNode && !pNode->IsEmpty();)
    {
        TESFile* pfile = pNode->m_item;
        bool bMoved = false;
        if (pfile->GetMaster())
        {
            pfile->GenIndexTable(GetFileList(), false);
            for (UInt32 i = 0; i < pfile->GetMasterCount(); i++)
            {
                TESFile* pmaster = pfile->GetIndexFile(i + 1);
                if (!pmaster)
                    continue;
                if (!pNode->IsInList(pmaster))
                    continue;
                pNode->Remove(pmaster);
                pNode->AddHead(pmaster);
                bMoved = true;
            }
        }
        if (!bMoved)
            pNode = pNode->m_pkNext;
    }
    for (BSSimpleList<TESFile*>* pNode = GetFileList(); pNode && !pNode->IsEmpty(); pNode = pNode->m_pkNext)
        pNode->m_item->GenIndexTable(GetFileList(), false);
    for (BSSimpleList<TESFile*>* pNode = GetFileList(); pNode && pNode->GetItem(); pNode = pNode->m_pkNext)
        pNode->m_item->CloseTES();
    return true;
```

`src/TESShared/TESDataHandler.cpp:898-913` & `1011-1024` (secondary leak / skipped cleanup):
```cpp
            if (result)
                pNode->RemoveHead();
            else
                pNode = pNode->m_pkNext;
```
```cpp
        if (hFind == INVALID_HANDLE_VALUE)
        {
            if (!pCheck->GetNext() && pPrevNode)
            {
                pPrevNode->Remove(pfile);
                pCheck = pPrevNode->m_pkNext;
            }
            else
                pCheck->RemoveHead();
            delete pfile;
        }
```

`src/TESShared/TESFile.cpp:692-699`:
```cpp
bool TESFile::CloseTES()
{
    if (pDataHandler && !pDataHandler->GetClearingData())
        return true;
    CloseAllOpenGroups();
    ReleaseFileStream();
```

### Block 4: Complete Sink / Caller / Lock Audit Matrix
| Hop Role | Symbol & `file:lines` | Clears / Guards State? | Exact Observation |
|---|---|---|---|
| Startup caller | `TES::TES -> pDataHandler->BuildFileList` (`TES.cpp:4685`) | `NO` | Runs unconditionally on every launch before `Plugins.txt` / `Loadorder.ini` / `CompileFiles` |
| Reload caller | `TESSaveLoadGame::RevertCurrentChanges` (`TESSaveLoadGame.cpp:6434`) | `NO` | Calls `pDataHandler->BuildFileList("Data\\")` |
| PR `#148` order | `TESDataHandler::ApplyLoadOrder` (`pr_diff_AU-1A-2.txt`, `CompileFiles`) | `NO` (too late) | Only runs inside `CompileFiles()`, AFTER `BuildFileList()` has already hung forever |

### Block 5: Step-by-Step Chronological Trigger Witness (`T0..Tk`)
- **T0:** Place a minimal `.esm` (`TES4` flag `0x01` Master) named `SelfMaster.esm` in `Data\` with a single `MAST` subrecord `"SelfMaster.esm\0"` (or two `.esm` files `CycleA.esm` <-> `CycleB.esm`). Do NOT even enable it in `Plugins.txt`.
- **T1:** Launch `Oblivion64.exe`. `TES::TES` (`TES.cpp:4685`) calls `pDataHandler->BuildFileList("Data\\")`.
- **T2:** `BuildFileList` discovers `SelfMaster.esm` (`GetMaster() == true`) and inserts it into `listFiles`.
- **T3:** At `TESDataHandler.cpp:1028`, when `pNode->m_item == SelfMaster.esm`, `GenIndexTable` maps `GetIndexFile(1)` to `SelfMaster.esm`. `pNode->IsInList(SelfMaster.esm)` returns `true`.
- **T4:** `pNode->Remove(SelfMaster.esm)` and `pNode->AddHead(SelfMaster.esm)` leave `pNode->m_item == SelfMaster.esm` and set `bMoved = true`. `pNode` never advances — `Oblivion64.exe` hangs permanently at 100% CPU before reaching the main menu (both on `main` and with PR `#148` applied!).

### Block 6: Sibling & Ripple-Surface Inventory
- **PR `#148` Contrast:** PR `#148`'s `ApplyLoadOrder()` explicitly handles both self-masters (`if (!_stricmp(pName, pFile->GetFilename())) continue;`) and cycles (`if (uiChosen == 0xFFFFFFFF) { Warning("...cycle"); break; }`), proving cyclic/self-master load orders are a real concern actively targeted by upstream — yet `BuildFileList()` runs first and hangs before `ApplyLoadOrder()` is ever reached!
- **PR `#71` Partial Mitigation of Secondary Leak:** PR `#71` adds `ReleaseFileStream()` to `~TESFile()`, mitigating the `m_pFile` handle leak on `delete pfile` (`:1021`), but does not touch the `:1028-1051` infinite loop.

### Block 7: Best Counter-Arguments & Open Uncertainties for Stage-3 Review
- Requires a self-master or cyclically dependent `.esm` file to exist in `Data\` (note: `.esp` files without the `0x01` Master header flag skip `:1034 if (pfile->GetMaster())`). Because modders/tools occasionally create circular ESM dependencies or drop broken ESMs in `Data\` while leaving them disabled in `Plugins.txt`/`Loadorder.ini`, hanging even on *disabled* `.esm` files (and defeating PR `#148`'s cycle detector) is a crisp, high-value defect.

---
