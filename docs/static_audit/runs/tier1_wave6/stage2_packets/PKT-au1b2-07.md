## EVIDENCE_PACKET: PKT-au1b2-07

### Block 1: Header & Deduplication Metadata
- **Packet ID:** `PKT-au1b2-07`
- **Merged Stage-1 Leads:** `["AU-1B-2-L14"]` *(Note: Sub-claim on `CHANGE_REFR_INVENTORY` null `pinventory` is DISPROVEN — `ExtraDataList::RemoveContainerChanges` destroys `ExtraContainerChanges` -> `delete pChanges` -> `InventoryChanges::~InventoryChanges` (`InventoryChanges.cpp:564-565`) calls `pRef->RemoveChange(CHANGE_REFR_INVENTORY)`.)*
- **Playbook Rule & Axes:** `PB-003` (`SAVELOAD_SYMMETRY`, `BUFFER_ARITHMETIC`)
- **Primary Location & Symbol:** `src/TESShared/TESObjectREFR.cpp:3747-3766,5714-5741` (`GetControllerManagerSaveSize` / `SaveControllerManager`)
- **Impact Class:** `SAVE_CORRUPTION`
- **`pr_relation`:** `NONE` *(Checked `new-coke/viblivion#71`, `gnarlyman/viblivion#15`, and `ISSUE_TRACKER.md` — untouched.)*

### Block 2: Defect Claim & Violated Engine Invariant
**Violated Invariant:** `GetControllerManagerSaveSize` and `SaveControllerManager` must serialize the exact same byte count so `TESObjectREFR::SaveGame` (`4614-4619`), `MagicModelHitEffect::SaveGame`, and `BSTempEffectParticle::SaveGame` emit accurate `.ess` block headers and consume the exact `CreateBuffer` allocation without desynchronizing `LoadAttachedAnimationForReference`.
**Mechanism:** `TESObjectREFR::GetControllerManagerSaveSize` (`3758-3759`) counts the full `UInt32 n = strlen(pseq->GetName())` into `isize`, whereas `TESObjectREFR::SaveControllerManager` (`5728-5730`) casts `strlen(pseq->GetName())` to `UInt8 clength` (`n % 256`) and writes only `clength` bytes. For any active `NiControllerSequence` with a name `>= 256` bytes (in a modded `.nif`/`.kf`), `SaveGame` records a block size `256 * k` bytes larger than `SaveControllerManager` actually writes — leaking `256 * k` bytes of uninitialized `g_formHeap` tail memory into the `.ess` record, truncating the saved sequence name so `LoadControllerManager` (`7320`) fails to match/restore animation state, and failing the exact-length assertion `(UInt8*)apBuffer + usSize + 2 != m_pBuffer` in `TESSaveLoadGame::LoadHavokDataForReference` (`TESSaveLoadGame.cpp:4273`).

### Block 3: Verbatim Primary & Multi-Hop Code Slices

```cpp
// src/TESShared/TESObjectREFR.cpp:3747-3766 (GetControllerManagerSaveSize — counts full strlen)
UInt16 TESObjectREFR::GetControllerManagerSaveSize(NiControllerManager* apManager)
{
    UInt16 isize = 2;
    if (apManager)
    {
        if (apManager->GetActive())
        {
            for (UInt32 i = 0; i < apManager->GetSequenceCount(); i++)
            {
                NiControllerSequence* pseq = apManager->m_kSequenceArray.GetAt(i);
                if (pseq && pseq->GetState())
                {
                    UInt32 n = strlen(pseq->GetName());
                    isize += (UInt16)(((BSAnimGroupSequence*)pseq)->GetSaveSize() + n + 1);
                }
            }
        }
    }
    return isize;
}
```

```cpp
// src/TESShared/TESObjectREFR.cpp:5714-5741 (SaveControllerManager — truncates clength to UInt8)
void TESObjectREFR::SaveControllerManager(NiControllerManager* apManager, float afTime)
{
    if (afTime == -1.0f)
        afTime = fCellAppTime;
    UInt16 icount = 0;
    UInt16* pcount = (UInt16*)pSaveLoadGame->GetBufferPointer();
    pSaveLoadGame->SaveGameData(&icount, 2);
    if (apManager && apManager->GetActive())
    {
        for (UInt32 n = 0; n < apManager->GetSequenceCount(); n++)
        {
            NiControllerSequence* pseq = apManager->m_kSequenceArray.GetAt(n);
            if (!pseq || !pseq->GetState())
                continue;
            UInt8 clength = (UInt8)strlen(pseq->GetName());
            pSaveLoadGame->SaveGameData(&clength, 1);
            pSaveLoadGame->SaveGameData((void*)pseq->GetName(), clength);
            ((BSAnimGroupSequence*)pseq)->SaveGame(afTime);
            icount++;
        }
    }
    *pcount = icount;
#ifdef XENON  // saves are little-endian
    NiEndian::Swap16((char*)pcount, 1);
#endif
}
```

```cpp
// src/TESShared/TESObjectREFR.cpp:4614-4620 (SaveGame writes GetAttachedAnimationSaveSize header)
    if ((aiFlags & CHANGE_REFR_ANIMATION) && !IsActor())
    {
        UInt16 isize = GetAttachedAnimationSaveSize();
        TESForm::SaveGameData(&isize, 2);
        if ((UInt16)isize)
            SaveAttachedAnimation();
    }
```

```cpp
// src/TESShared/TESObjectREFR.cpp:7306-7325 (LoadControllerManager reads UInt8 clength & fails match)
        if (pSaveLoadGame->GetCurrentVersion() < 0x15 || pSaveLoadGame->GetCurrentVersion() >= 0x17)
        {
            UInt8 clength;
            pSaveLoadGame->LoadGameData(&clength, 1);
            memset(pname, 0, MAX_PATH);
            pSaveLoadGame->LoadGameData(pname, clength);
        }
        BSAnimGroupSequence* pseq = 0;
        if (apManager)
        {
            for (UInt32 n = 0; n < isequenceCount; n++)
            {
                NiControllerSequence* pCandidate = apManager->m_kSequenceArray.GetAt(n);
                if (pCandidate && !strcmp(pCandidate->GetName(), pname))
                {
                    pseq = (BSAnimGroupSequence*)pCandidate;
                    break;
                }
            }
        }
```

```cpp
// src/TESShared/TESSaveLoadGame.cpp:4268-4277 (LoadHavokDataForReference — actually loads AttachedAnimation & asserts exact size)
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

### Block 4: Complete Sink / Caller / Lock Audit Matrix
| Hop Role | Symbol & `file:lines` | Clears / Guards State? | Exact Observation |
|---|---|---|---|
| Sizer | `TESObjectREFR::GetControllerManagerSaveSize` (`TESObjectREFR.cpp:3747-3766`) | `NO` | Adds full `strlen(pseq->GetName())` to `UInt16 isize` without `UInt8` truncation or clamping. |
| Writer | `TESObjectREFR::SaveControllerManager` (`TESObjectREFR.cpp:5714-5741`) | `NO` | Truncates `clength = (UInt8)strlen(pseq->GetName())`, writing `256 * k` fewer bytes than sized. |
| Caller 1 | `TESObjectREFR::GetSaveSize` / `SaveGame` (`4589-4590,4614-4619`) | `NO` | Emits oversized `isize` header before `SaveAttachedAnimation`; subsequent fields (`CHANGE_REFR_HAVOK_MOVE` / `CHANGE_REFR_SCALE`) shift `256 * k` bytes earlier than `GetSaveSize` predicted, leaving trailing uninitialized `CreateBuffer` bytes in `.ess` AND causing `LoadGame` (`5360-5377`) to queue `isize` bytes that swallow the next fields (`Havok`/`Scale`) into `QueueAttachedAnimationLoad`! |
| Caller 2 | `MagicModelHitEffect::GetSaveSize` / `SaveGame` (`MagicModelHitEffect.cpp:86,103,114`) | `NO` | Identical sizer/writer byte-count drift corrupting `.ess` temp-effect stream. |
| Caller 3 | `BSTempEffectParticle::GetSaveSize` / `SaveGame` (`BSTempEffectParticle.cpp:105,133,137`) | `NO` | Identical sizer/writer byte-count drift; `icontrollerDataSize` mismatch causes `LoadGame` to desync subsequent fields. |

### Block 5: Step-by-Step Chronological Trigger Witness (`T0..Tk`)
- **T0:** A modded animated activator/door/object NIF contains an active `NiControllerSequence` whose name is `260` characters (`>= 256`).
- **T1:** The player triggers the animation (`CHANGE_REFR_ANIMATION` set, plus e.g. `CHANGE_REFR_SCALE` or `CHANGE_REFR_HAVOK_MOVE`) and executes `save`.
- **T2:** `TESObjectREFR::GetAttachedAnimationSaveSize` -> `GetControllerManagerSaveSize` (`3758-3759`) counts `n = 260`, so `SaveGame` (`4616-4617`) writes `isize = 260 + 1 + seqSize + 4` as the animation block header.
- **T3:** `SaveAttachedAnimation` -> `SaveControllerManager` (`5728-5730`) casts `clength = (UInt8)260 = 4`, writing only `4` name bytes + `seqSize` — **256 bytes short** of `isize`. `SaveGame` then writes `CHANGE_REFR_HAVOK_MOVE` / `CHANGE_REFR_SCALE` immediately after (256 bytes before the end of `isize`).
- **T4:** On reload, `TESObjectREFR::LoadGame` (`5363-5365`) calls `QueueAttachedAnimationLoad(this, isize)` which consumes the full `isize` bytes (swallowing the adjacent `CHANGE_REFR_HAVOK_MOVE` and `CHANGE_REFR_SCALE` payloads!), and then reads `CHANGE_REFR_HAVOK_MOVE` / `CHANGE_REFR_SCALE` from the trailing uninitialized heap bytes written at the end of the `.ess` record -> **corrupt Havok size / corrupt `fRefScale` (NaN/garbage) + `LoadAttachedAnimations` assert failure + lost animation state**.

### Block 6: Sibling & Ripple-Surface Inventory
- **Horizontal Siblings:** `MagicModelHitEffect` (`MagicModelHitEffect.cpp:86,103,114`) and `BSTempEffectParticle` (`BSTempEffectParticle.cpp:105,133,137`) invoke the same `GetControllerManagerSaveSize` / `SaveControllerManager` pair and suffer identical `.ess` field desynchronization.

### Block 7: Best Counter-Arguments & Open Uncertainties for Stage-3 Review
1. **Requires a modded `.nif`/`.kf` with an active `NiControllerSequence` name `>= 256` bytes:** Vanilla Oblivion NIF sequence names are short (`"Open"`, `"Close"`, `"Forward"`). However, NIF `NiFixedString` has no 255-byte limit, and `LoadGame` (`5363-5379`) genuinely consumes the subsequent `Havok`/`Scale` fields into `QueueAttachedAnimationLoad` whenever `SaveControllerManager` under-writes `isize`, making the save-stream desynchronization (`PB-003`) 100% deterministic if triggered.
2. **Note on `LoadControllerManager` (`7307-7312`):** `char pname[0x104]` (`260` bytes) is safely large enough for `UInt8 clength <= 255` plus zero-termination (`memset(pname, 0, MAX_PATH)`), so there is no stack overflow on load — the defect is purely `GetControllerManagerSaveSize` vs `SaveControllerManager` save-stream length asymmetry (`PB-003`).
