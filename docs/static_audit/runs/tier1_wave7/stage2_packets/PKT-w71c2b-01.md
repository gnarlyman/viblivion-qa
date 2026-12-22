## EVIDENCE_PACKET: PKT-w71c2b-01

### (1) Header & Dedup Metadata
- **Packet ID:** `PKT-w71c2b-01`
- **Source Leads:** `L-w7-1c2b-03` (also resolves `RIP-235`)
- **Primary File / Symbol:** `src/Oblivion/AI/Actor.cpp:10526-10578` (`Actor::Resurrect`)
- **Rule / Axes:** `PB-012` (`RAW_PTR_LIFETIME`, `TEARDOWN_ORDER`)
- **Severity:** `HIGH`
- **PR Relation:** `OVERLAPS_OPEN_PR(fork#41)_STILL_PRESENT`
  - `gnarlyman/viblivion#41` patches ONLY `G-156` / `RIP-235` (`ExtraPackage` UAF at `Actor.cpp:10555-10560`) and does **not** touch the `abGetupResurect` null dereferences at `Actor.cpp:10541-10542`.
- **Dedup Check:** Distinct from `G-156` (which is the `ExtraPackage` UAF at lines 10556-10560) and distinct from all `S-1..S-108` / `G-154..G-183`.

### (2) Defect Claim & Violated Invariant
- **Defect:** On the `abGetupResurect` branch of `Actor::Resurrect()` (`Actor.cpp:10534-10551`), line `10541` unconditionally executes `GetCharController()->SetPosition(GetLocationOnReference());` and line `10542` executes `pCurrentProcess->SetCharController(0);` without null checks—even though line `10544` immediately checks `if (pCurrentProcess)`.
- **Violated Invariant:** An actor with `Get3D() != nullptr` in a loaded cell (`tes->IsCellLoaded(GetParentCell(), true)`) is **not** guaranteed to have a non-null `bhkCharacterController` (the engine itself acknowledges this in patch 1.2 at `ProcessLists.cpp:524` and `ProcessLists.cpp:3865`: `if (!pActor->GetCharController() && pActor->Get3D()) pActor->InitHavok();`).
- **Deterministic Witness (`T0..T2`):**
  - **T0 (`Actor.cpp:10555-10574`):** Calling `Actor::Resurrect(true, true, false)` (console `resurrect` with default `0`) on any loaded NPC deletes `pCurrentProcess` (`:10558`), installs a fresh `LowProcess` (`:10559`), queues 3D without clearing `m_spData3D`, and calls `MovetoHigh()` (`:10572`).
  - **T1 (`Actor.cpp:5921-5924`, `MiddleHighProcess.cpp:5409`):** `MovetoHigh()` allocates a new `HighProcess` (`spCharController = 0`), copies from `LowProcess` (which has no `spCharController`), and calls `MoveHavok(0)` (`MobileObject.cpp:632-634`), which returns early on `!pcon`. Thus `m_spData3D != nullptr`, `GetParentCell()` is loaded (`state == 6`), and `GetCharController() == nullptr` until a later `UpdateHighList` tick calls `InitHavok()` (and `UpdateHighList` even skips `InitHavok()` whenever `CanSkipActorUpdate()` is true at `ProcessLists.cpp:3855`).
  - **T2 (`Actor.cpp:10534-10541`):** Calling `resurrect 1` (`abGetupResurect = true`) before `InitHavok()` runs (e.g., two console/script lines `resurrect` then `resurrect 1`, or on a `MiddleHighProcess` actor in a loaded cell whose 0.15h tick has not fired) passes line `10534` and immediately faults dereferencing `((bhkCharacterController*)nullptr)->SetPosition(...)` at `Actor.cpp:10541` (`0xC0000005`).

### (3) Verbatim Primary & Multi-Hop Code Slices (`var\audit_tree\`)
```cpp
// src/Oblivion/AI/Actor.cpp:10526-10578
void Actor::Resurrect(bool abResetInventory, bool abAttach3D, bool abGetupResurect)
{
    SetDelete(false);
    m_Extra.RemoveSavedMovementData();
    bSetOnDeath = 0;
#if OBLIVION_VERSION < OBLIVION_1_2_0214
    if (abGetupResurect && Get3D())
#else
    if (abGetupResurect && Get3D() && GetParentCell() && tes->IsCellLoaded(GetParentCell(), true))
#endif
    {
        SetLifeState(ACTOR_LIFE_STATE_ALIVE);
        float currentvalue = GetActorFloatValue(ActorValue::HEALTH);
        float fadd = GetBaseActorValue(ActorValue::HEALTH) - currentvalue;
        GameModActorValue(ActorValue::HEALTH, fadd, 0);
        GetCharController()->SetPosition(GetLocationOnReference());
        pCurrentProcess->SetCharController(0);
        InitHavok();
        if (pCurrentProcess)
            pCurrentProcess->SetKnockState(KNOCK_STATE_OUT);
#if OBLIVION_VERSION >= OBLIVION_1_2_0214
        Animation* panim = GetAnimation();
        if (panim)
            panim->ZeroGlobalTransform();
#endif
        return;
    }
    pScriptModifiers.DeleteAllModifiers();
    SetLifeState(ACTOR_LIFE_STATE_ALIVE);
    bDeadFlag = 0;
    if (this != pPlayer)
    {
        if (pCurrentProcess)
            g_processManager.RemoveReference(this, pCurrentProcess->GetProcessLevel());
        delete pCurrentProcess;
        pCurrentProcess = new LowProcess;
    }
    if (abResetInventory)
        ResetInventory(false);
    if (this == pPlayer)
        return;
    TESObjectCELL* pcell = GetParentCell();
    if (pcell && tes->IsCellLoaded(pcell, false) && abAttach3D)
    {
        pModelLoader->QueueReference(this, tes->GetCellPriority(pcell, 0));
        if (pcell->GetAttached())
            MovetoHigh();
        else
            MovetoMiddleHigh();
        return;
    }
```
```cpp
// src/TESShared/TESScriptFunctions.cpp:3733-3743
bool Script::ResurrectActorFunction(SCRIPT_FUNCTION_ARGS)
{
    Actor* pActor = dynamic_cast<Actor*>(apRefObject);
    SInt32 iGetupResurect = 0;
    if (!ParseParameters(apParameters, apCompiledParams, auiOffset, apRefObject,
            apContainer, apScript, apScriptLocals, &iGetupResurect))
        return false;
    if (pActor)
        pActor->Resurrect(true, pActor->m_spData3D != 0, iGetupResurect == 1);
    return true;
}
```
```cpp
// src/Oblivion/AI/Actor.cpp:5921-5926 (Actor::MovetoHigh)
    HighProcess* pNewProcess = new HighProcess;
    pNewProcess->Copy(GetCurrentAIProcess());
    delete pCurrentProcess;
    pCurrentProcess = pNewProcess;

// src/Oblivion/AI/MiddleHighProcess.cpp:5409 (MiddleHighProcess ctor)
    spCharController = 0;

// src/Oblivion/AI/MobileObject.cpp:630-634 (MobileObject::MoveHavok)
void MobileObject::MoveHavok(bool abForceRec)
{
    bhkCharacterController* pcon = GetCharController();
    if (!pcon)
        return;

// src/Oblivion/AI/ProcessLists.cpp:3855-3867 (ProcessLists::UpdateHighList)
                if (pActor->CanSkipActorUpdate())
                {
                    ...
                }
#if OBLIVION_VERSION >= OBLIVION_1_2_0214 // 1.2 change: an updated actor with 3D and no character controller sets up Havok.
                else if (!pActor->GetCharController() && pActor->Get3D())
                    pActor->InitHavok();
#endif
```

### (4) Defense-Counsel Counter-Evidence Check (`FP-001..FP-013`)
- **`FP-003`:** Active on Windows x64 (`OBLIVION_VERSION >= OBLIVION_1_2_0214`).
- **`FP-004`:** `Script::ResurrectActorFunction` (`TESScriptFunctions.cpp:3741`) does not check `IsDead()`, `GetCharController()`, or `pCurrentProcess`; `Actor.cpp:4892` calls `Resurrect(false, false, true)` on dying essential actors. Furthermore, `MobileObject::DetachCharController()` (`MobileObject.cpp:615-626`) does NOT null `spCharController` (it only calls `SetWorld(0)`), so simple `kill; resurrect 1` on a HighProcess NPC does not crash — the proven crash path is `GetCharController() == nullptr` (e.g., `resurrect` followed by `resurrect 1`, or `MiddleHighProcess`/uninitialized Havok actor).
- **`FP-011`:** `bhkCharacterController::SetPosition` is not `bhkUnaryAction::operator*`; dereferencing `nullptr` faults immediately on Windows x64.
- **`RIP-235` / `G-156`:** Lines `10556-10560` are `DUP_EXISTING` of `G-156` (addressed by `fork#41`); this packet strictly claims the unpatched lines `10541-10542`.

### (5) Minimal Stage-4 Runtime Repro Sketch
- **Flags / Fixture:** Standalone `Oblivion64.exe` (any save, `--guard-heap 0` or `1`, no `.esp`).
- **Steps:** Load any save with a loaded NPC nearby (e.g. `coc TestingHall` or Weynon Priory / Weye, e.g., `00033907` or any visible NPC ref), open console (game paused), and execute:
  ```
  prid <loaded_npc_refid>
  resurrect
  resurrect 1
  ```
- **Oracle:** Immediate `0xC0000005` null dereference in `Actor::Resurrect` (`Actor.cpp:10541` `GetCharController()->SetPosition(...)`). Fix: guard `if (bhkCharacterController* pcon = GetCharController()) pcon->SetPosition(GetLocationOnReference());` and `if (pCurrentProcess) pCurrentProcess->SetCharController(0);`.

---
