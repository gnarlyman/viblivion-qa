## EVIDENCE_PACKET: PKT-au1a1b-02

### Block 1: Header & Deduplication Metadata
- **Packet ID:** `PKT-au1a1b-02`
- **Merged Stage-1 Leads:** `["AU-1A-1b-L02"]`
- **Playbook Rule & Axes:** `PB-004` (`BUFFER_ARITHMETIC`, `SAVELOAD_SYMMETRY`, `MOD_LIMITS`)
- **Primary Location & Symbol:** `src/TESShared/TESSaveLoadGame.cpp:5053-5100` (`TESSaveLoadGame::SaveGlobals`) & `src/TESShared/TESSaveLoadGame.cpp:8453-8492` (`TESSaveLoadGame::LoadGlobals`)
- **Impact Class:** `HEAP_STACK_OVERFLOW` / `SAVE_CORRUPTION`
- **`pr_relation`:** `COVERED_BY_OPEN_PR(#71)` *(Open PR `#71` replaces `SaveGlobals` with `SavedGlobals` using `UInt32 bytes = count * sizeof(SavedGlobals::Entry)` streamed directly, caps `Collect()` at `0xFFFF`, adds `SavedGlobals::FitsInFile`, and updates `LoadGlobals` to `UInt32 isize = icount * sizeof(SavedGlobals::Entry)` with `if (isize)` guard. Passed forward per Stage-2 contract so Stage-3 tracks it while `#71` remains unmerged.)*

### Block 2: Defect Claim & Violated Engine Invariant
The `.ess` global-variable array stores a 2-byte `UInt16 icount` followed by `icount * 8` bytes (`{UInt32 formID, float value}`), so total payload size reaches up to `524,282` bytes (`> UINT16_MAX`). Both `SaveGlobals` (`5077`) and `LoadGlobals` (`8463`) compute the buffer byte size in a **`UInt16`** (`icount * 8 + 2` and `icount * 8`), wrapping modulo `65,536` whenever `icount >= 8192`. `SaveGlobals` allocates a tiny buffer via `CreateBuffer(usSize)` and overflows it by `64..512 KB` on write; `LoadGlobals` allocates `0` bytes (at `icount == 8192`, returning a non-null 16-byte guard block under `--guard-heap 1` or tiny `malloc(0)` chunk) and performs up to `512 KB` of sequential out-of-bounds reads past `ptempBuffer`.

### Block 3: Verbatim Primary & Multi-Hop Code Slices

```cpp
// src/TESShared/TESSaveLoadGame.cpp:5053-5100 (SaveGlobals; OBLIVION_VERSION >= OBLIVION_1_2_0214 active)
void TESSaveLoadGame::SaveGlobals(BSFile* apFile)
{
    BSSimpleList<TESGlobal*>* pglobals = pDataHandler->GetGlobalList();
#if OBLIVION_VERSION < OBLIVION_1_2_0214
    UInt32 uiNum = 0;
    BSSimpleList<TESGlobal*>* pNode = pglobals;
    while (pNode)
    {
        if (pNode->GetItem())
            uiNum++;
        pNode = pNode->m_pkNext;
    }
    UInt32 uiCount = uiNum;
    UInt16 usSize = uiNum * 8 + 2;
#else
    UInt16 icount = 0;
    BSSimpleList<TESGlobal*>* pNode = pglobals;
    while (pNode)
    {
        if (pNode->GetItem())
            icount++;
        pNode = pNode->m_pkNext;
    }
    UInt32 uiCount = icount;
    UInt16 usSize = icount * 8 + 2;
#endif
    CreateBuffer(usSize);
    UInt8* ptempBuffer = (UInt8*)m_pBuffer;
#ifdef XENON
    // Xbox: the 16-bit count itself is saved (big-endian, so the low half of uiCount would be wrong).
    SaveGameData(&icount, 2);
#else
    SaveGameData(&uiCount, 2);
#endif
    for (; pglobals; pglobals = pglobals->m_pkNext)
    {
        TESGlobal* pglobal = pglobals->m_item;
        if (!pglobal)
            continue;
        UInt32 uiID = pglobal->GetFormID();
        float fvalue = pglobal->GetValue();
        SaveNumericID(&uiID, 4);
        SaveGameData(&fvalue, 4);
    }
    SaveBuffer(apFile, ptempBuffer, usSize);
    DestroyBuffer(ptempBuffer);
    if (m_pSaveLoadStats)
        m_pSaveLoadStats->AddExtraStat(usSize, "Global Variables");
}
```

```cpp
// src/TESShared/TESSaveLoadGame.cpp:8453-8492 (LoadGlobals)
void TESSaveLoadGame::LoadGlobals(BSFile* apFile)
{
    BSSimpleList<void*> Globals;
    BSSimpleList<TESGlobal*>* pglobals = pDataHandler->GetGlobalList();
    while (pglobals)
    {
        if (pglobals->m_item)
            Globals.AddHead(pglobals->m_item);
        pglobals = pglobals->m_pkNext;
    }
    UInt16 icount;
    LoadBuffer(apFile, &icount, 2);
    UInt16 isize = icount * 8;
    m_pBuffer = (UInt8*)g_formHeap.AllocateMemory(isize, 1);
    if (!m_pBuffer)
        Error("Could not create save buffer, out of memory.");
    UInt8* ptempBuffer = (UInt8*)m_pBuffer;
    LoadBuffer(apFile, ptempBuffer, isize);
    for (SInt32 i = 0; i < icount; i++)
    {
        UInt32 iglobalID;
        LoadNumericID(&iglobalID, 4);
        float fvalue;
        memcpy(&fvalue, m_pBuffer, sizeof(fvalue));
        AdvanceBuffer(4);
        if (!_finite(fvalue) || _isnan(fvalue))
            fvalue = 0.0f;
        TESGlobal* pglobal = dynamic_cast<TESGlobal*>(TESForm::GetFormByNumericID(iglobalID));
        if (pglobal)
        {
            pglobal->SetValue(fvalue);
            Globals.Remove(pglobal);
        }
    }
    g_formHeap.FreeIfNotNull(ptempBuffer);
    m_pBuffer = 0;
    RevertGlobals((BSSimpleList<TESGlobal*>*)&Globals);
    if (m_pSaveLoadStats)
        m_pSaveLoadStats->AddExtraStat(isize, "Global Variables");
}
```

```cpp
// src/SDK/BSMemory/MemoryHeap.cpp:691-711 (GuardHeap::Alloc when isize == 0 under --guard-heap 1)
    static void* Alloc(size_t size)
    {
        size_t rounded = (size + 15) & ~(size_t)15;
        if (!rounded)
            rounded = 16;
        size_t pages = (rounded + sizeof(Header) + kPage - 1) / kPage;
        LONG64 first = InterlockedExchangeAdd64(&iNextPage, (LONG64)(pages + 1)); // +1: the guard page
        if ((size_t)(first + pages + 1) * kPage > kArena)
            __debugbreak();                              // arena exhausted
        char* base = pArena + (size_t)first * kPage;
        if (!VirtualAlloc(base, pages * kPage, MEM_COMMIT, PAGE_READWRITE))
            __debugbreak();
        char* user = base + pages * kPage - rounded;
```

### Block 4: Complete Sink / Caller / Lock Audit Matrix
| Hop Role | Symbol & `file:lines` | Clears / Guards State? | Exact Observation |
|---|---|---|---|
| Caller (Save) | `TESSaveLoadGame::SaveGlobalData` (`TESSaveLoadGame.cpp:7265`) | `NO` | Calls `TESSaveLoadGame::SaveGlobals(apFile)` unconditionally on every `SaveGame`. |
| Caller (Load) | `TESSaveLoadGame::LoadGlobalData` (`TESSaveLoadGame.cpp:7587`) | `NO` | Calls `LoadGlobals(apFile)` unconditionally on every `LoadGame`. |
| Allocator (`isize==0`) | `MemoryHeap::AllocateMemory` / `GuardHeap::Alloc` (`MemoryHeap.cpp:284,691-705`) | `NO` | `AllocateMemory(0, 1)` returns non-null 16-byte block abutting a `PAGE_NOACCESS` guard page (`--guard-heap 1`) or CRT `malloc(0)` chunk. |

### Block 5: Step-by-Step Chronological Trigger Witness (`T0..Tk`)
- `T0`: A modded load order (or single test `.esp`) defines `8,192` `GLOB` (`TESGlobal`) records (total `icount >= 8192`).
- `T1`: User executes `save test` -> `SaveGame` -> `SaveGlobalData:7265` -> `SaveGlobals`.
- `T2`: `SaveGlobals:5077` computes `UInt16 usSize = 8192 * 8 + 2` -> wraps to `2`.
- `T3`: `SaveGlobals:5079` calls `CreateBuffer(2)`, writes 2-byte count, then loop `5086-5095` writes `65,536` bytes past the 2-byte slab -> immediate `0xC0000005` AV (and on standard heap, truncates the `.ess` global block to 2 bytes, corrupting the save).
- `T4` (Load path): Loading a `.ess` whose global count is `8192` hits `LoadGlobals:8463` (`UInt16 isize = 0`), allocates 0 bytes (16 bytes under `--guard-heap 1`), reads 0 bytes from disk, then loop `8469-8483` reads `65,536` bytes starting at `ptempBuffer`, faulting at byte 16 (`0xC0000005`).

### Block 6: Sibling & Ripple-Surface Inventory
- **Horizontal Siblings:** `SAVE_GLOBAL_SECTION` (`TESSaveLoadGame.cpp:7202-7214`) also uses `UInt16 isize` for TES/ProcessLists/Regions global sections (PR `#71` additionally addresses `TESRegion` extended weather overflow).
- **Sink Call-Site Siblings:** `SaveGlobals` (`5068`) also wraps `UInt16 icount` itself at `65,536` globals (also addressed by PR `#71`'s `SavedGlobals::Collect()`).

### Block 7: Best Counter-Arguments & Open Uncertainties for Stage-3 Review
- Vanilla `Oblivion.esm` + DLCs contain far fewer than 8,192 globals (~400–600), so triggering requires a large modded load order (or crafted `.esp`/`.ess`). However, `PB-004`/`MOD_LIMITS` explicitly covers mod-scale ceilings and `.ess` boundary fixtures, and PR `#71` was specifically authored to fix this exact bug (currently unmerged).

---
