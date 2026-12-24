## EVIDENCE_PACKET: PKT-w81c4hpb-02

### Block 1: Header & Deduplication Metadata
- **Packet ID:** `PKT-w81c4hpb-02`
- **Merged Stage-1 Leads:** `["w8_1c4_hpb-L03"]`
- **Playbook Rule & Axes:** `PB-002` (`TEARDOWN_ORDER`, `RAW_PTR_LIFETIME`)
- **Primary Location & Symbol:** `src/Oblivion/AI/HighProcess.cpp:6628-6636` (`HighProcess::ProcessEscort`) & `src/Oblivion/AI/HighProcess.cpp:7754-7762` (`HighProcess::ProcessEscortOneHour`)
- **Impact Class:** `UAF_CRASH`
- **`pr_relation`:** `NONE` *(Untouched by open PRs or tracked `G-*`/`S-*` issues.)*

### Block 2: Defect Claim & Violated Engine Invariant
`MiddleHighProcess::GetPackageThatIsRunning()` returns `pRunOncePackage` when non-null and falls back to `pCurrentPackage`. When an escort reaches its destination, `HighProcess::ProcessEscort` (`6634-6635`) and `HighProcess::ProcessEscortOneHour` (`7760-7761`) `delete pTargetActor->GetCurrentAIProcess()->GetPackageThatIsRunning()` and unconditionally zero `pCurrentPackage = 0` (unlike `ProcessFollow:5929-5933` which checks `if (pRunOncePackage)`). If `pTargetActor` has a created `pRunOncePackage` active, `pRunOncePackage` is deleted and left dangling (while `pCurrentPackage` is wrongly cleared/leaked), causing deterministic `0xC0000005` UAF on the next tick or double-free on teardown; additionally `pTargetActor->GetCurrentAIProcess()` is unchecked for null at `6440`, `6629`, and `7755`.

### Block 3: Verbatim Primary & Multi-Hop Code Slices
```cpp
// src/Oblivion/AI/MiddleHighProcess.h:611
    TESPackage* pRunOncePackage;                  // C0. Name src: OR PDB

// src/Oblivion/AI/MiddleHighProcess.cpp:567-572
TESPackage* MiddleHighProcess::GetPackageThatIsRunning()
{
    if (pRunOncePackage)
        return this->pRunOncePackage;
    return pCurrentPackage;
}
```
```cpp
// src/Oblivion/AI/HighProcess.cpp:6627-6640
        AddToProcedureIndexRunning(apActor, 1);
        Actor* pTargetActor = (Actor*)pTarget;
        if (pTargetActor->GetCurrentAIProcess()->GetPackageThatIsRunning())
        {
            pTargetActor->GetCurrentAIProcess()->AddToProcedureIndexRunning(apActor, 1);
            if (pTargetActor->GetCurrentAIProcess()->GetPackageThatIsRunning()->GetIsCreated())
            {
                delete pTargetActor->GetCurrentAIProcess()->GetPackageThatIsRunning();
                pTargetActor->GetCurrentAIProcess()->pCurrentPackage = 0;
                pTargetActor->RemoveChange(CHANGE_ACTOR_NONSAVED_PACKAGE | CHANGE_ACTOR_INTERRUPT_PACKAGE);
                if (pTargetActor->IsMoving())
                    pTargetActor->EndMovement();
                SetCurrentActionComplete(1);
                CheckforNewPackage(apActor, false);
```
```cpp
// src/Oblivion/AI/HighProcess.cpp:7753-7769
            AddToProcedureIndexRunning(apActor, 1);
            Actor* ptargetAsActor = (Actor*)pTarget;
            if (ptargetAsActor->GetCurrentAIProcess()->GetPackageThatIsRunning())
            {
                ptargetAsActor->GetCurrentAIProcess()->AddToProcedureIndexRunning(apActor, 1);
                if (ptargetAsActor->GetCurrentAIProcess()->GetPackageThatIsRunning()->GetIsCreated())
                {
                    delete ptargetAsActor->GetCurrentAIProcess()->GetPackageThatIsRunning();
                    ptargetAsActor->GetCurrentAIProcess()->pCurrentPackage = 0;
                    ptargetAsActor->RemoveChange(CHANGE_ACTOR_NONSAVED_PACKAGE | CHANGE_ACTOR_INTERRUPT_PACKAGE);
                    if (ptargetAsActor->IsMoving())
                        ptargetAsActor->EndMovement();
                    SetCurrentActionComplete(1);
                    CheckforNewPackage(apActor, false);
                    return false;
                }
            }
```
```cpp
// Contrast correct sibling in same file: src/Oblivion/AI/HighProcess.cpp:5927-5933
        if (pPack->GetIsCreated())
        {
            if (pRunOncePackage)
                this->pRunOncePackage = 0;
            else
                this->pCurrentPackage = 0;
            delete pPack;
```

### Block 4: Complete Sink / Caller / Lock Audit Matrix
| Hop Role | Symbol & `file:lines` | Clears / Guards State? | Exact Observation |
|---|---|---|---|
| Getter | `MiddleHighProcess::GetPackageThatIsRunning` (`MiddleHighProcess.cpp:567-572`) | N/A | Returns `pRunOncePackage` if non-null, else `pCurrentPackage`. |
| Writer | `Actor::PutCreatedPackage(..., abTempPack=true, true)` (`Actor.cpp:1619`) | Sets `IsCreated=true` | Populates `pRunOncePackage` (e.g., `InitiateGetUpPackage`, `InitiateMountHorsePackage`, `InitiateDisMountHorsePackage`, `AddScriptPackage`). |
| Buggy Sink 1 | `HighProcess::ProcessEscort` (`HighProcess.cpp:6629-6635`) | `NO` | Deletes `GetPackageThatIsRunning()` (`pRunOncePackage`) and zeroes `pCurrentPackage = 0`; also omits null check on `GetCurrentAIProcess()`. |
| Buggy Sink 2 | `HighProcess::ProcessEscortOneHour` (`HighProcess.cpp:7755-7761`) | `NO` | Identical delete of `GetPackageThatIsRunning()` with `pCurrentPackage = 0` and unchecked `GetCurrentAIProcess()`. |
| Caller | `HighProcess::Update` (`HighProcess.cpp`) | `NO` | Main-thread AI tick dispatches `ProcessEscort`; next tick on `pTargetActor` calls `GetPackageThatIsRunning()` and dereferences freed `pRunOncePackage`. |

### Block 5: Step-by-Step Chronological Trigger Witness (`T0..Tk`)
- **T0:** `NPC_Escort` runs an Escort package targeting `NPC_Target` (e.g., quest escort or scripted escort package); `NPC_Target` has its escort-follow created package in `pCurrentPackage`.
- **T1:** While approaching the escort destination, `NPC_Target` receives a created `pRunOncePackage` (e.g., `InitiateGetUpPackage`, `InitiateDisMountHorsePackage`, `InitiateMountHorsePackage`, or `Actor::PutCreatedPackage(ppack, true, true)`).
- **T2:** `NPC_Escort` reaches the package location (`IsActorAtLocation` true) in `HighProcess::ProcessEscort` (`HighProcess.cpp:6628-6635`) or `ProcessEscortOneHour` (`7754-7761`).
- **T3:** `pTargetActor->GetCurrentAIProcess()->GetPackageThatIsRunning()` returns `pRunOncePackage` (`GetIsCreated() == true`). Line `6634` (`7760`) calls `delete pRunOncePackage;`, then line `6635` (`7761`) writes `pCurrentPackage = 0;`, leaving `pRunOncePackage` dangling.
- **T4:** On the next AI tick (or `SetRunOncePackage(0)` / `~MiddleHighProcess`), `NPC_Target` dereferences freed `pRunOncePackage` -> immediate `0xC0000005` UAF under `--guard-heap 1`.

### Block 6: Sibling & Ripple-Surface Inventory
- **Horizontal Siblings:** `HighProcess::ProcessFollow` (`HighProcess.cpp:5927-5933`) handles `if (pRunOncePackage) this->pRunOncePackage = 0; else this->pCurrentPackage = 0;` correctly.
- **Sink Call-Site Siblings:** Both `ProcessEscort` (`6629-6635`) and `ProcessEscortOneHour` (`7755-7761`) share this exact bug (and also omit null checks on `pTargetActor->GetCurrentAIProcess()`, as does `6440`).

### Block 7: Best Counter-Arguments & Open Uncertainties for Stage-3 Review
- At `ProcessEscort:6442`, `if (pTarget != pPlayer && (!prun || (prun->GetPackType() != 1 && !prun->GetIsCreated())))` returns early if `pTarget->pCurrentPackage` is neither Follow nor Created; however, `NPC_Target` STILL has its escort follow package in `pCurrentPackage` while simultaneously holding a `pRunOncePackage` (e.g., `PTYPE_DISMOUNT_HORSE` / `PTYPE_GET_UP` / `PutCreatedPackage(..., true, true)`), so `6442` passes and `6634` deletes `pRunOncePackage`! Even if `pTarget == pPlayer`, if `pPlayer` has a `pRunOncePackage` (e.g. `InitiateGetUpPackage` when standing up from a chair/bed near an escort arrival), `6442` skips the check for `pPlayer` and `6634` directly deletes `pPlayer`'s `pRunOncePackage` and zeroes `pPlayer->pCurrentPackage`!

---
