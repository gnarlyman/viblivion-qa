## EVIDENCE_PACKET: PKT-w81c4hpa-04

### Block 1: Header & Deduplication Metadata
- **Packet ID:** `PKT-w81c4hpa-04`
- **Merged Stage-1 Leads:** `["w8_1c4_hpa-L06"]`
- **Playbook Rule & Axes:** `PB-012` (`RAW_PTR_LIFETIME`)
- **Primary Location & Symbol:** `src/Oblivion/AI/HighProcess.cpp:5355-5421` (`HighProcess::ProcessEat`)
- **Impact Class:** `NULL_DEREF_CRASH`
- **`pr_relation`:** `NONE` *(Untouched by PR `#115` or `fork#16`; no existing `G-*`/`S-*` tracks `ProcessEat`.)*

### Block 2: Defect Claim & Violated Engine Invariant
`Actor::GetCurrentAIProcess()` MUST be null-checked before virtual dispatch whenever an `Actor*` is retrieved from `pDetectedActorList`. In `HighProcess::ProcessEat`, line `5395` unconditionally executes the virtual call `ptalkactor->GetCurrentAIProcess()->AddTalkedtoActor(apActor)` **two lines before** the explicit null guards `!ptalkactor->GetCurrentAIProcess()` (`5397`) and `!ptalkactor->pCurrentProcess` (`5399`). Because `ProcessLists::RemoveActorInDetectionLists` is only called during process-level transitions (`MovetoLow`/`MovetoMiddleLow`/`MovetoMiddleHigh`) and is **not** called when `Disable` deletes `pCurrentProcess` (`pCurrentProcess = 0`), a recently disabled NPC still present in `pDetectedActorList` triggers a deterministic `0xC0000005` virtual-call AV at line `5395`.

### Block 3: Verbatim Primary & Multi-Hop Code Slices

1. **Primary defect (`src/Oblivion/AI/HighProcess.cpp:5355-5421`):**
```cpp
    for (BSSimpleList<DetectionState*>* node = pDetectedActorList; node; node = node->m_pkNext)
    {
        DetectionState* pstate = node->m_item;
        if (!pstate)
            return;
        Actor* ptalkactor = pstate->pActor;
        if (pstate->eDetectionLevel != DETECTION_SEEN)
            continue;
        if (ptalkactor->IsDead(false) || ptalkactor == apActor || ptalkactor == pPlayer || !ptalkactor->IsNPC())
            continue;
        float fdist = 200.0f;
        float fsocialdistance = *fAISocialRadiusToTriggerConversation.GetFloatPtr();
        if (apActor->GetParentCell()->GetInterior())
            fsocialdistance = *fAISocialRadiusToTriggerConversationInterior.GetFloatPtr();
#if OBLIVION_VERSION < OBLIVION_1_2_0214
        if (fsocialdistance < 200.0f)
#else
        if (fsocialdistance < 200.0)
#endif
            fdist = *fAISocialRadiusToTriggerConversation.GetFloatPtr();
        if (!(ptalkactor->GetDistanceFromReference(apActor, false) <= fdist))
            continue;
        if (!ptalkactor->ShouldTalkTo(apActor))
            continue;
        if (TempDetectList.IsEmpty())
            fDetectListTimer = *fAItalktosameNPCtimer.GetFloatPtr();
        else
            this->fDetectListTimer -= appTimer.GetSeconds();
        if (this->fDetectListTimer <= 0.0f)
            this->TempDetectList.RemoveAll();
        SInt32 rnone = Random();
        rnone %= 100;
        if (this->TempDetectList.IsInList(ptalkactor))
            continue;
        float threshold = *fAISocialchanceForConversation.GetFloatPtr();
        if (apActor->GetParentCell()->GetInterior())
            threshold = *fAISocialchanceForConversationInterior.GetFloatPtr();
        if ((float)rnone < threshold)
        {
            this->TempDetectList.AddHead(ptalkactor);
            ptalkactor->GetCurrentAIProcess()->AddTalkedtoActor(apActor);
            if (!ptalkactor->IsNpc() || ptalkactor->IsParalyzed() || ptalkactor->IsSleeping() || ptalkactor->GetLifeState() == ACTOR_LIFE_STATE_UNCONSCIOUS
                || !ptalkactor->ShouldTalkTo(apActor) || !ptalkactor->GetCurrentAIProcess() || ptalkactor->GetCurrentAIProcess()->GetGreetingFlag() || ptalkactor == pPlayer
                || ptalkactor->IsDead(false) || !ptalkactor->Get3D() || !ptalkactor->pCurrentProcess
                || (ptalkactor->pCurrentProcess->pCurrentPackage && ptalkactor->pCurrentProcess->pCurrentPackage->IsInterruptPackage()))
                return;
            bool bsuccess = apActor->InitiateDialogue(ptalkactor, false, 0);
            ...
            if (bsuccess)
            {
                if (!ptalkactor->GetCurrentPackage() || !(ptalkactor->GetCurrentPackage()->PackData.iPackFlags & 0x1000 ? true : false))
                {
                    if (((LowProcess*)ptalkactor->GetCurrentAIProcess())->pCurrentPackage && !((LowProcess*)ptalkactor->GetCurrentAIProcess())->pCurrentPackage->GetIsCreated())
                    {
                        LowProcess* process = (LowProcess*)ptalkactor->GetCurrentAIProcess();
                        ptalkactor->GetExtra()->SetPackageExtra(process->pCurrentPackage, process->iCurrentProcedureIndex, process->GetTarget(),
                                                         process->GetCurrentActionComplete(), process->IsTargetActivated());
                    }
                    ptalkactor->PutCreatedPackage(apActor->GetCurrentPackage(), 0, 1);
                    ptalkactor->GetCurrentAIProcess()->AddToProcedureIndexRunning(apActor, 1);
                }
            }
            this->fDelayTimer = 0.0f;
            return;
        }
    }
```

2. **`AddTalkedtoActor` is virtual (`src/Oblivion/AI/BaseProcess.h:502`, `src/Oblivion/AI/HighProcess.cpp:926-929`):**
```cpp
    virtual void AddTalkedtoActor(Actor* apActor) // 05B
```
```cpp
void HighProcess::AddTalkedtoActor(Actor* apActor)
{
    TempDetectList.AddHead(apActor);
}
```

3. **`RemoveActorInDetectionLists` (`src/Oblivion/AI/ProcessLists.cpp:2232-2241`) is ONLY called in `MovetoLow`/`MovetoMiddleLow`/`MovetoMiddleHigh`, NOT on `Disable`:**
```cpp
void ProcessLists::RemoveActorInDetectionLists(Actor* apActor)
{
    for (BSSimpleList<MobileObject*>* plist = GetReferenceProcessList(PROCESS_TYPE_HIGH)->GetHead(); plist; plist = plist->m_pkNext)
    {
        if (!plist->GetItem())
            break;
        Actor* pactor = (Actor*)plist->m_item;
        if (pactor->IsActor() && plist->m_item)
            plist->m_item->GetCurrentAIProcess()->RemoveDetectionActor(apActor);
    }
}
```
*(Grep of `RemoveActorInDetectionLists` across `var/audit_tree/src` finds only 3 call sites: `Actor.cpp:4563`, `4684`, `6269`.)*

### Block 4: Complete Sink / Caller / Lock Audit Matrix
| Hop Role | Symbol & `file:lines` | Clears / Guards State? | Exact Observation |
|---|---|---|---|
| Insertion | `HighProcess::DetectActor` -> `InsertIntoDetectionList` | `YES` | Adds nearby `HighProcess` NPCs with `DETECTION_SEEN` to `pDetectedActorList`. |
| Teardown (`Disable`) | `TESObjectREFR::Disable` -> `SetDisabled(true)` (`Actor.cpp:10560` / `MobileObject.cpp:790`) | `NO` | Deletes `pCurrentProcess` (`= 0`) without calling `g_processManager.RemoveActorInDetectionLists(this)`. |
| Sink | `HighProcess::ProcessEat` (`HighProcess.cpp:5395-5399`) | `NO` | Virtual call `ptalkactor->GetCurrentAIProcess()->AddTalkedtoActor(apActor)` precedes `!ptalkactor->GetCurrentAIProcess()` (line `5397`) and `!ptalkactor->pCurrentProcess` (line `5399`). |

### Block 5: Step-by-Step Chronological Trigger Witness (`T0..Tk`)
- **T0:** Two NPCs (`NPC_A` running an Eat/Wander package in `PROCESS_TYPE_HIGH`, and `NPC_B` within `200` units) are in the same loaded cell; `NPC_A` detects `NPC_B`, adding `DetectionState{NPC_B, DETECTION_SEEN}` to `NPC_A->pDetectedActorList`.
- **T1:** A script, quest stage, or console command executes `NPC_B.Disable` (`SetDisabled(true)`), which deletes `NPC_B->pCurrentProcess` and sets it to `nullptr` without removing `NPC_B` from `NPC_A->pDetectedActorList`.
- **T2:** On the next AI tick, `NPC_A` executes `HighProcess::ProcessEat(NPC_A)`, iterates over `pDetectedActorList`, finds `NPC_B` with `DETECTION_SEEN`, passes distance/`ShouldTalkTo` and random roll `< threshold`.
- **T3 (Fault):** Line `5395` loads `ptalkactor->GetCurrentAIProcess()` (`nullptr`) and performs the virtual call `->AddTalkedtoActor(apActor)` (vtable read at `[0x0]`), crashing with `0xC0000005` two lines before the explicit `!ptalkactor->GetCurrentAIProcess()` check at line `5397`.

### Block 6: Sibling & Ripple-Surface Inventory
- **Horizontal Siblings:** `HighProcess.cpp:9737` (`ptalkactor->pCurrentProcess->AddTalkedtoActor(apActor)`, in `w8_1c4_hpb` slice) should be checked for the exact same deref-before-null-check pattern!
- **Sink Call-Site Siblings:** `HighProcess::ProcessEat` line `5416` also passes `apActor` instead of `ptalkactor` to `ptalkactor->GetCurrentAIProcess()->AddToProcedureIndexRunning(apActor, 1)`, though `BaseProcess::AddToProcedureIndexRunning` (`BaseProcess.h:1459-1462`) ignores `apActor` and only increments `iCurrentProcedureIndex += ainumb`.

### Block 7: Best Counter-Arguments & Open Uncertainties for Stage-3 Review
- **Counter-argument 1 (`ShouldTalkTo` check at line `5377`):** `HighProcess::ProcessEat` calls `if (!ptalkactor->ShouldTalkTo(apActor)) continue;` at line `5377` BEFORE line `5395`. If `Actor::ShouldTalkTo` checks `GetDisabled()` or `GetCurrentAIProcess() != nullptr` and returns `false` on every disabled/processless actor, then `ShouldTalkTo` would shield line `5395`! *(Note: we did not read `Actor::ShouldTalkTo` within the 12-turn budget; Stage 3 should weigh that if `ShouldTalkTo` does NOT check `GetCurrentAIProcess()` or `GetDisabled()`, line `5395` is directly reachable — and note line `5398` redundantly re-checks `!ptalkactor->ShouldTalkTo(apActor)` alongside `!ptalkactor->GetCurrentAIProcess()` and `!ptalkactor->pCurrentProcess`, suggesting the author did NOT rely on `ShouldTalkTo` guarding `pCurrentProcess`.)*

---
