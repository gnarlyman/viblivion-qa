### Part 1: Disposition Summary Fence

```json
{
  "cluster_id": "AU-1B-3",
  "killed_leads": [
    {
      "lead_id": "AU-1B-3-L05",
      "status": "KILLED_STAGE2",
      "reason": "FP_MATCH",
      "fp_filter_id": "FP-004",
      "dormant_shunt": true,
      "kill_proof": "src/TESShared/TESObjectREFR.cpp:505-557 (upstream #127 already merged: uses m_Extra.GetPersistentCell()->GetWorldSpace() to remove before AddPersistentRef), src/TESShared/ExtraDataList.cpp:4577-4598 (removes from prior GetPersistentCell() before AddReference), src/TESShared/TESDataHandler.cpp:1408-1416 (gated by isNew), and AddReferenceSimple has only one caller (src/Oblivion/AI/MiddleHighProcess.cpp:1379) on a newly created arrow's non-persistent parent cell. CellRefObjectThreadLock is only acquired on the main thread (src/TESShared/TESObjectCELL.cpp); BackgroundCloneThread/RenderThread light-list race is already tracked as S-53."
    },
    {
      "lead_id": "AU-1B-3-L06",
      "status": "KILLED_STAGE2",
      "reason": "FP_MATCH",
      "fp_filter_id": "FP-004",
      "dormant_shunt": true,
      "kill_proof": "src/Oblivion/Misc/Main.cpp:7014 unconditionally allocates pAudioManager = new AudioManager(hWnd) in Main::Main (even when bSoundEnabled=0), and Main.cpp:5334-5335 / 6153 only calls FreeAudioManager() AFTER delete tes completes (when all cells are already detached/destroyed). Furthermore, ObjectThreadLock::LockEnter (src/TESShared/ObjectThreadLock.cpp:125-130) is recursive on the owning thread and all CellRefLockEnter callers live exclusively on the Main Thread in TESObjectCELL.cpp."
    },
    {
      "lead_id": "AU-1B-3-L09",
      "status": "KILLED_STAGE2",
      "reason": "GUARD_PROVEN",
      "fp_filter_id": "FP-CANDIDATE: Loop re-checks predicate unconditionally cleared by callee before continue",
      "dormant_shunt": false,
      "kill_proof": "src/TESShared/TESObjectREFR.cpp:2312-2318 (GetOblivionEntryGate returns pextra ? pextra->pOblivionEntryGate : 0) guarantees that when TESObjectCELL.cpp:4461 enters ReturnToOblivionEntryPoint(), the only early return (TESObjectREFR.cpp:773-774) cannot trigger; line 808 unconditionally calls m_Extra.SetOblivionEntry(this, 0) -> RemoveExtra(EXTRA_OBLIVIONENTRY) (ExtraDataList.cpp:3606), so the next iteration always sees GetOblivionEntryGate() == 0 and advances."
    },
    {
      "lead_id": "AU-1B-3-L10",
      "status": "KILLED_STAGE2",
      "reason": "GUARD_PROVEN",
      "fp_filter_id": "FP-CANDIDATE: Main-thread ResetCell snapshot invokes in-place form resetters that do not delete sibling refs",
      "dormant_shunt": false,
      "kill_proof": "TESObjectCELL::ResetCell callers (TESObjectDOOR.cpp:1467, TESScriptFunctions.cpp:8212/8275/8336, TESWorldSpace.cpp:2376/2384/2388) are strictly Main Thread. TESSaveLoadGame::ResetObject (TESSaveLoadGame.cpp:628-700) reloads the single form in place via ConstructObject without deleting sibling refs; TESObjectDOOR::BreakTeleportLink (TESObjectDOOR.cpp:1292-1305) only removes EXTRA_TELEPORT and AStarWorld door entry; AddReference (5127) and AddReferenceSimple (4822) guarantee GetObjectReference() != nullptr."
    },
    {
      "lead_id": "AU-1B-3-L11",
      "status": "KILLED_STAGE2",
      "reason": "GUARD_PROVEN",
      "fp_filter_id": "FP-CANDIDATE: Custom aligned operator new matches ourMemalignFree layout byte-for-byte",
      "dormant_shunt": false,
      "kill_proof": "src/TESShared/Havok/DecalCaster.h:25-39 defines DecalCaster::operator new using g_formHeap.AllocateMemory(uiSize + 0x10, 1) with 1-byte pad at pRaw[-1], identical to ourMemalign/ourMemalignFree (src/SDK/BSMemory/MemoryHeap.h:306-322). Both AddDecal (which lazily recreates pDecalCaster at TESObjectCELL.cpp:5490-5491) and ~TESObjectCELL run strictly on the Main Thread with no cell deletion inside AddDecal."
    },
    {
      "lead_id": "AU-1B-3-L12",
      "status": "KILLED_STAGE2",
      "reason": "FP_MATCH",
      "fp_filter_id": "FP-002",
      "dormant_shunt": false,
      "kill_proof": "All 3 non-recursive callers of TESObjectCELL::EnumReferencesCloseToPointFromInterior (HighProcess::CallforHelp at HighProcess.cpp:3934, FleePackage::FindGuardFriend at FleePackage.cpp:183 via TESDataHandler.cpp:3281, and LowProcess at LowProcess.cpp:2315 via TESDataHandler.cpp:3281) run strictly on the Main Thread AI update loop, ruling out multi-threaded races and AB-BA lock inversion; none of the 3 callbacks mutates listReferences."
    },
    {
      "lead_id": "AU-1B-3-L13",
      "status": "KILLED_STAGE2",
      "reason": "FP_MATCH",
      "fp_filter_id": "FP-004",
      "dormant_shunt": true,
      "kill_proof": "src/Oblivion/Misc/Main.cpp:4225-4233 creates Main::spWeatherRoot immediately after Main::spSkyRoot and Main.cpp:4511-4512 clears it immediately after Main::spSkyRoot = 0 at shutdown, so pSkyRoot != 0 implies pWater != 0 throughout gameplay (real copy-paste typo if (pSkyRoot) at TESObjectCELL.cpp:5965, dormant). At line 5900, TESObjectCELL::GetLand() (TESObjectCELL.cpp:2518-2528) lazily creates pCellLand for every non-interior non-0x400 cell, and all callers pass exterior grid cells."
    },
    {
      "lead_id": "AU-1B-3-L14",
      "status": "KILLED_STAGE2",
      "reason": "FP_MATCH",
      "fp_filter_id": "FP-004",
      "dormant_shunt": true,
      "kill_proof": "Every caller of GetInteriorLocalMapTexture (MapMenu.cpp:1542, TESScriptFunctions.cpp:10226) passes pPlayer->GetParentCell() while pPlayer->GetInterior() is true (the loaded active interior cell with non-null spCell3D), and GetExteriorLocalMapTexture (MapMenu.cpp:1561, TESScriptFunctions.cpp:10239) passes non-interior grid cells; TakeLocalMapPicture (TESObjectCELL.cpp:5788-5889) only returns null if BSTextureManager::CreateRenderedTexture/BorrowRenderedTexture fails under OOM/device loss."
    },
    {
      "lead_id": "AU-1B-3-L15",
      "status": "KILLED_STAGE2",
      "reason": "GUARD_PROVEN",
      "fp_filter_id": "FP-010",
      "dormant_shunt": false,
      "kill_proof": "Actor::Resurrect(true, false, false) (src/Oblivion/AI/Actor.cpp:10526-10593) and TESObjectREFR::ResetInventory(false) (TESObjectREFR.cpp:4736-4760) never remove/delete this from listReferences or run scripts. TESObjectREFR::~TESObjectREFR() (TESObjectREFR.cpp:3225-3235) unconditionally calls pdropper->m_Extra.RemoveDroppedItem(this) for all non-FORM_Temporary refs (including 0xFFxxxxxx dropped items purged by pcb/UnLoadAllTempData). In RunAnimations (TESObjectCELL.cpp:524-565), VIBLIVION_PREFETCH is _mm_prefetch (Types.h:18), a non-faulting x86-64 hint."
    }
  ],
  "survived_packets": [
    "PKT-au1b3-01",
    "PKT-au1b3-02",
    "PKT-au1b3-03",
    "PKT-au1b3-04",
    "PKT-au1b3-05",
    "PKT-au1b3-06"
  ]
}
```

---

### Part 2: Self-Contained 7-Block Evidence Packets

---

## EVIDENCE_PACKET: PKT-au1b3-01

### Block 1: Header & Deduplication Metadata
- **Packet ID:** `PKT-au1b3-01`
- **Merged Stage-1 Leads:** `["AU-1B-3-L01"]`
- **Playbook Rule & Axes:** `PB-002` (`TEARDOWN_ORDER`, `RAW_PTR_LIFETIME`)
- **Primary Location & Symbol:** `src/TESShared/TESObjectCELL.cpp:4848-4886` (`TESObjectCELL::ClearRefList`)
- **Impact Class:** `UAF_CRASH`
- **`pr_relation`:** `COVERED_BY_OPEN_PR(gnarlyman/viblivion#15)` *(fork `#15` moves `plist->RemoveHead()` before `delete pref`, adds `UnlinkReference`, and clears `pPlayer->GetExtra()->SetPersistentCell(0)` on `0x400` persistent cells; related to `G-125` macOS quit-teardown crash; passed forward per Stage-2 rule never to kill `COVERED_BY_OPEN_PR`)*

### Block 2: Defect Claim & Violated Engine Invariant
A container teardown loop must unlink the head node from `listReferences` **before** invoking `delete pref` (whose destructor can re-enter `RemoveReference` on the same list), and must clear every back-pointer (`ExtraPersistentCell`) pointing to the dying cell for references that outlive it (such as `pPlayer`). In `TESObjectCELL::ClearRefList()`, `delete pref` runs at lines 4867 and 4875 while `pref` is still at the head of `listReferences`, and `plist->RemoveHead()` runs only afterward at line 4877; when `this` is a persistent cell (`0x400`) torn down with `!pDataHandler->GetClearingData()`, `~TESObjectREFR()` removes `pref` from `this->listReferences` first, so line 4877 pops the **next** reference (`pref2`) without deleting it, leaving `pref2` leaked with a dangling `ExtraPersistentCell` pointing to the freed `TESObjectCELL`. Additionally, when `pref == pPlayer` on a `0x400` persistent cell (lines 4879-4883), `ClearRefList()` clears `SetParentCell(0)` but fails to clear `pPlayer->GetExtra()->SetPersistentCell(0)`, leaving a dangling `TESObjectCELL*` on `pPlayer` until `delete pPlayer`.

### Block 3: Verbatim Primary & Multi-Hop Code Slices

1. `src/TESShared/TESObjectCELL.h:927-935` (field declaration):
```cpp
    TESObjectLAND* pCellLand;       // 40. Name src: OR PDB
    TESPathGrid* pCellGrid;         // 44. Name src: OR PDB
    BSSimpleList<TESObjectREFR*> listReferences; // 48. Name src: OR PDB
    union                           // 50: same slot in Get/SetWorldSpace and SetTempDataOffset (interior flag picks)
    {
        TESWorldSpace* pWorldSpace;  // exterior. Name src: OR PDB
        UInt32 iTempDataOffset;      // interior. Name src: OR PDB
    };
    NiPointer<NiNode> spCell3D;               // 54. Name src: OR PDB
```

2. `src/TESShared/TESObjectCELL.cpp:4848-4886` (`TESObjectCELL::ClearRefList` — delete-before-unlink & missing `SetPersistentCell(0)` on `pPlayer`):
```cpp
void TESObjectCELL::ClearRefList()
{
    CellRefLockEnter();
    BSSimpleList<TESObjectREFR*>* plist = &listReferences;
    for (BSSimpleList<TESObjectREFR*>* node = &this->listReferences; node; node = &this->listReferences)
    {
        if (node->IsEmpty())
            break;
        TESObjectREFR* pref = node->m_item;
        if (pref != pPlayer)
        {
            bool bpersistentremoved = false;
            if ((GetFormFlags() & 0x400) && pDataHandler && !pDataHandler->GetClearingData())
                bpersistentremoved = true;
            if (pref->GetRefPersists() && !GetInterior() && !bpersistentremoved)
            {
                if (this->GetFormFlags() & 0x400)
                {
                    if (pref)
                        delete pref;
                }
                else
                    pref->SetParentCell(0);
            }
            else
            {
                pref->SetParentCell(0);
                delete pref;
            }
            plist->RemoveHead();
        }
        else
        {
            plist->RemoveHead();
            pref->SetParentCell(0);
        }
    }
    CellRefLockLeave();
}
```

3. `src/TESShared/TESObjectREFR.cpp:3250-3265` (`~TESObjectREFR` re-entrant `RemoveReference` on `pParentCell` and persistent `pSaveCell`):
```cpp
    SetDelete(true);
    ClearData();
    if (pParentCell)
        this->pParentCell->RemoveReference(this);
    if (GetRefPersists() && pDataHandler && !pDataHandler->GetClearingData())
    {
        TESObjectCELL* pSaveCell = GetSaveParentCell();
        if (pSaveCell)
            pSaveCell->RemoveReference(this);
    }
```

4. `src/TESShared/TESObjectCELL.cpp:2877-2898` (`TESObjectCELL::RemoveReference`) & `src/Oblivion/AI/ModifierList.cpp:854-877` (`BSSimpleList::Remove`):
```cpp
void TESObjectCELL::RemoveReference(TESObjectREFR* apRef)
{
    if (!apRef)
        return;
    CellRefLockEnter();
    listReferences.Remove(apRef);
    CellRefLockLeave();
    if (GetFormFlags() & 0x400)
    {
        apRef->GetExtra()->SetPersistentCell(0);
        TESWorldSpace* pworld = GetWorldSpace();
        if (pworld)
            pworld->RemoveFromPersistentRefData(apRef);
    }
    else
    {
        apRef->SetParentCell(0);
        if (!apRef->GetTemporary() && !apRef->GetRefPersists() && !pDataHandler->GetClearingData())
            SetAltered(true);
    }
}
```
```cpp
template <class T>
void BSSimpleList<T>::Remove(T item)
{
    if (!item)
        return;
    if (!m_pkNext && !m_item)
        return;
    BSSimpleList<T>* node = this;
    BSSimpleList<T>* prev = this;
    for (; node; node = node->m_pkNext)
    {
        if (node->m_item == item)
        {
            if (node == this)
                RemoveHead();
            else
            {
                prev->m_pkNext = node->m_pkNext;
                delete node;
            }
            return;
        }
        prev = node;
    }
}
```

5. `src/TESShared/TESWorldSpace.cpp:552-579` & `src/TESShared/TESDataHandler.cpp:1903-1928` (teardown order: exterior cells -> `pPersistentCell` -> `pPlayer`):
```cpp
TESWorldSpace::~TESWorldSpace()
{
    if (pLastFoundWorld == this)
        pLastFoundWorld = 0;
    ClearPersistentRefData();
    TESForm::ClearData();
    FreeSubSpaceList();
    ClearCellMap();
#ifdef VIBLIVION
    {
        ScopedCellMapLock kCellMapLock;
        if (pCellMap)
            delete this->pCellMap;
        pCellMap = 0;
    }
#else
    if (pCellMap)
        delete this->pCellMap;
    pCellMap = 0;
#endif
    if (pPersistentCell)
        delete this->pPersistentCell;
    pPersistentCell = 0;
```
```cpp
    while (item = (TESForm*)listWorldSpaces.m_item)
    {
        listWorldSpaces.RemoveHead();
        if (item)
            delete item;
    }
    ...
    if (pPlayer)
```

### Block 4: Complete Sink / Caller / Lock Audit Matrix
| Hop Role | Symbol & `file:lines` | Clears / Guards State? | Exact Observation |
|---|---|---|---|
| Caller (dtor) | `TESObjectCELL::~TESObjectCELL` (`TESObjectCELL.cpp:2959`) | `NO` | Sole caller of `ClearRefList()`. |
| Teardown Sink 1 | `TESObjectCELL::ClearRefList` (`TESObjectCELL.cpp:4862-4877`) | `NO` | Calls `delete pref` BEFORE `plist->RemoveHead()`; on `0x400` with `GetClearingData()` omits `SetParentCell(0)`. |
| Teardown Sink 2 | `TESObjectCELL::ClearRefList` (`TESObjectCELL.cpp:4879-4883`) | `NO` | On `pref == pPlayer`, calls `pref->SetParentCell(0)` but never clears `ExtraPersistentCell` when `GetFormFlags() & 0x400`. |
| Re-entrant dtor | `TESObjectREFR::~TESObjectREFR` (`TESObjectREFR.cpp:3253-3260`) | `NO` | Removes `this` from `pParentCell`, and when `!GetClearingData()` removes `this` from `GetSaveParentCell()` (the same `0x400` cell!), causing double `RemoveHead()`. |
| Lock | `TESObjectCELL::CellRefObjectThreadLock` (`ObjectThreadLock.cpp:125-130`) | `RE-ENTRANT` | Same-thread recursive lock allows `~TESObjectREFR` -> `RemoveReference` to mutate `listReferences` mid-loop. |
| World Teardown | `TESWorldSpace::~TESWorldSpace` (`TESWorldSpace.cpp:560-575`) | `PARTIAL` | Deletes exterior cells (`ClearCellMap`, which zeroes `pParentCell`) before `delete pPersistentCell`; `pPlayer` is deleted later in `TESDataHandler::ClearData` (`TESDataHandler.cpp:1927`). |

### Block 5: Step-by-Step Chronological Trigger Witness (`T0..Tk`)
- **T0 (Quit teardown with `pPlayer` in `pPersistentCell`):** During gameplay in Tamriel, `pPlayer` is present in `pPersistentCell->listReferences` (with `ExtraPersistentCell == pPersistentCell`).
- **T1:** User exits (`qqq`). `TES::~TES()` (`TES.cpp:4934`) sets `SetClearingData(true)` and calls `pDataHandler->ClearData()` (`TES.cpp:4984`).
- **T2:** `TESDataHandler::ClearData` (`TESDataHandler.cpp:1912-1916`) deletes `TESWorldSpace` -> `TESWorldSpace::~TESWorldSpace()` deletes `pPersistentCell` -> `TESObjectCELL::ClearRefList()` (`TESObjectCELL.cpp:4879-4883`).
- **T3:** For `pref == pPlayer`, `ClearRefList()` pops `pPlayer` and calls `pPlayer->SetParentCell(0)` but leaves `pPlayer->GetExtra()->GetPersistentCell()` pointing to the freed `pPersistentCell`. `pPersistentCell` is freed.
- **T4 (Non-clearing persistent-cell delete, or `fork#15` unlinking during clearing):** If `ClearRefList()` runs on a `0x400` persistent cell when `!GetClearingData()` (e.g., `ClearData` with flag reset or cell deletion outside `~TES`), `bpersistentremoved` is `true`; `delete pref` (`:4875`) invokes `~TESObjectREFR` -> `pSaveCell->RemoveReference(pref)` -> `listReferences.RemoveHead()`, shifting `pref2` to head. Returning to `:4877`, `plist->RemoveHead()` drops `pref2` without deleting it, leaking `pref2` with a dangling `ExtraPersistentCell` pointing to the freed `TESObjectCELL`.

### Block 6: Sibling & Ripple-Surface Inventory
- **Horizontal Siblings:** `TESObjectCELL::UnLoadAllTempData` (`TESObjectCELL.cpp:1666-1681`) properly unlinks (`plastlist->Remove(pref)` or `plist->RemoveHead()`) and calls `pref->SetParentCell(0)` **before** `delete pref` — proving the safe pattern used elsewhere in the same class.
- **Sink Call-Site Siblings:** `TESObjectCELL::ClearRefList` is called only from `~TESObjectCELL` (`TESObjectCELL.cpp:2959`), which is invoked from `TESDataHandler::ClearData` (`TESDataHandler.cpp:1909`), `TESWorldSpace::ClearCellMap` (`TESWorldSpace.cpp:1208`), and `TESWorldSpace::~TESWorldSpace` (`TESWorldSpace.cpp:575`).

### Block 7: Best Counter-Arguments & Open Uncertainties for Stage-3 Review
1. During normal `qqq` shutdown on `main` (`81c0ecd`), `TES::~TES()` sets `pDataHandler->SetClearingData(true)` (`TES.cpp:4934`), so `~TESObjectREFR()` skips `pSaveCell->RemoveReference(this)` at `TESObjectREFR.cpp:3255` (the double-pop path only fires when `!GetClearingData()`, or if `pref->pParentCell == this`, or after a change like `fork#15` makes `~TESObjectREFR` unlink during clearing).
2. On the `pPlayer` dangling `ExtraPersistentCell` path, `TESDataHandler::ClearData` sets `GetClearingData() == true` before deleting `pPlayer`, so `~TESObjectREFR` skips `GetSaveParentCell()->RemoveReference(pPlayer)` at line 3255; Stage-3 should verify whether any `~PlayerCharacter()` / `~Actor()` / `~Character()` code dereferences `GetPersistentCell()` before `pPlayer` finishes destruction.
3. Because `gnarlyman/viblivion#15` directly patches `ClearRefList` (and tracks `G-125`), Stage-3 should classify this as `COVERED_BY_OPEN_PR(gnarlyman/viblivion#15)` if confirmed, or `OPEN` if the `!GetClearingData()` double-pop / `pPlayer` dangling pointer stands independently.

---

## EVIDENCE_PACKET: PKT-au1b3-02

### Block 1: Header & Deduplication Metadata
- **Packet ID:** `PKT-au1b3-02`
- **Merged Stage-1 Leads:** `["AU-1B-3-L02"]`
- **Playbook Rule & Axes:** `PB-004` (`BUFFER_ARITHMETIC`, `MOD_LIMITS`)
- **Primary Location & Symbol:** `src/TESShared/TESObjectCELL.cpp:6447-6515` (`TESObjectCELL::LoadDistant3DFromExternalFile`)
- **Impact Class:** `HEAP_STACK_OVERFLOW`
- **`pr_relation`:** `OVERLAPS_OPEN_PR(#71)_STILL_PRESENT` *(PR `new-coke/viblivion#71` replaces `LoadDistant3DFromExternalFile`'s body with `PluginAssetID::ReadDistantCell(apFile, output)` populating `DISTANT_LOD_DATA::DataMap`, whose `DISTANT_3D_DATA` struct still uses 16-bit `NiTArray<float>` and leaves `LoadDistant3DFromTESFile` untouched in the `#71` diff)*

### Block 2: Defect Claim & Violated Engine Invariant
Heap buffer allocations sized from external `.lod` file counts must match the byte count subsequently passed to `BinaryRead` without integer truncation or multiplication overflow. `DISTANT_3D_DATA::Locations`, `Rotations`, and `Colors` are `NiTArray<float>`, whose `SetSize(unsigned int uiMaxSize)` truncates `uiMaxSize` to a 16-bit `unsigned short m_usMaxSize` before executing `new float[m_usMaxSize]`. `TESObjectCELL::LoadDistant3DFromExternalFile` reads an unchecked 32-bit `UInt32 icount` from `.lod`, passes `icount * 3` to `Locations.SetSize` / `Rotations.SetSize`, and then calls `apFile->BinaryRead(..., icount * 3 * 4, ...)` — causing a massive heap buffer overflow for any `.lod` entry with `icount >= 21,846` (and `UInt32` byte-count / `Seek` wraparound at `icount >= 0x15555556` / `0x0924924A`).

### Block 3: Verbatim Primary & Multi-Hop Code Slices

1. `src/TESShared/DistantLODLoader.h:22-34` (`DISTANT_3D_DATA` uses 16-bit `NiTArray<float>`):
```cpp
struct DISTANT_3D_DATA
{
    // FUNCTION PC1.2.1 0x004CC7C0 XB1.2.1 0x8220FEE0 PC1.2 0x004CC7E0 PC1.1 0x004C5070 PC1.0 0x004C5110 XB1.0 ?.
    DISTANT_3D_DATA();
    // Name src: OR PDB.
    // FUNCTION PC1.2.1 INLINEE XB1.2.1 ? PC1.2 INLINEE PC1.1 INLINEE PC1.0 INLINEE XB1.0 ?.
    ~DISTANT_3D_DATA();

    NiTArray<float> Rotations;        // 00. Name src: OR PDB
    NiTArray<float> Locations;        // 10. Name src: OR PDB
    NiTArray<float> Colors;        // 20. Name src: OR PDB
    UInt32 iCount;                 // 30 entries per table. Name src: OR PDB
};
```

2. `src/Gamebryo2.0/CORELIBS/NiMain/NiTArray.h:67-72` & `src/Gamebryo2.0/CORELIBS/NiMain/NiTArrayImpl.h:37-69` (`m_usMaxSize` 16-bit truncation + explicit instantiation at `src/TESShared/TESObjectCELL.cpp:6934`):
```cpp
    T* m_pBase;                         // 04. Name src: Gamebryo 1.2.2.6
    unsigned short m_usMaxSize;         // 08. Name src: Gamebryo 2.3.0.1
    unsigned short m_usSize;            // 0A. Name src: Gamebryo 2.3.0.1
    unsigned short m_usESize;           // 0C. Name src: Gamebryo 2.3.0.1
    unsigned short m_usGrowBy;       // 0E. Name src: FNV PDB
```
```cpp
template <class T>
void NiTArray<T>::SetSize(unsigned int uiMaxSize)
{
    if (uiMaxSize == m_usMaxSize)
        return;
    unsigned short i;
    if (uiMaxSize < m_usSize)
    {
        for (i = static_cast<unsigned short>(uiMaxSize); i < m_usSize; i++)
        {
            if (m_pBase[i] != T(0))
            {
                m_pBase[i] = T(0);
                m_usESize--;
            }
        }
        m_usSize = static_cast<unsigned short>(uiMaxSize);
    }
    T* pSaveBase = m_pBase;
    m_usMaxSize = static_cast<unsigned short>(uiMaxSize);
    if (uiMaxSize > 0)
    {
        m_pBase = new T[m_usMaxSize];
        for (i = 0; i < m_usSize; i++)
            m_pBase[i] = pSaveBase[i];
        for (i = m_usSize; i < m_usMaxSize; i++)
            m_pBase[i] = T(0);
    }
    else
    {
        m_pBase = 0;
    }
    delete[] pSaveBase;
}
```
```cpp
// src/TESShared/TESObjectCELL.cpp:6934
template void NiTArray<float>::SetSize(unsigned int size);
```

3. `src/TESShared/TESObjectCELL.cpp:6447-6515` (`LoadDistant3DFromExternalFile` — truncated `SetSize` followed by full `BinaryRead` heap overflow):
```cpp
bool TESObjectCELL::LoadDistant3DFromExternalFile(BSFile* apFile, NiTPointerMap<TESBoundObject*, DISTANT_3D_DATA*>* apDataMap, GridDistant::LoadType aiWhatToLoad)
{
	bool bretval = false;
	if (apDataMap && apFile)
	{
		apFile->Open(false, false);
		bool bGood = apFile->m_bGood;
		if (bGood)
		{
			bool bfailed = false;
			UInt32 itotalcount = 0;
			if (apFile->NiBinaryStream::Read(&itotalcount, 4) != 4)
				bfailed = true;
			UInt32 iread = 0;
			{
				for (; !bfailed && iread < itotalcount; iread++)
				{
					UInt32 iformID = 0;
					TESBoundObject* pbaseobject = 0;
					if (apFile->NiBinaryStream::Read(&iformID, 4) != 4 || !iformID
						|| !(pbaseobject = dynamic_cast<TESBoundObject*>(TESForm::GetFormByNumericID(iformID))))
						bfailed = true;
					UInt32 icount = 0;
					if (apFile->NiBinaryStream::Read(&icount, 4) != 4)
						bfailed = true;
					bool bWanted;
					if ((pbaseobject ? pbaseobject->GetFormType() : NO_FORM) == TREE_ID)
						bWanted = aiWhatToLoad == GridDistant::LOAD_BOTH || aiWhatToLoad == GridDistant::LOAD_TREES;
					else
						bWanted = aiWhatToLoad == GridDistant::LOAD_BOTH || aiWhatToLoad == GridDistant::LOAD_OBJECTS;
					if (bWanted && pbaseobject)
					{
						if (icount)
						{
							DISTANT_3D_DATA* pdistantdata = new DISTANT_3D_DATA;
							pdistantdata->iCount = icount;
							pdistantdata->Locations.SetSize(icount * 3);
							pdistantdata->Rotations.SetSize(icount * 3);
							pdistantdata->Colors.SetSize(icount);
							apDataMap->SetAt(pbaseobject, pdistantdata);
							UInt32 uiSize0 = icount * 3 * 4;
							{
								UInt32 uiComponent = 1;
								if (apFile->BinaryRead(pdistantdata->Locations.m_pBase, uiSize0, &uiComponent, 1) != uiSize0)
									bfailed = true;
							}
							UInt32 uiSize1 = icount * 3 * 4;
							{
								UInt32 uiComponent = 1;
								if (apFile->BinaryRead(pdistantdata->Rotations.m_pBase, uiSize1, &uiComponent, 1) != uiSize1)
									bfailed = true;
							}
							UInt32 uiSize2 = icount * 4;
							{
								UInt32 uiComponent = 1;
								if (apFile->BinaryRead(pdistantdata->Colors.m_pBase, uiSize2, &uiComponent, 1) != uiSize2)
									bfailed = true;
							}
						}
					}
					else if (icount)
						apFile->Seek(icount * 28, NiFile::ms_iSeekCur);
				}
				if (!bfailed && itotalcount && iread == itotalcount)
					bretval = true;
			}
		}
		delete apFile;
	}
	return bretval;
}
```

4. `src/TESShared/TESWorldSpace.cpp:2499-2532` (reachable entry point from `DistantLODLoader`):
```cpp
void TESWorldSpace::LoadDistant3DForCell(SInt32 aiX, SInt32 aiY, NiTPointerMap<TESBoundObject*, DISTANT_3D_DATA*>* apDataMap, GridDistant::LoadType aiWhatToLoad, BSFile* apFile)
{
    TESWorldSpace* pWorld = this;
    if (!apDataMap)
        return;
    do
    {
        bool bsuccess = false;
        if (bExternalLODDataFiles.uValue.b)
            bsuccess = TESObjectCELL::LoadDistant3DFromExternalFile(apFile, apDataMap, aiWhatToLoad);
        else
        {
            UInt32 uiCount = pWorld->GetFileList()->ItemsInList();
            for (UInt32 i = 0; i < uiCount; i++)
            {
                TESFile* pfile = pWorld->GetFile(i)->GetThreadSafeFile();
                if (pfile && pWorld->FindCellInFile(pfile, aiX, aiY) && TESObjectCELL::LoadDistant3DFromTESFile(pfile, pWorld, aiX, aiY, apDataMap))
                    bsuccess = true;
            }
        }
```

### Block 4: Complete Sink / Caller / Lock Audit Matrix
| Hop Role | Symbol & `file:lines` | Clears / Guards State? | Exact Observation |
|---|---|---|---|
| Caller | `TESWorldSpace::LoadDistant3DForCell` (`TESWorldSpace.cpp:2514`) | `NO` | Invoked by `DistantLODLoader` for every distant exterior cell with a `DistantLOD\*.lod` file (enabled by default: `bExternalLODDataFiles`). |
| Allocator | `NiTArray<float>::SetSize` (`NiTArrayImpl.h:56-59`) | `NO` | Casts `uiMaxSize` to `unsigned short m_usMaxSize` before `new float[m_usMaxSize]`. |
| Overflow Sink | `TESObjectCELL::LoadDistant3DFromExternalFile` (`TESObjectCELL.cpp:6484-6504`) | `NO` | Allocates `(UInt16)(icount * 3)` floats but reads `icount * 3 * 4` bytes directly into `m_pBase`. Also `icount * 28` wraps in `Seek` at line 6509. |
| Sibling Sink | `TESObjectCELL::LoadDistant3DFromTESFile` (`TESObjectCELL.cpp:6609-6616`) | `NO` | Calls `Locations.Add(...)` 3x per ref on the same 16-bit `NiTArray<float>`, wrapping `m_usSize`/`m_usMaxSize` at `icount == 21,846`. |

### Block 5: Step-by-Step Chronological Trigger Witness (`T0..Tk`)
- **T0:** A mod or LOD generator (e.g., TES4LODGen / crafted test `.lod`) provides `Data\DistantLOD\Tamriel_<x>_<y>.lod` with `itotalcount = 1`, a valid `TREE` or `STAT` `iformID`, and `icount = 21846` (`0x5556`) followed by `21846 * 28 = 611,688` bytes of float data.
- **T1:** Player loads into Tamriel exterior; `DistantLODLoader` opens the `.lod` file and calls `TESWorldSpace::LoadDistant3DForCell` -> `TESObjectCELL::LoadDistant3DFromExternalFile` (`TESObjectCELL.cpp:6447`).
- **T2:** Line 6484 calls `pdistantdata->Locations.SetSize(21846 * 3)` (`uiMaxSize = 65538`). Inside `NiTArray<float>::SetSize` (`NiTArrayImpl.h:56-59`), `m_usMaxSize = (unsigned short)65538 = 2`, allocating `new float[2]` (8 bytes).
- **T3:** Line 6488 computes `uiSize0 = 21846 * 3 * 4 = 262,152` bytes and calls `apFile->BinaryRead(pdistantdata->Locations.m_pBase, 262152, ...)`, writing **262,144 bytes past the end of the 8-byte heap allocation** -> immediate `0xC0000005` under `--guard-heap 1` (or catastrophic heap corruption).

### Block 6: Sibling & Ripple-Surface Inventory
- **Horizontal Siblings:** `TESObjectCELL::LoadDistant3DFromTESFile` (`TESObjectCELL.cpp:6546-6620`, reached when `bExternalLODDataFiles=0`) calls `Locations.Add` / `Rotations.Add` 3x per persistent ref on the same 16-bit `NiTArray<float>` (`DISTANT_3D_DATA`), wrapping at 21,846 instances.
- **Sink Call-Site Siblings:** `TESObjectCELL.cpp:6484-6504` is the sole external `.lod` reader on `main`; PR `#71` refactors `LoadDistant3DFromExternalFile` to call `PluginAssetID::ReadDistantCell`, but `DISTANT_3D_DATA` in `DistantLODLoader.h:30-32` still uses 16-bit `NiTArray<float>`.

### Block 7: Best Counter-Arguments & Open Uncertainties for Stage-3 Review
1. Vanilla `Oblivion.esm` `.lod` files do not contain > 21,845 instances of a single base form in one cell, so triggering requires a heavy modded/LODGen `.lod` file or crafted `.lod` repro fixture (strictly in-scope under `PB-004` / `MOD_LIMITS`).
2. Because `PluginAssetID.cpp` from open PR `#71` is not in `var/audit_tree`, Stage-3 cannot tell whether `PluginAssetID::ReadDistantCell` clamps `icount <= 21845` before calling `SetSize`; however, on `main` (`81c0ecd`) the heap overflow is 100% present and deterministic, and `DISTANT_3D_DATA` remains 16-bit `NiTArray<float>` in `#71`.

---

## EVIDENCE_PACKET: PKT-au1b3-03

### Block 1: Header & Deduplication Metadata
- **Packet ID:** `PKT-au1b3-03`
- **Merged Stage-1 Leads:** `["AU-1B-3-L03"]`
- **Playbook Rule & Axes:** `PB-003` (`SAVELOAD_SYMMETRY`, `BUFFER_ARITHMETIC`, `RAW_PTR_LIFETIME`)
- **Primary Location & Symbol:** `src/TESShared/TESObjectCELL.cpp:1741-1804` (`TESObjectCELL::GetSaveSize` / `TESObjectCELL::SaveGame`)
- **Impact Class:** `SAVE_CORRUPTION` (and `NULL_DEREF_CRASH`)
- **`pr_relation`:** `NONE` *(untouched by PRs `#71`, `#105`, `fork#15`; distinct from `S-1` which covers `ExtraDataList::GetSaveSize` `UInt16` wraparound)*

### Block 2: Defect Claim & Violated Engine Invariant
`TESObjectCELL::GetSaveSize(aiFlags)` and `TESObjectCELL::SaveGame(aiFlags)` must compute and write the exact same byte count for every change flag, and must tolerate null optional sub-objects (`pCellGrid`) that `UnLoadAllTempData()` and `LoadGame()` explicitly leave null while change flags remain set. Two concrete defects break this invariant: (1) Under `CHANGE_CELL_FULLNAME`, `GetSaveSize` adds `1 + strlen(GetFullName())` while `SaveGame` truncates `UInt8 clength = strlen(pfullname)` and writes only `1 + clength` bytes — any cell name `>= 256` bytes (reachable via vanilla `SetCellFullName` `char[0x200]` or OBSE `SetNameEx`) causes a `256`-byte size/write mismatch, failing `SaveGame() call did not properly fill buffer`, writing 256 bytes of uninitialized heap garbage into the `.ess` record, and desynchronizing `LoadGame`; (2) Under `CHANGE_CELL_PATHGRID_MODIFIED` (set by `TESPathGrid::EnableLinkedPoints`), `UnLoadAllTempData` (`pcb` / cell eviction) deletes `pCellGrid` and sets `pCellGrid = 0` without clearing `CHANGE_CELL_PATHGRID_MODIFIED`, causing `GetSaveSize` (`:1762`) and `SaveGame` (`:1802`) to unconditionally dereference null `pCellGrid`.

### Block 3: Verbatim Primary & Multi-Hop Code Slices

1. `src/TESShared/TESObjectCELL.cpp:1741-1804` (`GetSaveSize` & `SaveGame` — `strlen` vs `UInt8 clength` + unchecked `pCellGrid` & `GetSeenData()`):
```cpp
UInt16 TESObjectCELL::GetSaveSize(UInt32 aiFlags)
{
    UInt16 isize = 0;
    if (aiFlags & CHANGE_CELL_DETACHTIME)
        isize = 4;
    isize += TESForm::GetSaveSize(aiFlags);
    UInt16 base = isize;
    if (pSaveLoadGame->UseSaveGameBlocks())
        isize += 6;
    if (aiFlags & CHANGE_CELL_FLAGS)
        isize += 1;
    if (aiFlags & CHANGE_CELL_SEENDATA)
        isize += ExtraData.GetSeenData()->GetSaveSize(0);
    if (aiFlags & CHANGE_CELL_FULLNAME)
    {
        isize += 1;
        isize += strlen(GetFullName());
    }
    if (aiFlags & CHANGE_CELL_OWNERSHIP)
        isize += 4;
    if (aiFlags & CHANGE_CELL_PATHGRID_MODIFIED)
        isize += pCellGrid->GetSaveSize();
    LOG_SAVE_SIZE(isize - base, OBLIVION_SRC_LINE(0x313A, 0x31A8, 0x317D), "..\\TES Shared\\TESObjectCELL.cpp");
    return isize;
}

void TESObjectCELL::SaveGame(UInt32 aiFlags)
{
    if (aiFlags & CHANGE_CELL_DETACHTIME)
    {
        SInt32 idetachTime = ExtraData.GetDetachTime();
        SaveGameData(&idetachTime, 4);
    }
    TESForm::SaveGame(aiFlags);
    SAVE_BLOCK_BEGIN_LOG();
    if (aiFlags & CHANGE_CELL_FLAGS)
    {
        UInt8 ctempCellFlags = (cCellFlags & 0x60) | cCellGameFlags;
        SaveGameData(&ctempCellFlags, 1);
    }
    if (aiFlags & CHANGE_CELL_SEENDATA)
        this->ExtraData.GetSeenData()->SaveGame(0);
    if (aiFlags & CHANGE_CELL_FULLNAME)
    {
        const char* pfullname = GetFullName();
        UInt8 clength = strlen(pfullname);
        SaveGameData(&clength, 1);
        if (clength)
            SaveGameData((void*)pfullname, clength);
    }
    if (aiFlags & CHANGE_CELL_OWNERSHIP)
    {
        TESForm* powner = ExtraData.GetOwner();
        UInt32 iownerID = 0;
        if (powner)
            iownerID = powner->GetFormID();
        SaveNumericID(&iownerID, 4);
    }
    if (aiFlags & CHANGE_CELL_PATHGRID_MODIFIED)
        pCellGrid->SaveGame();
    SAVE_BLOCK_END(OBLIVION_SRC_LINE(0x3174, 0x31E2, 0x31B7), "..\\TES Shared\\TESObjectCELL.cpp");
}
```

2. `src/TESShared/TESScriptFunctions.cpp:7299-7310` (vanilla script/console command accepting up to 511-char cell names and setting `CHANGE_CELL_FULLNAME`):
```cpp
bool Script::SetCellFullNameFunction(SCRIPT_FUNCTION_ARGS)
{
    char pMessage[0x200];
    TESObjectCELL* pcell = 0;
    if (!ParseParameters(apParameters, apCompiledParams, auiOffset, apRefObject,
            apContainer, apScript, apScriptLocals, &pcell, pMessage))
        return false;
    if (pcell)
    {
        pcell->SetFullName(pMessage);
        pcell->AddChange(CHANGE_CELL_FULLNAME);
    }
    return true;
}
```

3. `src/TESShared/TESSaveLoadGame.cpp:1018-1035` (caller writes full `isize` including unwritten garbage bytes into `.ess` after assert):
```cpp
            UInt16 isize = pform->GetSaveSize(header.iFlags);
            isize += GetInitialDataSaveSize(pform, header.iFlags);
            WriteFile(pNewFile, &isize, 2);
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

4. `src/TESShared/TESPathGrid.cpp:900-913` (`CHANGE_CELL_PATHGRID_MODIFIED` setter) & `src/TESShared/TESObjectCELL.cpp:1691-1698` (`UnLoadAllTempData` deletes `pCellGrid` without removing change flag) & `src/TESShared/TESObjectCELL.cpp:2309-2319` (`LoadGame` tolerates null `pCellGrid`):
```cpp
// TESPathGrid.cpp:900-913
void TESPathGrid::EnableLinkedPoints(TESObjectREFR* apRef, bool abEnable)
{
    BSSimpleList<TESPathGridPoint*>* plist = 0;
    if (LinkedPoints.GetAt(apRef, plist))
    {
        bool bmodifiedPoint = false;
        for (BSSimpleList<TESPathGridPoint*>* pNode = plist; pNode && !pNode->IsEmpty(); pNode = pNode->m_pkNext)
        {
            pNode->m_item->SetDisabled(!abEnable);
            bmodifiedPoint = true;
        }
        if (!abEnable && bmodifiedPoint)
            ((TESForm*)pParentCell)->AddChange(0x1000000);
    }
}
```
```cpp
// TESObjectCELL.cpp:1691-1698 (UnLoadAllTempData)
    if (pCellGrid)
    {
        TESFile* pFile = pCellGrid->GetFile(-1);
        if ((!pFile || pFile->GetMaster()) && pCellGrid)
        {
            delete pCellGrid;
            pCellGrid = 0;
        }
    }
```
```cpp
// TESObjectCELL.cpp:2309-2319 (LoadGame)
    if (aiFlags & CHANGE_CELL_PATHGRID_MODIFIED)
    {
        if (pCellGrid)
            pCellGrid->LoadGame();
        else
        {
            pCellGrid = new TESPathGrid;
            pCellGrid->LoadGame();
            delete pCellGrid;
            pCellGrid = 0;
        }
    }
```

### Block 4: Complete Sink / Caller / Lock Audit Matrix
| Hop Role | Symbol & `file:lines` | Clears / Guards State? | Exact Observation |
|---|---|---|---|
| Write Site 1 | `Script::SetCellFullNameFunction` (`TESScriptFunctions.cpp:7299-7310`) | `NO` | Copies up to 511-byte string (`char pMessage[0x200]`) into `TESFullName::cFullName` (`BSStringT<char>`) and sets `CHANGE_CELL_FULLNAME`. |
| Write Site 2 | `TESPathGrid::EnableLinkedPoints` (`TESPathGrid.cpp:900-913`) | `NO` | Sets `CHANGE_CELL_PATHGRID_MODIFIED` (`0x1000000`) when a ref linked to pathgrid points is disabled. |
| Nullifier 1 | `TESObjectCELL::UnLoadAllTempData` (`TESObjectCELL.cpp:1691-1698`) | `NO` | Deletes `pCellGrid` and sets `pCellGrid = 0` on cell eviction/`pcb`, leaving `CHANGE_CELL_PATHGRID_MODIFIED` set in `TESSaveLoadGame`! |
| Nullifier 2 | `TESObjectCELL::LoadGame` (`TESObjectCELL.cpp:2314-2318`) | `NO` | On loading an unloaded cell with `CHANGE_CELL_PATHGRID_MODIFIED`, constructs temp `TESPathGrid`, loads, deletes it, and leaves `pCellGrid = 0` while `CHANGE_CELL_PATHGRID_MODIFIED` remains in change list! |
| Crash/Corrupt Sinks | `TESObjectCELL::GetSaveSize` (`:1754-1763`) & `SaveGame` (`:1785-1803`) | `NO` | `strlen` vs `UInt8 clength` desyncs `.ess` record; `pCellGrid->GetSaveSize()` / `SaveGame()` dereferences null `pCellGrid`. |

### Block 5: Step-by-Step Chronological Trigger Witness (`T0..Tk`)
- **Witness A (`CHANGE_CELL_FULLNAME` `.ess` corruption):**
  - **T0:** In console or `.esp` script, execute `SetCellFullName <Cell> "<256-char string>"` (calling `TESScriptFunctions.cpp:7299-7310`). `cFullName` stores 256 bytes and sets `CHANGE_CELL_FULLNAME`.
  - **T1:** Execute `save test`. `TESSaveLoadGame::SaveGame` (`TESSaveLoadGame.cpp:1018`) calls `GetSaveSize`, which returns `base + 1 + 256` bytes.
  - **T2:** `TESObjectCELL::SaveGame` (`TESObjectCELL.cpp:1788`) computes `UInt8 clength = (UInt8)256 = 0` and writes only 1 byte (`0x00`), leaving `m_pBuffer` 256 bytes short of `buffer + isize`.
  - **T3:** `TESSaveLoadGame.cpp:1031` trips `Assert("SaveGame() call did not properly fill buffer.")` and writes `isize` bytes (including 256 bytes of uninitialized heap tail) to `test.ess`. Reloading `test.ess` reads `clength == 0` (losing the name) and shifts subsequent fields/leaves 256 unconsumed bytes.
- **Witness B (`CHANGE_CELL_PATHGRID_MODIFIED` null deref crash):**
  - **T0:** In a cell with pathgrid-linked references (e.g., collapsible bridge/gate/barricade), disable the linked ref so `TESPathGrid::EnableLinkedPoints(ref, false)` (`TESPathGrid.cpp:912`) calls `pParentCell->AddChange(CHANGE_CELL_PATHGRID_MODIFIED)`.
  - **T1:** Move away (`coc`) and trigger `pcb` (or cell eviction), running `TESObjectCELL::UnLoadAllTempData` (`TESObjectCELL.cpp:1691-1697`), which deletes `pCellGrid` and sets `pCellGrid = 0` (OR save and reload while outside that cell, hitting `LoadGame` lines 2315-2318 which leaves `pCellGrid = 0`).
  - **T2:** Execute `save test2`. `TESSaveLoadGame::SaveGame` calls `pCell->GetSaveSize(aiFlags)` -> line 1762 executes `pCellGrid->GetSaveSize()` with `this == nullptr` -> deterministic `0xC0000005` crash!

### Block 6: Sibling & Ripple-Surface Inventory
- **Horizontal Siblings:** `TESActorBase::GetSaveSize` / `SaveGame` (check `SetActorFullNameFunction` at `TESScriptFunctions.cpp:7314` which also uses `char pMessage[0x200]`); `TESObjectCELL::Revert` (`:1823`) properly guards `if ((aiFlags & CHANGE_CELL_PATHGRID_MODIFIED) && pCellGrid)`, confirming `pCellGrid` is legitimately null when the flag is set.
- **Sink Call-Site Siblings:** `TESSaveLoadGame::SaveForm` (`TESSaveLoadGame.cpp:5873-5910`, invoked during cell unload to buffer changes in memory) hits the exact same `GetSaveSize` / `SaveGame` calls and assert on `pBuffer + 4 + isize != m_pBuffer`.

### Block 7: Best Counter-Arguments & Open Uncertainties for Stage-3 Review
1. On Witness B, `TESObjectCELL::UnLoadAllTempData` is typically preceded by `TESSaveLoadGame::SaveForm(cell)` (which saves the cell into `m_pChanges` buffer *while* `pCellGrid` is still alive and might clear live changes — Stage-3 should note that if `SaveForm` removes `cell` from `m_pChanges`'s active dirty set or buffers it, the `UnLoadAllTempData` path may require `LoadGame` lines 2315-2318 or a second dirty flag/save on the evicted cell to re-invoke `GetSaveSize` with `pCellGrid == 0`). However, Witness A (`CHANGE_CELL_FULLNAME` 256-byte `UInt8` truncation via `SetCellFullName`) has ZERO lifecycle preconditions and triggers unconditionally on the very next `save`!
2. On `ExtraData.GetSeenData()` (`:1753, :1784`), `ClearSeenData()` (`:6153-6155`) clears `CHANGE_CELL_SEENDATA` when nulling `SeenData`, so `GetSeenData()` is normally non-null when `CHANGE_CELL_SEENDATA` is set (unlike `pCellGrid` and `CHANGE_CELL_FULLNAME`).

---

## EVIDENCE_PACKET: PKT-au1b3-04

### Block 1: Header & Deduplication Metadata
- **Packet ID:** `PKT-au1b3-04`
- **Merged Stage-1 Leads:** `["AU-1B-3-L04"]`
- **Playbook Rule & Axes:** `PB-009` (`ITERATOR_INVALIDATION`, `RAW_PTR_LIFETIME`)
- **Primary Location & Symbol:** `src/TESShared/TESObjectCELL.cpp:788-838` (`TESObjectCELL::RunScripts`)
- **Impact Class:** `UAF_CRASH`
- **`pr_relation`:** `NONE` *(untouched by PRs `#71`, `#105`, `fork#15` and untracked in `ISSUE_TRACKER.md`)*

### Block 2: Defect Claim & Violated Engine Invariant
Iterating an intrusive singly-linked `BSSimpleList<TESObjectREFR*>` across arbitrary re-entrant script execution must not retain a raw pointer to a subsequent list node (`pList = pList->m_pkNext`) across callbacks that can remove and `delete` that node from the same list. `TESObjectCELL::RunScripts()` advances `pList = pList->m_pkNext` at line 801 before calling `pref->RunScript()` at line 828 while holding the same-thread-reentrant `CellRefObjectThreadLock`. If `pref`'s script moves (`MoveTo`) or deletes the reference held in the **next** node (`pList->m_item`), `RemoveReference` -> `BSSimpleList::Remove` immediately frees the `BSSimpleList` node pointed to by `pList`; the next loop iteration dereferences `pList->m_item` and `pList->m_pkNext` on freed heap memory (`0xC0000005` under `--guard-heap 1`). Furthermore, when `bIgnore3D == true` (as called by `TESDataHandler::RunAllPersistentRefScripts()`), the `pref->RunScript() && !bIgnore3D` early-exit guard is completely disabled.

### Block 3: Verbatim Primary & Multi-Hop Code Slices

1. `src/TESShared/TESObjectCELL.cpp:788-838` (`TESObjectCELL::RunScripts` — pre-fetched `pList` across `pref->RunScript()`):
```cpp
bool TESObjectCELL::RunScripts(bool bIgnore3D, bool bIgnoreActors)
{
    bool bquit = false;
    CellRefLockEnter();
#if OBLIVION_VERSION >= OBLIVION_1_2_0214
    TESObjectCELL* poldparent = pPlayer->GetParentCell();
#endif
    BSSimpleList<TESObjectREFR*>* pList = &listReferences;
    if (pList)
    {
        do
        {
            TESObjectREFR* pref = pList->m_item;
            pList = pList->m_pkNext;
#ifdef VIBLIVION
            // look-ahead: node and reference two on, the next reference's 3D
            if (pList)
            {
                if (BSSimpleList<TESObjectREFR*>* p2 = pList->m_pkNext)
                {
                    VIBLIVION_PREFETCH(p2->m_pkNext);
                    VIBLIVION_PREFETCH(p2->m_item);
                }
                if (pList->m_item)
                    pList->m_item->PrefetchAnimation(0);
            }
#endif
            if (!pref)
                continue;
            if (!bIgnore3D && !pref->Get3D())
            {
                bool bFlag = pref->GetDisabled();
                if (!bFlag)
                    continue;
            }
            if (pref->IsActor() && bIgnoreActors)
                continue;
#if OBLIVION_VERSION < OBLIVION_1_2_0214
            if (pref->RunScript() && !bIgnore3D)
#else
            if ((pref->RunScript() && !bIgnore3D) || poldparent != pPlayer->GetParentCell())
#endif
            {
                bquit = true;
                break;
            }
        } while (pList);
    }
    CellRefLockLeave();
    return bquit;
}
```

2. `src/TESShared/TESObjectREFR.cpp:1267-1297` (`TESObjectREFR::RunScript`) & `src/TESShared/TESDataHandler.cpp:2849-2868` (`RunAllPersistentRefScripts` calling with `bIgnore3D = true`):
```cpp
bool TESObjectREFR::RunScript()
{
    bool bInvalidateCellList = false;
    UInt32 f = iFormFlags;
    f >>= 5;
    UInt8 dead = (UInt8)f;
    if (dead & 1)
        return false;
    ENUM_FORM_ID type = GetObjectReference()->GetFormType();
    if (type == CONT_ID || (type > AMMO_ID && type <= CREA_ID))
    {
        TESContainer* container = HasContainer();
        if (container)
        {
            InventoryChanges* pinventory = InventoryChanges::GetInventoryChanges(this, container);
            if (pinventory && pinventory->RunScripts(this))
                bInvalidateCellList = true;
        }
    }
    ExtraDataList* pList = &m_Extra;
    Script* pScript = pList->GetScript();
    if (pScript)
    {
        ScriptLocals* pscriptlocals = pList->GetScriptLocals();
        if (pScript->Run(this, pscriptlocals, 0, 0))
            bInvalidateCellList = true;
        else if (pscriptlocals)
            AddChange(CHANGE_REFR_EXTRA_SCRIPT);
    }
    return bInvalidateCellList;
}
```
```cpp
void TESDataHandler::RunAllPersistentRefScripts()
{
    SInt32 iCount = arrayInteriorCells.GetSize();
    for (SInt32 i = 0; i < iCount; i++)
    {
        TESObjectCELL* pCell = arrayInteriorCells.m_pBase[i];
        if (pCell)
            pCell->RunScripts(true, true);
    }
    for (BSSimpleList<TESWorldSpace*>* pWorldList = &listWorldSpaces; pWorldList; pWorldList = pWorldList->m_pkNext)
    {
        if (pWorldList->m_item)
        {
            TESWorldSpace* pspace = (TESWorldSpace*)pWorldList->m_item;
            TESObjectCELL* pCell = pspace->GetPersistentCell();
            if (pCell)
                pCell->RunScripts(true, true);
        }
    }
}
```

3. `src/TESShared/TESObjectCELL.cpp:5142-5148` & `2877-2883` (`AddReference` -> `RemoveReference` -> `listReferences.Remove`) & `src/Oblivion/AI/ModifierList.cpp:854-877` (deletes the heap node):
```cpp
    TESObjectCELL* pOldParent = apRef->GetParentCell();
    if (pOldParent)
        pOldParent->RemoveReference(apRef);
```
```cpp
void TESObjectCELL::RemoveReference(TESObjectREFR* apRef)
{
    if (!apRef)
        return;
    CellRefLockEnter();
    listReferences.Remove(apRef);
    CellRefLockLeave();
```
```cpp
template <class T>
void BSSimpleList<T>::Remove(T item)
{
    if (!item)
        return;
    if (!m_pkNext && !m_item)
        return;
    BSSimpleList<T>* node = this;
    BSSimpleList<T>* prev = this;
    for (; node; node = node->m_pkNext)
    {
        if (node->m_item == item)
        {
            if (node == this)
                RemoveHead();
            else
            {
                prev->m_pkNext = node->m_pkNext;
                delete node;
            }
            return;
        }
        prev = node;
    }
}
```

4. `src/TESShared/ObjectThreadLock.cpp:125-131` (same-thread re-entrancy allows `RemoveReference` to mutate `listReferences` while `RunScripts` holds the lock):
```cpp
        else if (lockdata.iThreadID == GetCurrentThreadId())
        {
            ++lockdata.iLockCount;
            ObjectLockMap.SetAt(apObject, lockdata);
            wait = false;
        }
```

### Block 4: Complete Sink / Caller / Lock Audit Matrix
| Hop Role | Symbol & `file:lines` | Clears / Guards State? | Exact Observation |
|---|---|---|---|
| Caller 1 (Frame Tick) | `TES::RunScripts` (`TES.cpp:3584, 3593` <- `Main.cpp:2927`) | `NO` | Calls `RunScripts(false, false)` on current interior or attached exterior grid cells every frame. |
| Caller 2 (Persistent) | `TESDataHandler::RunAllPersistentRefScripts` (`TESDataHandler.cpp:2855, 2864`) | `NO` | Calls `RunScripts(true, true)` where `bIgnore3D == true` disables the `pref->RunScript() && !bIgnore3D` break check! |
| Re-entrant Mutator | `TESObjectREFR::MoveRefToNewSpace` (`TESObjectREFR.cpp:532, 562`) -> `AddReference` -> `RemoveReference` | `NO` | Called synchronously by vanilla script `otherRef.MoveTo(...)` (or `RemoveMe`/delete), freeing the exact `BSSimpleList` node cached in `pList`. |
| Deref Sink | `TESObjectCELL::RunScripts` (`TESObjectCELL.cpp:800-801, 804-813`) | `NO` | Reads `pList->m_item` and `pList->m_pkNext` on freed heap node (and calls `pList->m_item->PrefetchAnimation(0)` on `pList`'s successor!). |
| Lock | `ObjectThreadLock::LockEnter` (`ObjectThreadLock.cpp:125-130`) | `RE-ENTRANT` | Same-thread recursive lock does not prevent re-entrant `listReferences.Remove` from freeing `pList`. |

### Block 5: Step-by-Step Chronological Trigger Witness (`T0..Tk`)
- **T0:** Interior cell `C` contains two references at consecutive `listReferences` nodes: `node0` (`refA`, with an attached object script) followed by `node1` (`refB`, a heap-allocated `BSSimpleList<TESObjectREFR*>` node).
- **T1:** Main-thread frame tick calls `TES::RunScripts()` -> `C->RunScripts(false, false)`.
- **T2:** Iteration 1 reads `pref = node0->m_item` (`refA`) and advances `pList = node0->m_pkNext` (`node1`, line 801).
- **T3:** Line 828 calls `refA->RunScript()`. `refA`'s script executes `refB.MoveTo SomeOtherCellMarker`.
- **T4:** `MoveTo` -> `MoveRefToNewSpace` -> `SomeOtherCell->AddReference(refB)` -> `C->RemoveReference(refB)` -> `C->listReferences.Remove(refB)` (`ModifierList.cpp:869-870`) executes `prev->m_pkNext = node1->m_pkNext; delete node1;`, freeing `node1` (unmapped immediately under `--guard-heap 1`).
- **T5:** `refA`'s script completes normally (`RunScript()` returns `false`; `pPlayer->GetParentCell()` unchanged).
- **T6:** Loop continues `while (pList)` (`pList == node1`, non-null dangling pointer!) and executes `TESObjectREFR* pref = pList->m_item;` at line 800 -> deterministic `0xC0000005` UAF crash!

### Block 6: Sibling & Ripple-Surface Inventory
- **Horizontal Siblings:** `TESObjectCELL::RunAnimations` (`TESObjectCELL.cpp:524-565`) uses the same pre-fetch pattern, though `UpdateAnimation()` does not run arbitrary scripts; `TESObjectCELL::EnumReferencesCloseToPointFromInterior` (`:385-393`) pre-fetches `plist->m_pkNext` across `apfnEnumFunc` (verified benign for all 3 existing callbacks).
- **Sink Call-Site Siblings:** `TESObjectCELL::RunScripts` is reached from `Main.cpp:2927` (`TES::RunScripts`), `SleepWaitMenu.cpp:338` (`TES::RunScripts`), and `TESDataHandler::RunAllPersistentRefScripts` (`TESDataHandler.cpp:2855, 2864`).

### Block 7: Best Counter-Arguments & Open Uncertainties for Stage-3 Review
1. `ScriptRunner::Run` returns `bool bStopObjectScriptExecution` (`TESScriptRunManager.cpp:675`) — if a script command like `MoveTo` on *another* reference does NOT set `bStopObjectScriptExecution = true` (which is normally only set for cell-change / `Return` / `RemoveMe` on `this` or `pPlayer`), the loop continues straight into the freed `pList`. Even if `MoveTo` *did* return `true` when moving another ref, `TESDataHandler::RunAllPersistentRefScripts()` calls `RunScripts(true, true)` (`bIgnore3D == true`), where `(pref->RunScript() && !bIgnore3D)` is unconditionally `false`, bypassing the break!
2. Under `--guard-heap 1`, if `node1` was the head node (`node == this`), `RemoveHead()` copies `m_pkNext->m_item` into `this` and deletes `m_pkNext` (still freeing the heap node pointed to by `pList`!). Thus whether `refB` is at `node1` (non-head) or `refA` itself is removed while at head (`node0` -> `RemoveHead()` deletes `node1` = `pList`!!), `pList` is freed in **both** cases!

---

## EVIDENCE_PACKET: PKT-au1b3-05

### Block 1: Header & Deduplication Metadata
- **Packet ID:** `PKT-au1b3-05`
- **Merged Stage-1 Leads:** `["AU-1B-3-L07"]`
- **Playbook Rule & Axes:** `PB-004` (`BUFFER_ARITHMETIC`, `MOD_LIMITS`)
- **Primary Location & Symbol:** `src/TESShared/TESObjectCELL.cpp:6180-6199` (`TESObjectCELL::AddDecal`) & `src/TESShared/TESObjectCELL.cpp:3978-3993` (`TESObjectCELL::GetLocalMapTexturePath`)
- **Impact Class:** `HEAP_STACK_OVERFLOW`
- **`pr_relation`:** `NONE` *(untouched by PRs `#71`, `#105`, `fork#15`; distinct TU/functions from `G-166`/`S-43`/`S-52`)*

### Block 2: Defect Claim & Violated Engine Invariant
All path construction into fixed `char[260]` (`MAX_PATH`) stack buffers must enforce length bounds and guaranteed NUL termination before copying or concatenating external INI/plugin strings. In `TESObjectCELL::AddDecal()`, lines 6195-6198 copy `"Textures\\"` (9 bytes) into `char ptempString[260]` and call unbounded `strcat(ptempString, apTextureFile)` where `apTextureFile` comes from `Oblivion.ini`'s `sBloodTextureDefault` or a mod's `.esp` `CREA` `BloodDecalTexture` (`BSStringT<char>`, unbounded up to 65,535 bytes) — overflowing the stack frame (`0xC0000409` `/GS` abort) for any texture path `>= 251` bytes. Separately, `TESObjectCELL::GetLocalMapTexturePath()` (`:3984-3986`) calls MSVC `_snprintf(acBuffer, 260, "%s%s", ".\\Data\\Textures\\Maps\\", pfile->GetFilename())` (which omits NUL termination when formatted length `>= 260`), then calls `strlen(acBuffer)` and `strcat(acBuffer, "\\")`, causing an OOB stack read/write on `.esp` filenames `>= 239` bytes.

### Block 3: Verbatim Primary & Multi-Hop Code Slices

1. `src/TESShared/TESObjectCELL.cpp:6180-6205` (`TESObjectCELL::AddDecal` — unbounded `strcat` into `char ptempString[260]`):
```cpp
bool TESObjectCELL::AddDecal(NiPoint3 apOrigin, NiPoint3 apDirection, const char* apTextureFile, NiAVObject* apAVObj, SInt32& aiIndex,
    NiNode* apClone, float afRotation, UInt8 acSubTex)
{
    if (TESObjectCELL::fDecalLifetime.uValue.f <= 0.0f || TESObjectCELL::iDecalsThisFrame > TESObjectCELL::iMaxDecalsPerFrame.uValue.i)
        return false;
#if OBLIVION_VERSION >= OBLIVION_1_1_425
    // 1.1 change: only decals on tri-based geometry count toward the per-frame cap.
    if (apAVObj && apAVObj->IsTriBasedGeom())
        TESObjectCELL::iDecalsThisFrame++;
#else
    TESObjectCELL::iDecalsThisFrame++;
#endif
    NiPointer<NiSourceTexture> spdecaltexture;
    if (!apTextureFile)
        return false;
    char ptempString[260];
    strcpy(ptempString, "Textures");
    strcat(ptempString, "\\");
    strcat(ptempString, apTextureFile);
    spdecaltexture = tes->CreateTextureImage(ptempString, false, false);
    if (!spdecaltexture)
        return false;
```

2. `src/Oblivion/AI/Actor.cpp:7357-7358, 7392-7393`, `src/TESShared/TESCreature.cpp:596-613`, & `src/TESShared/TESActorBaseData.cpp:405-408` (reachable external inputs):
```cpp
// Actor.cpp:7357-7358
if (GetBloodDecalTexture() && *GetBloodDecalTexture())
    GetParentCell()->AddDecal(aDamageTargetPoint, bloodvector, GetBloodDecalTexture(), 0, -1, 0);
```
```cpp
// TESCreature.cpp:596-613
const char* TESCreature::GetBloodDecalTexture()
{
    const char* result = 0;
    if (!GetNoBloodDecal())
    {
        const char* pfilename = BloodDecalTexture.GetTextureName();
        result = pfilename;
        if (!(pfilename && *pfilename))
            result = TESActorBaseData::GetBloodDecalTexture();
    }
    return result;
}
```
```cpp
// TESActorBaseData.cpp:405-408
const char* TESActorBaseData::GetBloodDecalTexture()
{
    return sBloodTextureDefault.uValue.str;
}
```

3. `src/TESShared/TESObjectCELL.cpp:3978-3993` (`TESObjectCELL::GetLocalMapTexturePath` — MSVC `_snprintf` non-NUL-termination + `strlen`/`strcat` OOB):
```cpp
void TESObjectCELL::GetLocalMapTexturePath(BSStringT<char>& apPath)
{
    char acBuffer[MAX_PATH];
    TESFile* pfile = GetFile(0);
    if (pfile)
    {
        _snprintf(acBuffer, MAX_PATH, "%s%s", ".\\Data\\Textures\\Maps\\", pfile->GetFilename());
        acBuffer[strlen(acBuffer) - 4] = 0;
        strcat(acBuffer, "\\");
    }
    else
    {
        _snprintf(acBuffer, MAX_PATH, ".\\Data\\Textures\\Maps\\");
    }
    apPath.Set(acBuffer, 0);
}
```

### Block 4: Complete Sink / Caller / Lock Audit Matrix
| Hop Role | Symbol & `file:lines` | Clears / Guards State? | Exact Observation |
|---|---|---|---|
| Caller 1 (Combat Hit) | `Actor` hit-blood sites (`Actor.cpp:7358, 7393, 7556, 7594, 7630`) | `NO` | Passes `GetBloodDecalTexture()` directly into `TESObjectCELL::AddDecal` on every melee/arrow hit. |
| Input Source 1 | `TESActorBaseData::GetBloodDecalTexture` (`TESActorBaseData.cpp:405-408`) | `NO` | Returns `Oblivion.ini` `sBloodTextureDefault` string with no length cap. |
| Input Source 2 | `TESCreature::GetBloodDecalTexture` (`TESCreature.cpp:596-607`) | `NO` | Returns `.esp` `CREA` `BloodDecalTexture` (`BSStringT<char>`) with no length cap. |
| Overflow Sink 1 | `TESObjectCELL::AddDecal` (`TESObjectCELL.cpp:6195-6198`) | `NO` | `strcat(ptempString, apTextureFile)` overflows `char ptempString[260]` whenever `strlen(apTextureFile) >= 251`. |
| Overflow Sink 2 | `TESObjectCELL::GetLocalMapTexturePath` (`TESObjectCELL.cpp:3984-3986`) | `NO` | MSVC `_snprintf(..., 260, ...)` leaves `acBuffer` non-NUL-terminated when `22 + strlen(filename) >= 260` (filename `>= 238` chars); `strlen` scans OOB and writes `0` + `strcat("\\")` past buffer. |

### Block 5: Step-by-Step Chronological Trigger Witness (`T0..Tk`)
- **T0:** Set `sBloodTextureDefault=<260-char path>` in `Oblivion.ini` (or load a minimal `.esp` defining a `CREA` whose blood decal texture path is `>= 251` chars).
- **T1:** Enter combat and strike any NPC/creature (or console `SetINI "sBloodTextureDefault:..."` if supported / hit target).
- **T2:** `Actor.cpp:7393` invokes `GetParentCell()->AddDecal(..., GetBloodDecalTexture(), ...)`.
- **T3:** `TESObjectCELL::AddDecal` (`TESObjectCELL.cpp:6195-6198`) writes `"Textures\\"` (9 bytes) into `char ptempString[260]` and calls `strcat(ptempString, apTextureFile)`, writing past `ptempString[259]` over the stack security cookie and saved frame.
- **T4:** Function return triggers `/GS` `__security_check_cookie` fast-fail abort (`0xC0000409`), identical to `G-166` and `G-174`.

### Block 6: Sibling & Ripple-Surface Inventory
- **Horizontal Siblings:** Same fixed-`char[260]` stack overflow family as `G-166` (`MagicShaderHitEffect.cpp:290`), `S-43` (`ModelLoader` path handlers), and `S-52` (`Main.cpp` paths); distinct TU/symbols in `TESObjectCELL.cpp`.
- **Sink Call-Site Siblings:** `TESObjectCELL::AddDecal` (overload 1, `TESObjectCELL.cpp:5473-5535`) forwards `apTextureFile` unchecked to overload 2 (`:6180`) at lines 5486, 5518, 5526, and 5533; `GetLocalMapTexturePath` is called from `GetInteriorLocalMapTextureName` (`:4004`) and `GetExteriorLocalMapTextureName` (`:4019`, via `SaveLocalMap` console command `TESScriptFunctions.cpp:10561, 10582`).

### Block 7: Best Counter-Arguments & Open Uncertainties for Stage-3 Review
1. For `GetLocalMapTexturePath`, Windows filesystem limits normally cap a single filename component to 255 chars (`< 238` is typical, though `238..255`-char `.esp` filenames are legal on NTFS and immediately hit `_snprintf`'s non-NUL-termination!).
2. For `AddDecal`, both `Oblivion.ini`'s `sBloodTextureDefault` and `.esp` `CREA` `BloodDecalTexture` have zero length clamping (`BSStringT<char>`), making `AddDecal` trivially and deterministically exploitable via a 1-line INI edit or minimal `.esp`!

---

## EVIDENCE_PACKET: PKT-au1b3-06

### Block 1: Header & Deduplication Metadata
- **Packet ID:** `PKT-au1b3-06`
- **Merged Stage-1 Leads:** `["AU-1B-3-L08"]`
- **Playbook Rule & Axes:** `PB-004` (`BUFFER_ARITHMETIC`, `MOD_LIMITS`)
- **Primary Location & Symbol:** `src/TESShared/TESObjectCELL.cpp:1892-1897` (`TESObjectCELL::Load` `'DIDE'` / `EDID` handler)
- **Impact Class:** `HEAP_STACK_OVERFLOW`
- **`pr_relation`:** `NONE` *(untouched by PRs `#71`, `#105`, `fork#15`; distinct class/site from `S-14`/`G-166` `MagicShaderHitEffect::LoadTextureChunk`)*

### Block 2: Defect Claim & Violated Engine Invariant
Plugin subrecord loaders must bound stack allocations (`_alloca`) before allocating from an untrusted 32-bit chunk size, and must guarantee NUL termination before passing chunk bytes to `strlen()`. In `TESObjectCELL::Load()`, the `'DIDE'` (`EDID`) case calls `_alloca(apFile->GetChunkSize())` where `GetChunkSize()` returns `UInt32 m_actualChunkSize` — arbitrarily controllable up to 4 GiB via a preceding `'XXXX'` subrecord in `TESFile::GetTESChunk()`. This triggers three distinct memory-safety defects: (1) a large `XXXX`+`EDID` chunk size (`>= 1 MB`) immediately causes `0xC00000FD` (`STATUS_STACK_OVERFLOW`) in `_alloca`; (2) a zero-length `EDID` chunk (`GetChunkSize() == 0`) causes `TESFile::GetChunkData` to return `true` immediately without writing a byte, so `SetFormEditorID(pMessage)` runs `strlen()` on uninitialized stack memory; (3) a non-NUL-terminated `EDID` chunk of length `1..0x200` is read verbatim without NUL-termination, causing `strlen()` OOB stack read.

### Block 3: Verbatim Primary & Multi-Hop Code Slices

1. `src/TESShared/TESObjectCELL.cpp:1892-1897` & `997-1002` (`TESObjectCELL::Load` `'DIDE'` + `SetFormEditorID`):
```cpp
        case 'DIDE':
            {
                char* pMessage = (char*)_alloca(apFile->GetChunkSize());
                apFile->GetChunkData(pMessage, 0x200);
                SetFormEditorID(pMessage);
            }
            break;
```
```cpp
bool TESObjectCELL::SetFormEditorID(const char* apEditorID)
{
    if (strlen(apEditorID))
        ExtraData.SetEditorID(apEditorID);
    return true;
}
```

2. `src/TESShared/TESFile.h:77` & `src/TESShared/TESFile.cpp:974-983` (`GetChunkSize` returns unbounded 32-bit `XXXX` size):
```cpp
    UInt32 GetChunkSize() { return m_actualChunkSize; }
```
```cpp
    m_currentchunkID = (CHUNK_ID)(tempchunk.chunk);
    m_actualChunkSize = tempchunk.length;
    if (tempchunk.chunk == 'XXXX')
    {
        UInt32 tempint = 0;
        GetChunkData(&tempint, 0);
        NextChunk();
        m_actualChunkSize = tempint;
    }
    return true;
```

3. `src/TESShared/TESFile.cpp:864-920` (`TESFile::GetChunkData` — early return on size 0; no NUL-termination when `m_actualChunkSize <= maxSize`):
```cpp
bool TESFile::GetChunkData(void* pdata, UInt32 maxSize)
{
    if (!m_actualChunkSize)
        return true;
    if (m_chunkoffset > 0)
    {
        if (!IsCurrentFormCompressed())
            m_pFile->Seek(m_fileoffset + m_formoffset + 0x1A, NiFile::ms_iSeekSet);
        m_chunkoffset = 0;
    }
    if (maxSize && m_actualChunkSize > maxSize)
    {
        ((char*)pdata)[maxSize - 1] = 0;
        if (!IsCurrentFormCompressed())
        {
            m_chunkoffset = m_pFile->NiBinaryStream::Read(pdata, maxSize - 1);
            ...
        }
        else
        {
            UInt32 ichunkoffset = m_formoffset + 6;
            if (!pDecompressedFormBuffer)
                DecompressCurrentForm();
            memcpy(pdata, (char*)pDecompressedFormBuffer + ichunkoffset, maxSize - 1);
            m_chunkoffset = maxSize - 1;
        }
        ...
        return true;
    }
    if (!IsCurrentFormCompressed())
    {
        m_chunkoffset = TESFile_ReadRaw(m_pFile, pdata, m_actualChunkSize);
```

### Block 4: Complete Sink / Caller / Lock Audit Matrix
| Hop Role | Symbol & `file:lines` | Clears / Guards State? | Exact Observation |
|---|---|---|---|
| Parser | `TESFile::GetTESChunk` (`TESFile.cpp:976-982`) | `NO` | Allows `'XXXX'` subrecord to set arbitrary 32-bit `m_actualChunkSize` (up to `0xFFFFFFFF`). |
| Reader | `TESFile::GetChunkData` (`TESFile.cpp:864-916`) | `PARTIAL` | Clamps read & NUL-terminates ONLY when `m_actualChunkSize > maxSize` (`0x200`); returns early without writing when `m_actualChunkSize == 0`; omits NUL-termination when `1 <= m_actualChunkSize <= 0x200`. |
| Alloc/Crash Sink | `TESObjectCELL::Load` (`TESObjectCELL.cpp:1894-1896`) | `NO` | Passes raw `GetChunkSize()` to `_alloca()` before calling `GetChunkData(pMessage, 0x200)`, then calls `SetFormEditorID(pMessage)` -> `strlen(pMessage)`. |

### Block 5: Step-by-Step Chronological Trigger Witness (`T0..Tk`)
- **T0:** Load a minimal `.esp` plugin containing a `CELL` record with an `'XXXX'` subrecord (`uint32 = 0x00400000`, 4 MiB) immediately preceding its `'EDID'` (`'DIDE'`) subrecord.
- **T1:** Startup plugin loading calls `TESDataHandler::ConstructObject` -> `TESObjectCELL::Load(apFile)`.
- **T2:** `apFile->GetTESChunk()` (`TESFile.cpp:976-982`) reads `'XXXX'`, advances to `'EDID'`, and sets `m_actualChunkSize = 0x00400000`.
- **T3:** `TESObjectCELL.cpp:1894` executes `_alloca(0x00400000)`, exceeding the default 1 MiB Windows thread stack (`__chkstk` probe faults past stack guard page) -> deterministic `0xC00000FD` (`STATUS_STACK_OVERFLOW`) crash!
- **T3 (Alt — 0-byte `EDID`):** If a `CELL` record contains a 0-byte `'EDID'` subrecord, `_alloca(0)` returns an uninitialized stack pointer, `GetChunkData` returns `true` at line 866 without writing anything, and `SetFormEditorID` runs `strlen(pMessage)` on uninitialized stack bytes.

### Block 6: Sibling & Ripple-Surface Inventory
- **Horizontal Siblings (same exact `_alloca(apFile->GetChunkSize())` pattern confirmed in `var/audit_tree`):** `BirthSigns.cpp:55`, `Package.cpp:507`, `TESAmmo.cpp:65`, `TESClass.cpp:118`, `TESClimate.cpp:47`, `TESCombatStyle.cpp:552`, `TESCreature.cpp:132,140,154`, `TESDataHandler.cpp:1472,1482`, `TESDescription.cpp:145`, `TESEffectShader.cpp:440`, `TESEyes.cpp:68`, `TESFaction.cpp:181,218,226,234`, `TESFile.cpp:1213,1227` (plus `MagicShaderHitEffect::LoadTextureChunk` already logged under `S-14`/`G-166`).
- **Sink Call-Site Siblings:** All `.esp`/`.esm` `CELL` records pass through `TESObjectCELL::Load` during startup `TESDataHandler::LoadFiles` and save reconstruction.

### Block 7: Best Counter-Arguments & Open Uncertainties for Stage-3 Review
1. Standard Construction Set `.esp` files do not emit `'XXXX'` before `'EDID'` or 0-byte `'EDID'` subrecords, so triggering requires a malformed/crafted `.esp` (same threat model as `S-14`/`G-166` and `S-17`/`G-170`).
2. When `0x200 < m_actualChunkSize < ~1 MB`, `_alloca` succeeds and `GetChunkData(pMessage, 0x200)` safely truncates and NUL-terminates at `0x1FF` — so the stack overflow strictly requires `m_actualChunkSize` exceeding remaining thread stack (via `'XXXX'`), while the uninitialized/OOB `strlen` occurs for `m_actualChunkSize == 0` or non-NUL-terminated chunks `<= 0x200`.