## EVIDENCE_PACKET: PKT-w81c4cc-04

### Block 1: Header & Deduplication Metadata
- **Packet ID:** `PKT-w81c4cc-04`
- **Merged Stage-1 Leads:** `["w8_1c4_cc-L05"]`
- **Playbook Rule & Axes:** `PB-001` (`RAW_PTR_LIFETIME`, `SAVELOAD_SYMMETRY`)
- **Primary Location & Symbol:** `src/Oblivion/AI/CombatController.h:908`, `src/Oblivion/AI/CombatController.cpp:990,2970-2997,3755`, `src/Oblivion/AI/ProcessLists.cpp:3590-3598` (`CombatController::pTakeCoverTarget` / `CombatController::SaveGame` / `ProcessLists::ReferDestructorNullOut`)
- **Impact Class:** `UAF_CRASH`
- **`pr_relation`:** `NONE` *(No open PR touches `CombatController.{h,cpp}` or adds `pTakeCoverTarget` scrubbing to `ProcessLists::ReferDestructorNullOut`. Related to `S-108`/`S-126` for the processless-actor `ReferDestructorNullOut` skip, but `pTakeCoverTarget` is never scrubbed even for active `HIGH`-process combatants.)*

### Block 2: Defect Claim & Violated Engine Invariant
Every raw `Actor*` / `TESForm*` pointer stored on an active AI package (`CombatController`) must be scrubbed when the pointee is destroyed (`~TESObjectREFR` -> `ProcessLists::ReferDestructorNullOut`) or removed from combat (`CombatController::RemoveTarget`). `CombatController::pTakeCoverTarget` (`CombatController.h:908`) stores a raw `Actor*` set by `StartTakeCover` (`:3755`) and is **never scrubbed anywhere** in `ProcessLists::ReferDestructorNullOut` (`ProcessLists.cpp:3590-3598`) or `CombatController::RemoveTarget` (`CombatController.cpp:2970-2997`). If the pursuing actor is a dynamic `0xFFxxxxxx` actor (summon / `PlaceAtMe` / leveled spawn) that is destroyed while the combatant is in `TAKE_COVER`, `pTakeCoverTarget` remains a dangling `Actor*` on a live `HIGH`-process combatant and triggers a `0xC0000005` UAF in `CombatController::SaveGame` (`:990`: `pTakeCoverTarget->GetFormID()`). Additionally, `ReferDestructorNullOut` skips `RemoveTarget`/`CheckRemoveAlly` whenever an actor has `!pproc` or `!IsInCombat(true)` (`ProcessLists.cpp:3541,3547,3590`), and dynamic weapon/poison deletions never scrub `pSwitchWeapon` (`:2574,2591`) or `pPoisons` (`:6895,3091`).

### Block 3: Verbatim Primary & Multi-Hop Code Slices

```cpp
// src/Oblivion/AI/CombatController.h:878-880,908,921
    BSSimpleList<MagicItem*>* pPoisons; // A4 owned list of poisons to apply. Name src: OR PDB
    TESObjectWEAP* pSummonableWeapon; // A8. Name src: OR PDB
    TESObjectWEAP* pSwitchWeapon;   // AC. Name src: OR PDB
...
    Actor* pTakeCoverTarget;                  // 12C. Name src: OR PDB
...
    BSSimpleList<Actor*> CurrentAllies;  // 15C allies. Name src: OR PDB
```

```cpp
// src/Oblivion/AI/CombatController.cpp:3750-3760 (Write site: StartTakeCover)
    GetAttacker()->InitiateFlee(GetTarget(), 1, 1, 0, 0);
    FleePackage* pFlee = dynamic_cast<FleePackage*>(pAttacker->GetCurrentPackage());
    if (pFlee)
    {
        pFlee->AddPursuingActor(apPursuer);
        pTakeCoverTarget = apPursuer;
        SetManeuverState(TAKE_COVER);
        CombatTimer* timer = &ManeuverTimer;
        timer->Reset(fTimer, afDuration, -1.0f);
    }
```

```cpp
// src/Oblivion/AI/ProcessLists.cpp:3590-3598 (Teardown scrub: omits pTakeCoverTarget completely)
            if (pactor->IsInCombat(true))
            {
                CombatController* pcombat = pactor->GetCombatController();
                if (pcombat)
                {
                    pcombat->RemoveTarget((Actor*)apActor);
                    pcombat->CheckRemoveAlly((Actor*)apActor);
                }
            }
```

```cpp
// src/Oblivion/AI/CombatController.cpp:2970-2997 (RemoveTarget: omits pTakeCoverTarget)
void CombatController::RemoveTarget(Actor* apActor)
{
    bool bremoved = false;
    BSSimpleList<CombatTarget*>* plist = pTargetList;
    while (plist && (!plist->IsEmpty()))
    {
        CombatTarget* ptarget = plist->m_item;
        if (ptarget->pTargetActor == apActor)
        {
            plist->Remove(ptarget);
            if (apActor == pPlayer)
                RemovePCTarget();
            delete ptarget;
            bremoved = true;
            break;
        }
        plist = plist->m_pkNext;
    }
    if (this->pPackTarg->GetTargReference() == apActor || pPackLoc->GetLocReference() == apActor)
    {
        PackageTarget* packageTarget = this->pPackTarg;
        TESObjectREFR* ref = GetTarget();
        packageTarget->SetTargReference(ref);
        PackageLocation* packageLocation = this->pPackLoc;
        TESObjectREFR* ref2 = GetTarget();
        packageLocation->SetLocReference(ref2);
    }
    if (bremoved && !pDataHandler->GetClearingData() && !bBeingDeleted)
    {
        LineOfSightTimer.Reset(fTimer, 0.1f, -1.0f);
    }
}
```

```cpp
// src/Oblivion/AI/CombatController.cpp:2717-2734 (HandleTakeCover: only clears after timer or package end)
void CombatController::HandleTakeCover()
{
    if (eManeuverState != CombatController::TAKE_COVER)
        return;
    BaseProcess* pprocess = pAttacker->GetCurrentAIProcess();
    if (ManeuverTimer.Check(fTimer, 0))
    {
        SetManeuverState(ENGAGE);
        pTakeCoverTarget = 0;
        if (pprocess->GetRunOncePackage() && ((TESPackage*)pprocess->GetRunOncePackage())->GetPackType() != 0xC)
            pprocess->SetRunOncePackage(0);
    }
    else if (pprocess->GetPackageThatIsRunning() == this)
    {
        SetManeuverState(ENGAGE);
        pTakeCoverTarget = 0;
    }
}
```

```cpp
// src/Oblivion/AI/CombatController.cpp:988-992 (UAF dereference sink in SaveGame)
    UInt32 itakeCoverID;
    UInt32* pTakeCoverID = &itakeCoverID;
    *pTakeCoverID = pTakeCoverTarget ? pTakeCoverTarget->GetFormID() : 0;
    pSaveLoadGame->SaveNumericID(pTakeCoverID, 4);
```

### Block 4: Complete Sink / Caller / Lock Audit Matrix
| Hop Role | Symbol & `file:lines` | Clears / Guards State? | Exact Observation |
|---|---|---|---|
| Writer | `CombatController::StartTakeCover` (`CombatController.cpp:3755`) | N/A | Stores raw `pTakeCoverTarget = apPursuer` (also via `ForceTakeCover:3766`) and sets `eManeuverState = TAKE_COVER` with a `FleePackage` run-once package. |
| Teardown Sink | `ProcessLists::ReferDestructorNullOut` (`ProcessLists.cpp:3590-3598`) | `NO` | Calls `RemoveTarget` and `CheckRemoveAlly` only; never checks or nulls `pcombat->pTakeCoverTarget`. Also skips `!pproc` (`:3541,:3547`) and `!IsInCombat(true)` (`:3590`). |
| Combat Sink | `CombatController::RemoveTarget` (`CombatController.cpp:2970-2997`) | `NO` | Removes `apActor` from `pTargetList` and updates `pPackTarg`/`pPackLoc`, but leaves `pTakeCoverTarget` untouched. |
| Normal Clear | `HandleTakeCover` (`:2725,2732`) & `SetManeuverState` (`:2850`) | `PARTIAL` | Only clears when `ManeuverTimer` expires, `FleePackage` ends, or `SetManeuverState` transitions out of `TAKE_COVER` — does NOT run on pursuer destruction. |
| Deref Sink | `CombatController::SaveGame` (`CombatController.cpp:990`) | `NO` | Reads `pTakeCoverTarget->GetFormID()` from freed `Actor*` during `.ess` serialization. |

### Block 5: Step-by-Step Chronological Trigger Witness (`T0..Tk`)
- **T0:** Launch `Oblivion64.exe --guard-heap 1`. Have an NPC combatant `A` in combat with at least two hostile actors: a persistent target `T` (e.g., the player) and a dynamic `0xFFxxxxxx` summoned creature `S` (e.g., via `Summon Skeleton` or `PlaceAtMe`).
- **T1:** `A` executes `StartTakeCover(S, afDuration, ...)` (`CombatController.cpp:3755`), starting a `FleePackage` run-once package, setting `pTakeCoverTarget = S`, and setting `eManeuverState = TAKE_COVER`.
- **T2:** While `A`'s `FleePackage` is still running (`ManeuverTimer` has not elapsed), `S` expires/is dispelled or purged (`~Actor` -> `~TESObjectREFR` -> `ProcessLists::ReferDestructorNullOut(S)`), freeing `S` (page unmapped under `--guard-heap 1`).
- **T3:** `ReferDestructorNullOut` (`ProcessLists.cpp:3595-3596`) removes `S` from `A`'s `pTargetList` and `CurrentAllies` (while `T` keeps `A` in combat and keeps `CombatController` alive), and `FleePackage` clears `S` via `RemoveFleeTarget`, **but neither `ReferDestructorNullOut` nor `RemoveTarget` clears `A->GetCombatController()->pTakeCoverTarget`**.
- **T4:** Save the game (`save test_cover_uaf`) before `ManeuverTimer` expires. `CombatController::SaveGame` (`CombatController.cpp:990`) evaluates `pTakeCoverTarget->GetFormID()` on freed `S` -> **immediate `0xC0000005` UAF crash**.

### Block 6: Sibling & Ripple-Surface Inventory
- **Horizontal Siblings:** `S-108` (`ExtraPackage::pTarg` / `ExtraFollower`), `S-126` (`Actor::pMyKiller` / `pDialogueItemTarget`), `S-133` (`Actor::pAddMovementBlocked`), `S-135` (`PlayerCharacter::pGrabbedObject`), `S-136` (`pHorseAlpha` / `pLastRiddenHorse`). All reflect missing scrubs in `ProcessLists::ReferDestructorNullOut`.
- **Same-Class Siblings:** `CombatController::pSwitchWeapon` (`CombatController.cpp:2574,2591-2592`) and `CombatController::pPoisons` (`:6895,3091-3095`) hold raw `TESObjectWEAP*` / `MagicItem*` without form-deletion scrubs (reachable if a dynamic `0xFFxxxxxx` cloned form is deleted via `DeleteForm` mid-switch/combat). `pTargetList` and `CurrentAllies` are scrubbed for active `IsInCombat(true)` actors with non-null `pproc`, but share the `S-108`/`S-126` omission when an actor is disabled/processless while holding a `CombatController`.

### Block 7: Best Counter-Arguments & Open Uncertainties for Stage-3 Review
- If `S` was `A`'s *only* target, `RemoveTarget(S)` empties `pTargetList`, and on the next tick `Actor::UpdateCombat` (`Actor.cpp:4458-4459`) calls `StopCombat(0)` which destroys the `CombatController` (provided a tick runs before `save`). Keeping a second target `T` (e.g., the player) in `pTargetList`, or saving on the same frame as `S`'s destruction (or while `FleePackage` is still active), keeps the `CombatController` alive with `pTakeCoverTarget` dangling.
- Also note: `FleePackage` (`ProcessLists.cpp:3588`) removes `S` from the `FleePackage`'s flee target list; if that causes `FleePackage` to finish and return `GetPackageThatIsRunning() == this` on the next AI tick, `HandleTakeCover` (`:2729-2732`) clears `pTakeCoverTarget = 0` on that tick—so the UAF window is either while another flee target keeps `FleePackage` active (`StartTakeCover:3750` passes `GetTarget()`, i.e. `T`, to `InitiateFlee` AND adds `apPursuer` `S`!) or on a save before `HandleTakeCover` runs. Because `StartTakeCover:3750` initiates flee from `GetTarget()` (`T`) and adds `S` as an extra pursuer, destroying `S` does NOT end `FleePackage` while `T` is still alive!

---
