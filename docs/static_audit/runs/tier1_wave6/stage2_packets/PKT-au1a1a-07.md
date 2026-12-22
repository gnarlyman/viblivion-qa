## EVIDENCE_PACKET: PKT-au1a1a-07

### Block 1: Header & Deduplication Metadata
- **Packet ID:** `PKT-au1a1a-07`
- **Merged Stage-1 Leads:** `["AU-1A-1a-L09"]`
- **Playbook Rule & Axes:** `PB-004` (`BUFFER_ARITHMETIC`, `SAVELOAD_SYMMETRY`)
- **Primary Location & Symbol:** `src/TESShared/TESSaveLoadGame.cpp:1451-1695, 1805-1821` (`TESSaveLoadGame::LoadGame`) and sibling `:4631-4643` (`TESSaveLoadGame::LoadCellReferences` / reconstruct)
- **Impact Class:** `HEAP_STACK_OVERFLOW` (up to 43-byte heap buffer over-read on truncated saved records; `0xC0000005` under `--guard-heap 1`) & `SAVE_CORRUPTION`
- **`pr_relation`:** `OVERLAPS_OPEN_PR(#144)_STILL_PRESENT` *(PR `#144` adds file-level size checks for header/plugin/numeric-ID table in `LoadGame` and `outgoingIDs` at `:1689`, but does NOT validate `header.iSize` or `BufferHeader::iSize` against `0x2C`/`0x24`/`4/6/0xC`/`5` at `:1451-1695`, `:1805-1821`, or `:4636`. Not tracked in `G-*` or `S-*`.)*

### Block 2: Defect Claim & Violated Engine Invariant
When `TESSaveLoadGame::LoadGame` reads a per-form record with `LoadFormHeader::iSize`, it never validates that `header.iSize` is at least as large as the fixed-size initial-data header implied by `header.iFlags` (`0x2C` for moved ref, `0x24` for created ref, `4`/`6`/`0xC` for created cell, `5` for `0xFEFFFFFF`). Consequently: (1) for an unloaded moved-ref (`iFlags & 0x80000000`), `LoadGame` (`:1805-1821`) allocates a heap buffer of `header.iSize + 4` bytes (as small as 5 bytes when `header.iSize == 1`), stores it in `m_pNewChanges`, and subsequent cell-load reconstruction (`:4636`) or the next `LoadGame` (`:1688`) unconditionally executes `memcpy(&movedData, (UInt8*)pchange->GetBuffer() + 4, 0x2C)`, over-reading up to 43 bytes past the heap allocation (`0xC0000005` under `--guard-heap 1`); (2) for a loaded form (`:1774-1778`), `CreateBuffer(header.iSize)` allocates an undersized slab before `LoadInitialData` reads `0x2C`/`0x24` bytes from it; and (3) `0xFEFFFFFF` (`:1451-1472`) unconditionally reads 5 bytes ignoring `header.iSize`.

### Block 3: Verbatim Primary & Multi-Hop Code Slices

#### 1. Unchecked `0xFEFFFFFF` read and peek-and-seek-back branches (`src/TESShared/TESSaveLoadGame.cpp:1451-1472, 1625-1635`)
```cpp
#if OBLIVION_VERSION >= OBLIVION_1_2_0214
        if (itempID == 0xFEFFFFFF)
        {
            bool binSEWorld = false;
            float fSECrimeGold = 0.0f;
            {
                UInt32 componentSize = 1;
                pNewFile->BinaryRead(&binSEWorld, 1, &componentSize, 1);
            }
            {
                UInt32 componentSize = 1;
                pNewFile->BinaryRead(&fSECrimeGold, 4, &componentSize, 1);
            }
#ifdef XENON
            EndianConvert(&fSECrimeGold, 4, 4);
#endif
            pPlayer->bInSEWorld = binSEWorld;
            pPlayer->fCrimeGoldSE = fSECrimeGold;
            continue;
        }
#endif
```
```cpp
            if (header.iFlags & 0x80000000)
            {
                // Reference that changed cells.
                MovedReferenceData movedData;
                pSaveLoadGame->ReadFile(pNewFile, &movedData, 0x2C);
#ifdef XENON
                movedData.Endian();
#endif
                movedData.iOriginalLocationID = GetNumericIDFromArray(movedData.iOriginalLocationID);
                movedData.RefData.iLocationID = GetNumericIDFromArray(movedData.RefData.iLocationID);
                pNewFile->Seek(-0x2C, NiFile::ms_iSeekCur);
```

#### 2. Unchecked `memcpy(&movedData, ..., 0x2C)` from `ChangeData` buffer (`src/TESShared/TESSaveLoadGame.cpp:1683-1695`)
```cpp
                ChangeData* pchange;
                if (!pform && (pchange = m_pChanges->GetChanges(header.iFormID)) != 0 && (pchange->GetFlags() & 0x80000000) && pchange->GetBuffer())
                {
                    MovedReferenceData movedData;
                    memcpy(&movedData, (UInt8*)pchange->GetBuffer() + 4, sizeof(movedData));
#ifdef XENON
                    movedData.Endian();
#endif
                    movedData.iOriginalLocationID = GetNumericIDFromArray(movedData.iOriginalLocationID);
                    movedData.RefData.iLocationID = GetNumericIDFromArray(movedData.RefData.iLocationID);
```

#### 3. Undersized `ChangeData` buffer creation in `LoadGame` (`src/TESShared/TESSaveLoadGame.cpp:1801-1823`)
```cpp
            else
            {
                // The form is not loaded: keep its changes for the next save.
                if (header.iSize)
                {
                    BufferHeader bufferHeader;
                    bufferHeader.iSize = header.iSize;
                    bufferHeader.cFormType = header.cFormType;
                    bufferHeader.cVersion = header.cVersion;
                    UInt8* data = (UInt8*)CreateBuffer(header.iSize + sizeof(bufferHeader));
                    if (GetCurrentThreadId() == appMain->GetThread())
                        m_iSaveLoadStates &= ~1;
                    else
                        m_iSaveLoadStates &= ~0x40000;
                    pSaveLoadGame->SaveGameData(&bufferHeader, sizeof(bufferHeader));
                    if (GetCurrentThreadId() == appMain->GetThread())
                        m_iSaveLoadStates |= 1;
                    else
                        m_iSaveLoadStates |= 0x40000;
                    ReadFile(pNewFile, m_pBuffer, header.iSize);
                    m_pNewChanges->SetChangeBuffer(header.iFormID, header.iFlags, data);
                }
```

#### 4. Sibling unchecked `memcpy(&movedData, ..., 0x2C)` when entering cell (`src/TESShared/TESSaveLoadGame.cpp:4630-4643`)
```cpp
    else if (pchange->GetFlags() & 0x80000000)
    {
        UInt8* pbuffer = (UInt8*)pchange->GetBuffer();
        if (!pbuffer)
            return;
        MovedReferenceData movedData;
        pbuffer += 4;
        memcpy(&movedData, pbuffer, sizeof(movedData));
#ifdef XENON
        movedData.Endian();
#endif
        movedData.iOriginalLocationID = GetNumericIDFromArray(movedData.iOriginalLocationID);
        movedData.RefData.iLocationID = GetNumericIDFromArray(movedData.RefData.iLocationID);
```

### Block 4: Complete Sink / Caller / Lock Audit Matrix
| Hop Role | Symbol & `file:lines` | Clears / Guards State? | Exact Observation |
|---|---|---|---|
| Buffer Producer | `TESSaveLoadGame::LoadGame` (`TESSaveLoadGame.cpp:1805-1821`) | `NO` | Allocates `header.iSize + 4` bytes and caches in `m_pNewChanges` without checking `header.iSize >= 0x2C` for `iFlags & 0x80000000` (or `0x24` for `iFlags & 2`). |
| Heap Over-Read Sink #1 | `TESSaveLoadGame::LoadGame` (`TESSaveLoadGame.cpp:1688`) | `NO` | `memcpy(&movedData, (UInt8*)pchange->GetBuffer() + 4, 0x2C)` ignores `BufferHeader::iSize`; over-reads up to 43 bytes past heap allocation. |
| Heap Over-Read Sink #2 | `TESSaveLoadGame` cell-ref reconstruct (`TESSaveLoadGame.cpp:4636`) | `NO` | Identical unchecked `memcpy(&movedData, pbuffer, 0x2C)` when the destination cell later loads (and sibling `createdData` right above at `:4614`). |
| Heap Over-Read Sink #3 | `TESSaveLoadGame::LoadGame` (`TESSaveLoadGame.cpp:1774-1778`) | `NO` | Allocates `CreateBuffer(header.iSize)` for a loaded form, then calls `LoadInitialData(pform, header.iFlags)` which reads up to `0x2C` bytes without checking `header.iSize`. |
| Stream Desync Sink | `TESSaveLoadGame::LoadGame` (`TESSaveLoadGame.cpp:1451-1472`) | `NO` | `0xFEFFFFFF` reads 5 bytes regardless of `header.iSize`. |

### Block 5: Step-by-Step Chronological Trigger Witness (`T0..Tk`)
- **T0:** Construct a truncated/malformed `.ess` fixture containing one changed-form record for an unloaded reference (e.g., `iFlags = 0x8000000C`, `header.iSize = 4`, payload = 4 bytes, followed by valid remaining records so the 44-byte peek at `:1627` reads valid location IDs from following bytes and seeks back `-0x2C`).
- **T1:** Load the `.ess` in `Oblivion64.exe` under `--guard-heap 1`.
- **T2:** Because the destination cell is unloaded, `pform` is set to `0` (`:1657`) and the reference is queued in `m_pInteriorCellMap`/`m_pExteriorCellMap` (`:1661-1668`).
- **T3:** At `:1805-1821`, `LoadGame` allocates `CreateBuffer(4 + 4)` = **8 bytes** (end-aligned to a guard page under `--guard-heap 1`), writes `BufferHeader`, reads 4 bytes, and stores the 8-byte buffer in `m_pNewChanges` (`m_pChanges` after swap).
- **T4:** When the player subsequently enters that cell (`coc` -> `:4636`) OR loads another save containing a non-moved record for the same `FormID` (`:1688`), `memcpy(&movedData, pbuffer + 4, 0x2C)` reads **40 bytes past the 8-byte heap allocation**, immediately faulting with `0xC0000005`.

### Block 6: Sibling & Ripple-Surface Inventory
- **Horizontal Siblings:**
  - `TESSaveLoadGame.cpp:4614` (created-ref reconstruct): copies `0x24` bytes from `pchange->GetBuffer() + 4` without checking `BufferHeader::iSize >= 0x24`.
  - `TESSaveLoadGame.cpp:6501` (`RevertCurrentChanges`): copies `0x2C` bytes from `pchange->GetBuffer() + 4` without checking `BufferHeader::iSize >= 0x2C`.
  - `TESSaveLoadGame.cpp:8606-8640` (`PurgeSavedDataForLocation`): reads `0x24`/`0x2C`/`0x1C` from `m_pBuffer` without checking `bufferHeader.iSize`.
- **Sink Call-Site Siblings:** `LoadForm` (`TESSaveLoadGame.cpp:855-868`) also calls `LoadInitialData(apForm, iflags)` on `pchange->GetBuffer()` without verifying `bufferHeader.iSize`.

### Block 7: Best Counter-Arguments & Open Uncertainties for Stage-3 Review
- **Valid Retail `.ess` files:** Uncorrupted `.ess` saves written by `Oblivion.exe` / `Oblivion64.exe` always write `header.iSize == GetSaveSize + GetInitialDataSaveSize >= sizeof(MovedReferenceData)` (unless `PKT-au1a1a-03` `UInt16` wraparound occurred!) and `size == 5` for `0xFEFFFFFF`. However, just as with `S-17`/`G-170`, `S-18`/`G-171`, `S-19`, and `S-20`, parsing a truncated or corrupted save file (or a save corrupted by `PKT-au1a1a-03` wrapping `header.iSize` to `1..43`) directly produces deterministic heap buffer over-reads (`0xC0000005` under `--guard-heap 1`) even with PR `#144`'s save-hardening checks applied.

---
