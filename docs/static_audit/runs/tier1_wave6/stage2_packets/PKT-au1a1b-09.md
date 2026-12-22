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
