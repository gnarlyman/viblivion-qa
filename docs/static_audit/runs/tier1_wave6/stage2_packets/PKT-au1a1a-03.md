## EVIDENCE_PACKET: PKT-au1a1a-03

### Block 1: Header & Deduplication Metadata
- **Packet ID:** `PKT-au1a1a-03`
- **Merged Stage-1 Leads:** `["AU-1A-1a-L03"]`
- **Playbook Rule & Axes:** `PB-004` (`BUFFER_ARITHMETIC`, `SAVELOAD_SYMMETRY`, `MOD_LIMITS`)
- **Primary Location & Symbol:** `src/TESShared/TESSaveLoadGame.cpp:1018-1033` (`TESSaveLoadGame::SaveGame`) and sibling `:5873-5908` (`TESSaveLoadGame::UnloadForm`)
- **Impact Class:** `HEAP_STACK_OVERFLOW` & `SAVE_CORRUPTION`
- **`pr_relation`:** `OVERLAPS_OPEN_PR(#144)_STILL_PRESENT` *(Both PR `#71` and PR `#144` edit `TESSaveLoadGame::SaveGame`, but neither touches lines 1018–1033 or `UnloadForm:5873-5908`. Distinct from `S-1`, which tracks wraparound inside `ExtraDataList::GetSaveSize()` itself; this defect overflows even when `GetSaveSize()` returns an unwrapped `UInt16` in `[65492..65535]`.)*

### Block 2: Defect Claim & Violated Engine Invariant
Every saved or unloaded form's per-form heap slab (`CreateBuffer(isize)`) and `.ess` record size header (`LoadFormHeader::iSize`) must accommodate the exact sum `pform->GetSaveSize(flags) + GetInitialDataSaveSize(pform, flags)`. Both `TESSaveLoadGame::SaveGame` (`:1018-1019`) and `TESSaveLoadGame::UnloadForm` (`:5873-5874`) perform this addition in 16-bit `UInt16` precision with zero overflow check. Whenever `pform->GetSaveSize(flags)` is in `[0xFFD4..0xFFFF]` (65,492..65,535 bytes — completely valid and unwrapped on its own) and `GetInitialDataSaveSize` returns up to `0x2C` (44) bytes (`0x24` created ref, `0x2C` moved ref, `0x1C` repositioned ref, `4`/`6` cell), `isize` wraps modulo 65,536 to `[0..43]`. Wrapping to `0` silently drops the form's saved data; wrapping to `1..43` allocates a 1..43 byte heap slab via `CreateBuffer(isize)` and immediately overwrites ~64 KB past the end of the heap allocation during `SaveInitialData` + `pform->SaveGame` (deterministic `0xC0000005` under `--guard-heap 1`) while writing a corrupt truncated `isize` into the `.ess` file.

### Block 3: Verbatim Primary & Multi-Hop Code Slices

#### 1. Unchecked `UInt16` addition & undersized `CreateBuffer` in `TESSaveLoadGame::SaveGame` (`src/TESShared/TESSaveLoadGame.cpp:1017-1035`)
```cpp
            m_pCurrentlySavingFormHeader = &header;
            UInt16 isize = pform->GetSaveSize(header.iFlags);
            isize += GetInitialDataSaveSize(pform, header.iFlags);
#ifdef XENON
            WriteFileEndian(pNewFile, &isize, 2, 2);
#else
            WriteFile(pNewFile, &isize, 2);
#endif
            if (isize)
            {
                UInt8* buffer = (UInt8*)CreateBuffer(isize);
                SaveInitialData(pform, header.iFlags);
                pform->SaveGame(header.iFlags);
                if (buffer + isize != m_pBuffer)
                    MessageHandler::pHandler->Assert("SaveGame() call did not properly fill buffer.");
                SaveBuffer(pNewFile, buffer, isize);
                DestroyBuffer(buffer);
            }
            this->m_pCurrentlySavingFormHeader = 0;
```

#### 2. `GetInitialDataSaveSize` returns up to `0x2C` (44) bytes (`src/TESShared/TESSaveLoadGame.cpp:3272-3292`)
```cpp
UInt16 TESSaveLoadGame::GetInitialDataSaveSize(TESForm* apForm, UInt32 aiFlags)
{
    if (!dynamic_cast<TESObjectREFR*>(apForm))
    {
        if (dynamic_cast<TESObjectCELL*>(apForm))
        {
            if (aiFlags & 0x4000000)
                return 4;
            return (aiFlags & 0x2000000) ? 6 : 0;
        }
    }
    else
    {
        if (aiFlags & 2)
            return 0x24;
        if (aiFlags & 0xC)
            return (aiFlags & 0x80000000) ? (UInt16)0x2C : (UInt16)0x1C;
        if (aiFlags & 0x800000)
            return 4;
    }
    return 0;
}
```

#### 3. Identical twin bug (`RIP-002`) in `TESSaveLoadGame::UnloadForm` (`src/TESShared/TESSaveLoadGame.cpp:5872-5910`)
```cpp
    SetCurrentlySavingFormHeader(&saveFormHeader);
    UInt16 isize = apForm->GetSaveSize(iflags);
    isize += GetInitialDataSaveSize(apForm, iflags);
    bufferHeader.iSize = isize;
    if (iflags & 0x80000002)
    {
        TESObjectREFR* pref = dynamic_cast<TESObjectREFR*>(apForm);
        if (pref)
        {
            TESObjectCELL* pParentCell = pref->GetParentCell();
            if (pParentCell && pParentCell->GetInterior())
            {
                m_pInteriorCellMap->AddReference(pParentCell->GetFormID(), pref->GetFormID());
            }
            else
            {
                UInt32 uiFormID = pref->GetFormID();
                UInt32 uiWorldID = pref->GetWorldSpace()->GetFormID();
                m_pExteriorCellMap->AddReference(uiWorldID, uiFormID, pref->GetLocationOnReference());
            }
            if (iflags & 0x80000000)
                m_MovedReferencesList.AddHead(pref->GetFormID());
        }
        TESObjectCELL* pcell = dynamic_cast<TESObjectCELL*>(apForm);
        if (pcell && (iflags & 4))
        {
            UInt32 uiCellID = pcell->GetFormID();
            UInt32 uiWorldID = pcell->GetWorldSpace()->GetFormID();
            SInt32 iY = pcell->GetDataY();
            m_pCreatedExteriorCells->AddCell(uiWorldID, uiCellID, pcell->GetDataX(), iY);
        }
    }
    UInt8* pBuffer = (UInt8*)CreateBuffer(isize + 4);
    pSaveLoadGame->SaveGameData(&bufferHeader, 4);
    SaveInitialData(apForm, iflags);
    apForm->SaveGame(iflags);
    if (pBuffer + 4 + isize != m_pBuffer)
        MessageHandler::pHandler->Assert("SaveGame() call did not properly fill buffer.");
```

### Block 4: Complete Sink / Caller / Lock Audit Matrix
| Hop Role | Symbol & `file:lines` | Clears / Guards State? | Exact Observation |
|---|---|---|---|
| Caller / Primary Sink | `TESSaveLoadGame::SaveGame` (`TESSaveLoadGame.cpp:1018-1033`) | `NO` | Adds `UInt16` `GetSaveSize` + `GetInitialDataSaveSize` without widening to `UInt32`; allocates wrapped `isize`, then overwrites ~64 KB past heap slab. |
| Twin Sink (AU-1A-1b) | `TESSaveLoadGame::UnloadForm` (`TESSaveLoadGame.cpp:5873-5908`) | `NO` | Identical `UInt16` wrap before `CreateBuffer(isize + 4)`; triggers during normal cell eviction / `pcb` without even saving! |
| Helper | `TESSaveLoadGame::GetInitialDataSaveSize` (`TESSaveLoadGame.cpp:3272-3292`) | `NO` | Returns `0x2C` (moved ref), `0x24` (created ref), `0x1C` (ref pos change), `6`/`4` (cell/Oblivion flag). |
| Write Sink | `TESSaveLoadGame::SaveGameData` (`TESSaveLoadGame.cpp:540-546`) | `NO` | Raw `memcpy(m_pBuffer, apData, aiSize); AdvanceBuffer(aiSize);` with zero slab-end bounds check. |

### Block 5: Step-by-Step Chronological Trigger Witness (`T0..Tk`)
- **T0:** Spawn a created container/actor (`player.placeatme`, `flags & 2`, so `GetInitialDataSaveSize == 0x24` = 36 bytes) or move an existing container/actor across cells (`flags & 0x8000000C`, so `GetInitialDataSaveSize == 0x2C` = 44 bytes).
- **T1:** Populate the reference's inventory/extra-data (e.g., via `additem` of distinct forms/enchanted items) so that `pform->GetSaveSize(flags)` returns an **exact, unwrapped** `UInt16` value of `65,510` (`0xFFE6`).
- **T2:** Run `save test` (or leave the cell and run `pcb` to trigger `UnloadForm`).
- **T3:** `TESSaveLoadGame::SaveGame` (`:1018-1019`) computes `UInt16 isize = 0xFFE6; isize += 0x24;` -> wraps modulo 65,536 to **`isize = 0x000A` (10 bytes)**!
- **T4:** Line 1023 writes `10` as the record length to `.ess`. Line 1027 calls `CreateBuffer(10)`, allocating a 10-byte heap block.
- **T5:** Line 1028 (`SaveInitialData`) immediately writes 36 bytes into the 10-byte heap block, and line 1029 (`pform->SaveGame`) writes 65,510 more bytes past it — causing an immediate `0xC0000005` heap buffer overflow under `--guard-heap 1` (or silent heap corruption + truncated `.ess` record in release builds).

### Block 6: Sibling & Ripple-Surface Inventory
- **Horizontal Siblings:** `TESSaveLoadGame::UnloadForm` (`TESSaveLoadGame.cpp:5873-5908`, `RIP-002` in AU-1A-1b) has the exact same `UInt16` wraparound and heap overflow.
- **Related Tracked Candidates:** `S-1` (`AU-1C-1b / PKT-extradata-03`) tracks `UInt16` wraparound inside `ExtraDataList::GetSaveSize()`. Fixing `S-1` alone leaves `TESSaveLoadGame::SaveGame:1018-1019` and `UnloadForm:5873-5874` vulnerable for all forms whose unwrapped `GetSaveSize()` falls in `[65492..65535]`.

### Block 7: Best Counter-Arguments & Open Uncertainties for Stage-3 Review
- **On-disk `.ess` format constraint:** `LoadFormHeader::iSize` on disk is a 2-byte `UInt16` (Retail `.ess` binary format). Fixing the heap overflow requires widening the sum to `UInt32` and either cleanly refusing/reporting the save failure (analogous to PR `#71`'s `ReportSaveLimit` for `> 65,535` globals) or extending the versioned save header rather than writing ~64 KB into a 10-byte heap buffer.
- **Reachability:** Any container/actor with ~1,500–3,000 distinct inventory item stacks or script/extra-data entries hits `GetSaveSize() ~ 65,500` bytes; exact targeting of the 36–44 byte wrap window is trivial via `additem` in a `@repro` script.

---
