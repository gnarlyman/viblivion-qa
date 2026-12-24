## EVIDENCE_PACKET: PKT-w81c5pl-05

### Block 1: Header & Deduplication Metadata
- **Packet ID:** `PKT-w81c5pl-05`
- **Merged Stage-1 Leads:** `["w8_1c5_pl-L10"]`
- **Playbook Rule & Axes:** `PB-004` (`BUFFER_ARITHMETIC`, `SAVELOAD_SYMMETRY`, `MOD_LIMITS`)
- **Primary Location & Symbol:** `src/Oblivion/AI/ProcessLists.cpp:1254-1268, 1632-1654, 2485-2517` (`ProcessLists::GetSaveSize`, `ProcessLists::SaveGame`, `ProcessLists::SaveTempEffectsList`)
- **Impact Class:** `HEAP_STACK_OVERFLOW` *(and `SAVE_CORRUPTION`)*
- **`pr_relation`:** `NONE` *(Companion to `S-1`/`S-85`/`S-110`/`S-138` on `ProcessLists`; not touched by PR `#115` or `fork#16`.)*

### Block 2: Defect Claim & Violated Engine Invariant
Save-size calculators must never wrap modulo 65,536 when sizing `TESSaveLoadGame::CreateBuffer(isize)`, and serialized list counts must match the number of records actually written. `ProcessLists::GetSaveSize()` accumulates and returns `UInt16` across all 6 global crime lists (`>= 43` bytes/crime); once total crime payload exceeds `65,535` bytes (~1,524 crimes), `SAVE_GLOBAL_SECTION` (`TESSaveLoadGame.cpp:7267`) allocates an undersized buffer and `ProcessLists::SaveGame()` overflows the heap slab by ~64 KB. Independently, `ProcessLists::GetTempEffectsListSaveSize()` returns `UInt32` and `SaveFinalData` allocates a `UInt32` buffer, yet `SaveTempEffectsList()` writes a `UInt16` count (`*pcount = (UInt16)icount`), wrapping at 65,536 effects and truncating/corrupting `.ess` temp-effect reload (likewise `SaveGame()`'s `UInt16 icount` per crime list).

### Block 3: Verbatim Primary & Multi-Hop Code Slices

```cpp
// src/Oblivion/AI/ProcessLists.cpp:1254-1268
UInt16 ProcessLists::GetSaveSize()
{
    UInt16 isize = 4;
    for (UInt32 i = 0; i < 6; i++)
    {
        isize += 2;
        for (BSSimpleList<Crime*>* plist = GlobalCrimeListArray[i]; plist; plist = plist->m_pkNext)
        {
            if (plist->IsEmpty())
                break;
            isize += plist->m_item->GetSaveSize();
        }
    }
    return isize;
}
```

```cpp
// src/Oblivion/AI/ProcessLists.cpp:1632-1654
void ProcessLists::SaveGame()
{
    pSaveLoadGame->SaveGameData(&fSystemTimeClock, 4);
    BSSimpleList<Crime*>** ppList = GlobalCrimeListArray;
    for (SInt32 i = 6; i != 0; i--)
    {
        UInt16 icount = 0;
        UInt16* pcount = (UInt16*)pSaveLoadGame->GetBufferPointer();
        pSaveLoadGame->SaveGameData(&icount, 2);
        for (BSSimpleList<Crime*>* plist = *ppList; plist; plist = plist->m_pkNext)
        {
            if (plist->IsEmpty())
                break;
            (plist->m_item)->SaveGame();
            icount++;
        }
        ppList++;
#ifdef XENON  // saves are little-endian
        *pcount = SwapSaveUInt16((UInt16)icount);
#else
        *pcount = (UInt16)icount;
#endif
    }
}
```

```cpp
// src/TESShared/TESSaveLoadGame.cpp:7201-7214 & 7267
#define SAVE_GLOBAL_SECTION(apFile, GetSize, Save, acName) \
    { \
        isize = GetSize; \
        WRITE_SECTION_SIZE(apFile, &isize); \
        if (isize) \
        { \
            if (m_pSaveLoadStats) \
                m_pSaveLoadStats->AddExtraStat(isize, acName); \
            UInt8* pSection = (UInt8*)CreateBuffer(isize); \
            Save; \
            SaveBuffer(apFile, pSection, isize); \
            DestroyBuffer(pSection); \
        } \
    }

// TESSaveLoadGame.cpp:7267
    SAVE_GLOBAL_SECTION(apFile, g_processManager.GetSaveSize(), g_processManager.SaveGame(), "Process Lists Class")
```

```cpp
// src/Oblivion/AI/ProcessLists.cpp:2460-2517 & src/TESShared/TESSaveLoadGame.cpp:5106-5126
UInt32 ProcessLists::GetTempEffectsListSaveSize()
{
    UInt32 isize = 2;
    for (BSSimpleList<NiPointer<BSTempEffect> >* plist = &GlobalTempEffectList; plist; plist = plist->m_pkNext)
    {
        if (plist->IsEmpty())
            break;
        BSTempEffect* pEffect = plist->GetItem();
        if (pEffect->CheckShouldSave())
            isize += pEffect->GetSaveSize() + 1;
    }
    for (BSSimpleList<NiPointer<BSTempEffect> >* plist = &MagicEffectList; plist; plist = plist->m_pkNext)
    {
        if (plist->IsEmpty())
            break;
        BSTempEffect* pEffect = plist->GetItem();
        if (pEffect->CheckShouldSave())
            isize += pEffect->GetSaveSize() + 1;
    }
    return isize;
}

void ProcessLists::SaveTempEffectsList()
{
    UInt16 icount = 0;
    UInt16* pcount = (UInt16*)pSaveLoadGame->GetBufferPointer();
    pSaveLoadGame->SaveGameData(&icount, 2);
    for (BSSimpleList<NiPointer<BSTempEffect> >* plist = &GlobalTempEffectList; plist && !plist->IsEmpty(); plist = plist->m_pkNext)
    {
        BSTempEffect* pEffect = plist->GetItem();
        if (pEffect->CheckShouldSave())
        {
            UInt8 ctempEffectType = pEffect->GetType();
            pSaveLoadGame->SaveGameData(&ctempEffectType, 1);
            pEffect->SaveGame();
            icount++;
        }
    }
    for (BSSimpleList<NiPointer<BSTempEffect> >* plist = &MagicEffectList; plist && !plist->IsEmpty(); plist = plist->m_pkNext)
    {
        BSTempEffect* pEffect = plist->GetItem();
        if (pEffect->CheckShouldSave())
        {
            UInt8 ctempEffectType = pEffect->GetType();
            pSaveLoadGame->SaveGameData(&ctempEffectType, 1);
            pEffect->SaveGame();
            icount++;
        }
    }
#ifdef XENON  // saves are little-endian
    *pcount = SwapSaveUInt16((UInt16)icount);
#else
    *pcount = (UInt16)icount;
#endif
}

// TESSaveLoadGame.cpp:5106-5126
void TESSaveLoadGame::SaveFinalData(BSFile* apFile)
{
    UInt32 isize = g_processManager.GetTempEffectsListSaveSize();
    WriteFile(apFile, &isize, 4);
    if (!isize)
        return;
    ...
    m_pBuffer = (UInt8*)g_formHeap.AllocateMemory(isize, 1);
    ...
    UInt8* ptempBuffer = (UInt8*)m_pBuffer;
    g_processManager.SaveTempEffectsList();
    if (ptempBuffer + isize != m_pBuffer)
        MessageHandler::pHandler->Assert("SaveTempEffectsList() call did not properly fill buffer.  See Warnings.txt for more info.");
    WriteFile(apFile, ptempBuffer, isize);
```

### Block 4: Complete Sink / Caller / Lock Audit Matrix
| Hop Role | Symbol & `file:lines` | Clears / Guards State? | Exact Observation |
|---|---|---|---|
| Size Calc | `ProcessLists::GetSaveSize` (`ProcessLists.cpp:1254-1268`) | `NO` | Accumulates `Crime::GetSaveSize()` (`>= 43` B each) into `UInt16 isize`, wrapping at 65,536 bytes. |
| Allocator / Overflow | `SAVE_GLOBAL_SECTION` (`TESSaveLoadGame.cpp:7201-7214, 7267`) | `NO` | Allocates `CreateBuffer(isize)` with wrapped `UInt16`, then calls `g_processManager.SaveGame()` which writes full `> 65,535` bytes past slab end (`0xC0000005` write AV under `--guard-heap 1`). |
| Count Trunc | `ProcessLists::SaveTempEffectsList` (`ProcessLists.cpp:2487-2515`) | `NO` | Allocates full `UInt32` buffer (`SaveFinalData:5118`), writes all effects, but truncates header `*pcount` to `UInt16`. |
| Revert Check | `TESSaveLoadGame::LoadGlobalData` (`TESSaveLoadGame.cpp:7602-7604`) | `YES` | Calls `g_processManager.Revert()` and `RevertTempEffects()` prior to `LoadGame()` (no `PB-003` double-list on load). |

### Block 5: Step-by-Step Chronological Trigger Witness (`T0..Tk`)
- **T0:** Over a long playthrough or scripted crime loop (e.g., stealing/trespassing/assaulting `~1,525` times without clearing bounty), `GlobalCrimeListArray[0..5]` accumulates `> 1,524` `Crime*` records (`16 + 1,525 * 43 = 65,591` bytes, or fewer with multiple witnesses at `+4 B` each).
- **T1:** Player runs `save`. `TESSaveLoadGame::SaveGlobalData` (`TESSaveLoadGame.cpp:7267`) calls `g_processManager.GetSaveSize()`.
- **T2:** `UInt16 isize` wraps from `65,591` to **`55` bytes** (`0x0037`).
- **T3:** `SAVE_GLOBAL_SECTION` writes `55` as the section length and calls `CreateBuffer(55)`.
- **T4:** `g_processManager.SaveGame()` writes `65,591` bytes into the `55`-byte `FormHeap` buffer -> immediate `0xC0000005` heap buffer overflow write AV under `--guard-heap 1` (and silently corrupts `.ess` global framing if `isize` wraps to `0`, skipping `SaveGame()` completely and writing a zero-length section).

### Block 6: Sibling & Ripple-Surface Inventory
- **Horizontal Siblings:** Identical `UInt16 GetSaveSize()` wrap pattern in `ExtraDataList` (`S-1`), `InventoryChanges` (`S-85`), `TES` (`S-110`), `PlayerCharacter` (`S-138`), and `TESSaveLoadGame::SaveGlobals` (`S-65`). Note `AlarmPackage::GetSaveSize` (`AlarmPackage.cpp:520-529`) also accumulates into `UInt16`.
- **Sink Call-Site Siblings:** `SAVE_GLOBAL_SECTION` (`TESSaveLoadGame.cpp:7201`) uses `UInt16 isize` for all 8 global sections (TES, ProcessLists, SpectatorEvents, Sky, QuickKeys, HUDReticle, Interface, Regions).

### Block 7: Best Counter-Arguments & Open Uncertainties for Stage-3 Review
- Reaching `65,536` savable temp effects for `SaveTempEffectsList` requires massive effect accumulation (less practical than the crime list wrap), whereas reaching `65,536` bytes in `ProcessLists::GetSaveSize()` requires only `~1,524` crimes (or `~500` crimes with ~20 witnesses each, easily triggered in a city brawl or scripted loop).
- Note that `.ess` binary format uses a 2-byte section size for global sections (`WRITE_SECTION_SIZE`), so fixing `ProcessLists::GetSaveSize` must clamp/fail-safe without corrupting Retail `.ess` compatibility or overflowing the heap slab.

---
