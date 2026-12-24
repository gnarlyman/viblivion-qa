## EVIDENCE_PACKET: PKT-w81c6b-05

### Block 1: Header & Deduplication Metadata
- **Packet ID:** `PKT-w81c6b-05`
- **Merged Stage-1 Leads:** `["w8_1c6_b-L05"]`
- **Playbook Rule & Axes:** `PB-002`, `PB-001` (`TEARDOWN_ORDER`, `RAW_PTR_LIFETIME`, `SAVELOAD_SYMMETRY`)
- **Primary Location & Symbol:** `src/Oblivion/AI/SpectatorPackage.cpp:609-622` (`SpectatorEvent::~SpectatorEvent`), `src/Oblivion/AI/ProcessLists.cpp:1473-1505` (`ProcessLists::NullOutSpectatorPackage`)
- **Impact Class:** `UAF_CRASH` / `SAVE_CORRUPTION`
- **`pr_relation`:** `NONE` *(Not tracked in `G-154..G-189` or `S-1..S-151`; no open PR touches `SpectatorPackage.cpp` or `ProcessLists::NullOutSpectatorPackage`.)*

### Block 2: Defect Claim & Violated Engine Invariant
Each `SpectatorEvent` owns a shared `SpectatorPackage* pSpecPackage` (`SpectatorPackage.cpp:162`) that multiple spectating NPCs reference directly in their `pCurrentPackage` or saved `ExtraPackage`. Before `SpectatorEvent::~SpectatorEvent()` executes `delete this->pSpecPackage;` (`SpectatorPackage.cpp:621`), `ProcessLists::NullOutSpectatorPackage(this)` (`ProcessLists.cpp:1473-1505`) must clear **every** actor holding `pSpecPackage`. However, `NullOutSpectatorPackage` ONLY walks `PROCESS_TYPE_HIGH` and `PROCESS_TYPE_MIDDLE_HIGH` (`i < 2`) and ONLY compares `pspecpackage == pactor->GetCurrentAIProcess()->GetPackageThatIsRunning()`. Any spectating actor whose `pSpecPackage` was shelved into `ExtraPackage` (e.g., interrupted by `Character::StartConversation` at `Character.cpp:931-933`), shadowed by a `pRunOncePackage` (`AddScriptPackage`), or downgraded to `MIDDLE_LOW`/`LOW` (`i >= 2`) is **silently skipped** before `delete this->pSpecPackage;` runs, arming a deterministic UAF when `ExtraPackage` restores the freed `SpectatorPackage*` (`EndDialogue`/`EndInterruptPackage`) or during `SaveGame`. *(Note: Stage-1's secondary concern about `SpectatorEventActor::pActor` / `pLookatActor` is guarded by `Actor::~Actor:11070 -> SpectatorEventsRunning.RemoveActor(this)` and `InitLoadGame:289-301`; the true defect is `NullOutSpectatorPackage` leaving freed `pSpecPackage` pointers.)*

### Block 3: Verbatim Primary & Multi-Hop Code Slices

```cpp
// src/Oblivion/AI/SpectatorPackage.h:79-88 & 178-183
protected:
    BSSimpleList<SpectatorEventActor*>* pActorList; // 00. Name src: OR PDB
    Actor* pLookatActor;                // 04. Name src: OR PDB
    SpectatorPackage* pSpecPackage;             // 08. Name src: OR PDB
// ...
private:
    SpectatorEvent* pSpecEvent;           // 3C. Name src: OR PDB
    float fTimer;                   // 40. Name src: OR PDB
    NiPoint3 DestLoc;                // 44. Name src: OR PDB
    float fConversationTimer;                    // 50. Name src: OR PDB
```

```cpp
// src/Oblivion/AI/SpectatorPackage.cpp:160-165 (SpectatorEvent creates owned pSpecPackage)
    pLookatActor = 0;
    fCommentTimer = 0.0f;
    pSpecPackage = new SpectatorPackage(this);
    this->pSpecPackage->ePROCEDURE_TYPE = PACKAGE_PROCEDURE_OBSERVE_COMBAT;
}
```

```cpp
// src/Oblivion/AI/Character.cpp:931-938 (interruption shelves pCurrentPackage into ExtraPackage)
    if (pCurrentProcess->pCurrentPackage)
        GetExtra()->SetPackageExtra(pCurrentProcess->pCurrentPackage, pCurrentProcess->iCurrentProcedureIndex, pCurrentProcess->GetTarget(),
            pCurrentProcess->GetCurrentActionComplete(), pCurrentProcess->IsTargetActivated());
    pCurrentProcess->ClearActionHeadTrackTarget();
    pCurrentProcess->SetDialogHeadTrackTarget(apTarget);
    apTarget->GetCurrentAIProcess()->ClearActionHeadTrackTarget();
    apTarget->GetCurrentAIProcess()->SetDialogHeadTrackTarget(this);
    DialoguePackage* ppack = new DialoguePackage(pConversation, this, apTarget);
```

```cpp
// src/Oblivion/AI/SpectatorPackage.cpp:609-622 (calls narrow scrubber then immediately deletes pSpecPackage)
SpectatorEvent::~SpectatorEvent()
{
    g_processManager.NullOutSpectatorPackage(this);
    SpectatorEventActor* item;
    while (pActorList && pActorList->GetItem() && (item = pActorList->m_item) != 0)
    {
        delete item;
        this->pActorList->RemoveHead();
    }
    delete pActorList;
    // The field holds the event's package.
    pSpecPackage->SetIsCreated(1);
    delete this->pSpecPackage;
}
```

```cpp
// src/Oblivion/AI/ProcessLists.cpp:1473-1505 (only checks i < 2 AND GetPackageThatIsRunning())
void ProcessLists::NullOutSpectatorPackage(SpectatorEvent* apEvent)
{
    if (apEvent && pDataHandler && !pDataHandler->GetClearingData())
    {
        TESPackage* pspecpackage = apEvent->pSpecPackage;
        for (SInt32 i = 0; i < 2; i++)
        {
            ReferenceProcessList* pList;
            if (i == 0)
                pList = GetReferenceProcessList(PROCESS_TYPE_HIGH);
            else if (i == 1)
                pList = GetReferenceProcessList(PROCESS_TYPE_MIDDLE_HIGH);
            else
                continue;
            BSSimpleList<MobileObject*>* plist = pList->GetHead();
            while (plist)
            {
                if (plist->IsEmpty())
                    break;
                if (plist->m_item->IsActor())
                {
                    Actor* pactor = (Actor*)plist->m_item;
                    if (pactor && pspecpackage == pactor->GetCurrentAIProcess()->GetPackageThatIsRunning())
                    {
                        pactor->EndInterruptPackage();
                        pactor->GetCurrentAIProcess()->ClearActionHeadTrackTarget();
                    }
                }
                plist = plist->m_pkNext;
            }
        }
    }
}
```

```cpp
// src/Oblivion/AI/Character.cpp:1654-1665 & Actor.cpp:7970-7991 (restores freed pSpecPackage from ExtraPackage)
    if (pconact->GetExtra()->GetPackageExtra())
    {
        pconact->GetCurrentAIProcess()->pCurrentPackage = pconact->GetExtra()->GetPackageExtra();
        AddChangeFlagsForPackage(pconact->GetCurrentAIProcess()->pCurrentPackage);
        pconact->GetCurrentAIProcess()->iCurrentProcedureIndex = pconact->GetExtra()->GetPackageExtraIndex();
        pconact->GetCurrentAIProcess()->SetTarget(this->m_Extra.GetPackageExtraTarget());
        pconact->SetActionComplete(m_Extra.GetPackageExtraComplete());
        pconact->GetCurrentAIProcess()->SetTargetActivated(m_Extra.GetPackageExtraActivate());
        pconact->GetExtra()->RemovePackageExtra();
        if (!pDataHandler->GetClearingData())
            pconact->GetCurrentAIProcess()->CheckforNewPackage(pconact, 1);
    }
```

### Block 4: Complete Sink / Caller / Lock Audit Matrix
| Hop Role | Symbol & `file:lines` | Clears / Guards State? | Exact Observation |
|---|---|---|---|
| Ownership / Delete | `SpectatorEvent::~SpectatorEvent` (`SpectatorPackage.cpp:609-622`) | `NO` | Calls `NullOutSpectatorPackage(this)` then unconditionally executes `delete this->pSpecPackage;`. |
| Teardown Scrub | `ProcessLists::NullOutSpectatorPackage` (`ProcessLists.cpp:1473-1505`) | `NO` (3 gaps) | (1) Scans only `i < 2` (`HIGH`/`MIDDLE_HIGH`), skipping `MIDDLE_LOW`/`LOW` and disabled actors; (2) checks only `GetPackageThatIsRunning()` (`pRunOncePackage ? pRunOncePackage : pCurrentPackage`), skipping `pCurrentPackage` when shadowed by `pRunOncePackage`; (3) never checks `ExtraPackage::pPackage` (`m_Extra.GetPackageExtra()`). |
| Aliasing Site 1 | `Character::StartConversation` (`Character.cpp:931-933`) | `NO` | Saves `pCurrentProcess->pCurrentPackage` (`pSpecPackage`) into `ExtraPackage` before switching `pCurrentPackage` to `DialoguePackage`. |
| Aliasing Site 2 | `BaseProcess::SetRunOncePackage` (`AddScriptPackage`) | `NO` | Shadows `pCurrentPackage` (`pSpecPackage`) so `GetPackageThatIsRunning()` returns `pRunOncePackage` instead of `pSpecPackage`. |
| Fault Site 1 | `Character::EndDialogue` (`Character.cpp:1656-1657`) / `Actor::EndInterruptPackage` (`Actor.cpp:7972-7973`) | `NO` | Restores freed `SpectatorPackage*` from `ExtraPackage` into `pCurrentPackage` and calls `AddChangeFlagsForPackage()` / virtual package methods -> `0xC0000005` UAF. |
| Fault Site 2 | `ExtraDataList::SaveGame` / `ProcessLists` AI tick | `NO` | Dereferences freed `SpectatorPackage*` via `GetFormID()` / `GetPackType()` / `pSpecEvent` (also freed!) -> `0xC0000005` UAF. |
| Thread | Main Thread only | `N/A` | All spectator lifecycle and AI process updates run on the Main Thread. |

### Block 5: Step-by-Step Chronological Trigger Witness (`T0..T5`)
- **T0 (Spectator event starts):** Two actors engage in combat in a populated area (e.g., Imperial City Market District). `HighProcess.cpp:10800-10802` / `MiddleHighProcess.cpp:2270-2272` creates `SpectatorEvent* E` (allocating `E->pSpecPackage`) and adds it to `SpectatorEventsRunning`. A bystander NPC `B` enters spectating (`HighProcess.cpp:11181` -> `B->InitiateSpectator(E)`), setting `B->pCurrentProcess->pCurrentPackage = E->pSpecPackage`.
- **T1 (Shadowing / Shelving):** While `E` is active, bystander `B` is given a run-once script package (`B.AddScriptPackage <pkg>`, shadowing `pCurrentPackage` so `GetPackageThatIsRunning()` returns `pRunOncePackage`), OR `B` is interrupted into `DialoguePackage` (`Character.cpp:931-933` saves `E->pSpecPackage` into `B`'s `ExtraPackage`), OR the player fast-travels/moves away so `B` downgrades to `MIDDLE_LOW`/`LOW` (`i >= 2`).
- **T2 (Event ends & deletes `pSpecPackage`):** The combat ends (`Kill` / `StopCombat`). On the next `SpectatorEventsRunning.IsEventinSpectatorList(...)` call (`SpectatorPackage.cpp:780-782`) or `HighProcess.cpp:2124`, `RemoveEvent(E)` executes `delete E` -> `SpectatorEvent::~SpectatorEvent()` (`SpectatorPackage.cpp:611-621`).
- **T3 (Scrubber misses `B`):** `ProcessLists::NullOutSpectatorPackage(E)` (`ProcessLists.cpp:1473-1505`) checks only `i < 2` and `GetPackageThatIsRunning() == E->pSpecPackage`. Because `B` is either running `pRunOncePackage` / `DialoguePackage` (with `pSpecPackage` in `pCurrentPackage`/`ExtraPackage`) or in `i >= 2`, `B` is skipped.
- **T4 (Free):** Line 621 executes `delete this->pSpecPackage;` (`--guard-heap 1` immediately unmaps `pSpecPackage`'s page).
- **T5 (Crash):** When `B`'s `pRunOncePackage` or `DialoguePackage` finishes (`Character.cpp:1656-1657` / `Actor.cpp:7972-7973`) or the player runs `save test`, `Oblivion64.exe` dereferences the freed `SpectatorPackage*` -> immediate `0xC0000005` UAF crash.

### Block 6: Sibling & Ripple-Surface Inventory
- **Horizontal Siblings:** `SpectatorEventActor::pActor` and `SpectatorEvent::pLookatActor` ARE scrubbed by `Actor::~Actor` (`Actor.cpp:11070`) -> `AllSpectatorEvents::RemoveActor` (`SpectatorPackage.cpp:810-846`), which properly loops all events and clears both `pLookatActor` and `pActorList`.
- **Sink Call-Site Siblings:** `NullOutSpectatorPackage` (`ProcessLists.cpp:1473-1505`) is called solely from `SpectatorEvent::~SpectatorEvent()` (`SpectatorPackage.cpp:611`). Note also `HighProcess.cpp:2122-2124` calls `SpectatorEventsRunning.RemoveEvent(pbasepack->pSpecEvent)` while executing a `SpectatorPackage` procedure—when `NullOutSpectatorPackage` runs inside `RemoveEvent`, `pactor->EndInterruptPackage()` ends the current actor's package, which is safe for that actor only if it wasn't shadowed/shelved.

### Block 7: Best Counter-Arguments & Open Uncertainties for Stage-3 Review
- Verify `Actor::InitiateSpectator` / `MiddleHighProcess` -> `MiddleLowProcess` transitions (`MovetoMiddleLow` / `MovetoLow`) to check whether process downgrade strips `PTYPE_SPECTATOR` (`EndInterruptPackage()`) before moving the actor to `i >= 2`. Even if `MovetoMiddleLow` strips interrupt packages, the **`pRunOncePackage` shadowing (`AddScriptPackage`)** and **`ExtraPackage` shelving (`Character::StartConversation` at `Character.cpp:931-933`)** paths keep `B` in `HIGH` (`i == 0`) with `pSpecPackage` hidden from `GetPackageThatIsRunning()`, making `NullOutSpectatorPackage` deterministically skip `B` before `delete this->pSpecPackage;`.
- Also verify in `EndInterruptPackage` (`Actor.cpp:8002-8007`) that when `B` is in `HIGH` without shadowing and `NullOutSpectatorPackage` calls `pactor->EndInterruptPackage()`, `pSpecPackage->GetIsCreated()` is still `0` (line 620 only sets `SetIsCreated(1)` *after* `NullOutSpectatorPackage` returns!), so `NullOutSpectatorPackage` does NOT double-delete `pSpecPackage` on the normal path—it only fails to scrub shadowed/`ExtraPackage`/`i >= 2` holders.
