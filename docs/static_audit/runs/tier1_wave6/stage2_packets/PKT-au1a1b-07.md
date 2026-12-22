## EVIDENCE_PACKET: PKT-au1a1b-07

### Block 1: Header & Deduplication Metadata
- **Packet ID:** `PKT-au1a1b-07`
- **Merged Stage-1 Leads:** `["AU-1A-1b-L07"]`
- **Playbook Rule & Axes:** `PB-004` (`BUFFER_ARITHMETIC`, `SAVELOAD_SYMMETRY`)
- **Primary Location & Symbol:** `src/TESShared/TESSaveLoadGame.cpp:8652-8653` (`TESSaveLoadGame::PurgeSavedDataForLocation`), `src/TESShared/TESSaveLoadGame.cpp:3736-3743` (`TESSaveLoadGame::GetNumericIDFromArray`), & unchecked buffer readers (`PurgeSavedDataForLocation:8558-8650`, `CreateChangedReference:4612-4636`, `RevertCurrentChanges:6501`, `CleanUpExpiredData:7742-7790`)
- **Impact Class:** `HEAP_STACK_OVERFLOW`
- **`pr_relation`:** `OVERLAPS_OPEN_PR(#144)_STILL_PRESENT` *(PR `#144` fixes the `>` vs `>=` off-by-one in `GetNumericIDFromArray` and `PurgeSavedDataForLocation:8653` via `ResolveSavedID`, but does NOT add `bufferHeader.iSize` bounds validation before copying fixed structs from `pchange->GetBuffer() + 4` in `PurgeSavedDataForLocation`, `CreateChangedReference`, `RevertCurrentChanges`, or `CleanUpExpiredData`.)*

### Block 2: Defect Claim & Violated Engine Invariant
Array lookups into `m_pNumericIDArray` must reject `index >= m_uiSize`, and every reader of a buffered `ChangeData` blob must verify `bufferHeader.iSize` covers the fixed struct (`0x24`, `0x2C`, `0x1C`, `12`, `6`, `4` bytes) before `memcpy`/dereferencing `pchange->GetBuffer() + 4`. On `origin/main`:
1. Both `GetNumericIDFromArray:3740` and `PurgeSavedDataForLocation:8653` check `index > m_uiSize` instead of `index >= m_uiSize` (Bethesda fixed this exact off-by-one in `GetWorldSpaceIDFromArray:3584` for 1.2, leaving these two sites unfixed), performing a 4-byte OOB read past `m_pNumericIDArray->m_pBase` whenever `index == m_uiSize` (faulting immediately under `--guard-heap 1` whenever `m_uiSize == m_uiMaxSize`, e.g. multiples of 50 above 100).
2. `LoadGame` buffers arbitrary-sized `.ess` change records (`header.iSize` can be `0..43`), and `CreateChangedReference`, `RevertCurrentChanges`, `CleanUpExpiredData`, and `PurgeSavedDataForLocation` unconditionally copy `CreatedReferenceData` (`0x24`), `MovedReferenceData` (`0x2C`), `ReferenceData` (`0x1C`), or `UInt32` (`4`) from `pbuffer + 4` without checking `bufferHeader.iSize` — reading up to 44 bytes past the allocated heap slab (`0xC0000005` under `--guard-heap 1`).

### Block 3: Verbatim Primary & Multi-Hop Code Slices

```cpp
// src/TESShared/TESSaveLoadGame.cpp:3580-3589 (GetWorldSpaceIDFromArray — fixed in 1.2 for comparison)
UInt32 TESSaveLoadGame::GetWorldSpaceIDFromArray(UInt16 aiWorldSpaceIDIndex)
{
    NiTLargeArray<UInt32>* pArray = m_pWorldSpaceIDArray;
#if OBLIVION_VERSION >= OBLIVION_1_2_0214
    if (aiWorldSpaceIDIndex >= pArray->m_uiSize)
#else
    if (aiWorldSpaceIDIndex > pArray->m_uiSize)  // 1.0/1.1 off-by-one bound, fixed in 1.2
#endif
        return 0;
    return pArray->m_pBase[aiWorldSpaceIDIndex];
}
```

```cpp
// src/TESShared/TESSaveLoadGame.cpp:3736-3743 (GetNumericIDFromArray — off-by-one > instead of >=)
UInt32 TESSaveLoadGame::GetNumericIDFromArray(UInt32 aiFormIDIndex)
{
    if (pDataHandler->IsFormIDCreated(aiFormIDIndex))
        return aiFormIDIndex;
    if (aiFormIDIndex > m_pNumericIDArray->m_uiSize)
        return 0;
    return m_pNumericIDArray->m_pBase[aiFormIDIndex];
}
```

```cpp
// src/TESShared/TESSaveLoadGame.cpp:8615-8655 (PurgeSavedDataForLocation — unchecked struct reads + off-by-one >)
        else if (ucType == 0x31 || ucType == 0x32 || ucType == 0x33)
        {
            UInt32 ilocationID = 0;
            if (iflags & 2)
            {
                CreatedReferenceData createdData;
                pSaveLoadGame->LoadGameData(&createdData, 0x24);
                ilocationID = createdData.RefData.iLocationID;
            }
            else if (iflags & 0xC)
            {
                if (iflags & 0x80000000)
                {
                    MovedReferenceData movedData;
                    pSaveLoadGame->LoadGameData(&movedData, 0x2C);
                    ilocationID = movedData.RefData.iLocationID;
                }
                else
                {
                    ReferenceData refData;
                    pSaveLoadGame->LoadGameData(&refData, 0x1C);
                    ilocationID = refData.iLocationID;
                }
            }
            else if (iflags & 0x800000)
            {
                ilocationID = *(UInt32*)pSaveLoadGame->m_pBuffer;
                pSaveLoadGame->m_pBuffer = (UInt8*)pSaveLoadGame->m_pBuffer + 4;
            }
            if (!pDataHandler->IsFormIDCreated(ilocationID))
                ilocationID = ilocationID > m_pNumericIDArray->m_uiSize ? 0 : m_pNumericIDArray->m_pBase[ilocationID];
```

```cpp
// src/TESShared/TESSaveLoadGame.cpp:4605-4642 (CreateChangedReference — unchecked memcpy from pbuffer + 4)
    if (pchange->GetFlags() & 2)
    {
        UInt8* pbuffer = (UInt8*)pchange->GetBuffer();
        if (!pbuffer)
            return;
        CreatedReferenceData createdData;
        pbuffer += 4;
        memcpy(&createdData, pbuffer, sizeof(createdData));
...
    }
    else if (pchange->GetFlags() & 0x80000000)
    {
        UInt8* pbuffer = (UInt8*)pchange->GetBuffer();
        if (!pbuffer)
            return;
        MovedReferenceData movedData;
        pbuffer += 4;
        memcpy(&movedData, pbuffer, sizeof(movedData));
```

```cpp
// src/TESShared/TESSaveLoadGame.cpp:6495-6502 (RevertCurrentChanges — unchecked struct copy)
            if (!(pchange->GetFlags() & 0x80000000))
                continue;
            UInt8* pbuffer = (UInt8*)pchange->GetBuffer();
            if (!pbuffer)
                continue;
            pbuffer += 4;
            MovedReferenceData movedData = *(MovedReferenceData*)pbuffer;
```

### Block 4: Complete Sink / Caller / Lock Audit Matrix
| Hop Role | Symbol & `file:lines` | Clears / Guards State? | Exact Observation |
|---|---|---|---|
| Caller | `TESWorldSpace::ResetWorld` (`TESWorldSpace.cpp:2367`) | `NO` | Calls `PurgeSavedDataForWorld` -> `PurgeSavedDataForLocation`. |
| Caller | `TESObjectCELL::ResetCell` (`TESObjectCELL.cpp:4387`) | `NO` | Calls `PurgeSavedDataForCell` -> `PurgeSavedDataForLocation`. |
| Caller | `TESSaveLoadGame::LoadCell` (`TESSaveLoadGame.cpp:5935,5966`) | `NO` | Calls `CreateChangedReference(id)` on cell enter. |
| Caller | `TESSaveLoadGame::LoadGame` (`TESSaveLoadGame.cpp:1835`) | `NO` | Calls `RevertCurrentChanges(true)` on every save load. |

### Block 5: Step-by-Step Chronological Trigger Witness (`T0..Tk`)
- `T0` (Off-by-one): Load a `.ess` whose `m_pNumericIDArray` has `m_uiSize == 100` (matching initial `m_uiMaxSize == 100`, exact allocation ending at a guard page under `--guard-heap 1`) and a reference record referencing index `100` (`== m_uiSize`).
- `T1`: `GetNumericIDFromArray(100)` (`3740`) or `PurgeSavedDataForLocation` (`8653`) evaluates `100 > 100` (false) and reads `m_pBase[100]` -> 4-byte OOB heap read (`0xC0000005` under `--guard-heap 1`).
- `T2` (Unchecked struct read, still present in PR `#144`): Load a `.ess` containing a buffered moved-reference record (`flags & 0x80000000`) with `iSize = 0` (`CreateBuffer(4)` allocates 4 bytes), then enter the destination cell (`CreateChangedReference:4634`) or load another save (`RevertCurrentChanges:6501`) -> `memcpy`/`*(MovedReferenceData*)` reads 44 bytes past the 4-byte buffer (`0xC0000005`).

### Block 6: Sibling & Ripple-Surface Inventory
- **Horizontal Siblings:** `GetWorldSpaceIDFromArray` (`3584`) was fixed to `>=` in 1.2, confirming `>` at `3740` and `8653` is an unintended oversight.
- **Sink Call-Site Siblings:** `PurgeSavedDataForLocation` (`8571-8650`), `CreateChangedReference` (`4612, 4634`), `RevertCurrentChanges` (`6501`), and `CleanUpExpiredData` (`7690-7790`) all read fixed structs from `pchange->GetBuffer() + 4` without checking `bufferHeader.iSize`.

### Block 7: Best Counter-Arguments & Open Uncertainties for Stage-3 Review
- Valid unmodified `.ess` files produced by healthy `SaveGame` do not emit `index == m_uiSize` or `iSize < sizeof(MovedReferenceData)` (unless corrupted by `PKT-au1a1b-01` wrap or `PKT-au1a1b-06` raw FormID write where `ilocationID == m_uiSize`). Thus the primary trigger for `bufferHeader.iSize` overreads is a malformed/truncated `.ess` file (or chained corruption from `PKT-au1a1b-01`).

---
