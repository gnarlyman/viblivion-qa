## EVIDENCE_PACKET: PKT-w81c6a-03

### Block 1: Header & Deduplication Metadata
- **Packet ID:** `PKT-w81c6a-03`
- **Merged Stage-1 Leads:** `["w8_1c6_a-L05"]`
- **Playbook Rule & Axes:** `PB-012` (`RAW_PTR_LIFETIME`)
- **Primary Location & Symbol:** `src/Oblivion/AI/Character.cpp:1977-2028` (`Character::InitiateMountHorsePackage`)
- **Impact Class:** `NULL_DEREF_CRASH`
- **`pr_relation`:** `NONE` *(Untouched by open PRs; horizontal sibling of `S-128`/`RIP-289` and `S-125`.)*

### Block 2: Defect Claim & Violated Engine Invariant
`Character::InitiateMountHorsePackage` must null-guard `GetCharController()` before invoking `pcon->SetCollisionGroup(igroup)` (as `MobileObject.cpp:632, 1191, 1201, 1212` do) and must null-guard `pCurrentProcess` across all uses (especially after synchronous `MagicTarget::Dispel` calls at lines `1981-1985` and `StealHorseAlarm` at line `2017`). Instead, lines `2023-2024` unconditionally dereference `GetCharController()->SetCollisionGroup(igroup)` for any non-player NPC mounting a horse in `SIT_SLEEP_WAITING_FOR_SIT_ANIM` when the horse is in `ANIM_ACTION_WAIT_FOR_SPECIAL_IDLE`, and lines `2007, 2011, 2027` dereference `pCurrentProcess` without checking non-null despite line `1988` explicitly guarding `if (pCurrentProcess && ...)`.

### Block 3: Verbatim Primary & Multi-Hop Code Slices

#### 1. `src/Oblivion/AI/Character.cpp:1977-2028` (`Character::InitiateMountHorsePackage`)
```cpp
void Character::InitiateMountHorsePackage(Creature* apHorse)
{
#if OBLIVION_VERSION >= OBLIVION_1_1_425
    MagicCaster* caster = 0;
    MagicTarget::Dispel(MagicSystem::BOUND_AXE, caster);
    MagicTarget::Dispel(MagicSystem::BOUND_BOW, caster);
    MagicTarget::Dispel(MagicSystem::BOUND_DAGGER, caster);
    MagicTarget::Dispel(MagicSystem::BOUND_MACE, caster);
    MagicTarget::Dispel(MagicSystem::BOUND_SWORD, caster);
#endif
    SetHorse(apHorse);
    if (pCurrentProcess && pCurrentProcess->GetAnimAction() == ANIM_ACTION_BLOCK)
        Actor::SetBlock(0);
    SetWantWeaponDrawn(0);
    apHorse->SetRider(this);
    TESPackage* ppack = new TESPackage;
    ppack->SetPackType(PTYPE_MOUNT_HORSE);
    ppack->SetMustReachLocation(false);
    ppack->SetMustComplete(true);
    PackageLocation* ploc = new PackageLocation;
    ploc->SetLocType(PLT_REFERENCE);
    ploc->SetLocReference(apHorse);
    ppack->SetPackageLocation(ploc);
    delete ploc;
    PackageTarget* pnew = new PackageTarget;
    ppack->SetPackageTarget(pnew);
    delete pnew;
    ppack->CalculateProcedureType();
    ppack->GetPackageTarget()->SetTargType(PTT_REFERENCE);
    ppack->GetPackageTarget()->SetTargReference(apHorse);
    if ((SInt32)this->pCurrentProcess->GetProcessLevel() < PROCESS_TYPE_MIDDLE_LOW)
        PutCreatedPackage(ppack, true, true);
    else
        PutCreatedPackage(ppack, false, true);
    NiPoint3* ridePos = (NiPoint3*)pCurrentProcess->GetFurnitureMarker();
    if (ridePos)
        *ridePos = apHorse->GetEntryPoint();
    apHorse->SetScale(GetScale());
    if (!apHorse->IsAnOwner(this, true) && apHorse->GetOwner())
        StealHorseAlarm(apHorse);
    if (this == pPlayer || GetSitSleepState() != SIT_SLEEP_WAITING_FOR_SIT_ANIM)
        return;
    if (apHorse->GetAnimAction() == ANIM_ACTION_WAIT_FOR_SPECIAL_IDLE)
    {
        UInt32 igroup = apHorse->GetCollisionFilter().GetGroup();
        NiNode* pav = (NiNode*)Get3D();
        bhkCharacterController* pcon = GetCharController();
        pcon->SetCollisionGroup(igroup);
        bhkWorld::SetGroup(pav, igroup, true, false);
    }
    pCurrentProcess->AddToProcedureIndexRunning(this, 1);
}
```

#### 2. `src/Oblivion/AI/HighProcess.cpp:8025-8042` & `src/Oblivion/AI/LowProcess.cpp:2318-2344` (Callers without `GetCharController()` check)
```cpp
            if (!this->pRunOncePackage)
            {
                switch (GetSitSleepState())
                {
                case SIT_SLEEP_WANT_TO_STAND:
                case SIT_SLEEP_WANT_TO_WAKE:
                    if (apActor->GetHorse())
                        apActor->InitiateDisMountHorsePackage();
                    else
                        apActor->InitiateGetUpPackage();
                    break;
                case SIT_SLEEP_WANT_TO_SIT:
                case SIT_SLEEP_WAITING_FOR_SIT_ANIM:
                    if (apActor->GetHorse())
                        apActor->InitiateMountHorsePackage((Creature*)apActor->GetHorse());
                    break;
                }
            }
```
```cpp
    if (apActor->GetHorse() && apActor->Get3D() && apActor->GetHorse()->Get3D())
    {
        apActor->GetHorse()->StopCombat(0);
        apActor->GetHorse()->InitiateDoNothingPackage();
        apActor->InitiateMountHorsePackage((Creature*)apActor->GetHorse());
        state1 = true;
    }
    return state1;
}
...
bool LowProcess::EvaluateReferenceforHorse(TESObjectREFR* apRef, intptr_t aiFilterData)
{
    if (!apRef || apRef->GetDelete() || apRef->GetTemporary() || apRef->GetDisabled())
        return false;
    Actor* actor = (Actor*)aiFilterData;
    if (!actor)
        return false;
    if (apRef->IsHorse() && !apRef->IsDead(false) && !((Actor*)apRef)->GetRider() && apRef->IsAnOwner(actor, true))
    {
        actor->InitiateMountHorsePackage((Creature*)apRef);
        return true;
    }
    return false;
}
```

### Block 4: Complete Sink / Caller / Lock Audit Matrix
| Hop Role | Symbol & `file:lines` | Clears / Guards State? | Exact Observation |
|---|---|---|---|
| Caller 1 | `HighProcess.cpp:8037-8039` | `NO` | Explicitly enters on `SIT_SLEEP_WAITING_FOR_SIT_ANIM` without verifying `apActor->GetCharController() != nullptr`. |
| Caller 2 | `LowProcess.cpp:2322, 2340` | `NO` | Runs on `LowProcess`/`MiddleLowProcess` (where `GetCharController()` is always `nullptr`) and `MiddleHighProcess`/`HighProcess` without checking `GetCharController()`. |
| Caller 3 | `TESCreature.cpp:1038` | `NO` | Activates horse mount without checking `pactor->GetCharController()` or `pactor->GetCurrentAIProcess()`. |
| Sink (`pcon`) | `Character::InitiateMountHorsePackage` (`Character.cpp:2023-2024`) | `NO` | `pcon->SetCollisionGroup(igroup)` dereferences `GetCharController()` unconditionally (no `if (pcon)` guard). |
| Sink (`pCurrentProcess`) | `Character::InitiateMountHorsePackage` (`Character.cpp:2007, 2011, 2027`) | `NO` | Dereferences `pCurrentProcess` unconditionally despite line `1988` guarding `if (pCurrentProcess && ...)` and `MagicTarget::Dispel` (`:1981-1985`) running immediately prior. |

### Block 5: Step-by-Step Chronological Trigger Witness (`T0..T3`)
- **T0:** A non-player mounted/mounting NPC (e.g., Imperial Legion Forester) is in `SIT_SLEEP_WAITING_FOR_SIT_ANIM` with its horse in `ANIM_ACTION_WAIT_FOR_SPECIAL_IDLE` while the NPC's `bhkCharacterController` is absent (`LowProcess`/`MiddleLowProcess` via `LowProcess.cpp:2340`, or `HighProcess` after `DetachCharController` / `resurrect` / cell transition before `InitHavok()`).
- **T1:** `HighProcess.cpp:8039` (or `LowProcess.cpp:2322, 2340`) calls `InitiateMountHorsePackage(apHorse)`.
- **T2:** Line `2019` passes (`this != pPlayer && GetSitSleepState() == SIT_SLEEP_WAITING_FOR_SIT_ANIM`), and line `2021` passes (`apHorse->GetAnimAction() == ANIM_ACTION_WAIT_FOR_SPECIAL_IDLE`).
- **T3:** Line `2023` returns `pcon == nullptr` and line `2024` executes `pcon->SetCollisionGroup(igroup)` -> immediate `0xC0000005` null dereference.

### Block 6: Sibling & Ripple-Surface Inventory
- **Horizontal Siblings:** `Actor::Resurrect` (`S-128`, `Actor.cpp:10541`), `MobileObject::Move` (`PKT-w81c6a-02`, `MobileObject.cpp:855`), `Actor::MovetoLow` (`S-125`, `MagicTarget::Dispel` nulling `pCurrentProcess` via synchronous `Disable`).
- **Sink Call-Site Siblings:** Notice `Character.cpp:2022` uses `apHorse->GetCollisionFilter().GetGroup()`, which IS null-safe (`MobileObject::GetCollisionFilter` at `MobileObject.cpp:1188-1194` checks `pcon ? ... : CFilter(0)`), contrasting sharply with the unguarded `pcon->SetCollisionGroup(igroup)` two lines later.

### Block 7: Best Counter-Arguments & Open Uncertainties for Stage-3 Review
- Reaching `Character.cpp:2024` requires a narrow dual state: `this != pPlayer && GetSitSleepState() == SIT_SLEEP_WAITING_FOR_SIT_ANIM` AND `apHorse->GetAnimAction() == ANIM_ACTION_WAIT_FOR_SPECIAL_IDLE` while `GetCharController() == nullptr`. For `LowProcess`/`MiddleLowProcess` actors (`LowProcess.cpp:2340`), `GetAnimAction()` on the horse returns `ANIM_ACTION_NONE` unless the horse itself is in `HighProcess`/`MiddleHighProcess` (e.g., horse across cell boundary in High while rider is in MiddleLow, or rider in High with detached/uninitialized `spCharController` after `resurrect` / `LoadGame`).
- For the `pCurrentProcess` null deref at `:2007`, `MagicTarget::Dispel(BOUND_*, 0)` only dispels bound-weapon effects (`BOUND_AXE..BOUND_SWORD`), not arbitrary `ScriptEffect` spells, so reentrant `Disable` from `:1981-1985` does not fire via `ScriptEffectFinish` (unlike `S-125`), though `TESCreature.cpp:1038` also lacks a `pactor->GetCurrentAIProcess()` guard for a disabled/processless activator.

---
