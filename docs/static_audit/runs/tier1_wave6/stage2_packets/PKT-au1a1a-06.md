## EVIDENCE_PACKET: PKT-au1a1a-06

### Block 1: Header & Deduplication Metadata
- **Packet ID:** `PKT-au1a1a-06`
- **Merged Stage-1 Leads:** `["AU-1A-1a-L07"]`
- **Playbook Rule & Axes:** `PB-004` (`BUFFER_ARITHMETIC`, `SAVELOAD_SYMMETRY`)
- **Primary Location & Symbol:** `src/TESShared/TESSaveLoadGame.cpp:3736-3743` (`TESSaveLoadGame::GetNumericIDFromArray`) and inline sibling `:8652-8653` (`TESSaveLoadGame::PurgeSavedDataForLocation`)
- **Impact Class:** `HEAP_STACK_OVERFLOW` (4-byte heap buffer over-read; `0xC0000005` under `--guard-heap 1`)
- **`pr_relation`:** `COVERED_BY_OPEN_PR(#144)` *(PR `#144` replaces `GetNumericIDFromArray` with `ResolveSavedID(*m_pNumericIDArray, aiFormIDIndex)` using `index < ids.m_uiSize` and changes `PurgeSavedDataForLocation:8653` to call `GetNumericIDFromArray`. Tracked per policy because `#144` is unmerged. Not tracked in `G-*` or `S-*`.)*

### Block 2: Defect Claim & Violated Engine Invariant
`TESSaveLoadGame::GetNumericIDFromArray(UInt32 aiFormIDIndex)` checks `if (aiFormIDIndex > m_pNumericIDArray->m_uiSize) return 0;` instead of `>=`, creating an off-by-one 4-byte out-of-bounds read at `m_pBase[m_uiSize]` when `aiFormIDIndex == m_uiSize` (Bethesda fixed the identical off-by-one in sibling `GetWorldSpaceIDFromArray` at `:3583` for v1.2, but missed `GetNumericIDFromArray` and `PurgeSavedDataForLocation:8653`). Because `m_pNumericIDArray` is initialized with `(maxSize=100, growBy=50)` and `SetAtGrow` grows to `uiIndex + 50`, any save whose numeric ID array count is `100 + 50*k` (`100, 150, 200, ...`) has **zero allocation slack (`m_uiSize == m_uiMaxSize`)**, turning `m_pBase[m_uiSize]` into a true heap buffer over-read (and a deterministic `0xC0000005` page-fault under `--guard-heap 1`).

### Block 3: Verbatim Primary & Multi-Hop Code Slices

#### 1. Off-by-one `>` bound vs Bethesda's v1.2 `>=` fix in sibling (`src/TESShared/TESSaveLoadGame.cpp:3580-3589, 3736-3743`)
```cpp
// src/TESShared/TESSaveLoadGame.cpp:3580-3589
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
// src/TESShared/TESSaveLoadGame.cpp:3736-3743
UInt32 TESSaveLoadGame::GetNumericIDFromArray(UInt32 aiFormIDIndex)
{
    if (pDataHandler->IsFormIDCreated(aiFormIDIndex))
        return aiFormIDIndex;
    if (aiFormIDIndex > m_pNumericIDArray->m_uiSize)
        return 0;
    return m_pNumericIDArray->m_pBase[aiFormIDIndex];
}
```

#### 2. `m_pNumericIDArray` allocation (`100, 50`) and `LoadNumericIDArrays` (`src/TESShared/TESSaveLoadGame.cpp:8402-8403, 6331-6354`, `src/Gamebryo2.0/CORELIBS/NiMain/NiTLargeArray.inl:75-82`)
```cpp
// src/TESShared/TESSaveLoadGame.cpp:8402-8403
    m_pNumericIDArray = new NiTLargeArray<UInt32>(100, 50);
    m_pNumericIDArray->SetAtGrow(0, 0);
```
```cpp
// src/TESShared/TESSaveLoadGame.cpp:6331-6354
void TESSaveLoadGame::LoadNumericIDArrays(BSFile* apFile)
{
    char ptemp[260];
    UInt32 isize;
    UInt32 isize2;
    m_pNumericIDArray->RemoveAll();
    m_pWorldSpaceIDArray->RemoveAll();
#ifdef XENON
    ReadFileEndian(apFile, &isize, 4, 4);
#else
    ReadFile(apFile, &isize, 4);
#endif
    for (UInt32 i = 0; i < isize; i++)
    {
        UInt32 iformID;
#ifdef XENON
        ReadFileEndian(apFile, &iformID, 4, 4);
#else
        ReadFile(apFile, &iformID, 4);
#endif
        iformID = ConvertNumericID(iformID);
        m_pNumericIDArray->SetAtGrow(i, iformID);
    }
```
```cpp
// src/Gamebryo2.0/CORELIBS/NiMain/NiTLargeArray.inl:75-82
template <class T>
UInt32 NiTLargeArray<T>::SetAtGrow(UInt32 uiIndex, const T& element)
{
    if (uiIndex >= m_uiMaxSize)
        SetSize(uiIndex + m_uiGrowBy);
    SetAt(uiIndex, element);
    return uiIndex;
}
```

#### 3. Inline off-by-one duplicate in `PurgeSavedDataForLocation` (`src/TESShared/TESSaveLoadGame.cpp:8652-8654`)
```cpp
            if (!pDataHandler->IsFormIDCreated(ilocationID))
                ilocationID = ilocationID > m_pNumericIDArray->m_uiSize ? 0 : m_pNumericIDArray->m_pBase[ilocationID];
```

#### 4. Reachable unguarded call sites in `LoadGame` (`src/TESShared/TESSaveLoadGame.cpp:1554-1561, 1683-1694`)
```cpp
                    CreatedReferenceData createdData;
                    pSaveLoadGame->ReadFile(pNewFile, &createdData, 0x24);
                    createdData.iBoundID = GetNumericIDFromArray(createdData.iBoundID);
                    createdData.RefData.iLocationID = GetNumericIDFromArray(createdData.RefData.iLocationID);
```
```cpp
                ChangeData* pchange;
                if (!pform && (pchange = m_pChanges->GetChanges(header.iFormID)) != 0 && (pchange->GetFlags() & 0x80000000) && pchange->GetBuffer())
                {
                    MovedReferenceData movedData;
                    memcpy(&movedData, (UInt8*)pchange->GetBuffer() + 4, sizeof(movedData));
                    movedData.iOriginalLocationID = GetNumericIDFromArray(movedData.iOriginalLocationID);
                    movedData.RefData.iLocationID = GetNumericIDFromArray(movedData.RefData.iLocationID);
```

### Block 4: Complete Sink / Caller / Lock Audit Matrix
| Hop Role | Symbol & `file:lines` | Clears / Guards State? | Exact Observation |
|---|---|---|---|
| Init / Alloc | `TESSaveLoadGame::TESSaveLoadGame` (`:8402`) + `LoadNumericIDArrays` (`:6336-6353`) | `NO` | Allocates `m_pNumericIDArray` with `(100, 50)`; `RemoveAll()` keeps `m_uiMaxSize`. Any save with `isize == 100 + 50*k` fills `m_pBase` completely (`m_uiSize == m_uiMaxSize`). |
| Primary Sink | `TESSaveLoadGame::GetNumericIDFromArray` (`TESSaveLoadGame.cpp:3740-3742`) | `NO` | Checks `>` instead of `>=`; reads `m_pBase[m_uiSize]` (4 bytes past allocation end when `m_uiSize == m_uiMaxSize`). |
| Sibling Sink | `TESSaveLoadGame::PurgeSavedDataForLocation` (`TESSaveLoadGame.cpp:8653`) | `NO` | Identical inline `ilocationID > m_pNumericIDArray->m_uiSize` off-by-one. |
| Cross-Save Caller | `LoadGame` (`:1692-1693`) & `RevertCurrentChanges` (`:6506-6507`) | `NO` | Calls `GetNumericIDFromArray` with an index from the **outgoing** save's `ChangeData` buffer AFTER `LoadNumericIDArrays` has already overwritten `m_pNumericIDArray` with the **incoming** save's smaller table — can hit `index == incoming_m_uiSize` purely in vanilla gameplay! |
| Open PR Fix | PR `#144` (`TESSaveLoadGame.cpp` diff lines 1561–1566, 4184, 9286) | `YES` (in PR) | Uses `index < ids.m_uiSize` in `ResolveSavedID`, preserves `outgoingIDs` across `LoadGame`/`RevertCurrentChanges`, and delegates `:8653` to `GetNumericIDFromArray`. |

### Block 5: Step-by-Step Chronological Trigger Witness (`T0..Tk`)
- **T0 (Pure gameplay cross-save OR crafted `.ess`):** Save A has an unloaded moved reference whose `MovedReferenceData::iOriginalLocationID` (or `RefData.iLocationID`) is index `100` (valid in Save A, which has `>= 101` numeric IDs). Save B has exactly `isize == 100` numeric IDs (or a crafted `.ess` with `isize == 100` and a record referencing index `100`).
- **T1:** Load Save A, then load Save B (`TESSaveLoadGame::LoadGame`).
- **T2:** `LoadNumericIDArrays` (`:6336-6353`) loads `isize == 100` entries into `m_pNumericIDArray` (freshly allocated at `m_uiMaxSize = 100`, or `100 + 50*k` matching the high-water `m_uiMaxSize`), so `m_uiSize == m_uiMaxSize == 100`.
- **T3:** `LoadGame:1692` or `RevertCurrentChanges:6506` (or `LoadGame:1560` on a crafted `.ess`) calls `GetNumericIDFromArray(100)`.
- **T4:** `100 > 100` (`:3740`) evaluates to `false`, and `:3742` reads `m_pNumericIDArray->m_pBase[100]` — 4 bytes past the end of the `new UInt32[100]` heap allocation, faulting immediately with `0xC0000005` under `--guard-heap 1`.

### Block 6: Sibling & Ripple-Surface Inventory
- **Horizontal Siblings:**
  - `TESSaveLoadGame::PurgeSavedDataForLocation` (`TESSaveLoadGame.cpp:8653`): exact same `>` off-by-one (also fixed by PR `#144`).
  - `TESSaveLoadGame::GetWorldSpaceIDFromArray` (`TESSaveLoadGame.cpp:3583`): already fixed by Bethesda in v1.2 (`>=`).
- **Null-pointer note:** `m_pNumericIDArray` and `m_pWorldSpaceIDArray` are allocated in `TESSaveLoadGame::TESSaveLoadGame()` (`:8402-8404`) and only freed in `~TESSaveLoadGame()` (`:8425-8434`), so neither array pointer is null during normal execution.

### Block 7: Best Counter-Arguments & Open Uncertainties for Stage-3 Review
- **High-water `m_uiMaxSize` slack:** `NiTLargeArray::RemoveAll()` (`NiTLargeArray.inl:93-99`) resets `m_uiSize = 0` without shrinking `m_uiMaxSize`. Therefore, in a cross-save transition from a larger Save A (`m_uiMaxSize >= 150`) to a smaller Save B (`isize == 100`), `m_pBase[100]` still lies inside `m_pBase`'s existing allocation (reading a zeroed stale slot rather than faulting). To trigger a true heap buffer over-read (`0xC0000005` under `--guard-heap 1`), Save B's `isize` must equal `m_uiMaxSize` (`100 + 50*k` >= session high-water mark), which occurs immediately on the first load of a crafted `.ess` with `isize == 100` (or `150`, `200`, ...) and an index equal to `isize`.
- **PR `#144` coverage:** Fully fixed by PR `#144`; retained for Stage 3 per `COVERED_BY_OPEN_PR(#144)` policy.

---
