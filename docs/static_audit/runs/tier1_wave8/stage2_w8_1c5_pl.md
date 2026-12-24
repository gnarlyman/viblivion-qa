# Stage-2 Neon Multi-Hop Closure Report — `w8_1c5_pl` (`AU-1C-5-3`: `ProcessLists.{h,cpp}`)

## Part 1: `stage2_decisions.json`

```json
{
  "cluster_id": "w81c5pl",
  "killed_leads": [
    {
      "lead_id": "w8_1c5_pl-L01",
      "status": "KILLED_STAGE2",
      "reason": "DUPLICATE_EXISTING_G(G-183)",
      "fp_filter_id": "N/A",
      "dormant_shunt": false,
      "kill_proof": "src/Oblivion/AI/ProcessLists.cpp:3604-3605 — ReferDestructorNullOut omits ExtraTravelHorse scrub (RIP-229), which is the exact root-cause fix location for already-confirmed G-183 (promoted from S-106); exposes no distinct crash or corruption sink."
    },
    {
      "lead_id": "w8_1c5_pl-L02",
      "status": "KILLED_STAGE2",
      "reason": "DUPLICATE_EXISTING_G(S-108, S-126)",
      "fp_filter_id": "N/A",
      "dormant_shunt": false,
      "kill_proof": "src/Oblivion/AI/ProcessLists.cpp:3492-3629 — Skipping ExtraPackage::pTarg and ExtraFollower on !pproc/processless/pPlayer is tracked by S-108; skipping pMyKiller, pDialogueItemTarget, DispModifierList, and pTemplateActorBase (RIP-284, RIP-402) is tracked by S-126. Remaining !pproc fields (IsFleeing, GetCurrentTarget) require a live pCurrentProcess."
    },
    {
      "lead_id": "w8_1c5_pl-L03",
      "status": "KILLED_STAGE2",
      "reason": "DUPLICATE_EXISTING_G(S-133)",
      "fp_filter_id": "N/A",
      "dormant_shunt": false,
      "kill_proof": "src/Oblivion/AI/ProcessLists.cpp:3492-3629 — ReferDestructorNullOut omitting Actor::pAddMovementBlocked scrub (RIP-306) is the exact root-cause fix location for S-133; exposes no distinct crash or corruption sink."
    },
    {
      "lead_id": "w8_1c5_pl-L13",
      "status": "KILLED_STAGE2",
      "reason": "GUARD_PROVEN",
      "fp_filter_id": "FP-CANDIDATE: Verify Actor::GetCurrentPackage() delegates to BaseProcess::GetPackageThatIsRunning() (pRunOncePackage ? pRunOncePackage : pCurrentPackage) before flagging GetCurrentPackage() vs GetRunOncePackage()/GetPackageThatIsRunning() mismatches.",
      "dormant_shunt": false,
      "kill_proof": "src/Oblivion/AI/Actor.cpp:8786-8791 (Actor::GetCurrentPackage() returns pCurrentProcess->GetPackageThatIsRunning()) + src/Oblivion/AI/MiddleHighProcess.cpp:567-572 (returns pRunOncePackage ? pRunOncePackage : pCurrentPackage) + src/Oblivion/AI/Actor.cpp:2371-2381 (GetCurrentPackageTarget() requires non-null pCurrentPackage). Thus at ProcessLists.cpp:3565 (under i<2) and :3613-3615, GetCurrentPackage() is guaranteed non-null and identical to GetPackageThatIsRunning()."
    }
  ],
  "survived_packets": [
    "PKT-w81c5pl-01",
    "PKT-w81c5pl-02",
    "PKT-w81c5pl-03",
    "PKT-w81c5pl-04",
    "PKT-w81c5pl-05",
    "PKT-w81c5pl-06",
    "PKT-w81c5pl-07",
    "PKT-w81c5pl-08",
    "PKT-w81c5pl-09",
    "PKT-w81c5pl-10",
    "PKT-w81c5pl-11"
  ]
}
```

---

## Part 2: 7-Block Evidence Packets

## EVIDENCE_PACKET: PKT-w81c5pl-01

### Block 1: Header & Deduplication Metadata
- **Packet ID:** `PKT-w81c5pl-01`
- **Merged Stage-1 Leads:** `["w8_1c5_pl-L05"]` *(related ripple `RIP-302`)*
- **Playbook Rule & Axes:** `PB-009` (`ITERATOR_INVALIDATION`, `RAW_PTR_LIFETIME`)
- **Primary Location & Symbol:** `src/Oblivion/AI/ProcessLists.cpp:867-898` (`ProcessLists::MoveActorsToReference`)
- **Impact Class:** `UAF_CRASH`
- **`pr_relation`:** `NONE` *(Distinct from `S-132`, which tracks null `pCurrentProcess`/`Animation*` derefs inside `Actor::MoveActorAndFollowers`; PR `#115` and `fork#16` do not touch `MoveActorsToReference`.)*

### Block 2: Defect Claim & Violated Engine Invariant
Traversing a `BSSimpleList<MobileObject*>` process list must not dereference a pre-fetched `m_pkNext` node after a loop-body call can remove the current head node (which frees `m_pkNext` via shift-delete `RemoveHead()`) or remove the next actor's node directly. `ProcessLists::MoveActorsToReference` pre-fetches `plist = plist->m_pkNext` at line 884 across `HIGH`/`MIDDLE_HIGH`/`MIDDLE_LOW`/`LOW` and then calls `pactor->MoveActorAndFollowers(apMarker)` (line 896), which synchronously invokes `TESObjectREFR::MoveRefToNewSpace` -> `TESObjectCELL::AddReference` -> `Actor::MovetoHigh()` -> `ReferenceProcessList::RemoveReference` on both `pactor` and its followers, freeing the pre-fetched `plist` node and causing an immediate `0xC0000005` UAF at line 880 (`plist->GetItem()`).

### Block 3: Verbatim Primary & Multi-Hop Code Slices

```cpp
// src/Oblivion/AI/ProcessLists.cpp:867-898
void ProcessLists::MoveActorsToReference(TESObjectREFR* apMarker)
{
    if (!apMarker
#if OBLIVION_VERSION >= OBLIVION_1_2_0214  // Shivering Isles (1.2)
        || pPlayer->bInSEWorld
#endif
        )
        return;
    for (SInt32 i = 0; i < 4; i++)
    {
        ReferenceProcessList* pList;
        if (i == 0)
            pList = GetReferenceProcessList(PROCESS_TYPE_HIGH);
        else if (i == 1)
            pList = GetReferenceProcessList(PROCESS_TYPE_MIDDLE_HIGH);
        else if (i == 2)
            pList = GetReferenceProcessList(PROCESS_TYPE_MIDDLE_LOW);
        else
            pList = GetReferenceProcessList(PROCESS_TYPE_LOW);
        BSSimpleList<MobileObject*>* plist = pList->GetHead();
        while (plist && plist->GetItem())
        {
            Actor* pactor = 0;
            if (plist->m_item->IsActor())
                pactor = (Actor*)plist->m_item;
            plist = plist->m_pkNext;
            if (!pactor)
                continue;
            if (pactor->GetCurrentAIProcess())
            {
                TESPackage* ppack = pactor->GetCurrentAIProcess()->GetPackageThatIsRunning();
                if (ppack && ppack->GetPackType() == 0x16)
                    pactor->PlaceActorOnHorse(pactor->GetHorse());
            }
            if (!pactor->IsDead(false) && pPlayer->IsActorFollowingEscortingPlayer(pactor, 0))
            {
                pactor->EndInterruptPackage();
                pactor->MoveActorAndFollowers(apMarker);
            }
        }
    }
}
```

```cpp
// src/Oblivion/AI/Actor.cpp:9243-9297 (MoveActorAndFollowers calls MoveRefToNewSpace on actor + followers)
void Actor::MoveActorAndFollowers(TESObjectREFR* apMarker)
{
    Actor* pactor = this;
    BSSimpleList<Actor*>* plist = 0;
    while (pactor)
    {
        if (!pactor->IsDead(false) && (PathAvoider::GetActorUsesSmartAvoidance(pactor) || !pPlayer->bTravelUseDoor))
        {
            ...
            TESObjectCELL* ptelcell = apMarker->GetParentCell();
            TESWorldSpace* ptelworld = apMarker->GetWorldSpace();
            pactor->SetLocationOnReference(apMarker->GetLocationOnReference());
            ...
            TESObjectREFR::MoveRefToNewSpace(pactor, ptelcell, ptelworld);
        }
        if (pactor == this)
        {
            ExtraFollower* pfollow = m_Extra.GetFollowerExtra();
            if (!pfollow)
                return;
            pactor = pfollow->pActorlist->m_item;
            plist = pfollow->pActorlist->m_pkNext;
        }
        else
        {
            if (!plist)
                return;
            pactor = plist->m_item;
            plist = plist->m_pkNext;
        }
    }
}
```

```cpp
// src/TESShared/TESObjectCELL.cpp:5157-5191 (called from TESObjectREFR::MoveRefToNewSpace:531,558)
    if (!pDataHandler->GetSaveLoad() && !apRef->GetTemporary() && !apRef->GetDisabled())
    {
    NiNode* p3D = (NiNode*)apRef->Get3D();
    if (tes->IsCellLoaded(this, false))
    {
        bool bload = false;
        if (p3D)
        {
            AttachReference3DToQuad(apRef);
            ...
        }
        else
        {
            Actor* pactor = dynamic_cast<Actor*>(apRef);
            if (!pactor || GetAttached() || cCellState == 5)
                bload = true;
            if ((!apRef->IsActor() || !pPlayer->IsSleepingorResting()) && bload)
            {
                if (apRef->IsActor() && (!pSaveLoadGame->GetLoading() || pSaveLoadGame->GetPositioning()))
                    static_cast<Actor*>(apRef)->MovetoHigh();
                pModelLoader->QueueReference(apRef, tes->GetCellPriority(this, 0));
                apRef->AddLight(false);
                return;
            }
        }
```

```cpp
// src/Oblivion/AI/ReferenceProcessList.cpp:351-365 & src/TESShared/BSSimpleList.inl:117-127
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

// BSSimpleList.inl:117-127
template <class T> inline
void BSSimpleList<T>::RemoveHead()
{
    if (m_pkNext)
    {
        BSSimpleList<T>* pkNext = m_pkNext;
        m_pkNext = pkNext->m_pkNext;
        m_item = pkNext->m_item;
        delete pkNext;
    }
    else
        m_item = 0;
}
```

### Block 4: Complete Sink / Caller / Lock Audit Matrix
| Hop Role | Symbol & `file:lines` | Clears / Guards State? | Exact Observation |
|---|---|---|---|
| Caller | `PlayerCharacter::FastTravel` (`PlayerCharacter.cpp:8005`) | `NO` | Calls `g_processManager.MoveActorsToReference(apRef)` after moving player to loaded destination cell (`apMarker`). |
| Loop / Deref | `ProcessLists::MoveActorsToReference` (`ProcessLists.cpp:880-897`) | `NO` | Pre-fetches `plist = plist->m_pkNext` before `MoveActorAndFollowers`; zero restart or cursor tracking on list mutation. |
| Mutator | `Actor::MoveActorAndFollowers` -> `TESObjectREFR::MoveRefToNewSpace` -> `TESObjectCELL::AddReference` (`Actor.cpp:9281`, `TESObjectREFR.cpp:531,558`, `TESObjectCELL.cpp:5185`) | `NO` | Calls `static_cast<Actor*>(apRef)->MovetoHigh()` for any non-3D (`MIDDLE_LOW`/`LOW`/unloaded `MIDDLE_HIGH`) actor or follower moved into a loaded cell. |
| Deallocator | `Actor::MovetoHigh` -> `g_processManager.RemoveReference` -> `ReferenceProcessList::RemoveReference` -> `MobList.RemoveHead()` / `pprev->Remove()` (`Actor.cpp:5895`, `ReferenceProcessList.cpp:353-359`, `BSSimpleList.inl:123`) | `NO` | Removing head deletes `m_pkNext` (exact pre-fetched `plist` on iter 1); removing follower at `plist` deletes `plist` directly. |
| Thread | Main Thread | `N/A` | Single-threaded synchronous re-entrant list mutation. |

### Block 5: Step-by-Step Chronological Trigger Witness (`T0..Tk`)
- **T0:** Player has a follower/escort NPC `A` currently in `MIDDLE_LOW` or `LOW` process (no 3D loaded), sitting at the head of `LowReferenceProcessList` (or `MiddleLowReferenceProcessList`) with at least one more actor `B` at `MobList.m_pkNext` (`Node2`).
- **T1:** Player fast-travels to an exterior/interior marker `apMarker` whose cell is loaded (`PlayerCharacter.cpp:8005` calls `g_processManager.MoveActorsToReference(apMarker)`).
- **T2:** At `i == 3` (`PROCESS_TYPE_LOW`), `MoveActorsToReference` reads `pactor = A` (`ProcessLists.cpp:883`) and pre-fetches `plist = Node2` (line 884).
- **T3:** Line 896 calls `A->MoveActorAndFollowers(apMarker)` -> `MoveRefToNewSpace(A, ptelcell, ptelworld)` -> `apInterior->AddReference(A)`. Because `A` has no 3D (`!p3D`) and `apMarker`'s cell is loaded, `TESObjectCELL.cpp:5185` synchronously calls `A->MovetoHigh()`.
- **T4:** `A->MovetoHigh()` calls `g_processManager.RemoveReference(A, PROCESS_TYPE_LOW)` -> `ReferenceProcessList::RemoveReference` -> `MobList.RemoveHead()`, which shifts `B` into `&MobList` and executes `delete Node2` (`BSSimpleList.inl:123`).
- **T5:** Control returns to `MoveActorsToReference:880`; `while (plist && plist->GetItem())` reads `Node2->m_item` from freed memory -> immediate `0xC0000005` UAF under `--guard-heap 1` (and even if `A` was not head, if `A`'s follower is `B` at `Node2`, `pprev->Remove(B)` deletes `Node2` directly).

### Block 6: Sibling & Ripple-Surface Inventory
- **Horizontal Siblings:**
  - `ProcessLists::MoveFollowersOnToPlayer` (`ProcessLists.cpp:718-731`) uses the same pre-fetch pattern on `PROCESS_TYPE_HIGH` before calling `pactor->MoveActorAndFollowers(pPlayer)` (lower risk because `pactor` already has 3D in `HIGH`, unless a `HIGH` follower lacks 3D or `MoveActorAndFollowers` moves a non-3D `HIGH` follower).
  - `ProcessLists::MoveActorsToJailMarker` (`ProcessLists.cpp:3354-3368`) caches `phead` and resets `plist = phead` when `pactor->GetCurrentProccesType() != i` (and `WaitforPlayerAtJailMarker` does not move followers), mitigating the `i=1..3` case.
- **Sink Call-Site Siblings:** `TESObjectCELL::AddReference` (`TESObjectCELL.cpp:5185`) is also called by `ProcessLists::Update3DAfterResting` (`ProcessLists.cpp:3470`), which explicitly restarts `plist = pheadlist` on line 3472 (`// Adding the reference can change the list, so start over.`)—confirming the exact hazard `MoveActorsToReference` forgot to handle.

### Block 7: Best Counter-Arguments & Open Uncertainties for Stage-3 Review
- `MovetoHigh()` at `TESObjectCELL.cpp:5185` requires `!p3D && tes->IsCellLoaded(this, false) && (GetAttached() || cCellState == 5) && !pPlayer->IsSleepingorResting()`. All four conditions hold during standard `FastTravel` for any `LOW`/`MIDDLE_LOW` follower (or follower of a follower) whose destination cell is the player's newly loaded destination cell.
- Note that if `pactor` is NOT at head AND has no followers in the same list at `plist`, the pre-fetched `plist` survives (removing a non-head node `pactor` deletes `pactor`'s own node, not `pactor->m_pkNext`). The crash deterministically triggers whenever the moving follower is at head (`MobList.RemoveHead()` frees `Node2`) OR has a sub-follower occupying `plist`.

---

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

## EVIDENCE_PACKET: PKT-w81c5pl-03

### Block 1: Header & Deduplication Metadata
- **Packet ID:** `PKT-w81c5pl-03`
- **Merged Stage-1 Leads:** `["w8_1c5_pl-L08"]`
- **Playbook Rule & Axes:** `PB-001`, `PB-002` (`RAW_PTR_LIFETIME`, `TEARDOWN_ORDER`, `SAVELOAD_SYMMETRY`)
- **Primary Location & Symbol:** `src/Oblivion/AI/ProcessLists.cpp:1215-1250, 1949-1966` (`ProcessLists::NullOutActorInCrimeList`, `ProcessLists::NullOutReferenceInCrimeList`)
- **Impact Class:** `UAF_CRASH`
- **`pr_relation`:** `NONE` *(Not touched by PR `#115` or `fork#16`; not tracked in `G-*`/`S-*`.)*

### Block 2: Defect Claim & Violated Engine Invariant
When any `TESObjectREFR` or `Actor` is destroyed, `~TESObjectREFR` (`NullOutReferenceInCrimeList`) and `~Actor` (`NullOutActorInCrimeList`) must remove every `Crime*` in `GlobalCrimeListArray[0..5]` referencing the dying pointer as `pcrimetarget`, `pcriminal`, or witness (`pActorsknowofCrime`). Both functions corrupt their loop control on deletion: (1) `NullOutReferenceInCrimeList` assigns `pHead = plist;` inside a `for` loop whose increment immediately executes `pHead = pHead->m_pkNext;`, skipping the newly promoted head node; (2) `NullOutActorInCrimeList` (active PC 1.2.1 branch) executes `i = 0; break;` inside `for (SInt32 i = 0; i < 6; i++)`, so `i++` jumps directly to `1`, abandoning all remaining `Crime*` entries in `GlobalCrimeListArray[0]` (`CRIME_TYPE_STEAL`). Surviving `Crime*` records retain raw dangling pointers and crash with `0xC0000005` on `save` (`Crime::SaveGame`) or crime queries.

### Block 3: Verbatim Primary & Multi-Hop Code Slices

```cpp
// src/Oblivion/AI/ProcessLists.cpp:1215-1250
void ProcessLists::NullOutActorInCrimeList(Actor* apActor)
{
    for (SInt32 i = 0; i < 6; i++)
    {
        BSSimpleList<Crime*>* plist = GlobalCrimeListArray[i];
        BSSimpleList<Crime*>* pHead = this->GlobalCrimeListArray[i];
        if (!pHead)
            continue;
        while (pHead->m_pkNext || pHead->m_item)
        {
            Crime* pcrime = pHead->m_item;
            if (pcrime)
            {
                if ((TESObjectREFR*)pcrime->GetCriminal() == apActor || pcrime->GetCrimeTarget() == apActor)
                {
                    plist->Remove(pcrime);
                    delete pcrime;
#if OBLIVION_VERSION < OBLIVION_1_2_0214 // 1.0/1.1: rescan the same list
                    plist = this->GlobalCrimeListArray[i];
                    pHead = plist;
#else
                    i = 0;
                    break;
#endif
                }
#if OBLIVION_VERSION < OBLIVION_1_2_0214
                else
#endif
                pcrime->RemoveActorKnowList(apActor);
            }
            pHead = pHead->m_pkNext;
            if (!pHead)
                break;
        }
    }
}
```

```cpp
// src/Oblivion/AI/ProcessLists.cpp:1949-1966
void ProcessLists::NullOutReferenceInCrimeList(TESObjectREFR* apRef)
{
    for (SInt32 i = 0; i < 6; i++)
    {
        BSSimpleList<Crime*>* plist = GlobalCrimeListArray[i];
        for (BSSimpleList<Crime*>* pHead = this->GlobalCrimeListArray[i]; pHead && !pHead->IsEmpty(); pHead = pHead->m_pkNext)
        {
            Crime* pcrime = pHead->m_item;
            if (pcrime && pcrime->GetCrimeTarget() == apRef)
            {
                plist->Remove(pcrime);
                delete pcrime;
                plist = GlobalCrimeListArray[i];
                pHead = plist;
            }
        }
    }
}
```

```cpp
// src/Oblivion/AI/Actor.cpp:11064-11072 & src/TESShared/TESObjectREFR.cpp:3207-3214
        if (!unloading)
        {
            if (pPathBuilder)
                pPathBuilder->RemovePathForActor(this);
            CleanUpOtherMobileObjects(true);
            g_processManager.ReferDestructorNullOut(this);
            SpectatorEventsRunning.RemoveActor(this);
            g_processManager.NullOutActorInCrimeList(this);

// TESObjectREFR.cpp:3207-3214
    if (!GetTemporary())
    {
        CleanUpTraps();
#if OBLIVION_VERSION >= OBLIVION_1_2_0214 // 1.2 addition
        g_processManager.NullOutReferenceInCrimeList(this);
#endif
```

```cpp
// src/Oblivion/AI/AlarmPackage.cpp:334-368 (Crash sink in SaveGame)
void Crime::SaveGame()
{
    ...
    UInt32 icrimetargetID = 0;
    if (pcrimetarget)
        icrimetargetID = this->pcrimetarget->GetFormID();
    pSaveLoadGame->SaveNumericID(&icrimetargetID, 4);
    UInt32 icriminalID = 0;
    if (pcriminal)
        icriminalID = this->pcriminal->GetFormID();
    pSaveLoadGame->SaveNumericID(&icriminalID, 4);
    ...
    for (BSSimpleList<Actor*>* plist = &pActorsknowofCrime; plist; plist = plist->m_pkNext)
    {
        if (plist->IsEmpty())
            break;
        UInt32 iactorID = plist->m_item->GetFormID();
        pSaveLoadGame->SaveNumericID(&iactorID, 4);
        ++icount;
    }
```

### Block 4: Complete Sink / Caller / Lock Audit Matrix
| Hop Role | Symbol & `file:lines` | Clears / Guards State? | Exact Observation |
|---|---|---|---|
| Destructor Caller 1 | `Actor::~Actor` (`Actor.cpp:11071`) | `NO` | Calls `NullOutActorInCrimeList(this)` before `~TESObjectREFR` (which calls `NullOutReferenceInCrimeList(this)`). |
| Destructor Caller 2 | `TESObjectREFR::~TESObjectREFR` (`TESObjectREFR.cpp:3212`) | `NO` | Calls `NullOutReferenceInCrimeList(this)` for every non-temporary destroyed ref/actor. |
| Broken Scrub 1 | `ProcessLists::NullOutActorInCrimeList` (`ProcessLists.cpp:1237-1238`) | `NO` | `i = 0; break;` causes `for (...; i++)` to set `i = 1`, abandoning all remaining crimes in `GlobalCrimeListArray[0]` (`CRIME_TYPE_STEAL`). |
| Broken Scrub 2 | `ProcessLists::NullOutReferenceInCrimeList` (`ProcessLists.cpp:1954-1963`) | `NO` | `pHead = plist;` is immediately followed by `pHead = pHead->m_pkNext;`, skipping the new head node after every deletion. |
| UAF Sink | `ProcessLists::SaveGame` -> `Crime::SaveGame` (`ProcessLists.cpp:1645`, `AlarmPackage.cpp:344-367`) | `NO` | Dereferences surviving `pcrimetarget->GetFormID()`, `pcriminal->GetFormID()`, and `pActorsknowofCrime` `m_item->GetFormID()`. |

### Block 5: Step-by-Step Chronological Trigger Witness (`T0..Tk`)
- **T0:** Two `CRIME_TYPE_STEAL` (`0`) crimes `C1` and `C2` are recorded in `GlobalCrimeListArray[0]` where a dynamic/cell-temp actor `A` (e.g., `PlaceAtMe` NPC or guard witness) is `pcriminal` or `pcrimetarget` in `C1` and `pcriminal`/`pcrimetarget`/witness in `C2` (or two crimes targeting a dynamic ref `R` sit at the head and second node of any `GlobalCrimeListArray[i]`).
- **T1:** `A` (or `R`) is purged (`pcb` / `UnLoadAllTempData` / `DeleteForm`), invoking `Actor::~Actor` -> `NullOutActorInCrimeList(A)` (and `TESObjectREFR::~TESObjectREFR` -> `NullOutReferenceInCrimeList(R)`).
- **T2:** In `NullOutActorInCrimeList(A)`, at `i == 0`, `C1` matches, is removed and deleted, and lines 1237-1238 run `i = 0; break;`. The `for` loop increments `i` to `1`, **never inspecting `C2` in `GlobalCrimeListArray[0]`**. (Even if `A` is `pcrimetarget`, `~TESObjectREFR` -> `NullOutReferenceInCrimeList(A)` runs next; if `C1` and `C2` were consecutive at head, removing `C1` promotes `C2` to head, `pHead = plist` then `pHead = pHead->m_pkNext` skips `C2`! And if `A` is `pcriminal` or in `pActorsknowofCrime`, `NullOutReferenceInCrimeList` does not check `pcriminal` or `pActorsknowofCrime` at all!)
- **T3:** `A` (or `R`) is freed. `C2` remains in `GlobalCrimeListArray[0]` holding dangling `pcriminal`/`pcrimetarget`/witness `Actor*` (`A`).
- **T4:** Player executes `save`; `ProcessLists::SaveGame` -> `Crime::SaveGame` (`AlarmPackage.cpp:344, 348, 367`) calls `->GetFormID()` on freed `A` -> deterministic `0xC0000005` UAF under `--guard-heap 1`.

### Block 6: Sibling & Ripple-Surface Inventory
- **Horizontal Siblings:** `ProcessLists::RemoveAllCrimesforAnActor` (`ProcessLists.cpp:2185-2202`) uses a `while` loop that only advances `pitem = pitem->m_pkNext;` in the `else` branch and resets `pitem = pGlobalCrimeList;` on removal—correctly avoiding both bugs!
- **Sink Call-Site Siblings:** Note also `AlarmPackage::~AlarmPackage` does NOT scrub `GlobalCrimeListArray`, and `Crime` pointers in `AlarmPackage::pCrimeList` are NOT scrubbed by `NullOutActorInCrimeList`/`NullOutReferenceInCrimeList` when `delete pcrime;` executes (`AlarmPackage::RemoveCrime` is not called!) — a secondary `Crime*` UAF hazard if an actor's `AlarmPackage` holds `pcrime`.

### Block 7: Best Counter-Arguments & Open Uncertainties for Stage-3 Review
- For `NullOutActorInCrimeList`, `i == 0` is `TESPackage::CRIME_TYPE_STEAL` (`Package.h:214`). Multiple steal crimes by/against the same actor (or stealing while witnessed by a dynamic actor who also has a steal crime) routinely populate `GlobalCrimeListArray[0]`.
- For `NullOutReferenceInCrimeList`, deleting any `Crime` whose `pcrimetarget == apRef` resets `pHead = plist`, so if the surviving crime is at `GlobalCrimeListArray[i]` head (either because two matching crimes were consecutive at the head, OR because a non-matching head was not deleted and a later matching crime deleted — wait: if a non-head matching crime is deleted, `pHead = plist` + `pHead = pHead->m_pkNext` skips head which was already checked; if the **head** matching crime is deleted, `Remove` shifts node 2 into head, so `pHead = plist` + `pHead = pHead->m_pkNext` **always skips the old node 2**!). Both bugs are 100% mathematically unavoidable on 2 consecutive matching entries at head (`NullOutReferenceInCrimeList`) or any 2 matching/witness entries in `CRIME_TYPE_STEAL` (`NullOutActorInCrimeList`).

---

## EVIDENCE_PACKET: PKT-w81c5pl-04

### Block 1: Header & Deduplication Metadata
- **Packet ID:** `PKT-w81c5pl-04`
- **Merged Stage-1 Leads:** `["w8_1c5_pl-L09"]`
- **Playbook Rule & Axes:** `PB-004`, `PB-006` (`BUFFER_ARITHMETIC`, `MOD_LIMITS`)
- **Primary Location & Symbol:** `src/Oblivion/AI/ProcessLists.cpp:2673-2678, 1429-1456, 2206-2211` (`ProcessLists::IsCrimeinGlobalCrimeList`, `GetCrimeinGlobalCrimeList`, `GetNumberofCrimes`)
- **Impact Class:** `UAF_CRASH` *(Out-of-bounds type-confusion crash)*
- **`pr_relation`:** `NONE` *(Not touched by PR `#115` or `fork#16`; not tracked in `G-*`/`S-*`.)*

### Block 2: Defect Claim & Violated Engine Invariant
`ProcessLists::GlobalCrimeListArray` has length `6` (`CRIME_TYPE_STEAL=0` .. `CRIME_TYPE_STEAL_HORSE=5`; `CRIME_TYPE_COUNT=6`), immediately followed in class layout by `BSSimpleList<NiPointer<BSTempEffect>> GlobalTempEffectList`. Four crime lookup methods check `<= TESPackage::CRIME_TYPE_COUNT` or `<= 6` instead of `< 6` (and `GetCrimeIndex`/`GetCrimeByIndex` omit bounds checks entirely). The script/console command `GetCrimeKnown` (`Script::GetCrimeKnownFunction`) passes an unchecked `SInt16` crime type directly to `IsCrimeinGlobalCrimeList`. Passing `6` reads `GlobalTempEffectList.m_item` (`BSTempEffect*`) as a `BSSimpleList<Crime*>*`, dereferencing the `BSTempEffect` vtable pointer as `Crime*` and its `m_uiRefCount` (e.g., `0x1`) as `m_pkNext`, causing a deterministic 1-command `0xC0000005` crash.

### Block 3: Verbatim Primary & Multi-Hop Code Slices

```cpp
// src/Oblivion/AI/ProcessLists.h:395-396 & src/TESShared/Package.h:211-221
    BSSimpleList<Crime*>* GlobalCrimeListArray[6]; // 28 one per crime type. Name src: OR PDB
    BSSimpleList<NiPointer<BSTempEffect> > GlobalTempEffectList; // 40. Name src: OR PDB

// Package.h:211-221
    enum CRIME_TYPE
    {
        CRIME_TYPE_NONE = -1,
        CRIME_TYPE_STEAL = 0,
        CRIME_TYPE_PICKPOCKET = 1,
        CRIME_TYPE_TRESPASS = 2,
        CRIME_TYPE_ATTACK = 3,
        CRIME_TYPE_MURDER = 4,
        CRIME_TYPE_STEAL_HORSE = 5,
        CRIME_TYPE_COUNT = 6,
    };
```

```cpp
// src/Oblivion/AI/ProcessLists.cpp:2673-2691 (Primary reachable crash site)
bool ProcessLists::IsCrimeinGlobalCrimeList(Actor* apTarget, Actor* apCriminal, Actor* apAwareCrime, TESPackage::CRIME_TYPE aeType, TESForm* apform, SInt32 aiCrimeNumber)
{
    if ((SInt32)aeType > -1 && (SInt32)aeType <= 6)
    {
        BSSimpleList<Crime*>* pGlobalCrimeList = GlobalCrimeListArray[aeType];
        while (pGlobalCrimeList)
        {
            if (!pGlobalCrimeList->GetItem())
                break;
            Crime* pcrime = pGlobalCrimeList->m_item;
            pGlobalCrimeList = pGlobalCrimeList->m_pkNext;
            if (pcrime->GetCrimeType() == aeType && pcrime->GetCriminal() == apCriminal
                && (pcrime->GetCrimeTarget() == (TESObjectREFR*)apTarget || !apTarget)
                && (aiCrimeNumber == -1 || aiCrimeNumber == pcrime->GetCrimeNumber())
                && (!apAwareCrime || pcrime->DoesActorKnowaboutCrime(apAwareCrime)))
                return true;
        }
        return false;
    }
    return false;
}
```

```cpp
// src/Oblivion/AI/ProcessLists.cpp:1429-1467 & 2206-2227 (Sibling off-by-one sites)
Crime* ProcessLists::GetCrimeinGlobalCrimeList(TESPackage::CRIME_TYPE aeType, SInt32 aiCrime)
{
    if ((SInt32)aeType > TESPackage::CRIME_TYPE_NONE && (SInt32)aeType <= TESPackage::CRIME_TYPE_COUNT)
    {
        BSSimpleList<Crime*>* pGlobalCrimeList = GlobalCrimeListArray[aeType];
        ...
    }
    return 0;
}

Crime* ProcessLists::GetCrimeinGlobalCrimeList(Actor* apCriminal, TESObjectREFR* apVictim, TESPackage::CRIME_TYPE aeType)
{
    if (aeType > TESPackage::CRIME_TYPE_NONE && aeType <= TESPackage::CRIME_TYPE_COUNT)
    {
        BSSimpleList<Crime*>* pGlobalCrimeList = GlobalCrimeListArray[aeType];
        ...
    }
    return 0;
}

SInt32 ProcessLists::GetNumberofCrimes(TESPackage::CRIME_TYPE aeType, Actor* apActor)
{
    if (aeType > TESPackage::CRIME_TYPE_NONE && aeType <= TESPackage::CRIME_TYPE_COUNT)
    {
        BSSimpleList<Crime*>* pGlobalCrimeList = GlobalCrimeListArray[aeType];
        ...
    }
    return 0;
}
```

```cpp
// src/TESShared/TESScriptFunctions.cpp:7141-7152, 11422-11426, 11756 & src/TESShared/TESScript.cpp:1778-1785
bool Script::GetCrimeKnownFunction(SCRIPT_FUNCTION_ARGS)
{
    afReturnValue = 0.0;
    SInt32 iCrime = 0;
    Actor* pCriminal = 0;
    Actor* pVictim = 0;
    if (!ParseParameters(apParameters, apCompiledParams, auiOffset, apRefObject,
            apContainer, apScript, apScriptLocals, &iCrime, &pCriminal, &pVictim))
        return false;
    if (g_processManager.IsCrimeinGlobalCrimeList(pVictim, pCriminal, dynamic_cast<Actor*>(apRefObject), (TESPackage::CRIME_TYPE)iCrime, 0, -1))
        afReturnValue = 1.0;
    return true;
}

// TESScript.cpp:1778-1785
            case SCRIPT_PARAM_CRIME_TYPE:
            {
                SInt16 sValue = *(UInt16*)(apCompiledParams + auiOffset);
                auiOffset += 2;
                if (apScript->GetInitialized())
                    *va_arg(args, SInt32*) = sValue;
                break;
            }
```

### Block 4: Complete Sink / Caller / Lock Audit Matrix
| Hop Role | Symbol & `file:lines` | Clears / Guards State? | Exact Observation |
|---|---|---|---|
| Console/Script Entry | `Script::GetCrimeKnownFunction` (`TESScriptFunctions.cpp:7141-7152`) | `NO` | Passes raw parsed `SInt16 iCrime` directly as `(TESPackage::CRIME_TYPE)iCrime` into `IsCrimeinGlobalCrimeList`. |
| Condition Caller | `Script::GetCrimeConditionFunction` (`TESConditionFunctions.cpp:1510-1515`) | `YES` | Properly checks `if (iType > -1 && iType < 6)` before calling `IsCrimeinGlobalCrimeList`. |
| OOB Read & Crash | `ProcessLists::IsCrimeinGlobalCrimeList` (`ProcessLists.cpp:2675-2687`) | `NO` | Allows `aeType == 6`, reading `GlobalTempEffectList.m_item` (`BSTempEffect*`) as `BSSimpleList<Crime*>*`. |
| Sibling OOBs | `GetCrimeinGlobalCrimeList` (`:1431, 1453`), `GetNumberofCrimes` (`:2208`), `GetCrimeIndex` (`:660`), `GetCrimeByIndex` (`:679`) | `NO` | First three check `<= 6`; `GetCrimeIndex`/`GetCrimeByIndex` perform no bounds check at all (taking `char ccrimeType` from `.ess` in `AlarmPackage::LoadGame`). |

### Block 5: Step-by-Step Chronological Trigger Witness (`T0..Tk`)
- **T0:** In any gameplay save or new game, trigger any temporary effect so `g_processManager.GlobalTempEffectList.m_item` holds a non-null `BSTempEffect*` (e.g., swing a weapon at a wall/actor to spawn a decal, or cast any spell).
- **T1:** Execute in console (or any `.esp` script): `player.GetCrimeKnown 6 player player`.
- **T2:** `Script::GetCrimeKnownFunction` parses `iCrime = 6` (`TESScript.cpp:1780`) and calls `g_processManager.IsCrimeinGlobalCrimeList(pPlayer, pPlayer, pPlayer, (TESPackage::CRIME_TYPE)6, 0, -1)`.
- **T3:** `ProcessLists.cpp:2675` evaluates `(SInt32)aeType <= 6` as `true` and reads `GlobalCrimeListArray[6]`, which on x64 is `GlobalTempEffectList.m_item` (the `BSTempEffect*` object pointer).
- **T4:** Iteration 1 loads `pcrime = pGlobalCrimeList->m_item` (offset `+0x00`: the `BSTempEffect` vtable pointer!) and advances `pGlobalCrimeList = pGlobalCrimeList->m_pkNext` (offset `+0x08`: `NiRefObject::m_uiRefCount`, e.g., `1` or `2`).
- **T5:** Iteration 2 evaluates `pGlobalCrimeList->GetItem()` at address `0x0000000000000001` (or `0x2`) -> immediate deterministic `0xC0000005` read AV!

### Block 6: Sibling & Ripple-Surface Inventory
- **Horizontal Siblings:**
  - `ProcessLists::AddtoGlobalCrimeList` (`ProcessLists.cpp:2631`): Correctly checks `>= TESPackage::CRIME_TYPE_COUNT`.
  - `ProcessLists::GetCrimeinGlobalCrimeList` (`ProcessLists.cpp:1431, 1453`), `ProcessLists::GetNumberofCrimes` (`ProcessLists.cpp:2208`): All three have the exact same `<= TESPackage::CRIME_TYPE_COUNT` off-by-one.
  - `ProcessLists::GetCrimeIndex` (`ProcessLists.cpp:660`) and `ProcessLists::GetCrimeByIndex` (`ProcessLists.cpp:679`): Zero bounds checking on `aeType` (unchecked `char` from `.ess` in `AlarmPackage`).
- **Sink Call-Site Siblings:** `Script::GetCrimeConditionFunction` (`TESConditionFunctions.cpp:1510`) correctly guards `iType < 6`.

### Block 7: Best Counter-Arguments & Open Uncertainties for Stage-3 Review
- Verify whether `ScriptCompiler::StandardCompile` rejects literal `6` for `SCRIPT_PARAM_CRIME_TYPE` at compile time in console mode (if the console compiler validates `< 6`, a precompiled `.esp` or OBSE script or `SCRIPT_PARAM_CRIME_TYPE` accepting integer literals `0..6` still passes `6` to `ParseParameters`). Even if console rejects `6`, `.esp` bytecode stores an unchecked `SInt16` (`TESScript.cpp:1780`), and `GetCrimeByIndex` takes an unchecked byte from `.ess`.

---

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

## EVIDENCE_PACKET: PKT-w81c5pl-06

### Block 1: Header & Deduplication Metadata
- **Packet ID:** `PKT-w81c5pl-06`
- **Merged Stage-1 Leads:** `["w8_1c5_pl-L11"]`
- **Playbook Rule & Axes:** `PB-009` (`ITERATOR_INVALIDATION`, `RAW_PTR_LIFETIME`)
- **Primary Location & Symbol:** `src/Oblivion/AI/ProcessLists.cpp:3832-3959` (`ProcessLists::UpdateHighList`) & `src/Oblivion/AI/ReferenceProcessList.cpp:325-366` (`ReferenceProcessList::RemoveReference`)
- **Impact Class:** `UAF_CRASH` *(plus `INFINITE_LOOP_HANG`)*
- **`pr_relation`:** `NONE` *(Not touched by PR `#115` or `fork#16`; not tracked in `G-*`/`S-*`.)*

### Block 2: Defect Claim & Violated Engine Invariant
`ProcessLists::UpdateHighList` iterates `HighReferenceProcessList` using member cursors `pmoblist` and `pprevmoblist` across re-entrant `Process()`, `EvaluateDetection()`, and follower `Process()` calls. When `HighReferenceProcessList` holds `>= 3` actors (`A -> B -> C`) and head actor `A` is removed during `B`'s tick (`pmoblist == Node2`), `ReferenceProcessList::RemoveReference(A)` checks `MobList.ItemsInList() == 2` (false for `>= 3`) and `apActor == pmoblist->GetItem()` (false: `A != B`), then calls `MobList.RemoveHead()`, which shifts `B` into `&MobList` and **frees `Node2` (`pmoblist`)**. Returning to `UpdateHighList:3956`, `pmoblist = pmoblist->m_pkNext` dereferences the freed node (`0xC0000005` UAF). Additionally, `UpdateHighList:3844-3845` executes `continue` without advancing `pmoblist` when `!pActor` or `IsStillLoading()` (form flag bit 21, `0x200000`), causing an infinite loop hang.

### Block 3: Verbatim Primary & Multi-Hop Code Slices

```cpp
// src/Oblivion/AI/ProcessLists.cpp:3832-3959 (selected verbatim regions — loop head, re-entrant calls, loop tail)
void ProcessLists::UpdateHighList(float afDelta, bool abSleeping)
{
    HighProcess::bWanderStarted = 0;
    pmoblist = GetReferenceProcessList(PROCESS_TYPE_HIGH)->GetHead();
    float fnumber = 0.0f;
    SInt32 iCount = pmoblist->ItemsInList();
    iNumberHighActors = iCount;
    while (pmoblist)
    {
        if (pmoblist->IsEmpty())
            break;
        Actor* pActor = (Actor*)pmoblist->m_item;
        if (!pActor || ((UInt8)(pActor->GetFormFlags() >> 21) & 1))
            continue;
        if (!((UInt8)(pActor->GetFormFlags() >> 5) & 1) && !((UInt8)(pActor->GetFormFlags() >> 11) & 1) && pActor->GetCurrentAIProcess()
            && !pActor->GetCurrentProccesType())
        {
            ...
            if (bFollowers)
                pActor->Process(afDelta);
            ...
            if (pActor->GetCurrentProccesType())
                pmoblist = 0;
            if (pActor->GetObjectReference() && !pActor->GetCurrentProccesType() && pActor->IsActor() && pActor != pPlayer
                && !pSaveLoadGame->GetLoading())
            {
                if (pActor->GetDetectionTimer() < 0.0f && pActor->GetLifeState() != ACTOR_LIFE_STATE_UNCONSCIOUS && !pActor->IsDead(false))
                {
                    pActor->EvaluateDetection(fnumber);
                    ...
                }
                ...
            }
            ...
            // Follower loop (lines 3897-3944): calls pact->Process(time) at line 3924
        }
        if (!pmoblist)
        {
            pmoblist = pprevmoblist;
            if (!pmoblist)
                pmoblist = HighReferenceProcessList.GetHead();
        }
        else
            pprevmoblist = pmoblist;
        if (pmoblist)
        {
            pprevmoblist = pmoblist;
            pmoblist = pmoblist->m_pkNext;
        }
    }
    DisableExcessDeadActors(appTimer.GetSeconds());
}
```

```cpp
// src/Oblivion/AI/ProcessLists.cpp:2718-2729 & src/Oblivion/AI/ReferenceProcessList.cpp:325-367
void ProcessLists::RemoveReference(MobileObject* apActor, PROCESS_TYPE aWhichList)
{
    Interface::GetTargetREFR();
    ReferenceProcessList* pList = GetReferenceProcessList((PROCESS_TYPE)aWhichList);
    ReferenceProcessList* pHigh = &HighReferenceProcessList;
    if (pprevmoblist && (Actor*)apActor == pprevmoblist->m_item)
        pprevmoblist = 0;
    if (pmoblist && (Actor*)apActor == pmoblist->m_item)
        pmoblist = 0;
    if (pList)
        pList->RemoveReference((Actor*)apActor, 0);
}

// ReferenceProcessList.cpp:325-367
bool ReferenceProcessList::RemoveReference(MobileObject* apActor, BSSimpleList<MobileObject*>* apStartSearch)
{
    bool bResult = false;
    BSSimpleList<MobileObject*>* plist = &MobList;
    BSSimpleList<MobileObject*>* pprev = 0;
    ReferenceProcessList* pHigh = &g_processManager.HighReferenceProcessList;
    if ((this == pHigh && MobList.ItemsInList() == 2) || (g_processManager.pprevmoblist && apActor == g_processManager.pprevmoblist->GetItem()))
        g_processManager.pprevmoblist = 0;
    if (g_processManager.pmoblist && apActor == g_processManager.pmoblist->GetItem())
        g_processManager.pmoblist = 0;
    if (apStartSearch)
        plist = apStartSearch;
    MobileObject*pitem = 0;
    while (plist)
    {
        if (plist->IsEmpty())
            break;
        pitem = (Actor*)plist->m_item;
        if (pitem == apActor)
            break;
        pprev = plist;
        plist = plist->m_pkNext;
    }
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

```cpp
// src/TESShared/BSSimpleList.inl:117-127
template <class T> inline
void BSSimpleList<T>::RemoveHead()
{
    if (m_pkNext)
    {
        BSSimpleList<T>* pkNext = m_pkNext;
        m_pkNext = pkNext->m_pkNext;
        m_item = pkNext->m_item;
        delete pkNext;
    }
    else
        m_item = 0;
}
```

```cpp
// src/TESShared/TESForm.h:331, 352 (Flag bit 21 = IsStillLoading)
    void SetStillLoading(bool abSet) { if (abSet) iFormFlags |= 0x200000; else iFormFlags &= ~0x200000; }
    bool IsStillLoading() { return (iFormFlags & 0x200000) ? true : false; }
```

### Block 4: Complete Sink / Caller / Lock Audit Matrix
| Hop Role | Symbol & `file:lines` | Clears / Guards State? | Exact Observation |
|---|---|---|---|
| Loop / Deref | `ProcessLists::UpdateHighList` (`ProcessLists.cpp:3844-3845, 3946-3957`) | `NO` | Advances `pmoblist` only at loop end (`continue` at :3845 hangs); reads `pmoblist->m_pkNext` at :3956 after re-entrant ticks. |
| Cursor Scrub | `ProcessLists::RemoveReference` (`:2722-2725`) & `ReferenceProcessList::RemoveReference` (`:331-334`) | `PARTIAL` | Only zeroes `pprevmoblist` on `ItemsInList() == 2` or `apActor == pprevmoblist->m_item`, and `pmoblist` on `apActor == pmoblist->m_item`; never checks if `MobList.RemoveHead()` is about to free `MobList.m_pkNext` while `pmoblist == MobList.m_pkNext` or `pprevmoblist == MobList.m_pkNext`. |
| Deallocator | `BSSimpleList::RemoveHead` (`BSSimpleList.inl:117-126`) | `NO` | Always executes `delete pkNext` (`MobList.m_pkNext`) whenever the head item of a `>= 2`-element list is removed. |
| Flag 21 Writers | `Actor::Actor` (`Actor.cpp:771, 822`), `ArrowProjectile` (`:1486`), `MagicProjectile` (`:49`), `TESSaveLoadGame` (`:866, 6012, 6067`) | `NO` | Sets `0x200000` (`IsStillLoading`); if a projectile or newly created actor enters `HighReferenceProcessList` with bit 21 still set, `:3844-3845` spins forever. |

### Block 5: Step-by-Step Chronological Trigger Witness (`T0..Tk`)
- **T0:** `HighReferenceProcessList` contains `>= 3` actors/mobile objects: `&MobList (A) -> Node2 (B) -> Node3 (C)`.
- **T1:** `UpdateHighList` finishes `A` (`pprevmoblist = &MobList`, `pmoblist = Node2`).
- **T2:** Iteration 2 processes `B` (`pmoblist == Node2`). Inside `B->Process(afDelta)` (e.g., `B` kills/dispels a summoned head actor `A`, or `B`'s combat/magic/AI package calls `Disable`/`MoveTo`/removes `A` from `HIGH`), `g_processManager.RemoveReference(A, PROCESS_TYPE_HIGH)` executes.
- **T3:** In `ReferenceProcessList::RemoveReference(A)`: `MobList.ItemsInList()` is `3` (`!= 2`); `A == pprevmoblist->GetItem()` clears `pprevmoblist = 0`, **but `A != pmoblist->GetItem()` (`B`), leaving `pmoblist == Node2`**.
- **T4:** Because `pprev == 0`, `MobList.RemoveHead()` shifts `B` into `&MobList` and executes **`delete Node2`** (`BSSimpleList.inl:123`).
- **T5:** `B->Process()` returns to `UpdateHighList:3953` (`pmoblist` is non-null `Node2`) -> line 3956 executes `pmoblist = pmoblist->m_pkNext;` reading freed `Node2` -> immediate `0xC0000005` UAF under `--guard-heap 1`!
- *(Secondary witness — `pprevmoblist` UAF)*: During `C`'s tick (`pprevmoblist == Node2`, `pmoblist == Node3`), removing head `A` frees `Node2` while leaving `pprevmoblist == Node2` non-null; if `C` then leaves `HIGH` (`pmoblist = 0`), line 3948 sets `pmoblist = pprevmoblist` (`Node2`) and line 3956 faults on `Node2->m_pkNext`.

### Block 6: Sibling & Ripple-Surface Inventory
- **Horizontal Siblings:**
  - `ProcessLists::UpdateLowList` (`:283`), `UpdateMiddleLowList` (`:383`), `UpdateMiddleHighList` (`:480`): all three advance `pNode = pNode->m_pkNext` *before* checking `bFlag21`, avoiding the infinite loop (but suffer their own `PB-009` pre-fetch bug in `PKT-w81c5pl-07`).
  - `ProcessLists::SkipHighListFadeIn` (`ProcessLists.cpp:1405-1414`) also mutates member `pmoblist`, without resetting `pprevmoblist`.
- **Sink Call-Site Siblings:** Notice `ReferenceProcessList.cpp:331`'s vanilla `MobList.ItemsInList() == 2` special-case is direct forensic proof that Bethesda saw this exact `RemoveHead()` crash on a 2-element list and wrote an incomplete patch that fails for `>= 3` elements and never guarded `pmoblist == MobList.GetNext()`.

### Block 7: Best Counter-Arguments & Open Uncertainties for Stage-3 Review
- **Refuted Stage-1 Sub-claim:** Stage-1 L11 also claimed `pExtra->RemoveFollower(pDrop->m_item)` (line 3935) could free `pfollow` before `pfollow->pActorlist->IsEmpty()` (line 3942). Stage-2 verified `ExtraDataList::RemoveFollower` (`ExtraDataList.cpp:5757-5765`) only calls `pextra->pActorlist->Remove(apActor)` and does **not** free `ExtraFollower` (only `RemoveFollowerExtra()` at line 3943 frees it). That sub-claim is **FALSE** and excluded from this packet.
- For Defect 2 (`bFlag21` hang): normally `TESDataHandler.cpp:1769` clears `SetStillLoading(false)` before normal frames, and newly constructed actors enter `LOW` (`Actor.cpp:773`), but `ArrowProjectile` (`Actor.cpp:15062`, `ArrowProjectile.cpp:1486`) and `MagicProjectile` (`MagicProjectile.cpp:49`) set `SetStillLoading(true)` on load/spawn and reside in `HighReferenceProcessList`; any path leaving `IsStillLoading()` set on a `HighReferenceProcessList` element hangs `UpdateHighList` permanently.
- Defect 1 (`RemoveHead()` freeing `pmoblist` / `pprevmoblist` with `>= 3` actors in `HIGH`) is 100% ironclad.

---

## EVIDENCE_PACKET: PKT-w81c5pl-07

### Block 1: Header & Deduplication Metadata
- **Packet ID:** `PKT-w81c5pl-07`
- **Merged Stage-1 Leads:** `["w8_1c5_pl-L12"]`
- **Playbook Rule & Axes:** `PB-009` (`ITERATOR_INVALIDATION`, `RAW_PTR_LIFETIME`)
- **Primary Location & Symbol:** `src/Oblivion/AI/ProcessLists.cpp:275-353, 367-456, 471-550` (`ProcessLists::UpdateLowList`, `UpdateMiddleLowList`, `UpdateMiddleHighList`)
- **Impact Class:** `UAF_CRASH`
- **`pr_relation`:** `OVERLAPS_OPEN_PR(gnarlyman/viblivion#16)_STILL_PRESENT` *(`fork#16` inserts `VIBLIVION_PREFETCH` hints at `UpdateLowList:284-301` right after `pNode = pNode->m_pkNext`, leaving the pre-fetch UAF and `bContinue` latch completely unfixed.)*

### Block 2: Defect Claim & Violated Engine Invariant
All three lower process-list update loops (`UpdateLowList`, `UpdateMiddleLowList`, `UpdateMiddleHighList`) pre-fetch `pNode = pNode->m_pkNext` before executing `pActor->Process(afDelta)` and `pActor->RunScript()`, which can synchronously remove or promote/demote any actor in the same list via `ReferenceProcessList::RemoveReference`. Their sole mutation guard (`if (bContinue)`) only checks whether the list head changed, and permanently latches `bContinue = false` on the very first iteration where the head is unchanged. Any subsequent removal of the pre-fetched `pNode` (either directly via `pprev->Remove(nextActor)` or via `MobList.RemoveHead()` when `pNode` is node 2) leaves `pNode` dangling and causes an immediate `0xC0000005` UAF at `pNode->IsEmpty()` on the next loop pass.

### Block 3: Verbatim Primary & Multi-Hop Code Slices

```cpp
// src/Oblivion/AI/ProcessLists.cpp:275-354 (UpdateLowList)
void ProcessLists::UpdateLowList(float afDelta, bool abSleeping)
{
    ReferenceProcessList* pLowList = GetReferenceProcessList(PROCESS_TYPE_LOW);
    BSSimpleList<MobileObject*>* pNode = pLowList->GetHead();
    Actor* pActor = (Actor*)pNode->m_item;
    BSSimpleList<Actor*>* pRemove = new BSSimpleList<Actor*>;
    if (pActor)
    {
        bool bContinue = true;
        do
        {
            if (pNode->IsEmpty())
                break;
            pActor = (Actor*)pNode->m_item;
            pNode = pNode->m_pkNext;
            ...
            else
            {
                float flastprocesstime = pActor->GetLastTimeProcessed();
                float fhour = appCalendar.GetHour();
                if (flastprocesstime == -1.0f)
                    pActor->InitLastTimeProcessed();
                else if (fhour - flastprocesstime >= 1.0f || flastprocesstime > fhour || afDelta != 0.0f)
                {
                    pActor->Process(afDelta);
                    if (Script::GetProcessScripts())
                        pActor->RunScript();
                    if (pActor->IsActor() && pActor->GetLifeState() == ACTOR_LIFE_STATE_DYING)
                    {
                        pLowList->RemoveReference(pActor, 0);
                        pLowList->AddReference(pActor, true, false, 0);
                        pNode = 0;
                        bContinue = false;
                    }
                    if (pActor->GetCurrentProccesType() != PROCESS_TYPE_LOW)
                        pNode = 0;
                }
            }
            if (bContinue)
            {
                if (pLowList->GetHead() && (pLowList->GetHead()->IsEmpty() || pLowList->GetHead()->m_item != pActor || pLowList->GetHead()->m_pkNext != pNode))
                    pNode = pLowList->GetHead();
                else
                    bContinue = false;
            }
        } while (pNode);
```

```cpp
// src/Oblivion/AI/ProcessLists.cpp:449-456 (UpdateMiddleLowList) & 543-550 (UpdateMiddleHighList)
        if (bContinue)
        {
            if (pList->GetHead() && (pList->GetHead()->IsEmpty() || pList->GetHead()->m_item != pActor || pList->GetHead()->m_pkNext != plowListOfMobileObjects))
                plowListOfMobileObjects = pList->GetHead();
            else
                bContinue = false;
        }
    } while (plowListOfMobileObjects);

// UpdateMiddleHighList:543-550
            if (bContinue)
            {
                if (pList->GetHead() && (pList->GetHead()->IsEmpty() || pList->GetHead()->m_item != pActor || pList->GetHead()->m_pkNext != pNode))
                    pNode = pList->GetHead();
                else
                    bContinue = false;
            }
        } while (pNode);
```

```cpp
// src/TESShared/TESObjectREFR.cpp:6054-6075 & src/Oblivion/AI/ReferenceProcessList.cpp:351-361
// Any script calling `otherActor.Disable` or `otherActor.MoveTo player` synchronously mutates ProcessLists:
// - `MoveTo` -> TESObjectREFR::MoveRefToNewSpace -> TESObjectCELL::AddReference -> MovetoHigh() -> RemoveReference
// - `otherActor.Disable` / `ChangeProcessLevel` -> RemoveReference -> pprev->Remove(otherActor) -> delete pkSecond
```

### Block 4: Complete Sink / Caller / Lock Audit Matrix
| Hop Role | Symbol & `file:lines` | Clears / Guards State? | Exact Observation |
|---|---|---|---|
| Loops | `UpdateLowList` (`:280-353`), `UpdateMiddleLowList` (`:380-456`), `UpdateMiddleHighList` (`:477-550`) | `NO` | Pre-fetch `pNode = pNode->m_pkNext`; `bContinue` latches `false` after iter 1; even when `true`, only checks head node, never non-head `pNode`. |
| Re-entrant Callbacks | `pActor->Process(afDelta)` & `pActor->RunScript()` (`:331-333, 431-434, 527-529`) | `NO` | Object scripts on LOW/MIDDLE_LOW/MIDDLE_HIGH actors can invoke `MoveTo` (loaded cell -> `MovetoHigh()`), `Disable`, `Enable`, `Kill`, or `Resurrect` on any other actor (including `pNode->m_item` or head). |
| Deallocator | `ReferenceProcessList::RemoveReference` (`ReferenceProcessList.cpp:353-359`) | `NO` | Frees `pNode` via `pprev->Remove(nextActor)` (`delete pkSecond`) or `MobList.RemoveHead()` (`delete pkNext`). |

### Block 5: Step-by-Step Chronological Trigger Witness (`T0..Tk`)
- **T0:** `LowReferenceProcessList` (or `MiddleLow`/`MiddleHigh`) holds `[Head(A) -> Node2(B) -> Node3(C)]`. Actor `B` carries a vanilla/mod object script (executed via `pActor->RunScript()`).
- **T1:** Iteration 1 processes `A` (`pNode = Node2`). Head is unchanged -> `bContinue` latches **`false`** permanently (`ProcessLists.cpp:351`).
- **T2:** Iteration 2 loads `pActor = B` and pre-fetches `pNode = Node3 (C)`.
- **T3:** `B->RunScript()` runs `C.MoveTo player` (moving `C` into the player's loaded cell -> `TESObjectCELL::AddReference` -> `C->MovetoHigh()` -> `g_processManager.RemoveReference(C, PROCESS_TYPE_LOW)`).
- **T4:** `ReferenceProcessList::RemoveReference(C)` calls `pprev->Remove(C)` -> `delete Node3`.
- **T5:** `bContinue` is `false` (and even if `true`, head `A` didn't change). Loop repeats `while (pNode)` -> `if (pNode->IsEmpty())` (`ProcessLists.cpp:280`) reads freed `Node3` -> immediate `0xC0000005` UAF under `--guard-heap 1`.

### Block 6: Sibling & Ripple-Surface Inventory
- **Horizontal Siblings:** All three lower list loops (`UpdateLowList`, `UpdateMiddleLowList`, `UpdateMiddleHighList`) share the identical broken pattern; `UpdateHighList` uses `pmoblist`/`pprevmoblist` (covered separately in `PKT-w81c5pl-06`).
- **Sink Call-Site Siblings:** `TESObjectCELL::RunScripts` had the exact same pre-fetched `BSSimpleList` UAF tracked under `S-102`.

### Block 7: Best Counter-Arguments & Open Uncertainties for Stage-3 Review
- Notice why `bContinue` was written: on iteration 1 (`pActor` is head), `pLowList->GetHead()->m_item != pActor || pLowList->GetHead()->m_pkNext != pNode` only makes sense while `pActor` IS the head node; once advancing to node 2, `GetHead()->m_item` is ALWAYS `!= pActor`, which is why the author set `bContinue = false` after iteration 1! That confirms **zero** mutation protection exists for iterations `2..N` (nor for non-head node removals on iteration 1).
- Reachability requires an actor in `LOW`/`MIDDLE_LOW`/`MIDDLE_HIGH` whose `Process()` or `RunScript()` triggers `RemoveReference` on the immediately adjacent actor `pNode->m_item` (or head while `pNode` is node 2)—realistic for quest/mod scripts calling `MoveTo` on companion/quest NPCs in the same list.

---

## EVIDENCE_PACKET: PKT-w81c5pl-08

### Block 1: Header & Deduplication Metadata
- **Packet ID:** `PKT-w81c5pl-08`
- **Merged Stage-1 Leads:** `["w8_1c5_pl-L14"]`
- **Playbook Rule & Axes:** `PB-004` (`BUFFER_ARITHMETIC`)
- **Primary Location & Symbol:** `src/Oblivion/AI/ProcessLists.cpp:906, 938, 946` (`ProcessLists::PrintLists`)
- **Impact Class:** `HEAP_STACK_OVERFLOW`
- **`pr_relation`:** `NONE` *(Sibling class to confirmed `G-174` (`S-51`) and `G-188` (`S-130`), distinct file/symbol/console command; not touched by PR `#115` or `fork#16`.)*

### Block 2: Defect Claim & Violated Engine Invariant
Formatting dynamic `TESFullName` strings into fixed-size stack buffers must bound output length (`snprintf` / width clamp). `ProcessLists::PrintLists(true)` declares `char acBuffer[300]` and executes unbounded `sprintf(acBuffer, "%s detects the player ", pActor->GetFullName())` at lines 938 and 946. Reachable directly via console command `ShowWhoDetectsPlayer` (`swdp`), any actor detecting or in combat with the player whose full name is `>= 280` bytes (via `.esp` `FULL` subrecord or OBSE `SetActorFullName`/`SetName`) overflows `acBuffer[300]` (`280 + 20 + 1 = 301 > 300`) and deterministically crashes with `/GS` stack cookie violation (`0xC0000409`).

### Block 3: Verbatim Primary & Multi-Hop Code Slices

```cpp
// src/Oblivion/AI/ProcessLists.cpp:904-953
void ProcessLists::PrintLists(bool bdetection)
{
    char acBuffer[300];
    for (SInt32 i = 0; i < 4; i++)
    {
        ReferenceProcessList* pList;
        if (i == 0)
            pList = GetReferenceProcessList(PROCESS_TYPE_HIGH);
        else if (i == 1)
            pList = GetReferenceProcessList(PROCESS_TYPE_MIDDLE_HIGH);
        else if (i == 2)
            pList = GetReferenceProcessList(PROCESS_TYPE_MIDDLE_LOW);
        else
            pList = GetReferenceProcessList(PROCESS_TYPE_LOW);
        BSSimpleList<MobileObject*>* pNode = pList->GetHead();
        while (pNode && pNode->m_item)
        {
            Actor* pActor = 0;
            if (pNode->m_item->IsActor())
                pActor = (Actor*)pNode->m_item;
            pNode = pNode->m_pkNext;
            if (!pActor)
                continue;
            if (bdetection)
            {
                if (pActor->GetCurrentAIProcess())
                {
                    TESPackage* pPackage = pActor->GetCurrentAIProcess()->pCurrentPackage;
                    bool bInCombat = pActor->IsInCombat(true);
                    if ((bInCombat && pActor->GetCombatController()
                        && pActor->GetCombatController()->IsActoraCombatTarget(pPlayer))
                        || (((bInCombat && pPackage && pPackage->GetPackType() == 0xD) || (!bInCombat && pActor->IsAlarmed()))
                        && (Actor*)pActor->GetCurrentAIProcess()->GetTarget() == pPlayer))
                    {
                        sprintf(acBuffer, "%s detects the player ", pActor->GetFullName());
                        Interface::PrintLine(acBuffer);
                        continue;
                    }
                }
                if (pActor->GetDetectionLevelValue(pPlayer) >= 3 && !pActor->IsDead(false)
                    && !pActor->GetDisabled() && !pActor->GetDelete())
                {
                    sprintf(acBuffer, "%s detects the player ", pActor->GetFullName());
                    Interface::PrintLine(acBuffer);
                }
            }
            else
                SendInitFlowMessage("%s %s% i", pActor->GetFormEditorID(), "is in List", i);
        }
    }
}
```

```cpp
// src/TESShared/TESScriptFunctions.cpp:4542-4547 & 12135
bool Script::ShowWhoDetectsPlayer(SCRIPT_FUNCTION_ARGS)
{
    g_processManager.PrintLists(true);
    Interface::PrintLine("Detection list printed");
    return true;
}

// TESScriptFunctions.cpp:12135
    { "ShowWhoDetectsPlayer", "SWDP", (SCRIPT_OUTPUT)(0x16C + CONSOLE_OP_SHIFT), " Show who detects the player", false, 0, 0, 0, &Script::ShowWhoDetectsPlayer, &ScriptCompiler::StandardCompile, 0, false, false },
```

### Block 4: Complete Sink / Caller / Lock Audit Matrix
| Hop Role | Symbol & `file:lines` | Clears / Guards State? | Exact Observation |
|---|---|---|---|
| Console Entry | `Script::ShowWhoDetectsPlayer` (`TESScriptFunctions.cpp:4542-4547, 12135`) | `NO` | Directly callable via console `swdp` / `ShowWhoDetectsPlayer`. |
| Overflow Sink | `ProcessLists::PrintLists` (`ProcessLists.cpp:906, 938, 946`) | `NO` | Unbounded `sprintf` into `char acBuffer[300]` (`"%s detects the player "` = 20 chars + NUL). |
| Input Source | `.esp` `FULL` subrecord / `SetActorFullName` / OBSE `SetName` | `NO` | `TESFullName` stores arbitrary-length `BSStringT<char>` (already confirmed >200 bytes in `G-188`). |

### Block 5: Step-by-Step Chronological Trigger Witness (`T0..Tk`)
- **T0:** Load a minimal `.esp` defining an NPC with a 350-byte `FULL` name (or rename a nearby visible NPC via OBSE `SetName` / `SetActorFullName` to a 350-char string).
- **T1:** Stand in front of that NPC so `pActor->GetDetectionLevelValue(pPlayer) >= 3` (or start combat with them).
- **T2:** Run console command `swdp` (`ShowWhoDetectsPlayer`).
- **T3:** `ProcessLists::PrintLists(true)` executes `sprintf(acBuffer, "%s detects the player ", pActor->GetFullName())` (`ProcessLists.cpp:946` or `:938`), writing `371` bytes into `char acBuffer[300]`, overwriting the stack frame / security cookie -> deterministic `0xC0000409` `/GS` crash on function return.

### Block 6: Sibling & Ripple-Surface Inventory
- **Horizontal Siblings:** Identical unbounded `sprintf` stack overflows on `GetFullName()` already confirmed in `G-174` (`Main::DisplayDebugText`, `char[200]`) and `G-188` (`PrintActorInfo`, `char[200]`), plus `S-146` (`PlayerCharacter.cpp`).
- **Sink Call-Site Siblings:** `ProcessLists::PrintLists(false)` (`ProcessLists.cpp:950`) passes `%s` to `SendInitFlowMessage` (which uses a separate varargs formatter).

### Block 7: Best Counter-Arguments & Open Uncertainties for Stage-3 Review
- Requires either a modded `.esp` `FULL` name or OBSE `SetName` / `SetActorFullName` producing a `>= 280`-byte actor name AND invoking console command `swdp` (`ShowWhoDetectsPlayer`). Identical threat model and repro class to confirmed `G-174` and `G-188` (`MEDIUM`/`HIGH` severity).

---

## EVIDENCE_PACKET: PKT-w81c5pl-09

### Block 1: Header & Deduplication Metadata
- **Packet ID:** `PKT-w81c5pl-09`
- **Merged Stage-1 Leads:** `["w8_1c5_pl-L04"]` *(related ripple `RIP-236`)*
- **Playbook Rule & Axes:** `PB-001`, `PB-002` (`RAW_PTR_LIFETIME`, `TEARDOWN_ORDER`)
- **Primary Location & Symbol:** `src/Oblivion/AI/ProcessLists.cpp:800-855` (`ProcessLists::NullOutActorsPackage`)
- **Impact Class:** `UAF_CRASH`
- **`pr_relation`:** `NONE` *(Sibling to `S-108` (`RIP-236`), which tracks `ReferDestructorNullOut` / `~TESObjectREFR` leaving `ExtraPackage::pTarg` and `ExtraFollower` dangling; this packet covers a distinct pointee (`TESPackage*` in `ExtraPackage::pPack`) and distinct teardown sink (`~TESPackage` / `~AlarmPackage` -> `NullOutActorsPackage`).)*

### Block 2: Defect Claim & Violated Engine Invariant
Whenever a `TESPackage*` (or `AlarmPackage*`) is destroyed, `ProcessLists::NullOutActorsPackage(this)` must scrub every actor's `pCurrentPackage`, `pRunOncePackage`, and `ExtraPackage::pPack` referencing `apPackage`. However, `NullOutActorsPackage` scans exclusively the four active process lists (`i = 0..3`), omitting `TempShouldMoveList` (`i = 4`), `pPlayer` (if ever outside `HIGH`), and all disabled/unloaded/processless persistent actors. Any disabled or processless actor whose `ExtraPackage::pPack` holds a deleted dynamic/created `TESPackage*` retains a dangling pointer that crashes on `save` (`ExtraDataList::SaveGame`) or upon re-enabling (`Actor.cpp:7972`).

### Block 3: Verbatim Primary & Multi-Hop Code Slices

```cpp
// src/Oblivion/AI/ProcessLists.cpp:800-855
void ProcessLists::NullOutActorsPackage(TESPackage* apPackage)
{
    for (SInt32 i = 0; i < 4; i++)
    {
        BSSimpleList<MobileObject*>* plist;
        if (i == 0)
            plist = GetReferenceProcessList(PROCESS_TYPE_HIGH)->GetHead();
        else if (i == 1)
            plist = GetReferenceProcessList(PROCESS_TYPE_MIDDLE_HIGH)->GetHead();
        else if (i == 2)
            plist = GetReferenceProcessList(PROCESS_TYPE_MIDDLE_LOW)->GetHead();
        else
            plist = GetReferenceProcessList(PROCESS_TYPE_LOW)->GetHead();
        while (plist)
        {
            if (plist->IsEmpty())
                break;
            Actor* pactor = 0;
            if (plist->m_item->IsActor())
                pactor = (Actor*)plist->m_item;
            BSSimpleList<Actor*>* ptemp = 0;
            while (pactor)
            {
                TESPackage* pPackageRunning = 0;
                if (pactor->GetCurrentAIProcess())
                    pPackageRunning = pactor->GetCurrentAIProcess()->GetPackageThatIsRunning();
                if (pactor->GetCurrentAIProcess() && pPackageRunning != pactor->GetCurrentAIProcess()->pCurrentPackage)
                {
                    MiddleHighProcess* pProcess = 0;
                    PROCESS_TYPE eLevel = pactor->GetCurrentAIProcess()->GetProcessLevel();
                    if (eLevel >= PROCESS_TYPE_HIGH && eLevel <= PROCESS_TYPE_MIDDLE_HIGH)
                        pProcess = (MiddleHighProcess*)pactor->GetCurrentAIProcess();
                    if (pPackageRunning == apPackage && pProcess)
                        pProcess->pRunOncePackage = 0;
                }
                if (pactor->GetCurrentAIProcess() && pactor->GetCurrentAIProcess()->pCurrentPackage == apPackage)
                {
                    pactor->GetCurrentAIProcess()->pCurrentPackage = 0;
                    if (apPackage->IsInterruptPackage())
                        pactor->RemoveChange(CHANGE_ACTOR_NONSAVED_PACKAGE | CHANGE_ACTOR_INTERRUPT_PACKAGE);
                    if (!pSaveLoadGame->GetLoading())
                        pactor->GetCurrentAIProcess()->CheckforNewPackage(pactor, 1);
                }
                if (pactor->GetExtra()->GetPackageExtra() == apPackage)
                    pactor->GetExtra()->SetPackageExtra(0, 0, 0, 0, 0);
                if (!ptemp || !ptemp->GetItem())
                    break;
                pactor = 0;
                if (ptemp->m_item->IsActor())
                    pactor = ptemp->m_item;
                ptemp = ptemp->m_pkNext;
            }
            plist = plist->m_pkNext;
        }
    }
}
```

```cpp
// src/TESShared/Package.cpp:339-346 & src/Oblivion/AI/AlarmPackage.cpp:532-542
TESPackage::~TESPackage()
{
    bool closing = pDataHandler->GetClearingData();
    if (!closing)
        g_processManager.NullOutActorsPackage(this);
    ...
}

AlarmPackage::~AlarmPackage()
{
#if OBLIVION_VERSION >= OBLIVION_1_2_0214 // 1.2 addition
    bool unloading = pDataHandler->GetClearingData();
    if (!unloading)
        g_processManager.NullOutActorsPackage(this);
#endif
    ...
}
```

```cpp
// src/Oblivion/AI/Actor.cpp:7970-7972 (UAF read of ExtraPackage::pPack when process is recreated)
    if (m_Extra.GetPackageExtra())
    {
        pCurrentProcess->pCurrentPackage = this->m_Extra.GetPackageExtra();
```

### Block 4: Complete Sink / Caller / Lock Audit Matrix
| Hop Role | Symbol & `file:lines` | Clears / Guards State? | Exact Observation |
|---|---|---|---|
| Destructor Callers | `TESPackage::~TESPackage` (`Package.cpp:343`), `AlarmPackage::~AlarmPackage` (`AlarmPackage.cpp:537`) | `NO` | Sole teardown scrubs for `TESPackage*` invoke `NullOutActorsPackage(this)`. |
| Incomplete Scrub | `ProcessLists::NullOutActorsPackage` (`ProcessLists.cpp:802-844`) | `NO` | Scans only lists `0..3`; skips `TempShouldMoveList`, unlinked `pPlayer`, and all disabled/processless actors holding `ExtraPackage::pPack`. |
| Writers | `Actor.cpp:2109,3059,3831,5150,5210,5335,12053`, `Character.cpp:457,760,895,932`, `TESScriptFunctions.cpp:2931` | `NO` | Unconditionally store `pCurrentProcess->pCurrentPackage` into `ExtraPackage::pPack` via `SetPackageExtra(...)`. |
| UAF Sinks | `Actor.cpp:7970-7972`, `MiddleHighProcess.cpp:5082-5085`, `ExtraDataList::GetSaveSize`/`SaveGame` | `NO` | Dereferences `ExtraPackage::pPack` (virtual calls / `GetFormID()` / `GetIsCreated()`) on save or re-enable. |

### Block 5: Step-by-Step Chronological Trigger Witness (`T0..Tk`)
- **T0:** Actor `A` runs a created/dynamic `TESPackage*` `P` (e.g., created `PTYPE_WANDER` from `MoveActorsToJailMarker:3317-3334`, or a created interrupt/script package) which gets stashed into `A->m_Extra` (`ExtraPackage::pPack = P`) when another interrupt package preempts it (`SetPackageExtra(pCurrentProcess->pCurrentPackage, ...)`).
- **T1:** `A` is disabled (`A.Disable`), unlinking `A` from `ProcessLists[0..3]` and freeing `A->pCurrentProcess`, while `A->m_Extra` retains `ExtraPackage::pPack == P`.
- **T2:** `P` is destroyed (e.g., `delete P` when no longer referenced by an active process, or `DeleteForm`/OBSE package cleanup), calling `~TESPackage()` -> `g_processManager.NullOutActorsPackage(P)`.
- **T3:** Because `A` is not in lists `0..3`, `NullOutActorsPackage` never visits `A`; `A->m_Extra`'s `ExtraPackage::pPack` remains dangling.
- **T4:** Player saves (`ExtraDataList::SaveGame` reads `pPack->GetFormID()`) or re-enables `A` (`Actor.cpp:7972` assigns freed `P` to `pCurrentProcess->pCurrentPackage`) -> `0xC0000005` UAF under `--guard-heap 1`.

### Block 6: Sibling & Ripple-Surface Inventory
- **Horizontal Siblings:** `ProcessLists::ReferDestructorNullOut` (`S-108`, `S-126`) suffers the exact same architectural flaw (scanning only active process lists instead of all actors/forms holding raw pointers in `ExtraDataList`).
- **Sink Call-Site Siblings:** `ProcessLists::NullOutSpectatorPackage` (`ProcessLists.cpp:1471-1501`) scans only `HIGH` and `MIDDLE_HIGH` (`i < 2`).

### Block 7: Best Counter-Arguments & Open Uncertainties for Stage-3 Review
- **Key Counter-Argument:** Most `SetPackageExtra` call sites intend to stash non-created `.esp`/`.esm` editor packages (which live until game exit/revert and are not deleted mid-session), and when `A` is disabled, `Disable()` calls `EndInterruptPackage()` which may delete an interrupt package *before* `A` leaves process lists. Triggering `ExtraPackage::pPack` UAF requires a created/dynamic `TESPackage*` to survive in `ExtraPackage::pPack` across `A`'s removal from process lists and then be deleted later (e.g., shared/cloned created package or stacked interrupt/created package). Carbon High should weigh whether this warrants its own `S-n` or merges as a companion fix under `S-108`.

---

## EVIDENCE_PACKET: PKT-w81c5pl-10

### Block 1: Header & Deduplication Metadata
- **Packet ID:** `PKT-w81c5pl-10`
- **Merged Stage-1 Leads:** `["w8_1c5_pl-L06"]` *(related ripple `RIP-355`)*
- **Playbook Rule & Axes:** `PB-012` (`RAW_PTR_LIFETIME`)
- **Primary Location & Symbol:** `src/Oblivion/AI/ProcessLists.cpp:3337-3341, 3375` (`ProcessLists::MoveActorsToJailMarker`) & `src/Oblivion/AI/Actor.cpp:11555-11556` (`Actor::WaitforPlayerAtJailMarker`)
- **Impact Class:** `NULL_DEREF_CRASH`
- **`pr_relation`:** `NONE` *(Distinct from `S-144` (null `TESPackage*` in `PlayerCharacter::IsActorFollowingEscortingPlayer`) and `S-136` (freed `pLastRiddenHorse` UAF); not touched by PR `#115` or `fork#16`.)*

### Block 2: Defect Claim & Violated Engine Invariant
Jail-entry and jail-exit transitions in `ProcessLists::MoveActorsToJailMarker` (and its helper `Actor::WaitforPlayerAtJailMarker`) must null-check nullable process pointers and door teleport links before dereferencing them. At `ProcessLists.cpp:3340`, the jail-exit branch (`apDoor == 0`) unconditionally dereferences `pPlayer->pLastRiddenHorse->GetCurrentAIProcess()->SetProcedureIndexRunning(0)` without checking whether `GetCurrentAIProcess()` is null (which occurs if the horse was marked deleted via `SetDelete` and its process was freed by `ChangeProcessLevel`/`RemoveReference`). At `ProcessLists.cpp:3375` (and `Actor.cpp:11555-11556`), `GetTeleport()->GetLinkedDoor()->GetTeleport()` dereferences `GetTeleport()` and `GetLinkedDoor()` without null guards even though `PlayerCharacter::AddJailMarker` never checks `GetLinkedDoor()`.

### Block 3: Verbatim Primary & Multi-Hop Code Slices

```cpp
// src/Oblivion/AI/ProcessLists.cpp:3305-3379
void ProcessLists::MoveActorsToJailMarker(TESObjectREFR* apDoor, TESObjectREFR* apMarkercheck, bool abSetWaiting)
{
    TESObjectREFR* pInsideprison = apDoor;
#if OBLIVION_VERSION >= OBLIVION_1_2_0214  // Shivering Isles (1.2)
    bool bInSEWorld = pPlayer->bInSEWorld;
    if (bInSEWorld)
        return;
#endif
    if (pPlayer->GetHorse() || pPlayer->pLastRiddenHorse)
    {
        if (pInsideprison)
        {
            ...
        }
        else if (pPlayer->pLastRiddenHorse)
        {
            pPlayer->pLastRiddenHorse->EndInterruptPackage();
            pPlayer->pLastRiddenHorse->GetCurrentAIProcess()->SetProcedureIndexRunning(0);
        }
    }
    for (SInt32 i = 0; i < 4; i++)
    {
        BSSimpleList<MobileObject*>* plist;
        if (i == 0)
            plist = GetReferenceProcessList(PROCESS_TYPE_HIGH)->GetHead();
        else if (i == 1)
            plist = GetReferenceProcessList(PROCESS_TYPE_MIDDLE_HIGH)->GetHead();
        else if (i == 2)
            plist = GetReferenceProcessList(PROCESS_TYPE_MIDDLE_LOW)->GetHead();
        else
            plist = GetReferenceProcessList(PROCESS_TYPE_LOW)->GetHead();
        BSSimpleList<MobileObject*>* phead = plist;
        while (plist && plist->GetItem())
        {
            Actor* pactor = 0;
            if (plist->GetItem()->IsActor())
                pactor = (Actor*)plist->GetItem();
            plist = plist->m_pkNext;
            if (!pactor)
                continue;
            if (pPlayer->IsActorFollowingEscortingPlayer(pactor, 1) && pInsideprison)
            {
                pactor->WaitforPlayerAtJailMarker(pInsideprison, abSetWaiting);
                if (pactor->GetCurrentProccesType() != i)
                    plist = phead;
                continue;
            }
            if (!pactor->IsWaiting())
                continue;
            TESPackage* ppack = pactor->GetCurrentAIProcess()->GetPackageThatIsRunning();
            if (!((ppack->PackData.iPackFlags >> 16) & 1) || !apMarkercheck)
                continue;
            DoorTeleportData* ptel = apMarkercheck->GetTeleport()->GetLinkedDoor()->GetTeleport();
            if (ptel && pactor->GetDistanceFromPoint(ptel->GetTeleportPosition()) < 200.0f)
                ppack->SetWaiting(false);
        }
    }
}
```

```cpp
// src/Oblivion/AI/Actor.cpp:11551-11558 (Sibling unchecked GetTeleport()->GetLinkedDoor()->GetTeleport())
void Actor::WaitforPlayerAtJailMarker(TESObjectREFR* apPrisonMarker, bool abSetWaiting)
{
    if (!apPrisonMarker)
        return;
    TESObjectREFR* pInsideprison = apPrisonMarker->GetTeleport()->GetLinkedDoor();
    DoorTeleportData* ptel = pInsideprison->GetTeleport();
    if (!ptel)
        return;
```

```cpp
// src/Oblivion/AI/PlayerCharacter.cpp:3439-3459 & 7788 (Jail marker registration & callers)
void PlayerCharacter::AddJailMarker(TESObjectREFR* apJailMarker)
{
    if (!apJailMarker || apJailMarker->GetObjectReference() != pJailMarker || !apJailMarker->GetTeleport())
        return;
    if (apJailMarker->GetParentCell() && apJailMarker->GetParentCell()->GetInterior() && !apJailMarker->GetParentCell()->GetFakeExterior())
        return;
    if (!JailMarkerList.IsInList(apJailMarker))
        JailMarkerList.AddHead(apJailMarker);
}

void PlayerCharacter::SetEscaped(bool abflag)
{
    if (!abflag && !pSaveLoadGame->GetLoading())
    {
        g_processManager.MoveActorsToJailMarker(0, (TESObjectREFR*)pPrisonMarker, true);
```

### Block 4: Complete Sink / Caller / Lock Audit Matrix
| Hop Role | Symbol & `file:lines` | Clears / Guards State? | Exact Observation |
|---|---|---|---|
| Callers (exit jail) | `PlayerCharacter::SetEscaped` (`PlayerCharacter.cpp:3456`), jail-release (`PlayerCharacter.cpp:7788`) | `NO` | Pass `apDoor = 0, apMarkercheck = pPrisonMarker`, reaching both `:3340` and `:3375`. |
| Callers (enter jail) | `PlayerCharacter.cpp:6779, 8222` | `PARTIAL` | `:8220` checks `pPrisonMarker->GetTeleport()`, not `GetLinkedDoor()`; passes `pPrisonMarker` as `apDoor` into `WaitforPlayerAtJailMarker`. |
| Guarded Check | `MoveActorsToJailMarker:3370-3373` + `Actor::IsWaiting` (`Actor.cpp:11008-11018`) | `YES` | `IsWaiting()` checks `GetCurrentPackage() != nullptr`, guaranteeing non-null `pCurrentProcess` and `ppack` at `:3372-3373`. |
| Null Deref 1 | `MoveActorsToJailMarker:3340` | `NO` | Unchecked `pPlayer->pLastRiddenHorse->GetCurrentAIProcess()->SetProcedureIndexRunning(0)`. |
| Null Deref 2 | `MoveActorsToJailMarker:3375` & `Actor::WaitforPlayerAtJailMarker:11555-11556` | `NO` | Unchecked `GetTeleport()->GetLinkedDoor()->GetTeleport()`; `AddJailMarker` never validates `GetLinkedDoor()`. |

### Block 5: Step-by-Step Chronological Trigger Witness (`T0..Tk`)
- **T0 (Null Deref 1):** Player rides a persistent/plugin horse (setting `pPlayer->pLastRiddenHorse`). That horse is later marked deleted (`SetDelete(true)` without `Disable()`), so `ChangeProcessLevel`/`RemoveReference` calls `DeleteCurrentProcess()` (`pCurrentProcess = nullptr`) while `pLastRiddenHorse` remains non-null.
- **T1:** Player serves jail time or clears escaped status (`PlayerCharacter.cpp:7788` or `:3456`), calling `g_processManager.MoveActorsToJailMarker(0, pPrisonMarker, true)`.
- **T2:** Line 3337 enters `else if (pPlayer->pLastRiddenHorse)` and line 3340 calls `pPlayer->pLastRiddenHorse->GetCurrentAIProcess()->SetProcedureIndexRunning(0)` on `nullptr` -> `0xC0000005` null-deref crash.
- **T0b (Null Deref 2):** A modded or unlinked jail marker (`pPrisonMarker`) has `DoorTeleportData` with `GetLinkedDoor() == nullptr` (or missing teleport after plugin removal). When the player enters/leaves jail with a follower (`WaitforPlayerAtJailMarker:11556`) or a waiting follower (`MoveActorsToJailMarker:3375`), `GetLinkedDoor()->GetTeleport()` immediately faults (`0xC0000005`).

### Block 6: Sibling & Ripple-Surface Inventory
- **Horizontal Siblings:** `Actor::WaitforPlayerAtJailMarker` (`Actor.cpp:11555-11556`) has the exact same unchecked `GetTeleport()->GetLinkedDoor()->GetTeleport()` chain.
- **Sink Call-Site Siblings:** `TESObjectREFR::Disable()` (`TESObjectREFR.cpp:6067`) clears `pPlayer->pLastRiddenHorse = 0`, but `DeleteCurrentProcess()` / `SetDelete()` / `~Actor()` do not (freed-pointer UAF tracked in `S-136`).

### Block 7: Best Counter-Arguments & Open Uncertainties for Stage-3 Review
- **Refuted Stage-1 Sub-claims (explicitly dropped):**
  1. Stage-1 claimed `pactor->GetCurrentAIProcess()` and `ppack` at `:3372-3373` were unguarded. **Disproven:** `Actor::IsWaiting()` (`Actor.cpp:11008-11018`) guards both.
  2. Stage-1 claimed `phead` (`:3354`) could dangle after `WaitforPlayerAtJailMarker`. **Disproven:** `phead` is `&MobList` (embedded in `ReferenceProcessList`, never freed), `WaitforPlayerAtJailMarker` moves only `this` (not followers), and promoting `this` out of `i = 1..3` sets `GetCurrentProccesType() != i`, triggering `plist = phead` (`:3366-3367`) before the freed `plist` is ever read.
- For `:3340`, reaching a non-disabled, still-allocated `pLastRiddenHorse` with `pCurrentProcess == nullptr` requires `SetDelete` on a master-file horse (`GetFile(-1) != 0` so `ChangeProcessLevelTempList` deletes only its process, not the form itself) or an error path that leaves `pCurrentProcess == 0`. For `:3375`, vanilla Cyrodiil jail markers all have valid linked doors, so `:3375` triggers primarily on broken mod jail markers or removed-plugin door links.

---

## EVIDENCE_PACKET: PKT-w81c5pl-11

### Block 1: Header & Deduplication Metadata
- **Packet ID:** `PKT-w81c5pl-11`
- **Merged Stage-1 Leads:** `["w8_1c5_pl-L15"]` *(narrowed strictly to `SendActorsYellAlarm` after refuting `SendCrimetoHighList:3055` via `FP-011` and `SendResistArresttoGuards:1974-1975` via `FP-004`)*
- **Playbook Rule & Axes:** `PB-012` (`RAW_PTR_LIFETIME`, `SAVELOAD_SYMMETRY`)
- **Primary Location & Symbol:** `src/Oblivion/AI/ProcessLists.cpp:3145-3150` (`ProcessLists::SendActorsYellAlarm`)
- **Impact Class:** `NULL_DEREF_CRASH`
- **`pr_relation`:** `NONE` *(Not touched by PR `#115` or `fork#16`; not tracked in `G-*`/`S-*`.)*

### Block 2: Defect Claim & Violated Engine Invariant
`ProcessLists::SendActorsYellAlarm` explicitly anticipates a nullable `apCrime->GetCriminal()` by guarding its entire body with `if (apCriminal)` at line 3150, yet unconditionally dereferences `apCriminal->GetParentCell()` and `apCriminal->GetWorldSpace()` four lines earlier (lines 3146-3147). Because `Crime::InitLoadGame()` resolves `pcriminal` via `TESForm::GetFormByNumericID(icriminalID)` and leaves `Crime` objects live in `GlobalCrimeListArray` and `AlarmPackage::pCrimeList` when the criminal's plugin/form is missing (`pcriminal == nullptr`), `HighProcess::CallforHelp` reaches `SendActorsYellAlarm` with `apCriminal == nullptr` and immediately crashes (`0xC0000005`).

### Block 3: Verbatim Primary & Multi-Hop Code Slices

```cpp
// src/Oblivion/AI/ProcessLists.cpp:3142-3155
BSSimpleList<TESObjectREFR*>* ProcessLists::SendActorsYellAlarm(Crime* apCrime, BSSimpleList<TESObjectREFR*>* apDoorList)
{
    BSSimpleList<TESObjectREFR*>* preflist = new BSSimpleList<TESObjectREFR*>;
    Actor* apCriminal = apCrime->GetCriminal();
    TESObjectCELL* pcrimcell = apCriminal->GetParentCell();
    TESWorldSpace* pcrimworld = apCriminal->GetWorldSpace();
    apCrime->breported = true;
    float fdistance;
    if (apCriminal)
    {
        for (SInt32 i = 0; i < 4; i++)
```

```cpp
// src/Oblivion/AI/AlarmPackage.cpp:419-426 (Crime::InitLoadGame leaves pcriminal == nullptr on unresolved FormID)
void Crime::InitLoadGame()
{
    UInt32 icrimetargetID = (UInt32)(uintptr_t)pcrimetarget;
    if (icrimetargetID)
        this->pcrimetarget = dynamic_cast<TESObjectREFR*>(TESForm::GetFormByNumericID(icrimetargetID));
    UInt32 icriminalID = (UInt32)(uintptr_t)pcriminal;
    if (icriminalID)
        this->pcriminal = dynamic_cast<Actor*>(TESForm::GetFormByNumericID(icriminalID));
```

```cpp
// src/Oblivion/AI/HighProcess.cpp:4020-4035 & 3924-3939 (Caller passes pcrime with null pcriminal into SendActorsYellAlarm)
    BSSimpleList<Crime*>* plist = ppack->GetCrimeList();
    bool bflee = true;
    for (; plist; plist = plist->m_pkNext)
    {
        Crime* pcrime = plist->m_item;
        if (!pcrime)
            break;
        TESObjectREFR* pcrimeRef = pcrime->GetCrimeTarget();
        Actor* pcrimeAct = 0;
        if (pcrimeRef && pcrimeRef->IsActor())
            pcrimeAct = (Actor*)pcrimeRef;
        if (!pcrime->GetGuardResponding())
            CallforHelp(apActor, pCriminal, pcrime);

// HighProcess.cpp:3924-3939
void HighProcess::CallforHelp(Actor* apActor, Actor* pCriminal, Crime* pcrime)
{
    ...
    BSSimpleList<TESObjectREFR*>* pRefList = g_processManager.SendActorsYellAlarm(pcrime, &DoorRefListCrime);
```

### Block 4: Complete Sink / Caller / Lock Audit Matrix
| Hop Role | Symbol & `file:lines` | Clears / Guards State? | Exact Observation |
|---|---|---|---|
| Null Producer | `Crime::InitLoadGame` (`AlarmPackage.cpp:423-425`) | `NO` | Leaves `Crime::pcriminal = nullptr` (without deleting the `Crime` or removing it from `AlarmPackage::pCrimeList`) when `GetFormByNumericID` fails (removed `.esp` NPC). |
| Caller | `HighProcess.cpp:4032` -> `HighProcess::CallforHelp` (`:3937`) | `NO` | Passes `pcrime` directly to `SendActorsYellAlarm(pcrime, &DoorRefListCrime)` without checking `pcrime->GetCriminal()`. |
| Crash Sink | `ProcessLists::SendActorsYellAlarm` (`ProcessLists.cpp:3146-3147`) | `NO` | Dereferences `apCriminal->GetParentCell()` and `apCriminal->GetWorldSpace()` before `if (apCriminal)` at line 3150. |
| Refuted Sibling 1 | `ProcessLists::SendCrimetoHighList` (`ProcessLists.cpp:3055`) | `YES (FP-011)` | `BSSimpleList::ItemsInList()` (`BSSimpleList.inl:132-141`) checks `for (const BSSimpleList<T>* node = this; node; ...)`; safe on MSVC x64 (only leaks non-null returned list). |
| Refuted Sibling 2 | `ProcessLists::SendResistArresttoGuards` (`ProcessLists.cpp:1974-1975`) | `YES (FP-004)` | Sole caller `HighProcess::GuardCallforHelp` (`HighProcess.cpp:1826`) <- `Script::StartCombatFunction` (`TESScriptFunctions.cpp:9152`) checks `!pTarget` before calling. |

### Block 5: Step-by-Step Chronological Trigger Witness (`T0..Tk`)
- **T0:** A mod-added NPC `M` commits a crime witnessed by a non-guard NPC `W`, creating a `Crime` (`pcriminal = M`) stored in `GlobalCrimeListArray` and `W`'s `AlarmPackage::pCrimeList` (`bguardrespond == false`). Player saves while `W` is actively alarmed.
- **T1:** Player removes the `.esp` defining `M` and loads the save.
- **T2:** `Crime::InitLoadGame()` (`AlarmPackage.cpp:423-425`) fails to resolve `M`'s FormID, setting `pcrime->pcriminal = nullptr` while keeping `pcrime` attached to `W`'s `AlarmPackage`.
- **T3:** On the first AI tick after load, `W`'s `HighProcess` runs its `AlarmPackage` (`HighProcess.cpp:4031-4032`), sees `!pcrime->GetGuardResponding()`, and calls `CallforHelp(W, ..., pcrime)` -> `g_processManager.SendActorsYellAlarm(pcrime, &DoorRefListCrime)`.
- **T4:** `ProcessLists.cpp:3145-3146` loads `apCriminal = nullptr` and immediately calls `apCriminal->GetParentCell()` -> `0xC0000005` null-deref crash 4 lines before `if (apCriminal)` (line 3150).

### Block 6: Sibling & Ripple-Surface Inventory
- **Horizontal Siblings:**
  - `ProcessLists::SendResistArresttoGuards` (`ProcessLists.cpp:1974-1977`) has the exact same inverted null-check anti-pattern (`pref->GetParentCell()` before `if (!pref)`), currently dormant by callers (`FP-004` via `StartCombatFunction:9152`).
  - Both `SendResistArresttoGuards` (`:2022`) and `SendActorsYellAlarm` (`:3186`) also dereference `pTel->GetLinkedDoor()->GetParentCell()` without null-checking `GetLinkedDoor()`.
- **Sink Call-Site Siblings:** `Character.cpp:1821` also calls `pCurrentProcess->CallforHelp(this, apCrime->GetCriminal(), apCrime)` without checking `apCrime->GetCriminal()` when `apCrime->bgoldadded` is already `true` (or NPC responsibility `< 100`).

### Block 7: Best Counter-Arguments & Open Uncertainties for Stage-3 Review
- Requires a `Crime` with `pcriminal == nullptr` (achievable by saving mid-alarm when a mod-added NPC is the criminal, then loading with that `.esp` removed).
- Note that `SendCrimetoHighList:3055` (`IsActorTargetingREFinPackage(...)->ItemsInList()`) is explicitly **refuted** as a crash under `FP-011` (and only exhibits a minor heap leak when non-null), and `SendResistArresttoGuards:1974-1975` is explicitly **dormant** under `FP-004` (`StartCombatFunction:9152` enforces `pTarget != nullptr`). Only `SendActorsYellAlarm:3146-3147` has a proven live null-deref path.