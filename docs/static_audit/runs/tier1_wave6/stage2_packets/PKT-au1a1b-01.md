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
