## EVIDENCE_PACKET: PKT-w81c5pl-02

### Block 1: Header & Deduplication Metadata
- **Packet ID:** `PKT-w81c5pl-02`
- **Merged Stage-1 Leads:** `["w8_1c5_pl-L07"]`
- **Playbook Rule & Axes:** `PB-001`, `PB-002` (`RAW_PTR_LIFETIME`, `TEARDOWN_ORDER`)
- **Primary Location & Symbol:** `src/Oblivion/AI/ProcessLists.cpp:457-464` (`ProcessLists::UpdateMiddleLowList`)
- **Impact Class:** `UAF_CRASH`
- **`pr_relation`:** `NONE` *(Not touched by PR `#115` or `fork#16`; not tracked in `G-*`/`S-*`.)*

### Block 2: Defect Claim & Violated Engine Invariant
`ProcessLists::UpdateMiddleLowList` sweeps `MiddleLowReferenceProcessList` for actors that are disabled (`flag 11`), deleted (`flag 5`), or no longer at `PROCESS_TYPE_MIDDLE_LOW`, collecting them in `TempList` for removal. At teardown (lines 457-463), a copy-paste error fetches `PROCESS_TYPE_LOW` (`pLowList`) instead of using `pList` (`PROCESS_TYPE_MIDDLE_LOW`) and calls `pLowList->RemoveReference(plisttemp->m_item, 0)`. Consequently, disabled/deleted/demoted actors are never unlinked from `MiddleLowReferenceProcessList` (and any actor now in `LOW` is erroneously stripped from `LowReferenceProcessList`), leaving stale or freed `MobileObject*` pointers in `MiddleLowReferenceProcessList`.

### Block 3: Verbatim Primary & Multi-Hop Code Slices

```cpp
// src/Oblivion/AI/ProcessLists.cpp:367-466
void ProcessLists::UpdateMiddleLowList(float afDelta, bool abSleeping)
{
    ReferenceProcessList* pList = GetReferenceProcessList(PROCESS_TYPE_MIDDLE_LOW);
    BSSimpleList<MobileObject*>* plowListOfMobileObjects = pList->GetHead();
    Actor* pActor = (Actor*)plowListOfMobileObjects->m_item;
    BSSimpleList<Actor*>* TempList = new BSSimpleList<Actor*>;
    if (!pActor)
    {
        delete TempList;
        return;
    }
    iAiStage = 0x83;
    bool bContinue = true;
    do
    {
        if (plowListOfMobileObjects->IsEmpty())
            break;
        pActor = (Actor*)plowListOfMobileObjects->m_item;
        Actor* pact = 0;
        plowListOfMobileObjects = plowListOfMobileObjects->m_pkNext;
        if (!pActor)
            continue;
        UInt32 uiFlags = pActor->GetFormFlags();
        bool bFlag21 = (uiFlags >> 21) & 1;
        if (bFlag21)
            continue;
        if (pActor->IsActor())
            pact = pActor;
        uiFlags = pActor->GetFormFlags();
        bool bFlag11 = (uiFlags >> 11) & 1;
        bool bFlag5 = (uiFlags >> 5) & 1;
        if (bFlag11 || bFlag5 || pActor->GetCurrentProccesType() != PROCESS_TYPE_MIDDLE_LOW)
        {
            iAiStage = 0x84;
            TempList->AddHead(pActor);
        }
        ...
    } while (plowListOfMobileObjects);
    ReferenceProcessList* pLowList = GetReferenceProcessList(PROCESS_TYPE_LOW);
    pLowList->GetHead();
    BSSimpleList<Actor*>* plisttemp = TempList;
    while (plisttemp && plisttemp->GetItem())
    {
        pLowList->RemoveReference(plisttemp->m_item, 0);
        plisttemp = plisttemp->m_pkNext;
    }
    TempList->RemoveAll();
    delete TempList;
}
```

```cpp
// src/Oblivion/AI/MobileObject.cpp:128-138 (if pCurrentProcess is already nullptr, ~MobileObject skips RemoveReference!)
MobileObject::~MobileObject()
{
    if (!GetTemporary())
    {
        g_processManager.RemoveActorFromTempChangeList(this);
        if (!pDataHandler->GetClearingData())
            CleanUpTraps();
        if (pCurrentProcess)
            g_processManager.RemoveReference(this, (PROCESS_TYPE)this->pCurrentProcess->GetProcessLevel());
    }
    delete pCurrentProcess;
}
```

```cpp
// src/Oblivion/AI/ReferenceProcessList.cpp:325-367 (only removes & deletes process if found in target list)
bool ReferenceProcessList::RemoveReference(MobileObject* apActor, BSSimpleList<MobileObject*>* apStartSearch)
{
    ...
    if (plist && pitem == apActor)
    {
    if (pprev)
    {
        pprev->Remove(apActor);
        if (plist == pTail)
            pTail = pprev;
    }
    else
    {
        MobList.RemoveHead();
        if (!MobList.GetNext())
            pTail = &MobList;
    }
    bool bDeleted = apActor->GetDelete();
    if (bDeleted && !pSaveLoadGame->GetLoading())
        apActor->DeleteCurrentProcess();
    bResult = true;
    }
    return bResult;
}
```

### Block 4: Complete Sink / Caller / Lock Audit Matrix
| Hop Role | Symbol & `file:lines` | Clears / Guards State? | Exact Observation |
|---|---|---|---|
| Caller | `ProcessLists::UpdateProcessLists` (`ProcessLists.cpp:640+`) | `NO` | Calls `UpdateMiddleLowList` on frame tick. |
| Broken Cleanup | `ProcessLists::UpdateMiddleLowList` (`ProcessLists.cpp:457-463`) | `NO` | Calls `pLowList->RemoveReference` on `PROCESS_TYPE_LOW` instead of `pList` (`PROCESS_TYPE_MIDDLE_LOW`). |
| Fallback Teardown | `MobileObject::~MobileObject` (`MobileObject.cpp:134-135`) | `PARTIAL` | Only calls `RemoveReference(this, pCurrentProcess->GetProcessLevel())` if `pCurrentProcess != nullptr` and only removes from the *current* process level, not `PROCESS_TYPE_MIDDLE_LOW` if `pCurrentProcess` is null or at another level. |
| Deref Sink | `ProcessLists::UpdateMiddleLowList` (`ProcessLists.cpp:386`) & `ReferDestructorNullOut` (`ProcessLists.cpp:3521`) | `NO` | Unconditionally dereferences every `m_item` remaining in `MiddleLowReferenceProcessList`. |

### Block 5: Step-by-Step Chronological Trigger Witness (`T0..Tk`)
- **T0:** An actor `A` (e.g., transient/dynamic or persistent NPC) is placed in `MiddleLowReferenceProcessList` (`PROCESS_TYPE_MIDDLE_LOW`).
- **T1:** `A` is disabled (`bFlag11`), marked deleted (`bFlag5`), or has its `pCurrentProcess` nulled/changed to `PROCESS_TYPE_LOW` without first calling `RemoveReference(A, PROCESS_TYPE_MIDDLE_LOW)` (e.g., `Actor::MovetoLow` after `Disable`, or `pCurrentProcess` deleted while orphaned in `MiddleLowReferenceProcessList`).
- **T2:** `ProcessLists::UpdateMiddleLowList` runs, sees `bFlag11 || bFlag5 || GetCurrentProccesType() != PROCESS_TYPE_MIDDLE_LOW` (`ProcessLists.cpp:404`), and adds `A` to `TempList`.
- **T3:** At lines 457-463, `UpdateMiddleLowList` calls `GetReferenceProcessList(PROCESS_TYPE_LOW)->RemoveReference(A, 0)`:
  - If `A` was in `LOW`, `A` is erroneously removed from `LowReferenceProcessList` (and never updated in LOW again) while staying stuck in `MiddleLowReferenceProcessList` forever.
  - If `A` was deleted/disabled and later destroyed (`delete A`) with `pCurrentProcess == nullptr` (or `GetTemporary()` set), `~MobileObject` skips `RemoveReference` (`MobileObject.cpp:134`), leaving a **dangling `MobileObject*`** in `MiddleLowReferenceProcessList`.
- **T4:** Next frame `UpdateMiddleLowList` (line 386 `pActor->GetFormFlags()`) or `ReferDestructorNullOut` (line 3521) dereferences freed `A` -> `0xC0000005` UAF.

### Block 6: Sibling & Ripple-Surface Inventory
- **Horizontal Siblings:**
  - `ProcessLists::UpdateLowList` (`ProcessLists.cpp:355-360`): Correctly calls `pLowList->RemoveReference(pIter->m_item, 0)` on `PROCESS_TYPE_LOW`.
  - `ProcessLists::UpdateMiddleHighList` (`ProcessLists.cpp:552-561`): Correctly calls `pList->RemoveReference(pItem, 0)` on `&MiddleHighReferenceProcessList` (and also deletes `pItem` if `pItem->IsTransient()`).
- **Sink Call-Site Siblings:** `MiddleLowReferenceProcessList` is walked by `ReferDestructorNullOut`, `NullOutActorsPackage`, `MoveActorsToReference`, `MoveActorsToJailMarker`, `Update3DAfterResting`, `PrintLists`, `InitActorLeveledItems`, `StopCombatandAlarmonActor`, and `SendActorsYellAlarm`.

### Block 7: Best Counter-Arguments & Open Uncertainties for Stage-3 Review
- On normal `TESObjectREFR::Disable()` or `ChangeProcessLevel()` paths where `pCurrentProcess` is still `MiddleLowProcess`, `ChangeProcessLevelTempList:1934` / `MobileObject::~MobileObject:135` calls `g_processManager.RemoveReference(this, PROCESS_TYPE_MIDDLE_LOW)` directly, which masks the bug in the common case.
- However, the `TempList` sweep in `UpdateMiddleLowList` exists specifically for actors whose flags (`bFlag11`/`bFlag5`) or process level diverged from `MiddleLowReferenceProcessList` (e.g., `SetDisabled`/`SetDelete` flags set via `LoadGame`/script, or `pCurrentProcess` already transitioned to `LOW` or deleted, or transient actors). In all such cases, `UpdateMiddleLowList:457-463` silently fails to unlink from `MIDDLE_LOW` AND erroneously strips the actor from `LOW` if present there—a 100% unambiguous vanilla bug.

---
