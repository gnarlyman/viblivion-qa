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
