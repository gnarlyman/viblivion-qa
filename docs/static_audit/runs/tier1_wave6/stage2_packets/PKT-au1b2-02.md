## EVIDENCE_PACKET: PKT-au1b2-02

### Block 1: Header & Deduplication Metadata
- **Packet ID:** `PKT-au1b2-02`
- **Merged Stage-1 Leads:** `["AU-1B-2-L04"]`
- **Playbook Rule & Axes:** `PB-004` (`BUFFER_ARITHMETIC`, `SAVELOAD_SYMMETRY`)
- **Primary Location & Symbol:** `src/TESShared/TESObjectREFR.cpp:7389-7428,7703-7741` (`TESObjectREFR::LoadHavokData` / `LoadHavokDataPreVersion81`)
- **Impact Class:** `HEAP_STACK_OVERFLOW`
- **`pr_relation`:** `NONE` *(Checked `new-coke/viblivion#71`, `gnarlyman/viblivion#15`, and `ISSUE_TRACKER.md` — untouched.)*

### Block 2: Defect Claim & Violated Engine Invariant
**Violated Invariant:** Save-record readers consuming a `UInt16 aiSaveSize` buffer allocated to `aiSaveSize + 2` bytes by `TESSaveLoadGame::QueueHavokDataLoad` MUST verify `aiSaveSize >= header_bytes` (3 bytes for v81+, 2 bytes for pre-v81) before reading header fields, subtracting header length for `AdvanceBuffer`, or reading per-bone transforms.
**Mechanism:** `TESObjectREFR::LoadGame` (`5367-5377`) queues any non-zero `UInt16 isize` (including `1` or `2`, reachable from truncated/malformed saves or a wrapped 64 KB Havok block under `S-1`) into `QueueHavokDataLoad` (`TESSaveLoadGame.cpp:4252-4265`), which allocates `usSize + 2` bytes (`3` or `4` bytes total). `LoadHavokData` (`7403-7404`) unconditionally reads `1 + 2 = 3` payload bytes (overflowing the `3`- or `4`-byte `g_formHeap` slab by `1–2` bytes -> immediate `0xC0000005` under `--guard-heap 1`), and on bone-count mismatch executes `AdvanceBuffer(aiSaveSize - 3)` (`7425`, or `(UInt16)aiSaveSize - 2` at `7736`), wrapping negative `int` to `0xFFFFFFFD..0xFFFFFFFF` (`+4 GB`) in `AdvanceBuffer(UInt32)`. On matching bone count, `LoadHavokDataForCollisionObject` reads `28–53` bytes per bone with zero `aiSaveSize` check.

### Block 3: Verbatim Primary & Multi-Hop Code Slices

```cpp
// src/TESShared/TESObjectREFR.cpp:5367-5378 (LoadGame queues any isize != 0)
    if (aiFlags & (CHANGE_REFR_HAVOK_MOVE | CHANGEFLAG_REFR_HAD_HAVOK_MOVE_FLAG))
    {
        UInt16 isize;
        LoadGameData(&isize, 2);
        if (isize)
        {
            if (!(aiFlags & CHANGEFLAG_REFR_HAD_HAVOK_MOVE_FLAG))
                pSaveLoadGame->QueueHavokDataLoad(this, isize);
            else
                pSaveLoadGame->AdvanceBuffer(isize);
        }
    }
```

```cpp
// src/TESShared/TESSaveLoadGame.cpp:4252-4265 (QueueHavokDataLoad allocates usSize + 2)
void TESSaveLoadGame::QueueHavokDataLoad(TESObjectREFR* apRef, UInt16 aiSize)
{
#if OBLIVION_VERSION < OBLIVION_1_2_0214 || defined(XENON) // the Xbox kept the helper
    QueueBufferLoad(m_pHavokDataMap, apRef->GetFormID(), aiSize);
#else
    UInt32 formID = apRef->GetFormID();
    UInt16 usSize = (UInt16)aiSize;
    NumericIDBufferMap* pMap = m_pHavokDataMap;
    UInt16* pBuffer = (UInt16*)g_formHeap.AllocateMemory(usSize + 2, 1);
    *pBuffer = (UInt16)aiSize;
    memcpy(pBuffer + 1, m_pBuffer, usSize);
    m_pBuffer = (UInt8*)m_pBuffer + usSize;
    pMap->SetAt(formID, pBuffer);
#endif
}
```

```cpp
// src/TESShared/TESSaveLoadGame.cpp:4754-4767 (LoadHavokData dispatches with unchecked usSize)
                else
                {
                    UInt8* pSaved = (UInt8*)m_pBuffer;
                    m_pBuffer = (UInt8*)pbuffer;
                    UInt16 usSize;
                    pSaveLoadGame->LoadGameData(&usSize, 2);
                    pref->LoadHavokData(usSize);
                    if ((UInt8*)pbuffer + usSize + 2 != m_pBuffer)
                        MessageHandler::pHandler->Assert("LoadHavokData() call did not properly empty buffer.");
                    m_pBuffer = pSaved;
                }
```

```cpp
// src/TESShared/TESSaveLoadGame.cpp:2053-2056 (AdvanceBuffer — unchecked UInt32 pointer add)
void TESSaveLoadGame::AdvanceBuffer(UInt32 aiSize)
{
    m_pBuffer = (UInt8*)m_pBuffer + aiSize;
}
```

```cpp
// src/TESShared/TESObjectREFR.cpp:7389-7429 (LoadHavokData — OOB read + AdvanceBuffer underflow)
void TESObjectREFR::LoadHavokData(UInt16 aiSaveSize)
{
    UInt16 sboneCount;
    if (pSaveLoadGame->GetCurrentVersion() < 0x51)
    {
        LoadHavokDataPreVersion81(aiSaveSize);
        return;
    }
    NiAVObject* pobj3D = (NiAVObject*)m_spData3D;
    NiNode* pNode = (NiNode*)pobj3D;
    if (pNode)
    {
        HavokSaveData havokSaveData;
        LoadGameData(&havokSaveData, 1);
        LoadGameData(&sboneCount, 2);
        Actor* pactor = 0;
        if (IsActor())
        {
            pactor = (Actor*)this;
            if (havokSaveData.cFlags & 8)
                pactor->SetHavokWeapon(1);
            else
                pactor->SetHavokWeapon(0);
        }
        HavokSaveData currentHavokSaveData;
        GetHavokDataSaveSize(&currentHavokSaveData);
        UInt16 scurrentBoneCount = currentHavokSaveData.sActiveBoneCount + currentHavokSaveData.sInactiveBoneCount;
        if (sboneCount != scurrentBoneCount)
        {
            Warning("Havok data bone count differs on reference %s %08X.  Original count: %i, Current count: %i.  This should only happen with art changes.",
                GetFormEditorID(), GetFormID(), sboneCount, scurrentBoneCount);
            UInt8 ucCurrent = currentHavokSaveData.cFlags & 8;
            UInt8 ucSaved = havokSaveData.cFlags & 8;
            if (ucSaved != ucCurrent)
                Warning("Bone count difference likely due to weapon bone difference.  Saved: %s Current: %s",
                    ucSaved ? "true" : "false", ucCurrent ? "true" : "false");
            pSaveLoadGame->AdvanceBuffer(aiSaveSize - 3);
            if (IsActor())
                bhkBlendController::DoKnockDown(pNode, NiPoint3::ZERO, true, 0.0f, false);
            return;
        }
```

```cpp
// src/TESShared/TESObjectREFR.cpp:7724-7741 (LoadHavokDataPreVersion81 — (UInt16)aiSaveSize - 2)
        if (pSaveLoadGame->GetCurrentVersion() >= 0x18)
        {
            this->LoadGameData(&ccurrentBoneCount, 1);
            HavokSaveData havokSaveData;
            this->GetHavokDataSaveSize(&havokSaveData);
            UInt8 cboneCount = (UInt8)havokSaveData.sInactiveBoneCount + (UInt8)havokSaveData.sActiveBoneCount;
            if (cboneCount != ccurrentBoneCount)
            {
                UInt32 uiRefID = this->GetFormID();
                Warning("Havok data bone count differs on reference %s %08X.  Original count: %i, Current count: %i.  This should only happen with art changes.",
                    this->GetFormEditorID(), uiRefID, ccurrentBoneCount, cboneCount);
                pSaveLoadGame->AdvanceBuffer((UInt16)aiSaveSize - 2);
                if (this->IsActor())
                    bhkBlendController::DoKnockDown(pNode, NiPoint3::ZERO, true, 0.0f, false);
                return;
            }
        }
```

### Block 4: Complete Sink / Caller / Lock Audit Matrix
| Hop Role | Symbol & `file:lines` | Clears / Guards State? | Exact Observation |
|---|---|---|---|
| Caller 1 | `TESObjectREFR::LoadGame` (`TESObjectREFR.cpp:5367-5377`) | `NO` | Checks only `if (isize)` (`isize >= 1`), passing `isize == 1` or `2` into `QueueHavokDataLoad`. |
| Allocator | `TESSaveLoadGame::QueueHavokDataLoad` (`TESSaveLoadGame.cpp:4252-4265`) | `NO` | Allocates exact `usSize + 2` bytes on `g_formHeap` (`3` bytes when `usSize == 1`, `4` bytes when `usSize == 2`). |
| Dispatch 1 | `TESSaveLoadGame::LoadHavokData` (`TESSaveLoadGame.cpp:4755-4767`) | `NO` | Calls `pref->LoadHavokData(usSize)` without checking `usSize >= 3`; restores `m_pBuffer = pSaved` after return. |
| Dispatch 2 | `TESSaveLoadGame::LoadAttachedAnimationForReference` (`TESSaveLoadGame.cpp:4219-4229`) | `NO` | Identical dispatch to `apRef->LoadHavokData(usSize)` with no lower bound; restores `m_pBuffer = pSaved` after return. |
| OOB Read & Underflow | `TESObjectREFR::LoadHavokData` (`TESObjectREFR.cpp:7403-7425`) | `NO` | Reads 3 bytes (`+2` past end when `aiSaveSize == 1`), wraps `aiSaveSize - 3` to `0xFFFFFFFE`, and if bone counts match, reads `28+` bytes/bone without bounds check. |

### Block 5: Step-by-Step Chronological Trigger Witness (`T0..Tk`)
- **T0:** A sandbox `.ess` save contains a `REFR` change record with `CHANGE_REFR_HAVOK_MOVE` (`0x1000000`) and Havok sub-block length `isize = 1` (or `2`), either crafted/truncated or produced by a `UInt16` wrap.
- **T1:** `TESObjectREFR::LoadGame` (`5370-5373`) reads `isize = 1` and calls `QueueHavokDataLoad(this, 1)`.
- **T2:** `QueueHavokDataLoad` (`TESSaveLoadGame.cpp:4260`) allocates a `3`-byte block (`1 + 2`) on `g_formHeap` (end-aligned to an unmapped guard page under `--guard-heap 1`).
- **T3:** `TESSaveLoadGame::LoadHavokData` (`4761-4763`) reads `usSize = 1` (2 bytes) and invokes `pref->LoadHavokData(1)`.
- **T4:** `TESObjectREFR::LoadHavokData` (`7403-7404`) reads `1` byte (`havokSaveData`, byte 2) and then `2` bytes (`sboneCount`, bytes 3..4) -> **2-byte heap OOB read into guard page (`0xC0000005` under `--guard-heap 1`)**. Without page heap, if `sboneCount != scurrentBoneCount`, line `7425` passes `(UInt32)-2 = 0xFFFFFFFE` to `AdvanceBuffer`, jumping `m_pBuffer` `+4 GB` (triggering the `LoadHavokData() call did not properly empty buffer` assert at `4765`); if `sboneCount == scurrentBoneCount`, `LoadHavokDataForCollisionObject` reads `28–53` bytes per bone past the 3-byte allocation.

### Block 6: Sibling & Ripple-Surface Inventory
- **Horizontal Siblings:** `TESObjectREFR::LoadHavokDataPreVersion81` (`7703-7741`) has the same missing lower-bound check (`AdvanceBuffer((UInt16)aiSaveSize - 2)` for `aiSaveSize == 1`, and unchecked `LoadHavokDataForCollisionObjectPreVersion81` reads).
- **Sink Call-Site Siblings:** All other `AdvanceBuffer` calls in `TESObjectREFR.cpp` (`5375`, `7381`, `7461`, `7767`) pass positive constants or raw `aiSaveSize` without subtraction.

### Block 7: Best Counter-Arguments & Open Uncertainties for Stage-3 Review
1. **Malicious/corrupted `.ess` input required for `aiSaveSize < 3`:** Normal `GetHavokDataSaveSize` starts at `uiBase = 3` (`TESObjectREFR.cpp:2672`), so a valid non-wrapped vanilla save always writes `isize >= 3` (unless a huge modded NIF wraps `UInt16` to `1` or `2`). However, `S-17`/`G-170` and `S-18`/`G-171` establish that truncated/crafted `.ess`/`.obse` save-parser OOB/underflow crashes are valid `PB-004` bugs.
2. **`AdvanceBuffer(aiSaveSize - 3)` alone does not dereference the `+4 GB` pointer:** Both callers (`TESSaveLoadGame.cpp:4226-4229`, `4764-4767`) immediately restore `m_pBuffer = pSaved` after `LoadHavokData` returns. The deterministic crash under `--guard-heap 1` is the **preceding 1–2 byte heap OOB read at `LoadGameData(&sboneCount, 2)` (`7404`)** (and unbounded bone reads when `aiSaveSize` is smaller than `3 + bones * 28`), rather than a dereference after `AdvanceBuffer`.

---
