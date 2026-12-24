Stage-2 Neon multi-hop closure & Evidence Packet assembly complete for Wave 8 slice **`w8_1c5_bl`** (`AU-1C-5-1`: `BaseProcess.{h,cpp}`, `LowProcess.{h,cpp}`). All 15 Stage-1 leads were verified strictly against `var\audit_tree\src\`, `open_prs.json` (no open PR touches `BaseProcess.*` or `LowProcess.*`), `dedup_snapshot.md`, and `wave8_ripples.json`: **8 killed** (`2` deduped to `S-116`/`S-134`, `6` caller-/guard-proven) and **7 surviving root causes** (`PKT-w81c5bl-01`..`PKT-w81c5bl-07`).

---

### Part 1: Disposition Summary Fence (`stage2_decisions.json`)

```json
{
  "cluster_id": "w81c5bl",
  "killed_leads": [
    {
      "lead_id": "w8_1c5_bl-L02",
      "status": "KILLED_STAGE2",
      "reason": "GUARD_PROVEN",
      "fp_filter_id": "FP-004",
      "dormant_shunt": true,
      "kill_proof": "Exhaustive audit of all 23 pObjecttoAquire references across var/audit_tree/src: initialized to 0 in LowProcess::LowProcess (LowProcess.cpp:344), assigned non-null only inside SetTargetForPackage (LowProcess.cpp:1766, MiddleHighProcess.cpp:3618, HighProcess.cpp:3846), and unconditionally cleared to 0 immediately after EnumReferencesCloseToPoint(..., EvaluateReferenceforAquire, ...) (LowProcess.cpp:1776, MiddleHighProcess.cpp:3629, HighProcess.cpp:3887; in HighProcess.cpp:3856, 'if (!pObjecttoAquire)' skips bSearch=false whenever pObjecttoAquire!=0 so 'if (bSearch)' always runs and clears it). EvaluateReferenceforAquire (LowProcess.cpp:2042-2146) never destroys or replaces apActor->pCurrentProcess, so pObjecttoAquire is always nullptr at ~LowProcess:3741."
    },
    {
      "lead_id": "w8_1c5_bl-L03",
      "status": "KILLED_STAGE2",
      "reason": "GUARD_PROVEN",
      "fp_filter_id": "FP-004",
      "dormant_shunt": true,
      "kill_proof": "Exhaustive audit of all 36 pSavedAquireObject references: pSavedAquireObject is assigned from pAquireObject solely in MiddleHighProcess::EnterCombat (MiddleHighProcess.cpp:2229-2230, 2235-2236), which immediately clears pAquireObject = 0 on the next line; EndInterruptPackage (Actor.cpp:7983-7986) restores pAquireObject and immediately calls SetSavedAquireObject(0); LowCopy (LowProcess.cpp:1693-1704) moves ownership and nulls source fields; every SetTargetForPackage (LowProcess.cpp:1797, MiddleHighProcess.cpp:3651, HighProcess.cpp:3911, 4165) removes pAquireObject from ObjectList immediately. Thus pAquireObject, pSavedAquireObject, and ObjectList entries are strictly pairwise disjoint on 100% of reachable paths. Revert omitting TempObjectList/TempLocList/pObjecttoAquire/pObjectForLocation is safe because all four are synchronous scratch state drained inside SetTargetForPackage/SetLocationForPackage."
    },
    {
      "lead_id": "w8_1c5_bl-L05",
      "status": "KILLED_STAGE2",
      "reason": "DUPLICATE_EXISTING_G(S-116)",
      "fp_filter_id": "NONE",
      "dormant_shunt": false,
      "kill_proof": "Pure repeat of S-116 and queued ripple RIP-394 explicitly targeting src/Oblivion/AI/LowProcess.cpp:3579,3587,3664 (unchecked PackageTypeNames[(SInt8)pCurrentPackage->GetPackType()] indexing)."
    },
    {
      "lead_id": "w8_1c5_bl-L08",
      "status": "KILLED_STAGE2",
      "reason": "DUPLICATE_EXISTING_G(S-134)",
      "fp_filter_id": "NONE",
      "dormant_shunt": false,
      "kill_proof": "Same unchecked GetCostliestEffect((MagicSystem::Range)3, false) null-deref root cause already tracked by S-134 / RIP-406 (and S-142 / RIP-409). Strictly narrower than S-134 because Actor::FindSpells(true) (Actor.cpp:9224-9229) filters via SpellItem::IsHostile() (iHostileCount > 0, EffectItemList.cpp:481-484), excluding 0-effect spells and leaving only all-disabled-effect/negative-cost hostile spells. Record LowProcess.cpp:3266-3267 (GetPotentialThreatDamage) and LowProcess.cpp:3361-3362 (PerformOneRoundofCombat) as additional S-134/RIP-406 sinks."
    },
    {
      "lead_id": "w8_1c5_bl-L10",
      "status": "KILLED_STAGE2",
      "reason": "GUARD_PROVEN",
      "fp_filter_id": "FP-004",
      "dormant_shunt": true,
      "kill_proof": "Exhaustive audit of all ObjectstoAquire::pRef writes across var/audit_tree/src (LowProcess.cpp:2081,2106,2130; LowProcess.cpp:3812,3838,3860,3883,3906; HighProcess.cpp:10149): every allocation assigns a non-null TESObjectREFR* already checked/dereferenced by the caller, and teardown (ClearObjectFromAquireList) deletes the entire ObjectstoAquire struct rather than nulling pRef. Although LowProcess.cpp:2847 tests !pRef before line 2852 unconditionally dereferences pRef->IsDead(false), 100% of reachable callers guarantee pRef != nullptr."
    },
    {
      "lead_id": "w8_1c5_bl-L11",
      "status": "KILLED_STAGE2",
      "reason": "GUARD_PROVEN",
      "fp_filter_id": "FP-004",
      "dormant_shunt": true,
      "kill_proof": "All 3 sub-claims refuted: (1) Line 2978 guard inversion (!apActor || ppack): all 3 UpdateMissedPackages callers (Actor.cpp:2548 passing this, LowProcess.cpp:828 inside if (apActor), TESObjectREFR.cpp:7893 inside if (pmob->IsActor() && ...)) guarantee apActor != nullptr. (2) Line 3110 delete pmissedList double-free: PackageList::FindMissedPackages (PackageList.cpp:272) populates pList solely via apPacks->Append(pPack) with non-null pPack, and BSSimpleList::AddHead/AddTail (BSSimpleList.inl:41-72) never create an empty tail node; thus no node in a non-empty pList satisfies pmissedList->IsEmpty(), so the while(pmissedList) loop always finishes with pmissedList == nullptr (delete nullptr is a no-op). (3) Lines 3008/3107 overwriting pCurrentPackage only leak a non-MustComplete/non-MustReachLocation created package (no UAF/crash)."
    },
    {
      "lead_id": "w8_1c5_bl-L14",
      "status": "KILLED_STAGE2",
      "reason": "GUARD_PROVEN",
      "fp_filter_id": "NONE",
      "dormant_shunt": false,
      "kill_proof": "TESPackage::IsInterruptPackage() (src/TESShared/Package.cpp:1143-1154) returns true only for pack types 12..20, 22..24, 27..28, 30, 32 — NOT PTYPE_FOLLOW (1) — so Actor::EndInterruptPackage() (Actor.cpp:7966) would be a no-op and never delete pfollow. TESPackage::~TESPackage() (Package.cpp:339-351) itself runs g_processManager.NullOutActorsPackage(this) and TESForm::ClearData(), and ProcessFollow only runs during live gameplay ticks (never during pSaveLoadGame->GetLoading()). NullOutActorsPackage missing unlinked/processless actors is already tracked in S-108 (RIP-236)."
    },
    {
      "lead_id": "w8_1c5_bl-L15",
      "status": "KILLED_STAGE2",
      "reason": "GUARD_PROVEN",
      "fp_filter_id": "FP-004",
      "dormant_shunt": true,
      "kill_proof": "(1) PROCEDURE_PURSUE (case 15) appears only in Procedure_Alarm, Procedure_CombatNotInHigh, and Procedure_Trespass (BaseProcess.cpp:60,81,90), whose targets are exclusively Actor* (Crime::GetCriminal, EnterCombat apTarget, trespasser Actor). (2) All EnterCombat overrides handle apTarget == nullptr safely: HighProcess::EnterCombat (HighProcess.cpp:1619) and MiddleHighProcess::EnterCombat (MiddleHighProcess.cpp:2157) immediately return false; LowProcess::EnterCombat (LowProcess.cpp:1597-1625) stores nullptr without dereferencing it, and LowProcess::PerformOneRoundofCombat (LowProcess.cpp:3317-3322) checks if (!ptarget || ptarget->IsDead(false)) { apAttacker->EndInterruptPackage(); return; }, terminating combat before ProcessCombat:1275."
    }
  ],
  "survived_packets": [
    "PKT-w81c5bl-01",
    "PKT-w81c5bl-02",
    "PKT-w81c5bl-03",
    "PKT-w81c5bl-04",
    "PKT-w81c5bl-05",
    "PKT-w81c5bl-06",
    "PKT-w81c5bl-07"
  ]
}
```

---

### Part 2: Self-Contained 7-Block Evidence Packets

---

## EVIDENCE_PACKET: PKT-w81c5bl-01

### Block 1: Header & Deduplication Metadata
- **Packet ID:** `PKT-w81c5bl-01`
- **Merged Stage-1 Leads:** `["w8_1c5_bl-L01"]`
- **Playbook Rule & Axes:** `PB-009` (`ITERATOR_INVALIDATION`, `RAW_PTR_LIFETIME`)
- **Primary Location & Symbol:** `src/Oblivion/AI/LowProcess.cpp:2404-2469` (`LowProcess::UpdateFollowers`)
- **Impact Class:** `UAF_CRASH`
- **pr_relation:** `NONE` *(Checked `open_prs.json` and `dedup_snapshot.md`; no open PR touches `LowProcess.cpp`, and `S-108` covers `ReferDestructorNullOut` rather than re-entrant `UpdateFollowers` invalidation.)*

### Block 2: Defect Claim & Violated Engine Invariant
`LowProcess::UpdateFollowers` caches a raw non-owning `ExtraFollower* pfollow` (`LowProcess.cpp:2410`) and snapshots raw un-refcounted `Actor*` pointers into `pTempList` (`:2414-2421`), then invokes arbitrary re-entrant AI and TES/OBSE script execution (`ptarget->Process(afDelta)` and `ptarget->RunScript()` at `:2449-2450`) for each follower. Because those callbacks can synchronously destroy `apActor`'s `ExtraFollower` node (via `ExtraDataList::RemoveFollowerExtra()` -> `RemoveExtra(EXTRA_FOLLOWER)`) or destroy/free a subsequent dynamic `0xFFxxxxxx` sibling follower (`DeleteFullActorCopy`) still queued in `pTempList`, subsequent iterations UAF freed `Actor* ptarget` (`:2436`) and line `:2467` unconditionally dereferences freed `pfollow->pActorlist->IsEmpty()`.

### Block 3: Verbatim Primary & Multi-Hop Code Slices

1. **Primary walk & post-callback dereference — `src/Oblivion/AI/LowProcess.cpp:2404-2469`:**
```cpp
void LowProcess::UpdateFollowers(Actor* apActor, float afDelta)
{
    bool bremoveall = false;
    if (apActor->IsDead(false) || apActor->GetDisabled())
        bremoveall = true;
    ExtraDataList* extraList = apActor->GetExtra();
    ExtraFollower* pfollow = extraList->GetFollowerExtra();
    if (!pfollow)
        return;
    BSSimpleList<Actor*>* ptemp = new BSSimpleList<Actor*>;
    BSSimpleList<Actor*>* pTempList = new BSSimpleList<Actor*>;
    BSSimpleList<Actor*>* pHead = pTempList;
    BSSimpleList<Actor*>* plist = pfollow->pActorlist;
    while (plist && plist->GetItem())
    {
        pTempList->AddTail(plist->GetItem());
        plist = plist->m_pkNext;
    }
    if (pTempList)
    {
        while (pHead && pHead->GetItem())
        {
            Actor* ptarget = pHead->GetItem();
            if (bremoveall)
                ptemp->AddHead(ptarget);
            else if (ptarget != (Actor*)pPlayer)
            {
            bool bremove = false;
            TESPackage* pactpack = apActor->GetPackageSetAsPcurrent();
            TESPackage* pactEdit = extraList->GetPackageExtra();
            if ((!pactpack || pactpack->IsInterruptPackage()) && pactEdit)
                pactpack = pactEdit;
            if (pactpack && pactpack->GetPackType() == 2)
                bremove = true;
            TESPackage* ptargpack = ptarget->GetPackageSetAsPcurrent();
            TESPackage* pEditorpack = ptarget->GetExtra()->GetPackageExtra();
            if (!ptargpack || (ptargpack->IsInterruptPackage() && pEditorpack))
                ptargpack = pEditorpack;
            if (!bremove && (!ptargpack || (ptargpack->GetPackType() != 1 && ptargpack->GetPackType() != 7)))
                ptemp->AddHead(ptarget);
            else
            {
                PROCESS_TYPE etype = ptarget->GetCurrentProccesType();
                if (etype)
                {
                    ptarget->Process(afDelta);
                    ptarget->RunScript();
                }
            }
            }
            pHead = pHead->m_pkNext;
        }
    }
    BSSimpleList<Actor*>* pNode = ptemp;
    while (pNode && pNode->GetItem())
    {
        extraList->RemoveFollower(pNode->GetItem());
        pNode = pNode->m_pkNext;
    }
    pTempList->RemoveAll();
    delete pTempList;
    ptemp->RemoveAll();
    delete ptemp;
    if (pfollow->pActorlist->IsEmpty())
        extraList->RemoveFollowerExtra();
}
```

2. **Immediate heap deletion of `ExtraFollower` — `src/TESShared/ExtraDataList.cpp:5757-5781`:**
```cpp
void ExtraDataList::RemoveFollower(Actor* apActor)
{
    ExtraFollower* pextra = (ExtraFollower*)GetExtraData(EXTRA_FOLLOWER);
    if (pextra)
    {
        pextra->pActorlist->Remove(apActor);
        pSaveLoadGame->GetLoading();
    }
}

ExtraFollower* ExtraDataList::GetFollowerExtra()
{
    return (ExtraFollower*)GetExtraData(EXTRA_FOLLOWER);
}

void ExtraDataList::RemoveFollowerExtra()
{
    ExtraFollower* pextra = (ExtraFollower*)GetExtraData(EXTRA_FOLLOWER);
    if (pextra)
        RemoveExtra(EXTRA_FOLLOWER);
}
```

3. **Horizontal sibling with identical cached `pfollow` & `pTempList` — `src/Oblivion/AI/HighProcess.cpp:3149-3240` (excerpt):**
```cpp
void HighProcess::UpdateFollowers(Actor* apActor, float afDelta)
{
    ExtraDataList* extraList = apActor->GetExtra();
    if (!extraList)
        return;
    ExtraFollower* pfollow = extraList->GetFollowerExtra();
    if (!pfollow)
        return;
    BSSimpleList<Actor*>* ptemp = new BSSimpleList<Actor*>;
    BSSimpleList<Actor*>* pTempList = new BSSimpleList<Actor*>;
    ...
    for (; pHead && pHead->m_item; pHead = pHead->m_pkNext)
    {
        Actor* ptarget = pHead->m_item;
        ...
            ptarget->Process(time);
    }
    for (plist = ptemp; plist && plist->m_item; plist = plist->m_pkNext)
        extraList->RemoveFollower(plist->m_item);
    ptemp->RemoveAll();
    delete ptemp;
    pTempList->RemoveAll();
    delete pTempList;
    if (pfollow->pActorlist->IsEmpty())
        extraList->RemoveFollowerExtra();
}
```

### Block 4: Complete Sink / Caller / Lock Audit Matrix
| Hop Role | Symbol & `file:lines` | Clears / Guards State? | Exact Observation |
|---|---|---|---|
| Primary walk | `LowProcess::UpdateFollowers` (`LowProcess.cpp:2404-2469`) | `NO` | Caches `pfollow` at `:2410`, snapshots `Actor*` into `pTempList`, never re-fetches `extraList->GetFollowerExtra()` before `:2467`, and never validates surviving `pTempList` `Actor*` entries after `:2449-2450`. |
| Re-entrant callback | `ptarget->Process(afDelta)` / `ptarget->RunScript()` (`LowProcess.cpp:2449-2450`) | `NO` | Runs full AI step and arbitrary follower TES/OBSE script synchronously inside loop. |
| Destructor sink (`ExtraFollower`) | `ExtraDataList::RemoveFollowerExtra` (`ExtraDataList.cpp:5776-5781`) | `NO` | `RemoveExtra(EXTRA_FOLLOWER)` deletes `ExtraFollower` and `pActorlist` immediately without notifying outer `UpdateFollowers` stack frame. |
| Destructor sink (`Actor*`) | `DeleteFullActorCopy` / `~Actor` (`TESObjectREFR` teardown) | `NO` | `ReferDestructorNullOut` scrubs `apActor`'s `ExtraFollower::pActorlist`, NOT the heap-allocated local snapshot `pTempList`. |
| Horizontal siblings | `HighProcess::UpdateFollowers` (`HighProcess.cpp:3149-3240`), `ProcessLists::UpdateFollowers` (`ProcessLists.cpp:3918-3944`) | `NO` | Both cache `pfollow` and snapshot `pTempList` across `Process()` calls and dereference `pfollow->pActorlist->IsEmpty()` at the end. |

### Block 5: Step-by-Step Chronological Trigger Witness (`T0..Tk`)
- **T0:** Unloaded/Low-process leader NPC `L` has two followers `F1` and `F2` (where `F2` is a dynamic `0xFFxxxxxx` actor created via `CreateFullActorCopy`, or `F1` has an attached script) recorded in `L->GetExtra()->GetFollowerExtra()->pActorlist`.
- **T1:** Low-AI update invokes `L->GetCurrentAIProcess()->UpdateFollowers(L, afDelta)` (`LowProcess.cpp:2404`). Line `:2410` caches `ExtraFollower* pfollow`, and `:2414-2421` copies `[F1, F2]` into local `pTempList`.
- **T2 (Variant A — sibling `Actor*` UAF):** On iteration 1 (`ptarget == F1`), `F1->RunScript()` (`:2450`) executes `F2.DeleteFullActorCopy`, freeing `F2` (`~Actor` removes `F2` from `L`'s `ExtraFollower`, but `pTempList` still holds raw `F2`).
- **T3 (Variant A):** Iteration 2 advances `pHead = pHead->m_pkNext` and reads `ptarget = F2` (`:2425`), then calls `ptarget->GetPackageSetAsPcurrent()` (`:2436`) -> immediate `0xC0000005` UAF under `--guard-heap 1`.
- **T2 (Variant B — `ExtraFollower* pfollow` UAF):** On iteration 1 (`ptarget == F1`), `F1->RunScript()` (`:2450`) disables `L` and re-enables/updates `L` (e.g., `L.Kill` + `L.Enable` -> `TESObjectREFR::Enable` at `TESObjectREFR.cpp:7896` calls `L->Process(0.0f)` -> nested `UpdateFollowers`), which sees `bremoveall == true`, removes all followers, and calls `extraList->RemoveFollowerExtra()` (`:2468`), freeing `pfollow`.
- **T3 (Variant B):** Outer `UpdateFollowers` finishes its loop and executes line `:2467` `if (pfollow->pActorlist->IsEmpty())` on the freed `ExtraFollower* pfollow` -> immediate `0xC0000005` UAF under `--guard-heap 1`.

### Block 6: Sibling & Ripple-Surface Inventory
- **Horizontal Siblings:**
  - `src/Oblivion/AI/HighProcess.cpp:3149-3240` (`HighProcess::UpdateFollowers`) — identical cached `pfollow` and `pTempList` across `ptarget->Process(time)` (`:3204`, `:3208`) and unconditional `pfollow->pActorlist->IsEmpty()` (`:3238`).
  - `src/Oblivion/AI/ProcessLists.cpp:3918-3944` (`ProcessLists::UpdateFollowers`) — identical cached `pfollow` and `pTempList` across `pact->Process(time)` (`:3924`) and unconditional `pfollow->pActorlist->IsEmpty()` (`:3942`).
- **Sink Call-Site Siblings:**
  - `src/TESShared/TESObjectDOOR.cpp:1099-1106` (player follower cleanup on cell door traversal; does not invoke `RunScript`/`Process` mid-loop).

### Block 7: Best Counter-Arguments & Open Uncertainties for Stage-3 Review
- Variant B (`pfollow` UAF) requires `F1`'s `RunScript()` or `Process()` to trigger `RemoveFollowerExtra()` on `L` synchronously (e.g., via `Kill`/`Disable` + `Enable` -> `pmob->Process(0.0f)`, or OBSE/script package change + nested process update). Variant A (`pTempList` sibling `Actor*` UAF) only requires `F1`'s script to call `F2.DeleteFullActorCopy` (immediate `delete` on a cloned actor), which is standard vanilla script functionality; Stage 3 should verify `DeleteFullActorCopy`'s immediate-vs-deferred deletion semantics.

---

## EVIDENCE_PACKET: PKT-w81c5bl-02

### Block 1: Header & Deduplication Metadata
- **Packet ID:** `PKT-w81c5bl-02`
- **Merged Stage-1 Leads:** `["w8_1c5_bl-L04"]`
- **Playbook Rule & Axes:** `PB-012` (`RAW_PTR_LIFETIME`)
- **Primary Location & Symbol:** `src/Oblivion/AI/LowProcess.cpp:3652-3667` (`LowProcess::Update`)
- **Impact Class:** `NULL_DEREF_CRASH`
- **pr_relation:** `NONE` *(Checked `open_prs.json` and `dedup_snapshot.md`; distinct from `S-116`/`RIP-394`, which is OOB `PackageTypeNames` indexing on corrupt `cPackType`.)*

### Block 2: Defect Claim & Violated Engine Invariant
In `LowProcess::Update` (`LowProcess.cpp:3660-3666`) and its identical horizontal sibling `MiddleLowProcess::Update` (`MiddleLowProcess.cpp:458-464`), when an actor completes a created interrupt package (`pCurrentPackage->GetIsCreated()`), `apActor->EndInterruptPackage()` is called *before* printing the selected-target debug message. When the actor has no saved `ExtraPackage` and no eligible base AI package (`apActor->GetPackage() == nullptr`), `Actor::EndInterruptPackage()` sets `pCurrentProcess->pCurrentPackage = 0` and deletes the old package; line `:3664` (`MiddleLowProcess.cpp:462`) then unconditionally dereferences `pCurrentPackage->GetPackType()` when `Interface::GetTargetREFR() == apActor`, causing a deterministic `0xC0000005` null pointer dereference.

### Block 3: Verbatim Primary & Multi-Hop Code Slices

1. **Primary crash site — `src/Oblivion/AI/LowProcess.cpp:3652-3667`:**
```cpp
            if (apActor->GetCurrentProccesType() == PROCESS_TYPE_LOW && pCurrentPackage && Procedure_Action[pCurrentPackage->ePROCEDURE_TYPE][this->iCurrentProcedureIndex] == 0x2C)
            {
                SetIsAggressor(0);
                if (pCurrentPackage && !pCurrentPackage->ePROCEDURE_TYPE && !pCurrentPackage->IsActorAtLocation(apActor, false, -1.0f))
                {
                    AddToProcedureIndexRunning(apActor, -1);
                    return;
                }
                Script::SetActionFlag(pCurrentPackage, apActor->GetExtra(), 0x400);
                if (pCurrentPackage && pCurrentPackage->GetOncePerDay())
                    apActor->GetExtra()->SetRunOnceExtraPackage(pCurrentPackage, appCalendar.GetDay());
                if (pCurrentPackage && pCurrentPackage->GetIsCreated())
                    apActor->EndInterruptPackage();
                if (Interface::GetTargetREFR() == apActor)
                {
                    const char* packageName = PackageTypeNames[(SInt8)pCurrentPackage->GetPackType()];
                    sprintf(string, "%s is done with %s", apActor->GetFullName(), packageName);
                    Interface::PrintLine(string);
                }
```

2. **Multi-hop nulling sink — `src/Oblivion/AI/Actor.cpp:7954-8009` (`Actor::EndInterruptPackage`):**
```cpp
void Actor::EndInterruptPackage()
{
    if (!pCurrentProcess)
        return;
    EndDialogue();
    TESPackage* ppack = pCurrentProcess->pCurrentPackage;
    if (pCurrentProcess->GetRunOncePackage() && ((TESPackage*)pCurrentProcess->GetRunOncePackage())->GetPackType() == 0x16 && !GetSitSleepState())
    {
        if (GetHorse())
            GetHorse()->SetRider(0);
        SetHorse(0);
    }
    pCurrentProcess->SetRunOncePackage(0);
    if (ppack && ppack->IsInterruptPackage())
    {
        RemoveChange(CHANGE_ACTOR_NONSAVED_PACKAGE | CHANGE_ACTOR_INTERRUPT_PACKAGE);
        if (m_Extra.GetPackageExtra())
        {
            pCurrentProcess->pCurrentPackage = this->m_Extra.GetPackageExtra();
            ...
            m_Extra.RemovePackageExtra();
        }
        else
        {
            pCurrentProcess->pCurrentPackage = 0;
            pCurrentProcess->iCurrentProcedureIndex = 0;
            SetActionComplete(0);
            pCurrentProcess->SetTargetActivated(0);
            pCurrentProcess->SetTarget(0);
            if (!pDataHandler->GetClearingData())
                pCurrentProcess->CheckforNewPackage(this, false);
        }
        if (ppack->GetIsCreated())
        {
            if (pSaveLoadGame->GetLoading())
                pSaveLoadGame->DeleteForm(ppack);
            else
                delete ppack;
        }
    }
```

3. **Interrupt package classification — `src/TESShared/Package.cpp:1143-1154`:**
```cpp
bool TESPackage::IsInterruptPackage()
{
    bool bflag = false;
    switch ((SInt8)PackData.cPackType)
    {
    case 12: case 13: case 14: case 15: case 16: case 17: case 18: case 19: case 20:
    case 22: case 23: case 24: case 27: case 28: case 30: case 32:
        bflag = true;
        break;
    }
    return bflag;
}
```

4. **Identical horizontal sibling — `src/Oblivion/AI/MiddleLowProcess.cpp:447-466`:**
```cpp
            if (apActor->GetCurrentProccesType() == PROCESS_TYPE_MIDDLE_LOW && pCurrentPackage
                && Procedure_Action[pCurrentPackage->ePROCEDURE_TYPE][this->iCurrentProcedureIndex] == 0x2C)
            {
                SetIsAggressor(0);
                if (pCurrentPackage && !pCurrentPackage->ePROCEDURE_TYPE && !pCurrentPackage->IsActorAtLocation(apActor, false, -1.0f))
                {
                    AddToProcedureIndexRunning(apActor, -1);
                    return;
                }
                Script::SetActionFlag(pCurrentPackage, apActor->GetExtra(), 0x400);
                if (pCurrentPackage && pCurrentPackage->GetOncePerDay())
                    apActor->GetExtra()->SetRunOnceExtraPackage(pCurrentPackage, appCalendar.GetDay());
                if (pCurrentPackage && pCurrentPackage->GetIsCreated())
                    apActor->EndInterruptPackage();
                if (Interface::GetTargetREFR() == apActor)
                {
                    const char* packageName = PackageTypeNames[(SInt8)pCurrentPackage->GetPackType()];
                    sprintf(string, "%s is done with %s", apActor->GetFullName(), packageName);
                    Interface::PrintLine(string);
                }
```

### Block 4: Complete Sink / Caller / Lock Audit Matrix
| Hop Role | Symbol & `file:lines` | Clears / Guards State? | Exact Observation |
|---|---|---|---|
| Caller / Crash site | `LowProcess::Update` (`LowProcess.cpp:3660-3666`) | `NO` | Calls `EndInterruptPackage()` at `:3661`, then dereferences `pCurrentPackage->GetPackType()` at `:3664` without null check; notice `:3680` right below (`TESPackage* old = pCurrentPackage; if (old && ...)`) explicitly null-checks `pCurrentPackage`. |
| Sibling crash site | `MiddleLowProcess::Update` (`MiddleLowProcess.cpp:458-464`) | `NO` | Exact copy of `LowProcess::Update` logic; prints after `EndInterruptPackage()` with no null check. |
| Nulling sink | `Actor::EndInterruptPackage` (`Actor.cpp:7991-8006`) | Sets `pCurrentPackage = 0` | When `!m_Extra.GetPackageExtra()` and `CheckforNewPackage(this, false)` finds no eligible base package (`GetPackage() == nullptr`), returns with `pCurrentPackage == nullptr`. |
| Safe siblings | `MiddleHighProcess::Update` (`MiddleHighProcess.cpp:5335-5352`), `HighProcess::Update` (`HighProcess.cpp:8453-8471`) | `YES` | Both print `"%s is done with %s"` *before* freeing/nulling `pCurrentPackage`. |

### Block 5: Step-by-Step Chronological Trigger Witness (`T0..Tk`)
- **T0:** Any packageless NPC or Creature (no base AI packages, or none matching current schedule/conditions, so `GetPackage() == nullptr` and `m_Extra.GetPackageExtra() == nullptr`) is in `LowProcess` or `MiddleLowProcess` and receives a created interrupt package (e.g., `PTYPE_COMBAT_LOW` (13) via `LowProcess::EnterCombat` or `PTYPE_FLEE` (16) or `PTYPE_ALARM` (15)).
- **T1:** The player selects this actor as the console target (`prid <refID>` -> `Interface::GetTargetREFR() == apActor`).
- **T2:** The created interrupt package advances to `PROCEDURE_DONE` (`0x2C`), entering `LowProcess::Update` (`LowProcess.cpp:3652`) or `MiddleLowProcess::Update` (`MiddleLowProcess.cpp:447`).
- **T3:** Line `3660-3661` sees `pCurrentPackage->GetIsCreated() == true` and calls `apActor->EndInterruptPackage()`. Because `IsInterruptPackage()` is `true`, `m_Extra.GetPackageExtra()` is `nullptr`, and `CheckforNewPackage(this, false)` leaves `pCurrentPackage == nullptr` (`LowProcess.cpp:2620-2629`), `EndInterruptPackage()` deletes `ppack` and returns with `this->pCurrentPackage == nullptr`.
- **T4:** Line `3662` (`if (Interface::GetTargetREFR() == apActor)`) evaluates `true`, and line `3664` executes `pCurrentPackage->GetPackType()` on `nullptr` -> deterministic `0xC0000005` crash.

### Block 6: Sibling & Ripple-Surface Inventory
- **Horizontal Siblings:**
  - `src/Oblivion/AI/MiddleLowProcess.cpp:458-464` (`MiddleLowProcess::Update`) — **IDENTICAL BUG**.
  - `src/Oblivion/AI/MiddleHighProcess.cpp:5335-5352` (`MiddleHighProcess::Update`) — SAFE (prints before `delete pCurrentPackage; pCurrentPackage = 0;`).
  - `src/Oblivion/AI/HighProcess.cpp:8453-8471` (`HighProcess::Update`) — SAFE (prints before clearing/deleting `pCurrentPackage`).
- **Sink Call-Site Siblings:** None; `EndInterruptPackage()` is not followed by an unguarded `pCurrentPackage->` read at other `LowProcess` call sites (`LowProcess.cpp:1327, 1591, 2685, 3321, 3386, 3555`).

### Block 7: Best Counter-Arguments & Open Uncertainties for Stage-3 Review
- Requires `Interface::GetTargetREFR() == apActor` (console-selected reference, standard via `prid` or console click). Note also that `EndInterruptPackage()` requires `pCurrentPackage->IsInterruptPackage() == true`, which holds for all `EnterCombat` (`13`), `Alarm` (`15`), `Flee` (`16`), `Trespass` (`17`), `MovementBlocked` (`32`), etc. created packages.

---

## EVIDENCE_PACKET: PKT-w81c5bl-03

### Block 1: Header & Deduplication Metadata
- **Packet ID:** `PKT-w81c5bl-03`
- **Merged Stage-1 Leads:** `["w8_1c5_bl-L06"]`
- **Playbook Rule & Axes:** `PB-004` (`BUFFER_ARITHMETIC`)
- **Primary Location & Symbol:** `src/Oblivion/AI/LowProcess.cpp:3412, 3577-3590, 3662-3667` (`LowProcess::Update`)
- **Impact Class:** `HEAP_STACK_OVERFLOW`
- **pr_relation:** `NONE` *(Checked `open_prs.json` and `dedup_snapshot.md`; distinct from `S-116` (OOB `PackageTypeNames` read), `S-130`/`G-188` (`Actor.cpp` `PrintActorInfo`), `S-51`/`G-174` (`Main.cpp`), and `S-146` (`PlayerCharacter.cpp`).)*

### Block 2: Defect Claim & Violated Engine Invariant
`LowProcess::Update` allocates a fixed 300-byte stack buffer `char string[300]` (`LowProcess.cpp:3412`) and formats unbounded `apActor->GetFullName()` + `packageName` into it via unchecked `sprintf` at lines `3580`, `3588`, and `3665` whenever `Interface::GetTargetREFR() == apActor`. Because `TESObjectREFR::GetFullName()` (`TESObjectREFR.cpp:4525-4535`) returns an uncapped `TESFullName` string (settable to >280 bytes via `.esp` `FULL` subrecord, `SetActorFullName`, or OBSE `SetName`, as already proven in `G-188`), targeting such an actor in console deterministically overflows the stack frame and triggers `/GS` fast-fail (`0xC0000409`). Identical unbounded `char string[300]` `sprintf` overflows exist across `MiddleLowProcess`, `MiddleHighProcess`, and `HighProcess`.

### Block 3: Verbatim Primary & Multi-Hop Code Slices

1. **Primary stack buffer & unbounded `sprintf` sites — `src/Oblivion/AI/LowProcess.cpp:3410-3414, 3577-3590, 3662-3667`:**
```cpp
void LowProcess::Update(MobileObject* apRef)
{
    char string[300];
    if (!apRef)
        return;
```
```cpp
            case 4:
                if (Interface::GetTargetREFR() == apActor)
                {
                    const char* packageName = PackageTypeNames[(SInt8)pCurrentPackage->GetPackType()];
                    sprintf(string, "%s is sleeping with %s", apActor->GetFullName(), packageName);
                    Interface::PrintLine(string);
                }
                break;
            case 5:
                if (Interface::GetTargetREFR() == apActor)
                {
                    const char* packageName = PackageTypeNames[(SInt8)pCurrentPackage->GetPackType()];
                    sprintf(string, "%s is eating with %s", apActor->GetFullName(), packageName);
                    Interface::PrintLine(string);
                }
                break;
```
```cpp
                if (Interface::GetTargetREFR() == apActor)
                {
                    const char* packageName = PackageTypeNames[(SInt8)pCurrentPackage->GetPackType()];
                    sprintf(string, "%s is done with %s", apActor->GetFullName(), packageName);
                    Interface::PrintLine(string);
                }
```

2. **Uncapped full name source — `src/TESShared/TESObjectREFR.cpp:4525-4536`:**
```cpp
const char* TESObjectREFR::GetFullName()
{
#ifdef XENON
    return TESFullName::GetFullName(data.pObjectReference);
#else
    TESForm* form = data.pObjectReference;
    TESFullName* pFullName = dynamic_cast<TESFullName*>(form);
    if (pFullName)
        return pFullName->GetFullName();
    return "";
#endif
}
```

3. **Horizontal siblings across AI process classes — `MiddleLowProcess.cpp:250, 393, 401, 463`, `MiddleHighProcess.cpp:5154-5155, 5293, 5337`, `HighProcess.cpp:7901, 8455, 9521-9524`:**
```cpp
// src/Oblivion/AI/MiddleLowProcess.cpp:248-250, 390-403, 460-465
void MiddleLowProcess::Update(MobileObject* apRef)
{
    char string[0x12C];
...
                    sprintf(string, "%s is sleeping with %s", apActor->GetFullName(), packageName);
                    sprintf(string, "%s is eating with %s", apActor->GetFullName(), packageName);
                    sprintf(string, "%s is done with %s", apActor->GetFullName(), packageName);

// src/Oblivion/AI/MiddleHighProcess.cpp:5154-5155, 5293, 5337
    char string[300];
    char stringBuffer[300];
...
                sprintf(string, "%s is sleeping ", apActor->GetFullName(), PackageTypeNames[(SInt8)this->pCurrentPackage->GetPackType()]);
                sprintf(stringBuffer, "%s is done with %s", apActor->GetFullName(), PackageTypeNames[(SInt8)pCurrentPackage->GetPackType()]);

// src/Oblivion/AI/HighProcess.cpp:7901, 8455, 9519-9526
    char string[300];
...
                        sprintf(string, "%s is done with %s", apActor->GetFullName(), PackageTypeNames[pCurrentPackage->GetPackType()]);
...
        if (Interface::GetTargetREFR() == apActor)
        {
            char string[300];
            float* pObjectPos = ((float*)&pObject->GetLocationOnReference());
            sprintf(string, "%s is wandering to object %s at x %.02f and y %.02f", apActor->GetFullName(),
                pObject->GetFullName(), (double)pObjectPos[0], (double)pObject->GetLocationOnReference().y);
            Interface::PrintLine(string);
        }
```

### Block 4: Complete Sink / Caller / Lock Audit Matrix
| Hop Role | Symbol & `file:lines` | Clears / Guards State? | Exact Observation |
|---|---|---|---|
| Primary overflow sinks | `LowProcess::Update` (`LowProcess.cpp:3412, 3580, 3588, 3665`) | `NO` | Uses unbounded `sprintf` into `char string[300]` (`~255-260` byte headroom after format literal + `packageName`). |
| Input source | `TESObjectREFR::GetFullName` (`TESObjectREFR.cpp:4525-4536`) | `NO` | Returns arbitrary-length `BSStringT` from `TESFullName` (no cap in `.esp` `FULL`, `SetActorFullName`, or OBSE `SetName`). |
| Sibling overflow sinks | `MiddleLowProcess::Update` (`MiddleLowProcess.cpp:250,393,401,463`), `MiddleHighProcess::Update` (`MiddleHighProcess.cpp:5154-5155,5293,5337`), `HighProcess.cpp:7901,8455,9523,9551,9750,9893,9935,10947` | `NO` | All use `char string[300]` / `char stringBuffer[300]` with unbounded `sprintf` (plus `HighProcess.cpp:10946-10948` runs *without* even requiring `Interface::GetTargetREFR() == apActor`!). |

### Block 5: Step-by-Step Chronological Trigger Witness (`T0..Tk`)
- **T0:** A mod `.esp` defines an NPC with a 300-byte `FULL` name (or console/script executes `SetActorFullName` with a 300-char `TESForm` name, identical to `G-188`).
- **T1:** The player opens console and targets the NPC (`prid <refID>` -> `Interface::GetTargetREFR() == apActor`) while the NPC is in `LowProcess` (or `MiddleLowProcess` / `MiddleHighProcess` / `HighProcess`).
- **T2:** On the next AI tick when the NPC runs `PROCEDURE_SLEEP` (`case 4`), `PROCEDURE_EAT` (`case 5`), or completes a package (`PROCEDURE_DONE`, `0x2C`), `LowProcess::Update` executes `sprintf(string, "%s is sleeping/eating/done with %s", apActor->GetFullName(), packageName)`.
- **T3:** `sprintf` writes `> 320` bytes into 300-byte `char string[300]`, overwriting the stack canary and saved frame -> `/GS` `0xC0000409` crash on return.

### Block 6: Sibling & Ripple-Surface Inventory
- **Horizontal Siblings (all vulnerable):**
  - `src/Oblivion/AI/MiddleLowProcess.cpp:250, 393, 401, 463` (`char string[0x12C]`)
  - `src/Oblivion/AI/MiddleHighProcess.cpp:5154-5155, 5293, 5337` (`char string[300]`, `char stringBuffer[300]`)
  - `src/Oblivion/AI/HighProcess.cpp:7901, 8455, 9521-9524, 9550-9551, 9749-9750, 9891-9894, 9934-9936, 10946-10948` (`char string[300]`; note `:10947` does not even gate on `Interface::GetTargetREFR()`!)
- **Sink Call-Site Siblings:** Already tracked separately in `G-174` (`Main.cpp`), `G-188` (`Actor.cpp`), `S-146` (`PlayerCharacter.cpp`).

### Block 7: Best Counter-Arguments & Open Uncertainties for Stage-3 Review
- Requires a `>= 275`-byte actor name (via mod `.esp` `FULL`, `SetActorFullName`, or OBSE `SetName`) and console target selection (`Interface::GetTargetREFR() == apActor`) for `LowProcess::Update` (whereas sibling `HighProcess.cpp:10947` needs no console target). Note that `G-188` (`S-130`) already proved `SetActorFullName` triggers `/GS` `0xC0000409` on `Oblivion64.exe` `81c0ecd`.

---

## EVIDENCE_PACKET: PKT-w81c5bl-04

### Block 1: Header & Deduplication Metadata
- **Packet ID:** `PKT-w81c5bl-04`
- **Merged Stage-1 Leads:** `["w8_1c5_bl-L07"]` *(distinct `GetPackageLocation()` null-deref portion only; line `2566` nullable `ExtraDataList* plist` into `Actor::DropObject` is explicitly deduplicated to `S-121` / `RIP-270` / `RIP-398`)*
- **Playbook Rule & Axes:** `PB-012` (`RAW_PTR_LIFETIME`)
- **Primary Location & Symbol:** `src/Oblivion/AI/LowProcess.cpp:2517-2567` (`LowProcess::ProcessEscort`)
- **Impact Class:** `NULL_DEREF_CRASH`
- **pr_relation:** `NONE` *(Checked `open_prs.json` and `dedup_snapshot.md`; distinct from `S-121` / `RIP-270` / `RIP-398`, which addresses `Actor::DropObject` receiving `plist == nullptr` at `:2566`.)*

### Block 2: Defect Claim & Violated Engine Invariant
In `LowProcess::ProcessEscort`, when an actor runs an item-escort package (`PTYPE_ESCORT` with an item target so `pitem != nullptr`) whose `TESPackage` has no `PLDT` location (`pPack->GetPackageLocation() == nullptr`), `TESPackage::IsActorAtLocation` (`Package.cpp:1521-1555`) falls back to `apActor`'s own package-start location and returns `true`. Execution enters `if (pitem)` (`LowProcess.cpp:2528`) and line `:2538` unconditionally dereferences `pPack->GetPackageLocation()->GetLocReference()` without a null check—even though line `:2553` in the very same block explicitly guards `if (pPack->GetPackageLocation())`—causing an immediate `0xC0000005` null pointer dereference.

### Block 3: Verbatim Primary & Multi-Hop Code Slices

1. **Primary crash site — `src/Oblivion/AI/LowProcess.cpp:2517-2568`:**
```cpp
    if (this->pCurrentPackage->IsActorAtLocation(apActor, false, -1.0f))
    {
        Actor* pactor = (pTarget && pTarget->IsActor()) ? (Actor*)pTarget : 0;
        if (pactor)
        {
            if (this->pCurrentPackage->IsActorAtLocation(pactor, false, -1.0f))
                AddToProcedureIndexRunning(apActor, 1);
        }
        else
        {
            if (pitem)
            {
                ExtraDataList* plist = 0;
                if (pitem->pExtraObjectList)
                    plist = pitem->pExtraObjectList->m_item;
                UInt32 id = 0;
                if (plist && plist->GetReferencePointer())
                    id = plist->GetReferencePointer()->GetFormID();
                TESObjectREFR* pcont = pPack->GetPackageLocation()->GetLocReference();
                if (!pcont)
                    pcont = (TESObjectREFR*)pGenericLocation;
                if (pcont && pcont->HasContainer())
                {
                    apActor->PutItemInReference(pitem->GetContainerObject(), plist, pcont, pPack->GetPackageTarget()->GetTargValue(), id);
                    AddToProcedureIndexRunning(apActor, 1);
                    if (pitem)
                        delete pitem;
                    return;
                }
                if (pitem->pExtraObjectList)
                    plist = pitem->pExtraObjectList->m_item;
                NiPoint3* ppoint = 0;
                PackageTarget* ptargactor = pPack->GetPackageTarget();
                if (pPack->GetPackageLocation())
                {
                    TESObjectREFR* pref = pPack->GetPackageLocation()->GetLocReference();
                    if (!pref)
                        pref = (TESObjectREFR*)pGenericLocation;
                    if (pref && (pref->GetObjectReference() == pXMarker || pref->GetObjectReference() == pXMarkerHeading))
                    {
                        NiPoint3 point = pref->GetLocationOnReference();
                        ppoint = new NiPoint3(point);
                    }
                }
                if (!ptargactor->GetTargReference())
                    pPack->GetPackageTarget()->GetTargValue();
                apActor->DropObject(pitem->GetContainerObject(), plist, pPack->GetPackageTarget()->GetTargValue(), ppoint, 0);
            }
            AddToProcedureIndexRunning(apActor, 1);
        }
    }
```

2. **`IsActorAtLocation` returns `true` when `pPackLoc == nullptr` — `src/TESShared/Package.cpp:909-914, 951-954, 958-963, 996-999, 1003-1014, 1521-1555`:**
```cpp
// TESPackage::GetLocationWorld (Package.cpp:909-914, 951-954)
TESWorldSpace* TESPackage::GetLocationWorld(Actor* apActor)
{
    TESWorldSpace* pretworld = 0;
    PackageLocation* ploc = pPackLoc;
    if (ploc && ploc->GetLocType() != PLT_CURRLOC)
    { ... }
    else if (apActor)
        pretworld = apActor->GetPackageStartLocationWorld();
    return pretworld;
}

// TESPackage::GetLocationCell (Package.cpp:958-963, 996-999)
TESObjectCELL* TESPackage::GetLocationCell(Actor* apActor)
{
    TESObjectCELL* pRetCell = 0;
    PackageLocation* pLoc = pPackLoc;
    if (pLoc && pLoc->GetLocType() != PLT_CURRLOC)
    { ... }
    else if (apActor)
        pRetCell = apActor->GetPackageStartLocationInteriorCell();
    return pRetCell;
}

// TESPackage::GetLocationCoord (Package.cpp:1003-1014)
const NiPoint3 TESPackage::GetLocationCoord(Actor* apActor)
{
    NiPoint3 locPt = NiPoint3::ZERO;
    PackageLocation* pLoc = pPackLoc;
    if (!pLoc || pLoc->GetLocType() == PLT_CURRLOC)
    {
        if (apActor)
            locPt = apActor->GetPackageStartLocationCoord();
#if OBLIVION_VERSION >= OBLIVION_1_2_0214
        return locPt;
#endif
    }
```

3. **Caller dispatch — `src/Oblivion/AI/LowProcess.cpp:3640-3649` & `src/Oblivion/AI/MiddleLowProcess.cpp:442-444`:**
```cpp
// LowProcess.cpp:3640-3649
            case 7:
                switch ((SInt8)pCurrentPackage->GetPackType())
                {
                case PTYPE_FOLLOW:
                case PTYPE_ESCORT:
                case PTYPE_ACCOMPANY:
                case PTYPE_FLEE:
                    ProcessEscort(apActor);
                    break;
                }
                break;
```

### Block 4: Complete Sink / Caller / Lock Audit Matrix
| Hop Role | Symbol & `file:lines` | Clears / Guards State? | Exact Observation |
|---|---|---|---|
| Caller | `LowProcess::Update` (`LowProcess.cpp:3640-3649`), `MiddleLowProcess::Update` (`MiddleLowProcess.cpp:443`), `LowProcess::ProcessAquire` (`LowProcess.cpp:1506`) | `NO` | None check `GetPackageLocation() != nullptr` before invoking `ProcessEscort`. |
| Location check | `TESPackage::IsActorAtLocation` (`Package.cpp:1521-1555`) | `YES` (tolerates null `pPackLoc`) | Falls back to actor's own package start location (`GetLocationWorld/Cell/Coord`), returning `true` when `pPackLoc == nullptr`. |
| Crash site | `LowProcess::ProcessEscort` (`LowProcess.cpp:2538`) | `NO` | Dereferences `pPack->GetPackageLocation()->GetLocReference()` with no null guard despite line `:2553` checking `if (pPack->GetPackageLocation())`. |
| Deduplicated sibling sink | `LowProcess::ProcessEscort` (`LowProcess.cpp:2566`) | `NO` | Passing nullable `plist` into `Actor::DropObject` is already tracked in `S-121` (`RIP-270`, `RIP-398`). |

### Block 5: Step-by-Step Chronological Trigger Witness (`T0..Tk`)
- **T0:** A mod `.esp` defines an Escort package (`PTYPE_ESCORT`, `Procedure_EscortObject`) targeting an item (`PTT_OBJECT` or non-actor `PTT_REFERENCE`) with no `PLDT` location subrecord (`pPack->GetPackageLocation() == nullptr`, permitted by `TESPackage::Load` and valid for `PLT_CURRLOC`-equivalent packages).
- **T1:** A Low- or MiddleLow-process NPC carrying that item evaluates the package (`apActor->GetItemBeingEscorted()` returns non-null `pitem`).
- **T2:** `LowProcess::Update` (`:3647`) or `LowProcess::ProcessAquire` (`:1506`) calls `LowProcess::ProcessEscort(apActor)`.
- **T3:** `pCurrentPackage->IsActorAtLocation(apActor, false, -1.0f)` (`:2517`) uses the actor's start location (`Package.cpp:951, 996, 1007`) and returns `true`.
- **T4:** `pactor` is `nullptr` (item target), `pitem` is non-null, and line `:2538` executes `pPack->GetPackageLocation()->GetLocReference()` on `nullptr` -> immediate `0xC0000005` crash.

### Block 6: Sibling & Ripple-Surface Inventory
- **Horizontal Siblings:** `MiddleHighProcess::ProcessEscort` and `HighProcess::ProcessEscort` (also queued in `RIP-268`/`RIP-269`/`RIP-398` for `S-121`) should be checked in their respective slices for the same `GetPackageLocation()->GetLocReference()` omission.
- **Sink Call-Site Siblings:** `LowProcess::ProcessEscort:2566` (`DropObject` null `plist`) is already tracked under `S-121` (`RIP-270`, `RIP-398`).

### Block 7: Best Counter-Arguments & Open Uncertainties for Stage-3 Review
- Requires an item-escort package (`PTYPE_ESCORT` with non-actor target) that omits `PLDT` (`pPackLoc == nullptr`), which is uncommon in vanilla CS (CS typically emits `PLDT` for Escort packages unless edited/omitted by a mod or `PLT_CURRLOC` cleared). Also note `pPack->GetPackageTarget()` at `:2543, 2564, 2566` is effectively non-null whenever `pitem` is non-null (both `GetItemBeingEscorted()` and `SetTargetForPackage()` require `pPackTarg != nullptr`), so `:2538` `GetPackageLocation()` is the sole reachable null dereference here.

---

## EVIDENCE_PACKET: PKT-w81c5bl-05

### Block 1: Header & Deduplication Metadata
- **Packet ID:** `PKT-w81c5bl-05`
- **Merged Stage-1 Leads:** `["w8_1c5_bl-L09"]`
- **Playbook Rule & Axes:** `PB-012` (`RAW_PTR_LIFETIME`)
- **Primary Location & Symbol:** `src/Oblivion/AI/LowProcess.cpp:1248-1288` (`LowProcess::ProcessCombat`)
- **Impact Class:** `NULL_DEREF_CRASH`
- **pr_relation:** `NONE` *(Checked `open_prs.json` and `dedup_snapshot.md`; untouched by any open PR or existing `S-*`/`G-*` issue.)*

### Block 2: Defect Claim & Violated Engine Invariant
`LowProcess::ProcessCombat` contains two distinct null-pointer dereferences inside its combat-round loop:
1. Line `1275` calls `ptarget->SetCurrentTarget(apActor)` *one line before* `if (ptarget && !ptarget->IsDead(0))` (`:1276`). `Actor::SetCurrentTarget` (`Actor.cpp:2363-2367`) reads `this->pCurrentProcess` without a null-`this` guard (not `FP-011`), faulting whenever `pTarget` is `nullptr` or non-`Actor` while `apActor->IsInCombat(1)` remains `true` (e.g., an actor carrying a `CombatController` `PTYPE_COMBAT` package without a `PackageTarget`, or an `EndInterruptPackage()` restoring an outer combat package with null/non-actor `ExtraPackage::pTarg`).
2. Lines `1279` and `1286` invoke virtual methods on `ptarget->GetCurrentAIProcess()` (`EnterCombat` and `ComputeLastTimeProcessed`) without checking `GetCurrentAIProcess() != nullptr`, crashing whenever `ptarget` is a disabled/processless actor (where `IsDead(0)` and `IsInCombat(1)` are both `false`) or is disabled mid-round during `ptarget->PerformOneRoundofCombat()`.

### Block 3: Verbatim Primary & Multi-Hop Code Slices

1. **Primary crash sites — `src/Oblivion/AI/LowProcess.cpp:1248-1288`:**
```cpp
void LowProcess::ProcessCombat(Actor* apActor)
{
    if (!pTarget)
        SetTargetForPackage(apActor);
    if (pTarget)
    {
        if (!pCurrentPackage->IsActorAtRefTarget(apActor))
        {
            ProcessFollow(apActor, 0, -1, 0);
            return;
        }
    }
    if (pTarget == pPlayer && pPlayer->IsSleepingorResting() && !pPlayer->btransporting)
    {
        pPlayer->SetSleeping(0, true);
        AddToProcedureIndexRunning(apActor, -1);
        return;
    }
    SInt32 inumber = (SInt32)(fCombatRoundAmount.uValue.f * 4.0f);
    bool bflag = false;
    Actor* ptarget = 0;
    if (inumber)
    {
        do
        {
            if (apActor->IsDead(0))
                break;
            apActor->PerformOneRoundofCombat();
            if (!apActor->IsInCombat(1))
                break;
            ptarget = dynamic_cast<Actor*>(pTarget);
            ptarget->SetCurrentTarget(apActor);
            if (ptarget && !ptarget->IsDead(0))
            {
                if (!ptarget->IsInCombat(1))
                    ptarget->GetCurrentAIProcess()->EnterCombat(ptarget, apActor, 0, 0, 0, 0, 0, 0, 0, 1);
                ptarget->PerformOneRoundofCombat();
                bflag = true;
            }
        } while (--inumber);
    }
    if (bflag)
        ptarget->GetCurrentAIProcess()->ComputeLastTimeProcessed();
}
```

2. **Non-null-guarded `this` read in `Actor::SetCurrentTarget` — `src/Oblivion/AI/Actor.cpp:2363-2367`:**
```cpp
void Actor::SetCurrentTarget(TESObjectREFR* apRef)
{
    if (pCurrentProcess)
        pCurrentProcess->SetTarget(apRef);
}
```

3. **`Actor::IsInCombat` and `Actor::PerformOneRoundofCombat` — `src/Oblivion/AI/Actor.cpp:1327-1337, 1371-1384`:**
```cpp
bool Actor::IsInCombat(bool abSittingCheck)
{
    if (!pCurrentProcess)
        return false;
    if (!GetHorse() && abSittingCheck && this->pCurrentProcess->GetSitSleepState())
        return false;
    TESPackage* ppack = pCurrentProcess->pCurrentPackage;
    if (ppack && (ppack->GetPackType() == TESPackage::kType_Combat || ppack->GetPackType() == 0x0D))
        return true;
    return false;
}
...
void Actor::PerformOneRoundofCombat()
{
    if (GetCombatController())
    {
        CombatController::PerformOneRoundofCombat(this);
        return;
    }
    SInt32 iround;
    if (pCurrentProcess->GetProcessLevel() == PROCESS_TYPE_MIDDLE_HIGH)
        iround = 1;
    else
        iround = this->pCurrentProcess->GetProcessLevel() == PROCESS_TYPE_MIDDLE_LOW ? 2 : 4;
    pCurrentProcess->PerformOneRoundofCombat(this, iround);
}
```

### Block 4: Complete Sink / Caller / Lock Audit Matrix
| Hop Role | Symbol & `file:lines` | Clears / Guards State? | Exact Observation |
|---|---|---|---|
| Caller | `LowProcess::Update` (`LowProcess.cpp:3651`), `MiddleLowProcess::Update` (`MiddleLowProcess.cpp:362`) | `NO` | Dispatches `case 9: ProcessCombat(apActor);` whenever `Procedure_Action == 9`. |
| Crash site 1 | `LowProcess::ProcessCombat` (`LowProcess.cpp:1274-1276`) | `NO` | Calls `ptarget->SetCurrentTarget(apActor)` before checking `if (ptarget && ...)`. |
| Callee 1 | `Actor::SetCurrentTarget` (`Actor.cpp:2363-2367`) | `NO` | Reads `this->pCurrentProcess` without `if (this)` (faults with `0xC0000005` on `this == nullptr`; not `FP-011`). |
| Crash site 2 | `LowProcess::ProcessCombat` (`LowProcess.cpp:1279, 1286`) | `NO` | Calls virtual `EnterCombat` and `ComputeLastTimeProcessed` on `ptarget->GetCurrentAIProcess()` without null checks; `IsInCombat(1)` (`Actor.cpp:1329`) returns `false` when `!pCurrentProcess`, driving execution directly into line `:1279`. |

### Block 5: Step-by-Step Chronological Trigger Witness (`T0..Tk`)
- **Path A (Disabled target — `:1279`):**
  - **T0:** Unloaded/Low-process actor `A` enters low combat (`LowProcess::EnterCombat(A, B, ...)`) against actor `B` (creating `PTYPE_COMBAT_LOW` with `PackageTarget = B`).
  - **T1:** Before or between combat ticks, `B` is disabled (`B.Disable` via quest script or console), which sets `B->pCurrentProcess = nullptr` while keeping `B->IsDead(0) == false` and `B->IsInCombat(1) == false` (`Actor.cpp:1329`).
  - **T2:** `LowProcess::Update` calls `ProcessCombat(A)` (`LowProcess.cpp:1248`). `A->PerformOneRoundofCombat()` damages `B` (not yet dead, so `A->IsInCombat(1)` stays `true`).
  - **T3:** Line `:1274` gets `ptarget = B`, `:1276` sees `ptarget && !ptarget->IsDead(0)`, `:1278` sees `!ptarget->IsInCombat(1)` (`true` because `B->pCurrentProcess == nullptr`), and line `:1279` executes `B->GetCurrentAIProcess()->EnterCombat(...)` on `nullptr` -> immediate `0xC0000005` crash.
- **Path B (Null `pTarget` before guard — `:1275`):**
  - **T0:** Actor `A` transitions from `HighProcess`/`MiddleHighProcess` to `LowProcess` while carrying a `PTYPE_COMBAT` (`CombatController`) package whose `LowProcess::pTarget` is `nullptr` (or whose `pTarget` was cleared/is non-Actor, while `CombatController` keeps `IsInCombat(1) == true`).
  - **T1:** `ProcessCombat(A)` (`:1250`) calls `SetTargetForPackage(A)`, which returns early because `CombatController` has no `PackageTarget`, leaving `pTarget == nullptr`.
  - **T2:** `A->PerformOneRoundofCombat()` dispatches to `CombatController::PerformOneRoundofCombat(A)` (`Actor.cpp:1375`); `A->IsInCombat(1)` remains `true`.
  - **T3:** Line `:1274` evaluates `ptarget = dynamic_cast<Actor*>(nullptr)` -> `nullptr`, and line `:1275` calls `ptarget->SetCurrentTarget(A)` -> immediate `0xC0000005` crash reading `this->pCurrentProcess`.

### Block 6: Sibling & Ripple-Surface Inventory
- **Horizontal Siblings:** `MiddleLowProcess` inherits `LowProcess::ProcessCombat` directly (`MiddleLowProcess.cpp:362`), sharing both crash sites.
- **Sink Call-Site Siblings:** `LowProcess::PerformOneRoundofCombat` (`LowProcess.cpp:3333`) guards `if (!ptarget || ptarget->IsDead(false))` but also never checks `ptarget->GetDisabled()` or `ptarget->GetCurrentAIProcess()`.

### Block 7: Best Counter-Arguments & Open Uncertainties for Stage-3 Review
- For Path A (`:1279`), Stage 3 should verify whether `Disable()` on `B` calls `ReferDestructorNullOut` (it does not destroy `B`, only disables it and tears down `B->pCurrentProcess`, leaving `A->pTarget == B` and `PackageTarget == B` intact — wait: `ProcessLists::CleanUpOtherMobileObjects` / `MovetoNoProcess` may be worth confirming for whether `Disable` scrubs other actors' `pTarget`). For Path B (`:1275`), Stage 3 should verify whether `MovetoLow` converts `PTYPE_COMBAT` (`CombatController`) into `PTYPE_COMBAT_LOW` or preserves it; even if `PTYPE_COMBAT` is converted, `:1275` still crashes if `EndInterruptPackage()` inside `PerformOneRoundofCombat()` restores an outer combat package with `pTarget == nullptr` or if `ProcessCombat` runs while `pTarget == nullptr` (e.g., `pTarget == pPlayer` after `pTarget` cleared).

---

## EVIDENCE_PACKET: PKT-w81c5bl-06

### Block 1: Header & Deduplication Metadata
- **Packet ID:** `PKT-w81c5bl-06`
- **Merged Stage-1 Leads:** `["w8_1c5_bl-L12"]`
- **Playbook Rule & Axes:** `PB-012` (`RAW_PTR_LIFETIME`)
- **Primary Location & Symbol:** `src/Oblivion/AI/LowProcess.cpp:2683-2726` (`LowProcess::CheckforNewPackage`)
- **Impact Class:** `NULL_DEREF_CRASH`
- **pr_relation:** `NONE` *(Checked `open_prs.json` and `dedup_snapshot.md`; untouched by any open PR or existing `S-*`/`G-*` issue.)*

### Block 2: Defect Claim & Violated Engine Invariant
In `LowProcess::CheckforNewPackage` (inherited by `MiddleLowProcess`), when an actor finishes a non-created scheduled package (`ppack != nullptr`, `bflag = true`, `bDone = true`), line `2690` calls `SetCurrentPackage(apActor)` -> `apActor->GetPackage()`. When no package in the actor's `AIPackList` matches the new time/conditions, `this->pCurrentPackage` becomes `nullptr`. Line `2691` (`if (!ppack || ppack == this->pCurrentPackage)`) evaluates **false** (`ppack != nullptr` and `ppack != nullptr`), allowing execution to fall past two null-guarded checks (`:2714`, `:2722`) straight into **line `2725` (`if (this->pCurrentPackage->IsActorAtLocation(apActor, false, -1.0f))`)**, causing an immediate `0xC0000005` null pointer dereference.

### Block 3: Verbatim Primary & Multi-Hop Code Slices

1. **Primary crash site — `src/Oblivion/AI/LowProcess.cpp:2681-2730`:**
```cpp
        if (!bDone && (!abFlag || ppack->IsScriptPackage()))
            return bflag;
        if (ppack->GetIsCreated())
        {
            apActor->EndInterruptPackage();
            if (this->pCurrentPackage && ppack == this->pCurrentPackage)
                delete ppack;
            ppack = 0;
        }
        SetCurrentPackage(apActor);
        if (!ppack || ppack == this->pCurrentPackage)
        {
            bflag = false;
            return bflag;
        }
        if (ppack->GetPCContinue() && pPlayer->GetParentCell() == apActor->GetParentCell())
        {
            if (this->iCurrentProcedureIndex)
                SetContinuingPackage(1);
            this->pCurrentPackage = ppack;
            return false;
        }
        this->fPackageStartTime = fHour;
        this->iCurrentProcedureIndex = 0;
        if (!bflag)
            return bflag;
    }
    if (ppack && this->pCurrentPackage != ppack)
    {
        if (ppack->GetLockDoorsAtEnd())
            pDataHandler->EnumReferencesCloseToPoint(apActor->GetParentCell(), apActor->GetLocationOnReference(), 5000.0f, apActor->GetLocationOnReference(), 5000.0f, LowProcess::LockDoorsatLocation, (intptr_t)apActor);
        else if (ppack->GetUnlockDoorsAtEnd())
            pDataHandler->EnumReferencesCloseToPoint(apActor->GetParentCell(), apActor->GetLocationOnReference(), 5000.0f, apActor->GetLocationOnReference(), 5000.0f, LowProcess::UnLockDoorsatLocation, (intptr_t)apActor);
    }
    if (this->pCurrentPackage && this->pCurrentPackage != ppack)
    {
        if (this->pCurrentPackage->GetLockDoorsAtStart())
            pDataHandler->EnumReferencesCloseToPoint(apActor->GetParentCell(), apActor->GetLocationOnReference(), 5000.0f, apActor->GetLocationOnReference(), 5000.0f, LowProcess::LockDoorsatLocation, (intptr_t)apActor);
        else if (this->pCurrentPackage->GetUnlockDoorsAtStart())
            pDataHandler->EnumReferencesCloseToPoint(apActor->GetParentCell(), apActor->GetLocationOnReference(), 5000.0f, apActor->GetLocationOnReference(), 5000.0f, LowProcess::UnLockDoorsatLocation, (intptr_t)apActor);
    }
    if (this->pCurrentPackage && (ppack != this->pCurrentPackage || !apActor->GetCurrentTarget())
        && this->pCurrentPackage->IsTargetAnActor() && this->pCurrentPackage->GetPackType())
        this->pCurrentPackage->SetEscortTargetForPackage(apActor);
    if (this->pCurrentPackage->IsActorAtLocation(apActor, false, -1.0f))
        apActor->UnlockLockDoorsProcedure();
```

2. **`SetCurrentPackage` assigning nullable `apActor->GetPackage()` — `src/Oblivion/AI/LowProcess.cpp:3765-3774` & `src/TESShared/TESAIForm.cpp:290-311`:**
```cpp
void LowProcess::SetCurrentPackage(Actor* apActor)
{
    UInt32 uiFormID;
    TESPackage* pnewPackage = apActor->GetPackage();
    if (pCurrentPackage && pnewPackage != pCurrentPackage && (!pnewPackage || !(uiFormID = pnewPackage->GetFormID(), pDataHandler->IsFormIDCreated(uiFormID))))
        apActor->RemoveChange(CHANGE_ACTOR_NONSAVED_PACKAGE | CHANGE_ACTOR_INTERRUPT_PACKAGE);
    this->pCurrentPackage = pnewPackage;
    if (pnewPackage && (!pnewPackage->GetPackageLocation() || pnewPackage->GetPackageLocation()->GetLocType() == PLT_CURRLOC))
        apActor->SetPackageStartLocation(apActor->GetWorldSpace(), apActor->GetParentCell(), apActor->GetLocationOnReference(), apActor->GetData()->Angle.z);
}
```
```cpp
TESPackage* TESAIForm::GetCurrentPackage(Actor* apActor)
{
    TESPackage* pPackage = 0;
    if (apActor)
    {
        TESActorBase* pactorbase = apActor->GetActorBase(true);
        if (pactorbase)
        {
            TESAIForm* paiform = pactorbase;
            if (paiform)
            {
                if (paiform->AIPackList.IsEmpty())
                {
                    paiform = apActor->GetActorBase(false);
                }
                if (paiform)
                    pPackage = paiform->AIPackList.FindCurrentPackage(apActor);
            }
        }
    }
    return pPackage;
}
```

3. **Caller also dereferencing `pCurrentPackage` on `true` return — `src/Oblivion/AI/LowProcess.cpp:3419-3428`:**
```cpp
        if (CheckforNewPackage(apActor, false))
        {
            ClearCurrentDataforProcess(apActor);
            ppack = this->pCurrentPackage;
            apActor->AlertAccompanyToPackageChange();
            SetLocationForPackage(apActor);
            PackageTarget* ptarget = pCurrentPackage->GetPackageTarget();
            if (ptarget && ptarget->GetTargType())
                iNumberItemsActivate = ptarget->GetTargValue();
        }
```

### Block 4: Complete Sink / Caller / Lock Audit Matrix
| Hop Role | Symbol & `file:lines` | Clears / Guards State? | Exact Observation |
|---|---|---|---|
| Caller 1 | `LowProcess::Update` (`LowProcess.cpp:3419-3428`) | `NO` | Also dereferences `pCurrentPackage->GetPackageTarget()` at `:3425` without null check if `CheckforNewPackage` returns `true` with `pCurrentPackage == nullptr`. |
| Caller 2 | `MiddleLowProcess::Update` (`MiddleLowProcess.cpp:258-264`) | `YES` (`SetLocationForPackage` checks `!pCurrentPackage`) | Calls inherited `LowProcess::CheckforNewPackage(apActor, false)` at `:258`. |
| Package lookup | `LowProcess::SetCurrentPackage` (`LowProcess.cpp:3765-3774`) -> `TESAIForm::GetCurrentPackage` (`TESAIForm.cpp:290-311`) | `YES` (returns `nullptr`) | Legitimately assigns `this->pCurrentPackage = nullptr` whenever no schedule/condition matches (e.g., time window ends or quest stage changes with no default fallback package, or `RemoveScriptPackage`). |
| Crash site | `LowProcess::CheckforNewPackage` (`LowProcess.cpp:2691, 2725`) | `NO` | `:2691` checks `!ppack || ppack == this->pCurrentPackage` (misses `!this->pCurrentPackage`); `:2714` and `:2722` guard `if (this->pCurrentPackage && ...)`, then `:2725` dereferences `this->pCurrentPackage->IsActorAtLocation(...)` unconditionally. |

### Block 5: Step-by-Step Chronological Trigger Witness (`T0..Tk`)
- **T0:** An unloaded (`LowProcess` or `MiddleLowProcess`) NPC has a scheduled or quest-conditioned AI package `P` (e.g., active 08:00–16:00 or `GetStage == 10`) and no fallback package matching outside that window (or receives `AddScriptPackage P` followed by `RemoveScriptPackage` / `evp`).
- **T1:** While `P` is active (`this->pCurrentPackage == P`), time advances past 16:00 (or quest stage advances / `RemoveScriptPackage` runs), so `P` finishes (`bflag = true; bDone = true;`).
- **T2:** `LowProcess::Update` (`:3419`) or `MiddleLowProcess::Update` (`:258`) invokes `LowProcess::CheckforNewPackage(apActor, false)`.
- **T3:** Line `:2690` calls `SetCurrentPackage(apActor)` -> `apActor->GetPackage()` returns `nullptr` -> `this->pCurrentPackage = nullptr`.
- **T4:** Line `:2691` (`if (!ppack || ppack == this->pCurrentPackage)`) is `false` (`P != nullptr`). Lines `:2714` and `:2722` skip because `this->pCurrentPackage == nullptr`.
- **T5:** Line `:2725` unconditionally executes `this->pCurrentPackage->IsActorAtLocation(apActor, false, -1.0f)` on `nullptr` -> immediate `0xC0000005` crash (`LowProcess::Update:3425` would likewise crash on `pCurrentPackage->GetPackageTarget()` if `:2725` returned `true`).

### Block 6: Sibling & Ripple-Surface Inventory
- **Horizontal Siblings:**
  - `MiddleLowProcess` inherits `LowProcess::CheckforNewPackage` directly (`MiddleLowProcess.cpp:258`).
  - `MiddleHighProcess::CheckforNewPackage` (`MiddleHighProcess.cpp:2634`) and `HighProcess::CheckforNewPackage` (`HighProcess.cpp:1680`) have separate implementations to audit in their own slices.
- **Sink Call-Site Siblings:**
  - `LowProcess::Update` (`LowProcess.cpp:3425`): `pCurrentPackage->GetPackageTarget()` is also unguarded whenever `CheckforNewPackage` returns `true`.
  - Secondary hazard in `LowProcess::CheckforNewPackage:2685-2690`: when `ppack->GetIsCreated()` is true and `!ppack->IsInterruptPackage()` (e.g., created `PTYPE_FOLLOW`), `delete ppack;` frees `this->pCurrentPackage` without nulling it before `SetCurrentPackage(apActor)` calls `apActor->GetPackage()`.

### Block 7: Best Counter-Arguments & Open Uncertainties for Stage-3 Review
- Any NPC with an always-true fallback `Wander` package in `AIPackList` will have `GetPackage() != nullptr`; however, quest-stage-gated NPCs, scripted package removals (`AddScriptPackage` -> `RemoveScriptPackage`), and modded NPCs with non-24-hour schedules routinely return `nullptr` from `TESAIForm::GetCurrentPackage` (which is why `:2620-2623`, `:2714`, `:2722`, and `SetCurrentPackage:3772` all explicitly null-check `pCurrentPackage`).

---

## EVIDENCE_PACKET: PKT-w81c5bl-07

### Block 1: Header & Deduplication Metadata
- **Packet ID:** `PKT-w81c5bl-07`
- **Merged Stage-1 Leads:** `["w8_1c5_bl-L13"]`
- **Playbook Rule & Axes:** `PB-001` (`RAW_PTR_LIFETIME`)
- **Primary Location & Symbol:** `src/Oblivion/AI/LowProcess.cpp:2080-2146` (`LowProcess::EvaluateReferenceforAquire`) -> `src/Oblivion/AI/MiddleHighProcess.cpp:4044-4102` (`MiddleHighProcess::ProcessBuyObject`)
- **Impact Class:** `UAF_CRASH`
- **pr_relation:** `NONE` *(Checked `open_prs.json` and `dedup_snapshot.md`; `viblivion` already applied `#ifdef VIBLIVION` `Tes4LiveBuyExtra` to `HighProcess.cpp:3334,3402,3412` for this exact UAF, but missed `MiddleHighProcess.cpp:4094`.)*

### Block 2: Defect Claim & Violated Engine Invariant
`LowProcess::EvaluateReferenceforAquire` (`LowProcess.cpp:2084, 2142`) caches raw un-refcounted `ExtraDataList*` pointers—either a ground reference's `apRef->GetExtra()` or an inventory stack's `pitem->GetExtraDataList()->GetItem()`—in `ObjectstoAquire::pExtra`. These entries persist across frames in `ObjectList` / `pAquireObject` / `pSavedAquireObject` while the actor travels to buy the item, and `ClearObjectFromAquireList` never scrubs `pExtra` when a seller's inventory item is sold, eaten, equipped, or merged. While `viblivion` explicitly fixed this exact UAF crash in `HighProcess::ProcessBuyObject` via `#ifdef VIBLIVION` `Tes4LiveBuyExtra` (`HighProcess.cpp:3331-3350`), **`MiddleHighProcess::ProcessBuyObject` (`MiddleHighProcess.cpp:4044-4102`) remains completely unpatched—and worse, executes `pRef->Activate(...)` (`:4080`) or `pact->RemoveItem(...)` (`:4085`) *before* passing the raw `pAquireObject->pExtra` to `Script::SetActionFlag` (`:4094`)**, guaranteeing a same-tick UAF whenever `Activate`/`RemoveItem` frees or moves the item's `ExtraDataList` in addition to the cross-frame merge/consume UAF window.

### Block 3: Verbatim Primary & Multi-Hop Code Slices

1. **Raw `ExtraDataList*` field declaration — `src/Oblivion/AI/LowProcess.h:51-67`:**
```cpp
struct ObjectstoAquire
{
    ObjectstoAquire() throw();

    TESObjectREFR* pRef;    // 00. Name src: OR PDB
    TESBoundObject* pObject;  // 04. Name src: OR PDB
    SInt32 istealvalue;           // 08. Name src: OR PDB
    SInt32 ikillvalue;           // 0C. Name src: OR PDB
    SInt32 iamount;         // 10. Name src: OR PDB
    SInt32 iWantValue;           // 14. Name src: OR PDB
    ExtraDataList* pExtra;  // 18. Name src: OR PDB
    AQUIRE_TYPE eType;           // 1C. Name src: OR PDB
};
```

2. **Creation / raw `pExtra` capture — `src/Oblivion/AI/LowProcess.cpp:2077-2087, 2121-2146`:**
```cpp
    if (badd)
    {
        ObjectstoAquire* pObject = new ObjectstoAquire;
        pObject->pObject = apRef->GetObjectReference();
        pObject->pRef = apRef;
        pObject->iamount = apRef->GetExtra()->GetCount();
        pObject->eType = AQUIRE_TYPE_NOOWNED_GROUND;
        pObject->pExtra = apRef->GetExtra();
        pProcess->TempObjectList.Append(pObject);
    }
```
```cpp
    SInt32 iamount = apRef->GetInventoryCount(false);
    for (SInt32 i = 0; i < iamount; i++)
    {
        ItemChange* pitem = apRef->GetInventoryItem(i, false);
        if (!pitem)
            continue;
        if (!pitem->GetWorn(false) && ((pProcess->eFormType && TESPackage::FormMatchesPackageObjectType(pitem->GetContainerObject(), (PACKAGE_OBJECT_TYPE)pProcess->eFormType)) || (pProcess->pObjecttoAquire && (TESForm*)pProcess->pObjecttoAquire == pitem->GetContainerObject()) || (!pProcess->eFormType && !pProcess->pObjecttoAquire))
            && apRef->GetSpace() == actor->GetSpace())
        {
            ObjectstoAquire* pObject = new ObjectstoAquire;
            pObject->pObject = pitem->GetContainerObject();
            pObject->pRef = apRef;
            pObject->eType = AQUIRE_TYPE_NOOWNED_CONTAINER;
            if (TESContainer* refContainer = apRef->HasContainer())
            {
                InventoryChanges* pchange = InventoryChanges::GetInventoryChanges(apRef, refContainer);
                if (pchange)
                    pObject->iamount = pchange->GetObjectCount(pObject->pObject);
            }
            else
                pObject->iamount = 1;
            pProcess->TempObjectList.Append(pObject);
            if (pitem->GetExtraDataList())
                pObject->pExtra = pitem->GetExtraDataList()->GetItem();
        }
        delete pitem;
    }
```

3. **Unpatched UAF consumer (executes `Activate`/`RemoveItem` BEFORE `SetActionFlag(..., pExtra)`) — `src/Oblivion/AI/MiddleHighProcess.cpp:4070-4102`:**
```cpp
        if (!DidPathingFail())
        {
            Actor* pact = 0;
            if (!((ObjectstoAquire*)pAquireObject)->pRef->IsActor())
            {
                TESNPC* npc = dynamic_cast<TESNPC*>(((ObjectstoAquire*)pAquireObject)->pRef->GetOwner());
                if (npc)
                    pact = g_processManager.GetActorRefInHigh((TESNPC*)npc);
                ((ObjectstoAquire*)pAquireObject)->pRef->Activate(apActor, 0, ((ObjectstoAquire*)pAquireObject)->pObject, 1);
            }
            else
            {
                pact = (Actor*)pTarget;
                pact->RemoveItem(((ObjectstoAquire*)pAquireObject)->pObject, 0, 1, 0, 0, apActor, 0, 0, 1, 0);
            }
            if (pact)
            {
                SInt32 ivalue = TESValueForm::GetFormValue((TESForm*)((ObjectstoAquire*)pAquireObject)->pObject);
                apActor->PayGoldToActor(apActor, ivalue * ((ObjectstoAquire*)pAquireObject)->iamount);
            }
            Script::SetActionFlag(pact, ((ObjectstoAquire*)pAquireObject)->pExtra, 0x4000);
        }
        if (pAquireObject)
            ::operator delete((void*)pAquireObject);
        pTarget = 0;
        pAquireObject = 0;
        this->bCompleteMovement = 0;
        return;
```

4. **Viblivion's own proof-of-bug patch in `HighProcess.cpp:3331-3350, 3401-3417` (missing `MiddleHighProcess.cpp:4094`):**
```cpp
#ifdef VIBLIVION
// The buy entry's extra list, if it still belongs to the seller: the stack it came from can be sold, eaten or merged
// while the buyer walks over, and a freed list crashed the script action flag.
static ExtraDataList* Tes4LiveBuyExtra(ObjectstoAquire* apEntry)
{
    ExtraDataList* pExtra = apEntry->pExtra;
    TESObjectREFR* pRef = apEntry->pRef;
    if (!pExtra || !pRef)
        return 0;
    if (pExtra == pRef->GetExtra())
        return pExtra;
    InventoryChanges* pInventory = pRef->GetExtra()->GetContainerChanges();
    ItemChange* pItem = pInventory ? pInventory->GetObjectInList(apEntry->pObject, true, 0) : 0;
    for (BSSimpleList<ExtraDataList*>* p = pItem ? pItem->pExtraObjectList : 0; p; p = p->m_pkNext)
        if (p->m_item == pExtra)
            return pExtra;
    fprintf(stderr, "AI: buy target's extra list is gone (%08x), action flag skipped\n", pRef->GetFormID());
    return 0;
}
#endif
...
#ifdef VIBLIVION
                Script::SetActionFlag(pact, Tes4LiveBuyExtra((ObjectstoAquire*)pAquireObject), 0x4000);
#else
                Script::SetActionFlag(pact, ((ObjectstoAquire*)pAquireObject)->pExtra, 0x4000);
#endif
                pact->RemoveItem(((ObjectstoAquire*)pAquireObject)->pObject, 0, 1, 0, 0, apActor, 0, 0, 1, 0);
```

### Block 4: Complete Sink / Caller / Lock Audit Matrix
| Hop Role | Symbol & `file:lines` | Clears / Guards State? | Exact Observation |
|---|---|---|---|
| Writer | `LowProcess::EvaluateReferenceforAquire` (`LowProcess.cpp:2084, 2142`) | `NO` | Stores raw `apRef->GetExtra()` or `ItemChange::pExtraObjectList->m_item` into `ObjectstoAquire::pExtra`. |
| Teardown scrub | `LowProcess::ClearObjectFromAquireList` (`LowProcess.cpp:898-975`) | `NO` | Only matches `pobj->pRef`, never tracks or clears `pobj->pExtra` when inventory stacks are removed/consumed/merged. |
| Fixed consumer | `HighProcess::ProcessBuyObject` (`HighProcess.cpp:3334, 3402, 3412`) | `YES` (`#ifdef VIBLIVION`) | Re-validates `pExtra` via `Tes4LiveBuyExtra` *before* calling `Activate` / `RemoveItem`. |
| Unfixed crash consumer | `MiddleHighProcess::ProcessBuyObject` (`MiddleHighProcess.cpp:4074-4095`) | `NO` | Calls `Activate` (`:4080`) / `RemoveItem` (`:4085`) *before* passing raw `pAquireObject->pExtra` directly into `Script::SetActionFlag` (`:4094`) with no `Tes4LiveBuyExtra` validation. |
| Other consumer | `HighProcess::CreateWeaponAquireList` (`HighProcess.cpp:1484-1488`) | `YES` (same-tick) | Uses `pitem->pExtra` synchronously right after `EvaluateOrderAquireList` (same frame). |

### Block 5: Step-by-Step Chronological Trigger Witness (`T0..Tk`)
- **T0:** An NPC in `MiddleHighProcess` runs an Acquire/Eat/Find package (`MiddleHighProcess::SetTargetForPackage` -> `LowProcess::EvaluateReferenceforAquire`, `LowProcess.cpp:2084` or `2142`) targeting an owned item (ground item `R` or inventory item with `ExtraDataList* E` on seller `S`), storing `pAquireObject->pExtra = E` (`eType == AQUIRE_TYPE_BUY_NPC`).
- **T1 (Cross-frame UAF):** While the buyer walks to `S`, `E` is freed because the item is sold, eaten, consumed, or merged in `S`'s `InventoryChanges` (exact scenario documented in `HighProcess.cpp:3332-3333`).
- **T1' (Same-tick UAF even without external interference):** Buyer arrives at `S` in `MiddleHighProcess::ProcessBuyObject` (`MiddleHighProcess.cpp:4070`). Line `:4080` (`pRef->Activate(apActor, 0, ...)`, picking up/deleting a ground item ref) or line `:4085` (`pact->RemoveItem(..., apActor, ...)`, deleting/transferring the seller's `ExtraDataList*` stack when count drops to 0 or merges into buyer's stack) frees `E` (`pAquireObject->pExtra`).
- **T2:** Line `:4094` unconditionally calls `Script::SetActionFlag(pact, ((ObjectstoAquire*)pAquireObject)->pExtra, 0x4000)` on the freed `ExtraDataList*` -> immediate `0xC0000005` UAF under `--guard-heap 1`.

### Block 6: Sibling & Ripple-Surface Inventory
- **Horizontal Siblings:**
  - `src/Oblivion/AI/HighProcess.cpp:3334, 3402, 3412` (`HighProcess::ProcessBuyObject`) — ALREADY PATCHED under `#ifdef VIBLIVION` (`Tes4LiveBuyExtra`), confirming the exact UAF occurred in real gameplay!
  - `src/Oblivion/AI/HighProcess.cpp:1486` (`HighProcess::CreateWeaponAquireList`) — synchronous same-frame use (check caller lifetime of returned `ItemChange*` in `HighProcess` slice).
- **Sink Call-Site Siblings:** `MiddleHighProcess.cpp:4091` also contains a bonus vanilla logic bug (`apActor->PayGoldToActor(apActor, ...)` paying itself instead of `pact`).

### Block 7: Best Counter-Arguments & Open Uncertainties for Stage-3 Review
- For Path T1' (ground ref `Activate` at `:4080`), `TESObjectREFR::Activate` on a pickup item calls `SetDelete(true)` (deferred delete, not immediate `delete`), whereas `pact->RemoveItem` (`:4085`) can synchronously free a merged/emptied `ExtraDataList*` node in `InventoryChanges`. Regardless, Path T1 (cross-frame item sale/consumption/merge while the buyer walks over) is **already empirically proven** by the repo's own `#ifdef VIBLIVION` `Tes4LiveBuyExtra` fix in `HighProcess.cpp:3331-3350`—and `MiddleHighProcess.cpp:4094` is the exact unpatched twin of that fix.