## EVIDENCE_PACKET: PKT-au1a1b-06

### Block 1: Header & Deduplication Metadata
- **Packet ID:** `PKT-au1a1b-06`
- **Merged Stage-1 Leads:** `["AU-1A-1b-L06"]`
- **Playbook Rule & Axes:** `PB-004`, `PB-003` (`BUFFER_ARITHMETIC`, `SAVELOAD_SYMMETRY`)
- **Primary Location & Symbol:** `src/TESShared/TESSaveLoadGame.cpp:7852-7890` (`TESSaveLoadGame::CleanUpExpiredData`)
- **Impact Class:** `SAVE_CORRUPTION` / `HEAP_STACK_OVERFLOW`
- **`pr_relation`:** `NONE` *(Untouched by PRs `#71`, `#115`, `#144`.)*

### Block 2: Defect Claim & Violated Engine Invariant
When `CleanUpExpiredData()` strips `CHANGE_REFR_HAVOK_MOVE` (`0x8`) from a buffered non-created reference in an expired cell, it must (a) preserve `bufferHeader.iSize >= uiSkip` before subtracting `uiSkip` (`0x1C` or `0x2C`), and (b) encode any newly-emitted 4-byte `CHANGE_REFR_OBLIVION_FLAG` (`0x800000`) location slot as a **`m_pNumericIDArray` index** (matching `SaveInitialData:6673-6679` and `PurgeSavedDataForLocation:8646-8653`). Both invariants are violated:
1. **Unconditional Save/Purge Corruption (normal gameplay):** Line `7791` decodes `ilocationID = GetNumericIDFromArray(ilocationID)` to a raw FormID, then line `7878` writes `UInt32 uiRef = ilocationID;` directly into the `0x800000` initial-data slot instead of `AddNumericIDToArray(ilocationID)`. This corrupts the buffered record (and `.ess` file on save), breaking `PurgeSavedDataForLocation` when the Oblivion gate later closes (causing stale unpurged records or indexing `m_pNumericIDArray` with a raw FormID).
2. **`UInt16` Underflow & Double-Wrap Heap Overflow:** Line `7870` performs `bufferHeader.iSize -= uiSkip` in `UInt16` with no lower-bound check. If a buffered `.ess` record has `bufferHeader.iSize < uiSkip`, `bufferHeader.iSize` underflows to `~65492..65535`: `SaveGameData(poldBuffer + uiSkip + 4, ioldbufferSizeToCopy)` reads ~65 KB past `poldBuffer` (`0xC0000005` under `--guard-heap 1`). Worse, if `iflags & 0x800000` is also set and `ioldbufferSizeToCopy` is `65532..65535`, `bufferHeader.iSize += 4` wraps a second time to `0..3`, allocating only `4..7` bytes in `CreateBuffer` and performing a **65 KB heap write overflow**.

### Block 3: Verbatim Primary & Multi-Hop Code Slices

```cpp
// src/TESShared/TESSaveLoadGame.cpp:7742-7793 (CleanUpExpiredData — decodes ilocationID to raw FormID)
        if (pchange->GetBuffer())
        {
            m_pBuffer = (UInt8*)pchange->GetBuffer();
            pSaveLoadGame->LoadGameData(&bufferHeader, 4);
            uiType = bufferHeader.cFormType;
            if (uiType == 0x31 || uiType == 0x32 || uiType == 0x33)
            {
                if (iflags & 2)
                {
                    CreatedReferenceData createdData;
                    pSaveLoadGame->LoadGameData(&createdData, sizeof(createdData));
                    ilocationID = createdData.RefData.iLocationID;
                    icellX = (SInt32)createdData.RefData.Loc.x >> 12;
                    icellY = (SInt32)createdData.RefData.Loc.y >> 12;
                }
                else if (iflags & 0xC)
                {
                    if (iflags & 0x80000000)
                    {
                        MovedReferenceData movedData;
                        pSaveLoadGame->LoadGameData(&movedData, sizeof(movedData));
                        ilocationID = movedData.RefData.iLocationID;
                        icellX = (SInt32)movedData.RefData.Loc.x >> 12;
                        icellY = (SInt32)movedData.RefData.Loc.y >> 12;
                    }
                    else
                    {
                        ReferenceData refData;
                        pSaveLoadGame->LoadGameData(&refData, sizeof(refData));
                        ilocationID = refData.iLocationID;
                        icellX = (SInt32)refData.Loc.x >> 12;
                        icellY = (SInt32)refData.Loc.y >> 12;
                    }
                }
                ilocationID = GetNumericIDFromArray(ilocationID);
            }
            m_pBuffer = 0;
        }
```

```cpp
// src/TESShared/TESSaveLoadGame.cpp:7852-7890 (CleanUpExpiredData — underflow + raw FormID write)
        if ((iflags & 8) && !(iflags & 6))
        {
            if (iflags == 8)
                m_pChanges->RemoveChanges(iformID, true);
            else if (pchange->GetBuffer())
            {
                UInt8* poldBuffer = (UInt8*)pchange->GetBuffer();
                iflags = (iflags & ~8) | 0x800;
                UInt32 uiSkip;
                if (iflags & 0x80000000)
                {
                    iflags &= 0x7FFFFFFF;
                    uiSkip = 0x2C;
                }
                else
                    uiSkip = 0x1C;
                bufferHeader.iSize -= uiSkip;
                UInt32 ioldbufferSizeToCopy = bufferHeader.iSize;
                if (iflags & 0x800000)
                    bufferHeader.iSize += 4;
                UInt8* pBuffer = (UInt8*)CreateBuffer(bufferHeader.iSize + 4);
                pSaveLoadGame->SaveGameData(&bufferHeader, 4);
                if (iflags & 0x800000)
                {
                    UInt32 uiRef = ilocationID;
                    pSaveLoadGame->SaveGameData(&uiRef, 4);
                }
                SaveGameData(poldBuffer + uiSkip + 4, ioldbufferSizeToCopy);
                g_formHeap.FreeIfNotNull(poldBuffer);
                pchange->SetBuffer(pBuffer);
                pchange->SetFlags(iflags);
                m_pBuffer = 0;
            }
```

```cpp
// src/TESShared/TESSaveLoadGame.cpp:6667-6681 (SaveInitialData — writes AddNumericIDToArray index)
    if (!(aiFlags & 0x800000))
        return;
    TESObjectCELL* pcell = pref->GetParentCell();
    TESWorldSpace* pParentWorld = pref->GetWorldSpace();
    UInt32 uiLocationID;
    if (pParentWorld)
        uiLocationID = AddNumericIDToArray(pParentWorld->GetFormID());
    else if (pcell)
        uiLocationID = AddNumericIDToArray(pcell->GetFormID());
    else
        Warning("Reference %s ( %08X ) in an oblivion plane has no worldspace or parent cell.", pref->GetFormEditorID(), pref->GetFormID());
    pSaveLoadGame->SaveGameData(&uiLocationID, 4);
```

```cpp
// src/TESShared/TESSaveLoadGame.cpp:8646-8654 (PurgeSavedDataForLocation — expects NumericIDArray index)
            else if (iflags & 0x800000)
            {
                ilocationID = *(UInt32*)pSaveLoadGame->m_pBuffer;
                pSaveLoadGame->m_pBuffer = (UInt8*)pSaveLoadGame->m_pBuffer + 4;
            }
            if (!pDataHandler->IsFormIDCreated(ilocationID))
                ilocationID = ilocationID > m_pNumericIDArray->m_uiSize ? 0 : m_pNumericIDArray->m_pBase[ilocationID];
            if (ilocationID == aiLocationID)
```

### Block 4: Complete Sink / Caller / Lock Audit Matrix
| Hop Role | Symbol & `file:lines` | Clears / Guards State? | Exact Observation |
|---|---|---|---|
| Caller | `TESSaveLoadGame::SaveGame` (`TESSaveLoadGame.cpp:925`) | `NO` | Calls `CleanUpExpiredData()` on every save (after `pIOManager->Pause()`). |
| Writer (Normal) | `TESSaveLoadGame::SaveInitialData` (`TESSaveLoadGame.cpp:6673-6679`) | `YES` | Encodes `0x800000` location via `AddNumericIDToArray(...)`. |
| Rewriter (Bug) | `TESSaveLoadGame::CleanUpExpiredData` (`TESSaveLoadGame.cpp:7870-7881`) | `NO` | Subtracts `uiSkip` without bounds check and writes decoded raw FormID `ilocationID` instead of `AddNumericIDToArray(ilocationID)`. |
| Consumer | `TESSaveLoadGame::PurgeSavedDataForLocation` (`TESSaveLoadGame.cpp:8646-8654`) | `NO` | Treats the 4-byte `0x800000` slot as an index into `m_pNumericIDArray`. |

### Block 5: Step-by-Step Chronological Trigger Witness (`T0..Tk`)
- `T0` (Raw FormID corruption — normal gameplay): Enter an Oblivion plane cell, disturb a non-created reference (setting `CHANGE_REFR_HAVOK_MOVE` `0x8` + `CHANGE_REFR_OBLIVION_FLAG` `0x800000` + another flag such as `CHANGE_REFR_INVENTORY` or `CHANGE_REFR_SCALE`), leave the Oblivion cell so it unloads (`UnloadForm` buffers the ref), and wait `> 72` in-game hours (`GetHoursToRespawnCell()`).
- `T1`: Execute `save` -> `SaveGame:925` -> `CleanUpExpiredData`.
- `T2`: The Oblivion cell is added to `ExpiredCells`; the buffered reference matches (`brestore == true`), `(iflags & 8) && !(iflags & 6)` is true, and `iflags != 8`.
- `T3`: `CleanUpExpiredData:7878` writes the raw resolved FormID `ilocationID` (e.g., `0x0003C81A`) instead of `AddNumericIDToArray(ilocationID)` into the 4-byte `0x800000` slot and persists the buffer.
- `T4`: Later closing the Oblivion gate (`TESWorldSpace::ResetWorld` / `TESObjectCELL::ResetCell` -> `PurgeSavedDataForLocation:8646-8654`) reads `0x0003C81A` as an index into `m_pNumericIDArray`, resolving to `0` (or an arbitrary wrong FormID if `<= m_uiSize`), failing to purge the Oblivion reference's saved change record.
- `T5` (Underflow crash): If a loaded `.ess` buffered record has `iflags & 8` and `bufferHeader.iSize < 0x1C` (e.g. `0x18` with `0x800000`), `7870` wraps `iSize` to `65532`, `7873` wraps `iSize` to `0`, `7874` allocates `4` bytes, and `7881` writes `65,532` bytes out of bounds.

### Block 6: Sibling & Ripple-Surface Inventory
- **Horizontal Siblings:** `LoadInitialData:6817-6818` only skips the 4-byte `0x800000` slot (`m_pBuffer += 4`), so the corruption manifests specifically in `PurgeSavedDataForLocation` and `.ess` binary integrity.
- **Sink Call-Site Siblings:** Same `CleanUpExpiredData` loop also reads `CreatedReferenceData` / `MovedReferenceData` / `ReferenceData` from `pchange->GetBuffer() + 4` without verifying `bufferHeader.iSize` (see `PKT-au1a1b-07`).

### Block 7: Best Counter-Arguments & Open Uncertainties for Stage-3 Review
- The `0x800000` raw-FormID bug is 100% reachable in pure vanilla gameplay (zero crafted save required!) whenever an Oblivion plane cell stays detached for > 72 in-game hours before a save and the gate is later closed.
- The `bufferHeader.iSize -= uiSkip` underflow requires a truncated/corrupt `.ess` record (or an `UnloadForm` `UInt16` wrap from `PKT-au1a1b-01` leaving `bufferHeader.iSize` wrapped to `0..43` — note that `PKT-au1a1b-01` + `PKT-au1a1b-06` chain directly!).

---
