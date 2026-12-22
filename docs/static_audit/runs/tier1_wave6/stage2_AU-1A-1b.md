### Part 1: Disposition Summary (`stage2_decisions.json`)

```json
{
  "cluster_id": "au1a1b",
  "audit_unit_id": "AU-1A-1b",
  "killed_leads": [
    {
      "lead_id": "AU-1A-1b-L09",
      "status": "KILLED_STAGE2",
      "reason": "GUARD_PROVEN",
      "fp_filter_id": "FP-004",
      "dormant_shunt": false,
      "kill_proof": "src/TESShared/TESObjectCELL.cpp:5125-5128 — TESObjectCELL::AddReference(TESObjectREFR* apRef) immediately guards `if (!apRef || !apRef->GetObjectReference()) return;` on its first executable line, so passing nullptr from TESSaveLoadGame::CreateReferenceFromFile at src/TESShared/TESSaveLoadGame.cpp:6518 is a safe no-op."
    }
  ],
  "survived_packets": [
    "PKT-au1a1b-01",
    "PKT-au1a1b-02",
    "PKT-au1a1b-03",
    "PKT-au1a1b-04",
    "PKT-au1a1b-05",
    "PKT-au1a1b-06",
    "PKT-au1a1b-07",
    "PKT-au1a1b-08",
    "PKT-au1a1b-09",
    "PKT-au1a1b-10",
    "PKT-au1a1b-11"
  ]
}
```

---

### Part 2: Self-Contained 7-Block Evidence Packets

## EVIDENCE_PACKET: PKT-au1a1b-01

### Block 1: Header & Deduplication Metadata
- **Packet ID:** `PKT-au1a1b-01`
- **Merged Stage-1 Leads:** `["AU-1A-1b-L01"]`
- **Playbook Rule & Axes:** `PB-004` (`BUFFER_ARITHMETIC`, `SAVELOAD_SYMMETRY`, `MOD_LIMITS`)
- **Primary Location & Symbol:** `src/TESShared/TESSaveLoadGame.cpp:5873-5913` (`TESSaveLoadGame::UnloadForm`) & sibling `src/TESShared/TESSaveLoadGame.cpp:1018-1035` (`TESSaveLoadGame::SaveGame`)
- **Impact Class:** `HEAP_STACK_OVERFLOW` / `SAVE_CORRUPTION`
- **`pr_relation`:** `NONE` *(Untouched by PRs `#71`, `#115`, `#144`. Distinct addition-site wrap from `S-1` (`ExtraDataList::GetSaveSize` internal `UInt16` wrap): here `GetSaveSize(iflags)` returns a valid non-wrapped value in `65492..65535` and the wrap occurs in `UnloadForm`/`SaveGame` when adding `GetInitialDataSaveSize()`.)*

### Block 2: Defect Claim & Violated Engine Invariant
`TESSaveLoadGame::CreateBuffer(UInt32 aiSize)` allocates a fixed, non-reallocating heap slab (`FP-008`), so the sum `apForm->GetSaveSize(iflags) + GetInitialDataSaveSize(apForm, iflags)` must never wrap modulo 65,536 before sizing the buffer. Both `UnloadForm` (`5873-5874`) and `SaveGame` (`1018-1019`) accumulate `GetInitialDataSaveSize` (up to `0x2C` = 44 bytes) into a `UInt16 isize` variable. When a modded actor/container's valid non-wrapped `GetSaveSize(iflags)` falls in `65492..65535`, `isize` wraps to `0..43`: `UnloadForm` allocates `4..47` bytes via `CreateBuffer(isize + 4)` and writes ~65 KB past the slab end (`0xC0000005` under `--guard-heap 1`), while `SaveGame` either overflows `CreateBuffer(isize)` by ~65 KB or (at `isize == 0`) silently drops the entire form record payload from the `.ess` file.

### Block 3: Verbatim Primary & Multi-Hop Code Slices

```cpp
// src/TESShared/TESSaveLoadGame.cpp:3272-3292 (GetInitialDataSaveSize)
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

```cpp
// src/TESShared/TESSaveLoadGame.cpp:5865-5917 (UnloadForm; OBLIVION_VERSION >= OBLIVION_1_2_0214 active)
#if OBLIVION_VERSION >= OBLIVION_1_2_0214 // 1.0/1.1 have no save-game lock
    TESSaveLoadGame::SaveGameCriticalSection.Enter("TESSaveLoadGame::UnloadForm");
#endif
    UInt32 iflags = CheckNewReference(apForm, pchange->GetFlags());
    BufferHeader bufferHeader;
    bufferHeader.cFormType = apForm->GetFormType();
    bufferHeader.cVersion = GetCurrentVersion();
    SaveFormHeader saveFormHeader(bufferHeader, apForm->GetFormID(), iflags);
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
    pchange->SetBuffer(pBuffer);
    pchange->SetFlags(iflags);
    SetCurrentlySavingFormHeader(0);
    m_pBuffer = 0;
#if OBLIVION_VERSION >= OBLIVION_1_2_0214 // 1.0/1.1 have no save-game lock
    TESSaveLoadGame::SaveGameCriticalSection.Leave();
#endif
    return true;
```

```cpp
// src/TESShared/TESSaveLoadGame.cpp:1016-1035 (SaveGame sibling)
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
```

```cpp
// src/TESShared/TESSaveLoadGame.cpp:2060-2066 (CreateBuffer)
void* TESSaveLoadGame::CreateBuffer(UInt32 aiSize)
{
    m_pBuffer = g_formHeap.AllocateMemory(aiSize, 1);
    if (!m_pBuffer)
        Error("Could not create save buffer, out of memory.");
    return m_pBuffer;
}
```

### Block 4: Complete Sink / Caller / Lock Audit Matrix
| Hop Role | Symbol & `file:lines` | Clears / Guards State? | Exact Observation |
|---|---|---|---|
| Caller (Unload) | `TESObjectCELL::RemoveAllTempData` (`TESObjectCELL.cpp:1678`) | `NO` | Calls `pSaveLoadGame->UnloadForm(pref)` on non-persistent refs during cell unload / `pcb`. |
| Caller (Unload) | `TESObjectREFR::MoveRefToNewSpace` (`TESObjectREFR.cpp:600`) | `NO` | Calls `pSaveLoadGame->UnloadForm(apRef)` when moving non-persistent low-process mobile objects out of loaded cells. |
| Caller (Unload) | `Actor` (`Oblivion/AI/Actor.cpp:1774`) | `NO` | Calls `pSaveLoadGame->UnloadForm(this)`. |
| Caller (Save) | `TESSaveLoadGame::SaveGame` (`TESSaveLoadGame.cpp:1018-1035`) | `NO` | Same `UInt16 isize += GetInitialDataSaveSize(...)` wrap; also silently skips writing payload when `isize` wraps to `0`. |
| Allocator | `TESSaveLoadGame::CreateBuffer` (`TESSaveLoadGame.cpp:2060-2066`) | `NO` | Allocates exact `isize + 4` (or `isize`) bytes from `g_formHeap` without growth. |

### Block 5: Step-by-Step Chronological Trigger Witness (`T0..Tk`)
- `T0`: A moved or created container/actor (`iflags` has `0x80000000 | 0xC` -> `GetInitialDataSaveSize == 44`, or `0x2` -> `36`) accumulates inventory/extra data so `apForm->GetSaveSize(iflags)` returns `65500` (valid non-wrapped `UInt16`).
- `T1`: Player transitions cells or runs `pcb`, invoking `TESObjectCELL.cpp:1678` -> `TESSaveLoadGame::UnloadForm(pref)`.
- `T2`: `TESSaveLoadGame.cpp:5873-5874` computes `UInt16 isize = 65500; isize += 44;` -> wraps modulo 65,536 to `isize = 8`.
- `T3`: `TESSaveLoadGame.cpp:5904` calls `CreateBuffer(12)` allocating 12 bytes (ending at a guard page under `--guard-heap 1`).
- `T4`: `TESSaveLoadGame.cpp:5905-5907` writes 4-byte `BufferHeader`, then `SaveInitialData` writes 44 bytes -> immediate 36-byte heap write overflow inside `SaveInitialData` (`0xC0000005` AV), followed by `apForm->SaveGame(iflags)` writing another 65,500 bytes past the heap allocation. (Or in `SaveGame:1018-1028`, `65492 + 44 = 0` skips writing the record body entirely while leaving `iSize == 0` in the `.ess` header.)

### Block 6: Sibling & Ripple-Surface Inventory
- **Horizontal Siblings:** `TESSaveLoadGame::SaveGame` (`TESSaveLoadGame.cpp:1018-1035`) has the identical `UInt16 isize += GetInitialDataSaveSize(...)` wrap. `PlayerCharacter.cpp:6131` calls `CreateBuffer(isize + 4)` on a `UInt16` `GetSaveSize` return (same 16-bit format ceiling).
- **Sink Call-Site Siblings:** `BufferHeader::iSize` and `.ess` form header `iSize` are `UInt16`, so even if `S-1` fixes `ExtraDataList::GetSaveSize`, `UnloadForm` and `SaveGame` still wrap when adding `GetInitialDataSaveSize` unless widened to `UInt32` and checked against `0xFFFF` before `CreateBuffer`.

### Block 7: Best Counter-Arguments & Open Uncertainties for Stage-3 Review
- **Overlap with `S-1`:** Stage-3 should decide whether to track this as a standalone `S-n` or fold it as a sibling wrap site of `S-1`. Key distinction: `S-1` requires `ExtraDataList::GetSaveSize` itself to exceed `65535`, whereas `PKT-au1a1b-01` triggers even when `GetSaveSize` is strictly `<= 65535` (specifically `65492..65535`) and hits `UnloadForm` during normal cell eviction/gameplay, not only `SaveGame`.
- Reaching `GetSaveSize >= 65492` requires a large modded/scripted inventory or extra-data list (~2,000–4,000 distinct extra-data item stacks on one container/NPC), which is trivially scriptable via console `additem` / `.esp` and realistic in heavy modded saves.

---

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

## EVIDENCE_PACKET: PKT-au1a1b-03

### Block 1: Header & Deduplication Metadata
- **Packet ID:** `PKT-au1a1b-03`
- **Merged Stage-1 Leads:** `["AU-1A-1b-L03"]`
- **Playbook Rule & Axes:** `PB-004` (`BUFFER_ARITHMETIC`, `SAVELOAD_SYMMETRY`, `RENDER_RESOURCE`)
- **Primary Location & Symbol:** `src/TESShared/TESSaveLoadGame.cpp:6104-6210` (`TESSaveLoadGame::ReadSaveGameData`), `src/Oblivion/Interface/Menus/LoadMenu.cpp:105-146` (`LoadgameMenu::UpdatePictureText`), `src/Oblivion/Interface/Menus/SaveMenu.cpp:800-827` (`SaveMenu::UpdatePictureText`), `src/Oblivion/Misc/Main.cpp:3989-4045` (`TakeSaveGameScreenShot`)
- **Impact Class:** `HEAP_STACK_OVERFLOW` / `NULL_DEREF_CRASH`
- **`pr_relation`:** `OVERLAPS_OPEN_PR(#144)_STILL_PRESENT` *(PR `#144` fixes `ReadSaveGameData` in `TESSaveLoadGame.cpp` — bounds-checked reads, `rows = max(width, height)`, NUL validation, and null check on `NiSourceTexture::Create()` — but does NOT fix the `LoadMenu.cpp:145` / `SaveMenu.cpp:826` `sprintf(TempString[0x12C], ...)` stack overflow or `TakeSaveGameScreenShot` portrait OOB read in `Main.cpp:4005-4039`.)*

### Block 2: Defect Claim & Violated Engine Invariant
Save-header deserialization and menu preview formatting must never overflow pixel buffers, stack string buffers, or dereference null textures. On `origin/main`, `ReadSaveGameData` has four defects: (1) allocates `new NiPixelData(iwidth, iwidth, ...)` instead of `(iwidth, iheight, ...)` and reads `iheight * iwidth * 3` unchecked bytes into it (overflowing whenever `iheight > iwidth` — including legitimate portrait-aspect saves from `TakeSaveGameScreenShot` — or on any corrupt/large header dimensions); (2) copies `UInt8 clength` bytes into `apPlayerName`/`apLocationName` without NUL-termination or `clength == 0` initialization of `apPlayerName`; (3) unconditionally calls `ptexture->IncRefCount()` when `NiSourceTexture::Create()` can return `0`. Furthermore (still present even with PR `#144` applied), `LoadgameMenu::UpdatePictureText:145` and `SaveMenu::UpdatePictureText:826` format up to `255 + 255 + ~50` bytes (`pPlayername`, `pLocationname`, `pLevel`, `pDay`, `pFileDate`) via unbounded `sprintf` into a 300-byte `char TempString[0x12C]` stack buffer.

### Block 3: Verbatim Primary & Multi-Hop Code Slices

```cpp
// src/TESShared/TESSaveLoadGame.cpp:6104-6210 (ReadSaveGameData)
NiTexture* TESSaveLoadGame::ReadSaveGameData(BSFile* apFile, UInt32 aiSize, UInt32* apSaveGameNumber, char* apPlayerName,
    UInt16* apLevel, char* apLocationName, float* apGameDate, _SYSTEMTIME* apFileDate,
    UInt32* apTotalPlayingTime, SInt32* apScreenShotHeight)
{
    UInt8* ptempBuffer = (UInt8*)CreateBuffer(aiSize);
    ReadFile(apFile, ptempBuffer, aiSize);

    UInt8 ucVersion = pSaveLoadGame->m_cCurrentVersion;
    if (ucVersion >= 0x38)
    {
        UInt32 isavegameNumber;
        LoadGameData(&isavegameNumber, 4);
        if (apSaveGameNumber)
            *apSaveGameNumber = isavegameNumber;
    }
    if (pSaveLoadGame->m_cCurrentVersion < 0x38 && apSaveGameNumber)
        *apSaveGameNumber = 0;

    UInt8 clength;
    LoadGameData(&clength, 1);
    if (apPlayerName)
        LoadGameData(apPlayerName, clength);
    else
        AdvanceBuffer(clength);

    UInt16 ilevel = 0;
    if (pSaveLoadGame->m_cCurrentVersion >= 0x34)
    {
        LoadGameData(&ilevel, 2);
    }
    if (apLevel)
        *apLevel = (UInt16)ilevel;

    LoadGameData(&clength, 1);
    if (apLocationName)
    {
        if (clength)
        {
            LoadGameData(apLocationName, clength);
        }
        else
        {
            strcpy(apLocationName, sMenuDisplayUnknownLocationString.uValue.str);
        }
    }
    else if (clength)
    {
        AdvanceBuffer(clength);
    }

    float fgameDate;
    LoadGameData(&fgameDate, 4);
    if (apGameDate)
        *apGameDate = fgameDate;

    UInt32 itotalPlayingTime = 0;
    if (pSaveLoadGame->m_cCurrentVersion >= 0x1D)
    {
        LoadGameData(&itotalPlayingTime, 4);
    }
    if (apTotalPlayingTime)
        *apTotalPlayingTime = itotalPlayingTime;

    _SYSTEMTIME localTime;
    memset(&localTime, 0, sizeof(localTime));
    if (pSaveLoadGame->m_cCurrentVersion >= 0x38)
    {
        LoadGameData(&localTime, sizeof(localTime));
    }
    if (pSaveLoadGame->m_cCurrentVersion < 0x38)
        localTime = apFile->GetLastSaveTime();
    if (apFileDate)
        *apFileDate = localTime;

    UInt32 iscreenshotSize;
    LoadGameData(&iscreenshotSize, 4);
    NiTexture* ptexture = 0;
    if (iscreenshotSize)
    {
        if (apScreenShotHeight)
        {
            SInt32 iwidth;
            LoadGameData(&iwidth, 4);
            SInt32 iheight;
            LoadGameData(&iheight, 4);
            *apScreenShotHeight = iheight;
            if (pSaveLoadGame->m_cCurrentVersion < 0x2E)
                AdvanceBuffer(0x24);
            NiPixelFormat pixelFormat(NiPixelFormat::RGB24);
            NiPixelData* ppixelData = new NiPixelData(iwidth, iwidth, pixelFormat, 1, 1);
            UInt32 uiSize = iheight * iwidth * 3;
            LoadGameData(ppixelData->GetPixels(), uiSize);
            NiTexture::FormatPrefs prefs;
            prefs.m_ePixelLayout = NiTexture::FormatPrefs::TRUE_COLOR_32;
            prefs.m_eMipMapped = NiTexture::FormatPrefs::NO;
            prefs.m_eAlphaFmt = NiTexture::FormatPrefs::NONE;
            ptexture = NiSourceTexture::Create(ppixelData, prefs);
            ptexture->IncRefCount();
        }
        else
        {
            AdvanceBuffer(iscreenshotSize);
        }
    }
    DestroyBuffer(ptempBuffer);
    return ptexture;
}
```

```cpp
// src/Gamebryo2.0/CORELIBS/NiMain/NiSourceTexture.cpp:395-412 (nullability of Create)
NiSourceTexture* NiSourceTexture::Create(NiPixelData* pkPixelData, FormatPrefs& kPrefs)
{
    NiSourceTexture* pkTexture = new NiSourceTexture;
    assert(pkTexture);

    pkTexture->m_kFormatPrefs = kPrefs;
    pkTexture->m_spSrcPixelData = pkPixelData;

    if (ms_bPreload && !pkTexture->CreateRendererData())
    {
        delete pkTexture;
        return 0;
    }
    else
    {
        return pkTexture;
    }
}
```

```cpp
// src/Oblivion/Interface/Menus/LoadMenu.cpp:104-149 (LoadgameMenu::UpdatePictureText; SaveMenu.cpp:800-828 is identical)
void LoadgameMenu::UpdatePictureText(SInt32 iNumb)
{
    char TempString[0x12C];
    char pPlayername[0x12C];
    char pLocationname[0x12C];
    char pLevel[0x12C];
    char pDay[0x12C];
    char pFileDate[0x12C];
    SInt32 iscreenShotHeight;
...
    BSFile* pFile = plist->m_item;
    NiTexture* ptexture = pSaveLoadGame->GetSaveGameData(pFile, 0, pPlayername, pLocationname, pLevel, pDay, pFileDate, 0, &iscreenShotHeight, false);
    sprintf(TempString, "%s\n%s\n%s\n%s\n%s", pPlayername, pLocationname, pLevel, pDay, pFileDate);
    this->pLoadText->Set(Tile::eString, TempString);
```

```cpp
// src/Oblivion/Misc/Main.cpp:3989-4041 (TakeSaveGameScreenShot — portrait aspect writes iheight > iwidth and overreads kRect.pBits)
NiPixelData* TakeSaveGameScreenShot(UInt32* apHeight, UInt32* apWidth)
{
...
    NiPointer<BSRenderedTexture> spTarget = BSRenderedTexture::Create(*apWidth, *apHeight, kPrefs, 1, 0);
...
    float fRatio = (float)Renderer::GetScreenHeight() / Renderer::GetScreenWidth();
    SInt32 uiWidth = (SInt32)((SInt32)*apWidth * fRatio);
...
    if (pDevice->CreateOffscreenPlainSurface(*apWidth, *apHeight, kDesc.Format, D3DPOOL_SYSTEMMEM, &pSurface, 0))
...
    pSurface->LockRect(&kRect, 0, D3DLOCK_NOSYSLOCK);
    *apWidth = uiWidth;
    NiPixelData* pData = new NiPixelData(*apHeight, *apWidth, NiPixelFormat::RGB24, 1, 1);
    UInt8* pDst = pData->GetPixels();
    UInt8* pBits = (UInt8*)kRect.pBits;
    for (SInt32 i = 0; i < (SInt32)(*apHeight * *apWidth * 4); i += 4)
```

### Block 4: Complete Sink / Caller / Lock Audit Matrix
| Hop Role | Symbol & `file:lines` | Clears / Guards State? | Exact Observation |
|---|---|---|---|
| Caller (UI) | `LoadgameMenu::UpdatePictureText` (`LoadMenu.cpp:144-146`) | `NO` | Passes uninitialized `char[0x12C]` buffers to `GetSaveGameData`, then unbounded `sprintf` into `TempString[0x12C]` (300 B). Still unfixed in PR `#144`. |
| Caller (UI) | `SaveMenu::UpdatePictureText` (`SaveMenu.cpp:825-827`) | `NO` | Identical uninitialized buffers and `TempString[0x12C]` `sprintf` overflow. Still unfixed in PR `#144`. |
| Caller (Load) | `TESSaveLoadGame::LoadGame` (`TESSaveLoadGame.cpp:1375`) | `NO` | Passes `m_SavedPlayerData.pPlayerName` (`char[260]`) with `apScreenShotHeight == 0`. |
| Producer | `TakeSaveGameScreenShot` (`Main.cpp:3989-4041`) | `NO` | On portrait resolutions (`ScreenHeight > ScreenWidth`), produces `uiShotHeight > 256` (`iheight > iwidth`) and reads past 256x256 `kRect.pBits`. |

### Block 5: Step-by-Step Chronological Trigger Witness (`T0..Tk`)
- `T0` (Screenshot overflow): Run `Oblivion64.exe` in a portrait window (e.g. `720x1280`, `fRatio = 1.77`) and save, OR place a `.ess` with `iwidth = 256, iheight = 300` in `Saves\`.
- `T1`: Open Load/Save menu (`LoadgameMenu::UpdatePictureText:144` -> `GetSaveGameData` -> `ReadSaveGameData`).
- `T2`: `ReadSaveGameData:6193` allocates `new NiPixelData(256, 256, RGB24)` (`196,608` bytes), then `6194-6195` copies `256 * 300 * 3 = 230,400` bytes into `ppixelData->GetPixels()` -> `33,792`-byte heap buffer overflow (`0xC0000005` under `--guard-heap 1`).
- `T3` (`TempString[0x12C]` overflow — present even with PR `#144`): A save with a 150-char player name and 150-char location name (each valid `< 255` bytes) returns valid strings from `GetSaveGameData`; `LoadMenu.cpp:145` / `SaveMenu.cpp:826` executes `sprintf(TempString, "%s\n%s\n%s\n%s\n%s", ...)` writing `> 340` bytes into `char TempString[300]`, smashing the stack (`/GS` `0xC0000409` or AV).

### Block 6: Sibling & Ripple-Surface Inventory
- **Horizontal Siblings:** `LoadMenu.cpp:145` and `SaveMenu.cpp:826` are identical twins (`char TempString[0x12C]`).
- **Sink Call-Site Siblings:** `TakeSaveGameScreenShot` (`Main.cpp:4005-4039`) overreads `kRect.pBits` on portrait resolutions and writes `uiShotHeight > uiShotWidth` into the `.ess` header. Note also `TESSaveLoadGame::GetSaveGameData:3037` passes `apFile` (not `pNewFile`) to `ReadSaveGameData` (identical on PC, though PR `#144` fixes it to `pNewFile`).

### Block 7: Best Counter-Arguments & Open Uncertainties for Stage-3 Review
- On standard landscape displays (`16:9` / `4:3`), `TakeSaveGameScreenShot` outputs `iheight < iwidth` (`144 < 256`), which is why vanilla Gamebryo's square `NiPixelData(iwidth, iwidth)` went unnoticed — portrait displays or modified `.ess` headers trigger the heap overflow immediately.
- PR `#144` completely resolves the `ReadSaveGameData` defects, so Stage-3 should verify whether to track `LoadMenu`/`SaveMenu` `TempString[0x12C]` + `ReadSaveGameData` as one `OVERLAPS_OPEN_PR(#144)_STILL_PRESENT` finding (which stays valid even after `#144` merges).

---

## EVIDENCE_PACKET: PKT-au1a1b-04

### Block 1: Header & Deduplication Metadata
- **Packet ID:** `PKT-au1a1b-04`
- **Merged Stage-1 Leads:** `["AU-1A-1b-L04"]`
- **Playbook Rule & Axes:** `PB-004` (`BUFFER_ARITHMETIC`, `SAVELOAD_SYMMETRY`)
- **Primary Location & Symbol:** `src/TESShared/TESSaveLoadGame.cpp:4815-4870` (`TESSaveLoadGame::GenerateSaveGameFileName`)
- **Impact Class:** `INFINITE_LOOP_HANG` / `HEAP_STACK_OVERFLOW`
- **`pr_relation`:** `COVERED_BY_OPEN_PR(#144)` *(Open PR `#144` fixes this exact defect: widens `acSuffix` to `char[16]`, adds `%s` to the format string, and converts both `acName` and `acPath` to `snprintf` with bounds checks. Passed forward per Stage-2 contract while `#144` remains unmerged.)*

### Block 2: Defect Claim & Violated Engine Invariant
`GenerateSaveGameFileName` uses a retry loop (`do { ... iTry++; } while (!bFree);`) to disambiguate colliding save filenames by appending `acSuffix` (`" #2"`, `" #3"`, ...). At line `4850`, the `sprintf` format string has **7** conversion specifiers for **8** arguments, silently dropping `acSuffix`. Consequently, if `acPath` collides with any pre-existing `.ess` file on `iTry == 0`, `acName` and `acPath` remain byte-for-byte identical on every iteration forever — hanging until `iTry == 99999`, when `sprintf(acSuffix, " #%d", 100000)` writes 9 bytes (`" #100000\0"`) into the 8-byte stack buffer `char acSuffix[8]` and smashes the stack. Independently, `sprintf(acName, ...)` into `char acName[0x104]` is unbounded for long player/cell names.

### Block 3: Verbatim Primary & Multi-Hop Code Slices

```cpp
// src/TESShared/TESSaveLoadGame.cpp:4815-4870 (GenerateSaveGameFileName)
void TESSaveLoadGame::GenerateSaveGameFileName(char* apFileName)
{
    if (!apFileName)
        return;
    BSStringT<char> sMapName;
    char acSuffix[8];
    int iTry = 0;
    const char* pFullName = pPlayer->GetFullName();
    pPlayer->GetMapNameForLocation(sMapName);
    const char* pCellName = sMapName.m_data;
    if (!pCellName)
    {
        if (pPlayer->GetParentCell())
            pCellName = pPlayer->GetParentCell()->GetFormEditorID();
        else
            pCellName = "";
    }
    char acName[0x104];
    char acPath[MAX_PATH];
    bool bFree;
    do
    {
        if (iTry == 0)
            acSuffix[0] = 0;
        else
            sprintf(acSuffix, " #%d", iTry + 1);
        UInt32 uiPlayTime = pPlayer->GetTotalPlayingTime();
        UInt32 uiHours = uiPlayTime / 3600000;
        uiPlayTime %= 3600000;
        UInt32 uiMinutes = uiPlayTime / 60000;
        uiPlayTime %= 60000;
        UInt32 uiSeconds = uiPlayTime / 1000;
        if (!m_iNextSaveNumber)
            GetNextSaveNumber();
        UInt32 uiNumber = this->m_iNextSaveNumber;
        sprintf(acName, "Save %i - %s - %s, Level %i, Playing Time %02i.%02i.%02i", uiNumber, pFullName, pCellName,
            (SInt32)pPlayer->GetLevel(), uiHours, uiMinutes, uiSeconds, acSuffix);
        for (char* pBad = strpbrk(acName, "\\/:*<>?|\""); pBad; pBad = strpbrk(pBad, "\\/:*<>?|\""))
        {
            *pBad = (*pBad == '"' ? 0x27 : 0x20);
            pBad++;
        }
#if defined(VIBLIVION) && (defined(__SWITCH__) || defined(__APPLE__))
        // Player and cell names are in the game's code page; these file systems take only UTF-8 names.
        for (char* p = acName; *p; p++)
        {
            if ((UInt8)*p >= 0x80)
                *p = '_';
        }
#endif
        sprintf(acPath, "%s%s%s.ess", BSUtilities::pPersonalPath, sLocalSavePath.uValue.str, acName);
        bFree = (FileFinder::pFinder ? FileFinder::pFinder->Exist(acPath, 0, 0, 0xFFFFFFFF) : FileFinder::NOTFOUND) == FileFinder::NOTFOUND;
        iTry++;
    } while (!bFree);
    strcpy(apFileName, acName);
}
```

```cpp
// src/TESShared/TESSaveLoadGame.cpp:2530-2535 (Caller: PrepForLoadSave)
    else
    {
        if (!asFileName)
            GenerateSaveGameFileName(sTempName);
        else
            strcpy(sTempName, asFileName);
```

```cpp
// src/TESShared/TESSaveLoadGame.cpp:2365-2405 (GetNextSaveNumber — reads header save number, not filename number)
UInt32 TESSaveLoadGame::GetNextSaveNumber()
{
...
    UInt32 uiHighest = 0;
    if (pNode)
    {
        do
        {
            if (pNode->IsEmpty())
                break;
            BSFile* pSave = pNode->m_item;
            UInt32 uiNumber;
            GetSaveGameDisplayData(pSave, &uiNumber, 0, 0, 0);
            if (uiNumber > uiHighest)
                uiHighest = uiNumber;
            pNode = pNode->m_pkNext;
        } while (pNode);
    }
    ...
    m_iNextSaveNumber = uiHighest + 1;
    return uiHighest + 1;
}
```

### Block 4: Complete Sink / Caller / Lock Audit Matrix
| Hop Role | Symbol & `file:lines` | Clears / Guards State? | Exact Observation |
|---|---|---|---|
| Caller (UI) | `SaveMenu` (`SaveMenu.cpp:1109,1124,1207,1220`) | `NO` | Calls `pSaveLoadGame->SaveGame(0, 0, false)` (or overwrite existing `Save N`), reaching `PrepForLoadSave(0, 0, ACTION_SAVE)`. |
| Caller | `TESSaveLoadGame::PrepForLoadSave` (`TESSaveLoadGame.cpp:2532`) | `NO` | Calls `GenerateSaveGameFileName(sTempName)` whenever `asFileName == nullptr`. |
| Number Source | `TESSaveLoadGame::GetNextSaveNumber` (`TESSaveLoadGame.cpp:2365-2405`) | `NO` | Computes `uiHighest + 1` from `.ess` **header** `isavegameNumber`, NOT filenames; a renamed quicksave/autosave (header number `0`) or copied/corrupt file named `Save 1 - ...` leaves `m_iNextSaveNumber == 1` and collides immediately. |

### Block 5: Step-by-Step Chronological Trigger Witness (`T0..Tk`)
- `T0`: `Saves\` contains a file named `Save 1 - Bendu Olo - Imperial Prison, Level 1, Playing Time 00.00.05.ess` whose internal header `isavegameNumber` is `0` (e.g., a renamed `quicksave.ess` / `autosave.ess`, or any pre-existing file matching the next save name).
- `T1`: User clicks "New Save" in the Save menu (`SaveMenu.cpp:1109` -> `SaveGame(0, 0, false)` -> `PrepForLoadSave:2532` -> `GenerateSaveGameFileName`).
- `T2`: `GetNextSaveNumber()` scans `.ess` headers (`uiHighest == 0`), setting `m_iNextSaveNumber = 1`.
- `T3`: `iTry == 0` formats `acPath` to the existing filename; `FileFinder::Exist(acPath)` returns found (`bFree == false`).
- `T4`: `iTry == 1..99998` formats `" #2"`..`" #99999"` into `acSuffix`, which `sprintf(acName, ...)` drops because `%s` is missing; `acPath` never changes, freezing the game loop across 100,000 filesystem `Exist` checks.
- `T5`: At `iTry == 99999`, `sprintf(acSuffix, " #%d", 100000)` writes 9 bytes into `char acSuffix[8]` -> deterministic stack buffer overflow (`0xC0000409` `/GS` crash).

### Block 6: Sibling & Ripple-Surface Inventory
- **Horizontal Siblings:** `GenerateSaveGameFileName:4850` (`acName[0x104]`) and `4865` (`acPath[MAX_PATH]`) also lack bounds checks (see `PKT-au1a1b-05`).
- **Sink Call-Site Siblings:** No other save-name generator exists on Windows (`BuildSaveContentNames` is `#ifdef XENON` only).

### Block 7: Best Counter-Arguments & Open Uncertainties for Stage-3 Review
- Requires a filename collision on `acPath` (which does not happen on a clean sequentially-numbered `Saves\` folder, but happens deterministically whenever a colliding filename exists with a lower/zero header save number or stale `m_iNextSaveNumber`, e.g. renamed/copied saves or two saves in the same second if `m_iNextSaveNumber` didn't increment).
- Fully fixed by open PR `#144` (`COVERED_BY_OPEN_PR(#144)`).

---

## EVIDENCE_PACKET: PKT-au1a1b-05

### Block 1: Header & Deduplication Metadata
- **Packet ID:** `PKT-au1a1b-05`
- **Merged Stage-1 Leads:** `["AU-1A-1b-L05"]`
- **Playbook Rule & Axes:** `PB-005` (`BUFFER_ARITHMETIC`, `X64_PORT_ABI`)
- **Primary Location & Symbol:** `src/TESShared/TESSaveLoadGame.cpp:5773-5783` (`TESSaveLoadGame::BuildSaveGameList`), `src/TESShared/TESSaveLoadGame.cpp:7351-7354` (`TESSaveLoadGame::ConvertPCSaveGames`), `src/TESShared/TESSaveLoadGame.cpp:4865` (`TESSaveLoadGame::GenerateSaveGameFileName`), siblings `PrepForLoadSave:2535-2558` & `SaveStats::PrintStats:720-721`
- **Impact Class:** `HEAP_STACK_OVERFLOW`
- **`pr_relation`:** `OVERLAPS_OPEN_PR(#144)_STILL_PRESENT` *(PR `#144` fixes `GenerateSaveGameFileName:4865` and `PrepForLoadSave:2535-2558` with `snprintf` / `std::string` length checks, but leaves `BuildSaveGameList:5773-5783`, `ConvertPCSaveGames:7351-7354`, and `SaveStats::PrintStats:720-721` completely unfixed. Distinct from `S-52` which tracks `Main.cpp` `MAX_PATH` overflows.)*

### Block 2: Defect Claim & Violated Engine Invariant
Concatenating `BSUtilities::pPersonalPath` (`char[260]`, unclamped user profile path), `sLocalSavePath.uValue.str` (user-configurable INI string), and a `WIN32_FIND_DATAA::cFileName` (up to 259 bytes) or save name into a fixed `char[260]` (`MAX_PATH`) stack buffer requires bounded formatting (`snprintf` / length checks). `BuildSaveGameList` (`5773-5783`), `ConvertPCSaveGames` (`7351-7354`), `GenerateSaveGameFileName` (`4865`), `PrepForLoadSave` (`2535-2558`), and `SaveStats::PrintStats` (`720-721`) all perform unbounded `lstrcpyA`/`lstrcatA`/`sprintf` into `char[260]` stack buffers. Any `.ess` file in `Saves\` whose filename exceeds `~200` bytes (standard Windows Documents path is ~55 bytes), or a custom `sLocalSavePath` INI entry, smashes the stack immediately upon entering the Main Menu, Load Menu, or Save Menu.

### Block 3: Verbatim Primary & Multi-Hop Code Slices

```cpp
// src/TESShared/TESSaveLoadGame.cpp:5768-5789 (BuildSaveGameList — #else / Windows x64 branch)
    char szSearchFilename[260];
    char sFileNameAndPath[260];
    WIN32_FIND_DATAA data;
    if (m_pSaveGameList)
        DeleteSaveGameList();
    m_pSaveGameList = new BSSimpleList<SaveGameFile*>();
    lstrcpyA(szSearchFilename, BSUtilities::pPersonalPath);
    lstrcatA(szSearchFilename, sLocalSavePath.uValue.str);
    lstrcatA(szSearchFilename, "*.ess");
    HANDLE handle = FindFirstFileA(szSearchFilename, &data);
    if (handle != INVALID_HANDLE_VALUE)
    {
        do
        {
            if (data.nFileSizeHigh || data.nFileSizeLow)
            {
                sprintf(sFileNameAndPath, "%s%s%s", BSUtilities::pPersonalPath, sLocalSavePath.uValue.str, data.cFileName);
                m_pSaveGameList->Insert(new SaveGameFile(sFileNameAndPath, NiFile::READ_ONLY, 0x20000), TESSaveLoadGame::SaveGameCompare);
            }
        } while (FindNextFileA(handle, &data));
        FindClose(handle);
    }
```

```cpp
// src/TESShared/TESSaveLoadGame.cpp:7334-7358 (ConvertPCSaveGames)
bool TESSaveLoadGame::ConvertPCSaveGames()
{
    char acBuffer[0xAA000];
    char acDest[260];
    char acSearch[260];
    char acSource[260];
    WIN32_FIND_DATAA kFind;
    bool bResult = false;
    lstrcpyA(acSearch, "XBoxSaves\\*.*");
    HANDLE hFind = FindFirstFileA(acSearch, &kFind);
    if (hFind != INVALID_HANDLE_VALUE)
    {
        do
        {
            if (!kFind.nFileSizeHigh && !kFind.nFileSizeLow)
                continue;
            bResult = true;
            sprintf(acSource, "XBoxSaves\\%s", kFind.cFileName);
            BSFile* pIn = new BSFile(acSource, NiFile::READ_ONLY, 0x20000, false);
            pIn->Open(false, false);
            sprintf(acDest, "%s%s%s.ess", BSUtilities::pPersonalPath, sLocalSavePath.uValue.str, kFind.cFileName);
```

```cpp
// src/TESShared/TESSaveLoadGame.cpp:718-722 (SaveStats::PrintStats sibling)
    char szFileName[MAX_PATH];
    lstrcpyA(szFileName, apFileName);
    lstrcatA(szFileName, ".txt");
```

```cpp
// src/TESShared/TESSaveLoadGame.cpp:2535-2558 (PrepForLoadSave sibling — fixed in PR #144, active on main)
        sprintf(sFileAndPath, "%s%s%s.ess", BSUtilities::pPersonalPath, sLocalSavePath.uValue.str, sTempName);
        if (!aeAction)
        {
            char psavesDirectory[260];
            strcpy(psavesDirectory, BSUtilities::pPersonalPath);
            strcat(psavesDirectory, sLocalSavePath.uValue.str);
...
            for (SInt32 iBackup = isavegameBackupCount - 1; iBackup >= 0; iBackup--)
            {
                strcpy(sbackupFileAndPath, BSUtilities::pPersonalPath);
                strcat(sbackupFileAndPath, sLocalSavePath.uValue.str);
                strcat(sbackupFileAndPath, sTempName);
                for (SInt32 i = 0; i < iBackup; i++)
                    strcat(sbackupFileAndPath, ".bak");
```

### Block 4: Complete Sink / Caller / Lock Audit Matrix
| Hop Role | Symbol & `file:lines` | Clears / Guards State? | Exact Observation |
|---|---|---|---|
| Caller | `MainMenu` (`MainMenu.cpp:487,566,657`) | `NO` | Calls `pSaveLoadGame->BuildSaveGameList()` automatically on Main Menu load/interaction. |
| Caller | `LoadMenu` (`LoadMenu.cpp:383,385,389,532`) | `NO` | Calls both `BuildSaveGameList()` and `ConvertPCSaveGames()` when opening the Load menu. |
| Caller | `SaveMenu` (`SaveMenu.cpp:1003,1052,1055`) | `NO` | Calls both `ConvertPCSaveGames()` and `BuildSaveGameList()` when opening the Save menu. |
| Caller | `Script::SaveGame` (`TESScriptFunctions.cpp:645-656`) | `NO` | Passes `szFilename` (up to `0x104` chars) to `SaveGame` -> `PrepForLoadSave` -> `SaveStats::PrintStats` (if `iflag != 0`). |

### Block 5: Step-by-Step Chronological Trigger Witness (`T0..Tk`)
- `T0`: User sets `sLocalSavePath=Saves\...` in `Oblivion.ini` (or has a long Windows profile path / long `.ess` filename in `Saves\`, e.g., a 215-byte filename under `C:\Users\<user>\Documents\My Games\Oblivion\Saves\`, which is legal on NTFS/Windows 10+ LongPaths or via `sLocalSavePath` INI value).
- `T1`: Launch `Oblivion64.exe` and open Load/Save menu (or reach Main Menu).
- `T2`: `BuildSaveGameList:5783` executes `sprintf(sFileNameAndPath, "%s%s%s", BSUtilities::pPersonalPath, sLocalSavePath.uValue.str, data.cFileName)`, writing `>= 260` bytes into `char sFileNameAndPath[260]` -> deterministic stack buffer overflow (`0xC0000409` `/GS` crash).
- `T3` (Alternative standalone console trigger): Run `save <210-char-name>` (`PrepForLoadSave:2535` overflows `sFileAndPath[260]` on `main`, and `BuildSaveGameList:5783` overflows even with PR `#144` if a 210-char `.ess` exists in `Saves\` or `XBoxSaves\`).

### Block 6: Sibling & Ripple-Surface Inventory
- **Horizontal Siblings:** `BSUtilities::pPersonalPath` (`BSShared/BSUtilities.cpp:92`) is copied unchecked into `char[260]` across `TESSaveLoadGame.cpp:2535,2539,2549,4865,5773,5783,7354` and `SaveStats::PrintStats:720-721`. (`Main.cpp` sites are already tracked under `S-52`.)
- **Sink Call-Site Siblings:** `ConvertPCSaveGames` (`7336`) also allocates `char acBuffer[0xAA000]` (~680 KB) directly on the stack (stack-probe risk on small thread stacks, though main thread default stack is 1 MB+).

### Block 7: Best Counter-Arguments & Open Uncertainties for Stage-3 Review
- On Windows without `LongPathsEnabled`, `FindFirstFileA`/`FindNextFileA` only enumerates files whose full ANSI path is `< 260` chars unless `sLocalSavePath` is relative/long or `LongPathsEnabled` is enabled; however, `sLocalSavePath` in `Oblivion.ini` can trivially push `lstrcpyA/lstrcatA` (`szSearchFilename[260]`) past 260 bytes even before `FindFirstFileA` is called! And `ConvertPCSaveGames:7354` concatenates `BSUtilities::pPersonalPath + sLocalSavePath + kFind.cFileName + ".ess"` where `kFind.cFileName` came from the short relative path `"XBoxSaves\\*.*"`, easily exceeding 260 bytes on default Windows without `LongPathsEnabled`!

---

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

## EVIDENCE_PACKET: PKT-au1a1b-08

### Block 1: Header & Deduplication Metadata
- **Packet ID:** `PKT-au1a1b-08`
- **Merged Stage-1 Leads:** `["AU-1A-1b-L08"]`
- **Playbook Rule & Axes:** `PB-012` (`RAW_PTR_LIFETIME`, `SAVELOAD_SYMMETRY`)
- **Primary Location & Symbol:** `src/TESShared/TESSaveLoadGame.cpp:6043-6059` (`TESSaveLoadGame::CreateReference`), `src/TESShared/TESSaveLoadGame.cpp:6600-6615` (`TESSaveLoadGame::SaveInitialData`), `src/TESShared/TESSaveLoadGame.cpp:5880-5893` (`TESSaveLoadGame::UnloadForm`)
- **Impact Class:** `NULL_DEREF_CRASH`
- **`pr_relation`:** `NONE` *(Untouched by PRs `#71`, `#115`, `#144`.)*

### Block 2: Defect Claim & Violated Engine Invariant
Save/load reference creation and serialization must handle all valid projectile subtypes and null parent/persistent cell/worldspace pointers without null dereference. Three sites violate this:
1. **`CreateReference:6043-6059` (guaranteed crash on `MagicSprayProjectile`):** `MagicSystem::ProjectileType` defines `BALL = 0, BOLT = 1, SPRAY = 2, FOG = 3`, and `MagicProjectile::Launch` instantiates `MagicSprayProjectile` for `SPRAY = 2`. `SaveInitialData:6613` serializes `iBoundID = AddNumericIDToArray(GetProjectileType())`, but `CreateReference:6046-6057` handles only `case 0`, `case 1`, and `case 3`, leaving `pNew == nullptr` for `SPRAY = 2` (or any invalid value) and unconditionally executing `pform->SetFormID(aiFormID, true)` (`0xC0000005`).
2. **`SaveInitialData:6604`:** Even though line `6577` explicitly warns when a persistent reference has `!GetParentCell() && !GetExtra()->GetPersistentCell()`, line `6604` unconditionally dereferences `pref->GetExtra()->GetPersistentCell()->GetWorldSpace()->GetFormID()` — faulting if `GetPersistentCell()` is null OR if the persistent cell is an interior (`GetWorldSpace() == nullptr`).
3. **`UnloadForm:5889`:** When `MoveRefToNewSpace` (`TESObjectREFR.cpp:599-600`) calls `UnloadForm(apRef)` with `pParentCell == nullptr` (unloaded exterior target cell for a non-persistent low-process mobile object), `if (pParentCell && pParentCell->GetInterior())` takes the `else` branch and unconditionally calls `pref->GetWorldSpace()->GetFormID()`, faulting on null `GetWorldSpace()`.

### Block 3: Verbatim Primary & Multi-Hop Code Slices

```cpp
// src/TESShared/Magic/MagicSystem.h:236-243 (SPRAY = 2 exists)
    enum ProjectileType
    {
        BALL                  = 0,
        BOLT                  = 1,
        SPRAY                 = 2,
        FOG                   = 3,
        PROJECTILE_TYPE_COUNT = 4,
    };
```

```cpp
// src/Oblivion/Magic/MagicProjectile.cpp:349-369 (MagicProjectile::Launch creates MagicSprayProjectile)
    switch (apAVEffect->GetProjectileType())
    {
    case MagicSystem::BALL:
        pprojectile = new MagicBallProjectile(apCaster, apSpell, apDominantEffect, pavEffect, aOrigin, aRotation,
            apData3D, apLight);
        break;
    case MagicSystem::BOLT:
        pprojectile = new MagicBoltProjectile(apCaster, apSpell, apDominantEffect, pavEffect, aOrigin, aRotation);
        break;
    case MagicSystem::FOG:
        pprojectile = new MagicFogProjectile(apCaster, apSpell, apDominantEffect, pavEffect, aOrigin, aRotation,
            apData3D, apLight);
        break;
    case MagicSystem::SPRAY:
        pprojectile = new MagicSprayProjectile(apCaster, apSpell, apDominantEffect, pavEffect, aOrigin, aRotation);
        break;
    default:
        return;
    }
    if (pprojectile)
        g_processManager.AddReference(pprojectile, PROCESS_TYPE_HIGH, 0, 0, 0);
```

```cpp
// src/TESShared/TESSaveLoadGame.cpp:6043-6060 (CreateReference — missing case 2 & unchecked pform)
    else if (pData->eType == CREATED_REFERENCE_MAGICPROJECTILE)
    {
        TESForm* pNew = 0;
        switch (pData->iBoundID)
        {
        case 0:
            pNew = new MagicBallProjectile();
            break;
        case 3:
            pNew = new MagicFogProjectile();
            break;
        case 1:
            pNew = new MagicBoltProjectile();
            break;
        }
        pform = pNew;
        pform->SetFormID(aiFormID, true);
    }
```

```cpp
// src/TESShared/TESSaveLoadGame.cpp:6573-6616 (SaveInitialData — unchecked GetPersistentCell()->GetWorldSpace() and GetDominantEffect())
    else
    {
        if (!pref->GetRefPersists())
            Warning("Error saving reference %08X: Non-persistent reference has no parent cell", pref->GetFormID());
        if (pref->GetRefPersists() && !pref->GetExtra()->GetPersistentCell())
            Warning("Error saving reference %08X:Persistent reference has no parent cell and no persistent cell extra data", pref->GetFormID());
...
    if (aiFlags & 2)
    {
        CreatedReferenceData createdData;
        if (pref->GetObjectReference())
            createdData.iBoundID = AddNumericIDToArray(pref->GetObjectReference()->GetFormID());
        createdData.RefData = refData;
        ArrowProjectile* parrowProjectile = dynamic_cast<ArrowProjectile*>(pref);
        MagicProjectile* pmagicProjectile = dynamic_cast<MagicProjectile*>(pref);
        if (pref->GetRefPersists())
        {
            createdData.eType = CREATED_REFERENCE_PERSISTENT;
            if (!createdData.RefData.iLocationID)
                createdData.RefData.iLocationID = AddNumericIDToArray(pref->GetExtra()->GetPersistentCell()->GetWorldSpace()->GetFormID());
        }
        else if (parrowProjectile)
        {
            createdData.eType = CREATED_REFERENCE_ARROWPROJECTILE;
        }
        else if (pmagicProjectile)
        {
            createdData.eType = CREATED_REFERENCE_MAGICPROJECTILE;
            createdData.iBoundID = AddNumericIDToArray(pmagicProjectile->GetDominantEffect()->GetEffectSetting()->GetProjectileType());
        }
```

```cpp
// src/TESShared/TESObjectREFR.cpp:594-603 (MoveRefToNewSpace caller passes pParentCell == pnewcell, possibly null)
    if (apRef->IsMobileObject() && !bloaded)
    {
        g_processManager.AddActorToTempChangeList((MobileObject*)apRef);
        if (!apInterior && ((MobileObject*)apRef)->GetDesiredProcessLevel() == PROCESS_TYPE_LOW && !apRef->GetRefPersists())
        {
            apRef->SetParentCell(pnewcell);
            pSaveLoadGame->UnloadForm(apRef);
            apRef->SetParentCell(apInterior);
        }
    }
```

```cpp
// src/TESShared/TESSaveLoadGame.cpp:5880-5893 (UnloadForm — null GetWorldSpace() when pParentCell == nullptr)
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
```

### Block 4: Complete Sink / Caller / Lock Audit Matrix
| Hop Role | Symbol & `file:lines` | Clears / Guards State? | Exact Observation |
|---|---|---|---|
| Producer | `MagicProjectile::Launch` (`MagicProjectile.cpp:362-369`) | `NO` | Creates `MagicSprayProjectile` (`ProjectileType == 2`) for any `SPRAY` effect. |
| Saver | `TESSaveLoadGame::SaveInitialData` (`TESSaveLoadGame.cpp:6604,6613`) | `NO` | Writes `iBoundID = AddNumericIDToArray(2)` for spray; dereferences `GetPersistentCell()->GetWorldSpace()->GetFormID()` unchecked; dereferences `GetDominantEffect()->GetEffectSetting()` unchecked. |
| Loader | `TESSaveLoadGame::CreateReference` (`TESSaveLoadGame.cpp:6043-6059`) | `NO` | Missing `case 2:` and missing `if (pform)` before `pform->SetFormID(aiFormID, true)`. |
| Unload Caller | `TESObjectREFR::MoveRefToNewSpace` (`TESObjectREFR.cpp:599-600`) | `NO` | Sets `pParentCell = pnewcell` (which can be `nullptr` when moving to an unloaded exterior cell) before calling `UnloadForm(apRef)`. |

### Block 5: Step-by-Step Chronological Trigger Witness (`T0..Tk`)
- `T0` (`CreateReference` crash): Cast a spell whose `EffectSetting::GetProjectileType()` is `MagicSystem::SPRAY` (`2`) (via `.esp` or OBSE `SetMagicEffectProjectileType`), creating a live `MagicSprayProjectile` (`MagicProjectile::Launch:363`).
- `T1`: Save the game while the projectile is in flight (`SaveInitialData:6613` writes `eType = CREATED_REFERENCE_MAGICPROJECTILE`, `iBoundID = AddNumericIDToArray(2)`).
- `T2`: Load that save (`LoadGame` -> `CreateReference:6043-6059`).
- `T3`: `switch (pData->iBoundID)` hits no case (`2` omitted), leaving `pform == nullptr`; line `6059` executes `pform->SetFormID(aiFormID, true)` -> immediate `0xC0000005` crash.
- `T4` (`SaveInitialData:6604` crash): A dynamically created persistent reference (`CREATED_REFERENCE_PERSISTENT`, `iflags & 2`) with `pParentCell == nullptr` (e.g., detached during `LoadInitialData:6812` `pref->SetParentCell(0)` on missing cell/plugin, or created in an interior persistent cell) is saved -> `SaveInitialData:6604` dereferences null `GetPersistentCell()` or null `GetWorldSpace()` -> `0xC0000005`.

### Block 6: Sibling & Ripple-Surface Inventory
- **Horizontal Siblings:** `CreateReference` lines `6029-6039` properly guard `pbound` for non-magic references, and `else` at `6061` leaves `pform == 0` safely because `if (pform)` guards line `6066` — only the `CREATED_REFERENCE_MAGICPROJECTILE` branch calls `pform->SetFormID` unconditionally.
- **Sink Call-Site Siblings:** `UnloadForm:5898` also calls `pcell->GetWorldSpace()->GetFormID()` when `iflags & 4` (`CHANGE_CELL_CREATED`), though created cells are exterior.

### Block 7: Best Counter-Arguments & Open Uncertainties for Stage-3 Review
- Vanilla `Oblivion.esm` may not define any `MGEF` using `ProjectileType::SPRAY` (2), though the engine enum, `MagicProjectile::Launch`, and `MagicSprayProjectile` class are fully compiled in `Oblivion64.exe` and mods/OBSE can set projectile type `2` (and a malformed `.ess` with any `iBoundID != 0,1,3` also crashes `CreateReference:6059` immediately).
- In `SaveInitialData:6562`, `ReferenceData refData;` default constructor initializes `iLocationID = 0`; when `pParentCell == nullptr`, `createdData.RefData.iLocationID` is `0`, unconditionally entering line `6604`. Note that `LoadInitialData:6806-6814` explicitly detaches persistent references (`pref->SetParentCell(0)`) when their saved location cannot be resolved (e.g. missing plugin), which directly arms `SaveInitialData:6604` on the very next save!

---

## EVIDENCE_PACKET: PKT-au1a1b-09

### Block 1: Header & Deduplication Metadata
- **Packet ID:** `PKT-au1a1b-09`
- **Merged Stage-1 Leads:** `["AU-1A-1b-L10"]`
- **Playbook Rule & Axes:** `PB-008` (`CONCURRENCY_LOCKFREE`, `RAW_PTR_LIFETIME`, `SAVELOAD_SYMMETRY`)
- **Primary Location & Symbol:** `src/TESShared/TESSaveLoadGame.cpp:8533-8680` (`TESSaveLoadGame::PurgeSavedDataForLocation`), `src/TESShared/TESSaveLoadGame.cpp:4691-4773` (`LoadAttachedAnimations`, `LoadHavokData`), `src/TESShared/TESSaveLoadGame.cpp:8496-8529` (`LoadCharControllers`)
- **Impact Class:** `DATA_RACE_CRASH`
- **`pr_relation`:** `NONE` *(Untouched by PRs `#71`, `#115`, `#144`. Verified multi-thread reachability per `FP-002`: `BackgroundCloneThread` executes `TESObjectREFR::Load3D` -> `ExtraDataList::RestoreSavedAnimationData` which acquires `SaveGameCriticalSection` and mutates `pSaveLoadGame->m_pBuffer`, while `PurgeSavedDataForLocation` via unpaused `TESObjectCELL::ResetCell` and `LoadQueuedData` after `pIOManager->Resume()` mutate `m_pBuffer` on Main Thread WITHOUT `SaveGameCriticalSection`!)*

### Block 2: Defect Claim & Violated Engine Invariant
`TESSaveLoadGame::m_pBuffer` is a single global byte-stream cursor shared between the Main Thread and `BackgroundCloneThread` (which calls `TESObjectREFR::Load3D` -> `ExtraDataList::RestoreSavedAnimationData` -> `LoadAnimationForReference` / `LoadHavokDataForReference`, guarded by `TESSaveLoadGame::SaveGameCriticalSection`). Every Main-Thread access to `m_pBuffer` while `IOManager` / `BackgroundCloneThread` is unpaused MUST hold `SaveGameCriticalSection`. Two unpaused Main-Thread paths violate this:
1. **`TESObjectCELL::ResetCell` -> `PurgeSavedDataForCell` -> `PurgeSavedDataForLocation`:** Called from `Script::CloseCurrentOblivionGate` (`8212`), `Script::CloseOblivionGate` (`8275`), `Script::ForceCloseOblivionGate` (`8336`), and `TESObjectDOOR::GetRandomTeleportDoor` (`1467`) **without calling `pIOManager->Pause()`** (unlike `TESWorldSpace::ResetWorld:2363`) and **without entering `SaveGameCriticalSection`**. Inside `PurgeSavedDataForLocation`, the loop overwrites `m_pBuffer = pchange->GetBuffer()`, reads from `m_pBuffer`, and zeroes `m_pBuffer = 0` on every entry in `m_pChanges` — directly clobbering `m_pBuffer` while `BackgroundCloneThread` is restoring saved animation/havok data on newly-streamed references (right after `pPlayer->ReturnToOblivionEntryPoint()`!).
2. **`LoadQueuedData` (`LoadAttachedAnimations`, `LoadCharControllers`, `LoadHavokData`):** Called at `TESSaveLoadGame.cpp:1847` **after `pIOManager->Resume()` (`1836`)** and from `TESObjectCELL::InitItem` (`1978`), `TES.cpp:3945`, and `PlayerCharacter.cpp:3539` without pausing `IOManager` or acquiring `SaveGameCriticalSection`, overwriting and restoring `m_pBuffer` concurrently with `BackgroundCloneThread`. *(Note: `CleanUpExpiredData` is called after `pIOManager->Pause()` in `SaveGame:923`, so it is NOT unpaused unless hit by `S-41`.)*

### Block 3: Verbatim Primary & Multi-Hop Code Slices

```cpp
// src/TESShared/TESObjectREFR.cpp:3951-3956 (TESObjectREFR::Load3D — runs on BackgroundCloneThread)
                if (IsDead(false) || IsKnockedOut())
                    RestoreRagDollData(0);
            }
            pExtraList->RestoreSavedAnimationData(this);
        }
    }
    return sp3D;
```

```cpp
// src/TESShared/ExtraDataList.cpp:3894-3925 (RestoreSavedAnimationData — acquires SaveGameCriticalSection on BackgroundCloneThread)
void ExtraDataList::RestoreSavedAnimationData(TESObjectREFR* apRef)
{
    ExtraSavedMovementData* pextra = (ExtraSavedMovementData*)GetExtraData(EXTRA_SAVEDMOVEMENTDATA);
    if (pextra)
    {
        if (pextra->pAnimationBuffer)
        {
            TESSaveLoadGame::SaveGameCriticalSection.Enter("ExtraDataList::RestoreSavedAnimationData");
            pSaveLoadGame->SetCurrentVersion(pextra->cVersion);
            pSaveLoadGame->LoadAnimationForReference(apRef, apRef->GetFormID(), pextra->pAnimationBuffer);
            g_formHeap.FreeIfNotNull(pextra->pAnimationBuffer);
            pextra->pAnimationBuffer = 0;
            pSaveLoadGame->m_cCurrentVersion = pSaveLoadGame->m_cMinorVersion;
            TESSaveLoadGame::SaveGameCriticalSection.Leave();
        }
        if (pextra->pAttachedAnimationBuffer)
        {
            TESSaveLoadGame::SaveGameCriticalSection.Enter("ExtraDataList::RestoreSavedAnimationData");
            pSaveLoadGame->SetCurrentVersion(pextra->cVersion);
            pSaveLoadGame->LoadHavokDataForReference(apRef, pextra->pAttachedAnimationBuffer);
            g_formHeap.FreeIfNotNull(pextra->pAttachedAnimationBuffer);
            pextra->pAttachedAnimationBuffer = 0;
            pSaveLoadGame->m_cCurrentVersion = pSaveLoadGame->m_cMinorVersion;
            TESSaveLoadGame::SaveGameCriticalSection.Leave();
        }
```

```cpp
// src/TESShared/TESSaveLoadGame.cpp:4270-4280 (LoadHavokDataForReference — mutates m_pBuffer under lock)
void TESSaveLoadGame::LoadHavokDataForReference(TESObjectREFR* apRef, void* apBuffer)
{
    UInt8* pSaved = (UInt8*)m_pBuffer;
    m_pBuffer = (UInt8*)apBuffer;
    UInt16 usSize;
    pSaveLoadGame->LoadGameData(&usSize, 2);
    apRef->LoadAttachedAnimation(false);
    if ((UInt8*)apBuffer + usSize + 2 != m_pBuffer)
        MessageHandler::pHandler->Assert("LoadAttachedAnimations() call did not properly empty buffer.");
    m_pBuffer = pSaved;
}
```

```cpp
// src/TESShared/TESScriptFunctions.cpp:8196-8215 (CloseCurrentOblivionGate — teleports player, then ResetCell WITHOUT pIOManager->Pause())
            pPlayer->ReturnToOblivionEntryPoint();
            if (!iskipreset)
            {
                UInt8 boldchanges = TLS_BYTE(0x185);
                TLS_BYTE(0x185) = 0;
                if (poblivionworld)
                    poblivionworld->ResetWorld();
                else if (poblivioncell)
                    poblivioncell->ResetCell(&resetcells);
                resetcells.RemoveAll();
                TLS_BYTE(0x185) = boldchanges;
            }
```

```cpp
// src/TESShared/TESObjectCELL.cpp:4382-4389 (ResetCell — calls PurgeSavedDataForCell without Pause or lock)
    if (GetInterior())
    {
        if (tes->IsCellLoaded(this, false))
            tes->RemoveCellFromInteriorBuffer(this);
        if (GetInterior())
            pSaveLoadGame->PurgeSavedDataForCell(this);
    }
```

```cpp
// src/TESShared/TESSaveLoadGame.cpp:8550-8560 & 8677 (PurgeSavedDataForLocation — overwrites & zeroes m_pBuffer unlocked)
    void* it = m_pChanges->GetFirstPos();
    while (it)
    {
        ChangeData* pchange = 0;
        UInt32 iformID = 0;
        m_pChanges->GetNext(it, iformID, pchange);
        UInt32 iflags = pchange->GetFlags();
        m_pBuffer = (UInt8*)pchange->GetBuffer();
        if (!m_pBuffer)
            continue;
        BufferHeader bufferHeader;
        pSaveLoadGame->LoadGameData(&bufferHeader, sizeof(bufferHeader));
...
        m_pBuffer = 0;
    }
```

```cpp
// src/TESShared/TESSaveLoadGame.cpp:4708-4723 (LoadAttachedAnimations — unlocked m_pBuffer; LoadHavokData:4753 and LoadCharControllers:8505 identical)
                else
                {
                    UInt8* pSaved = (UInt8*)m_pBuffer;
                    m_pBuffer = (UInt8*)pbuffer;
                    UInt16 usSize;
                    pSaveLoadGame->LoadGameData(&usSize, 2);
                    pref->LoadAttachedAnimation(false);
                    if ((UInt8*)pbuffer + usSize + 2 != m_pBuffer)
                        MessageHandler::pHandler->Assert("LoadAttachedAnimations() call did not properly empty buffer.");
                    m_pBuffer = pSaved;
                }
```

### Block 4: Complete Sink / Caller / Lock Audit Matrix
| Hop Role | Symbol & `file:lines` | Clears / Guards State? | Exact Observation |
|---|---|---|---|
| Background Thread | `TESObjectREFR::Load3D` -> `ExtraDataList::RestoreSavedAnimationData` (`TESObjectREFR.cpp:3953`, `ExtraDataList.cpp:3894-3925`) | `YES` (`SaveGameCriticalSection`) | Runs on `BackgroundCloneThread`, holds `SaveGameCriticalSection` while reading/writing `pSaveLoadGame->m_pBuffer` and `m_cCurrentVersion`. |
| Main Thread (Safe) | `SaveGame` -> `CleanUpExpiredData` (`TESSaveLoadGame.cpp:923-925`) | `YES` (`pIOManager->Pause()`) | Pauses `IOManager`/`BackgroundCloneThread` before `CleanUpExpiredData`. |
| Main Thread (Safe) | `TESWorldSpace::ResetWorld` -> `PurgeSavedDataForWorld` (`TESWorldSpace.cpp:2363-2367`) | `YES` (`pIOManager->Pause()`) | Pauses `IOManager` before `PurgeSavedDataForWorld`. |
| Main Thread (RACE) | `TESObjectCELL::ResetCell` -> `PurgeSavedDataForCell` -> `PurgeSavedDataForLocation` (`TESScriptFunctions.cpp:8212,8275,8336`, `TESObjectDOOR.cpp:1467`, `TESObjectCELL.cpp:4387`) | `NO` | Neither pauses `IOManager` nor acquires `SaveGameCriticalSection` while overwriting & zeroing `m_pBuffer` in a loop. |
| Main Thread (RACE) | `LoadGame:1836->1847` / `TESObjectCELL::InitItem:1978` -> `LoadQueuedData` -> `LoadAttachedAnimations`/`LoadCharControllers`/`LoadHavokData` | `NO` | Runs **after** `pIOManager->Resume()` (`1836`) without `SaveGameCriticalSection` while `BackgroundCloneThread` clones queued references. |

### Block 5: Step-by-Step Chronological Trigger Witness (`T0..Tk`)
- `T0` (Load race): User loads a save (`LoadGame`) containing references with saved animations/attached animations/havok data. `LoadGame:1836` calls `pIOManager->Resume()`, and `InitForms:1838` queues nearby references to `BackgroundCloneThread`.
- `T1`: `BackgroundCloneThread` executes `TESObjectREFR::Load3D` (`TESObjectREFR.cpp:3953`) -> `RestoreSavedAnimationData` -> enters `SaveGameCriticalSection` -> `LoadHavokDataForReference` sets `pSaveLoadGame->m_pBuffer = pextra->pAttachedAnimationBuffer`.
- `T2`: Concurrently on Main Thread, `LoadGame:1847` -> `LoadQueuedData(1)` -> `LoadAttachedAnimations` / `LoadCharControllers` / `LoadHavokData` overwrites `m_pBuffer = pbuffer` (or restores `pSaved == nullptr`) **without acquiring `SaveGameCriticalSection`**.
- `T3`: `BackgroundCloneThread` executes `LoadGameData` reading from `m_pBuffer == nullptr` (or the Main Thread's buffer, which Main Thread frees via `g_formHeap.FreeIfNotNull(pbuffer)` at `4725`/`4769`/`8523`) -> immediate `0xC0000005` null/UAF crash or corrupt Havok/animation state.
- `T4` (Oblivion gate close race): Closing an interior-cell Oblivion gate (`CloseCurrentOblivionGate:8196,8212`) teleports the player back to Tamriel (`ReturnToOblivionEntryPoint` queues exterior refs onto `BackgroundCloneThread`), then calls `poblivioncell->ResetCell` -> `PurgeSavedDataForLocation` unpaused & unlocked, zeroing `m_pBuffer = 0` on every `m_pChanges` entry while `BackgroundCloneThread` restores saved movement data.

### Block 6: Sibling & Ripple-Surface Inventory
- **Horizontal Siblings:** `LoadForm:838`, `SaveQueuedAttachedAnimation:4325`, `SaveQueuedHavokData:5273`, `UnloadForm:5865`, `RestoreSavedAnimationData:3901,3911`, and `RestoreSavedHavokData:3942` all properly acquire `SaveGameCriticalSection`, proving the intended locking discipline.
- **Sink Call-Site Siblings:** `LoadAnimations()` (`4645-4686`) calls `LoadAnimationForReference` inside `LoadQueuedData` right before `LoadAttachedAnimations()` — also unlocked after `pIOManager->Resume()`.

### Block 7: Best Counter-Arguments & Open Uncertainties for Stage-3 Review
- During `LoadGame:1838`, `InitForms` runs `pIOManager->LoadQueuedPriority(IO_TASK_PRIORITY_VERY_LOW)` synchronously to drain high-priority queued tasks before returning to `1847` (`LoadQueuedData(1)`), which narrows the window on `LoadGame:1847` unless lower-priority / newly-queued tasks (e.g. from `InitForms` second pass or cell attach `TESObjectCELL::InitItem:1978`) remain in `BackgroundCloneThread`.
- Conversely, `TESObjectCELL::ResetCell` -> `PurgeSavedDataForLocation` (`TESScriptFunctions.cpp:8212,8275,8336`) runs right after `ReturnToOblivionEntryPoint()` with `BackgroundCloneThread` wide open and actively loading Tamriel exterior references — zero drain barrier!

---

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

## EVIDENCE_PACKET: PKT-au1a1b-11

### Block 1: Header & Deduplication Metadata
- **Packet ID:** `PKT-au1a1b-11`
- **Merged Stage-1 Leads:** `["AU-1A-1b-L12"]`
- **Playbook Rule & Axes:** `PB-004`, `PB-012` (`BUFFER_ARITHMETIC`, `SAVELOAD_SYMMETRY`, `RAW_PTR_LIFETIME`)
- **Primary Location & Symbol:** `src/TESShared/TESSaveLoadGame.cpp:6861-6873` (`TESSaveLoadGame::SaveHeader`)
- **Impact Class:** `SAVE_CORRUPTION` / `NULL_DEREF_CRASH`
- **`pr_relation`:** `OVERLAPS_OPEN_PR(#71)_STILL_PRESENT` *(PR `#71` edits `SaveHeader`'s signature/version parameter at line `6837` and checks plugin filename `> UINT8_MAX`, and PR `#144` hardens `ReadSaveGameData` to reject non-NUL-terminated header names, but NEITHER PR fixes `SaveHeader`'s `UInt8` length truncation at `6862,6871` or unchecked `pPlayer->GetParentCell()->GetFormEditorID()` at `6868`. Note: Stage-1's second half `CleanupLoadSave:5045` `strlen(acName) - 4` is caller-guarded per `FP-004` because 100% of Windows callers pass a `".ess"`-terminated filename, so it is excluded from this claim.)*

### Block 2: Defect Claim & Violated Engine Invariant
`TESSaveLoadGame::SaveHeader` serializes length-prefixed NUL-terminated player and location strings into the `.ess` header (`UInt8 length`, followed by `length` bytes including trailing `'\0'`). Lines `6862` and `6871` assign `strlen(name) + 1` directly into `UInt8` without clamping to `<= 255`. Any modded/OBSE player or cell/location name of length `>= 255` wraps modulo `256`: at `255` chars, `cLength == 0` (silently dropping the name — which leaves `LoadMenu`/`SaveMenu` `pPlayername` uninitialized stack garbage on `main`); at `256+` chars, `SaveHeader` writes a truncated **non-NUL-terminated** byte prefix, corrupting the `.ess` header (causing `LoadMenu`/`SaveMenu` `sprintf` overread on `main`, and causing PR `#144`'s `!name[length - 1]` check to reject the game's own freshly saved `.ess` as corrupt!). Additionally, line `6868` calls `pPlayer->GetParentCell()->GetFormEditorID()` without null-checking `pPlayer->GetParentCell()` (unlike `GenerateSaveGameFileName:4827` which explicitly checks `if (pPlayer->GetParentCell())`).

### Block 3: Verbatim Primary & Multi-Hop Code Slices

```cpp
// src/TESShared/TESSaveLoadGame.cpp:6861-6873 (SaveHeader — UInt8 wrap + unchecked GetParentCell())
    const char* pPlayerName = pPlayer->GetFullName();
    UInt8 cPlayerNameLength = strlen(pPlayerName) + 1;
    UInt16 ilevel = pPlayer->GetLevel();
    BSStringT<char> mapname;
    pPlayer->GetMapNameForLocation(mapname);
    const char* pLocationName = mapname.m_data;
    if (!pLocationName)
        pLocationName = pPlayer->GetParentCell()->GetFormEditorID();
    UInt8 cLocationNameLength = 0;
    if (pLocationName)
        cLocationNameLength = strlen(pLocationName) + 1;
```

```cpp
// src/TESShared/TESSaveLoadGame.cpp:6938-6947 (SaveHeader — writes wrapped cLength bytes, omitting NUL)
    WriteFile(apFile, &cPlayerNameLength, 1);
    WriteFile(apFile, (void*)pPlayerName, cPlayerNameLength);
#ifdef XENON
    WriteFileEndian(apFile, &ilevel, 2, 2);
#else
    WriteFile(apFile, &ilevel, 2);
#endif
    WriteFile(apFile, &cLocationNameLength, 1);
    if (pLocationName)
        WriteFile(apFile, (void*)pLocationName, cLocationNameLength);
```

```cpp
// src/TESShared/TESSaveLoadGame.cpp:4825-4831 (GenerateSaveGameFileName — properly null-checks GetParentCell() for comparison)
    if (!pCellName)
    {
        if (pPlayer->GetParentCell())
            pCellName = pPlayer->GetParentCell()->GetFormEditorID();
        else
            pCellName = "";
    }
```

```cpp
// src/TESShared/TESSaveLoadGame.cpp:5038-5047 (CleanupLoadSave — excluded per FP-004: all Windows callers end in ".ess")
    const char* pName = apFile->pFileName;
    const char* pSep;
    while (pSep = strstr(pName, "\\"))
        pName = pSep + 1;
    strcpy(acName, pName);
    acName[strlen(acName) - 4] = 0;
    this->m_pMostRecentSaveGame = (char*)g_formHeap.AllocateMemory(strlen(acName) + 1, 1);
    strcpy(this->m_pMostRecentSaveGame, acName);
```

### Block 4: Complete Sink / Caller / Lock Audit Matrix
| Hop Role | Symbol & `file:lines` | Clears / Guards State? | Exact Observation |
|---|---|---|---|
| Caller | `TESSaveLoadGame::SaveGame` (`TESSaveLoadGame.cpp:933`) | `NO` | Invokes `SaveHeader` before `SaveGlobalData:7235` (which checks `!pworld && !pcell`). |
| Reader (`main`) | `TESSaveLoadGame::ReadSaveGameData` (`TESSaveLoadGame.cpp:6123-6146`) | `NO` | Reads `cPlayerNameLength` / `cLocationNameLength` raw bytes without NUL-termination; if `cPlayerNameLength == 0`, leaves `apPlayerName` uninitialized. |
| Reader (PR `#144`) | `TESSaveLoadGame::ReadSaveGameData` (`pr_diff_AU-1A-1.txt:1630-1633`) | `REJECTS` | `readName` checks `!name[length - 1]`, rejecting any `.ess` written by `SaveHeader` when `strlen >= 256` as corrupt! |
| Excluded (`FP-004`) | `TESSaveLoadGame::CleanupLoadSave` (`TESSaveLoadGame.cpp:5044-5045`) | `CALLER-GUARDED` | Every Windows caller (`SaveGame:1114`, `LoadGame:1387`) passes a `BSFile` from `PrepForLoadSave` or `BuildSaveGameList`, all guaranteed to end in `".ess"` (`strlen >= 4`). |

### Block 5: Step-by-Step Chronological Trigger Witness (`T0..Tk`)
- `T0`: A mod `.esp` defines a cell `FULL` name of `256` characters (or OBSE script runs `player.SetName <256-char string>` — `BSStringT<char>` supports up to 65,535 bytes).
- `T1`: Player executes `save test` -> `SaveGame` -> `SaveHeader:6862` (or `6871`).
- `T2`: `UInt8 cLength = 256 + 1` wraps modulo 256 to `1`; `SaveHeader:6939` writes `[0x01, name[0]]` — a 1-byte **non-NUL-terminated** string!
- `T3`: Open Load Menu (or run `load test`): on `origin/main`, `ReadSaveGameData:6125` copies 1 byte without NUL into uninitialized stack `char pPlayername[0x12C]`, causing `LoadMenu.cpp:145` `sprintf(TempString, ...)` to read/copy up to 300+ bytes of uninitialized stack memory and overflow `TempString[0x12C]`. On PR `#144`, `ReadSaveGameData` rejects the freshly created `.ess` as corrupt!

### Block 6: Sibling & Ripple-Surface Inventory
- **Horizontal Siblings:** `SavePluginList:4108` had the analogous `UInt8 ilength = strlen(pfileName)` truncation (addressed by PR `#71`), while `SaveHeader:6862,6871` remains unfixed.
- **Sink Call-Site Siblings:** `GenerateSaveGameFileName:4827` null-checks `pPlayer->GetParentCell()`, whereas `SaveHeader:6868` omits the check.

### Block 7: Best Counter-Arguments & Open Uncertainties for Stage-3 Review
- Vanilla character creation caps player names shorter than 255 chars and vanilla cell `FULL` names are `< 64` chars, so hitting `strlen >= 255` requires a modded `.esp` cell name or OBSE `SetName`/`SetCellFullName` (consistent with `PB-004`/`MOD_LIMITS` & `PB-011` OBSE runtime).
- `pPlayer->GetParentCell() == nullptr` during `SaveGame` is rare (normally only possible if console `save` is invoked while the player is detached from a parent cell before `SaveGlobalData:7235` would report `Error`).
- `CleanupLoadSave:5045` was rigorously checked and excluded (`FP-004` caller-enforced `.ess` suffix on Windows x64).